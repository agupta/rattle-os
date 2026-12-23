#!/usr/bin/env python3
"""Check a screendump (PPM) of system/term/demo against a separate model of what the screen should
show after the keys were typed, every pixel.

usage: termcheck.py NAME FILE.ppm KEY...
KEYs are QMP qcodes as given to qmp.py (chords such as shift-h). The model is written here from
the descriptions in docs/STAGE5.md and the READMEs (US keyboard, the shell's line editor and
commands, the 128 x 48 text grid, the glyphs, an underline cursor), not from the Rattle code. The
font and the grid model are those of system/gfx/demo/check.py, itself written apart from gfx.
"""
import hashlib, os, sys

here = os.path.dirname(os.path.abspath(__file__))
check = os.path.join(here, "..", "system", "gfx", "demo", "check.py")
src = open(check).read()
ns = {"__file__": check}
exec(compile(src[:src.index("W, H = 1024, 768")], check, "exec"), ns)   # load_font, FONT, Surface, Grid
Surface, Grid = ns["Surface"], ns["Grid"]

W, H, COLS, ROWS = 1024, 768, 128, 48
FG, BG = 0xd8dee9, 0x1e2430
BANNER = b"Rattle OS terminal: the shell on /fb and /kbd. Type help.\n"
PROMPT = b"$ "
HELP = b'commands: put "TEXT", get HASH, root, set-root HASH, help, halt\n'

name, path, keys = sys.argv[1], sys.argv[2], sys.argv[3:]


def fail(why):
    print("FAIL %s: %s" % (name, why))
    sys.exit(1)


# The US layout: what each key gives, without and with shift.
PLAIN = {"spc": " ", "ret": "\n", "backspace": "\b", "apostrophe": "'", "comma": ",", "dot": ".",
         "slash": "/", "minus": "-", "equal": "=", "semicolon": ";"}
SHIFTED = {"'": '"', ",": "<", ".": ">", "/": "?", "-": "_", "=": "+", ";": ":", "1": "!", "2": "@",
           "3": "#", "4": "$", "5": "%", "6": "^", "7": "&", "8": "*", "9": "(", "0": ")"}


def typed(key):
    shift = key.startswith("shift-")
    k = key[6:] if shift else key
    c = PLAIN.get(k, k)
    assert len(c) == 1, key
    if shift:
        c = c.upper() if c.isalpha() else SHIFTED[c]
    return ord(c)


# The shell: the line editor's echo, then each finished line's output and a new prompt.
def run(line):
    words = line.split(b" ", 1)
    if words[0] == b"help":
        return HELP
    if words[0] == b"put":
        text = words[1]
        if text.startswith(b'"') and text.endswith(b'"'):
            text = text[1:-1]
        return hashlib.sha256(text).hexdigest().encode() + b"\n"
    fail("the model knows no command %r" % line)


screen = BANNER + PROMPT
line = b""
for k in keys:
    b = typed(k)
    if b == 10:
        screen += b"\r\n" + run(line) + PROMPT
        line = b""
    elif b == 8:
        if line:
            line = line[:-1]
            screen += b"\x08 \x08"
    else:
        line += bytes([b])
        screen += bytes([b])

g = Grid(COLS, ROWS)
for b in screen:
    g.put(b)
want = Surface(W, H, BG)
g.render(want, FG, BG)
want.fill_rect(8 * g.col, 16 * g.row + 14, 8, 2, FG)          # the cursor: an underline

data = open(path, "rb").read()
parts = data.split(maxsplit=4)
if parts[:4] != [b"P6", b"1024", b"768", b"255"] or len(parts[4]) != W * H * 3:
    fail("not a 1024x768 P6 PPM: %r" % parts[:4])
got = parts[4]
bad = [i for i, p in enumerate(want.p) if got[3 * i:3 * i + 3] != bytes([p >> 16, (p >> 8) & 255, p & 255])]
if bad:
    i = bad[0]
    fail("%d pixels differ, first at (%d, %d): got %s want %06x" % (len(bad), i % W, i // W, got[3 * i:3 * i + 3].hex(), want.p[i]))
print("PASS %s: all %d pixels exact (%d bytes on the screen, cursor at column %d of row %d)"
      % (name, W * H, len(screen), g.col, g.row))
