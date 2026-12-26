"""Fuzzes woff_demo (the crate) against the reference decoder woff_ref.py on small fonts (the
first few glyphs of the DejaVu faces): valid WOFF 1.0 and WOFF 2.0 files, files with mutated
bytes, files whose tables (WOFF2: the decompressed stream, transformed glyf included) were
mutated before compression, and random bytes after a WOFF header. Every case must give the
same sfnt from both, or be refused by both; the demo must not crash.
usage: fuzz_woff.py WOFF_DEMO SEED CASES"""
import os, random, struct, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import woff_ref, woff_write, compare

rng = random.Random(int(sys.argv[2]) if __name__ == '__main__' else 7)
DATA = os.path.join(HERE, '..', '..', 'font', 'data')
FACES = [open(os.path.join(DATA, f), 'rb').read() for f in sorted(os.listdir(DATA)) if f.endswith('.ttf')]


def sfnt(tables):
    tags = sorted(tables)
    n = len(tags)
    out = bytearray(struct.pack('>IHHHH', 0x10000, n, 0, 0, 0))
    off = 12 + 16 * n
    body = bytearray()
    for t in tags:
        d = tables[t]
        out += struct.pack('>4sIII', t, woff_ref.csum(d, t == b'head'), off + len(body), len(d))
        body += d + b'\0' * (-len(d) % 4)
    return bytes(out + body)


def subset(f, ng, extras=None):
    """the font cut to its first ng glyphs (glyf, loca, hmtx, maxp, hhea; composites may point
    past the end, which decoding does not look at)"""
    t = compare.tables(f)
    head, loca, glyf, maxp, hhea, hmtx = (t[x] for x in (b'head', b'loca', b'glyf', b'maxp', b'hhea', b'hmtx'))
    ng = min(ng, u16(maxp, 4))
    long_ = u16(head, 50) == 1
    offs = [(woff_ref.u32(loca, 4 * i) if long_ else 2 * u16(loca, 2 * i)) for i in range(ng + 1)]
    nhm = min(u16(hhea, 34), ng)
    keep = {b'head': head, b'glyf': glyf[:offs[ng]],
            b'loca': loca[:(4 if long_ else 2) * (ng + 1)],
            b'maxp': maxp[:4] + struct.pack('>H', ng) + maxp[6:],
            b'hhea': hhea[:34] + struct.pack('>H', nhm) + hhea[36:],
            b'hmtx': hmtx[:4 * nhm] + hmtx[4 * u16(hhea, 34):4 * u16(hhea, 34) + 2 * (ng - nhm)]}
    for extra in (b'cmap', b'post', b'cvt ', b'OS/2'):
        if extra in t and (rng.random() < 0.5 if extras is None else extras):
            keep[extra] = t[extra]
    return sfnt(keep)


u16 = woff_ref.u16


def mutate(b):
    b = bytearray(b)
    if not b:
        return bytes(b)
    for _ in range(rng.choice([1, 1, 2, 3, 8])):
        k = rng.randrange(len(b))
        r = rng.random()
        if r < 0.5:
            b[k] ^= 1 << rng.randrange(8)
        elif r < 0.8:
            b[k] = rng.randrange(256)
        else:
            b[k] = rng.choice([0, 1, 0x7f, 0x80, 0xfd, 0xfe, 0xff])
    return bytes(b)


def run(demo, w):
    p = subprocess.run([demo], input=w, capture_output=True)
    if p.returncode not in (0, 1):
        return 'crash %d' % p.returncode
    return p.stdout if p.returncode == 0 else None


def main(demo, seed, cases):
    stats = {}
    bad = 0
    for i in range(cases):
        f = subset(rng.choice(FACES), rng.choice([1, 2, 3, 5, 8, 13, 30]))
        kind = rng.choice(['w1', 'w2', 'w2-plainhmtx', 'w2-locaafterglyf', 'w1-mut', 'w2-mut', 'w1-payload', 'w2-payload',
                           'w2-random'])
        if kind == 'w1':
            w = woff_write.woff1(f)
        elif kind == 'w2':
            w = woff_write.woff2(f)
        elif kind == 'w2-plainhmtx':
            w = woff_write.woff2(f, transform_hmtx=False)
        elif kind == 'w2-locaafterglyf':
            w = woff_write.woff2(f, loca_after_glyf=True)
        elif kind == 'w1-mut':
            w = mutate(woff_write.woff1(f))
        elif kind == 'w2-mut':
            w = woff_write.woff2(f)
            # the header and directory, mostly
            n = min(len(w), 48 + 8 * 12)
            w = mutate(w[:n]) + w[n:] if rng.random() < 0.7 else mutate(w)
        elif kind == 'w1-payload':
            w = woff_write.woff1(f, mutate=lambda d: mutate(d) if rng.random() < 0.3 else d)
        elif kind == 'w2-payload':
            w = woff_write.woff2(f, transform_hmtx=rng.random() < 0.7, mutate=mutate)
        else:
            w = woff_write.woff2(f)
            w = w[:48] + bytes(rng.randrange(256) for _ in range(rng.randrange(200)))
            w = w[:8] + struct.pack('>I', len(w)) + w[12:]
        got = run(demo, w)
        ref = woff_ref.decode(w)
        s = stats.setdefault(kind, [0, 0, 0])
        if isinstance(got, str) or got != ref:
            bad += 1
            open('/dev/stderr', 'w').write('MISMATCH case %d %s demo=%s ref=%s\n' % (
                i, kind, got if isinstance(got, str) else (None if got is None else len(got)), None if ref is None else len(ref)))
            open('fail_%d_%d.woff' % (seed, i), 'wb').write(w)
        s[0] += 1
        s[1 if got is not None else 2] += 1
    for k in sorted(stats):
        print('%-18s cases %5d  decoded %5d  refused %5d' % (k, *stats[k]))
    print('cases', cases, 'mismatches or crashes', bad)


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
