#!/usr/bin/env python3
"""The editor demo's QEMU sessions, and their check against a model written here in Python from the
editor's description (system/edit/README.md and the rules of its specs), not from the Rattle code.

usage: session.py feed LOG SOCKET PREFIX BOOT   drive boot BOOT (1, 2 or 3; a FEED command for
                                                tests/run.sh): send its keys over QMP, wait after each
                                                for the log line the model predicts, and dump the
                                                screen to PREFIX-BOOT<letter>.ppm
       session.py check LOG PREFIX BOOT         check each dump of boot BOOT, every pixel, against the
                                                model's picture
       session.py disk DISK BOOT                check the store's log on the disk image after boot
                                                BOOT: its objects and its root (tests/imagelog.py)

The sessions, on one disk that starts blank:
  1. A new file: type "hello", Enter, "world" (dump a), Ctrl-S (dump b), Esc.
  2. The saved file again (dump c): Down, End, "." and Ctrl-S, Esc. Then the host tears the log's
     last record (the second save's set-root), as a crash in its commit would leave it.
  3. The file as the first save left it (dump d): the old root, the old text. Esc.
Writes nothing to stdout (in feed mode it is the guest's console input).
"""
import hashlib, os, subprocess, sys, time

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.join(here, "..", "..", "..")

W, H = 1024, 768
ROWS, COLS = 47, 128
FG, BG, STATUS_FG, STATUS_BG = 0xd8dee9, 0x2e3440, 0x2e3440, 0x88c0d0
NAME = b"notes.txt"
V1 = b"hello\nworld"
V2 = b"hello\nworld."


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


def glyph(b):
    return FONT[b] if 0x20 <= b <= 0x7e else FONT[0x7f]


sys.path.insert(0, os.path.join(root, "system", "gfx", "font"))
sys.dont_write_bytecode = True
import table   # gfx's character font, read from its sources


@__import__("functools").lru_cache(maxsize=None)
def char_glyph(cp):
    return [[table.on(cp, gx, gy) for gx in range(8)] for gy in range(16)]


# ---- The editor, as its README describes it.
def boundary(t, i):
    return i == 0 or i == len(t) or (i < len(t) and not (0x80 <= t[i] < 0xc0))


def line_start(t, i):
    while i > 0 and t[i - 1] != 10:
        i -= 1
    return i


def line_end(t, i):
    while i < len(t) and t[i] != 10:
        i += 1
    return i


def snap(t, i):
    while i < len(t) and not boundary(t, i):
        i += 1
    return i


def cont(b):
    return 0x80 <= b < 0xc0


def at_char(l, k):
    """Where character k of line l starts (a byte offset), or the line's end."""
    for j, b in enumerate(l):
        if not cont(b):
            if k == 0:
                return j
            k -= 1
    return len(l)


def chars(l):
    """The characters of a line, one a cell: a start byte and its continuations, shown as what
    they decode to, or U+FFFD if that is not one character; continuations before any start show
    nothing."""
    out, cur = [], b""
    for b in l:
        if cont(b):
            if cur:
                cur += bytes([b])
        else:
            if cur:
                out.append(cur)
            cur = bytes([b])
    if cur:
        out.append(cur)
    return [ord(d) if len(d) == 1 else 0xFFFD for d in (g.decode("utf-8", "replace") for g in out)]


class Editor:
    def __init__(self, text):
        self.text, self.cursor, self.top, self.left, self.modified = bytes(text), 0, 0, 0, False

    def line(self):
        return self.text[:self.cursor].count(10)

    def col(self):
        """The cursor's column in characters (cells)."""
        t = self.text
        return sum(1 for b in t[line_start(t, self.cursor):self.cursor] if not cont(b))

    def key(self, k):
        t, i = self.text, self.cursor
        if isinstance(k, int):
            if 32 <= k <= 126 or k == 10:
                self.text = t[:i] + bytes([k]) + t[i:]
                self.cursor = snap(self.text, i + 1)
                self.modified = True
        elif k == "down":
            e = line_end(t, i)
            if e < len(t):
                self.cursor = snap(t, e + 1 + at_char(t[e + 1:line_end(t, e + 1)], self.col()))
        elif k == "end":
            self.cursor = line_end(t, i)
        elif k == "save":
            return
        else:
            raise ValueError(k)
        follow = lambda first, n, x: x if x < first else (x + 1 - n if first + n <= x else first)
        self.top = follow(self.top, ROWS, self.line())
        self.left = follow(self.left, COLS, self.col())

    def picture(self):
        p = [BG] * (W * H)
        lines = self.text.split(b"\n")
        for r in range(ROWS):
            n = self.top + r
            ln = chars(lines[n]) if n < len(lines) else []
            for c in range(COLS):
                j = self.left + c
                g = char_glyph(ln[j] if j < len(ln) else 32)
                for gy in range(16):
                    row = (16 * r + gy) * W + 8 * c
                    for gx in range(8):
                        p[row + gx] = FG if g[gy][gx] else BG
        x, y = 8 * (self.col() - self.left), 16 * (self.line() - self.top) + 14
        for yy in range(y, y + 2):
            p[yy * W + x: yy * W + x + 8] = [FG] * 8
        for yy in range(16 * ROWS, 16 * ROWS + 16):
            p[yy * W: yy * W + W] = [STATUS_BG] * W
        status = NAME + (b" [+]" if self.modified else b"")
        for i, b in enumerate(status):
            g = glyph(b)
            for gy in range(16):
                for gx in range(8):
                    p[(16 * ROWS + gy) * W + 8 * i + gx] = STATUS_FG if g[gy][gx] else STATUS_BG
        return p

    def log(self, what):
        return "edit: %s cursor %d bytes %d %s" % (what, self.cursor, len(self.text), "modified" if self.modified else "clean")


