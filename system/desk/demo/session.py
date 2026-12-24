#!/usr/bin/env python3
"""The desk demo's QEMU session, and its check against a separate model written here in Python
from the desk's description (system/desk/README.md and the rules of its specs), not from the
Rattle code.

usage: session.py feed LOG SOCKET PREFIX   drive the session (a FEED command for tests/run.sh): send
                                           its keys and mouse moves over QMP, wait after each step
                                           for the frame line the model predicts, and dump the
                                           screen to PREFIX-a.ppm, PREFIX-b.ppm, PREFIX-c.ppm
       session.py check LOG PREFIX         check each dump, every pixel, against the model's
                                           picture, and the log's frame lines

The session: type two keys to the focused window (the colour pattern, which ignores them; dump a
before); click the key echo's contents, which raises it; type "hello" to it (dump b); Alt-Tab,
which gives the focus to the bottom window (the clock), and a key it ignores; drag the colour
pattern by its title bar; click its contents, which changes its pattern (dump c); Esc ends it.
The clock shows the time of day, which the model cannot know: the clock's contents in a dump must
be one of the times the log says it showed.
Writes nothing to stdout (in feed mode it is the guest's console input).
"""
import os, re, subprocess, sys, time

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.join(here, "..", "..", "..")

W, H = 1024, 768
DESK_BG, FOCUS, IDLE, TITLE_FG = 0x2e3440, 0x5e81ac, 0x3b4252, 0xeceff4
EDGE, FILL = 0x000000, 0xffffff
MAX_X, MAX_Y = 960, 746
CLOCK = (200, 40, 0x434c5e, 0xebcb8b)
ECHO = (400, 200, 0x242933, 0xa3be8c)
ECHO_KEEP = 46
PATTERN = (240, 160)


def load_font():
    glyphs, code = {}, None
    for line in open(os.path.join(root, "system", "gfx", "font", "glyphs.txt")):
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


class Surface:
    def __init__(self, w, h, color):
        self.w, self.h, self.p = w, h, [color] * (w * h)

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.p[y * self.w + x] = c

    def fill_rect(self, x, y, w, h, c):
        for yy in range(max(0, y), min(self.h, y + h)):
            self.p[yy * self.w + max(0, x): yy * self.w + min(self.w, x + w)] = [c] * max(0, min(self.w, x + w) - max(0, x))

    def text(self, x, y, bs, fg, bg):
        for i, b in enumerate(bs):
            g = FONT[b] if 0x20 <= b <= 0x7e else FONT[0x7f]
            for gy in range(16):
                for gx in range(8):
                    self.set(x + 8 * i + gx, y + gy, fg if g[gy][gx] else bg)

    def blit(self, src, dx, dy):
        for yy in range(src.h):
            for xx in range(src.w):
                self.set(dx + xx, dy + yy, src.p[yy * src.w + xx])


# ---- The three toys' contents, as the demo's description says they look.
def clock_surface(text):
    w, h, bg, fg = CLOCK
    s = Surface(w, h, bg)
    s.text(8, 12, text, fg, bg)
    return s


def echo_surface(kept, typed):
    w, h, bg, fg = ECHO
    s = Surface(w, h, bg)
    s.text(8, 8, b"> " + kept, fg, bg)
    s.text(8, 32, b"typed %d" % typed, fg, bg)
    return s


def pattern_surface(clicks):
    s, k = Surface(*PATTERN, 0), clicks % 8
    for row in range(4):
        for col in range(8):
            r, g, b = (col + k) * 32 % 256, (row + k) * 64 % 256, (col + row) * 24 % 256
            s.fill_rect(col * 30, row * 40, 30, 40, (r << 16) | (g << 8) | b)
    return s


# ---- The desk.
class Window:
    def __init__(self, wid, title, x, y, surface):
        self.id, self.title, self.x, self.y, self.s = wid, title, min(x, MAX_X), min(y, MAX_Y), surface

    def inside(self, x, y, w, h, px, py):
        return x <= px < x + w and y <= py < y + h

    def covers(self, px, py):
        return self.inside(self.x, self.y, self.s.w + 4, self.s.h + 24, px, py)

    def on_bar(self, px, py):
        return self.inside(self.x + 2, self.y + 2, self.s.w, 20, px, py)

    def on_contents(self, px, py):
        return self.inside(self.x + 2, self.y + 22, self.s.w, self.s.h, px, py)


