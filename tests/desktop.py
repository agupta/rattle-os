#!/usr/bin/env python3
"""The system as one program (system/desktop) on the nucleus, driven over QMP, twice on one disk.

Boots build/nucleus.elf with build/desktop.elf, a display, a blank disk, and the network card on a
UDP backend relayed to a user-network hub with this script answering DNS (tests/fetch.py's rig:
www.web.test is 10.0.2.2); tests/web.py's site is served at 10.0.2.2:8092 (a free host port).

The first boot, by keyboard and mouse: the terminal (on top of the browser) runs `put "hello
desktop"`; Alt-Tab gives the browser the focus, which opens the new object by its `store:` address,
then http://www.web.test:8092/index.doc by address, then a link on that page by a click; Alt-Tab
back to the terminal, which is dragged by its title bar; F1 opens a second terminal, which runs `get`
of the object; F2 opens a second browser, which F11 maximizes and a double click on its title bar
restores; the second terminal is resized by its corner grip (drawn again at the new size); the
second browser is made narrower by its grip (its page laid out again), scrolled, a link selected,
and made narrower again (the top line's block kept on top); later the first terminal is made
small by its grip, so lines scroll off, and PageUp shows them (term's History); close
buttons then close the second browser and the second terminal (the disk synced); Alt-Tab to the
first terminal, `halt`; its close button and the first browser's leave the desk empty, and F1 and F2
still open a terminal and a browser. The second
boot, on the same disk: the banner counts the object, and the browser opens it by its `store:`
address again.

After each step the script waits for the frame line its model predicts (and for the shell's and the
browser's log lines), then dumps the screen and compares every pixel with the model's picture (the
clock in the top bar must show a time near the dump's). The model is written here from the READMEs
(system/desktop, system/desk, system/browse, system/term, system/shell, system/image): the desk is
system/desk/demo/session.py's model, drawn below a 24-pixel bar; a terminal is gfx's text grid
(system/gfx/demo/check.py) of 96 x 28 cells; a browser window is the browse demo's model of the
browser (system/browse/demo/session.py, with tests/web.py's answers for its loads) drawn at its
window's size (1016 x 720 at first) and laid out at its columns and rows without a pointer, its status line along the
bottom, its window titled with the page's first line. The server's requests (with the
User-Agent and Accept-Encoding headers) are checked too.

Wave 19 (forms2), at the end of the third boot: the browser window opens
http://www.web.test:8092/inline.html (a form whose controls html shows in the page), n and Enter
type into its text field, Enter submits it: a POST of the values shown (dumps desktop3-f, -g).
Wave 21 (forms3): then /order.html, a form with a checkbox and a select: Space checks the box,
Enter on the select gives its next option, the button sends exactly those values (dumps
desktop3-h, -i). Wave 29 (pagescript): then tests/web.py's /script.html, a page whose script
builds part of it; Enter on its button runs the click listener, which changes the heading and
sets a timer the idle step runs (dumps desktop3-j, -k). Wave 47 (wirecss): then /media.html,
whose @media (max-width: 700px) rules do not apply at the window's 125 columns (1000 pixels);
its window made narrower by its grip (62 columns, 496 pixels): the page is converted again at the
new columns and the narrow rules apply (dumps desktop3-l, -m; the log line "converted again").

The serial logs are build/desktop1.log and build/desktop2.log. Exit status 0 on a pass.
"""
import hashlib, importlib.util, os, re, subprocess, sys, threading, time
sys.dont_write_bytecode = True

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


web = module("webtest", "tests/web.py")                     # the site, its answers, the browser with loads
# Wave 21 (forms3): a form with a checkbox and a select, for the third boot's browser window.
ORDER_HTML = b"""<!DOCTYPE html><html><head><title>Order</title></head><body><h1>Order</h1>
<form action="/echo" method="post"><p>Name: <input name="user" value="ann"></p>
<p>Milk: <input type="checkbox" name="milk" value="yes">
Drink: <select name="drink"><option>Tea</option><option value="c">Coffee</option></select></p>
<input type="submit" name="go" value="Order"></form>
</body></html>
"""
web.PAGES["/order.html"] = (b"200 OK", b"text/html", ORDER_HTML, b"")
web.FORMS[b"/order.html"] = (b"/echo", True, [("user", "t", b"ann"), ("milk", "c", b"yes", False),
                                              ("drink", "o", [(b"Tea", b"Tea"), (b"Coffee", b"c")], 0), ("go", "s", b"Order")])
# Wave 47 (wirecss): a page whose @media rules depend on the window's width, for a browser window
# made narrower by its grip: converted again at the new columns (nav's `resize`, `relay`).
MEDIA_HTML = b"""<!DOCTYPE html><html><head><title>Media</title><style>
h1 { color: #2040c0 }
@media (max-width: 700px) { h1 { color: #c03030 } .wide { display: none } }
@media (min-width: 701px) { .narrow { display: none } }
</style></head><body><h1>Media</h1>
<p class="wide">This window is wider than 700 pixels.</p>
<p class="narrow">This window is at most 700 pixels wide.</p>
<p>Both widths show this line.</p>
</body></html>
"""
web.PAGES["/media.html"] = (b"200 OK", b"text/html", MEDIA_HTML, b"")
fetchrig = web.fetchrig                                      # the relay and the DNS answers
bm = web.model                                               # the browse demo's model (layout, font, keys)
deskm = module("deskmodel", "system/desk/demo/session.py")   # the desk
edm = module("editmodel", "system/edit/demo/session.py")    # the editor (system/edit/README.md)
_gfx = open("system/gfx/demo/check.py").read()
_ns = {"__file__": "system/gfx/demo/check.py"}
exec(compile(_gfx[:_gfx.index("W, H = 1024, 768")], "system/gfx/demo/check.py", "exec"), _ns)
GSurface, Grid = _ns["Surface"], _ns["Grid"]

