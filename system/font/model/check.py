"""Cross-checks font_demo's dump against the Python model of the specs, byte for byte.

    python3 -I model/check.py DEMO FONT... [--sizes 12,16,24,48]

For each font and size, runs `DEMO dump FONT PX OUT` and compares with model/font.py: for every
code point 32..255 (Basic Latin and Latin-1), the glyph, the advance, the bitmap's position, size
and every coverage byte; for 32..126 the same in synthetic bold, oblique and both; the family
name; and measure64 and measure of five texts (one with ill-formed UTF-8).
"""
import os
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import font  # noqa: E402


SAMPLE = (b"The quick brown fox jumps over the lazy dog. Sphinx of black quartz, judge my vow! "
          + "Kerning: AV, To, Wa, Ty, LT, P. \u2014 fa\u00e7ade, na\u00efve caf\u00e9, r\u00e9sum\u00e9, "
            "\u00abGr\u00fc\u00dfe\u00bb, \u00a9 2026, 0123456789 (\u00bd + \u00bc = \u00be) "
            "\u00b1\u00b5\u00b6\u00a7. Ill-formed UTF-8 shows as U+FFFD: [".encode() + b"\xff].")
TEXTS = [SAMPLE, b"", b"AVATAR To Wa Ty LT", b"\xff\xc3(\xe2\x82 \xf0\x9f\x98\x80 na\xc3\xafve", b"WAVE"]


def bitmap(data, i):
    left, top, w, h = struct.unpack('<iiII', data[i:i + 16])
    i += 16
    if w == 0xffffffff:
        return None, i
    return (left, top, w, h, list(data[i:i + w * h])), i + w * h


def read_dump(data):
    """{c: (g, adv, bitmap)}, {(style, c): (adv, bitmap)}, family, [(measure64, measure)]."""
    out, styled, i = {}, {}, 0
    for c0 in range(32, 256):
        c, g, adv = struct.unpack('<III', data[i:i + 12])
        b, i = bitmap(data, i + 12)
        out[c] = (g, adv, b)
    for style in (1, 2, 3):
        for c in range(32, 127):
            adv, = struct.unpack('<I', data[i:i + 4])
            b, i = bitmap(data, i + 4)
            styled[(style, c)] = (adv, b)
    n, = struct.unpack('<I', data[i:i + 4])
    fam = data[i + 4:i + 4 + n]
    i += 4 + n
    ms = []
    for _ in TEXTS:
        lo, hi, m = struct.unpack('<III', data[i:i + 12])
        ms.append((lo + (hi << 32), m))
        i += 12
    assert i == len(data)
    return out, styled, fam, ms


def placed(f, b, px):
    if b is None:
        return None
    z = font.zero_px(f, px)
    return (b[0] - z, b[1] - z) + tuple(b[2:])


def model_dump(f, px):
    """What read_dump should give for the face f at px, by the model."""
    out, styled = {}, {}
    for c in range(32, 256):
        g = font.glyph_id(f, c)
        out[c] = (g, font.advance64(f, g, px), font.raster(f, g, px))
    for style in (1, 2, 3):
        for c in range(32, 127):
            g = font.glyph_id(f, c)
            bold, obl = style % 2 == 1, style >= 2
            styled[(style, c)] = (font.styled_advance64(f, g, px, bold), placed(f, font.styled_bitmap(f, g, px, bold, obl), px))
    ms = [(font.measure64(f, t, px), font.measure(f, t, px)) for t in TEXTS]
    return out, styled, font.family(f), ms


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
                got, styled, fam, ms = read_dump(open(out, 'rb').read())
                for style in (1, 2, 3):
                    for c in range(32, 127):
                        g = font.glyph_id(f, c)
                        bold, obl = style % 2 == 1, style >= 2
                        want = (font.styled_advance64(f, g, px, bold), placed(f, font.styled_bitmap(f, g, px, bold, obl), px))
                        glyphs += 1
                        if styled[(style, c)] != want:
                            bad += 1
                            print('MISMATCH styled', os.path.basename(path), px, style, c)
                if fam != font.family(f):
                    bad += 1
                    print('MISMATCH family', fam, font.family(f))
                for t, m in zip(TEXTS, ms):
                    if m != (font.measure64(f, t, px), font.measure(f, t, px)):
                        bad += 1
                        print('MISMATCH measure', os.path.basename(path), px, t[:20], m, font.measure64(f, t, px))
                print(os.path.basename(path), px, fam.decode(), 'measures', [m[1] for m in ms])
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
    print(f'{glyphs} glyphs (plain and synthetic), {pixels} plain pixels compared; {bad} mismatches')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
