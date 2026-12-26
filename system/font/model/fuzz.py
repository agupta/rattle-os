"""Fuzzes font with malformed fonts.

    python3 -I model/fuzz.py DEMO FONT COUNT [--compare EVERY] [--seed N]

Makes COUNT mutants of FONT: truncations; random bytes overwritten in a random table, with that
table's checksum then fixed so that the directory check passes and the damage reaches the table
parsers and the glyph code; changed directory fields; and random garbage. Runs `DEMO dump MUTANT
16 OUT` on each, which must exit with 0 (parsed) or 1 (refused), never die. For every EVERY-th
parsed mutant it also compares the whole dump with model/font.py (skipped, and counted, if the model
takes over 60 s).
"""
import os
import random
import signal
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check  # noqa: E402
import font  # noqa: E402


def tables(b):
    n = font.u16at(b, 4)
    return [(i, font.u32at(b, font.rec_at(i)), font.u32at(b, font.rec_at(i) + 8), font.u32at(b, font.rec_at(i) + 12))
            for i in range(n)]


def fix_checksum(b, i):
    tag, off, ln = font.u32at(b, font.rec_at(i)), font.u32at(b, font.rec_at(i) + 8), font.u32at(b, font.rec_at(i) + 12)
    c = font.csum(b, off, ln, tag == font.HEAD)
    b[font.rec_at(i) + 4:font.rec_at(i) + 8] = c.to_bytes(4, 'big')


def mutant(r, base):
    b = bytearray(base)
    kind = r.randrange(5)
    if kind == 0:
        return bytes(b[:r.randrange(len(b))]), 'truncated'
    if kind == 1:
        i, tag, off, ln = r.choice(tables(b))
        for _ in range(r.choice([1, 2, 4, 16, 64])):
            if ln:
                k = off + r.randrange(min(ln, 256) if r.random() < 0.5 else ln)
                b[k] = r.randrange(256)
        fix_checksum(b, i)
        return bytes(b), 'table %s' % tag.to_bytes(4, 'big').decode('latin-1')
    if kind == 2:
        i, tag, off, ln = r.choice(tables(b))
        field = r.choice([8, 12])
        v = r.choice([0, 1, 0xffffffff, len(b), r.randrange(1 << 32), font.u32at(b, font.rec_at(i) + field) + r.randrange(-8, 9)])
        b[font.rec_at(i) + field:font.rec_at(i) + field + 4] = (v % (1 << 32)).to_bytes(4, 'big')
        return bytes(b), 'directory'
    if kind == 3:
        # the glyph tables: loca entries, glyph headers and flags, with checksums fixed
        for i, tag, off, ln in tables(b):
            if tag in (0x6c6f6361, 0x676c7966) and ln:
                for _ in range(r.choice([1, 8, 32])):
                    b[off + r.randrange(ln)] = r.randrange(256)
                fix_checksum(b, i)
        return bytes(b), 'loca/glyf'
    return bytes(r.randrange(256) for _ in range(r.randrange(2000))), 'garbage'


class Slow(Exception):
    pass


def on_alarm(sig, frame):
    raise Slow()


def main():
    args = sys.argv[1:]
    every, seed = 0, 1
    if '--compare' in args:
        k = args.index('--compare')
        every = int(args[k + 1])
        del args[k:k + 2]
    if '--seed' in args:
        k = args.index('--seed')
        seed = int(args[k + 1])
        del args[k:k + 2]
    demo, path, count = args[0], args[1], int(args[2])
    base = open(path, 'rb').read()
    r = random.Random(seed)
    signal.signal(signal.SIGALRM, on_alarm)
    parsed = refused = compared = slow = bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        m, out = os.path.join(tmp, 'm.ttf'), os.path.join(tmp, 'out')
        for n in range(count):
            data, kind = mutant(r, base)
            open(m, 'wb').write(data)
            p = subprocess.run([demo, 'dump', m, '16', out], capture_output=True)
            if p.returncode == 0:
                parsed += 1
            elif p.returncode == 1:
                refused += 1
            else:
                bad += 1
                print('DIED', n, kind, p.returncode)
                continue
            if font.parse(data) is None:
                if p.returncode != 1:
                    bad += 1
                    print('MISMATCH parse', n, kind)
                continue
            if p.returncode != 0:
                bad += 1
                print('MISMATCH parse', n, kind)
                continue
            if every and parsed % every == 0:
                f = font.parse(data)
                signal.alarm(60)
                try:
                    got = check.read_dump(open(out, 'rb').read())
                    want = check.model_dump(f, 16)
                    signal.alarm(0)
                    compared += 1
                    if got != want:
                        bad += 1
                        print('MISMATCH dump', n, kind)
                except Slow:
                    slow += 1
    print(f'{count} mutants: {parsed} parsed, {refused} refused, {compared} dumps compared with the model '
          f'({slow} skipped as slow); {bad} failures')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
