"""Cross-checks vector_demo against the Python model, pixel for pixel, on random scenes.

    python3 -I check.py DEMO COUNT [SEED]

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


def main():
    demo, count = sys.argv[1], int(sys.argv[2])
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    r = random.Random(seed)
    bad = 0
    pixels = 0
    tmp = tempfile.mkdtemp()
    for n in range(count):
        text = scene(r)
        ci, co = os.path.join(tmp, 'c.txt'), os.path.join(tmp, 'o.raw')
        open(ci, 'w').write(text)
        subprocess.run([demo, 'run', ci, co], check=True)
        w, h, px = cmds.read_raw(co)
        pm = cmds.run(text)
        pixels += w * h
        if (w, h) != (pm.w, pm.h) or px != pm.px:
            bad += 1
            diff = [i for i in range(min(len(px), len(pm.px))) if px[i] != pm.px[i]]
            print('scene %d: %d pixels differ, first %s' % (n, len(diff), diff[:5]))
            open(os.path.join(tmp, 'bad%d.txt' % n), 'w').write(text)
    print('%d scenes, %d pixels, %d mismatching scenes' % (count, pixels, bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
