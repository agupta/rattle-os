#!/usr/bin/env python3
"""A Python model of the profile format and operations (written from specs/Format.antt and
specs/Ops.antt, not from the Rattle code), checked against the demo binary.

    python3 gen/model.py DEMO [CASES]

1. The model builds the demo's sample profile with the same operations and encodes it: the bytes
   must equal `DEMO`'s output.
2. For CASES random profiles (default 300): the model's file, given to `DEMO dump`, must print the
   model's dump and `same`.
3. For each, a few corruptions (a byte changed, a byte dropped, the tail cut, random bytes): the
   model's verdict (a profile, or the error code) must equal the demo's.
Exit status 0 if everything agrees.
"""
import random
import struct
import subprocess
import sys

MAX_COOKIES = MAX_HISTORY = MAX_BOOKMARKS = 1000
# (Wave 54) Storage: areas by origin, pairs per area, a key's and a value's bytes.
MAX_AREAS, MAX_ITEMS, MAX_KEY, MAX_VALUE = 16, 64, 256, 4096
STR_LIMIT = 1 << 32
TIME_LIMIT = 1 << 64


def crc32c(data):
    c = 0xFFFFFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0x82F63B78 if c & 1 else c >> 1
    return c ^ 0xFFFFFFFF


# A cookie: (name, value, domain, path, host_only, secure, http_only, expiry or None)
# A visit: (url, title, time).  A bookmark: (url, title).

def enc_str(s):
    return struct.pack('<I', len(s)) + s


def enc_cookie(c):
    name, value, domain, path, h, s, o, e = c
    out = enc_str(name) + enc_str(value) + enc_str(domain) + enc_str(path) + bytes([h, s, o])
    return out + (b'\0' if e is None else b'\1' + struct.pack('<Q', e))


def enc_visit(v):
    return enc_str(v[0]) + enc_str(v[1]) + struct.pack('<Q', v[2])


def enc_mark(m):
    return enc_str(m[0]) + enc_str(m[1])


def enc_item(i):
    return enc_str(i[0]) + enc_str(i[1])


def enc_area(a):
    return enc_str(a[0]) + enc_list(enc_item, a[1])


def enc_list(f, xs):
    return struct.pack('<I', len(xs)) + b''.join(f(x) for x in xs)


def encode(p):
    cs, vs, ms, st = p
    body = (b'RPRF\x02' + enc_list(enc_cookie, cs) + enc_list(enc_visit, vs) + enc_list(enc_mark, ms)
            + enc_list(enc_area, st))
    return body + struct.pack('<I', crc32c(body))


class Bad(Exception):
    pass


class Reader:
    def __init__(self, d, i):
        self.d, self.i = d, i

    def take(self, n):
        if self.i + n > len(self.d):
            raise Bad()
        r = self.d[self.i:self.i + n]
        self.i += n
        return r

    def num(self, k):
        return int.from_bytes(self.take(k), 'little')

    def str(self):
        return self.take(self.num(4))

    def flag(self):
        x = self.num(1)
        if x > 1:
            raise Bad()
        return x

    def items(self, f, limit):
        n = self.num(4)
        if n > limit:
            raise Bad()
        return [f(self) for _ in range(n)]


def rd_cookie(r):
    name, value, domain, path = r.str(), r.str(), r.str(), r.str()
    h, s, o = r.flag(), r.flag(), r.flag()
    tag = r.num(1)
    if tag == 0:
        e = None
    elif tag == 1:
        e = r.num(8)
    else:
        raise Bad()
    return (name, value, domain, path, h, s, o, e)


def decode(b):
    """A profile, or the error code of `demo dump` (1 short ... 6 invalid)."""
    if len(b) < 9:
        return 1
    if b[:4] != b'RPRF':
        return 2
    if b[4] not in (1, 2):
        return 3
    body = b[:-4]
    if int.from_bytes(b[-4:], 'little') != crc32c(body):
        return 4
    r = Reader(body, 5)
    try:
        cs = r.items(rd_cookie, MAX_COOKIES)
        vs = r.items(lambda r: (r.str(), r.str(), r.num(8)), MAX_HISTORY)
        ms = r.items(lambda r: (r.str(), r.str()), MAX_BOOKMARKS)
        # A version 1 file has no storage section.
        st = [] if b[4] == 1 else r.items(lambda r: (r.str(), r.items(lambda r: (r.str(), r.str()), MAX_ITEMS)), MAX_AREAS)
    except Bad:
        return 5
    if r.i != len(body):
        return 5
    if any(vs[k + 1][2] > vs[k][2] for k in range(len(vs) - 1)):
        return 6
    urls = [m[0] for m in ms]
    if len(set(urls)) != len(urls):
        return 6
    origins = [a[0] for a in st]
    if len(set(origins)) != len(origins):
        return 6
    if any(len(k) > MAX_KEY or len(v) > MAX_VALUE for a in st for k, v in a[1]):
        return 6
    return (cs, vs, ms, st)


# ---- Operations (specs/Ops.antt)

def record_visit(p, u, t, time):
    cs, vs, ms, st = p
    if len(u) >= STR_LIMIT or len(t) >= STR_LIMIT:
        return p
    newest = vs[0][2] if vs else 0
    return (cs, ([(u, t, max(time, newest))] + vs)[:MAX_HISTORY], ms, st)


def add_mark(p, u, t):
    cs, vs, ms, st = p
    if any(m[0] == u for m in ms) or len(ms) >= MAX_BOOKMARKS:
        return p
    return (cs, vs, ms + [(u, t)], st)


