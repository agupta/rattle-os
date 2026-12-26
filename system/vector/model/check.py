"""Cross-checks vector_demo against the Python model, pixel for pixel, on random scenes.

    python3 -I check.py DEMO COUNT [SEED [FONT]]

Each scene: a small pixmap, a random transform, random paths (polygons, quadratic and cubic
curves, arcs, ellipses, rectangles, rounded rectangles, coordinates partly off the pixmap), filled
by either rule with random colours, global alphas and clip rectangles. Prints the mismatches.
"""
import os
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cmds
import vector as V

Z, K = V.Z, V.K


def coord(r, lo, hi):
    return Z + r.randint(int(lo * 256), int(hi * 256))


def paint(r, w, h):
    kind = r.choice([0, 0, 1, 2, 3])
    op = r.choice([0, 0, 0, 1, 2, 3, 4, 5, r.randint(6, 9)])
    out = []
    if r.random() < 0.3:
        out.append('N %d %d %d %d %d %d' % (K + r.randint(-131072, 131072), K + r.randint(-131072, 131072), K + r.randint(-131072, 131072),
                                          K + r.randint(-131072, 131072), coord(r, -5, w + 5), coord(r, -5, h + 5)))
    else:
        out.append('N %d %d %d %d %d %d' % V.IDENTITY)
    out.append('X')
    off = 0
    for _ in range(r.randint(0, 4)):
        off = min(65536, off + r.randint(0, 40000))
        out.append('T %d %d' % (off, r.getrandbits(32)))
    if kind == 3:
        out.append('I %d %d %d' % (r.randint(0, 9), r.randint(0, 9), r.getrandbits(31)))
    out.append('S %d %d %d %d %d %d %d %d %d %d %d %d %d' % (
        kind, r.getrandbits(32), r.choice([255, 255, r.randint(0, 300)]), op,
        coord(r, -5, w + 5), coord(r, -5, h + 5), coord(r, -5, w + 5), coord(r, -5, h + 5),
        r.randint(0, 20 * 256), r.randint(0, 20 * 256), r.randint(0, 1), r.randint(0, 1), r.randint(0, 1)))
    return out


