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
LINK_FG, CODE_FG, ITALIC_FG, MARK_FG, MARK_BG = 0x81a1c1, 0xa3be8c, 0xb48ead, 0x101418, 0x81a1c1
FG = {"title": 0xebcb8b, "subtitle": 0x88c0d0, "body": 0xd8dee9, "bullet": 0xd8dee9,
      "code": 0xa3be8c, "anchor": 0x81a1c1, "gap": 0xd8dee9, "figure": 0xd8dee9}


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
    """The DOCUMENT byte string of src/main.rt (its only escapes are \\xNN and \\\\)."""
    src = open(os.path.join(here, "src", "main.rt")).read()
    body = re.search(r'const DOCUMENT: &\[u8\] = b"(.*?)";\n', src, re.S).group(1)
    assert "\\" not in re.sub(r"\\x[0-9a-f]{2}|\\\\", "", body)
    return re.sub(rb"\\(x[0-9a-f]{2}|\\)",
                  lambda m: b"\\" if m.group(1) == b"\\" else bytes([int(m.group(1)[1:], 16)]), body.encode())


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
        elif line.startswith(b"!> "):   # wave 14: an image, split like a link line
            end_para()
            target, _, alt = line[3:].partition(b" ")
            blocks.append(("image", target, alt))
        elif line.startswith(b"?> "):   # wave 19: a form control, its key and value split the same way
            end_para()
            key, _, value = line[3:].partition(b" ")
            blocks.append(("field", key, value))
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


# ---- Inline mark-up (doc README, "Wave 12"): text becomes cells, each (character, mark) with
# mark = bold + 2 italic + 4 code + 8 link, link 0 or k + 1 for the document's k-th link.
def chars(b):
    """UTF-8 decoded, an ill-formed sequence becoming U+FFFD as Unicode's maximal subparts rule,
    which Python's "replace" follows."""
    return b.decode("utf-8", "replace")


def colour_of(r):
    """A command's colour (wave 25): 2^24 + 0xRRGGBB for exactly six hex digits, else 0."""
    if len(r) == 6 and all(chr(b) in "0123456789abcdefABCDEF" for b in r):
        return (1 << 24) + int(r.decode(), 16)
    return 0


def indent_val(r):
    if r and all(48 <= b <= 57 for b in r):
        return min(int(r.decode()), 999)
    return 0


def link_of_mark(m):
    """A mark's link number (0, or k + 1): 51 bits above the three style bits."""
    return m // 8 % (1 << 51)


def paint_of_mark(m):
    return m >> 54


ATTRS = {}   # inline() leaves the block's attributes here: align, indent, bfg, bbg


def inline(text, links):
    """The cells of a text with mark-up; the targets of its links are appended to `links`. Since
    wave 25 a mark also holds the span's paint (fg, bg, underline, line-through) from bit 54, and
    `\\{CMD}` commands set it and the block's attributes (left in ATTRS)."""
    st = {"out": [], "cur": b"", "b": 0, "i": 0, "c": 0, "link": 0, "mode": 0, "tgt": b"", "seen": False,
          "fg": 0, "bg": 0, "u": 0, "s": 0, "o": 0, "cmd": b""}
    ATTRS.clear()
    ATTRS.update(align=0, indent=0, bfg=0, bbg=0)

    def mark():
        paint = st["fg"] + (st["bg"] << 25) + (st["u"] << 50) + (st["s"] << 51) + (st["o"] << 52)   # wave 47: overline
        return st["b"] + 2 * st["i"] + 4 * st["c"] + 8 * (st["link"] % (1 << 51)) + (paint << 54)

    def apply(cmd):
        if not cmd:
            return
        c, r = cmd[0], cmd[1:]
        key = {102: "fg", 98: "bg"}.get(c)
        if key:
            st[key] = colour_of(r)
        elif c in (70, 66):
            ATTRS["bfg" if c == 70 else "bbg"] = colour_of(r)
        elif c in (117, 85):
            st["u"] = 1 if c == 117 else 0
        elif c in (115, 83):
            st["s"] = 1 if c == 115 else 0
        elif c in (111, 79):                      # wave 47: \{o} / \{O}
            st["o"] = 1 if c == 111 else 0
        elif c in (108, 114, 99):
            ATTRS["align"] = {108: 0, 114: 1, 99: 2}[c]
        elif c == 105:
            ATTRS["indent"] = indent_val(r)

    def close():
        st["out"] += [(ch, mark()) for ch in chars(st["cur"])]
        st["cur"] = b""

    def begin():
        close()
        links.append(st["tgt"])
        st["link"], st["mode"], st["seen"] = len(links), 0, False

    def end_link():
        close()
        if not st["seen"]:
            st["out"] += [(ch, mark()) for ch in chars(st["tgt"])]
        st["link"] = 0

    def put(b):
        st["cur"] += bytes([b])
        st["seen"] = st["seen"] or b not in (32, 9, 13)

    for b in text:
        if st["mode"] == 1:
            if b == 123:
                st["mode"], st["cmd"] = 3, b""
            else:
                put(b)
                st["mode"] = 0
        elif st["mode"] == 3:
            if b == 125:
                close()
                apply(st["cmd"])
                st["mode"] = 0
            elif b == 32:
                put(b)
                st["mode"] = 0
            else:
                st["cmd"] += bytes([b])
        elif st["mode"] == 2:
            if b == 32:
                begin()
            elif b == 93:
                begin()
                end_link()
            else:
                st["tgt"] += bytes([b])
        elif b == 92:
            st["mode"] = 1
        elif b in (42, 95, 96):
            close()
            k = {42: "b", 95: "i", 96: "c"}[b]
            st[k] = 1 - st[k]
        elif b == 91 and st["link"] == 0:
            close()
            st["mode"], st["tgt"] = 2, b""
        elif b == 93 and st["link"] != 0:
            end_link()
        else:
            put(b)
    if st["mode"] == 2:
        begin()
        end_link()
    elif st["link"] == 0:
        close()
    else:
        end_link()
    return st["out"]


