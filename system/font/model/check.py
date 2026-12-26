"""Cross-checks font_demo's dump against the Python model of the specs, byte for byte.

    python3 -I model/check.py DEMO FONT... [--sizes 12,16,24,48]

For each font and size, runs `DEMO dump FONT PX OUT` and compares, for every code point 32..255
(Basic Latin and Latin-1), the glyph, the advance, the bitmap's position, size and every coverage
byte with model/font.py.
"""
import os
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import font  # noqa: E402


def read_dump(data):
    out, i = {}, 0
    while i < len(data):
        c, g, adv, left, top, w, h = struct.unpack('<IIIiiII', data[i:i + 28])
        i += 28
        if w == 0xffffffff:
            out[c] = (g, adv, None)
        else:
            out[c] = (g, adv, (left, top, w, h, list(data[i:i + w * h])))
            i += w * h
    return out


def main():
    args = sys.argv[1:]
    sizes = [12, 16, 24, 48]
    if '--sizes' in args:
        k = args.index('--sizes')
        sizes = [int(v) for v in args[k + 1].split(',')]
        del args[k:k + 2]
    demo, fonts = args[0], args[1:]
    bad = glyphs = pixels = 0
    with tempfile.TemporaryDirectory() as tmp:
        for path in fonts:
            b = open(path, 'rb').read()
            f = font.parse(b)
            for px in sizes:
                out = os.path.join(tmp, 'dump')
                subprocess.run([demo, 'dump', path, str(px), out], check=True)
                got = read_dump(open(out, 'rb').read())
                for c in range(32, 256):
                    g = font.glyph_id(f, c)
                    want = (g, font.advance64(f, g, px), font.raster(f, g, px))
                    glyphs += 1
                    if want[2] is not None:
                        pixels += want[2][2] * want[2][3]
                    if got.get(c) != want:
                        bad += 1
                        if bad <= 10:
                            print('MISMATCH', os.path.basename(path), px, c, got.get(c, None) and got[c][:2], want[:2])
                print(os.path.basename(path), px, 'checked')
    print(f'{glyphs} glyphs, {pixels} pixels compared; {bad} mismatches')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
