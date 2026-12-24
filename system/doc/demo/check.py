#!/usr/bin/env python3
"""Checks the doc demo's picture against a separate model of it, written here in Python from the
format's description and the specs' rules (docs in system/doc/README.md), not from the Rattle code.

usage: check.py FILE.ppm [LOG]
FILE.ppm is the demo's own PPM (Linux) or a QEMU screendump of /fb (nucleus); both are P6 1024x768.
With LOG, also checks that the serial log names the first link on the screen.
"""
import os, re, sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "..", "gfx", "font"))
sys.dont_write_bytecode = True
import table
W, H = 1024, 768
COLUMNS, ROWS = 126, 45
PAGE, BAR, BAR_TEXT, CODE_BG = 0x101418, 0x3b4252, 0xeceff4, 0x2e3440
FG = {"title": 0xebcb8b, "subtitle": 0x88c0d0, "body": 0xd8dee9, "bullet": 0xd8dee9,
      "code": 0xa3be8c, "anchor": 0x81a1c1, "gap": 0xd8dee9}


def load_font():
    glyphs, code = {}, None
    for line in open(os.path.join(here, "..", "..", "gfx", "font", "glyphs.txt")):
        line = line.rstrip("\n")
        if not line or (line.startswith("#") and code is None):
            continue
        if line.startswith("= "):
            code = int(line[2:], 16)
            glyphs[code] = [[False] * 8 for _ in range(2)]
            continue
        glyphs[code].append([ch == "#" for ch in line] + [False])
    for c in glyphs:
        glyphs[c].append([False] * 8)
        assert len(glyphs[c]) == 16
    return glyphs


FONT = load_font()


def document():
    """The DOCUMENT byte string of src/main.rt (its only escapes are \\xNN)."""
    src = open(os.path.join(here, "src", "main.rt")).read()
    body = re.search(r'const DOCUMENT: &\[u8\] = b"(.*?)";\n', src, re.S).group(1)
    assert "\\" not in re.sub(r"\\x[0-9a-f]{2}", "", body)
    return re.sub(rb"\\x([0-9a-f]{2})", lambda m: bytes([int(m.group(1), 16)]), body.encode())


# ---- The format: lines, and what each starts with.
def parse(text):
    blocks, mode, acc = [], "between", []

    def end_para():
        nonlocal mode, acc
        if mode == "para":
            blocks.append(("para", acc))
        mode, acc = "between", []

    for line in text.split(b"\n"):
        if mode == "pre":
            if line.startswith(b"```"):
                blocks.append(("pre", acc))
                mode, acc = "between", []
            else:
                acc.append(line)
        elif line.startswith(b"```"):
            end_para()
            mode = "pre"
        elif line.startswith(b"# "):
            end_para(); blocks.append(("heading", line[2:]))
        elif line.startswith(b"## "):
            end_para(); blocks.append(("subheading", line[3:]))
        elif line.startswith(b"- "):
            end_para(); blocks.append(("item", line[2:]))
        elif line.startswith(b"=> "):
            end_para()
            target, _, label = line[3:].partition(b" ")
            blocks.append(("link", target, label))
        elif line == b"":
            end_para()
        else:
            mode = "para"
            acc.append(line)
    if mode == "pre":
        blocks.append(("pre", acc))
    else:
        end_para()
    return blocks


# ---- Layout: lines are (style, prefix, text, target); prefix and text are str (code points: each
# block's UTF-8 decoded, an ill-formed sequence becoming U+FFFD as Unicode's maximal subparts
# rule, which Python's "replace" follows), target is bytes.
def chars(b):
    return b.decode("utf-8", "replace")


def words(text):
    return [w for w in re.split(r"[ \t\r]", chars(text)) if w]


def wrap(ws, w):
    """Greedy: a word that fits after a space joins the line; a word wider than w is cut into
    pieces of w on lines of their own; any other word starts a new line."""
    out, cur = [], ""
    for word in ws:
        if len(word) > w:
            if cur:
                out.append(cur)
            cur = ""
            out += [word[i:i + w] for i in range(0, len(word), w)]
        elif not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= w:
            cur += " " + word
        else:
            out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    return out


