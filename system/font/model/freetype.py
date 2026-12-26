"""Informative only: font's rasters against FreeType's (through PIL), on 33..126 and 161..255 at
12/16/24/48 px. Usage: python3 -I model/freetype.py FONT. PIL loads glyphs with FreeType's
default flags, which hint (DejaVu has TrueType bytecode); font does not hint, and PIL offers no
way to turn hinting off, so the numbers include hinting differences."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import font
from PIL import ImageFont, features
import numpy as np
path = sys.argv[1]
f = font.parse(open(path, 'rb').read())
print('FreeType', features.version('freetype2'))
for px in (12, 16, 24, 48):
    pf = ImageFont.truetype(path, px, layout_engine=ImageFont.Layout.BASIC)
    asc = pf.getmetrics()[0]
    tot = diff = big = n = mx = 0
    for c in list(range(33, 127)) + list(range(161, 256)):
        r = font.raster(f, font.glyph_id(f, c), px)
        mask, (ox, oy) = pf.getmask2(chr(c), mode='L')
        pw, ph = mask.size
        pm = np.array(mask, dtype=np.int32).reshape(ph, pw) if pw and ph else np.zeros((0, 0), np.int32)
        left, top, w, h, alpha = r
        ours = np.array(alpha, dtype=np.int32).reshape(h, w) if w and h else np.zeros((0, 0), np.int32)
        x0, y0 = left, asc - top
        X0, Y0 = min(x0, ox), min(y0, oy)
        X1, Y1 = max(x0 + w, ox + pw), max(y0 + h, oy + ph)
        A = np.zeros((Y1 - Y0, X1 - X0), np.int32); B = A.copy()
        A[y0 - Y0:y0 - Y0 + h, x0 - X0:x0 - X0 + w] = ours
        B[oy - Y0:oy - Y0 + ph, ox - X0:ox - X0 + pw] = pm
        ink = np.maximum(A, B) > 0
        d = np.abs(A - B)[ink]
        mx = max(mx, int(d.max()) if d.size else 0)
        diff += d.sum(); big += (d > 128).sum(); tot += ink.sum(); n += 1
    print(f'{px:3d} px: {n} glyphs, {tot} inked pixels, mean |ours - FreeType| = {diff / tot / 255 * 100:.1f}% of full scale, {big / tot * 100:.2f}% of pixels differ by more than half, max {mx}/255')
