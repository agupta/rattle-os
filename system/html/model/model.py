#!/usr/bin/env python3
"""An independent model of html's page(): Python's html.parser for the tokens, and the rules of
README.md for the document, printed in doc's text format. Written from the README's rules, not
from the Rattle code or specs. Usage: model.py PAGE.html BASE_URL  (prints the document's text)."""

import os, re, sys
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
            + cmd(b"u" if (p >> 50) & 1 else b"U") + cmd(b"s" if (p >> 51) & 1 else b"S"))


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
    """The parser's events, in order, for `merge`."""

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

UA = "b,strong,th,dt{font-weight:bold}i,em,cite,var{font-style:italic}code,kbd,samp,tt,pre{white-space:pre}a{color:transparent}"
VOID = ("br", "img", "input", "hr", "meta", "link", "wbr", "area", "base", "col", "embed", "param", "source", "track")
SIZES = {"xx-small": 0, "x-small": 1, "small": 2, "medium": 3, "large": 4, "x-large": 5, "xx-large": 6, "xxx-large": 7}
INHERITED = ("font-weight", "font-style", "white-space", "font-size")


def css_decls(text):
    out = []
    for d in text.split(";"):
        if ":" in d:
            k, v = d.split(":", 1)
            out.append((k.strip().lower(), v.strip().lower()))
    return out


def css_rules(text, order0, origin=1):
    """Selectors this model does not read (child combinators, pseudo-elements) are skipped: the
    corpus has them only with properties the builder does not show."""
    rules = []
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    for part in text.split("}"):
        if "{" not in part:
            continue
        sels, body = part.split("{", 1)
        for sel in sels.split(","):
            comps = []
            child = False
            for c in sel.replace(">", " > ").split():
                if c == ">":
                    child = True
                    continue
                m = re.fullmatch(r"([a-z0-9]*|\*)((?:[.#][-_a-zA-Z0-9]+)*)", c)
                if m is None or (not m.group(1) and not m.group(2)):
                    comps = []
                    break
                if m.group(1) == "*":   # (wave 27) the universal selector: any tag, no specificity
                    m = re.fullmatch(r"()((?:[.#][-_a-zA-Z0-9]+)*)", c[1:])
                tag, rest = m.group(1), re.findall(r"[.#][-_a-zA-Z0-9]+", m.group(2))
                comps.append((tag, [r[1:] for r in rest if r[0] == "."], [r[1:] for r in rest if r[0] == "#"], child))
                child = False
            if not comps:
                continue
            spec = (sum(len(c[2]) for c in comps), sum(len(c[1]) for c in comps), sum(1 for c in comps if c[0]))
            rules.append((comps, (origin,) + spec, order0 + len(rules), css_decls(body)))
    return rules


def css_match1(comp, el):
    tag, classes, ids = comp[0], comp[1], comp[2]
    return (not tag or tag == el[0]) and all(c in el[1] for c in classes) and all(i == el[2] for i in ids)


def css_match(comps, path):
    """path innermost first; the last compound must match path[0], the others ancestors in order
    (a compound after `>` its parent)."""
    if not path or not css_match1(comps[-1], path[0]):
        return False
    if len(comps) == 1:
        return True
    if comps[-1][3]:
        return css_match(comps[:-1], path[1:])
    return any(css_match(comps[:-1], path[i:]) for i in range(1, len(path)))


def css_value(k, v, par):
    if k == "font-weight":
        return {"bold": 700, "normal": 400}.get(v, int(v) if v.isdigit() else par)
    if k == "font-style":
        return {"italic": 1, "oblique": 2, "normal": 0}.get(v, par)
    if k == "white-space":
        return 1 if v in ("pre", "pre-wrap") else 0
    if k == "display":
        return {"none": 3, "block": 1, "list-item": 2, "inline": 0}.get(v, 0)
    if k == "font-size":
        if v in SIZES:
            return SIZES[v]
        if v.endswith("px"):
            return sum(1 for t in (9, 11, 14, 17, 21, 28, 40) if float(v[:-2]) >= t)
    return par


