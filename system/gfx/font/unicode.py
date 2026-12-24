#!/usr/bin/env python3
"""Writes unicode.txt: the 8x16 glyphs of gfx's characters outside ASCII.

Source: the "VGA" 8x16 console fonts of Debian's console-setup (console-setup-linux), read from
/usr/share/consolefonts/*-VGA16.psf.gz on the machine that runs this script (nothing is
downloaded). Those fonts are built from u_vga16.bdf, Copyright (C) 2000, 2001 Dmitry
Bolkhovityanov, under an MIT-style licence (see README.md, "The font"), which permits copying,
modification and redistribution with the copyright and permission notice.

The VGA glyphs stand one pixel row higher than gfx's own ASCII glyphs (capitals on rows 2 to 11
rather than 3 to 12), so each glyph outside the box drawing block is moved down one row (a mark
below on row 15, as in U+0218, shares the new row 15 with row 14). A few characters the fonts lack are
composed here from other glyphs (`compose`), or drawn as pixel patterns (`DRAWN`, block
elements); any other code point of a range that no font has is left out of unicode.txt, and
gen.py gives it the box.

Usage: python3 unicode.py   (rewrites unicode.txt beside it)
"""
import gzip, os, struct

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = "/usr/share/consolefonts"
ORDER = ["Uni2", "Uni1", "Lat2", "Lat15", "Lat38", "Lat7", "CyrSlav", "Greek"]

# The ranges of code points gfx has glyphs for, beyond ASCII (gen.py reads the same list).
RANGES = [
    (0x00A0, 0x017F),  # Latin-1 Supplement, Latin Extended-A
    (0x0384, 0x03CE),  # Greek
    (0x0400, 0x045F),  # Cyrillic
    (0x2010, 0x203E),  # General Punctuation: dashes, quotes, bullet, ellipsis, ...
    (0x20AC, 0x20AC),  # euro sign
    (0x2122, 0x2122),  # trade mark sign
    (0x2190, 0x2195),  # arrows
    (0x2500, 0x259F),  # box drawing, block elements
]


def load(path):
    """A PSF1 or PSF2 font: {code point: 16 row bytes} (first glyph for each code point)."""
    d = gzip.open(path).read()
    m = {}
    if d[:4] == b"\x72\xb5\x4a\x86":
        _, _, hs, _, n, cs, h, w = struct.unpack("<8I", d[:32])
        assert (w, h) == (8, 16), path
        tab = d[hs + n * cs:]
        i = 0
        for g in range(n):
            j = tab.index(b"\xff", i)
            for ch in tab[i:j].split(b"\xfe")[0].decode("utf-8"):
                m.setdefault(ord(ch), d[hs + g * cs: hs + (g + 1) * cs])
            i = j + 1
    else:
        mode, cs = d[2], d[3]
        assert cs == 16, path
        n = 512 if mode & 1 else 256
        tab = d[4 + n * cs:]
        g = i = 0
        while g < n and i + 1 < len(tab):
            u = struct.unpack("<H", tab[i:i + 2])[0]
            i += 2
            if u == 0xFFFF:
                g += 1
            elif u == 0xFFFE:
                while struct.unpack("<H", tab[i:i + 2])[0] != 0xFFFF:
                    i += 2
                i += 2
                g += 1
            else:
                m.setdefault(u, d[4 + g * cs: 4 + (g + 1) * cs])
    return {c: list(v) for c, v in m.items()}


def rows(pattern):
    """16 row bytes from 16 strings of '#' and '.' (bit 7 leftmost)."""
    assert len(pattern) == 16
    return [sum(1 << (7 - i) for i, ch in enumerate(r) if ch == "#") for r in pattern]


def down(g):
    """One row lower; the old rows 14 and 15 share the new row 15."""
    return [0] + g[:14] + [g[14] | g[15]]


