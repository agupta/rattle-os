#!/usr/bin/env python3
"""Checks the demo's PPM against a separate model of the same picture, written here in Python from
the README's description of each operation (not from the Rattle code). Usage: check.py demo.ppm"""
import os, sys

here = os.path.dirname(os.path.abspath(__file__))

def load_font():
    glyphs, code = {}, None
    for line in open(os.path.join(here, "..", "font", "glyphs.txt")):
        line = line.rstrip("\n")
        if not line or (line.startswith("#") and code is None):
            continue
        if line.startswith("= "):
            code = int(line[2:], 16); glyphs[code] = [[False] * 8 for _ in range(2)]
            continue
        glyphs[code].append([ch == "#" for ch in line] + [False])
    for c in glyphs:
        glyphs[c].append([False] * 8)
        assert len(glyphs[c]) == 16
    return glyphs

FONT = load_font()

class Surface:
    def __init__(self, w, h, color):
        self.w, self.h, self.p = w, h, [color] * (w * h)
    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.p[y * self.w + x] = c
    def fill_rect(self, x, y, w, h, c):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, c)
    def blit(self, src, dx, dy):
        for yy in range(src.h):
            for xx in range(src.w):
                self.set(dx + xx, dy + yy, src.p[yy * src.w + xx])
    def glyph(self, x, y, b, fg, bg):
        g = FONT[b] if 0x20 <= b <= 0x7e else FONT[0x7f]
        for gy in range(16):
            for gx in range(8):
                self.set(x + gx, y + gy, fg if g[gy][gx] else bg)
    def text(self, x, y, bs, fg, bg):
        for i, b in enumerate(bs):
            self.glyph(x + 8 * i, y, b, fg, bg)

class Grid:
    def __init__(self, cols, rows):
        self.cols, self.lines, self.col, self.row = cols, [[32] * cols for _ in range(rows)], 0, 0
    def feed(self):
        if self.row + 1 < len(self.lines): self.row += 1
        else: self.lines = self.lines[1:] + [[32] * self.cols]
    def put(self, b):
        if b == 10: self.col = 0; self.feed()
        elif b == 13: self.col = 0
        elif b == 8: self.col = max(self.col - 1, 0)
        elif 32 <= b <= 126:
            self.lines[self.row][self.col] = b
            if self.col + 1 < self.cols: self.col += 1
            else: self.col = 0; self.feed()
    def render(self, s, fg, bg):
        for r, line in enumerate(self.lines):
            for c, b in enumerate(line):
                s.glyph(8 * c, 16 * r, b, fg, bg)

W, H = 1024, 768
BACKGROUND, BAR, TEXT, TERM_BG, TERM_FG = 0x1e2430, 0x3b4252, 0xeceff4, 0x101418, 0x8fe388
SWATCH = [0xbf616a, 0xd08770, 0xebcb8b, 0xa3be8c, 0x88c0d0, 0x5e81ac, 0xb48ead, 0xffffff]

def picture():
    s = Surface(W, H, BACKGROUND)
    s.fill_rect(0, 0, W, 28, BAR)
    s.text(12, 6, b"Rattle OS - gfx demo", TEXT, BAR)
    s.text(W - 8 * 24 - 12, 6, b"1024 x 768, 0x00RRGGBB", TEXT, BAR)
    for i in range(8):
        s.fill_rect(40 + 112 * i, 56, 96, 64, SWATCH[i])
        s.text(40 + 112 * i + 8, 128, b"fill_rect", TEXT, BACKGROUND)
    s.text(40, 168, b"Every pixel here was drawn by code proved against its spec.", TEXT, BACKGROUND)
    s.text(40, 184, b"Rectangles and text are cut at the edges; nothing outside them changes.", 0x88c0d0, BACKGROUND)
    g = Grid(72, 24)
    for chunk in [b"$ hello\nhello, world\n$ fill 8 rectangles\nok\n$ glyphs\n",
                  bytes(range(32, 127)),
                  b"\n\nbackspace: abc\x08\x08XY\n12345\rAB (\\r goes back to the start of the line)\n",
                  b"other bytes, such as \x01\x7f\xff, change nothing\n$ _"]:
        for b in chunk:
            g.put(b)
    term = Surface(72 * 8, 24 * 16, TERM_BG)
    g.render(term, TERM_FG, TERM_BG)
    s.fill_rect(36, 216, 72 * 8 + 8, 24 + 24 * 16 + 4, BAR)
    s.text(44, 222, b"terminal (TextGrid, render)", TEXT, BAR)
    s.blit(term, 40, 240)
    badge = Surface(200, 120, 0x5e81ac)
    badge.fill_rect(8, 8, 184, 104, 0x2e3440)
    badge.text(16, 16, b"blit, cut at", 0xebcb8b, 0x2e3440)
    badge.text(16, 32, b"the corner", 0xebcb8b, 0x2e3440)
    s.blit(badge, W - 120, H - 60)
    s.text(660, 300, b"This line is too long for the screen, so it is cut.", 0xa3be8c, BACKGROUND)
    s.fill_rect(980, 400, 500, 40, 0xbf616a)
    s.text(660, 340, b"draw_text shows other bytes as a box: \x01\x7f\xff", TEXT, BACKGROUND)
    return s

def main():
    data = open(sys.argv[1], "rb").read()
    header = b"P6\n1024 768\n255\n"
    assert data.startswith(header), data[:20]
    body = data[len(header):]
    assert len(body) == W * H * 3, len(body)
    want = picture()
    bad = 0
    for i, p in enumerate(want.p):
        got = (body[3 * i] << 16) | (body[3 * i + 1] << 8) | body[3 * i + 2]
        if got != p:
            if bad < 10:
                print("pixel (%d, %d): got %06x, want %06x" % (i % W, i // W, got, p))
            bad += 1
    print("%d of %d pixels differ" % (bad, W * H))
    sys.exit(1 if bad else 0)

main()
