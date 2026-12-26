"""A Python model of src/text.rt, on top of font's Python model (system/font/model/font.py)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'font', 'model'))
import font as FM  # noqa: E402
import vector as V  # noqa: E402

Z = V.Z


def c40(v):
    return max(-2 ** 40, min(2 ** 40, v))


def zero64(f, px):
    s = min(px, 2048)
    u = f.upem if 0 < f.upem < 1048576 else 1048576
    return (1048576 // u + 1) * s * 64


def dev(m, x, y):
    bx = max(0, min(2 ** 33, c40(x) + Z))
    by = max(0, min(2 ** 33, c40(y) + Z))
    p = V.apply(m, bx, by)
    return (p[0], p[1], 1)


def text_pts(f, text, px, m, x, y):
    cps = FM.utf8_decode(text)
    z = zero64(f, px)
    out = []
    pen = x
    prev, first = 0, True
    for c in cps:
        g = FM.glyph_id(f, c)
        if not first:
            pen = c40(c40(pen) + FM.kerning(f, prev, g, px) * 4)
        pn = c40(pen)
        es = FM.edges(f, g, px)
        sx = sy = lx = ly = 0
        opn = False
        for (x0, y0, x1, y1) in es:
            if not opn or x0 != lx or y0 != ly:
                if opn and lx == sx and ly == sy:
                    out.append((0, 0, 2))
                p = dev(m, pn + (c40(x0) - z) * 4, y - (c40(y0) - z) * 4)
                out.append((p[0], p[1], 0))
                sx, sy, opn = x0, y0, True
            out.append(dev(m, pn + (c40(x1) - z) * 4, y - (c40(y1) - z) * 4))
            lx, ly = x1, y1
        if opn and lx == sx and ly == sy:
            out.append((0, 0, 2))
        pen = c40(pn + FM.advance64(f, g, px) * 4)
        prev, first = g, False
    return out


def text_width(f, text, px):
    w = FM.measure64(f, text, px)
    return w * 4 if w < (1 << 60) else 1 << 62