def compose(font):
    """Glyphs no source font has, made from others (before moving down)."""
    out = {}
    breve_cap = [0b01101100, 0b00111000]
    # E, I, O with breve: the caron of E, the tilde of I and the macron of O replaced by a breve.
    g = list(font[0x011A]); g[0:3] = breve_cap + [0]; out[0x0114] = g
    g = list(font[0x011B]); g[1:4] = breve_cap + [0]; out[0x0115] = g
    g = list(font[0x0128]); g[0:2] = breve_cap; out[0x012C] = g
    g = list(font[0x0129]); g[2:4] = breve_cap; out[0x012D] = g
    g = list(font[0x014C]); g[0:2] = breve_cap; out[0x014E] = g
    g = list(font[0x014D]); g[2:4] = breve_cap; out[0x014F] = g
    # L and l with a middle dot.
    g = list(font[0x4C]); g[7] |= 0b00000110; out[0x013F] = g
    g = list(font[0x6C]); g[7] |= 0b00000011; out[0x0140] = g
    # 'n: an apostrophe before an n moved right by one column.
    g = [b >> 1 for b in font[0x6E]]; g[2] |= 0b11000000; g[3] |= 0b11000000; g[4] |= 0b10000000
    out[0x0149] = g
    # Long s: f without its bar.
    g = list(font[0x66]); g[6] = font[0x66][7]; out[0x017F] = g
    # IJ and ij ligatures.
    out[0x0132] = rows(["........", "........", "##..####", "##...##.", "##...##.", "##...##.", "##...##.",
                        "##...##.", "##...##.", "##.####.", "##.##.#.", "##..##..", "........", "........",
                        "........", "........"])
    out[0x0133] = rows(["........", "........", "##...##.", "##...##.", "........", "##..###.", "##...##.",
                        "##...##.", "##...##.", "##...##.", "##...##.", "##...##.", ".....##.", "##..##..",
                        ".####...", "........"])
    # Triangular bullet, one dot leader, two dot leader, hyphenation point.
    out[0x2023] = rows(["........", "........", "........", "........", "........", "..#.....", "..##....",
                        "..###...", "..####..", "..###...", "..##....", "..#.....", "........", "........",
                        "........", "........"])
    dot = font[0x2E]
    out[0x2024] = list(dot)
    out[0x2025] = [(b >> 2) | (b << 2) & 0xFF for b in dot]
    out[0x2027] = list(font[0x00B7])
    return out


def blocks():
    """Block elements U+2580..U+259F as pixel patterns (8 wide, 16 high)."""
    out = {}
    full = 0xFF
    def frac(n_rows_from_bottom):
        return [0] * (16 - n_rows_from_bottom) + [full] * n_rows_from_bottom
    for k in range(1, 9):  # lower k/8 blocks: U+2581..U+2588
        out[0x2580 + k] = frac(2 * k)
    for k in range(1, 8):  # left 7/8 .. 1/8 blocks: U+2589..U+258F
        width = 8 - k
        out[0x2588 + k] = [(0xFF << (8 - width)) & 0xFF] * 16
    out[0x2594] = [full, full] + [0] * 14  # upper one eighth
    out[0x2595] = [0x01] * 16  # right one eighth
    tl, tr, bl, br = 1, 2, 4, 8
    quads = {0x2596: bl, 0x2597: br, 0x2598: tl, 0x2599: tl | bl | br, 0x259A: tl | br,
             0x259B: tl | tr | bl, 0x259C: tl | tr | br, 0x259D: tr, 0x259E: tr | bl, 0x259F: tr | bl | br}
    for c, q in quads.items():
        top = (0xF0 if q & tl else 0) | (0x0F if q & tr else 0)
        bot = (0xF0 if q & bl else 0) | (0x0F if q & br else 0)
        out[c] = [top] * 8 + [bot] * 8
    return out


def main():
    font = {}
    for name in ORDER:
        for c, g in load(os.path.join(FONTS, name + "-VGA16.psf.gz")).items():
            font.setdefault(c, g)
    made = compose(font)
    drawn = blocks()
    lines = ["# gfx glyphs outside ASCII, written by unicode.py; do not edit by hand.",
             "# Source: console-setup's VGA 8x16 fonts (u_vga16.bdf, (C) 2000, 2001 Dmitry Bolkhovityanov,",
             "# MIT-style licence; see README.md), moved down one row outside box drawing; glyphs marked",
             "# 'composed' or 'drawn' are made by unicode.py. Each glyph: '= XXXX' (its code point) and",
             "# 16 rows of 8 columns ('#' on)."]
    count = 0
    for lo, hi in RANGES:
        for c in range(lo, hi + 1):
            if c in font:
                g, how = font[c], ""
            elif c in made:
                g, how = made[c], " composed"
            elif c in drawn:
                g, how = drawn[c], " drawn"
            else:
                continue
            if not (0x2500 <= c <= 0x259F):
                g = down(g)
            lines.append("= %04X%s" % (c, how))
            for b in g:
                lines.append("".join("#" if b >> (7 - i) & 1 else "." for i in range(8)))
            count += 1
    open(os.path.join(HERE, "unicode.txt"), "w").write("\n".join(lines) + "\n")
    print("unicode.txt:", count, "glyphs")


if __name__ == "__main__":
    main()
