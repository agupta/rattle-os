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
import hashlib, os, re, subprocess, sys, time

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
class Page:
    def __init__(self, target, data):
        self.target, self.lines, self.top, self.sel = target, layout(parse(data), COLUMNS), 0, None

    def scroll(self, top):
        self.top = max(0, min(top, len(self.lines) - ROWS))

    def reveal(self, i):
        if i < self.top:
            self.scroll(i)
        elif i >= self.top + ROWS:
            self.scroll(i + 1 - ROWS)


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

    def key(self, c):
        p = self.page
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
            p.scroll(p.top + {"j": 1, "k": -1, "d": ROWS, "u": -ROWS}[k])
        elif k == "n":
            start = p.sel + 1 if p.sel is not None else p.top
            found = [i for i in range(start, len(p.lines)) if p.lines[i][0] == "anchor"]
            if found:
                p.sel = found[0]
                p.reveal(found[0])
        elif k == "p":
            end = p.sel if p.sel is not None else min(p.top + ROWS, len(p.lines))
            found = [i for i in range(end) if p.lines[i][0] == "anchor"]
            if found:
                p.sel = found[-1]
                p.reveal(found[-1])
        elif c == 10 and p.sel is not None:
            self.load(p.lines[p.sel][3])
        elif k == "b" and self.history:
            self.page = self.history.pop()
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
        if row < ROWS and i < len(p.lines) and p.lines[i][0] == "anchor" and col < len(p.lines[i][1] + p.lines[i][2]):
            p.sel = i
            self.load(p.lines[i][3])

    def status(self):
        if self.editing:
            return b"go: " + self.address + b"_"
        if self.missing is not None:
            return b"not found: " + self.missing
        if self.page.sel is not None:
            return b"link: " + self.page.lines[self.page.sel][3]
        return HELP_LINE

    def picture(self):
        p, s = self.page, Surface(W, H, PAGE)
        s.fill_rect(0, 0, W, 24, BAR)
        s.text(8, 4, p.target, BAR_TEXT, BAR)
        view = Surface(COLUMNS * 8, ROWS * 16, PAGE)
        for r in range(ROWS):
            i = p.top + r
            style, prefix, text, _ = p.lines[i] if i < len(p.lines) else ("gap", b"", b"", b"")
            bg = CODE_BG if style == "code" else PAGE
            view.fill_rect(0, 16 * r, view.w, 16, bg)
            view.text(0, 16 * r, prefix + text, FG[style], bg)
        s.blit(view, VIEW_X, VIEW_Y)
        if p.sel is not None and p.top <= p.sel < p.top + ROWS:
            y = VIEW_Y + 16 * (p.sel - p.top)
            _, prefix, text, _ = p.lines[p.sel]
            s.fill_rect(VIEW_X, y, COLUMNS * 8, 16, MARK_BG)
            s.text(VIEW_X, y, prefix + text, MARK_FG, MARK_BG)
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