def set_cookies(p, cs):
    fit = [c for c in cs if all(len(x) < STR_LIMIT for x in c[:4])]
    return (fit[max(0, len(fit) - MAX_COOKIES):], p[1], p[2], p[3])


def put_items(st, o, its):
    for k, a in enumerate(st):
        if a[0] == o:
            return st[:k] + ([] if not its else [(o, its)]) + st[k + 1:]
    return st + ([(o, its)] if its else [])


def set_area(p, o, its):
    """Origin o's pairs become its (specs/Ops.antt `set_area`); past the limits nothing changes."""
    if len(its) > MAX_ITEMS or any(len(k) > MAX_KEY or len(v) > MAX_VALUE for k, v in its):
        return p
    st = put_items(p[3], o, its)
    if len(st) > MAX_AREAS:
        return p
    return (p[0], p[1], p[2], st)


def sample():
    p = ([], [], [], [])
    p = set_cookies(p, [
        (b'sid', b'31d4d96e407aad42', b'site.test', b'/', 1, 1, 0, None),
        (b'lang', b'en-US', b'site.test', b'/docs', 1, 0, 1, 1800000000),
    ])
    p = record_visit(p, b'http://site.test/', b'Home', 1700000000)
    p = record_visit(p, b'http://site.test/docs', b'Docs', 1700000100)
    p = record_visit(p, b'https://other.test/', b'Other', 1700000050)
    p = add_mark(p, b'http://site.test/', b'Site')
    p = add_mark(p, b'https://other.test/', 'Other \u2014 page'.encode())
    p = set_area(p, b'\x00\x50\x00site.test', [(b'theme', b'dark'), (b'n', b'3')])
    return p


def hexs(s):
    return s.hex() if s else '.'


def dump(p):
    cs, vs, ms, st = p
    lines = []
    for c in cs:
        lines.append('cookie %s %s %s %s %d %d %d %s' % (hexs(c[0]), hexs(c[1]), hexs(c[2]), hexs(c[3]), c[4], c[5], c[6],
                                                         '-' if c[7] is None else str(c[7])))
    for v in vs:
        lines.append('visit %s %s %d' % (hexs(v[0]), hexs(v[1]), v[2]))
    for m in ms:
        lines.append('mark %s %s' % (hexs(m[0]), hexs(m[1])))
    for a in st:
        lines.append('area %s' % hexs(a[0]))
        for k, v in a[1]:
            lines.append('item %s %s' % (hexs(k), hexs(v)))
    return ''.join(l + '\n' for l in lines)


def verdict(r, data):
    """The demo's output: the error, or the dump and whether the profile encodes back to the file
    (`differs` for a version 1 file, which re-encodes as version 2)."""
    if isinstance(r, int):
        return 'error %d\n' % r
    return dump(r) + ('same\n' if encode(r) == data else 'differs\n')


def rand_bytes(rng, n):
    return bytes(rng.randrange(256) for _ in range(rng.randrange(n + 1)))


def rand_profile(rng):
    cs = [(rand_bytes(rng, 8), rand_bytes(rng, 20), rand_bytes(rng, 12), rand_bytes(rng, 6),
           rng.randrange(2), rng.randrange(2), rng.randrange(2),
           rng.choice([None, rng.randrange(TIME_LIMIT)])) for _ in range(rng.randrange(5))]
    p = (cs, [], [], [])
    for _ in range(rng.randrange(6)):
        p = record_visit(p, rand_bytes(rng, 30), rand_bytes(rng, 10), rng.randrange(TIME_LIMIT))
    for _ in range(rng.randrange(5)):
        p = add_mark(p, rand_bytes(rng, 3), rand_bytes(rng, 10))
    for _ in range(rng.randrange(4)):
        its = [(rand_bytes(rng, 6), rand_bytes(rng, 12)) for _ in range(rng.randrange(4))]
        p = set_area(p, rand_bytes(rng, 3), its)
    return p


def run(demo, args, data):
    r = subprocess.run([demo] + args, input=data, stdout=subprocess.PIPE)
    return r.stdout


def main():
    demo = sys.argv[1]
    cases = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    failures = 0
    got = run(demo, [], b'')
    want = encode(sample())
    if got != want:
        print('sample differs: demo %d bytes, model %d bytes' % (len(got), len(want)))
        failures += 1
    rng = random.Random(33)
    checked = 0
    for k in range(cases):
        p = rand_profile(rng)
        f = encode(p)
        assert decode(f) == p
        inputs = [f]
        # (Wave 54) The same file as version 1 (no storage section), when it has no storage.
        if not p[3]:
            v1 = b'RPRF\x01' + f[5:-8]
            inputs.append(v1 + struct.pack('<I', crc32c(v1)))
        i = rng.randrange(len(f))
        inputs.append(f[:i] + bytes([f[i] ^ (1 + rng.randrange(255))]) + f[i + 1:])
        inputs.append(f[:i] + f[i + 1:])
        inputs.append(f[:rng.randrange(len(f))])
        inputs.append(rand_bytes(rng, 40))
        # A body that is malformed or invalid but carries a correct checksum.
        body = bytearray(f[:-4])
        j = 5 + rng.randrange(len(body) - 5)
        body[j] = rng.randrange(256)
        inputs.append(bytes(body) + struct.pack('<I', crc32c(bytes(body))))
        for data in inputs:
            out = run(demo, ['dump'], data).decode()
            exp = verdict(decode(data), data)
            checked += 1
            if out != exp:
                failures += 1
                if failures < 5:
                    print('case %d: demo says %r, model %r' % (k, out[:200], exp[:200]))
    print('%d files checked, %d disagreements' % (checked, failures))
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
