"""An independent reference: the EXACT area of polygon ∩ pixel under the fill rule, in rationals.

    python3 -I exact.py COUNT [SEED]

For random polygons (vertices on the 1/256 grid, partly off the pixmap, often self-intersecting)
on small pixmaps, computes for every pixel the exact area of the part of the pixel the fill rule
paints (slabs between every critical height: edge ends, pairwise crossings, crossings of the
pixel's sides; within a slab the painted length is linear in y, so the midpoint rule is exact),
quantises it as specs.covq does, and compares with the model of the spec (`vector.coverage`).
Reports, separately for pixels whose winding number inside takes only the values 0 and ±1
(non-zero) — where the spec claims the exact area up to the rounding of the cut points — and for
the rest, how many agree exactly, the largest difference, and the distribution.
"""
import random
import sys
from fractions import Fraction as F
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vector as V


def crossings(edges, y):
    out = []
    for (x0, y0, x1, y1) in edges:
        if y0 == y1:
            continue
        lo, hi = (y0, y1) if y0 < y1 else (y1, y0)
        if lo <= y < hi:
            x = x0 + (x1 - x0) * (y - y0) / (y1 - y0)
            out.append((x, 1 if y1 > y0 else -1))
    out.sort()
    return out


def painted_len(edges, y, X0, X1, nz):
    cs = crossings(edges, y)
    wind = 0
    total = F(0)
    windings = set()
    prev = None
    # winding left of all crossings is 0
    pts = [(x, d) for (x, d) in cs]
    cur_x = None
    segs = []  # (xa, xb, winding)
    left = F(-10 ** 12)
    for (x, d) in pts:
        segs.append((left, x, wind))
        wind += d
        left = x
    segs.append((left, F(10 ** 12), wind))
    for (a, b, wd) in segs:
        lo, hi = max(a, X0), min(b, X1)
        if hi > lo:
            windings.add(wd)
            paint = (wd != 0) if nz else (wd % 2 != 0)
            if paint:
                total += hi - lo
    return total, windings


def exact_cov(edges, i, j, nz):
    X0, X1, Y0, Y1 = F(256 * i), F(256 * i + 256), F(256 * j), F(256 * j + 256)
    ys = {Y0, Y1}
    for (x0, y0, x1, y1) in edges:
        for y in (y0, y1):
            if Y0 < y < Y1:
                ys.add(F(y))
        if x0 != x1:
            for X in (X0, X1):
                t = (X - x0) / (x1 - x0)
                if 0 < t < 1:
                    y = y0 + (y1 - y0) * t
                    if Y0 < y < Y1:
                        ys.add(y)
    n = len(edges)
    for a in range(n):
        ax0, ay0, ax1, ay1 = edges[a]
        for b in range(a + 1, n):
            bx0, by0, bx1, by1 = edges[b]
            den = (ax1 - ax0) * (by1 - by0) - (ay1 - ay0) * (bx1 - bx0)
            if den == 0:
                continue
            t = F((bx0 - ax0) * (by1 - by0) - (by0 - ay0) * (bx1 - bx0), den)
            u = F((bx0 - ax0) * (ay1 - ay0) - (by0 - ay0) * (ax1 - ax0), den)
            if 0 <= t <= 1 and 0 <= u <= 1:
                y = ay0 + (ay1 - ay0) * t
                if Y0 < y < Y1:
                    ys.add(y)
    ys = sorted(ys)
    area = F(0)
    wset = set()
    for k in range(len(ys) - 1):
        ym = (ys[k] + ys[k + 1]) / 2
        l, ws = painted_len(edges, ym, X0, X1, nz)
        wset |= ws
        area += l * (ys[k + 1] - ys[k])
    frac = area / (256 * 256)
    a = frac * V.FULL
    q = (a * 255 + 65536) // 131072  # covq on the exact rational area (floor)
    return int(q), wset, frac


def main():
    count = int(sys.argv[1])
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    r = random.Random(seed)
    simple = {}
    other = {}
    full, empty = {}, {}
    for n in range(count):
        w, h = r.randint(4, 16), r.randint(4, 16)
        polys = []
        for _ in range(r.randint(1, 2)):
            k = r.randint(3, 7)
            pts = [(r.randint(-3 * 256, (w + 3) * 256), r.randint(-3 * 256, (h + 3) * 256)) for _ in range(k)]
            polys.append(pts)
        edges = []
        for pts in polys:
            for t in range(len(pts)):
                a, b = pts[t], pts[(t + 1) % len(pts)]
                edges.append((a[0], a[1], b[0], b[1]))
        nz = r.random() < 0.5
        biased = [(V.Z + a, V.Z + b, V.Z + c, V.Z + d) for (a, b, c, d) in edges]
        for j in range(h):
            for i in range(w):
                got = V.coverage(w, nz, biased, i, j)
                want, ws, frac = exact_cov(edges, i, j, nz)
                if frac == 1:
                    full[got == 255] = full.get(got == 255, 0) + 1
                if frac == 0:
                    empty[got == 0] = empty.get(got == 0, 0) + 1
                d = got - want
                one_level = (ws <= {0, 1} or ws <= {0, -1}) if nz else all(abs(a - b) <= 1 for a in ws for b in ws)
                tab = simple if one_level else other
                tab[d] = tab.get(d, 0) + 1
    print('pixels the rule paints wholly: %d, of them coverage 255: %d' % (sum(full.values()), full.get(True, 0)))
    print('pixels the rule leaves wholly unpainted: %d, of them coverage 0: %d' % (sum(empty.values()), empty.get(True, 0)))
    for name, tab in (('winding 0/±1 (nz) or one level (eo)', simple), ('other pixels', other)):
        tot = sum(tab.values())
        print('%s: %d pixels, exact %d, |diff| ≤ 1: %d, max |diff| %d, histogram %s' % (
            name, tot, tab.get(0, 0), sum(v for d, v in tab.items() if abs(d) <= 1),
            max([abs(d) for d in tab] or [0]), dict(sorted(tab.items()))))


if __name__ == '__main__':
    main()
