"""Fuzzes svg_demo's render mode with mutated corpus files (attribute values replaced, keeping the
XML well formed; or bytes changed) and random bytes.

    python3 -I model/fuzz.py DEMO CORPUS_DIR N SEED [FONT]

Each case is drawn at 96 x 96 (render's own cap is 4096 a side). A case passes if svg_demo exits
with 0 (drawn) or 3 (refused) within 30 s and, when it exits 0, writes exactly 8 + 4*96*96 bytes.
Anything else (a crash, another status, a hang, a short image) is reported with the input kept.
Temporary files go under $SCRATCH (default: the current directory).
"""
import os
import random
import subprocess
import sys
import time

W = H = 96

TOKENS = [b'<g>', b'</g>', b'<use href="#a"/>', b'id="a"', b' transform="rotate(45) scale(1e30)"',
          b'<path d="M0 0a1e9 1e-9 0 1 1 5 5"/>', b'&#x10FFFF;', b'&amp;', b'<![CDATA[', b']]>', b'<!--',
          b'-->', b'url(#a)', b'clip-path="url(#a)"', b'<clipPath id="a">', b'</clipPath>', b'opacity="0.5"',
          b'stroke-dasharray="0 0"', b'stroke-width="1e9"', b'viewBox="0 0 0 0"', b'<text>x</text>',
          b'<linearGradient id="a" href="#a">', b'<stop offset="2"/>', b'<style>*{fill:red}</style>',
          b'preserveAspectRatio="xMaxYMax slice"', b'<svg width="-1">', b'NaN', b'1e400', b'-0']


VALUES = [b'', b'0', b'-1', b'1e38', b'1e-38', b'NaN', b'inf', b'50%', b'1em', b'url(#a)', b'url(#', b'#fff',
          b'rgb(300,-5,1e9)', b'none', b'inherit', b'currentColor', b'M0 0L1e30 1e30Z', b'M', b'a1 1 0 1',
          b'matrix(0 0 0 0 0 0)', b'rotate(1e300)', b'scale(-1e-300)', b'skewX(90)', b'0 0 1e-30 1e-30',
          b'xMidYMid slice', b'1 1e9 0', b'fill:url(#a);stroke-width:-3', b'#a', b'0,0 1e20,1e20 0']


def mutate_attrs(rng, b):
    """Replaces some attribute values, keeping the XML well formed."""
    parts = b.split(b'"')
    for _ in range(rng.randint(1, 6)):
        if len(parts) > 2:
            k = rng.randrange(1, len(parts), 2)
            parts[k] = rng.choice(VALUES) if rng.random() < 0.7 else mutate_value(rng, parts[k])
    return b'"'.join(parts)


def mutate_value(rng, v):
    v = bytearray(v)
    for _ in range(rng.randint(1, 4)):
        p = rng.randrange(len(v) + 1)
        c = rng.choice(b'0123456789.-+eE,% #()abcdefzMmLlAaZz')
        if rng.random() < 0.5 and v:
            v[min(p, len(v) - 1)] = c
        else:
            v[p:p] = bytes([c])
    return bytes(v).replace(b'"', b'').replace(b'<', b'').replace(b'&', b'')


def mutate(rng, b):
    b = bytearray(b)
    for _ in range(rng.randint(1, 8)):
        op = rng.randrange(6)
        p = rng.randrange(len(b) + 1)
        if op == 0 and b:
            b[min(p, len(b) - 1)] = rng.randrange(256)
        elif op == 1:
            b[p:p] = bytes([rng.randrange(256)])
        elif op == 2 and b:
            del b[p:p + rng.randint(1, 16)]
        elif op == 3:
            b[p:p] = rng.choice(TOKENS)
        elif op == 4 and b:
            q = rng.randrange(len(b))
            b[p:p] = b[q:q + rng.randint(1, 64)]
        elif op == 5:
            b = b[:p]
    return bytes(b)


def main():
    demo, corpus, n, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    font = sys.argv[5] if len(sys.argv) > 5 else None
    rng = random.Random(seed)
    scratch = os.environ.get('SCRATCH', '.')
    seeds = [open(os.path.join(corpus, f), 'rb').read() for f in sorted(os.listdir(corpus)) if f.endswith('.svg')]
    inp = os.path.join(scratch, 'fuzz-in.svg')
    out = os.path.join(scratch, 'fuzz-out.raw')
    stats = {0: 0, 3: 0}
    bad = 0
    slowest = 0.0
    for i in range(n):
        if i % 10 == 9:
            case = bytes(rng.randrange(256) for _ in range(rng.randint(0, 300)))
            if rng.random() < 0.5:
                case = b'<svg ' + case
        elif i % 2 == 0:
            case = mutate_attrs(rng, rng.choice(seeds))
        else:
            case = mutate(rng, rng.choice(seeds))
        open(inp, 'wb').write(case)
        if os.path.exists(out):
            os.remove(out)
        cmd = [demo, 'render', inp, out, str(W), str(H)] + ([font] if font else [])
        t = time.time()
        try:
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            code = r.returncode
        except subprocess.TimeoutExpired:
            code = 'timeout'
        dt = time.time() - t
        slowest = max(slowest, dt)
        ok = code in (0, 3)
        if code == 0 and (not os.path.exists(out) or os.path.getsize(out) != 8 + 4 * W * H):
            ok = False
        if ok:
            stats[code] += 1
        else:
            bad += 1
            keep = os.path.join(scratch, 'fuzz-bad-%d-%d.svg' % (seed, i))
            open(keep, 'wb').write(case)
            print('case %d: status %s, kept %s' % (i, code, keep))
    print('%d cases: %d drawn, %d refused, %d bad; slowest %.2f s' % (n, stats[0], stats[3], bad, slowest))


if __name__ == '__main__':
    main()