class Desk:
    """Windows bottom to top; the top one has the focus. The pointer, the button, a drag."""

    def __init__(self):
        self.wins, self.next, self.px, self.py, self.down, self.drag = [], 1, 512, 384, False, None
        self.toys = {}

    def open(self, title, x, y, surface):
        w = Window(self.next, title, x, y, surface)
        self.wins.append(w)
        self.next += 1
        return w.id

    def focus(self):
        return self.wins[-1].id if self.wins else None

    def find(self, wid):
        return [w for w in self.wins if w.id == wid][0]

    def raise_(self, w):
        self.wins.remove(w)
        self.wins.append(w)

    def key(self, b):
        return [(self.focus(), ("typed", b))] if self.wins else []

    def cycle(self):
        if self.wins:
            self.raise_(self.wins[0])

    def pointer(self, x, y, left):
        was, self.px, self.py, self.down = self.down, min(x, W - 1), min(y, H - 1), left
        if not left:
            self.drag = None
            return []
        if was:
            if self.drag:
                wid, gx, gy = self.drag
                w = self.find(wid)
                w.x, w.y = min(max(0, self.px - gx), MAX_X), min(max(0, self.py - gy), MAX_Y)
            return []
        tops = [w for w in self.wins if w.covers(self.px, self.py)]
        self.drag = None
        if not tops:
            return []
        w = tops[-1]
        self.raise_(w)
        if w.on_bar(self.px, self.py):
            self.drag = (w.id, self.px - w.x, self.py - w.y)
            return []
        if w.on_contents(self.px, self.py):
            return [(w.id, ("clicked", self.px - (w.x + 2), self.py - (w.y + 22)))]
        return []

    def picture(self):
        """Painted bottom to top: each window's frame and bar in its colour, the title, the contents;
        the pointer last."""
        s = Surface(W, H, DESK_BG)
        f = self.focus()
        for w in self.wins:
            col = FOCUS if w.id == f else IDLE
            s.fill_rect(w.x, w.y, w.s.w + 4, w.s.h + 24, col)
            s.text(w.x + 6, w.y + 4, w.title[:(w.s.w - 8) // 8], TITLE_FG, col)
            s.blit(w.s, w.x + 2, w.y + 22)
        s.fill_rect(self.px, self.py, 6, 10, EDGE)
        s.fill_rect(self.px + 1, self.py + 1, 4, 8, FILL)
        return s


class Demo:
    """The demo's three toys on a desk, and its counts."""

    def __init__(self, clock):
        self.d = Desk()
        self.clock = self.d.open(b"clock", 40, 40, clock_surface(clock))
        self.echo = self.d.open(b"keys", 120, 160, echo_surface(b"", 0))
        self.pattern = self.d.open(b"colours", 480, 300, pattern_surface(0))
        self.kept, self.typed, self.clicks = b"", 0, 0
        self.keys, self.presses, self.cycles = 0, 0, 0

    def deliver(self, events):
        for wid, e in events:
            if e[0] == "typed" and wid == self.echo:
                self.typed += 1
                b = e[1]
                if b == 8:
                    self.kept = self.kept[:-1]
                elif b == 10:
                    self.kept = b""
                else:
                    self.kept = (self.kept + bytes([b]))[-ECHO_KEEP:]
                self.d.find(self.echo).s = echo_surface(self.kept, self.typed)
            elif e[0] == "clicked" and wid == self.pattern:
                self.clicks += 1
                self.d.find(self.pattern).s = pattern_surface(self.clicks)

    def key(self, b):
        self.keys += 1
        self.deliver(self.d.key(b))

    def pointer(self, x, y, left):
        if left and not self.d.down:
            self.presses += 1
        self.deliver(self.d.pointer(x, y, left))

    def set_clock(self, text):
        self.d.find(self.clock).s = clock_surface(text)

    def frame(self):
        d = self.d
        wins = "".join(" %d@%d,%d" % (w.id, w.x, w.y) for w in d.wins)
        return "desk: shown keys %d presses %d cycles %d focus %s ptr %d,%d echo %d pattern %d wins%s" % (
            self.keys, self.presses, self.cycles, d.focus() if d.wins else "none", d.px, d.py,
            self.typed, self.clicks, wins)


# ---- The session.
KEYS = {"spc": 32, "ret": 10, "backspace": 8}


def session():
    return [
        ("dump", "a"),
        ("keys", ["h", "i"]),
        ("move", -312, -134),          # onto the key echo's contents
        ("click",),
        ("keys", ["h", "e", "l", "l", "o"]),
        ("dump", "b"),
        ("keys", ["alt-tab"]),         # the focus chord: the bottom window (the clock) to the top
        ("keys", ["x"]),
        ("move", 400, 60),             # onto the colour pattern's title bar
        ("press",),
        ("move", -300, 200),           # drag it
        ("release",),
        ("move", 0, 60),               # onto its contents
        ("click",),
        ("dump", "c"),
        ("keys", ["esc"]),
    ]


def steps(step):
    """The QMP command lines of a step, and what each does to the model."""
    if step[0] == "keys":
        return [("keys",) + tuple(step[1])]
    if step[0] == "move":
        return [("move", str(step[1]), str(step[2]))]
    return [step]


def apply(m, step):
    """Steps the model through one step of the session; returns whether it ends the demo."""
    kind = step[0]
    if kind == "keys":
        for k in step[1]:
            if k == "esc":
                return True
            if k == "alt-tab":
                m.cycles += 1
                m.d.cycle()
            else:
                m.key(KEYS.get(k, ord(k[-1])))
    elif kind == "move":
        x, y, dx, dy = m.d.px, m.d.py, step[1], step[2]
        while dx or dy:                # tests/qmp.py moves in steps of at most 100 on each axis
            sx, sy = max(-100, min(100, dx)), max(-100, min(100, dy))
            x, y = min(max(0, x + sx), W - 1), min(max(0, y + sy), H - 1)
            m.pointer(x, y, m.d.down)
            dx, dy = dx - sx, dy - sy
    elif kind == "click":
        m.pointer(m.d.px, m.d.py, True)
        m.pointer(m.d.px, m.d.py, False)
    elif kind == "press":
        m.pointer(m.d.px, m.d.py, True)
    elif kind == "release":
        m.pointer(m.d.px, m.d.py, False)
    return False


def run_model():
    """Yields each step with the frame line expected after it (None at the end) and the model."""
    m = Demo(b"00:00:00")
    for step in session():
        if step[0] == "dump":
            yield step, None, m
            continue
        quit = apply(m, step)
        yield step, (None if quit else m.frame()), m


def err(*a):
    print(*a, file=sys.stderr)


def qmp(*args):
    subprocess.run([sys.executable, os.path.join(root, "tests", "qmp.py")] + list(args), check=True,
                   stdout=subprocess.DEVNULL)


def wait(log, text, seconds=120):
    for _ in range(seconds * 10):
        if os.path.exists(log) and text in open(log, errors="replace").read().replace("\r", ""):
            return True
        time.sleep(0.1)
    err("session.py: %r never appeared" % text)
    return False


def feed(log, sock, prefix):
    if not wait(log, "desk: ready"):
        return 1
    if not wait(log, Demo(b"").frame() + "\n"):
        return 1
    for step, line, _ in run_model():
        if step[0] == "dump":
            qmp("dump", sock, "%s-%s.ppm" % (prefix, step[1]))
            continue
        for cmd in steps(step):
            qmp(cmd[0], sock, *cmd[1:])
        if not wait(log, (line + "\n") if line else "desk: bye"):
            return 1
    return 0


def compare(path, pictures):
    """Whether the dump is one of the pictures (the same but for the clock); says how it differs
    from the first."""
    data = open(path, "rb").read()
    parts = data.split(maxsplit=4)
    if parts[:4] != [b"P6", b"1024", b"768", b"255"] or len(parts[4]) != W * H * 3:
        err("FAIL: %s: not a 1024x768 P6 PPM" % path)
        return False
    body = parts[4]
    got = [(body[3 * i] << 16) | (body[3 * i + 1] << 8) | body[3 * i + 2] for i in range(W * H)]
    for clock, want in pictures:
        if got == want.p:
            err("%s: every pixel as the model says (the clock at %s)" % (path, clock.decode()))
            return True
    clock, want = pictures[-1]
    bad = [i for i in range(W * H) if got[i] != want.p[i]]
    for i in bad[:10]:
        err("%s: pixel (%d, %d): got %06x, want %06x" % (path, i % W, i // W, got[i], want.p[i]))
    err("FAIL: %s: %d of %d pixels differ from the model with the clock at %s (and more or as many with "
        "the other %d times logged)" % (path, len(bad), W * H, clock.decode(), len(pictures) - 1))
    return False


def check(log, prefix):
    text = open(log, errors="replace").read().replace("\r", "")
    clocks = list(dict.fromkeys(c.encode() for c in re.findall(r"^desk: clock (\d\d:\d\d:\d\d)$", text, re.M)))
    shown = re.findall(r"^desk: shown .*$", text, re.M)
    ok, frames = True, [Demo(b"").frame()]
    if not clocks:
        err("FAIL: the log shows no clock")
        return 1
    for step, line, m in run_model():
        if step[0] == "dump":
            pictures = []
            for c in clocks:
                m.set_clock(c)
                pictures.append((c, m.d.picture()))
            ok = compare("%s-%s.ppm" % (prefix, step[1]), pictures) and ok
        elif line:
            frames.append(line)
    checks = [(all(f in shown for f in frames), "a frame line after each step: %d of them" % len(frames)),
              (shown[-1:] == frames[-1:], "the last frame: %s" % frames[-1]),
              (all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d:[0-5]\d", c.decode()) for c in clocks),
               "the clock showed %d times, from %s to %s" % (len(clocks), clocks[0].decode(), clocks[-1].decode())),
              ("desk: bye" in text, "desk: bye")]
    for good, what in checks:
        err(("ok: " if good else "FAIL: ") + what)
        ok = ok and good
    if not checks[0][0]:
        for f in frames:
            if f not in shown:
                err("  missing: %s" % f)
    return 0 if ok else 1


if __name__ == "__main__":
    if sys.argv[1] == "feed":
        sys.exit(feed(sys.argv[2], sys.argv[3], sys.argv[4]))
    sys.exit(check(sys.argv[2], sys.argv[3]))