# ---- Layout: lines are (style, prefix, text, target, cells); prefix and text are str (code
# points), target is bytes (an old link line's), cells a list of (character, mark).
def words(cells):
    out, cur = [], []
    for cell in cells:
        if cell[0] in " \t\r":
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append(cell)
    if cur:
        out.append(cur)
    return out


def wrap(ws, w):
    """Greedy: a word that fits after a space joins the line; a word wider than w is cut into
    pieces of w on lines of their own; any other word starts a new line. The space between two
    words is a cell with no mark."""
    out, cur = [], []
    for word in ws:
        if len(word) > w:
            if cur:
                out.append(cur)
            cur = []
            out += [word[i:i + w] for i in range(0, len(word), w)]
        elif not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= w:
            cur = cur + [(" ", 0)] + word
        else:
            out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    return out


def field_shown(k, v):
    """A control's text (doc's `field_shown`, README "Form controls"): by its key's first byte."""
    l = k[:1]
    if l == b"t":
        return b"[" + v + b"]"
    if l == b"T":
        return b"[" + v + b"_]"
    if l == b"p":
        return b"[" + b"*" * len(v) + b"]"
    if l == b"P":
        return b"[" + b"*" * len(v) + b"_]"
    if l in (b"s", b"x"):
        return b"<" + v + b">"
    if l == b"c":
        return b"[ ]"
    if l == b"C":
        return b"[x]"
    if l == b"r":
        return b"( )"
    if l == b"R":
        return b"(o)"
    if l == b"o":
        return b"{" + v + b"}"
    return v


def plain(text):
    return [(ch, 0) for ch in text]


def links_of(blocks):
    """The targets of the document's links, in order."""
    links = []
    layout(blocks, 80, links)
    return links


# ---- Runs (wave 31, doc README "Controls in the line of text"): a text block ending with the
# word `\{+}` joins the control after it, a paragraph starting with it joins the control before
# it; a run of joined blocks is laid out as one flow of words, each control one word.
JMARK = b"\\{+} "


def block_text(b):
    if b[0] == "para":
        return b"".join(l + b" " for l in b[1])
    return b[1] + b" "


def joins_next(b):
    if b[0] not in ("heading", "subheading", "para", "item"):
        return False
    t = block_text(b)
    return t[max(len(t) - 6, 0):] == b" " + JMARK or t == JMARK


def joins_prev(b):
    return b[0] == "para" and block_text(b)[:5] == JMARK


def joined(p, b):
    return (joins_next(p) and b[0] == "field") or (p[0] == "field" and joins_prev(b))


def runs(blocks):
    out = []
    for i, b in enumerate(blocks):
        if i > 0 and joined(blocks[i - 1], b):
            out[-1].append(b)
        else:
            out.append([b])
    return out