# ---- The sessions: (qmp key, model key) pairs, and dumps.
CHARS = {"ret": 10, "spc": 32, "dot": ord(".")}


def session(boot):
    if boot == 1:
        return V0, [("keys", "h e l l o ret w o r l d".split()), ("dump", "a"), ("keys", ["ctrl-s"]), ("dump", "b")]
    if boot == 2:
        return V1, [("dump", "c"), ("keys", ["down", "end", "dot", "ctrl-s"])]
    return V1, [("dump", "d")]


V0 = b""


def model_key(k):
    if k == "ctrl-s":
        return "save"
    if k in ("down", "end"):
        return k
    return CHARS.get(k, ord(k[-1]))


def run_model(boot):
    """Yields (step, the log line expected after it, the editor)."""
    text, steps = session(boot)
    e = Editor(text)
    yield ("ready",), e.log("ready"), e
    n = 0
    for step in steps:
        if step[0] == "dump":
            yield step, None, e
            continue
        for k in step[1]:
            n += 1
            mk = model_key(k)
            e.key(mk)
            if mk == "save":
                e.modified = False
            yield ("keys", k), e.log("key %d" % n), e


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


def feed(log, sock, prefix, boot):
    for step, line, _ in run_model(boot):
        if step[0] == "dump":
            time.sleep(1)
            qmp("dump", sock, "%s-%d%s.ppm" % (prefix, boot, step[1]))
            continue
        if step[0] == "keys":
            qmp("keys", sock, step[1])
        if not wait(log, line + "\n"):
            return
    qmp("keys", sock, "esc")


def read_ppm(path):
    data = open(path, "rb").read()
    parts, at = [], 0
    while len(parts) < 4:
        while data[at:at + 1].isspace():
            at += 1
        end = at
        while not data[end:end + 1].isspace():
            end += 1
        parts.append(data[at:end])
        at = end
    at += 1
    w, h = int(parts[1]), int(parts[2])
    px = data[at:at + 3 * w * h]
    return w, h, [(px[3 * i] << 16) | (px[3 * i + 1] << 8) | px[3 * i + 2] for i in range(w * h)]


def check(log, prefix, boot):
    ok = True
    for step, line, e in run_model(boot):
        if step[0] != "dump":
            continue
        path = "%s-%d%s.ppm" % (prefix, boot, step[1])
        if not os.path.exists(path):
            err("FAIL edit %d: no dump %s" % (boot, path))
            ok = False
            continue
        w, h, got = read_ppm(path)
        want = e.picture()
        bad = [i for i in range(W * H) if got[i] != want[i]] if (w, h) == (W, H) else [0]
        if bad:
            i = bad[0]
            err("FAIL edit %d: %s: %d pixels differ, first at (%d, %d): got %06x, want %06x" % (
                boot, path, len(bad), i % W, i // W, got[i], want[i]))
            ok = False
        else:
            err("PASS edit %d: %s matches the model (text %r, cursor %d)" % (boot, path, e.text, e.cursor))
    return ok


def directory(text):
    return b"RDIR" + bytes([len(NAME)]) + NAME + hashlib.sha256(text).digest()


def disk(path, boot):
    # after 1: the text and a directory; after 2: two more (the new text and directory), the new
    # root; after the tear, 3 sees the first root again (the torn record is the second set-root).
    r1 = hashlib.sha256(directory(V1)).hexdigest()
    r2 = hashlib.sha256(directory(V2)).hexdigest()
    want = {1: ["2", r1], 2: ["4", r2], 3: ["4", r1, "torn"]}[boot]
    return subprocess.run([sys.executable, os.path.join(root, "tests", "imagelog.py"), "check", path] + want).returncode == 0


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "feed":
        feed(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
    elif what == "check":
        sys.exit(0 if check(sys.argv[2], sys.argv[3], int(sys.argv[4])) else 1)
    elif what == "disk":
        sys.exit(0 if disk(sys.argv[2], int(sys.argv[3])) else 1)
    else:
        sys.exit(__doc__)