# (Wave 25) Colour, background, decoration lines, alignment and the left margin and padding: the
# values as css reads them (css's own model, `system/css/model/css_model.py`), each property's
# winner by specificity and order like the others.
NEW_PROPS = ("color", "background-color", "background", "text-decoration", "text-align", "margin-left",
             "padding-left", "margin", "padding")
NEW_FIELDS = {0: "color", 1: "background", 4: "decoration", 5: "align", 8: "margin_left", 9: "padding_left"}
NEW_INITIAL = {"color": 0xFF000000, "background": 0, "decoration": 0, "align": 0, "margin_left": 0, "padding_left": 0,
               "lines": 0}


def css_style(rules, path, inline, par):
    st = {k: par[k] for k in INHERITED}
    st["display"] = 0
    best = {}
    best2 = {}
    for comps, spec, order, decls in rules:
        if css_match(comps, path):
            for k, v in decls:
                if k in NEW_PROPS:
                    for prop, kind, value, imp in css_model.decl_of(k.encode(), v.encode()):
                        if prop in NEW_FIELDS and (prop not in best2 or (spec, order) >= best2[prop][0]):
                            best2[prop] = ((spec, order), kind, value)
                elif k not in best or (spec, order) >= best[k][0]:
                    best[k] = ((spec, order), v)
    for k, v in inline:
        if k in NEW_PROPS:
            for prop, kind, value, imp in css_model.decl_of(k.encode(), v.encode()):
                if prop in NEW_FIELDS:
                    best2[prop] = (((1, 9, 9, 9), 1 << 30), kind, value)
        else:
            best[k] = (((1, 9, 9, 9), 1 << 30), v)
    for k, (_, v) in best.items():
        if k in st:
            st[k] = css_value(k, v, par.get(k, 0))
    for prop, name in NEW_FIELDS.items():
        inherited = prop in (0, 5)
        if prop in best2:
            _, kind, value = best2[prop]
            st[name] = value if kind == 0 else (par[name] if kind == 1 else NEW_INITIAL[name])
        else:
            st[name] = par[name] if inherited else NEW_INITIAL[name]
    st["lines"] = par["lines"] | st["decoration"]
    return st


INITIAL = {"font-weight": 400, "font-style": 0, "white-space": 0, "font-size": 3, "display": 0}
INITIAL.update(NEW_INITIAL)
INITIAL["color"] = 1   # (wave 27) the root's parent: no colour (html's `sy_root`)


def slot(c):
    """(wave 27) 1 is the root's no-colour (html's `sy_root`); a page's black is shown."""
    return 0 if c in (0, 1) else (1 << 24) + c % (1 << 24)


def paint_of(stack):
    """(Wave 25) The span paint and the block's alignment and indent for the innermost open element."""
    top = stack[-1][1] if stack else INITIAL
    bg = 0
    for el, st in reversed(stack):
        if el[0] in ("html", "body"):
            break
        if st["background"] != 0:
            bg = slot(st["background"])
            break
    bbg = 0   # (wave 27) the innermost block element's background, past those without one
    for el, st in reversed(stack):
        if el[0] in ("html", "body"):
            break
        if el[0] in BREAK and st["background"] != 0:
            bbg = slot(st["background"])
            break
    ind = 0
    for _, st in reversed(stack):
        ind = min(ind + st["margin_left"] + st["padding_left"], 8000)
    pv = slot(top["color"]) + (bg << 25) + ((top["lines"] & 1) << 50) + (((top["lines"] >> 2) & 1) << 51)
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


