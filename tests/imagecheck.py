#!/usr/bin/env python3
"""Check a screendump (PPM) of the system image (system/image) on the display against a separate model
of what the screen should show, every pixel; and check that the serial log shows the same text.

usage: imagecheck.py NAME FILE.ppm LOG [object=TEXT]... [root=HASH] INPUT...
object= and root= give the store the image found on the disk at boot. Each INPUT is a key typed on
the keyboard (a QMP qcode as given to qmp.py, chords such as shift-h) or serial=TEXT, bytes typed on
the serial console (\\n for a newline), in the order they arrived.

The model is written here from the READMEs (system/image, system/term, system/shell, system/gfx),
not from the Rattle code: the banner; the line editor's echo of each byte (Enter as CR LF, Backspace
as BS SP BS); each command's output with LF as CR LF; everything on a 128 x 48 text grid, fg 0xd8dee9
on bg 0x1e2430, with gfx's font and an underline cursor. The font and the grid model are those of
system/gfx/demo/check.py, itself written apart from gfx.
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
HELP = b'commands: put "TEXT", get HASH, root, set-root HASH, help, halt\n'

name, path, logpath, args = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]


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


objects, root, inputs = {}, None, []
for a in args:
    if a.startswith("object="):
        text = a[7:].encode()
        objects[hashlib.sha256(text).digest()] = text
    elif a.startswith("root="):
        root = bytes.fromhex(a[5:])
    elif a.startswith("serial="):
        inputs += list(a[7:].encode().decode("unicode_escape").encode())
    else:
        inputs.append(typed(a))


def crlf(b):
    return b.replace(b"\n", b"\r\n")


# The shell's commands, as system/shell/README.md describes them.
def run(line):
    global root
    words = line.split(b" ", 1)
    arg = words[1] if len(words) > 1 else b""
    if words[0] == b"put":
        text = arg[1:-1] if arg.startswith(b'"') and arg.endswith(b'"') and len(arg) >= 2 else arg
        h = hashlib.sha256(text).digest()
        objects[h] = text
        return h.hex().encode() + b"\n"
    if words[0] == b"get":
        h = bytes.fromhex(arg.decode())
        return objects[h] + b"\n" if h in objects else b"not found\n"
    if words[0] == b"root" and not arg:
        return root.hex().encode() + b"\n" if root else b"no root\n"
    if words[0] == b"set-root":
        root = bytes.fromhex(arg.decode())
        return b"ok\n"
    if words[0] == b"help":
        return HELP
    if words[0] == b"halt":
        return b"bye\n"
    fail("the model knows no command %r" % line)


screen = crlf(b"rattle image: %d objects, root %s\n" % (len(objects), root.hex().encode() if root else b"none"))
line = b""
for b in inputs:
    if b in (10, 13):
        screen += b"\r\n" + crlf(run(line))
        line = b""
    elif b in (8, 127):
        if line:
            line = line[:-1]
            screen += b"\x08 \x08"
    elif 32 <= b <= 126:
        line += bytes([b])
        screen += bytes([b])

# The serial console shows the same bytes.
log = open(logpath, "rb").read()
if screen not in log:
    fail("the serial log does not show the model's text %r" % screen)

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
print("PASS %s: all %d pixels exact, and the serial log shows the same %d bytes (cursor at column %d of row %d)"
      % (name, W * H, len(screen), g.col, g.row))
