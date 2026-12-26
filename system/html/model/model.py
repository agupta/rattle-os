#!/usr/bin/env python3
"""An independent model of html's page(): Python's html.parser for the tokens, and the rules of
README.md for the document, printed in doc's text format. Written from the README's rules, not
from the Rattle code or specs. Usage: model.py PAGE.html BASE_URL  (prints the document's text)."""

import os, re, sys
import html
from html.parser import HTMLParser

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "css", "model"))
import css_model  # noqa: E402
from urllib.parse import urljoin

WS = b"\t\n\x0c\r "
BREAK = set("""address article aside blockquote body br caption center dd details dialog dir div dl dt
fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 head header hgroup hr html li main menu nav
ol p pre section summary table tbody td tfoot th thead title tr ul""".split())

# Characters outside ASCII with an obvious ASCII form; every other one becomes "?".
TABLE = {0xA0: " ", 0x202F: " ", 0x2032: "'", 0x2033: '"', 0x2212: "-", 0x2026: "...",
         0x2022: "*", 0xB7: "*", 0xA9: "(c)", 0xAE: "(R)", 0x2122: "(TM)", 0xAB: "<<",
         0xBB: ">>", 0xD7: "x", 0x200B: "", 0xFEFF: "", 0xAD: ""}
for c in range(0x2000, 0x200B):
    TABLE[c] = " "
for c in (0x2018, 0x2019, 0x201A, 0x201B):
    TABLE[c] = "'"
for c in (0x201C, 0x201D, 0x201E):
    TABLE[c] = '"'
for c in range(0x2010, 0x2016):
    TABLE[c] = "-"


def to_ascii(text):
    out = []
    for ch in text:
        o = ord(ch)
        out.append(ch if o < 128 else TABLE.get(o, "?"))
    return "".join(out).encode("ascii")


def words(b):
    ws, w = [], b""
    for c in b:
        if c in WS:
            if w:
                ws.append(w)
            w = b""
        else:
            w += bytes([c])
    if w:
        ws.append(w)
    return ws


