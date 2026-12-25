#!/usr/bin/env python3
"""The browser demo's QEMU session, and its check against a separate model written here in Python
from the browser's description (system/browse/README.md, the specs' rules), not from the Rattle code.

usage: session.py feed LOG SOCKET PREFIX   drive the session (a FEED command for tests/run.sh): send
                                           its keys and mouse moves over QMP, wait after each step
                                           for the frame the model predicts, and dump the screen
                                           to PREFIX-a.ppm, PREFIX-b.ppm, PREFIX-c.ppm
       session.py check LOG PREFIX         check each dump, every pixel, against the model's
                                           picture, and the log's loads and frames

The session: scroll two lines and select two links with the keyboard (dump a); follow the
selected link with Enter; move the pointer onto a link of the new page and click it; go back
(dump b: the page before, the clicked link marked, the pointer on it); type the address of an
object no page links to, with a slip corrected by Backspace, and load it (dump c); quit.
Writes nothing to stdout (in feed mode it is the guest's console input).
"""
import copy, hashlib, os, re, subprocess, sys, time

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.join(here, "..", "..", "..")

# ---- The doc format and its layout, and the font: shared with the doc demo's separate model.
_doc = open(os.path.join(here, "..", "..", "doc", "demo", "check.py")).read()
exec(_doc[:_doc.index("\ndef main():")])        # parse, layout, Surface, FONT, FG, PAGE, BAR, ...

W, H = 1024, 768
COLUMNS, ROWS = 126, 44
VIEW_X, VIEW_Y = 8, 32
MAX_ADDRESS = 120
MARK_FG, MARK_BG, EDGE, FILL = 0x101418, 0x81a1c1, 0x000000, 0xffffff
HELP_LINE = b"j/k line  d/u page  n/p link  Enter follow  b back  g go to  q quit"


def const(name):
    src = open(os.path.join(here, "src", "main.rt")).read()
    body = re.search(r'const %s: &\[u8\] = b"(.*?)";\n' % name, src, re.S).group(1)
    assert "\\" not in body and '"' not in body
    return body.encode()


def hexname(data):
    return hashlib.sha256(data).hexdigest().encode()


HIDDEN = b"store:" + hexname(const("HIDDEN"))
HOME = (const("HOME_TOP")
        + b"=> store:" + hexname(const("NOTES")) + b" Notes, kept in the object store\n"
        + b"=> store:" + hexname(const("POEM")) + b" A short poem, also in the store\n"
        + const("HOME_BOTTOM"))
PAGES = {b"about:home": HOME, b"about:help": const("HELP"), b"about:proofs": const("PROOFS"),
         b"store:" + hexname(const("NOTES")): const("NOTES"), b"store:" + hexname(const("POEM")): const("POEM"),
         HIDDEN: const("HIDDEN")}