def layout(blocks, columns, links=None, sizes=None):
    """`sizes` (wave 14, doc's `layout_pics`): image target -> rows of its picture."""
    w = max(columns, 3)
    sizes = sizes or {}
    links = [] if links is None else links
    lines = []

    def line(style, prefix, cells, target=b"", paint=0, indent=0):
        return (style, prefix, "".join(ch for ch, _ in cells), target, cells, paint, indent)

    def placed(style, texts, first, nxt):
        """(wave 25) The block's lines with its attributes (ATTRS, from inline): each prefix is the
        indent (at most w - 3), the marker, then the alignment's spaces in the room left."""
        ind = min(ATTRS["indent"], w - 3)
        room = w - ind - len(first)
        paint = (ATTRS["bfg"] % (1 << 25)) + ((ATTRS["bbg"] % (1 << 25)) << 25)
        out = []
        for i, t in enumerate(texts):
            left = max(room - len(t), 0)
            pad = left // 2 if ATTRS["align"] == 2 else left if ATTRS["align"] == 1 else 0
            out.append(line(style, " " * ind + (first if i == 0 else nxt) + " " * pad, t, b"", paint, ind))
        return out

    def field_cells(b):
        links.append(b"")
        return [(ch, 8 * len(links)) for ch in chars(field_shown(b[1], b[2]))]

    for run in runs(blocks):
        if len(run) > 1:
            # The run's words, at the room of its first block, which styles its lines.
            units, head_attrs = [], None
            for b in run:
                if b[0] == "field":
                    cells = field_cells(b)
                    units += [cells] if cells else []
                    attrs = dict(align=0, indent=0, bfg=0, bbg=0)
                else:
                    text = block_text(b)[:-1] if b[0] != "para" else block_text(b)
                    units += words(inline(text, links))
                    attrs = dict(ATTRS)
                if head_attrs is None:
                    head_attrs = attrs
            ATTRS.clear()
            ATTRS.update(head_attrs)
            ind = min(ATTRS["indent"], w - 3)
            head = run[0][0]
            if head == "item":
                lines += placed("bullet", wrap(units, max(w - 2 - ind, 0)), "- ", "  ")
            else:
                style = {"heading": "title", "subheading": "subtitle"}.get(head, "body")
                lines += placed(style, wrap(units, w - ind), "", "")
            lines.append(("gap", "", "", b"", [], 0))
            continue
        b = run[0]
        kind = b[0]
        if kind == "pre":
            texts = []
            for l in b[1]:
                l = plain(chars(l))
                texts += [l[i:i + w] for i in range(0, len(l), w)] or [[]]
            lines += [line("code", "", t) for t in texts]
        elif kind == "item":
            cells = inline(b[1], links)
            texts = wrap(words(cells), max(w - 2 - min(ATTRS["indent"], w - 3), 0))
            lines += placed("bullet", texts, "- ", "  ")
        elif kind == "link":
            links.append(b[1])
            cells = [(ch, 8 * len(links)) for ch in chars(b[2] or b[1])]
            lines += [line("anchor", "", t, b[1]) for t in wrap(words(cells), w)]
        elif kind == "field":   # wave 19: one link, target empty, its text `field_shown`
            cells = field_cells(b)
            lines += [line("body", "", t) for t in wrap(words(cells), w)]
        elif kind == "image":
            if b[1] in sizes:
                lines += [("figure", "", "", b[1], [], 0)] * sizes[b[1]]
            else:
                label = b"[image: " + b[2] + b"]" if b[2] else b"[image]"
                lines += [line("body", "", t) for t in wrap(words(plain(chars(label))), w)]
        elif kind == "para":
            cells = inline(b"".join(l + b" " for l in b[1]), links)
            texts = wrap(words(cells), w - min(ATTRS["indent"], w - 3))
            lines += placed("body", texts, "", "")
        else:
            cells = inline(b[1], links)
            texts = wrap(words(cells), w - min(ATTRS["indent"], w - 3))
            lines += placed("title" if kind == "heading" else "subtitle", texts, "", "")
        lines.append(("gap", "", "", b"", [], 0))
    return lines


# ---- Pixels.
def line_colours(style, lp):
    """A line's text colour and background: the block's (its paint, wave 25) or the style's."""
    f, b = lp % (1 << 25), (lp >> 25) % (1 << 25)
    fg = f % (1 << 24) if f >= (1 << 24) else FG[style]
    bg = b % (1 << 24) if b >= (1 << 24) else CODE_BG if style == "code" else PAGE
    return fg, bg