def link_target(base, href):
    h = href.encode("utf-8", "surrogateescape")
    h = bytes(c for c in h if c not in b"\t\n\r")
    while h and h[0] <= 32:
        h = h[1:]
    while h and h[-1] <= 32:
        h = h[:-1]
    t = urljoin(base, h.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape")
    return b"".join(bytes([c]) if 33 <= c <= 126 and c != 0x5D else b"%%%02X" % c for c in t)


BOLD = {"b", "strong"}
ITALIC = {"i", "em", "cite", "var"}
CODE = {"code", "kbd", "samp", "tt"}


def esc(items):
    """A word's items as doc text: a byte doc reads as mark-up gets a backslash in front; a mark
    (a bytes object) is written as it is."""
    out = b""
    for c in items:
        if isinstance(c, bytes):
            out += c
        elif c in b"\\*_`[]":
            out += b"\\" + bytes([c])
        else:
            out += bytes([c])
    return out


def cmd(c, body=b""):
    return b"\\{" + c + body + b"}"


def slot_hex(f):
    return b"" if f < 1 << 24 else b"%06X" % ((f - (1 << 24)) % (1 << 24))


def paint_text(p):
    """(Wave 25) A span's paint as doc commands."""
    return (cmd(b"f", slot_hex(p % (1 << 25))) + cmd(b"b", slot_hex((p >> 25) % (1 << 25)))
            + cmd(b"u" if (p >> 50) & 1 else b"U") + cmd(b"s" if (p >> 51) & 1 else b"S")
            + cmd(b"o" if (p >> 52) & 1 else b"O"))   # wave 47: overline


def attr_text(a):
    """(Wave 25) A block's alignment and indent as doc commands; (wave 27) and its background."""
    return (cmd({1: b"r", 2: b"c"}.get(a % 4, b"l")) + cmd(b"i", b"%03d" % min(a // 4 % 1024, 999))
            + cmd(b"B", slot_hex((a >> 12) % (1 << 25))))


def join(ws):
    out = []
    for i, w in enumerate(ws):
        if i:
            out.append(32)
        out += w
    return out


def guard(line):
    if line.startswith((b"```", b"# ", b"## ", b"- ", b"=> ", b"!> ")):
        return b" " + line
    return line


def pre_lines(buf):
    if buf.startswith(b"\n"):
        buf = buf[1:]
    out = []
    for line in buf.split(b"\n"):
        e = line.replace(b"\t", b"    ").replace(b"\r", b" ")
        out.append(b" " + e if e.startswith(b"```") else e)
    return out


CAP = 1114112
# (Wave 31) The join mark.
JOIN = b"\\{+}"
RULE = "\u2500".encode() * 12
DD_MARK = "\u00a0".encode() * 4 + b" "
CONTROLS = {"input", "textarea", "button", "select"}
NEW_START = {"hr", "blockquote", "ul", "ol", "li", "dt", "dd", "tr", "img", "td", "th"}
NEW_END = {"blockquote", "ul", "ol", "tr", "dt", "td", "th"}


def inc(v):
    return v + 1 if v < CAP else v


def qlead(q):
    return b"> " * min(q, 16)


def li_mark(d, v):
    """What leads an item of a list d deep whose entry is v (0 for ul, k + 1 for ol at k)."""
    m = "\u00a0".encode() * 2 * min(d - 1, 16)
    if v == 0:
        return m + (b"" if d == 1 else b"- ")
    return m + str(v - 1).encode() + b". "


def ol_start(attrs):
    vals = [v for (k, v) in attrs if k == "start"]
    if not vals:
        return 1
    v = (vals[0] or "").encode("utf-8", "surrogateescape")
    if not v or not all(48 <= c <= 57 for c in v):
        return 1
    n = 0
    for c in v:
        n = min(n * 10 + c - 48, CAP)
    return n


class Model(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.blocks, self.links, self.lines, self.words, self.word = [], [], [], [], []
        self.kind, self.pre, self.prebuf = 0, False, b""
        self.head = self.title = self.in_a = False
        self.target, self.label = b"", b""
        self.cdata = False
        # Form controls (wave 19): whether a form is open, and how many controls the page's forms have so far.
        self.inform, self.nctl = False, 0
        # Styles asked for by the tags, and those the marks written in this block have on.
        self.want = {"*": False, "_": False, "`": False}
        self.have = {"*": False, "_": False, "`": False}
        # The open link's span is open in this block; a span's close waits for the next byte; the
        # open link has had a span.
        self.span = self.close_pending = self.spanned = False
        # (Wave 25) The paint and block marks asked for by the style pass, and those written.
        self.wp = self.hp = self.wa = self.ha = 0
        # Block context: template/noscript depth, blockquote depth, open lists (0 for ul, k + 1
        # for an ol whose next number is k), the lead still to write, and whether the row has a cell.
        self.hide, self.quote, self.lists, self.lead, self.cell = 0, 0, [], b"", False
        # (Wave 31) The current block follows a control (jp); a control follows it (jn).
        self.jp = self.jn = False

    # The self-closing slash means nothing in HTML: <br/> is one start tag.
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def cut(self):
        if self.word:
            self.words.append(self.word)
        self.word = []

    def end_line(self):
        self.cut()
        if self.words:
            self.lines.append(self.words)
        self.words = []

    def flush(self):
        made = []
        if self.pre:
            if self.prebuf:
                made.append(("pre", pre_lines(self.prebuf)))
        else:
            self.end_line()
            if self.lines:
                flat = esc(join([w for ws in self.lines for w in ws]))
                flat = (JOIN + b" " if self.jp else b"") + flat + (b" " + JOIN if self.jn else b"")
                if self.kind == 1:
                    made.append(("h1", flat))
                elif self.kind == 2:
                    made.append(("h2", flat))
                elif self.kind == 3:
                    made.append(("li", flat))
                else:
                    made.append(("p", ([JOIN] if self.jp else []) + [guard(esc(join(ws))) for ws in self.lines]
                                 + ([JOIN] if self.jn else [])))
            elif self.jp and self.jn:
                made.append(("p", [JOIN]))
        self.blocks += made + self.links
        self.jp = self.jn = False
        self.links, self.lines, self.words, self.word = [], [], [], []
        # Styles end at the end of their block; doc closes spans there, and an open link's span
        # opens again in the next block.
        self.want = {"*": False, "_": False, "`": False}
        self.have = {"*": False, "_": False, "`": False}
        self.span = self.close_pending = False
        self.wp = self.hp = self.wa = self.ha = 0
        self.pre, self.prebuf = False, b""
        if self.in_a:
            self.label += b" "

    def line_break(self):
        if self.pre:
            self.prebuf += b"\n"
        else:
            self.end_line()
            self.jp = self.jp and bool(self.lines)
        if self.in_a:
            self.label += b" "

    def close_link(self):
        if self.in_a:
            if not self.spanned:
                self.links.append(("link", self.target, b" ".join(words(self.label))))
            # A span ends at the end of the word being read, else in front of the next byte.
            if self.span and self.word:
                self.word.append(b"]")
            else:
                self.close_pending = self.span or self.close_pending
            self.span = self.spanned = False
            self.in_a, self.target, self.label = False, b"", b""

    def marks(self):
        """The mark-up to write in front of the next byte shown in a text block."""
        m = [b"]"] if self.close_pending else []
        for k in ("*", "_", "`"):
            if self.want[k] != self.have[k]:
                m.append(k.encode())
        if self.wp != self.hp and self.wp < 1 << 56:
            m.append(paint_text(self.wp))
        if self.wa != self.ha and self.wa < 1 << 56:
            m.append(attr_text(self.wa))
        if self.in_a and not self.span:
            m.append(b"[" + self.target + b" ")
        return m

    def handle_starttag(self, tag, attrs):
        inform, nctl = self.inform, self.nctl
        if tag == "form":
            self.inform = True
        elif tag in CONTROLS and self.inform:
            self.nctl += 1
        if tag in CONTROLS and not self.hide and not self.cdata:
            self.control(tag, attrs, inform, nctl)
            return
        if tag in ("script", "style"):
            self.cdata = True
            return
        if tag in ("template", "noscript"):
            self.hide = inc(self.hide)
            return
        if self.hide:
            if tag == "a":
                self.close_link()
            return
        if tag in NEW_START:
            self.new_start(tag, attrs)
            return
        if tag == "a":
            self.close_link()
            hrefs = [v for (k, v) in attrs if k == "href"]
            if hrefs:
                self.in_a, self.target, self.label = True, link_target(self.base, hrefs[0] or ""), b""
        elif tag == "br":
            self.line_break()
        elif tag in BREAK:
            self.flush()
            self.kind = {"h1": 1, "h2": 2, "h3": 2, "h4": 2, "h5": 2, "h6": 2, "li": 3, "title": 1}.get(tag, 0)
            if tag == "head":
                self.head = True
            elif tag == "body":
                self.head = False
            elif tag == "title":
                self.title = True
            elif tag == "pre":
                self.pre = True
        else:
            self.style(tag, True)
        if tag in BREAK and tag != "br":
            self.lead = qlead(self.quote)

    def block(self, kind=0, lead=None):
        self.flush()
        self.kind = kind
        self.lead = qlead(self.quote) if lead is None else lead

    def cell_start(self):
        if self.cell:
            self.text(b" | ")
        self.cell = True

    def new_start(self, tag, attrs):
        if tag == "hr":
            self.block()
            self.text(RULE)
            self.block()
        elif tag == "blockquote":
            self.quote = inc(self.quote)
            self.block()
        elif tag == "ul":
            self.lists.append(0)
            self.block()
        elif tag == "ol":
            self.lists.append(ol_start(attrs) + 1)
            self.block()
        elif tag == "li":
            if not self.lists:
                self.block(3)
            else:
                d, v = len(self.lists), self.lists[-1]
                self.lists[-1] = 0 if v == 0 else inc(v)
                self.block(3 if v == 0 and d == 1 else 0, qlead(self.quote) + li_mark(d, v))
        elif tag == "dt":
            self.block()
            self.style("b", True)
        elif tag == "dd":
            self.block(0, qlead(self.quote) + DD_MARK)
        elif tag == "tr":
            self.block()
            self.cell = False
        elif tag == "img":
            alts = [v for (k, v) in attrs if k == "alt"]
            srcs = [v for (k, v) in attrs if k == "src"]
            if srcs:
                # An image with an address (wave 14): a block of its own, after a block boundary.
                if not self.head or self.title:
                    self.block()
                    a = (alts[0] or "").encode("utf-8", "surrogateescape") if alts else b""
                    self.blocks.append(("img", link_target(self.base, srcs[0] or ""), b" ".join(words(a))))
            elif alts:
                a = (alts[0] or "").encode("utf-8", "surrogateescape")
                if any(c not in WS for c in a):
                    self.text(b"[image: " + a + b"]")
        elif tag == "td":
            self.cell_start()
        else:
            self.cell_start()
            self.style("b", True)

    def style(self, tag, on):
        for names, k in ((BOLD, "*"), (ITALIC, "_"), (CODE, "`")):
            if tag in names:
                # A style shown ends at the end of the word being read, if any.
                if not on and self.have[k] and self.word:
                    self.word.append(k.encode())
                    self.have[k] = False
                self.want[k] = on

    def control(self, tag, attrs, inform, nctl):
        # A control: a block boundary, then (in a form, not hidden, among the first 10000) a field
        # block: its kind letter and number, and its value on one line.
        if self.head and not self.title:
            return
        def first(name):
            vs = [v for (k, v) in attrs if k == name]
            return (vs[0] or "").encode("utf-8", "surrogateescape") if vs else b""
        t = first("type").lower()
        checked = any(k == "checked" for (k, v) in attrs)
        # Wave 21: a textarea's value is its text, a select's options and the one chosen, a
        # button's text (all from the attributes `merge` added: specs/Forms.antt).
        value = first(" t") if tag == "textarea" else first("value")
        opts, pick = [], 0
        if tag == "select":
            last, chosen = b"", None
            for (k, v) in attrs:
                v = (v or "").encode("utf-8", "surrogateescape")
                if k == " v":
                    last = v
                elif k in (" o", " O"):
                    if k == " O" and chosen is None:
                        chosen = len(opts)
                    opts.append((v, last))
            pick = chosen or 0
        elif tag == "button":
            opts = [(first(" t"), first("value"))]
        shown = value if not opts else (opts[pick][0] if pick < len(opts) else b"")
        tail = b""
        if tag == "input":
            if t in (b"", b"text", b"search", b"password"):
                letter = b"p" if t == b"password" else b"t"
            elif t == b"hidden":
                letter = b"h"
            elif t == b"checkbox":
                letter = b"C" if checked else b"c"
            elif t == b"radio":
                letter = b"R" if checked else b"r"
            elif t == b"reset":
                letter = b"x"
            else:
                letter = b"s" if t == b"submit" else b"v"
        elif tag == "button":
            letter = b"s" if t in (b"", b"submit") else b"x" if t == b"reset" else b"v"
        elif tag == "select":
            letter, tail = b"o", b"%04d" % (pick % 10000)
        else:
            letter = b"t"
        # (Wave 31) A control with a field block joins the text before it in its block (or the
        # control before it), and the text after it; the lead is dropped either way.
        if inform and nctl < 10000 and letter != b"h":
            self.jn = self.jp or bool(self.lines or self.words or self.word)
            self.block(0, b"")
            self.jp = True
            self.blocks.append(("field", letter + b"%04d" % nctl + tail, shown.replace(b"\n", b" ")))
        else:
            self.block(0, b"")

    def handle_endtag(self, tag):
        if tag == "form":
            self.inform = False
        if tag in ("script", "style"):
            self.cdata = False
            return
        if tag in ("template", "noscript"):
            self.hide = max(self.hide - 1, 0)
            return
        if self.hide:
            return
        if tag in NEW_END:
            if tag == "blockquote":
                self.quote = max(self.quote - 1, 0)
                self.block()
            elif tag in ("ul", "ol"):
                self.lists = self.lists[:-1]
                self.block()
            elif tag == "tr":
                self.block()
                self.cell = False
            elif tag == "dt":
                self.style("b", False)
                self.block()
            elif tag == "th":
                self.style("b", False)
            return
        if tag == "a":
            self.close_link()
        elif tag == "br":
            self.line_break()
        elif tag in BREAK:
            self.flush()
            self.kind = 0
            if tag == "head":
                self.head = False
            elif tag == "title":
                self.title = False
        else:
            self.style(tag, False)
        if tag in BREAK and tag != "br":
            self.lead = qlead(self.quote)

    def handle_data(self, data):
        if self.cdata or self.hide:
            return
        self.text(data.encode("utf-8", "surrogateescape"))

    def raw(self, a):
        """The builder's own bytes (a lead): no marks in front."""
        if self.pre:
            self.prebuf += a
        else:
            for c in a:
                if c in WS:
                    self.cut()
                else:
                    self.word.append(c)

    def text(self, a):
        if self.head and not self.title:
            return
        if any(c not in WS for c in a):
            self.raw(self.lead)
            self.lead = b""
        if self.pre:
            self.prebuf += a
        else:
            m = self.marks()
            written = not m
            for c in a:
                if c in WS:
                    self.cut()
                else:
                    self.word += m + [c]
                    m, written = [], True
            if written:
                self.close_pending = False
                self.have = dict(self.want)
                self.hp, self.ha = self.wp, self.wa
                self.span = self.in_a
                self.spanned = self.spanned or self.in_a
        if self.in_a:
            self.label += a

    def document(self):
        self.close()
        self.close_link()
        self.flush()
        return self.blocks


def render(blocks):
    out = b""
    for b in blocks:
        if b[0] == "h1":
            out += b"# " + b[1] + b"\n\n"
        elif b[0] == "h2":
            out += b"## " + b[1] + b"\n\n"
        elif b[0] == "li":
            out += b"- " + b[1] + b"\n\n"
        elif b[0] == "p":
            out += b"".join(l + b"\n" for l in b[1]) + b"\n"
        elif b[0] == "pre":
            out += b"```\n" + b"".join(l + b"\n" for l in b[1]) + b"```\n\n"
        elif b[0] == "field":
            out += b"?> " + b[1] + (b" " + b[2] if b[2] else b"") + b"\n\n"
        elif b[0] == "img":
            out += b"!> " + b[1] + (b" " + b[2] if b[2] else b"") + b"\n\n"
        else:
            out += b"=> " + b[1] + (b" " + b[2] if b[2] else b"") + b"\n\n"
    return out


class Recorder(HTMLParser):
    """The parser's events, in order, for `merge`.

    (Wave 55) html's tokenizer reads `title` and `textarea` as RCDATA (text, references replaced,
    no tags), `xmp` as RAWTEXT shown as text, and `iframe`, `noembed`, `noframes` as RAWTEXT kept
    as a comment (not shown); html.parser reads only `script` and `style` so. The recorder makes
    it read all of them raw (its CDATA mode) and replaces the references of RCDATA itself."""

    CDATA_CONTENT_ELEMENTS = ("script", "style", "title", "textarea", "xmp", "iframe", "noembed", "noframes")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.events = []

    def handle_starttag(self, tag, attrs):
        self.events.append(("start", tag, list(attrs)))

    def handle_startendtag(self, tag, attrs):
        self.events.append(("startend", tag, list(attrs)))

    def handle_endtag(self, tag):
        self.events.append(("end", tag))

    def handle_data(self, data):
        raw = self.cdata_elem
        if raw in ("iframe", "noembed", "noframes"):
            return
        if raw in ("title", "textarea"):
            data = html.unescape(data)
        self.events.append(("data", data))


CONTENT = ("select", "textarea", "button")


def content_attrs(n, rest):
    """Wave 21 (specs/Forms.antt `content_of`, `content_attrs`): control n's content read from the
    events after its start tag up to its end tag."""
    c = {"done": False, "out": [], "inopt": False, "sel": False, "hasval": False, "val": "", "text": ""}

    def flush():
        if not c["inopt"]:
            return list(c["out"])
        return c["out"] + [(" v", c["val"] if c["hasval"] else c["text"]), (" O" if c["sel"] else " o", c["text"])]

    for ev in rest:
        if ev[0] in ("start", "startend"):
            if not (c["done"] or n != "select" or ev[1] != "option"):
                c["out"] = flush()
                c["inopt"] = True
                c["sel"] = any(k == "selected" for (k, v) in ev[2])
                vs = [v for (k, v) in ev[2] if k == "value"]
                c["hasval"] = bool(vs)
                c["val"] = (vs[0] or "") if vs else ""
                c["text"] = ""
        elif ev[0] == "end":
            if not c["done"]:
                if ev[1] == n:
                    c["out"], c["done"], c["inopt"] = flush(), True, False
                elif n == "select" and ev[1] == "option":
                    c["out"], c["inopt"] = flush(), False
        elif ev[0] == "data":
            if not (c["done"] or (n == "select" and not c["inopt"])):
                c["text"] += ev[1]
    return flush() if n == "select" else [(" t", c["text"])]


def merge(events):
    """Wave 21 (specs/Forms.antt `mg`): inside a form, a select's, textarea's or button's content
    read into its start tag, and its text dropped."""
    out, inf, inc, cn = [], False, False, ""
    for i, ev in enumerate(events):
        if ev[0] in ("start", "startend"):
            merges = not inc and inf and ev[1] in CONTENT
            out.append((ev[0], ev[1], ev[2] + content_attrs(ev[1], events[i + 1:])) if merges else ev)
            inf = inf or ev[1] == "form"
            if merges:
                inc, cn = True, ev[1]
        elif ev[0] == "end":
            out.append(ev)
            inf = inf and ev[1] != "form"
            inc = inc and ev[1] != cn
        elif not inc:
            out.append(ev)
    return out


# ---- Style sheets (wave 23): a small CSS model of its own, for pages whose elements nest
# properly (every element closed by its own end tag, no block inside an inline element). It reads
# `<style>` sheets and `style` attributes with type, class, id and descendant selectors,
# specificity and order (a style attribute over every sheet), and gives the builder after each
# tag `<b>`/`</b>`, `<i>`/`</i>`, `<code>`/`</code>` for the innermost open element, `<template>`
# and `</template>` around what `display: none` hides, and `<h1>`/`<h2>` after a large p or div.

UA = ("b,strong,th,dt{font-weight:bold}i,em,cite,var{font-style:italic}code,kbd,samp,tt,pre{white-space:pre}a{color:transparent}"
      "address,article,aside,blockquote,center,dd,details,dialog,dir,div,dl,dt,fieldset,figcaption,figure,footer,"
      "h1,h2,h3,h4,h5,h6,header,hgroup,main,menu,nav,ol,p,section,summary,ul{display:block}li{display:list-item}"
      "ul,menu,dir{list-style-type:disc}ol{list-style-type:decimal}")
VOID = ("br", "img", "input", "hr", "meta", "link", "wbr", "area", "base", "col", "embed", "param", "source", "track")

# (Wave 37) The cascade is css's own model (`system/css/model/css_model.py`: its sheet reader,
# selector matching and `computed_ua`, the first sheet the user agent's origin). (Wave 42) With
# each element's kin: its element siblings before it, nearest first (at most 32), and its
# parent's final element child count, which a first run over the same events counts. A style is
# css_model's dict; the names this model used before are kept as aliases.


def alias(st):
    st = dict(st)
    st["font-weight"], st["font-style"], st["white-space"], st["font-size"] = (st["weight"], st["italic"],
                                                                                st["white_space"], st["size"])
    return st


INITIAL = alias(dict(css_model.initial(), color=1))   # (wave 27) the root's parent: no colour (`sy_root`)


def slot(c):
    """(wave 27) 1 is the root's no-colour (html's `sy_root`); a page's black is shown."""
    return 0 if c in (0, 1) else (1 << 24) + c % (1 << 24)


def paint_of(stack):
    """(Wave 25) The span paint and the block's alignment and indent for the innermost open element."""
    top = stack[-1][1] if stack else INITIAL
    bg = 0
    for el, st, *_ in reversed(stack):
        if el[0] in ("html", "body"):
            break
        if st["background"] != 0:
            bg = slot(st["background"])
            break
    bbg = 0   # (wave 27) the innermost block element's background, past those without one
    for el, st, *_ in reversed(stack):
        if el[0] in ("html", "body"):
            break
        if el[0] in BREAK and st["background"] != 0:
            bbg = slot(st["background"])
            break
    ind = 0
    for _, st, *_ in reversed(stack):
        ind = min(ind + st["margin_left"] + st["padding_left"], 8000)
    pv = slot(top["color"]) + (bg << 25) + ((top["lines"] & 1) << 50) + (((top["lines"] >> 2) & 1) << 51) \
        + (((top["lines"] >> 1) & 1) << 52)   # wave 47: overline, bit 2 of lines
    al = top["align"] if top["align"] in (1, 2) else 0
    return pv, al + 4 * min(ind // 8, 999) + (bbg << 12)


def has_css(events):
    return any(ev[0] in ("start", "startend") and (ev[1] == "style" or any(k == "style" for k, _ in ev[2]))
               for ev in events)


def is_slink(ev):
    """(wave 27) `<link rel=stylesheet href=...>`, the rel in any case."""
    if ev[0] not in ("start", "startend") or ev[1] != "link":
        return False
    d = dict(reversed(ev[2]))
    return (d.get("rel") or "").lower() == "stylesheet" and any(k == "href" for k, _ in ev[2])


def sheet_links(events):
    return [dict(reversed(ev[2]))["href"] or "" for ev in events if is_slink(ev)]


def sheet_imports(events, ext=()):
    """(Wave 42) html's sheet_imports: for each page sheet in document order (style elements, and
    linked sheets with a text in ext), its @import addresses, each with 0 (a style element: relative
    to the page) or k + 1 (linked sheet k, relative to that sheet's address)."""
    out, prev, ext, k = [], None, list(ext), 0
    for ev in events:
        if prev is not None and prev[0] == "start" and prev[1] == "style" and ev[0] == "data":
            out += [(0, u) for u in css_model.imports(ev[1].encode("utf-8", "surrogateescape"))]
        if is_slink(ev):
            k += 1
            if ext:
                out += [(k, u) for u in css_model.imports(ext.pop(0).encode("utf-8", "surrogateescape"))]
        prev = ev
    return out


# ---- (Wave 37) Properties written into the builder's tokens (html's specs/Style.antt, wave 37)

NBSP = "\u00a0"
RN_NAMES = set("""address article aside blockquote center dd details dialog dir div dl dt fieldset figcaption
figure footer h1 h2 h3 h4 h5 h6 header hgroup main menu nav ol p section summary ul li""".split())
HWS = "\t\n\x0c\r "


def case(t, x):
    out, st = [], True
    for ch in x:
        if ch.isascii() and ch.isalpha() and (t == 1 or (t == 3 and st)):
            ch = ch.upper()
        elif ch.isascii() and ch.isalpha() and t == 2:
            ch = ch.lower()
        out.append(ch)
        st = ch in HWS
    return "".join(out)


def hide_text(x):
    return "".join(ch if ch in HWS else NBSP for ch in x)


def nowrap(x):
    out, pend, seen = [], False, False
    for ch in x:
        if ch in HWS:
            if seen:
                pend = True
            else:
                out.append(ch)
        else:
            if pend:
                out.append(NBSP)
            out.append(ch)
            pend, seen = False, True
    return "".join(out) + (" " if pend else "")


def lines(w, x):
    toks, line, st = [], [], True
    for ch in x:
        if ch == "\n":
            toks += [("data", "".join(line)), ("start", "br", [])]
            line, st = [], True
        elif ch in HWS and w == 3:
            line.append(NBSP if st else " ")
            st = True
        else:
            line.append(ch)
            st = ch in HWS
    return toks + [("data", "".join(line))]


def text_toks(st, x):
    z = case(st["transform"], x)
    if st["visibility"] == 1:
        z = hide_text(z)
    w = st["white_space"]
    if w == 2:
        return [("data", nowrap(z))]
    if w in (3, 4):
        return lines(w, z)
    return [("data", z)]


def inl(n, st):
    return n in RN_NAMES and st["display"] == 0


def rename(n, st):
    if inl(n, st):
        return "span"
    if n == "li" and (st["display"] == 1 or st["list_style"] == 2):
        return "p"
    if n in ("ul", "menu", "dir") and st["list_style"] == 1:
        return "ol"
    if n == "ol" and st["list_style"] == 0:
        return "ul"
    return n


def blocky(n, st):
    return (n in BREAK and not inl(n, st)) or st["display"] in (1, 2)


def space(px):
    k = (px + 8) // 16
    if k < 3:
        return []
    out = [("start", "p", []), ("data", NBSP)]
    for _ in range(k - 3):
        out += [("start", "br", []), ("data", NBSP)]
    return out + [("start", "p", [])]


def bctl(n):
    return n in CONTROLS or n not in BREAK


def css_pass(events, ext=(), width=1008, imps=()):
    """(Wave 42) Two runs: the first counts every element's children (by its number), the second
    gives each element its parent's final count."""
    counts = {}
    css_run(events, ext, counts, {}, width, imps)
    return css_run(events, ext, {}, counts, width, imps)


def css_run(events, ext, fin, counts, width=1008, imps=()):
    def sheet(text):
        """(Wave 42) Read for a text column `width` CSS pixels wide."""
        return css_model.parse_vw(text.encode("utf-8", "surrogateescape"), width)
    sheets, prev = [sheet(UA)], None
    ext = list(ext)
    imps = list(imps)

    def add(text):
        """(Wave 42) A page sheet, after the sheets its @import rules name (the next texts of imps)."""
        n = len(css_model.imports(text.encode("utf-8", "surrogateescape")))
        for t in imps[:n]:
            sheets.append(sheet(t))
        del imps[:n]
        sheets.append(sheet(text))
    for ev in events:
        if prev is not None and prev[0] == "start" and prev[1] == "style" and ev[0] == "data":
            add(ev[1])
        if is_slink(ev) and ext:   # (wave 27) each linked sheet takes the next text
            add(ext.pop(0))
        prev = ev
    # stack: [el, style, cel, kids, kin, id, sibs, env], innermost last; el = (tag, classes, id) as before
    out, stack, hide, shown_hidden, top_kids, top_sibs, nid = [], [], 0, False, [0], [[]], [0]

    def cel_of(tag, attrs, index):
        d = dict(reversed(attrs))
        enc = lambda v: (v or "").encode("utf-8", "surrogateescape")
        return (enc(tag), enc(d.get("id")), enc(d.get("class")).split(), [(enc(k), enc(v)) for k, v in attrs], index)

    def bump(st, tag, attrs):
        """Count a new child of the innermost open element; return its index and kin."""
        if st:
            i, sibs, cnt = st[-1][3], st[-1][6], counts.get(st[-1][5], 0)
            st[-1][3] += 1
            fin[st[-1][5]] = st[-1][3]
            st[-1][6] = [cel_of(tag, attrs, i)] + sibs[:32]
        else:
            i, sibs, cnt = top_kids[0], top_sibs[0], counts.get("top", 0)
            top_kids[0] += 1
            fin["top"] = top_kids[0]
            top_sibs[0] = [cel_of(tag, attrs, i)] + sibs[:32]
        return i, (sibs[:32], cnt)

    def style_env(tag, attrs, st, index, kin):
        """(Wave 42) The element's style and its custom properties (css_model env_k, from the parent's)."""
        path = [cel_of(tag, attrs, index)] + [e[2] for e in reversed(st)]
        kins = [kin] + [e[4] for e in reversed(st)]
        inline, its = css_model.parse_inline_v(((dict(reversed(attrs)).get("style")) or "").encode("utf-8", "surrogateescape"))
        env = css_model.env_k(sheets, path, kins, its, inline, st[-1][7] if st else [])
        return alias(css_model.computed_v(sheets, path, kins, its, inline, st[-1][1] if st else INITIAL, env)), env

    def style_of(tag, attrs, st, index, kin):
        return style_env(tag, attrs, st, index, kin)[0]

    def par():
        return stack[-1][1] if stack else INITIAL

    def innermost(tag):
        return hide == 0 and stack and stack[-1][0][0] == tag

    def content(e):
        c = css_model.content_v(sheets, [x[2] for x in reversed(stack)], [x[4] for x in reversed(stack)], e,
                                stack[-1][7] if stack else [])
        return None if c is None else c.decode("utf-8", "surrogateescape")

    for ev in events:
        kind, tag = ev[0], (ev[1] if ev[0] != "data" else None)
        if kind == "data":
            out += text_toks(par(), ev[1])
            continue
        was_dn = shown_hidden
        # before the token: generated ::after content, the end tag's name, the bottom margin
        ending = kind == "end" and innermost(tag)
        after = []
        if ending and not was_dn:
            c = content(2)
            if c is not None:
                after = text_toks(par(), c)
        ename = "span" if ending and inl(tag, par()) else tag
        mbv = space(par()["margin_bottom"]) if ending and not was_dn and blocky(tag, par()) else []
        vh = False
        # (wave 31) the end of a non-void control (wave 37: any element the builder makes no block
        # of) with display: block or list-item, still innermost
        ve = (kind == "end" and bctl(tag) and tag not in VOID and innermost(tag) and par()["display"] in (1, 2))
        vstyle = None
        if kind in ("start", "startend") and tag in ("template", "noscript"):
            hide += 1
        elif kind == "end" and tag in ("template", "noscript"):
            hide = max(hide - 1, 0)
        elif hide:
            pass
        elif kind in ("start", "startend"):
            i, kin = bump(stack, tag, ev[2])
            if tag in VOID:
                vstyle = style_of(tag, ev[2], stack, i, kin)
                vh = vstyle["display"] == 3
            else:
                sty, env = style_env(tag, ev[2], stack, i, kin)
                stack.append([el_of(tag, ev[2]), sty, cel_of(tag, ev[2], i), 0, kin, nid[0], [], env])
                nid[0] += 1
        elif kind == "end":
            names = [e[0][0] for e in stack]
            if tag in names:
                del stack[len(names) - 1 - names[::-1].index(tag):]
        vh = vh and not shown_hidden
        now_hidden = any(e[1]["display"] == 3 for e in stack)
        vb = False
        if kind in ("start", "startend") and bctl(tag) and not hide:
            d = vstyle["display"] if tag in VOID and vstyle is not None else (par()["display"])
            vb = d in (1, 2)
        opened = kind in ("start", "startend") and innermost(tag)
        if vh:
            out.append(("start", "template", []))
        if vb:
            out.append(("start", "p", []))
        if opened and not now_hidden and blocky(tag, par()):
            out += space(par()["margin_top"])
        out += after
        if kind in ("start", "startend"):
            out.append((kind, rename(tag, par()) if opened else tag, ev[2]))
        elif kind == "end":
            out.append(("end", ename))
        else:
            out.append(ev)
        if (vb and tag in VOID) or ve:
            out.append(("start", "p", []))
        out += mbv
        if vh:
            out.append(("end", "template"))
        if now_hidden != shown_hidden:
            out.append(("start", "template", []) if now_hidden else ("end", "template"))
        shown_hidden = now_hidden
        top = par()
        if kind in ("start", "startend") and tag in ("p", "div") and stack and stack[-1][0][0] == tag and top["font-size"] >= 5:
            out.append(("start", "h1" if top["font-size"] >= 6 else "h2", []))
        for on, name in ((top["font-weight"] >= 600, "b"), (top["font-style"] != 0, "i"), (top["white-space"] == 1, "code")):
            out.append(("start", name, []) if on else ("end", name))
        out.append(("paint",) + paint_of(stack))
        if opened and not now_hidden:
            c = content(1)
            if c is not None:
                out += text_toks(par(), c)
    return out


def el_of(tag, attrs):
    d = dict(reversed(attrs))
    return (tag, (d.get("class") or "").split(), d.get("id") or "")


def links_of(html_bytes):
    """(wave 27) The targets of the page's linked sheets, in document order."""
    r = Recorder()
    r.feed(html_bytes.decode("utf-8", "surrogateescape"))
    r.close()
    return [t.encode("utf-8", "surrogateescape") for t in sheet_links(merge(r.events))]


def imports_of(html_bytes, ext=()):
    """(Wave 42) html's page_sheet_imports: (source, address) of each @import of the page's sheets."""
    r = Recorder()
    r.feed(html_bytes.decode("utf-8", "surrogateescape"))
    r.close()
    ext = [e.decode("utf-8", "surrogateescape") if isinstance(e, bytes) else e for e in ext]
    return [(k, u) for k, u in sheet_imports(merge(r.events), ext)]


def page(html_bytes, base, ext=(), columns=126, imps=()):
    """(Wave 42) `columns`: the text column's width in cells (html's `page_c`; 8 CSS px a cell)."""
    r = Recorder()
    r.feed(html_bytes.decode("utf-8", "surrogateescape"))
    r.close()
    m = Model(base)
    evs = merge(r.events)
    ext = [e.decode("utf-8", "surrogateescape") if isinstance(e, bytes) else e for e in ext]
    imps = [e.decode("utf-8", "surrogateescape") if isinstance(e, bytes) else e for e in imps]
    if has_css(r.events) or ext:
        evs = css_pass(evs, ext, 8 * min(columns, 536870911), imps)
    for ev in evs:
        if ev[0] == "start":
            m.handle_starttag(ev[1], ev[2])
        elif ev[0] == "startend":
            m.handle_startendtag(ev[1], ev[2])
        elif ev[0] == "end":
            m.handle_endtag(ev[1])
        elif ev[0] == "paint":
            m.wp, m.wa = ev[1], ev[2]
        else:
            m.handle_data(ev[1])
    return render(m.document())


if __name__ == "__main__":
    sys.stdout.buffer.write(page(open(sys.argv[1], "rb").read(), sys.argv[2]))