def scene(r):
    w, h = r.randint(8, 48), r.randint(8, 40)
    out = ['C %d %d' % (w, h)]
    for _ in range(r.randint(1, 4)):
        kind = r.random()
        if kind < 0.4:
            m = V.IDENTITY
        elif kind < 0.7:
            ang = K + r.randint(-411775, 411775)
            cs = V.cossin(ang)
            s = r.randint(30000, 120000)
            m = V.compose(V.compose(V.translation(coord(r, 0, w), coord(r, 0, h)), V.rotation(cs)),
                          V.scaling(K + s, K + r.randint(30000, 120000)))
        else:
            m = (K + r.randint(-131072, 131072), K + r.randint(-131072, 131072), K + r.randint(-131072, 131072),
                 K + r.randint(-131072, 131072), coord(r, -5, w + 5), coord(r, -5, h + 5))
        out.append('M %d %d %d %d %d %d' % m)
        out.append('P')
        for _ in range(r.randint(1, 3)):
            k = r.random()
            if k < 0.35:
                out.append('m %d %d' % (coord(r, -10, w + 10), coord(r, -10, h + 10)))
                for _ in range(r.randint(2, 7)):
                    t = r.random()
                    if t < 0.6:
                        out.append('l %d %d' % (coord(r, -10, w + 10), coord(r, -10, h + 10)))
                    elif t < 0.8:
                        out.append('q %d %d %d %d' % tuple(coord(r, -10, w + 10) if i % 2 == 0 else coord(r, -10, h + 10) for i in range(4)))
                    else:
                        out.append('c %d %d %d %d %d %d' % tuple(coord(r, -10, w + 10) if i % 2 == 0 else coord(r, -10, h + 10) for i in range(6)))
                if r.random() < 0.5:
                    out.append('z')
            elif k < 0.5:
                out.append('r %d %d %d %d' % (coord(r, -5, w), coord(r, -5, h), Z + r.randint(-20 * 256, 40 * 256), Z + r.randint(-20 * 256, 40 * 256)))
            elif k < 0.65:
                out.append('o %d %d %d %d %d' % (coord(r, -5, w), coord(r, -5, h), Z + r.randint(-30 * 256, 40 * 256), Z + r.randint(-30 * 256, 40 * 256), r.randint(0, 20 * 256)))
            elif k < 0.85:
                out.append('a %d %d %d %d %d %d' % (coord(r, 0, w), coord(r, 0, h), r.randint(0, 30 * 256), K + r.randint(-900000, 900000), K + r.randint(-900000, 900000), r.randint(0, 1)))
            else:
                out.append('e %d %d %d %d %d %d %d %d' % (coord(r, 0, w), coord(r, 0, h), r.randint(0, 30 * 256), r.randint(0, 30 * 256),
                                                         K + r.randint(-411775, 411775), K + r.randint(-900000, 900000), K + r.randint(-900000, 900000), r.randint(0, 1)))
        cx, cy = r.randint(0, w // 2), r.randint(0, h // 2)
        out += paint(r, w, h)
        out.append('F %d %d %d %d %d' % (r.randint(0, 1), cx, cy, r.randint(0, w + 5), r.randint(0, h + 5)))
    return '\n'.join(out) + '\n'


def canvas_scene(r):
    w, h = r.randint(8, 40), r.randint(8, 32)
    out = ['C %d %d' % (w, h)]
    P = lambda lo, hi: r.randint(int(lo * 256), int(hi * 256))
    A = lambda: r.randint(-7 * 65536, 7 * 65536)
    S = lambda: r.randint(-3 * 65536, 3 * 65536)
    for _ in range(r.randint(3, 25)):
        k = r.random()
        if k < 0.05: out.append('s')
        elif k < 0.1: out.append('r')
        elif k < 0.14: out.append('t %d %d' % (P(-10, 10), P(-10, 10)))
        elif k < 0.17: out.append('z %d %d' % (S(), S()))
        elif k < 0.2: out.append('R %d' % A())
        elif k < 0.22: out.append('T %d %d %d %d %d %d' % (S(), S(), S(), S(), P(-10, 10), P(-10, 10)))
        elif k < 0.23: out.append('X %d %d %d %d %d %d' % (S(), S(), S(), S(), P(-10, 10), P(-10, 10)))
        elif k < 0.24: out.append('I')
        elif k < 0.3: out.append('f %d' % r.getrandbits(32))
        elif k < 0.33: out.append('L %d %d %d %d' % (P(-5, w + 5), P(-5, h + 5), P(-5, w + 5), P(-5, h + 5)))
        elif k < 0.35: out.append('G %d %d %d %d' % (P(0, w), P(0, h), P(0, 10), P(0, 20)))
        elif k < 0.4: out.append('o %d %d' % (r.randint(0, 65536), r.getrandbits(32)))
        elif k < 0.42: out.append('P %d %d %d %d %d' % (r.randint(0, 6), r.randint(0, 6), r.getrandbits(31), r.randint(0, 1), r.randint(0, 1)))
        elif k < 0.45: out.append('A %d' % r.choice([255, r.randint(0, 255)]))
        elif k < 0.48: out.append('O %d' % r.randint(0, 6))
        elif k < 0.5: out.append('Q %d' % r.randint(0, 1))
        elif k < 0.53: out.append('b')
        elif k < 0.58: out.append('m %d %d' % (P(-5, w + 5), P(-5, h + 5)))
        elif k < 0.65: out.append('l %d %d' % (P(-5, w + 5), P(-5, h + 5)))
        elif k < 0.67: out.append('q %d %d %d %d' % (P(-5, w + 5), P(-5, h + 5), P(-5, w + 5), P(-5, h + 5)))
        elif k < 0.69: out.append('c %d %d %d %d %d %d' % (P(-5, w + 5), P(-5, h + 5), P(-5, w + 5), P(-5, h + 5), P(-5, w + 5), P(-5, h + 5)))
        elif k < 0.71: out.append('a %d %d %d %d %d %d' % (P(0, w), P(0, h), P(0, 15), A(), A(), r.randint(0, 1)))
        elif k < 0.72: out.append('e %d %d %d %d %d %d %d %d' % (P(0, w), P(0, h), P(0, 15), P(0, 15), A(), A(), A(), r.randint(0, 1)))
        elif k < 0.75: out.append('x %d %d %d %d' % (P(-5, w), P(-5, h), P(-10, 30), P(-10, 30)))
        elif k < 0.76: out.append('u %d %d %d %d %d' % (P(-5, w), P(-5, h), P(-10, 30), P(-10, 30), P(0, 8)))
        elif k < 0.78: out.append('h')
        elif k < 0.86: out.append('F %d' % r.randint(0, 1))
        elif k < 0.88: out.append('K %d' % r.randint(0, 1))
        elif k < 0.92: out.append('B %d %d %d %d' % (P(-5, w), P(-5, h), P(-10, 30), P(-10, 30)))
        elif k < 0.94: out.append('E %d %d %d %d' % (P(-5, w), P(-5, h), P(-10, 30), P(-10, 30)))
        elif k < 0.97: out.append('D %d %d %d %d %d %d %d' % (r.randint(0, 6), r.randint(0, 6), r.getrandbits(31), P(-5, w), P(-5, h), P(-10, 30), P(-10, 30)))
        elif k < 0.985: out.append('U %d %d %d %d %d' % (r.randint(0, 6), r.randint(0, 6), r.getrandbits(31), r.randint(-5, w), r.randint(-5, h)))
        elif k < 0.99: out.append('g %d %d %d %d %d %d' % (r.randint(-5, w), r.randint(-5, h), r.randint(0, 10), r.randint(0, 10), r.randint(-5, w), r.randint(-5, h)))
        else: out.append('Z %d %d %d %d' % (P(-5, w), P(-5, h), P(-10, 30), P(-10, 30)))
        if r.random() < 0.15:
            t = r.random()
            if t < 0.3: out.append('W %d' % r.randint(0, 6 * 256))
            elif t < 0.5: out.append('N %d' % r.randint(0, 2))
            elif t < 0.7: out.append('J %d' % r.randint(0, 2))
            elif t < 0.8: out.append('Y %d' % r.randint(0, 12 * 65536))
            elif t < 0.9: out.append('V %d %s' % (r.randint(0, 3000), ' '.join(str(r.randint(0, 1500)) for _ in range(r.randint(0, 4)))))
            else: out.append('S')
        if r.random() < 0.15:
            out.append('S')
        if r.random() < 0.08:
            out.append('p %d' % r.randint(0, 40))
            out.append('j %d' % r.randint(0, 2))
            txt = ' '.join(str(r.choice([r.randint(32, 126), r.randint(0, 255)])) for _ in range(r.randint(0, 6)))
            out.append('%s %d %d %s' % (r.choice('yw'), P(-5, w), P(0, h + 10), txt))
    out.append('F 1')
    return '\n'.join(out) + '\n'


def main():
    demo, count = sys.argv[1], int(sys.argv[2])
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    fontp = sys.argv[4] if len(sys.argv) > 4 else None
    face = None
    if fontp:
        import text as TX
        face = TX.FM.parse(open(fontp, 'rb').read())
    r = random.Random(seed)
    bad = 0
    pixels = 0
    tmp = tempfile.mkdtemp()
    for n in range(count):
        mode = 'canvas' if n % 2 else 'run'
        text = canvas_scene(r) if mode == 'canvas' else scene(r)
        ci, co = os.path.join(tmp, 'c.txt'), os.path.join(tmp, 'o.raw')
        open(ci, 'w').write(text)
        subprocess.run([demo, mode, ci, co] + ([fontp] if fontp and mode == 'canvas' else []), check=True)
        w, h, px = cmds.read_raw(co)
        pm = cmds.run_canvas(text, face).pm if mode == 'canvas' else cmds.run(text)
        pixels += w * h
        if (w, h) != (pm.w, pm.h) or px != pm.px:
            bad += 1
            diff = [i for i in range(min(len(px), len(pm.px))) if px[i] != pm.px[i]]
            print('scene %d (%s): %d pixels differ, first %s' % (n, mode, len(diff), diff[:5]))
            open(os.path.join(tmp, 'bad%d.txt' % n), 'w').write(text)
    print('%d scenes, %d pixels, %d mismatching scenes' % (count, pixels, bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
