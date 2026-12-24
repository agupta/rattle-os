"""The gfx character font for Python models: `glyph(cp)` is the 16 row bytes (bit 7 leftmost) that
gfx draws for code point `cp`. Read from the font's sources, not from the generated Rattle file:
glyphs.txt for U+0020..U+007E, unicode.txt for the code points it lists, the box for any other."""
import os

_here = os.path.dirname(os.path.abspath(__file__))


def _read(name, width, pad):
    g, code = {}, None
    for line in open(os.path.join(_here, name)):
        line = line.rstrip("\n")
        if line.startswith("= "):
            code = int(line[2:].split()[0], 16)
            g[code] = []
        elif code is not None and line:
            assert len(line) == width
            g[code].append(sum(1 << (7 - i) for i, ch in enumerate(line) if ch == "#"))
    return {c: ([0] * pad + v + [0] * (16 - pad - len(v))) for c, v in g.items()}


_ascii = _read("glyphs.txt", 7, 2)
_uni = _read("unicode.txt", 8, 0)
BOX = _ascii[0x7F]


def glyph(cp):
    if 0x20 <= cp <= 0x7E:
        return _ascii[cp]
    return _uni.get(cp, BOX)


def on(cp, gx, gy):
    """Whether pixel (gx, gy) of the glyph is set."""
    return (glyph(cp)[gy] >> (7 - gx)) & 1 == 1
