#!/usr/bin/env python3
"""The JPEG demo's disk and its check. `check.py disk OUT` writes the disk image: "RJPG", the
number of files, then each file's length (4 bytes, little-endian) and a JPEG file written by the
host's Pillow (a 4:2:0 colour picture, a greyscale one with restart markers, a 4:4:4 one).
`check.py check PPM` compares the screendump with a model of the screen: each file decoded by
gen/jpegspec.py (a transliteration of jpeg's specs/), laid out as the demo says, every pixel."""
import io, os, struct, sys
sys.dont_write_bytecode = True
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', 'gen'))
import jpegspec
from PIL import Image, ImageDraw

W, H = 1024, 768
BACKGROUND, FRAME = 0x1e2430, 0xd8dee9


def save(im, **kw):
    buf = io.BytesIO()
    im.save(buf, 'JPEG', **kw)
    return buf.getvalue()


def files():
    # 320 x 240: a sky, a sun and hills, 4:2:0 (what cameras and the web mostly use)
    a = Image.new('RGB', (320, 240))
    a.putdata([(40 + y // 3, 90 + y // 2, 200 - y // 4) for y in range(240) for x in range(320)])
    d = ImageDraw.Draw(a)
    d.ellipse((220, 30, 290, 100), fill=(250, 210, 60))
    d.polygon([(0, 240), (0, 170), (90, 120), (200, 180), (320, 140), (320, 240)], fill=(50, 120, 40))
    d.rectangle((40, 150, 70, 200), fill=(120, 60, 30))
    # 200 x 150 greyscale: a checkerboard and a gradient, with restart markers
    b = Image.new('L', (200, 150))
    b.putdata([(230 if (x // 25 + y // 25) % 2 else 20) if y < 100 else x * 255 // 199 for y in range(150) for x in range(200)])
    # 160 x 120 colour stripes, 4:4:4
    c = Image.new('RGB', (160, 120))
    c.putdata([((x * 8) % 256, (y * 6) % 256, 128 + (x - y) // 4) for y in range(120) for x in range(160)])
    return [save(a, quality=85, subsampling=2), save(b, quality=75, restart_marker_rows=2),
            save(c, quality=92, subsampling=0)]


def disk(path):
    fs = files()
    b = bytearray(b'RJPG' + bytes([len(fs)]))
    for f in fs:
        b += struct.pack('<I', len(f)) + f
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
    for f in files():
        w, h, px = jpegspec.decode(W * H, f)
        fill(x - 2, 62, w + 4, h + 4, FRAME)
        for yy in range(h):
            for xx in range(w):
                if x + xx < W and 64 + yy < H:
                    p[(64 + yy) * W + x + xx] = px[yy * w + xx] % 0x1000000
        x += w + 32
    return p


def check(path):
    data = open(path, 'rb').read()
    header = b'P6\n%d %d\n255\n' % (W, H)
    if not data.startswith(header) or len(data) != len(header) + 3 * W * H:
        print('FAIL jpegdemo: not a %dx%d PPM' % (W, H))
        return 1
    rgb = data[len(header):]
    want = model()
    bad = [(i % W, i // W) for i in range(W * H)
           if (rgb[3 * i] << 16 | rgb[3 * i + 1] << 8 | rgb[3 * i + 2]) != want[i]]
    if bad:
        print('FAIL jpegdemo: %d pixels differ, first at %s' % (len(bad), bad[0]))
        return 1
    print('PASS jpegdemo: all %d pixels as the model' % (W * H))
    return 0


if __name__ == '__main__':
    if sys.argv[1] == 'disk':
        disk(sys.argv[2])
    else:
        sys.exit(check(sys.argv[2]))