# ---- The browser.
def pic_size(cols, pic):
    """browse's `pic_w`, `pic_h` (wave 14): shown at the page's width (8 pixels a column) if wider,
    scaled down by nearest neighbour."""
    w, h = pic[0], pic[1]
    return (w, h) if w <= 8 * cols else (8 * cols, h * (8 * cols) // w)


def sizes_of(cols, pics):
    """Each picture's rows at cols columns; the first picture for a target counts."""
    out = {}
    for t, pic in pics:
        if t not in out:
            out[t] = (pic_size(cols, pic)[1] + 15) // 16
    return out


class Page:
    def __init__(self, target, data, cols=COLUMNS, rows=ROWS):
        self.target, self.data, self.cols, self.rows = target, data, cols, rows
        self.links = []
        self.pics = []   # wave 14: (target, (w, h, pixels 0xRRGGBB)), the earliest first
        self.lines, self.top, self.sel = layout(parse(data), cols, self.links), 0, None

    def add_picture(self, target, pic):
        """browse's `add_picture`: laid out again with the picture, the top line at the start of the
        block that held it (or the last screenful)."""
        self.pics.append((target, pic))
        lines = layout(parse(self.data), self.cols, [], sizes_of(self.cols, self.pics))
        self.top = min(block_start(lines, block_of(self.lines, self.top)), max(0, len(lines) - self.rows))
        self.lines = lines

    def pic_for(self, target):
        for t, pic in self.pics:
            if t == target:
                return pic
        return None

    def scroll(self, top):
        self.top = max(0, min(top, len(self.lines) - self.rows))

    def reveal(self, i):
        if i < self.top:
            self.scroll(i)
        elif i >= self.top + self.rows:
            self.scroll(i + 1 - self.rows)

    def typing(self):
        """browse's `typing_in`: the selected control, if its key says it is being typed into."""
        if self.sel is None:
            return None
        j = field_link(self.data, self.sel)
        if j is None:
            return None
        return j if fields_of(self.data)[j][0][:1] in (b"T", b"P") else None

    def set_field(self, j, key, value):
        """browse's `with_field`: the text printed again with control j's key and value, laid out
        again as `relaid` lays it out (the top line in its block), the selection kept."""
        blocks, n = parse(self.data), -1
        for i, b in enumerate(blocks):
            if b[0] == "field":
                n += 1
                if n == j:
                    blocks[i] = ("field", key, value)
        self.data = print_doc(blocks)
        links = []
        lines = layout(parse(self.data), self.cols, links, sizes_of(self.cols, self.pics))
        self.top = min(block_start(lines, block_of(self.lines, self.top)), max(0, len(lines) - self.rows))
        self.lines, self.links = lines, links
        if self.sel is not None and self.sel >= len(links):
            self.sel = None

    def reveal_link(self, k):
        """Shows the first line with a cell of link k (browse's `reveal_link`)."""
        found = [i for i, l in enumerate(self.lines) if any(link_of_mark(m) == k + 1 for _, m in l[4])]
        if found:
            self.reveal(found[0])


# ---- Form controls in the page (wave 19, browse README "Form controls"): a control is a field
# block of the page's text, one link with an empty target; its value lives in the page's text.
TYPING_HELP = b"typing: Enter submit  Esc stop  Backspace erase"
CONTROL_HELP = b"control: Enter type or press"
MAX_VALUE = 120


def print_doc(blocks):
    """doc's `print` of parsed blocks (what `parse` reads back as the same blocks)."""
    out = b""
    for b in blocks:
        kind = b[0]
        if kind == "heading":
            out += b"# " + b[1] + b"\n\n"
        elif kind == "subheading":
            out += b"## " + b[1] + b"\n\n"
        elif kind == "item":
            out += b"- " + b[1] + b"\n\n"
        elif kind == "para":
            out += b"".join(l + b"\n" for l in b[1]) + b"\n"
        elif kind == "pre":
            out += b"```\n" + b"".join(l + b"\n" for l in b[1]) + b"```\n\n"
        else:
            mark = {"link": b"=> ", "image": b"!> ", "field": b"?> "}[kind]
            out += mark + b[1] + (b" " + b[2] if b[2] else b"") + b"\n\n"
    return out


def fields_of(data):
    return [(b[1], b[2]) for b in parse(data) if b[0] == "field"]


def field_link(data, k):
    """Which control link k is (doc's `field_link`), or None."""
    links, j = [], 0
    for b in parse(data):
        before = len(links)
        layout([b], 80, links)
        if b[0] == "field":
            if k == before:
                return j
            j += 1
    return None


def line_links(line):
    """The links with cells on a line, in order (a link once per run of its cells)."""
    return [link_of_mark(m) - 1 for _, m in line[4] if link_of_mark(m)]


def block_of(lines, i):
    """The block line i is in: the number of gap lines before it (doc's `block_of`)."""
    return sum(1 for l in lines[:i] if l[0] == "gap")


def block_start(lines, k):
    """The first line of block k: the line after the k-th gap line (doc's `block_start`)."""
    if k == 0:
        return 0
    seen = 0
    for i, l in enumerate(lines):
        if l[0] == "gap":
            seen += 1
            if seen == k:
                return i + 1
    return len(lines)


def fit(p, cols, rows):
    """Page p for cols x rows (browse's `fit`, README "resize"): unchanged if it has them; with only
    its rows changed if it has the columns (the top line kept unless the view must move up); else
    laid out again with the top line at the start of the block that held it (or the last
    screenful); the selection, a link's number, is kept."""
    q = copy.copy(p)
    if p.cols == cols:
        q.rows = rows
        q.top = min(p.top, max(0, len(p.lines) - rows))
        return q
    q.cols, q.rows, q.lines = cols, rows, layout(parse(p.data), cols, [], sizes_of(cols, p.pics))
    q.top = min(block_start(q.lines, block_of(p.lines, p.top)), max(0, len(q.lines) - rows))
    return q


def draw_pic_rows(view, p, i, y0):
    """Line i, a row of a picture, drawn from pixel row y0 of the view (browse's `fig_px`): the
    k-th line of the picture's block shows its pixel rows 16k to 16k + 15, each point (x, yy) of
    the picture shown sw x sh being the image's point (x w / sw, yy h / sh)."""
    pic = p.pic_for(p.lines[i][3])
    if pic is None:
        return
    w, h, px = pic
    sw, sh = pic_size(p.cols, pic)
    k = i - block_start(p.lines, block_of(p.lines, i))
    for r in range(16):
        yy = 16 * k + r
        if yy >= sh:
            break
        sy = yy * h // sh
        for x in range(sw):
            view.set(x, y0 + r, px[sy * w + x * w // sw])


class Browser:
    def __init__(self):
        self.page, self.history = Page(b"about:home", HOME), []
        self.editing, self.address, self.missing = False, b"", None
        self.px, self.py, self.loads = 512, 384, []

    def load(self, target):
        """The demo answers each load at once."""
        self.missing = None
        found = PAGES.get(target)
        self.loads.append((target, found is not None))
        if found is None:
            self.missing = target
        else:
            self.history.append(self.page)
            self.page = Page(target, found)

    def submit(self, j):
        """`Effect::Submit(j)`: the shell submits control j's form (a subclass answers it)."""

    def choose(self, j):
        """(wave 21) `Effect::Choose(j)`: the shell chooses radio button or select j (a subclass
        answers it: only the shell knows the page's forms)."""

    def toggle(self, j):
        """(wave 21) Space on control j, or Enter on a checkbox, radio button or select."""
        p = self.page
        key, value = fields_of(p.data)[j]
        l = key[:1]
        if l in (b"c", b"C"):
            p.set_field(j, (b"C" if l == b"c" else b"c") + key[1:], value)
        elif l in (b"r", b"R", b"o", b"x"):
            self.choose(j)

    def activate(self, j):
        p = self.page
        key, value = fields_of(p.data)[j]
        l = key[:1]
        if l in (b"t", b"p"):
            p.set_field(j, (b"T" if l == b"t" else b"P") + key[1:], value)
        elif l == b"s":
            self.submit(j)
        else:
            self.toggle(j)

    def type_key(self, j, c):
        p = self.page
        key, value = fields_of(p.data)[j]
        lower = {b"T": b"t", b"P": b"p"}.get(key[:1], key[:1])
        if c in (10, 27):
            p.set_field(j, lower + key[1:], value)
            if c == 10:
                self.submit(j)
        elif c == 8:
            p.set_field(j, key, value[:-1])
        elif 32 <= c <= 126 and len(value) < MAX_VALUE:
            p.set_field(j, key, value + bytes([c]))

    def key(self, c):
        p = self.page
        if not self.editing and p.typing() is not None:
            return self.type_key(p.typing(), c)
        if self.editing:
            if c == 10:
                self.editing = False
                if self.address:
                    self.load(self.address)
            elif c == 8:
                if self.address:
                    self.address = self.address[:-1]
                else:
                    self.editing = False
            elif 32 <= c <= 126 and len(self.address) < MAX_ADDRESS:
                self.address += bytes([c])
            return
        k = chr(c)
        if k in "jkdu":
            p.scroll(p.top + {"j": 1, "k": -1, "d": p.rows, "u": -p.rows}[k])
        elif k in "np":
            if p.sel is not None:
                found = p.sel + 1 if k == "n" else p.sel - 1
            elif k == "n":
                found = next((x for l in p.lines[p.top:] for x in line_links(l)), None)
            else:
                found = next((x for l in reversed(p.lines[:min(p.top + p.rows, len(p.lines))])
                              for x in reversed(line_links(l))), None)
            if found is not None and 0 <= found < len(p.links):
                p.sel = found
                p.reveal_link(found)
        elif c == 10 and p.sel is not None:
            j = field_link(p.data, p.sel)
            if j is None:
                self.load(p.links[p.sel])
            else:
                self.activate(j)
        elif c == 32 and p.sel is not None:
            j = field_link(p.data, p.sel)
            if j is not None:
                self.toggle(j)
        elif k == "b" and self.history:
            self.page = fit(self.history.pop(), getattr(self, "cols", COLUMNS), getattr(self, "rows", ROWS))
        elif k == "g":
            self.editing, self.address = True, b""
        elif k == "q":
            return "quit"

    def mouse(self, x, y, click):
        self.px, self.py = min(x, W - 1), min(y, H - 1)
        if not click or self.px < VIEW_X or self.py < VIEW_Y:
            return
        p, row, col = self.page, (self.py - VIEW_Y) // 16, (self.px - VIEW_X) // 8
        i = p.top + row
        if row < p.rows and i < len(p.lines) and len(p.lines[i][1]) <= col < len(p.lines[i][1]) + len(p.lines[i][4]):
            m = p.lines[i][4][col - len(p.lines[i][1])][1]
            if link_of_mark(m) and link_of_mark(m) - 1 < len(p.links):
                k = link_of_mark(m) - 1
                j = field_link(p.data, k)
                t = p.typing()
                if j is not None and t is not None:
                    # Wave 21: typing into a control stops before a click on a control.
                    key, value = fields_of(p.data)[t]
                    p.set_field(t, {b"T": b"t", b"P": b"p"}.get(key[:1], key[:1]) + key[1:], value)
                    if k >= len(p.links):
                        return
                p.sel = k
                if j is None:
                    self.load(p.links[p.sel])
                else:
                    self.activate(j)

    def status(self):
        if self.editing:
            return b"go: " + self.address + b"_"
        if self.missing is not None:
            return b"not found: " + self.missing
        if self.page.sel is not None:
            if field_link(self.page.data, self.page.sel) is not None:
                return TYPING_HELP if self.page.typing() is not None else CONTROL_HELP
            return b"link: " + self.page.links[self.page.sel]
        return HELP_LINE

    def picture(self):
        p, s = self.page, Surface(W, H, PAGE)
        s.fill_rect(0, 0, W, 24, BAR)
        s.text(8, 4, p.target, BAR_TEXT, BAR)
        view = Surface(COLUMNS * 8, ROWS * 16, PAGE)
        for r in range(ROWS):
            i = p.top + r
            view.row(16 * r, p.lines[i] if i < len(p.lines) else ("gap", "", "", b"", [], 0), p.sel)
            if i < len(p.lines) and p.lines[i][0] == "figure":
                draw_pic_rows(view, p, i, 16 * r)
        s.blit(view, VIEW_X, VIEW_Y)
        s.fill_rect(0, H - 24, W, 24, BAR)
        s.text(8, H - 20, self.status(), BAR_TEXT, BAR)
        s.fill_rect(self.px, self.py, 6, 10, EDGE)
        s.fill_rect(self.px + 1, self.py + 1, 4, 8, FILL)
        return s

    def frame(self, keys, clicks):
        p = self.page
        return "browse: shown keys %d clicks %d target %s top %d sel %s ptr %d,%d" % (
            keys, clicks, p.target.decode(), p.top, "none" if p.sel is None else p.sel, self.px, self.py)


# ---- The session: (what QMP sends, what the guest gets).
KEYMAP = {"ret": 10, "backspace": 8, "shift-semicolon": ord(":")}

# Onto the link to about:help of about:proofs (its 19th line), 12 pixels into its text.
MOVE = (VIEW_X + 12 - 512, VIEW_Y + 16 * 18 + 8 - 384)


def session():
    hexkeys = [chr(c) for c in HIDDEN[6:]]
    return [
        ("keys", ["j", "j", "n", "n"]),
        ("dump", "a"),
        ("keys", ["ret"]),
        ("move",) + MOVE,
        ("click",),
        ("keys", ["b"]),
        ("dump", "b"),
        ("keys", ["g", "s", "t", "o", "r", "x", "backspace", "e", "shift-semicolon"] + hexkeys + ["ret"]),
        ("dump", "c"),
        ("keys", ["q"]),
    ]


def run_model():
    """Steps the model through the session; yields each step with the frame line expected after it
    (None after `q`) and the model (as it is then)."""
    b, keys, clicks = Browser(), 0, 0
    for step in session():
        quit = False
        if step[0] == "keys":
            for k in step[1]:
                keys += 1
                quit = b.key(KEYMAP.get(k, ord(k[-1]))) == "quit" or quit
        elif step[0] == "move":
            b.mouse(max(0, b.px + step[1]), max(0, b.py + step[2]), False)
        elif step[0] == "click":
            clicks += 1
            b.mouse(b.px, b.py, True)
        yield step, (None if quit else b.frame(keys, clicks)), b


def err(*a):
    print(*a, file=sys.stderr)


def qmp(*args):
    subprocess.run([sys.executable, os.path.join(root, "tests", "qmp.py")] + list(args), check=True,
                   stdout=subprocess.DEVNULL)


def wait(log, text, seconds=90):
    for _ in range(seconds * 10):
        if os.path.exists(log) and text in open(log, errors="replace").read().replace("\r", ""):
            return True
        time.sleep(0.1)
    err("session.py: %r never appeared" % text)
    return False


def feed(log, sock, prefix):
    if not wait(log, "browse: ready"):
        return 1
    for step, line, _ in run_model():
        kind = step[0]
        if kind == "dump":
            qmp("dump", sock, "%s-%s.ppm" % (prefix, step[1]))
            continue
        if kind == "keys":
            qmp("keys", sock, *step[1])
        elif kind == "move":
            qmp("move", sock, str(step[1]), str(step[2]))
        else:
            qmp("click", sock)
        if not wait(log, (line + "\n") if line else "browse: bye"):
            return 1
    return 0


def compare(path, want):
    data = open(path, "rb").read()
    parts = data.split(maxsplit=4)
    if parts[:4] != [b"P6", b"1024", b"768", b"255"] or len(parts[4]) != W * H * 3:
        err("FAIL: %s: not a 1024x768 P6 PPM" % path)
        return False
    body, bad = parts[4], 0
    for i, p in enumerate(want.p):
        got = (body[3 * i] << 16) | (body[3 * i + 1] << 8) | body[3 * i + 2]
        if got != p:
            if bad < 10:
                err("%s: pixel (%d, %d): got %06x, want %06x" % (path, i % W, i // W, got, p))
            bad += 1
    err("%s: %d of %d pixels differ" % (path, bad, W * H))
    return bad == 0


def check(log, prefix):
    text = open(log, errors="replace").read().replace("\r", "")
    ok, b, frames = True, None, []
    for step, line, b in run_model():
        if step[0] == "dump":
            ok = compare("%s-%s.ppm" % (prefix, step[1]), b.picture()) and ok
        elif line:
            frames.append(line)
    said = "browse: hidden object %s" % HIDDEN.decode()
    want_loads = ["browse: load %s %s" % (t.decode(), "ok" if f else "missing") for t, f in b.loads]
    got_loads = re.findall(r"^browse: load .*$", text, re.M)
    shown = re.findall(r"^browse: shown .*$", text, re.M)
    checks = [(said in text, "the log names the hidden object: %s" % said),
              (got_loads == want_loads, "the loads, in order: %s" % "; ".join(want_loads)),
              (all(f in shown for f in frames), "a frame after each step: %d of them" % len(frames)),
              (shown[-1:] == frames[-1:], "the last frame: %s" % frames[-1]),
              ("browse: bye" in text, "browse: bye")]
    for good, what in checks:
        err(("ok: " if good else "FAIL: ") + what)
        ok = ok and good
    if got_loads != want_loads:
        err("  the log's loads: %s" % "; ".join(got_loads))
    return 0 if ok else 1


if __name__ == "__main__":
    if sys.argv[1] == "feed":
        sys.exit(feed(sys.argv[2], sys.argv[3], sys.argv[4]))
    sys.exit(check(sys.argv[2], sys.argv[3]))