W, H, BAR_H = 1024, 768, 24
DESK_H = H - BAR_H
BAR_FG, BAR_BG = 0xeceff4, 0x3b4252
TERM_COLS, TERM_ROWS, TERM_FG, TERM_BG = 96, 28, 0xd8dee9, 0x1d2128
WEB_W, WEB_H = 1016, 720
HELP = b'commands: put "TEXT", get HASH, root, set-root HASH, help, halt\n'
TEXT = b"hello desktop"
HASH = hashlib.sha256(TEXT).hexdigest()
SITE = web.SITE
ED_W, ED_H, ED_X, ED_Y = 640, 448, 160, 40                  # an editor window: 80 x 27 cells and its status line
FILES_W, FILES_H, FILES_X, FILES_Y = 384, 320, 600, 120     # a files window: 48 x 20 cells
FILES_FG, FILES_BG = 0xe5e9f0, 0x2e3440
NOTES = b"notes.txt"
NOTES_TEXT = b"hello\nworld"
# The editor model draws at module size: an editor window's.
edm.W, edm.H, edm.ROWS, edm.COLS, edm.NAME = ED_W, ED_H, ED_H // 16 - 1, ED_W // 8, NOTES


def crlf(b):
    return b.replace(b"\n", b"\r\n")


class Shell:
    """The store and the shell's commands (system/shell/README.md), as tests/imagecheck.py has them."""

    def __init__(self, objects, root=None):
        self.objects, self.root, self.ended = dict(objects), root, False

    def dir(self):
        """The root directory (system/names): name to hash, from the object the root names."""
        d, b = {}, self.objects.get(self.root, b"") if self.root else b""
        if b[:4] == b"RDIR":
            i = 4
            while i < len(b):
                n = b[i]
                d[b[i + 1:i + 1 + n]] = b[i + 1 + n:i + 33 + n]
                i += 33 + n
        return d

    def set_dir(self, d):
        """The directory printed ("RDIR", then each entry in name order: length, name, hash), put,
        and made the root (image's `files::set_dir`)."""
        b = b"RDIR" + b"".join(bytes([len(n)]) + n + d[n] for n in sorted(d))
        self.root = hashlib.sha256(b).digest()
        self.objects[self.root] = b

    def save(self, name, text):
        """An editor's Save (image's `files::save`): the text, then the directory with the name bound to it."""
        h = hashlib.sha256(text).digest()
        self.objects[h] = text
        d = self.dir()
        d[name] = h
        self.set_dir(d)

    def unbind(self, name):
        d = self.dir()
        d.pop(name, None)
        self.set_dir(d)

    def text(self, name):
        h = self.dir().get(name)
        return self.objects.get(h) if h is not None else None

    def listing(self):
        d = self.dir()
        return [(n, len(self.objects.get(d[n], b""))) for n in sorted(d)]

    def run(self, line):
        if self.ended:
            return b"the shell has ended\n"
        words = line.split(b" ", 1)
        arg = words[1] if len(words) > 1 else b""
        if words[0] == b"put":
            text = arg[1:-1] if arg.startswith(b'"') and arg.endswith(b'"') and len(arg) >= 2 else arg
            h = hashlib.sha256(text).digest()
            self.objects[h] = text
            return h.hex().encode() + b"\n"
        if words[0] == b"get":
            h = bytes.fromhex(arg.decode())
            return self.objects[h] + b"\n" if h in self.objects else b"not found\n"
        if words[0] == b"ls" and arg == b"":
            return b"".join(n + b"\n" for n, _ in self.listing())
        if words[0] == b"cat":
            t = self.text(arg)
            return t + b"\n" if t is not None else b"not found\n"
        if words[0] == b"save" and b" " in arg:
            name, text = arg.split(b" ", 1)
            self.save(name, text)
            return b"saved %s\n" % name
        if words[0] == b"halt":
            self.ended = True
            return b"bye\n"
        raise SystemExit("the model knows no command %r" % line)

    def banner(self):
        return b"rattle image: %d objects, root %s\n" % (len(self.objects), self.root.hex().encode() if self.root else b"none")