def css_pass(events, ext=()):
    sheets, prev = css_rules(UA, 0, 0), None   # (wave 27) origin 0: any page rule beats it
    ext = list(ext)
    for ev in events:
        if prev is not None and prev[0] == "start" and prev[1] == "style" and ev[0] == "data":
            sheets += css_rules(ev[1], len(sheets))
        if is_slink(ev) and ext:   # (wave 27) each linked sheet takes the next text
            sheets += css_rules(ext.pop(0), len(sheets))
        prev = ev
    out, stack, hide, shown_hidden = [], [], 0, False   # stack: (el, style), innermost last

    def el_of(tag, attrs):
        d = dict(reversed(attrs))
        return (tag, (d.get("class") or "").split(), d.get("id") or "")

    def style_of(tag, attrs, st):
        path = [el_of(tag, attrs)] + [e for e, _ in reversed(st)]
        inline = css_decls(dict(reversed(attrs)).get("style") or "")
        return css_style(sheets, path, inline, st[-1][1] if st else INITIAL)

    for ev in events:
        kind, tag = ev[0], (ev[1] if ev[0] != "data" else None)
        if kind == "data":
            out.append(ev)
            continue
        vh = False
        # (wave 31) the end of a non-void control with display: block or list-item, still innermost
        ve = (kind == "end" and tag in ("textarea", "button", "select") and not hide and stack
              and stack[-1][0][0] == tag and stack[-1][1]["display"] in (1, 2))
        if kind in ("start", "startend") and tag in ("template", "noscript"):
            hide += 1
        elif kind == "end" and tag in ("template", "noscript"):
            hide = max(hide - 1, 0)
        elif hide:
            pass
        elif kind in ("start", "startend"):
            if tag in VOID:
                vh = style_of(tag, ev[2], stack)["display"] == 3
            else:
                stack.append((el_of(tag, ev[2]), style_of(tag, ev[2], stack)))
        elif kind == "end":
            names = [e[0] for e, _ in stack]
            if tag in names:
                del stack[len(names) - 1 - names[::-1].index(tag):]
        vh = vh and not shown_hidden
        # (wave 31) a control with display: block or list-item between two <p> start tags
        vb = False
        if kind in ("start", "startend") and tag in ("input", "textarea", "button", "select") and not hide:
            if tag in VOID:
                d = style_of(tag, ev[2], stack)["display"]
            else:
                d = stack[-1][1]["display"] if stack else INITIAL["display"]
            vb = d in (1, 2)
        if vh:
            out.append(("start", "template", []))
        if vb:
            out.append(("start", "p", []))
        out.append(ev)
        if (vb and tag in VOID) or ve:
            out.append(("start", "p", []))
        if vh:
            out.append(("end", "template"))
        now_hidden = any(st["display"] == 3 for _, st in stack)
        if now_hidden != shown_hidden:
            out.append(("start", "template", []) if now_hidden else ("end", "template"))
        shown_hidden = now_hidden
        top = stack[-1][1] if stack else INITIAL
        if kind in ("start", "startend") and tag in ("p", "div") and stack and stack[-1][0][0] == tag and top["font-size"] >= 5:
            out.append(("start", "h1" if top["font-size"] >= 6 else "h2", []))
        for on, name in ((top["font-weight"] >= 600, "b"), (top["font-style"] != 0, "i"), (top["white-space"] == 1, "code")):
            out.append(("start", name, []) if on else ("end", name))
        out.append(("paint",) + paint_of(stack))
    return out


def links_of(html_bytes):
    """(wave 27) The targets of the page's linked sheets, in document order."""
    r = Recorder()
    r.feed(html_bytes.decode("utf-8", "surrogateescape"))
    r.close()
    return [t.encode("utf-8", "surrogateescape") for t in sheet_links(merge(r.events))]


def page(html_bytes, base, ext=()):
    r = Recorder()
    r.feed(html_bytes.decode("utf-8", "surrogateescape"))
    r.close()
    m = Model(base)
    evs = merge(r.events)
    ext = [e.decode("utf-8", "surrogateescape") if isinstance(e, bytes) else e for e in ext]
    if has_css(r.events) or ext:
        evs = css_pass(evs, ext)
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