def layout(blocks, columns):
    w = max(columns, 3)
    lines = []
    for b in blocks:
        kind = b[0]
        if kind == "pre":
            texts = []
            for l in b[1]:
                l = chars(l)
                texts += [l[i:i + w] for i in range(0, len(l), w)] or [""]
            lines += [("code", "", t, b"") for t in texts]
        elif kind == "item":
            texts = wrap(words(b[1]), w - 2)
            lines += [("bullet", "- " if i == 0 else "  ", t, b"") for i, t in enumerate(texts)]
        elif kind == "link":
            texts = wrap(words(b[2] or b[1]), w)
            lines += [("anchor", "", t, b[1]) for t in texts]
        elif kind == "para":
            texts = wrap([x for l in b[1] for x in words(l)], w)
            lines += [("body", "", t, b"") for t in texts]
        else:
            texts = wrap(words(b[1]), w)
            lines += [("title" if kind == "heading" else "subtitle", "", t, b"") for t in texts]
        lines.append(("gap", "", "", b""))
    return lines


# ---- Pixels.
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

    def text(self, x, y, bs, fg, bg):
        """Bytes in gfx's byte font (`draw_text`), or a str in its character font (`draw_chars`)."""
        if isinstance(bs, str):
            for i, c in enumerate(bs):
                for gy in range(16):
                    for gx in range(8):
                        self.set(x + 8 * i + gx, y + gy, fg if table.on(ord(c), gx, gy) else bg)
            return
        for i, b in enumerate(bs):
            g = FONT[b] if 0x20 <= b <= 0x7e else FONT[0x7f]
            for gy in range(16):
                for gx in range(8):
                    self.set(x + 8 * i + gx, y + gy, fg if g[gy][gx] else bg)

    def blit(self, src, dx, dy):
        for yy in range(src.h):
            for xx in range(src.w):
                self.set(dx + xx, dy + yy, src.p[yy * src.w + xx])


def picture(lines):
    s = Surface(W, H, PAGE)
    s.fill_rect(0, 0, W, 28, BAR)
    s.text(8, 6, b"Rattle OS - doc demo: a document laid out at 126 columns", BAR_TEXT, BAR)
    page = Surface(COLUMNS * 8, ROWS * 16, PAGE)
    for r in range(ROWS):   # the view's top is line 0; rows past the last line are empty
        style, prefix, text, _ = lines[r] if r < len(lines) else ("gap", "", "", b"")
        bg = CODE_BG if style == "code" else PAGE
        page.fill_rect(0, 16 * r, page.w, 16, bg)
        page.text(0, 16 * r, prefix + text, FG[style], bg)
    s.blit(page, 8, 36)
    return s


def main():
    data = open(sys.argv[1], "rb").read()
    parts = data.split(maxsplit=4)
    if parts[:4] != [b"P6", b"1024", b"768", b"255"] or len(parts[4]) != W * H * 3:
        print("FAIL: not a 1024x768 P6 PPM: %r" % parts[:4])
        sys.exit(1)
    body = parts[4]
    lines = layout(parse(document()), COLUMNS)
    assert all(len(p) + len(t) <= COLUMNS for _, p, t, _ in lines)
    want = picture(lines)
    bad = 0
    for i, p in enumerate(want.p):
        got = (body[3 * i] << 16) | (body[3 * i + 1] << 8) | body[3 * i + 2]
        if got != p:
            if bad < 10:
                print("pixel (%d, %d): got %06x, want %06x" % (i % W, i // W, got, p))
            bad += 1
    print("%d of %d pixels differ" % (bad, W * H))
    ok = bad == 0
    if len(sys.argv) > 2:
        first = next((l[3] for l in lines[:ROWS] if l[0] == "anchor"), None)
        said = "doc: first link %s" % first.decode()
        log = open(sys.argv[2], errors="replace").read()
        if said in log:
            print("log names the first link: %s" % first.decode())
        else:
            print("FAIL: the log lacks %r" % said)
            ok = False
    sys.exit(0 if ok else 1)


main()