class Term:
    """A terminal: its line editor, the bytes on its screen, and how far back its view is (term's
    `History`: the lines scrolled off the grid, at most 1000)."""

    def __init__(self, text):
        self.screen, self.line = text, b""
        self.cols, self.rows = TERM_COLS, TERM_ROWS
        self.offset = 0

    def resize(self, w, h):
        """Resized to contents w x h: a grid of w / 8 x h / 16 cells (1 to 128 x 48) takes the text
        again, and so does a new history, its view at the bottom."""
        self.cols, self.rows = min(max(w // 8, 1), 128), min(max(h // 16, 1), 48)
        self.offset = 0
        return Size(8 * self.cols, 16 * self.rows)

    def grid(self):
        """The grid after the text, and the history: each line that scrolls off the top, after the
        byte that scrolls it is written (term's `saved`, `top_line`), the last 1000."""
        g, hist = Grid(self.cols, self.rows), []
        for b in self.screen:
            last = g.row + 1 >= len(g.lines)
            if last and (b == 10 or (32 <= b <= 126 and g.col + 1 >= g.cols)):
                top = list(g.lines[0])
                if b != 10 and g.row == 0:
                    top[g.col] = b
                hist = (hist + [top])[-1000:]
            g.put(b)
        return g, hist

    def page(self, up):
        """PageUp / PageDown: the view goes the grid's rows back (at most to the oldest line) or forward."""
        n = len(self.grid()[1])
        self.offset = min(self.offset + self.rows, n) if up else max(self.offset - self.rows, 0)

    def key(self, shell, b):
        self.offset = 0
        if b in (10, 13):
            self.screen += b"\r\n" + crlf(shell.run(self.line))
            self.line = b""
        elif b in (8, 127):
            if self.line:
                self.line = self.line[:-1]
                self.screen += b"\x08 \x08"
        elif 32 <= b <= 126:
            self.line += bytes([b])
            self.screen += bytes([b])

    def picture(self):
        """At the bottom the grid and its cursor; k lines back the transcript's lines k back, no cursor."""
        g, hist = self.grid()
        s = GSurface(8 * self.cols, 16 * self.rows, TERM_BG)
        if self.offset == 0:
            g.render(s, TERM_FG, TERM_BG)
            s.fill_rect(8 * g.col, 16 * g.row + 14, 8, 2, TERM_FG)
        else:
            view = Grid(self.cols, self.rows)
            start = len(hist) - self.offset
            view.lines = (hist + g.lines)[start:start + self.rows]
            view.render(s, TERM_FG, TERM_BG)
        return s


def cells(w, h):
    """The columns and rows of a browser in a window w x h (browse's `window_columns`, `window_rows`,
    clamped to 3..126 x 1..44 as `Browser::resize` does)."""
    return (min(max((w - 16) // 8 if w >= 16 else 0, 3), 126), min(max((h - 56) // 16 if h >= 56 else 0, 1), 44))


class Browser(web.Web):
    """tests/web.py's browser, with `store:` answered from the shell's store, its pages laid out at
    its window's columns and rows (browse's `fit`, the browse demo model's `fit`)."""

    def __init__(self, shell):
        web.Web.__init__(self)
        self.shell = shell
        self.w, self.h = WEB_W, WEB_H              # the window's contents size
        self.cols, self.rows = cells(WEB_W, WEB_H)
        self.page = bm.fit(self.page, self.cols, self.rows)

    def resize(self, w, h):
        """nav's `resize`: laid out again at the window's columns and rows; (wave 47) if the columns
        changed and the page shown is HTML from a response (with the sheets got for it), converted
        again at the new columns (`relay`, browse's `restyle`: the top line stays in its block).
        True if it was converted again."""
        before = self.cols
        self.w, self.h = w, h
        self.cols, self.rows = cells(w, h)
        p = bm.fit(self.page, self.cols, self.rows)
        self.page = p
        src = self.src
        if self.cols == before or src is None or src[0] != p.target or src[1] != len(self.history):
            return False
        q = bm.Page(p.target, web.htmlmodel.page(src[2], p.target.decode(), src[3], columns=self.cols, imps=src[4]), self.cols, self.rows)
        q.secure, q.pics = p.secure, list(p.pics)
        q.lines = bm.layout(bm.parse(q.data), q.cols, [], bm.sizes_of(q.cols, q.pics))
        q.top = min(bm.block_start(q.lines, bm.block_of(p.lines, p.top)), max(0, len(q.lines) - q.rows))
        q.sel = p.sel if p.sel is not None and p.sel < len(q.links) else None
        self.page = q
        return True

    def key(self, c):
        web.COLS[0] = self.cols
        return web.Web.key(self, c)

    def mouse(self, x, y, click):
        web.COLS[0] = self.cols
        return web.Web.mouse(self, x, y, click)

    def activate(self, j):
        web.COLS[0] = self.cols
        return web.Web.activate(self, j)

    def load(self, target):
        web.COLS[0] = self.cols
        url = web.resolve(self.page.target, target)
        if url.startswith(b"store:"):
            self.loads.append((target, url))
            h = bytes.fromhex(url[6:].decode()) if len(url) == 70 else None
            data = self.shell.objects.get(h)
            self.pending = None
            self.history.append(self.page)
            self.page = bm.Page(url, data if data is not None else web.error_page("Not in the store", url))
            self.page.secure = False
            self.page = bm.fit(self.page, self.cols, self.rows)
            return
        web.Web.load(self, target)
        self.page = bm.fit(self.page, self.cols, self.rows)

    def submit(self, j):
        web.COLS[0] = self.cols
        web.Web.submit(self, j)
        self.page = bm.fit(self.page, self.cols, self.rows)

    def title(self):
        """The window's title: the page's first line (prefix and text, in UTF-8), else its address."""
        first = (self.page.lines[0][1] + self.page.lines[0][2]).encode() if self.page.lines else b""
        return first if first else self.page.target

    def window(self):
        """The window's picture: the browser at its window's size (1016 x 720 at first), its page laid out
        at the window's columns and rows, no pointer, the status line at the bottom."""
        p, s = self.page, bm.Surface(self.w, self.h, bm.PAGE)
        s.fill_rect(0, 0, self.w, 24, bm.BAR)
        s.text(8, 4, p.target, bm.BAR_TEXT, bm.BAR)
        view = bm.Surface(p.cols * 8, p.rows * 16, bm.PAGE)
        for r in range(p.rows):
            i = p.top + r
            view.row(16 * r, p.lines[i] if i < len(p.lines) else ("gap", "", "", b"", []), p.sel)
        s.blit(view, bm.VIEW_X, bm.VIEW_Y)
        s.fill_rect(0, self.h - 24, self.w, 24, bm.BAR)
        s.text(8, self.h - 20, self.status(), bm.BAR_TEXT, bm.BAR)
        if self.mark() != "local":
            text, bg = (b"secure", web.SECURE_BG) if self.page.secure else (b"not secure", web.PLAIN_BG)
            width = 8 * len(text) + 16
            s.fill_rect(max(0, self.w - width), 0, width, 24, bg)
            s.text(max(0, self.w - width) + 8, 4, text, web.BAR_TEXT, bg)
        if self.pending is not None:
            s.fill_rect(0, self.h - 24, self.w, 24, web.LOAD_BG)
            s.text(8, self.h - 20, b"loading " + self.pending + b"   (Esc stops)", web.BAR_TEXT, web.LOAD_BG)
        return s


class Pic:
    def __init__(self, w, h, p):
        self.w, self.h, self.p = w, h, p


class EdWin:
    """An editor window: system/edit's editor (the edit demo's model) drawn at the window's size,
    80 x 27 cells and its status line; Ctrl-S saves its text as its name through the shell."""

    def __init__(self, text):
        self.e = edm.Editor(text)

    def key(self, b):
        self.e.key(b)

    def picture(self):
        return Pic(ED_W, ED_H, self.e.picture())


class FilesWin:
    """A files window: the root directory's names in order with their sizes, one a row, "> " before
    the selected one, as text on a 48 x 20 grid (term's screen) with its cursor after the text."""

    def __init__(self, entries):
        self.entries, self.sel, self.top = entries, 0, 0

    def relist(self, entries):
        self.entries = entries
        self.sel = min(self.sel, max(len(entries), 1) - 1)

    def selected(self):
        return self.entries[self.sel][0] if self.sel < len(self.entries) else None

    def picture(self):
        rows = FILES_H // 16
        g = Grid(FILES_W // 8, rows)
        shown = self.entries[self.top:self.top + rows]
        text = b"\r\n".join((b"> " if self.top + k == self.sel else b"  ") + n + b"  " + b"%d" % size
                             for k, (n, size) in enumerate(shown))
        for b in text:
            g.put(b)
        s = GSurface(FILES_W, FILES_H, FILES_BG)
        g.render(s, FILES_FG, FILES_BG)
        s.fill_rect(8 * g.col, 16 * g.row + 14, 8, 2, FILES_FG)
        return s


class Size:
    def __init__(self, w, h):
        self.w, self.h = w, h


class Model:
    """The desktop: the desk, the program of each window, the shell, the counts."""

    def __init__(self, objects, root=None):
        self.d, self.shell = deskm.Desk(DESK_H), Shell(objects, root)
        self.terms, self.webs, self.sessions, self.terminals = {}, {}, 1, 0
        self.eds, self.files, self.editors = {}, {}, 0
        self.keys, self.presses, self.cycles = 0, 0, 0
        self.mx, self.my = 512, 384                      # the mouse decoder's position (screen)
        self.laid = []                                   # log lines of browsers laid out again, to wait for
        self.open_browser()
        self.open_terminal(crlf(self.shell.banner()))

    def open_terminal(self, text):
        k = self.terminals % 8
        self.terminals += 1
        wid = self.d.open(b"terminal %d" % self.terminals, 120 + 32 * k, 80 + 32 * k, Size(8 * TERM_COLS, 16 * TERM_ROWS))
        self.terms[wid] = Term(text)

    def open_browser(self):
        n = self.sessions
        self.sessions += 1
        wid = self.d.open(b"browser %d" % n, 0, 0, Size(WEB_W, WEB_H))
        self.webs[wid] = (n, Browser(self.shell))

    def open_editor(self, name):
        """F3 (on notes.txt) or Enter in a files window: an editor on the name's text (empty if none)."""
        k = self.editors % 8
        self.editors += 1
        text = self.shell.text(name) or b""
        wid = self.d.open(b"edit " + name, ED_X + 32 * k, ED_Y + 32 * k, Size(ED_W, ED_H))
        self.eds[wid] = EdWin(text)
        return "desktop: open editor %d on %s (%d bytes)\n" % (wid, name.decode(), len(text))

    def open_files(self):
        wid = self.d.open(b"files", FILES_X, FILES_Y, Size(FILES_W, FILES_H))
        self.files[wid] = FilesWin(self.shell.listing())
        return "desktop: open files %d (%d names)\n" % (wid, len(self.files[wid].entries))

    def store_changed(self):
        for f in self.files.values():
            f.relist(self.shell.listing())

    def special(self, k):
        """A key the keyboard thread sends apart (arrows, Delete, Ctrl-S) to the focused window."""
        self.keys += 1
        f = self.d.focus() if self.d.wins else None
        if f in self.eds and k == "save":
            self.shell.save(NOTES, self.eds[f].e.text)
            self.eds[f].e.modified = False
            self.store_changed()
            return ["desktop: saved notes.txt, root %s\n" % self.shell.root.hex()]
        if f in self.files:
            w = self.files[f]
            if k == "down":
                w.sel = min(w.sel + 1, max(len(w.entries), 1) - 1)
            elif k == "up":
                w.sel = max(w.sel - 1, 0)
            elif k == "delete" and w.selected() is not None:
                name = w.selected()
                self.shell.unbind(name)
                self.store_changed()
                return ["desktop: unbound %s, root %s\n" % (name.decode(), self.shell.root.hex())]
        return []

    def deliver(self, events):
        for wid, e in events:
            if e[0] == "closed":
                self.terms.pop(wid, None)
                self.webs.pop(wid, None)
                self.eds.pop(wid, None)
                self.files.pop(wid, None)
            elif wid in self.eds and e[0] == "typed":
                self.eds[wid].key(e[1])
            elif wid in self.files and e[0] == "typed":
                if e[1] == 10 and self.files[wid].selected() is not None:
                    self.laid.append(self.open_editor(self.files[wid].selected()))
            elif e[0] == "resized":                 # the program draws itself at the new size
                if wid in self.terms:
                    self.d.find(wid).s = self.terms[wid].resize(e[1], e[2])
                elif wid in self.webs:
                    n, b = self.webs[wid]
                    relaid = b.resize(e[1], e[2])
                    self.laid.append("desktop: web %d: laid out at %d x %d\n" % (n, b.cols, b.rows))
                    if relaid:   # wave 47: an HTML page converted again at the new columns
                        self.laid.append("desktop: web %d: converted again at %d columns\n" % (n, b.cols))
                    self.d.find(wid).s = Size(e[1], e[2])
            elif wid in self.terms and e[0] == "typed":
                self.terms[wid].key(self.shell, e[1])
            elif wid in self.webs:
                b = self.webs[wid][1]
                if e[0] == "typed":
                    b.key(e[1])
                else:
                    b.mouse(e[1], e[2], True)

    def take_laid(self):
        laid, self.laid = self.laid, []
        return laid

    def key(self, b):
        self.keys += 1
        self.deliver(self.d.key(b))

    def pointer(self, x, y, left):
        if left and not self.d.down:
            self.presses += 1
        self.mx, self.my = x, y
        self.deliver(self.d.pointer(x, y - BAR_H if y > BAR_H else 0, left))

    def frame(self):
        d = self.d
        wins = "".join(" %d@%d,%d" % (w.id, w.x, w.y) for w in d.wins)
        return "desktop: shown keys %d presses %d cycles %d focus %s ptr %d,%d wins%s" % (
            self.keys, self.presses, self.cycles, d.focus() if d.wins else "none", d.px, d.py, wins)

    def picture(self, clock):
        s = deskm.Surface(W, H, deskm.DESK_BG)
        s.fill_rect(0, 0, W, BAR_H, BAR_BG)
        s.text(8, 4, clock, BAR_FG, BAR_BG)
        d, f = self.d, self.d.focus()
        desk = deskm.Surface(W, DESK_H, deskm.DESK_BG)
        for w in d.wins:
            col = deskm.FOCUS if w.id == f else deskm.IDLE
            title = self.webs[w.id][1].title() if w.id in self.webs else w.title
            desk.fill_rect(w.x, w.y, w.s.w + 4, w.s.h + 24, col)
            desk.text(w.x + 6, w.y + 4, title[:max(0, w.s.w - 28) // 8], deskm.TITLE_FG, col)
            if w.id in self.terms:
                pic = self.terms[w.id].picture()
            elif w.id in self.eds:
                pic = self.eds[w.id].picture()
            elif w.id in self.files:
                pic = self.files[w.id].picture()
            else:
                pic = self.webs[w.id][1].window()
            desk.blit(pic, w.x + 2, w.y + 22)
            desk.fill_rect(w.x + w.s.w - 6, w.y + w.s.h + 14, 10, 10, col)     # the resize grip
            desk.fill_rect(w.x + w.s.w - 16, w.y + 4, 16, 16, deskm.CLOSE_BG)
            desk.text(w.x + w.s.w - 12, w.y + 4, b"x", deskm.TITLE_FG, deskm.CLOSE_BG)
        desk.fill_rect(d.px, d.py, 6, 10, deskm.EDGE)
        desk.fill_rect(d.px + 1, d.py + 1, 4, 8, deskm.FILL)
        s.p[BAR_H * W:] = desk.p
        return s


def bar_text(secs):
    day = secs % 86400
    return b"rattle-os   %02d:%02d:%02d UTC   F1 terminal   F2 browser   F3 editor   F4 files   Alt-Tab next window   Esc stop loading" % (
        day // 3600, day // 60 % 60, day % 60)


# ---- The sessions. Keys are QMP qcodes; what they type is the US layout.
PLAIN = {"spc": 32, "ret": 10, "backspace": 8, "slash": 47, "dot": 46, "minus": 45}
SHIFTED = {"apostrophe": 34, "semicolon": 58}


def key_byte(k):
    if k.startswith("shift-"):
        return SHIFTED[k[6:]]
    return PLAIN.get(k, ord(k) if len(k) == 1 else None)


def typed(text):
    names = {" ": "spc", '"': "shift-apostrophe", ":": "shift-semicolon", "/": "slash", ".": "dot", "-": "minus"}
    return [names.get(c, c) for c in text]


def link_point(m, wid, target):
    """Where on the screen the browser in window wid shows the link to target: the middle of its
    first cell's left half."""
    b = m.webs[wid][1]
    i, col = b.link(target)
    w = m.d.find(wid)
    cx, cy = bm.VIEW_X + 8 * col + 4, bm.VIEW_Y + 16 * (i - b.page.top) + 8
    return w.x + 2 + cx, BAR_H + w.y + 22 + cy


def first_session():
    return [
        ("dump", "a"),
        ("keys", typed('put "%s"' % TEXT.decode()) + ["ret"], ["%s\n" % HASH, "desktop: web: the store has 1 objects"]),
        ("dump", "b"),
        ("keys", ["alt-tab"] + ["g"] + typed("store:" + HASH) + ["ret"],
         ["desktop: web 1: page store:%s (%s) local\n" % (HASH, TEXT.decode())]),
        ("dump", "c"),
        ("keys", ["g"] + typed(SITE + "/index.doc") + ["ret"],
         ["desktop: web 1: got %s/index.doc (A test site) not-secure\n" % SITE]),
        ("click-link", 1, b"about.doc", ["desktop: web 1: got %s/about.doc (About) not-secure\n" % SITE]),
        ("dump", "d"),
        ("keys", ["alt-tab"], []),
        ("move-to", 300, BAR_H + 80 + 10),                   # onto the terminal's title bar
        ("press",),
        ("move", 120, 60),                                   # drag it
        ("release",),
        ("keys", ["f1"], ["desktop: open terminal 3\n"]),
        ("keys", typed("get " + HASH) + ["ret"], ["%s\n" % TEXT.decode()]),
        ("dump", "e"),
        ("keys", ["f2"], ["desktop: web 2: open about:home\n"]),
        ("dump", "f"),
        ("keys", ["f11"], []),                                         # maximize the second browser
        ("dump", "f1"),
        ("dclick-bar", 4),                                             # a double click restores it
        ("focus", 3),
        ("grip", 3, -200, -100),                                       # resize terminal 3 by its corner
        ("dump", "f2"),
        ("focus", 4),                                                  # the browser on top again
        ("grip", 4, -400, -300),                                       # narrower: laid out again
        ("keys", ["j"] * 6 + ["n"], []),                               # scrolled, a link selected
        ("dump", "f3"),
        ("grip", 4, -250, 0),                                          # narrower again: same block on top
        ("dump", "f4"),
        ("click-close", 4, ["desktop: closed browser 4\n"]),          # the second browser
        ("click-close", 3, ["desktop: closed terminal 3 (disk synced)\n"]),
        ("dump", "g"),
        ("focus", 2),
        ("grip", 2, -600, -350),                                       # the first terminal made small: lines scroll off
        ("keys", ["pgup"], []),                                        # its view goes back to them
        ("dump", "g1"),
        ("keys", ["pgdn"], []),                                        # and to the bottom again
        ("keys", ["pgup"], []),
        ("keys", typed("halt") + ["ret"], ["desktop: the shell ended, status 0 (disk synced)\n"]),  # a key: the bottom
        ("click-close", 2, ["desktop: closed terminal 2 (disk synced)\n"]),
        ("click-close", 1, ["desktop: closed browser 1\n"]),
        ("dump", "h"),                                                 # no window: the bar alone
        ("keys", ["f1"], ["desktop: open terminal 5\n"]),
        ("keys", typed("get " + HASH) + ["ret"], []),
        ("keys", ["f2"], ["desktop: web 3: open about:home\n"]),
        ("dump", "i"),
    ]


def notes_root(text):
    """The root after notes.txt is saved with `text` in an empty directory."""
    d = b"RDIR" + bytes([len(NOTES)]) + NOTES + hashlib.sha256(text).digest()
    return hashlib.sha256(d).hexdigest()


def second_session():
    return [
        ("dump", "a"),
        ("keys", ["alt-tab"] + ["g"] + typed("store:" + HASH) + ["ret"],
         ["desktop: web 1: page store:%s (%s) local\n" % (HASH, TEXT.decode())]),
        ("dump", "b"),
        # F3: an editor on notes.txt, which is not there yet; typed into; Ctrl-S saves it.
        ("keys", ["f3"], ["desktop: open editor 3 on notes.txt (0 bytes)\n"]),
        ("keys", typed("hello") + ["ret"] + typed("world"), []),
        ("dump", "c"),
        ("keys", ["ctrl-s"], ["desktop: saved notes.txt, root %s\n" % notes_root(NOTES_TEXT),
                              "desktop: web: the store has 3 objects"]),
        ("dump", "d"),
        # F4: the files window lists it; Enter opens it in a second editor.
        ("keys", ["f4"], ["desktop: open files 4 (1 names)\n"]),
        ("dump", "e"),
        ("keys", ["ret"], ["desktop: open editor 5 on notes.txt (11 bytes)\n"]),
        ("dump", "f"),
    ]


def third_session():
    """After a reboot: the saved file is listed, opens with its text, and Delete unbinds it."""
    return [
        ("dump", "a"),
        ("keys", ["f4"], ["desktop: open files 3 (1 names)\n"]),
        ("keys", ["ret"], ["desktop: open editor 4 on notes.txt (11 bytes)\n"]),
        ("dump", "b"),
        # The terminal's commands over names: ls, cat NAME, save NAME TEXT (the files window relists).
        ("focus", 2),
        ("keys", typed("ls") + ["ret"], ["notes.txt\n"]),
        ("keys", typed("cat notes.txt") + ["ret"], ["world\n"]),
        ("keys", typed("save b.txt hi there") + ["ret"],
         ["saved b.txt\n", "desktop: saved b.txt, root ", "desktop: web: the store has 5 objects"]),
        ("dump", "c"),
        # Delete in the files window unbinds the name selected: notes.txt, one down.
        ("focus", 3),
        ("keys", ["down", "delete"], ["desktop: unbound notes.txt, root ", "desktop: web: the store has 6 objects"]),
        ("dump", "d"),
        ("focus", 2),
        ("keys", typed("ls") + ["ret"], ["b.txt\n"]),
        ("keys", typed("cat notes.txt") + ["ret"], ["not found\n"]),
        ("dump", "e"),
        # Wave 19: a form in the browser window, its controls in the page: type into the text
        # field, Enter submits it (a POST of the values shown).
        ("focus", 1),
        ("keys", ["g"] + typed(SITE + "/inline.html") + ["ret"],
         ["desktop: web 1: got %s/inline.html (Sign in) not-secure\n" % SITE]),
        ("keys", ["n", "ret"] + typed("ie"), []),
        ("dump", "f"),
        ("keys", ["ret"], ["desktop: web 1: submit POST %s/echo\n" % SITE,
                           "desktop: web 1: got %s/echo (ECHO POST /echo) not-secure\n" % SITE]),
        ("dump", "g"),
        # Wave 21 (forms3): a form with a checkbox and a select: n to each, Space checks the box,
        # Enter on the select its next option (Coffee); the button sends the values shown.
        ("keys", ["g"] + typed(SITE + "/order.html") + ["ret"],
         ["desktop: web 1: got %s/order.html (Order) not-secure\n" % SITE]),
        ("keys", ["n", "n", "spc", "n", "ret"], []),
        ("dump", "h"),
        ("keys", ["n", "ret"], ["desktop: web 1: submit POST %s/echo\n" % SITE,
                                "desktop: web 1: got %s/echo (ECHO POST /echo) not-secure\n" % SITE]),
        ("dump", "i"),
        # Wave 29: a page that runs its scripts (tests/web.py's /script.html): its script builds
        # part of it; the button's click listener changes the heading and sets a timer.
        ("keys", ["g"] + typed(SITE + "/script.html") + ["ret"],
         ["desktop: web 1: got %s/script.html (Scripts) not-secure\n" % SITE,
          "desktop: web 1: scripted %s/script.html" % SITE, "desktop: web 1: console: built 3\n"]),
        ("dump", "j"),
        ("keys", ["n", "ret"], ["desktop: web 1: console: clicked\n", "desktop: web 1: console: timer\n"]),
        ("dump", "k"),
        # Wave 47 (wirecss): a page with @media (max-width) rules, then its window made narrower by
        # its grip: laid out and converted again at 62 columns (496 pixels), so the narrow rules apply.
        ("keys", ["g"] + typed(SITE + "/media.html") + ["ret"],
         ["desktop: web 1: got %s/media.html (Media) not-secure\n" % SITE]),
        ("dump", "l"),
        ("grip", 1, -500, 0),
        ("dump", "m"),
    ]


def apply(m, step):
    """Steps the model; returns the QMP commands of the step."""
    kind = step[0]
    m.d.new_step()                     # steps are seconds apart: no press is left to make a double click
    if kind == "keys":
        for k in step[1]:
            if k == "f11":
                m.deliver(m.d.maximize())
            elif k == "alt-tab":
                m.cycles += 1
                m.d.cycle()
            elif k == "f1":
                m.open_terminal(b"")
            elif k == "f2":
                m.open_browser()
            elif k == "f3":
                m.laid.append(m.open_editor(NOTES))
            elif k == "f4":
                m.laid.append(m.open_files())
            elif k in ("ctrl-s", "up", "down", "delete"):
                m.laid += m.special({"ctrl-s": "save"}.get(k, k))
            elif k in ("pgup", "pgdn"):
                f = m.d.focus()
                if f in m.terms:
                    m.terms[f].page(k == "pgup")
                    m.laid.append("desktop: terminal %d view %d lines back\n" % (f, m.terms[f].offset))
            else:
                m.key(key_byte(k))
        return [("keys",) + tuple(step[1])]
    if kind == "focus":
        cmds = []
        while m.d.focus() != step[1]:
            m.cycles += 1
            m.d.cycle()
            cmds.append("alt-tab")
        return [("keys",) + tuple(cmds)] if cmds else []
    if kind == "grip":                 # press 5 inside the frame's corner, move, release
        w = m.d.find(step[1])
        cmds = apply(m, ("move-to", w.x + w.s.w + 4 - 5, BAR_H + w.y + w.s.h + 24 - 5))
        cmds += apply(m, ("press",)) + apply(m, ("move", step[2], step[3])) + apply(m, ("release",))
        return cmds
    if kind == "dclick-bar":           # a double click on the title bar, 40 pixels in
        w = m.d.find(step[1])
        cmds = apply(m, ("move-to", w.x + 40, BAR_H + w.y + 12))
        for down in (True, False, True, False):
            m.pointer(m.mx, m.my, down)
        return cmds + [("dclick",)]
    if kind in ("move", "move-to", "click-link", "click-close"):
        if kind == "move":
            dx, dy = step[1], step[2]
        elif kind == "move-to":
            dx, dy = step[1] - m.mx, step[2] - m.my
        elif kind == "click-close":
            w = m.d.find(step[1])                    # the middle of its close button
            x, y = w.x + w.s.w - 8, BAR_H + w.y + 12
            dx, dy = x - m.mx, y - m.my
        else:
            wid = [w for w, (n, _) in m.webs.items() if n == step[1]][0]
            x, y = link_point(m, wid, step[2])
            dx, dy = x - m.mx, y - m.my
        cmds = [("move", str(dx), str(dy))]
        x, y = m.mx, m.my
        while dx or dy:                # tests/qmp.py moves in steps of at most 100 on each axis
            sx, sy = max(-100, min(100, dx)), max(-100, min(100, dy))
            x, y = min(max(0, x + sx), W - 1), min(max(0, y + sy), H - 1)
            m.pointer(x, y, m.d.down)
            dx, dy = dx - sx, dy - sy
        if kind in ("click-link", "click-close"):
            m.pointer(m.mx, m.my, True)
            m.pointer(m.mx, m.my, False)
            cmds.append(("click",))
        return cmds
    if kind in ("press", "release"):
        m.pointer(m.mx, m.my, kind == "press")
        return [(kind,)]
    return []


def qmp(sock, *args):
    subprocess.run([sys.executable, "tests/qmp.py", args[0], sock] + list(args[1:]), check=True,
                   stdout=subprocess.DEVNULL)


def wait(lines, text, seconds=90):
    for _ in range(seconds * 10):
        if any(text in l.replace("\r", "") for l in lines):
            return True
        time.sleep(0.1)
    print("FAIL desktop: %r never appeared" % text.strip())
    return False


def compare(path, m, when):
    """Every pixel of the dump against the model, the bar's clock within 90 s of the dump's time."""
    data = open(path, "rb").read()
    parts = data.split(maxsplit=4)
    if parts[:4] != [b"P6", b"1024", b"768", b"255"] or len(parts[4]) != W * H * 3:
        print("FAIL desktop: %s is not a 1024x768 P6 PPM" % path)
        return False
    body = parts[4]
    got = [(body[3 * i] << 16) | (body[3 * i + 1] << 8) | body[3 * i + 2] for i in range(W * H)]
    want = m.picture(b"")
    clock = None
    for d in sorted(range(-90, 91), key=abs):
        bar = deskm.Surface(W, BAR_H, BAR_BG)
        bar.text(8, 4, bar_text(int(when) + d), BAR_FG, BAR_BG)
        if got[:W * BAR_H] == bar.p:
            clock = bar_text(int(when) + d)[12:24].decode()
            break
    bad = [i for i in range(W * BAR_H, W * H) if got[i] != want.p[i]]
    for i in bad[:10]:
        print("  %s: pixel (%d, %d): got %06x, want %06x" % (path, i % W, i // W, got[i], want.p[i]))
    good = not bad and clock is not None
    print(("  ok: " if good else "FAIL desktop: ") + "%s: %d of %d pixels below the bar differ; the bar %s"
          % (path, len(bad), W * DESK_H, "shows %s" % clock if clock else "shows no time near the dump's"))
    return good


def boot(name, disk, steps, objects, net, root=None):
    """One boot: drive the steps, dump and compare. Returns whether all went as the model says."""
    sock, log_path = "build/%s.qmp" % name, "build/%s.log" % name
    cmd = ["timeout", "900", "qemu-system-x86_64", "-cpu", "max", "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none", "-vga", "std",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4", "-qmp", "unix:%s,server=on,wait=off" % sock,
           "-drive", "file=%s,format=raw,if=none,id=d0" % disk, "-device", "virtio-blk-pci,drive=d0,disable-modern=on"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/desktop.elf"]
    log = open(log_path, "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            pass_fds=web.qemulock.pass_fds())
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace")
            lines.append(line)
            log.write(line)
            log.flush()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    m = Model(objects, root)
    ok = True
    try:
        ok = (wait(lines, "desktop: ready\n") and wait(lines, "desktop: web 1: open about:home\n")
              and wait(lines, "desktop: web: the store has %d objects" % len(objects)) and wait(lines, m.frame() + "\n"))
        time.sleep(3)
        for step in steps:
            if not ok:
                break
            if step[0] == "dump":
                path = "build/%s-%s.ppm" % (name, step[1])
                if os.path.exists(path):
                    os.remove(path)
                qmp(sock, "dump", path)
                when = time.time()
                for _ in range(50):
                    if os.path.exists(path) and os.path.getsize(path) >= W * H * 3:
                        break
                    time.sleep(0.1)
                ok = compare(path, m, when) and ok
                continue
            for c in apply(m, step):
                qmp(sock, c[0], *c[1:])
            for text in (step[-1] if step[0] in ("keys", "click-link", "click-close") else []) + m.take_laid():
                ok = ok and wait(lines, text)
            ok = ok and wait(lines, m.frame() + "\n")
            time.sleep(2)              # the network thread's pictures arrive after the frame line
    finally:
        qemu.terminate()
        try:
            qemu.wait(10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()
        reader.join(5)
        log.close()
    if not ok:
        sys.stdout.writelines(lines[-15:])
    return ok, "".join(lines).replace("\r", ""), m


def main():
    web.qemulock.hold()   # both boots, the disk and the ports: one session under the QEMU lock
    disk = "build/desktop-disk.img"
    if os.path.exists(disk):
        os.remove(disk)
    open(disk, "wb").write(bytes(1 << 20))
    try:
        server = web.Server()
    except OSError as e:
        print("FAIL desktop: can't listen (%s)" % e)
        return 1
    stop = threading.Event()
    counts = {"dropped": 0}
    dns = fetchrig.Dns()
    card_sock, card_our = fetchrig.free_udp()
    hub_sock, hub_our = fetchrig.free_udp()
    card_qemu, hub_qemu = fetchrig.free_port(), fetchrig.free_port()
    net = ["-netdev", "dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (card_qemu, card_our),
           "-netdev", "user,id=u0", "-netdev", "hubport,id=h0,hubid=1,netdev=u0",
           "-netdev", "dgram,id=d1,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (hub_qemu, hub_our),
           "-netdev", "hubport,id=h1,hubid=1,netdev=d1"]
    relayer = threading.Thread(target=fetchrig.relay, daemon=True,
                               args=(card_sock, hub_sock, ("127.0.0.1", card_qemu), ("127.0.0.1", hub_qemu),
                                     stop, counts, dns, False, {web.PORT: server.port}))
    relayer.start()
    try:
        ok1, text1, m1 = boot("desktop1", disk, first_session(), {}, net)
        ok2, text2, m2 = boot("desktop2", disk, second_session(), m1.shell.objects, net) if ok1 else (False, "", None)
        ok3, text3, m3 = (boot("desktop3", disk, third_session(), m2.shell.objects, net, m2.shell.root)
                          if ok2 else (False, "", None))
    finally:
        stop.set()
        relayer.join(2)
        server.close()
    requests = [b"GET %s HTTP/1.1\r\nHost: www.web.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n" % p
                for p in (b"/index.doc", b"/about.doc", b"/inline.html")]

    def post(body):
        return (b"POST /echo HTTP/1.1\r\nHost: www.web.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n"
                b"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body))
    requests.append(post(web.form_body([(b"user", b"annie"), (b"pw", b""), (b"t", b"7")])))
    requests.append(b"GET /order.html HTTP/1.1\r\nHost: www.web.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n")
    # Wave 21: the checkbox checked, the select's second option: exactly the values shown.
    requests.append(post(web.form_body([(b"user", b"ann"), (b"milk", b"yes"), (b"drink", b"c"), (b"go", b"Order")])))
    requests.append(b"GET /script.html HTTP/1.1\r\nHost: www.web.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n")
    requests.append(b"GET /media.html HTTP/1.1\r\nHost: www.web.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n")   # wave 47
    checks = [
        (ok1, "the first boot went as the model says"),
        (ok2, "the second boot went as the model says"),
        (ok3, "the third boot went as the model says"),
        ("rattle image: 0 objects, root none" in text1, "the first boot found a blank store"),
        ("rattle image: 1 objects, root none" in text2, "the second boot found the object on the disk"),
        ("rattle image: 3 objects, root %s" % notes_root(NOTES_TEXT) in text3,
         "the third boot found the saved file's text and directory, and the root naming it"),
        (server.requests == requests, "the server's requests, with the User-Agent and Accept-Encoding headers: %d" % len(requests)),
        (all(q[3] and q[1] == 1 and q[2] == 1 for q in dns.queries) and {q[0] for q in dns.queries} == {"www.web.test"},
         "DNS asked only for www.web.test, A queries"),
    ]
    ok = True
    for good, what in checks:
        print(("  ok: " if good else "FAIL desktop: ") + what)
        ok = ok and good
    if server.requests != requests:
        print("  the server got: %r" % server.requests)
    print("PASS desktop" if ok else "FAIL desktop (logs: build/desktop1.log, build/desktop2.log, build/desktop3.log)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