def filled(cells):
    """(wave 27, doc's `filled`) The space the layout puts between two words (a space cell with no
    mark) takes the background of the cells on both sides of it if they share one."""
    out = []
    for i, (ch, m) in enumerate(cells):
        if ch == " " and m == 0 and 0 < i < len(cells) - 1:
            pb = (paint_of_mark(cells[i - 1][1]) >> 25) % (1 << 25)
            nb = (paint_of_mark(cells[i + 1][1]) >> 25) % (1 << 25)
            if pb == nb and pb >= (1 << 24):
                m = (pb << 25) << 54
        out.append((ch, m))
    return out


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

    def cells(self, x, y, cells, style, sel=None, lp=0):
        """Cells drawn styled (doc's `cells_px`): bold is the glyph OR its copy one pixel right, a
        link (or, wave 25, an underlined span) is underlined (the cell's bottom row), a struck span
        has row 8 drawn; colours: the mark colours for a cell of the selected link, else the span's
        colour, else link, code, italic, or the line's colour; background: the span's or the line's."""
        lfg, lbg = line_colours(style, lp)
        for i, (ch, m) in enumerate(cells):
            link = link_of_mark(m)
            p = paint_of_mark(m)
            pf, pb = p % (1 << 25), (p >> 25) % (1 << 25)
            if sel is not None and link == sel + 1:
                fg, bg = MARK_FG, MARK_BG
            else:
                bg = pb % (1 << 24) if pb >= (1 << 24) else lbg
                fg = (pf % (1 << 24) if pf >= (1 << 24) else LINK_FG if link else CODE_FG if m // 4 % 2
                      else ITALIC_FG if m // 2 % 2 else lfg)
            under = link > 0 or (p >> 50) % 2 == 1
            strike = (p >> 51) % 2 == 1
            over = (p >> 52) % 2 == 1             # wave 47: the cell's pixel row 0
            c = ord(ch)
            for gy in range(16):
                for gx in range(8):
                    on = (table.on(c, gx, gy) or (m % 2 == 1 and gx > 0 and table.on(c, gx - 1, gy))
                          or (under and gy == 15) or (strike and gy == 8) or (over and gy == 0))
                    self.set(x + 8 * i + gx, y + gy, fg if on else bg)

    def row(self, y, line, sel=None):
        """One laid-out line in the 16-pixel band from y (doc's `band_px`); since wave 25 in the
        block's colours if its line has them; since wave 27 a space between two words with the
        same span background takes it (`filled`), and the columns left of the indent keep the
        style's background."""
        style, prefix, cells = line[0], line[1], line[4]
        lp = line[5] if len(line) > 5 else 0
        ind = line[6] if len(line) > 6 else 0
        fg, bg = line_colours(style, lp)
        self.fill_rect(0, y, self.w, 16, bg)
        self.text(0, y, prefix, fg, bg)
        self.cells(8 * len(prefix), y, filled(cells), style, sel, lp)
        self.fill_rect(0, y, 8 * ind, 16, CODE_BG if style == "code" else PAGE)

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
        page.row(16 * r, lines[r] if r < len(lines) else ("gap", "", "", b"", [], 0))
    s.blit(page, 8, 36)
    return s


def main():
    data = open(sys.argv[1], "rb").read()
    parts = data.split(maxsplit=4)
    if parts[:4] != [b"P6", b"1024", b"768", b"255"] or len(parts[4]) != W * H * 3:
        print("FAIL: not a 1024x768 P6 PPM: %r" % parts[:4])
        sys.exit(1)
    body = parts[4]
    blocks = parse(document())
    links = []
    lines = layout(blocks, COLUMNS, links)
    assert all(len(l[1]) + len(l[2]) <= COLUMNS for l in lines)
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
        # the first row whose first column is a cell of a link (doc's `link_at` at x = 4)
        first = next(links[link_of_mark(l[4][0][1]) - 1] for l in lines[:ROWS] if not l[1] and l[4] and link_of_mark(l[4][0][1]))
        said = "doc: first link %s" % first.decode()
        log = open(sys.argv[2], errors="replace").read()
        if said in log:
            print("log names the first link: %s" % first.decode())
        else:
            print("FAIL: the log lacks %r" % said)
            ok = False
    sys.exit(0 if ok else 1)


main()
