#!/usr/bin/env python3
"""The PNG demo's disk and its check. `check.py disk OUT` writes the disk image: "RPNG", the number
of files, then each file's length (4 bytes, little-endian) and a PNG file made by gen/pngmake.py
(colour types 6, 3 with tRNS, 4 and 2 with tRNS; every filter; IDAT split). `check.py check PPM`
compares the screendump with a model of the screen written here from the PNG specification and
the demo's description, every pixel."""
import os, random, struct, sys
sys.dont_write_bytecode = True
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', 'gen'))
from pngmake import make, expect, blend

W, H = 1024, 768
BACKGROUND, BEHIND, FRAME = 0x1e2430, 0x4c566a, 0xd8dee9


def files():
    r = random.Random(15948)
    out = []
    # 320 x 240 truecolour with alpha: colour gradients, alpha rising left to right, a disc
    w, h = 320, 240
    s = []
    for y in range(h):
        for x in range(w):
            inside = (x - 160) ** 2 + (y - 120) ** 2 < 80 ** 2
            s += [x * 255 // (w - 1), y * 255 // (h - 1), 255 - x * 255 // (w - 1),
                  255 if inside else x * 255 // (w - 1)]
    out.append((w, h, 6, s, dict(filters=(0, 1, 2, 3, 4), idat_parts=4)))
    # 200 x 150 indexed: 16 colours in stripes, some see-through
    w, h = 200, 150
    pal = bytes(r.randrange(256) for _ in range(48))
    trns = bytes([255] * 10 + [0, 64, 128, 192])
    s = [((x // 10) + (y // 15)) % 16 for y in range(h) for x in range(w)]
    out.append((w, h, 3, s, dict(filters=(4, 1, 2), plte=pal, trns=trns)))
    # 160 x 120 greyscale with alpha: a checkerboard fading in from the top
    w, h = 160, 120
    s = []
    for y in range(h):
        for x in range(w):
            s += [240 if (x // 20 + y // 20) % 2 else 30, min(255, y * 3)]
    out.append((w, h, 4, s, dict(filters=(3, 4))))
    # 128 x 96 truecolour, one colour made transparent by tRNS
    w, h = 128, 96
    s = []
    for y in range(h):
        for x in range(w):
            s += [10, 200, 30] if (x // 16 + y // 16) % 3 == 0 else [x * 2, 255 - y * 2, 128]
    out.append((w, h, 2, s, dict(filters=(2, 4), trns=struct.pack('>HHH', 10, 200, 30))))
    return out


def disk(path):
    fs = files()
    b = bytearray(b'RPNG' + bytes([len(fs)]))
    for w, h, ct, s, kw in fs:
        png = make(w, h, ct, s, **kw)
        b += struct.pack('<I', len(png)) + png
    b += bytes(-len(b) % 512 + 512)
    open(path, 'wb').write(b)
    print('disk: %d bytes, %d files' % (len(b), len(fs)))


def model():
    p = [BACKGROUND] * (W * H)

    def fill(x0, y0, w, h, c):
        for y in range(max(0, y0), min(H, y0 + h)):
            for x in range(max(0, x0), min(W, x0 + w)):
                p[y * W + x] = c
    x = 32
    for w, h, ct, s, kw in files():
        px = expect(w, h, ct, s, kw.get('plte'), kw.get('trns'))
        fill(x - 2, 62, w + 4, h + 4, FRAME)
        for yy in range(h):
            for xx in range(w):
                if x + xx < W and 64 + yy < H:
                    p[(64 + yy) * W + x + xx] = blend(px[yy * w + xx], BEHIND)
        x += w + 32
    return p


def check(path):
    data = open(path, 'rb').read()
    header = b'P6\n%d %d\n255\n' % (W, H)
    if not data.startswith(header) or len(data) != len(header) + 3 * W * H:
        print('FAIL pngdemo: not a %dx%d PPM' % (W, H))
        return 1
    rgb = data[len(header):]
    want = model()
    bad = [(i % W, i // W) for i in range(W * H)
           if (rgb[3 * i] << 16 | rgb[3 * i + 1] << 8 | rgb[3 * i + 2]) != want[i]]
    if bad:
        print('FAIL pngdemo: %d pixels differ, first at %s' % (len(bad), bad[0]))
        return 1
    print('PASS pngdemo: all %d pixels as the model' % (W * H))
    return 0


if __name__ == '__main__':
    if sys.argv[1] == 'disk':
        disk(sys.argv[2])
    else:
        sys.exit(check(sys.argv[2]))
