#!/usr/bin/env python3
"""The graphical browser (system/browse/gweb, wave 52) on the nucleus, driven over QMP.

Boots build/nucleus.elf with build/gweb.elf, a display, a disk whose store holds the six DejaVu
faces of system/font/data bound by name in its root directory (and the two test trust anchors of
tests/https.py), and the network card relayed to this script's servers as tests/web.py does
(www.web.test is 10.0.2.2; rsa.https.test the TLS 1.3 server with tests/https.py's RSA chain).
Both serve system/render/corpus under /c/ and the pages written below.

After each step the script waits for the frame line the browser logs and dumps the screen at the
points listed. A dump is compared pixel for pixel (tolerance zero) with the frame composed here:
the viewport (rows 32 to 743) is `render_demo PAGE OUT 1024 --vh 712 --scroll Y --fonts
system/font/data` of the same page file (render's own demo, on Linux, from the same sheets and
pictures), the chrome is drawn by this script's model of system/browse/specs/Chrome.antt (doc's
check.py font for the text), and the pointer (a 6 x 10 box with a 4 x 8 inside) on top.

Steps (dumps in build/gweb-NAME.ppm, PNG copies in the scratch directory below): a styled corpus
page over http (a); a long page scrolled by j and Space/k (b, c); links: Tab focus (d), Tab/Enter,
the back button (e), f forward with its scroll position, the pointer on a link (f), a click on it
(g), the address field opened by a click and typed into (h), Enter (i); the styled page over https
with the padlock (secure); a form: a click on a checkbox (checked), a click on a text field and
typing (typing), Enter submitting (the server's POST body checked; joined); a scripted page as its
script built it (script0), a click on a box with a listener (script1), a click on a button whose
listener prevents the submit (script2); (wave 54) a page that counts its visits in localStorage
(store1), then q (the profile saved) and a second boot on the same disk, where the page counts its
second visit (store2: localStorage came back from the profile). Then build/desktop.elf on a disk with the faces: F5 opens a
graphical window, a page is loaded (desk-a) and a link clicked (desk-b); the window's contents are
compared the same way (but the desk's pointer and resize grip). `--desktop-only` runs that part;
`--no-store` skips the second boot.

The serial logs are build/gweb.log and build/gweb-boot2.log. Exit status 0 on a pass.
"""
import hashlib, importlib.util, os, re, struct, subprocess, sys, threading, time
sys.dont_write_bytecode = True

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


web = module("webrig", "tests/web.py")          # servers, relay, DNS, QMP helpers, TLS rig
doccheck = web.model                            # session.py: doc's check.py Surface and font
fetchrig, tlsrig, qemulock = web.fetchrig, web.tlsrig, web.qemulock
fetchrig.NAMES = {n: bytes([10, 0, 2, 2]) for n in ("www.web.test", "rsa.https.test")}

PORT = 8092
SITE = "http://www.web.test:%d" % PORT
TLS = "https://rsa.https.test:8443"
OUT = "/tmp/claude-1000/s/640752285673/scratchpad/gweb"
W, H, BAR_H, STATUS_H, VIEW_H = 1024, 768, 32, 24, 712
CORPUS = "system/render/corpus"
FONTS = "system/font/data"
FACES = ["DejaVuSans.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans-Bold.ttf", "DejaVuSerif.ttf",
         "DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf"]
HELP = b"j/k scroll  Space/u page  Tab/n/p focus  Enter follow  b back  f forward  g go to  q quit"

# ---- Chrome colours (system/browse/specs/Chrome.antt)
BAR, TEXT, LOAD = 0x3b4252, 0xeceff4, 0x5e81ac
BTN, BTN_OFF, BTN_OFF_TEXT = 0x4c566a, 0x2e3440, 0x6b7385
SECURE_BG, LOCK, PLAIN_BG, LOCAL_BG = 0x2e7d32, 0xfdd835, 0xbf616a, 0x434c5e
FIELD, FIELD_TEXT = 0xeceff4, 0x2e3440
EDGE, FILL = 0x000000, 0xffffff
FOCUS = 0x5e81ac

# ---- Pages written here
LONG = (b"<!doctype html><html><head><title>Long</title><style>body{font-family:serif} p{margin:0 0 12px 0}"
        b" h1{color:#204080}</style></head><body><h1>A long page</h1>"
        + b"".join(b"<p>Paragraph %d: the quick brown fox jumps over the lazy dog, again and again.</p>" % i
                   for i in range(1, 61))
        + b"<p><a href=\"/c/01-plain.html\">the end</a></p></body></html>")
LINKS = (b"<!doctype html><html><head><title>Links</title><style>body{font-family:sans-serif;font-size:20px}"
         b" a{color:#1a5fb4}</style></head><body><h1>Links</h1><p>Go to <a href=\"/c/01-plain.html\">plain</a>"
         b" or <a href=\"long.html\">long</a> or <a href=\"/c/13-vars.html\">vars</a>.</p></body></html>")
FORM = (b"<!doctype html><html><head><title>Join</title><style>body{font-family:sans-serif;font-size:18px}"
        b" input,select,button{font-size:18px}</style></head><body><h1>Join the club</h1>"
        b"<form action=\"/join\" method=\"post\"><p>Name: <input type=\"text\" name=\"n\"%s></p>"
        b"<p><input type=\"checkbox\" name=\"news\"%s> Send me news</p>"
        b"<p>Plan: <select name=\"plan\"><option>Basic</option><option>Gold</option></select></p>"
        b"<p><input type=\"submit\" value=\"Join\"></p></form></body></html>")
SCRIPT = (b"<!doctype html><html><head><title>Scripted</title><style>body{font-family:sans-serif;font-size:18px}"
          b" .box{background:#dde7f5;padding:12px;margin:8px 0;border:2px solid #1c71d8} .on{background:#f6d32d;color:#7a1414}"
          b" button{font-size:18px}</style></head><body>"
          b"<h1 id=\"h\">%s</h1><div id=\"list\">%s</div><div class=\"%s\" id=\"card\">%s</div>"
          b"<form action=\"/never\"><p><button id=\"go\" name=\"go\">Change the heading</button></p></form>\n<script>\n"
          b"document.getElementById(\"h\").textContent = \"Built by a script\";\n"
          b"var list = document.getElementById(\"list\");\n"
          b"for (var i = 1; i <= 3; i = i + 1) { var p = document.createElement(\"p\"); p.textContent = \"Item \" + i + \" of the list\"; list.appendChild(p); }\n"
          b"document.getElementById(\"card\").addEventListener(\"click\", function (e) {\n"
          b"  var c = document.getElementById(\"card\"); c.textContent = \"The box was clicked\"; c.className = \"box on\"; console.log(\"card clicked\"); });\n"
          b"document.getElementById(\"go\").addEventListener(\"click\", function (e) {\n"
          b"  e.preventDefault(); document.getElementById(\"h\").textContent = \"Changed by a click\"; console.log(\"button clicked\"); });\n"
          b"</script>\n</body></html>")
# (Wave 54) localStorage across a reboot: each load counts its visits in localStorage.
STORE = (b"<!doctype html><html><head><title>Stored</title><style>body{font-family:sans-serif;font-size:22px}"
         b" h1{color:#1c71d8}</style></head><body><h1 id=\"h\">%s</h1><p>This count is kept in localStorage.</p>\n<script>\n"
         b"var n = Number(localStorage.getItem(\"visits\") || 0) + 1;\n"
         b"localStorage.setItem(\"visits\", String(n));\n"
         b"document.getElementById(\"h\").textContent = \"Visit \" + n + \" of this page\";\n"
         b"</script>\n</body></html>")
# (Wave 57) A counter driven by the keyboard: keydown of k counts (its default, the browser's own
# key, prevented), its key and code shown; any other key is the browser's.
KEYS = (b"<!doctype html><html><head><title>Keys</title><style>body{font-family:sans-serif;font-size:22px}"
        b" h1{color:#1c71d8}</style></head><body><h1 id=\"h\">%s</h1><p id=\"k\">%s</p>\n<script>\n"
        b"var n = 0;\n"
        b"document.addEventListener(\"keydown\", function (e) {\n"
        b"  if (e.key !== \"k\") return; e.preventDefault(); n = n + 1;\n"
        b"  document.getElementById(\"h\").textContent = \"Count \" + n;\n"
        b"  document.getElementById(\"k\").textContent = \"Last key \" + e.key + \" code \" + e.code; console.log(\"key \" + n); });\n"
        b"document.getElementById(\"h\").textContent = \"Count 0\";\n"
        b"</script>\n</body></html>")
# (Wave 57) A box that follows the mouse: mouseover/mouseout colour it, mousemove on the document
# writes the pointer's client coordinates.
MOUSE = (b"<!doctype html><html><head><title>Mouse</title><style>body{font-family:sans-serif;font-size:22px}"
         b" .box{background:#dde7f5;padding:30px;margin:8px 0;border:2px solid #1c71d8} .on{background:#f6d32d;color:#7a1414}"
         b"</style></head><body><h1 id=\"h\">%s</h1><div class=\"%s\" id=\"box\">%s</div><p>Below the box.</p>\n<script>\n"
         b"var box = document.getElementById(\"box\");\n"
         b"box.addEventListener(\"mouseover\", function (e) { box.className = \"box on\"; box.textContent = \"The pointer is in the box\"; });\n"
         b"box.addEventListener(\"mouseout\", function (e) { box.className = \"box\"; box.textContent = \"The pointer left the box\"; });\n"
         b"document.addEventListener(\"mousemove\", function (e) {\n"
         b"  document.getElementById(\"h\").textContent = \"Pointer at \" + e.clientX + \", \" + e.clientY; });\n"
         b"</script>\n</body></html>")
# (Wave 57) A page that moves through its own history: n pushes the next page (pushState),
# popstate shows the entry's state; the address bar follows.
SPA = (b"<!doctype html><html><head><title>SPA</title><style>body{font-family:sans-serif;font-size:22px}"
       b" h1{color:#1c71d8}</style></head><body><h1 id=\"h\">%s</h1><p>Press n for the next page.</p>\n<script>\n"
       b"var n = 1;\n"
       b"function show(k) { document.getElementById(\"h\").textContent = \"Page \" + k; }\n"
       b"document.addEventListener(\"keydown\", function (e) { if (e.key !== \"n\") return; e.preventDefault(); n = n + 1;\n"
       b"  history.pushState({ n: n }, \"\", \"/spa/\" + n); show(n); console.log(\"pushed \" + n + \" \" + history.length); });\n"
       b"window.addEventListener(\"popstate\", function (e) { n = e.state === null ? 1 : e.state.n; show(n);\n"
       b"  console.log(\"popped \" + n + \" \" + location.pathname); });\n"
       b"show(n);\n</script>\n</body></html>")
# (Wave 57) A page reading its layout: r writes the box's getBoundingClientRect and whether the
# view is at least 600 px wide (matchMedia).
RECT = (b"<!doctype html><html><head><title>Rect</title><style>body{font-family:sans-serif;font-size:22px}"
        b" .box{background:#dde7f5;margin:8px 20px;padding:10px;width:300px}</style></head><body><h1>Geometry</h1>"
        b"<div class=\"box\" id=\"box\">A box</div><p id=\"out\">%s</p>\n<script>\n"
        b"document.addEventListener(\"keydown\", function (e) { if (e.key !== \"r\") return; e.preventDefault();\n"
        b"  var r = document.getElementById(\"box\").getBoundingClientRect();\n"
        b"  document.getElementById(\"out\").textContent = \"Box at \" + r.left + \", \" + r.top + \" size \" + r.width + \" x \" + r.height\n"
        b"    + (matchMedia(\"(min-width: 600px)\").matches ? \" wide\" : \" narrow\"); console.log(\"rect \" + r.top); });\n"
        b"</script>\n</body></html>")
# (Wave 67) A tall page whose wheel listener cancels the scroll and counts the turns.
WHEEL = (b"<!doctype html><html><head><title>Wheel</title><style>body{font-family:sans-serif;font-size:22px}"
         b" h1{color:#1c71d8} p{height:300px}</style></head><body><h1 id=\"h\">%s</h1>"
         + b"".join(b"<p>Block %d</p>" % i for i in range(1, 9)) + b"\n<script>\nvar n = 0;\n"
         b"window.addEventListener(\"wheel\", function (e) { e.preventDefault(); n = n + 1;\n"
         b"  document.getElementById(\"h\").textContent = \"Wheel \" + n + \" \" + e.deltaY; console.log(\"wheel \" + n + \" \" + e.deltaY); });\n"
         b"</script>\n</body></html>")
ITEMS = b"".join(b"<p>Item %d of the list</p>" % i for i in (1, 2, 3))
EXTRA = {"/script.html": SCRIPT % (b"Not built", b"", b"box", b"Click this box"), "/store.html": STORE % b"Not counted", "/keys.html": KEYS % (b"Not run", b"No key yet"),
         "/mouse.html": MOUSE % (b"No pointer yet", b"box", b"Move the pointer here"),
         "/spa.html": SPA % b"Not run", "/rect.html": RECT % b"Press r", "/wheel.html": WHEEL % b"No wheel yet",
         "/long.html": LONG, "/links.html": LINKS, "/form.html": FORM % (b" placeholder=\"Your name\"", b"")}


# ---- (Wave 62) Tree construction, encodings, base, refresh, icon, SVG
def png_bytes(w, h, px):
    """A PNG file of w x h opaque pixels 0xRRGGBB (row after row)."""
    import zlib
    raw = b"".join(b"\x00" + b"".join(struct.pack(">I", p)[1:] for p in px[y * w:(y + 1) * w]) for y in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


STYLE62 = b"<style>body{font-family:sans-serif;font-size:22px} td{border:1px solid #444;padding:4px}</style>"
# Misnested markup: the adoption agency algorithm (b and i, a link split by a div), implied end
# tags (p, li), foster parenting (text in a table). The variant is the tree the HTML standard
# builds, written out well nested (each element closed where the standard closes it).
MISNEST = (b"<!doctype html><html><head><title>Misnested</title>" + STYLE62 + b"</head><body><h1>Misnested</h1>"
           b"<p><b>bold <i>both</b> italic</i> plain</p><p>one<p>two<table><tr><td>cell</td></tr>stray</table>"
           b"<ul><li>a<li>b</ul><p><a href=\"/c/13-vars.html\">link <div>block</div> after</a></p></body></html>")
MISNEST_TREE = (b"<!doctype html><html><head><title>Misnested</title>" + STYLE62 + b"</head><body><h1>Misnested</h1>"
                b"<p><b>bold <i>both</i></b><i> italic</i> plain</p><p>one</p><p>two</p>stray<table><tbody><tr><td>cell</td></tr></tbody></table>"
                b"<ul><li>a</li><li>b</li></ul><p><a href=\"/c/13-vars.html\">link </a></p><div><a href=\"/c/13-vars.html\">block</a></div>"
                b"<a href=\"/c/13-vars.html\"> after</a><p></p></body></html>")
TEXT62 = "<h1>Caf\u00e9 \u201cquoted\u201d \u20ac 5</h1><p>na\u00efve r\u00e9sum\u00e9 \u00fcber</p>"
W1252 = (b"<!doctype html><html><head><meta charset=windows-1252><title>1252</title>" + STYLE62 + b"</head><body>"
         + TEXT62.encode("cp1252") + b"</body></html>")
W1252_UTF8 = (b"<!doctype html><html><head><meta charset=utf-8><title>1252</title>" + STYLE62 + b"</head><body>"
              + TEXT62.encode("utf-8") + b"</body></html>")
U16_TEXT = "<!doctype html><html><head><title>UTF-16</title>" + STYLE62.decode() + "</head><body>" + TEXT62 + "</body></html>"
U16 = b"\xff\xfe" + U16_TEXT.encode("utf-16-le")
BASE62 = (b"<!doctype html><html><head><title>Base</title><base href=\"/c/\">" + STYLE62 + b"</head><body>"
          b"<h1>Base</h1><p><a href=\"13-vars.html\">a link relative to the base</a></p></body></html>")
REFRESH62 = (b"<!doctype html><html><head><title>Refresh</title><meta http-equiv=\"refresh\" content=\"1; url=/c/13-vars.html\">"
             + STYLE62 + b"</head><body><h1>Refreshing</h1></body></html>")
ICON_PX = [(0xcc2222 if x < 8 else 0x2222cc) if y < 8 else (0x22aa22 if x < 8 else 0xeeaa00) for y in range(16) for x in range(16)]
ICON62 = (b"<!doctype html><html><head><title>Icon</title><link rel=\"icon\" href=\"/icon.png\">" + STYLE62
          + b"</head><body><h1>A page with an icon</h1></body></html>")
SVG_PIC = (b"<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"40\" height=\"20\"><rect x=\"0\" y=\"0\" width=\"20\" height=\"20\" fill=\"#cc2222\"/>"
           b"<rect x=\"20\" y=\"0\" width=\"20\" height=\"20\" fill=\"#2222cc\"/></svg>")
SVG_PIC_PX = [0xcc2222 if x < 20 else 0x2222cc for y in range(20) for x in range(40)]
SVG_INL_PX = [0x22aa22 if y < 15 else 0xaaaa22 for y in range(30) for x in range(30)]
SVG62 = (b"<!doctype html><html><head><title>SVG</title>" + STYLE62 + b"</head><body><h1>SVG</h1>"
         b"<p>An SVG image <img src=\"/pic.svg\" alt=\"svg\"> and an inline one "
         b"<svg width=\"30\" height=\"30\" viewBox=\"0 0 30 30\"><rect width=\"30\" height=\"15\" fill=\"#22aa22\"/>"
         b"<rect y=\"15\" width=\"30\" height=\"15\" fill=\"#aaaa22\"/></svg> in a line.</p></body></html>")
SVG62_REF = (b"<!doctype html><html><head><title>SVG</title>" + STYLE62 + b"</head><body><h1>SVG</h1>"
             b"<p>An SVG image <img src=\"svgpic.png\" alt=\"svg\"> and an inline one "
             b"<img src=\"svginl.png\" width=\"30\" height=\"30\"> in a line.</p></body></html>")
EXTRA.update({"/misnest.html": MISNEST, "/w1252.html": W1252, "/u16.html": U16, "/base.html": BASE62,
              "/refresh.html": REFRESH62, "/icon.html": ICON62, "/icon.png": png_bytes(16, 16, ICON_PX),
              "/svg.html": SVG62, "/pic.svg": SVG_PIC})


def joined(body):
    """The page the server answers a POST to /join with: the body it got."""
    return (b"<!doctype html><html><head><title>Joined</title></head><body><h1>Welcome</h1><p>You sent: <code>"
            + body.replace(b"&", b"&amp;").replace(b"<", b"&lt;") + b"</code></p></body></html>")


def page_file(path):
    """The local file a path of the site names (for render_demo); a path of VARIANTS is the page
    as the browser is to draw it (the controls' values written in)."""
    if path.startswith("/c/"):
        return os.path.join(CORPUS, path[3:])
    name = os.path.join(OUT, "site" + path.replace("/", "_").replace("?", "_"))
    open(name, "wb").write(VARIANTS[path] if path in VARIANTS else EXTRA[path])
    return name


VARIANTS = {
    "/script.html?built": SCRIPT % (b"Built by a script", ITEMS, b"box", b"Click this box"),
    "/script.html?card": SCRIPT % (b"Built by a script", ITEMS, b"box on", b"The box was clicked"),
    "/script.html?go": SCRIPT % (b"Changed by a click", ITEMS, b"box on", b"The box was clicked"),
    "/keys.html?3": KEYS % (b"Count 3", b"Last key k code KeyK"),
    "/wheel.html?2": WHEEL % b"Wheel 2 -48",
    "/spa.html?2": SPA % b"Page 2",
    "/spa.html?3": SPA % b"Page 3",
    "/store.html?1": STORE % b"Visit 1 of this page",
    "/store.html?2": STORE % b"Visit 2 of this page",
    "/form.html?checked": FORM % (b" placeholder=\"Your name\"", b" checked"),
    "/form.html?ada": FORM % (b" placeholder=\"Your name\" value=\"Ada\"", b" checked"),
    "/misnest.html?tree": MISNEST_TREE,
    "/w1252.html?utf8": W1252_UTF8,
    "/u16.html?utf8": U16_TEXT.encode("utf-8"),
    "/svg.html?ref": SVG62_REF,
}


def body_of(path):
    if path.startswith("/c/"):
        f = os.path.join(CORPUS, path[3:].split("?")[0])
        if os.path.isfile(f):
            return open(f, "rb").read()
        return None
    return EXTRA.get(path)


def ctype(path):
    p = path.split("?")[0]
    if p == "/join":
        return b"text/html"
    for ext, t in ((".html", b"text/html"), (".css", b"text/css"), (".png", b"image/png"), (".svg", b"image/svg+xml"),
                   (".jpg", b"image/jpeg"), (".gif", b"image/gif")):
        if p.endswith(ext):
            return t
    return b"text/plain"


class Server(web.Server):
    """HTTP for the guest: the corpus under /c/ and the pages above; every request logged."""

    def serve(self, conn):
        conn.settimeout(60)
        data = b""
        try:
            while b"\r\n\r\n" not in data:
                more = conn.recv(4096)
                if not more:
                    break
                data += more
            head, _, rest = data.partition(b"\r\n\r\n")
            m = re.search(rb"\r\ncontent-length: *(\d+)", head, re.I)
            while m and len(rest) < int(m.group(1)):
                more = conn.recv(4096)
                if not more:
                    break
                rest += more
                data += more
            self.requests.append(data)
            path = data.split(b" ")[1].decode() if data.count(b" ") >= 2 else ""
            body = body_of(path)
            if path == "/join":
                body = joined(rest)
                EXTRA["/join"] = body
            if body is None:
                conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Type: text/plain\r\nContent-Length: 9\r\n\r\nnot found")
            else:
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %d\r\n\r\n" % (ctype(path), len(body)) + body)
            while conn.recv(4096):
                pass
        except OSError:
            pass
        finally:
            conn.close()


def tls_pages():
    pages = {}
    for name in os.listdir(CORPUS):
        body = open(os.path.join(CORPUS, name), "rb").read()
        pages["/c/" + name] = web.tls_page(b"200 OK", ctype(name), body, b"")
    for path, body in EXTRA.items():
        pages[path] = web.tls_page(b"200 OK", ctype(path), body, b"")
    return pages


# ---- The disk: the faces bound by name in the root directory, and the test anchors
def put_record(o):
    head = b"\x03" + hashlib.sha256(o).digest() + struct.pack("<Q", len(o))
    return head + struct.pack("<I", web.crc32c(head)) + o


def root_record(h):
    head = b"\x02" + h
    return head + struct.pack("<I", web.crc32c(head))


def directory(entries):
    return b"RDIR" + b"".join(bytes([len(n)]) + n + h for n, h in sorted(entries))


def disk_image(path, ders):
    faces = [(n.encode(), open(os.path.join(FONTS, n), "rb").read()) for n in FACES]
    d = directory([(n, hashlib.sha256(b).digest()) for n, b in faces])
    objs = [b for _, b in faces] + [web.ANCHOR_TAG + ders["rroot"], web.ANCHOR_TAG + ders["eroot"], d]
    log = b"".join(put_record(o) for o in objs) + root_record(hashlib.sha256(d).digest())
    size = 8 << 20
    open(path, "wb").write(log + bytes(size - len(log)))


# ---- The model of the frame
class Frame:
    def __init__(self, w=W, h=H):
        self.w, self.h = w, h
        self.s = doccheck.Surface(w, h, 0)

    def view(self, ppm):
        """Rows 32.. from a render_demo viewport PPM (w x h - 56)."""
        data = open(ppm, "rb").read()
        parts = data.split(maxsplit=4)
        w, vh = self.w, self.h - BAR_H - STATUS_H
        assert parts[:4] == [b"P6", str(w).encode(), str(vh).encode(), b"255"], parts[:4]
        body = parts[4]
        for i in range(w * vh):
            self.s.p[(BAR_H + i // w) * w + i % w] = (body[3 * i] << 16) | (body[3 * i + 1] << 8) | body[3 * i + 2]

    def button(self, x, a, on):
        bg, fg = (BTN, TEXT) if on else (BTN_OFF, BTN_OFF_TEXT)
        self.s.fill_rect(x, 4, 24, 24, bg)
        self.s.text(x + 8, 8, a, fg, bg)

    def chrome(self, addr, status, secure, web_, back, fwd, busy):
        s = self.s
        W, H = self.w, self.h
        s.fill_rect(0, 0, W, BAR_H, BAR)
        self.button(4, b"<", back)
        self.button(32, b">", fwd)
        if secure:
            s.fill_rect(60, 4, 24, 24, SECURE_BG)
            s.fill_rect(66, 7, 12, 9, LOCK)
            s.fill_rect(69, 10, 6, 6, SECURE_BG)
            s.fill_rect(64, 15, 16, 11, LOCK)
            s.fill_rect(71, 18, 2, 4, SECURE_BG)
        elif web_:
            s.fill_rect(60, 4, 24, 24, PLAIN_BG)
            s.text(68, 8, b"!", TEXT, PLAIN_BG)
        else:
            s.fill_rect(60, 4, 24, 24, LOCAL_BG)
            s.text(68, 8, b"i", TEXT, LOCAL_BG)
        s.fill_rect(88, 4, W - 92, 24, FIELD)
        s.text(92, 8, addr, FIELD_TEXT, FIELD)
        bg = LOAD if busy else BAR
        s.fill_rect(0, H - STATUS_H, W, STATUS_H, bg)
        s.text(8, H - 20, status, TEXT, bg)

    def ring(self, x0, y0, x1, y1, sy):
        """The focus ring (gweb's paint_view) around page rectangle x0..x1, y0..y1, scrolled sy."""
        if not (y1 > sy and y0 < sy + VIEW_H):
            return
        top, bot = max(0, y0 - sy - 2), y1 - sy + 2
        left, right = max(0, x0 - 2), x1 + 2
        w, h = right - left, bot - top
        for (x, y, rw, rh) in ((left, top, w, 2), (left, bot - 2, w, 2), (left, top, 2, h), (right - 2, top, 2, h)):
            self.view_fill(x, y, rw, rh, FOCUS)

    def view_fill(self, x, y, rw, rh, c):
        for yy in range(y, y + rh):
            for xx in range(x, x + rw):
                if 0 <= xx < W and 0 <= yy < VIEW_H:
                    self.s.p[(yy + BAR_H) * W + xx] = c

    def pointer(self, x, y):
        self.s.fill_rect(x, y, 6, 10, EDGE)
        self.s.fill_rect(x + 1, y + 1, 4, 8, FILL)


def render_view(path, scroll, name, w=W, vh=VIEW_H, focus=None):
    out = os.path.join(OUT, "want-%s.ppm" % name)
    more = [] if focus is None else ["--focus", str(focus)]
    r = subprocess.run(["build/render_demo", page_file(path), out, str(w), "--vh", str(vh), "--scroll", str(scroll),
                        "--fonts", FONTS] + more, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    info = r.stdout.decode()
    height = int(re.search(r"height: (\d+)", info).group(1))
    links = [(int(a), int(b), int(c), int(d), e) for a, b, c, d, e in
             re.findall(r"^link (\d+),(\d+) (\d+)x(\d+) (.*)$", info, re.M)]
    controls = [(int(a), int(b), int(c), int(d), int(n), e) for a, b, c, d, n, e in
                re.findall(r"^control (\d+),(\d+) (\d+)x(\d+) (\d+) ?(.*)$", info, re.M)]
    return out, height, links, controls


def compare(path, frame, name):
    data = open(path, "rb").read()
    parts = data.split(maxsplit=4)
    if parts[:4] != [b"P6", b"1024", b"768", b"255"] or len(parts[4]) != W * H * 3:
        print("FAIL gweb: %s: not a 1024x768 P6 PPM" % path)
        return False
    body, bad = parts[4], 0
    rows = set()
    for i, p in enumerate(frame.s.p):
        got = (body[3 * i] << 16) | (body[3 * i + 1] << 8) | body[3 * i + 2]
        if got != p:
            if bad < 8:
                print("  %s: pixel (%d, %d): got %06x, want %06x" % (name, i % W, i // W, got, p))
            bad += 1
            rows.add(i // W)
    print("  %s: %d of %d pixels differ%s" % (name, bad, W * H, (" (rows %d..%d)" % (min(rows), max(rows))) if rows else ""))
    return bad == 0


def to_png(ppm, png):
    try:
        from PIL import Image
        Image.open(ppm).save(png)
        return True
    except Exception:
        return False


# ---- Driving
class Rig:
    def __init__(self, sock, lines):
        self.sock, self.lines = sock, lines
        self.px, self.py = 512, 384
        self.mark = 0

    def qmp(self, *args):
        web.qmp(self.sock, *args)

    def since(self):
        return self.lines[self.mark:]

    def keys(self, ks):
        self.mark = len(self.lines)
        self.qmp("keys", *ks)

    def move(self, x, y):
        x, y = max(0, min(W - 1, x)), max(0, min(H - 1, y))
        self.mark = len(self.lines)
        # PS/2 counts up as positive (the decoder moves the pointer down for a negative dy).
        self.qmp("move", str(x - self.px), str(y - self.py))
        self.px, self.py = x, y

    def click(self):
        self.mark = len(self.lines)
        self.qmp("click")

    def wheel(self, dz):
        """(Wave 67) The wheel turned dz steps (positive: down)."""
        self.mark = len(self.lines)
        self.qmp("wheel", str(dz))

    def wait(self, pattern, seconds=120):
        """Waits for a line (since the last action) that matches the regular expression."""
        rx = re.compile(pattern)
        for _ in range(seconds * 10):
            for l in self.lines[self.mark:]:
                if rx.search(l):
                    return l
            time.sleep(0.1)
        print("FAIL gweb: %r never appeared" % pattern)
        return None

    def quiet(self, seconds=2.5, most=60):
        """Waits until the log is still for `seconds` (the page's sheets and pictures in)."""
        n, still = len(self.lines), 0.0
        for _ in range(int(most * 10)):
            time.sleep(0.1)
            if len(self.lines) == n:
                still += 0.1
                if still >= seconds:
                    return True
            else:
                n, still = len(self.lines), 0.0
        return False

    def last_frame(self):
        for l in reversed(self.lines):
            if l.startswith("gweb: shown "):
                return l
        return ""

    def dump(self, name):
        path = "build/gweb-%s.ppm" % name
        if os.path.exists(path):
            os.remove(path)
        time.sleep(0.5)
        self.qmp("dump", path)
        return path


def frame_info(line):
    m = re.search(r"target (\S+) scroll (\d+) height (\d+) sel (\S+) ptr (\d+),(\d+) mark (\S+)", line)
    return m.groups() if m else None


def resolve(base, href):
    from urllib.parse import urljoin
    return urljoin(base, href)


def by_link(links):
    """The page's links as the browser numbers them (first appearance of each target), each with
    the union of its areas."""
    out = []
    for x, y, w, h, href in links:
        for e in out:
            if e[0] == href:
                e[1] = (min(e[1][0], x), min(e[1][1], y), max(e[1][2], x + w), max(e[1][3], y + h))
                break
        else:
            out.append([href, (x, y, x + w, y + h)])
    return out


def check_dump(rig, name, path_on_site, url, secure, back, fwd, status=None, editing=None, focus=None, typing=False, icon=None):
    """Dumps the screen and compares it with the frame composed from render_demo and the model:
    the scroll position and focused link from the browser's last frame line, the status line
    (unless given) the link under the pointer, else the focused link, else the help line. A
    focused control is named (`focus`: its name); `typing` draws its caret."""
    line = rig.last_frame()
    info = frame_info(line)
    if info is None:
        print("FAIL gweb: no frame line before dump %s" % name)
        return False
    y = int(info[1])
    got = rig.dump(name)
    want_view, height, links, controls = render_view(path_on_site, y, name)
    if focus is not None:
        # (Wave 62) a focused control's ring is render's (paint_page_f), as render_demo --focus
        # draws it
        node = [c[4] for c in controls if c[5] == focus][0]
        want_view, height, links, controls = render_view(path_on_site, y, name, focus=node)
    f = Frame()
    f.view(want_view)
    numbered = by_link(links)
    if focus is not None:
        fr = [c for c in controls if c[4] == node]
        x0, y0 = min(c[0] for c in fr), min(c[1] for c in fr)
        x1, y1 = max(c[0] + c[2] for c in fr), max(c[1] + c[3] for c in fr)
        if typing and y1 > y and y0 < y + VIEW_H:
            last = fr[-1]
            f.view_fill(last[0] + last[2] + 1, last[1] - y, 2, last[3], 0x000000)
    elif info[3] != "none":
        k = int(info[3])
        x0, y0, x1, y1 = numbered[k][1]
        f.ring(x0, y0, x1, y1, y)
    if status is None:
        status = HELP
        if info[3] != "none" and focus is None:
            status = b"link: " + resolve(url, numbered[int(info[3])][0]).encode()
        if BAR_H <= rig.py < BAR_H + VIEW_H:
            py = rig.py - BAR_H + y
            for lx, ly, lw, lh, href in links:
                if lx <= rig.px < lx + lw and ly <= py < ly + lh:
                    status = b"link: " + resolve(url, href).encode()
                    break
    addr = url.encode() if editing is None else editing.encode() + b"_"
    f.chrome(addr, status, secure, url.startswith("http"), back, fwd, False)
    if icon is not None:
        # (Wave 62) the page's icon, 16 x 16, at the right end of the address field
        for k, c in enumerate(icon):
            f.s.p[(8 + k // 16) * W + W - 24 + k % 16] = c
    f.pointer(rig.px, rig.py)
    ok = compare(got, f, name)
    if int(info[2]) != height:
        print("FAIL gweb: %s: the browser's page height %s, render_demo's %d" % (name, info[2], height))
        ok = False
    to_png(got, os.path.join(OUT, "gweb-%s.png" % name))
    return ok


def links_of(path):
    return render_view(path, 0, "links")[2]


def controls_of(path):
    return render_view(path, 0, "controls")[3]


def shown(rig, url, extra=""):
    """Waits for a frame of page `url` (and anything after it in the line), then for quiet."""
    l = rig.wait(r"^gweb: shown .* target " + re.escape(url) + " " + extra)
    rig.quiet()
    return l is not None


def load(rig, url):
    rig.keys(["g"] + web.typed(url) + ["ret"])
    got = rig.wait(r"^gweb: (got|failed) " + re.escape(url))
    if got is None:
        return False
    if got.startswith("gweb: got "):
        # The layout can come more than `quiet`'s 2.5 s after the page (a profile save or a
        # script in between): wait for it, without failing if it never names this address.
        rx = re.compile(r"^gweb: laid out " + re.escape(url) + " ")
        for _ in range(200):
            if any(rx.search(l) for l in rig.lines[rig.mark:]):
                break
            time.sleep(0.1)
    rig.quiet()
    return True


def session(rig, server, tls):
    results = []

    def check(good, what):
        results.append((good, what))
        print(("  ok: " if good else "FAIL gweb: ") + what)
        return good

    # Park the pointer on the status line's right end (no link under it).
    rig.move(1016, 758)
    # 1: a styled corpus page over http: viewport pixel-equal to render_demo, chrome to the model.
    u = SITE + "/c/02-styled.html"
    check(load(rig, u), "loaded %s" % u)
    check(check_dump(rig, "a", "/c/02-styled.html", u, False, True, False), "dump a: 02-styled.html over http")
    # A long page, scrolled by keys: j three times (120 px), then Space (a page), then k.
    u = SITE + "/long.html"
    check(load(rig, u), "loaded %s" % u)
    rig.keys(["j", "j", "j"])
    rig.wait(r"^gweb: shown .* scroll 120 ")
    check(check_dump(rig, "b", "/long.html", u, False, True, False), "dump b: the long page scrolled 120 px")
    rig.keys(["spc", "k"])
    rig.wait(r"^gweb: shown .* scroll 752 ")
    check(check_dump(rig, "c", "/long.html", u, False, True, False), "dump c: scrolled 752 px (a page, then a line up)")
    # 2: links by keyboard and mouse, back and forward, the address line.
    lu = SITE + "/links.html"
    check(load(rig, lu), "loaded %s" % lu)
    rig.keys(["tab"])
    check(rig.wait(r"^gweb: shown .* sel 0 ") is not None, "Tab focuses the first link")
    check(check_dump(rig, "d", "/links.html", lu, False, True, False), "dump d: the first link focused (ring, status)")
    rig.keys(["tab", "ret"])
    check(shown(rig, SITE + "/long.html"), "Tab, Enter followed the second link")
    rig.keys(["j", "j"])
    check(rig.wait(r"^gweb: shown .* scroll 80 ") is not None, "j j scrolled 80 px")
    rig.move(16, 16)
    rig.click()
    check(shown(rig, lu), "the back button went back to the links page")
    check(check_dump(rig, "e", "/links.html", lu, False, True, True), "dump e: back, the forward button on")
    rig.keys(["f"])
    check(shown(rig, SITE + "/long.html", "scroll 80 "), "f went forward to the long page, at its scroll position")
    rig.keys(["b"])
    check(shown(rig, lu), "b went back")
    lx, ly, lw, lh, _ = [l for l in links_of("/links.html") if l[4] == "/c/13-vars.html"][0]
    rig.move(lx + 3, BAR_H + ly + 3)
    rig.wait(r"^gweb: shown .* ptr %d,%d " % (lx + 3, BAR_H + ly + 3))
    check(check_dump(rig, "f", "/links.html", lu, False, True, True), "dump f: the pointer on a link (status)")
    rig.click()
    vu = SITE + "/c/13-vars.html"
    check(shown(rig, vu), "a click on the link followed it")
    rig.move(1016, 758)
    rig.wait(r"^gweb: shown .* ptr 1016,758 ")
    check(check_dump(rig, "g", "/c/13-vars.html", vu, False, True, False), "dump g: the page clicked to (forward list emptied)")
    rig.move(500, 16)
    rig.click()
    rig.move(1016, 758)
    rig.keys(web.typed(SITE + "/c/17-links.html"))
    time.sleep(1)
    lku = SITE + "/c/17-links.html"
    check(check_dump(rig, "h", "/c/13-vars.html", vu, False, True, False, status=b"go: " + lku.encode() + b"_", editing=lku),
          "dump h: the address line opened by a click, typed into")
    rig.keys(["ret"])
    check(shown(rig, lku), "Enter loaded the address typed")
    check(check_dump(rig, "i", "/c/17-links.html", lku, False, True, False), "dump i: 17-links.html")

    # 3: the padlock: the same styled page over https (a server the browser authenticated).
    su = TLS + "/c/02-styled.html"
    check(load(rig, su), "loaded %s" % su)
    check(rig.wait(r"^gweb: shown .* target %s .* mark secure" % re.escape(su), 30) is not None, "the https page is marked secure")
    check(check_dump(rig, "secure", "/c/02-styled.html", su, True, True, False), "dump secure: the https page with the padlock")

    # 4: a form: a click toggles the checkbox, a click on the field types into it, Enter submits.
    fu = SITE + "/form.html"
    check(load(rig, fu), "loaded %s" % fu)
    cs = controls_of("/form.html")
    bx = [c for c in cs if c[5] == "news"][0]
    rig.move(bx[0] + 4, BAR_H + bx[1] + 6)
    rig.click()
    check(rig.wait(r"^gweb: laid out %s " % re.escape(fu)) is not None, "a click on the checkbox laid the page out again")
    rig.quiet(1.5)
    rig.move(1016, 758)
    rig.quiet(1.0)
    check(check_dump(rig, "checked", "/form.html?checked", fu, False, True, False, status=b"control: Enter type or press", focus="news"),
          "dump checked: the checkbox checked by a click")
    nx = [c for c in cs if c[5] == "n"][0]
    rig.move(nx[0] + 5, BAR_H + nx[1] + 6)
    rig.click()
    check(rig.wait(r"^gweb: shown .* typing ") is not None, "a click on the text field types into it")
    rig.move(1016, 758)
    rig.keys(["shift-a", "d", "a"])
    check(rig.wait(r"^gweb: shown .* typing \d+ \[Ada\]") is not None, "typed Ada")
    rig.quiet(1.5)
    check(check_dump(rig, "typing", "/form.html?ada", fu, False, True, False,
                     status=b"typing: Enter submit  Esc stop  Backspace erase", focus="n", typing=True),
          "dump typing: the form being filled (value, caret, ring)")
    rig.keys(["ret"])
    ju = SITE + "/join"
    check(shown(rig, ju), "Enter submitted the form")
    posts = [r for r in server.requests if r.startswith(b"POST /join ")]
    check(len(posts) == 1 and posts[0].endswith(b"\r\n\r\nn=Ada&news=on&plan=Basic"),
          "the server got the form's POST: n=Ada&news=on&plan=Basic (%r)" % (posts[-1][-40:] if posts else None))
    check(check_dump(rig, "joined", "/join", ju, False, True, False), "dump joined: the answer page")

    # 5: scripts: the page as its script built it; a click on a box (no link, no control) goes to
    # the script's listener, a click on a button to its listener (which prevents the submit); each
    # change is laid out again.
    cu = SITE + "/script.html"
    check(load(rig, cu), "loaded %s" % cu)
    check(check_dump(rig, "script0", "/script.html?built", cu, False, True, False), "dump script0: the page as its script built it")
    want, _, _, _ = render_view("/script.html?built", 0, "card")
    cy = card_y(want)
    rig.move(60, BAR_H + cy)
    rig.click()
    check(rig.wait(r"^gweb: console: (log: )?card clicked") is not None, "the click went to the box's listener")
    rig.quiet(1.5)
    rig.move(1016, 758)
    rig.quiet(1.0)
    check(check_dump(rig, "script1", "/script.html?card", cu, False, True, False), "dump script1: the box changed by its listener, laid out again")
    bt = [c for c in controls_of("/script.html?card") if c[5] == "go"][0]
    rig.move(bt[0] + 4, BAR_H + bt[1] + 6)
    rig.click()
    check(rig.wait(r"^gweb: console: (log: )?button clicked") is not None, "the click on the button went to its listener")
    rig.quiet(1.5)
    rig.move(1016, 758)
    rig.quiet(1.0)
    check(check_dump(rig, "script2", "/script.html?go", cu, False, True, False, status=b"control: Enter type or press", focus="go"),
          "dump script2: the heading changed by the button's listener (no submit)")
    check(not any(r.startswith(b"GET /never") for r in server.requests), "the prevented submit sent nothing")

    # 5b (wave 57): input events. A key-driven counter: three k keys counted by its keydown
    # listener (each prevented, so the browser does not take them), then a mouse-tracking box:
    # mouseover/mouseout and mousemove's clientX/clientY, each pixel-checked.
    ku = SITE + "/keys.html"
    check(load(rig, ku), "loaded %s" % ku)
    rig.keys(["k"])
    rig.wait(r"^gweb: console: (log: )?key 1")
    rig.keys(["k"])
    rig.wait(r"^gweb: console: (log: )?key 2")
    rig.keys(["k"])
    check(rig.wait(r"^gweb: console: (log: )?key 3") is not None, "three keydown events went to the page's listener")
    rig.quiet(1.5)
    check(check_dump(rig, "keys", "/keys.html?3", ku, False, True, False), "dump keys: the counter driven by keydown (Count 3, key k, code KeyK)")
    mu = SITE + "/mouse.html"
    check(load(rig, mu), "loaded %s" % mu)
    VARIANTS["/mouse.html?out"] = MOUSE % (b"Pointer at 0, 0", b"box", b"Move the pointer here")
    want, _, _, _ = render_view("/mouse.html?out", 0, "mbox")
    by = card_y(want)
    rig.move(300, BAR_H + by)
    rig.quiet(1.5)
    VARIANTS["/mouse.html?in"] = MOUSE % (b"Pointer at %d, %d" % (300, by), b"box on", b"The pointer is in the box")
    check(check_dump(rig, "mouse1", "/mouse.html?in", mu, False, True, False), "dump mouse1: mouseover coloured the box, mousemove wrote the pointer")
    rig.move(1016, 700)
    rig.quiet(1.5)
    VARIANTS["/mouse.html?out"] = MOUSE % (b"Pointer at %d, %d" % (1016, 700 - BAR_H), b"box", b"The pointer left the box")
    check(check_dump(rig, "mouse2", "/mouse.html?out", mu, False, True, False), "dump mouse2: mouseout uncoloured the box, the pointer below it")
    rig.move(1016, 758)
    rig.quiet(1.0)

    # 5c (wave 57): a pushState page: two pushes (the address bar follows), back and forward
    # within the document (popstate), each pixel-checked; then a page reading its geometry.
    pu = SITE + "/spa.html"
    check(load(rig, pu), "loaded %s" % pu)
    rig.keys(["n"])
    l2 = rig.wait(r"^gweb: console: (log: )?pushed 2 \d+")
    rig.keys(["n"])
    l3 = rig.wait(r"^gweb: console: (log: )?pushed 3 \d+")
    n2 = int(l2.split()[-1]) if l2 else -1
    n3 = int(l3.split()[-1]) if l3 else -1
    check(l3 is not None and n2 > 1 and n3 == n2 + 1, "two pushState entries (history.length %d, then %d)" % (n2, n3))
    rig.quiet(1.5)
    check(check_dump(rig, "spa3", "/spa.html?3", SITE + "/spa/3", False, True, False), "dump spa3: the third page pushed, its address shown")
    rig.keys(["b"])
    check(rig.wait(r"^gweb: console: (log: )?popped 2 /spa/2") is not None, "back within the document: popstate with the entry's state")
    rig.quiet(1.5)
    check(check_dump(rig, "spa2", "/spa.html?2", SITE + "/spa/2", False, True, True), "dump spa2: back to the second page (forward on)")
    rig.keys(["f"])
    check(rig.wait(r"^gweb: console: (log: )?popped 3 /spa/3") is not None, "forward within the document: popstate")
    rig.quiet(1.5)
    check(check_dump(rig, "spa3b", "/spa.html?3", SITE + "/spa/3", False, True, False), "dump spa3b: forward to the third page again")
    ru = SITE + "/rect.html"
    check(load(rig, ru), "loaded %s" % ru)
    rig.quiet(1.0)
    rig.keys(["r"])
    got = rig.wait(r"^gweb: console: (log: )?rect ")
    check(got is not None, "the page read its box's rect")
    rig.quiet(1.5)
    want, _, _, _ = render_view("/rect.html", 0, "rect0")
    bx = box_rect(want, (0xdd, 0xe7, 0xf5))
    VARIANTS["/rect.html?got"] = RECT % (b"Box at %d, %d size %d x %d wide" % bx)
    check(check_dump(rig, "rect", "/rect.html?got", ru, False, True, False), "dump rect: getBoundingClientRect equal to render_demo's box %r" % (bx,))

    # 5d (wave 62): the HTML standard's tree (misnested markup drawn as the tree the standard
    # builds, written out well nested), a windows-1252 page (meta charset) and a UTF-16 page (byte
    # order mark) drawn as their UTF-8 versions, a link resolved against <base href>, a meta
    # refresh followed, the page's icon in the chrome, an SVG image and an inline SVG drawn as
    # the same pictures in PNG.
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "svgpic.png"), "wb").write(png_bytes(40, 20, SVG_PIC_PX))
    open(os.path.join(OUT, "svginl.png"), "wb").write(png_bytes(30, 30, SVG_INL_PX))
    for name, path, ref in (("misnest", "/misnest.html", "/misnest.html?tree"), ("w1252", "/w1252.html", "/w1252.html?utf8"),
                            ("u16", "/u16.html", "/u16.html?utf8"), ("svg", "/svg.html", "/svg.html?ref")):
        u = SITE + path
        check(load(rig, u), "loaded %s" % u)
        rig.quiet(2.0)
        rig.move(1016, 758)
        rig.quiet(1.0)
        check(check_dump(rig, name, ref, u, False, True, False), "dump %s: %s drawn as %s" % (name, path, ref))
    bu = SITE + "/base.html"
    check(load(rig, bu), "loaded %s" % bu)
    lx, ly, lw, lh, _ = links_of("/base.html")[0]
    rig.move(lx + 3, BAR_H + ly + 3)
    rig.click()
    check(shown(rig, SITE + "/c/13-vars.html"), "a link on the base page went to the address resolved against <base href=/c/>")
    rfu = SITE + "/refresh.html"
    check(load(rig, rfu), "loaded %s" % rfu)
    check(rig.wait(r"^gweb: refresh " + re.escape(SITE + "/c/13-vars.html"), 30) is not None, "the meta refresh was followed after its second")
    check(shown(rig, SITE + "/c/13-vars.html"), "the refresh loaded its address")
    iu = SITE + "/icon.html"
    check(load(rig, iu), "loaded %s" % iu)
    rig.quiet(3.0)
    rig.move(1016, 758)
    rig.quiet(1.0)
    check(check_dump(rig, "icon", "/icon.html", iu, False, True, False, icon=ICON_PX), "dump icon: the page's icon in the chrome")

    interact(rig, server, tls, check)

    # 6 (wave 54): a page that counts its visits in localStorage; quitting saves the profile, and
    # the second boot (store_session) finds the count.
    su = SITE + "/store.html"
    check(load(rig, su), "loaded %s" % su)
    check(check_dump(rig, "store1", "/store.html?1", su, False, True, False), "dump store1: the first visit counted by localStorage")
    return results


def interact(rig, server, tls, check):
    """(Wave 67) The browser feels like one: the wheel, element state, scroll bars and keys,
    selection and the clipboard, find in page, tabs."""
    u = SITE + "/long.html"
    check(load(rig, u), "loaded %s" % u)
    rig.keys(["spc", "j", "j"])
    rig.wait(r"^gweb: shown .* scroll 752 ")
    # (Wave 67) the wheel: two steps down (48 px each), one up.
    rig.wheel(2)
    check(rig.wait(r"^gweb: shown .* scroll 848 ") is not None, "two steps of the wheel down scrolled 96 px")
    rig.wheel(-1)
    check(rig.wait(r"^gweb: shown .* scroll 800 ") is not None, "a step up scrolled back 48 px")
    check(check_dump(rig, "wheel", "/long.html", u, False, True, False), "dump wheel: scrolled 800 px by the wheel")
    # A page whose wheel listener cancels the scroll and counts the turns (deltaY's sign).
    wu = SITE + "/wheel.html"
    check(load(rig, wu), "loaded %s" % wu)
    rig.move(300, 300)
    rig.wheel(1)
    rig.wait(r"^gweb: console: (log: )?wheel 1 48")
    rig.wheel(-1)
    check(rig.wait(r"^gweb: console: (log: )?wheel 2 -48") is not None, "the page's wheel listener got deltaY 48, then -48")
    rig.move(1016, 758)
    rig.quiet(1.5)
    check(check_dump(rig, "wheel2", "/wheel.html?2", wu, False, True, False), "dump wheel2: the canceled wheel did not scroll (scroll 0)")



def interact_only(rig, server, tls):
    results = []

    def check(good, what):
        results.append((good, what))
        print(("  ok: " if good else "FAIL gweb: ") + what)
        return good

    rig.move(1016, 758)
    interact(rig, server, tls, check)
    return results


def store_session(rig, server, tls):
    """(Wave 54) The second boot on the same disk: the page's localStorage came back from the
    profile, so its script counts a second visit."""
    results = []

    def check(good, what):
        results.append((good, what))
        print(("  ok: " if good else "FAIL gweb: ") + what)
        return good

    rig.move(1016, 758)
    su = SITE + "/store.html"
    check(load(rig, su), "boot 2: loaded %s" % su)
    # Just after a boot the first layout can come more than `quiet`'s 2.5 s after the page:
    # wait for the frame that shows it.
    check(rig.wait(r"^gweb: shown .* target " + re.escape(su) + r" .* height [1-9]") is not None,
          "boot 2: the page was laid out and shown")
    rig.quiet()
    check(check_dump(rig, "store2", "/store.html?2", su, False, True, False),
          "dump store2: after the reboot, localStorage had the first visit (the second counted)")
    return results


def box_rect(ppm, rgb):
    """The extent (left, top, width, height) of the colour's pixels in render_demo's viewport."""
    data = open(ppm, "rb").read()
    body = data.split(maxsplit=4)[4]
    c = bytes(rgb)
    xs, ys = [], []
    for y in range(VIEW_H):
        row = body[3 * y * W:3 * (y + 1) * W]
        for x in range(W):
            if row[3 * x:3 * x + 3] == c:
                xs.append(x)
                ys.append(y)
    if not xs:
        raise SystemExit("no box in %s" % ppm)
    return (min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


def card_y(ppm):
    """A row inside the box: its background colour's first row in render_demo's viewport, plus 14."""
    data = open(ppm, "rb").read()
    body = data.split(maxsplit=4)[4]
    for y in range(VIEW_H):
        i = 3 * (y * W + 40)
        if body[i:i + 3] == bytes([0xdd, 0xe7, 0xf5]):
            return y + 14
    raise SystemExit("no box in %s" % ppm)


# ---- Wave 52 item 6: the graphical browser window of the desktop (F5)
DESK_W, DESK_H = 1016, 720
DESK_HELP = b"j/k scroll  Space/u page  Tab/n/p focus  Enter follow  b back  g go to"


def read_ppm(path):
    data = open(path, "rb").read()
    parts = data.split(maxsplit=4)
    w, h = int(parts[1]), int(parts[2])
    body = parts[4]
    return w, h, [(body[3 * i] << 16) | (body[3 * i + 1] << 8) | body[3 * i + 2] for i in range(w * h)]


def window_origin(px):
    """The screen point of a graphical window's contents: found by its mark box (24 x 24 at
    (60, 4) of the contents, PLAIN_BG for an http page) with the bar's colour on both sides."""
    for y in range(H):
        row = px[y * W:(y + 1) * W]
        for x in range(1, W - 25):
            if row[x] == PLAIN_BG and row[x - 1] == BAR and row[x + 23] == PLAIN_BG and row[x + 24] == BAR \
                    and row[x + 4 + 28] == FIELD:
                return x - 60, y - 4
    return None


def check_window(path, page, url, name, status=DESK_HELP, back=True):
    """The window's contents in dump `path` against the model: render_demo's viewport at the
    window's width and the chrome. The desk's pointer may lie over the window: differences inside
    one box of at most 12 x 20 pixels are allowed (and reported); none elsewhere but the desk's
    8 x 8 resize grip at the contents' bottom-right corner."""
    w, h, px = read_ppm(path)
    o = window_origin(px)
    if o is None:
        print("FAIL gweb: %s: no graphical window found" % name)
        return False, None
    ox, oy = o
    want_view, height, links, controls = render_view(page, 0, name, DESK_W, DESK_H - 56)
    f = Frame(DESK_W, DESK_H)
    f.view(want_view)
    f.chrome(url.encode(), status, False, True, back, False, False)
    bad = []
    for y in range(DESK_H):
        if oy + y >= H:
            break
        for x in range(DESK_W):
            if ox + x >= W:
                break
            if x >= DESK_W - 8 and y >= DESK_H - 8:
                continue          # the desk's resize grip, drawn over the contents' corner
            if px[(oy + y) * W + ox + x] != f.s.p[y * DESK_W + x]:
                bad.append((x, y))
    if bad:
        x0, x1 = min(b[0] for b in bad), max(b[0] for b in bad)
        y0, y1 = min(b[1] for b in bad), max(b[1] for b in bad)
        small = x1 - x0 < 12 and y1 - y0 < 20
        print("  %s: window at %d,%d; %d pixels differ in %d..%d x %d..%d%s" % (name, ox, oy, len(bad), x0, x1, y0, y1,
              " (the pointer's box)" if small else ""))
        ok = small
    else:
        print("  %s: window at %d,%d; 0 pixels differ" % (name, ox, oy))
        ok = True
    to_png(path, os.path.join(OUT, "gweb-%s.png" % name))
    return ok, (ox, oy, links)


def network(server, tls):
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
                                     stop, counts, dns, False, {8443: tls[8443].host_port, PORT: server.port}))
    relayer.start()
    return net, stop, relayer


def desktop_session(server, tls, disk):
    """Boots build/desktop.elf on a disk with the faces; F5 opens a graphical browser window."""
    net, stop, relayer = network(server, tls)
    sock = "build/gweb-desk.qmp"
    cmd = ["timeout", "600", "qemu-system-x86_64", "-cpu", "max", "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none", "-vga", "std",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4", "-qmp", "unix:%s,server=on,wait=off" % sock,
           "-drive", "file=%s,format=raw,if=none,id=d0" % disk, "-device", "virtio-blk-pci,drive=d0,disable-modern=on"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/desktop.elf"]
    log = open("build/gweb-desk.log", "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            pass_fds=qemulock.pass_fds())
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace").replace("\r", "")
            lines.append(line)
            log.write(line)
            log.flush()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    results = []

    def check(good, what):
        results.append((good, what))
        print(("  ok: " if good else "FAIL gweb: ") + "desktop: " + what)
        return good

    rig = Rig(sock, lines)
    try:
        if check(rig.wait(r"^desktop: ready", 120) is not None, "booted"):
            check(rig.wait(r"^desktop: 6 font faces for the graphical browser", 30) is not None, "the six faces sent to the network thread")
            rig.quiet(3)
            rig.keys(["f5"])
            check(rig.wait(r"^desktop: web \d+: open about:home \(graphical\)") is not None, "F5 opened a graphical browser")
            lu = SITE + "/links.html"
            rig.keys(["g"] + web.typed(lu) + ["ret"])
            check(rig.wait(r"^desktop: web \d+: laid out %s height " % re.escape(lu)) is not None, "the page laid out in the window")
            rig.quiet(3)
            path = rig.dump("desk-a")
            good, where = check_window(path, "/links.html", lu, "desk-a")
            check(good, "dump desk-a: the window's contents pixel-equal to render_demo at 1016 px and the chrome")
            if where is not None:
                ox, oy, links = where
                lx, ly, lw, lh, _ = [l for l in links if l[4] == "/c/01-plain.html"][0]
                # The pointer to (0, 0) first (PS/2 moves are relative), then onto the link.
                rig.qmp("move", "-2000", "-2000")
                rig.px, rig.py = 0, 0
                rig.move(ox + lx + 3, oy + BAR_H + ly + 3)
                rig.click()
                pu = SITE + "/c/01-plain.html"
                check(rig.wait(r"^desktop: web \d+: laid out %s height " % re.escape(pu)) is not None, "a click on the link followed it")
                rig.quiet(3)
                path = rig.dump("desk-b")
                good, _ = check_window(path, "/c/01-plain.html", pu, "desk-b")
                check(good, "dump desk-b: the page clicked to")
    finally:
        qemu.terminate()
        try:
            qemu.wait(10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()
        stop.set()
        relayer.join(2)
        reader.join(5)
        log.close()
    if not all(g for g, _ in results):
        sys.stdout.writelines(lines[-15:])
    return results


def gweb_boot(disk, server, tls, steps, log_path):
    """Boots build/gweb.elf on `disk`, runs `steps(rig, server, tls)`, quits with q; closes the
    servers. Returns whether it ran and quit, the steps' results and the serial lines."""
    net, stop, relayer = network(server, tls)
    sock = "build/gweb.qmp"
    cmd = ["timeout", "1500", "qemu-system-x86_64", "-cpu", "max", "-smp", "1", "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none", "-vga", "std",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4", "-qmp", "unix:%s,server=on,wait=off" % sock,
           "-drive", "file=%s,format=raw,if=none,id=d0" % disk, "-device", "virtio-blk-pci,drive=d0,disable-modern=on"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/gweb.elf"]
    log = open(log_path, "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            pass_fds=qemulock.pass_fds())
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace").replace("\r", "")
            lines.append(line)
            log.write(line)
            log.flush()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    ok = True
    results = []
    try:
        rig = Rig(sock, lines)
        if rig.wait(r"^gweb: ready", 120) is None:
            ok = False
        else:
            results = steps(rig, server, tls)
            rig.keys(["q"])
            ok = rig.wait(r"^gweb: bye") is not None and ok
            time.sleep(1)
    finally:
        qemu.terminate()
        try:
            qemu.wait(10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()
        stop.set()
        relayer.join(2)
        reader.join(5)
        server.close()
        for t in tls.values():
            t.close()
        log.close()
    return ok, results, lines


def main():
    os.makedirs(OUT, exist_ok=True)
    log_path = "build/gweb.log"
    disk = "build/gweb-disk.img"
    qemulock.hold()
    ders, chains = tlsrig.make_certs()
    disk_image(disk, ders)
    if "--desktop-only" in sys.argv:
        server = Server()
        tls = {8443: tlsrig.TlsServer(8443, *chains["rsa"], tls_pages())}
        disk_image("build/gweb-desk-disk.img", ders)
        rs = desktop_session(server, tls, "build/gweb-desk-disk.img")
        ok = bool(rs) and all(g for g, _ in rs)
        print("PASS gweb (desktop)" if ok else "FAIL gweb (desktop)")
        return 0 if ok else 1
    try:
        server = Server()
        tls = {8443: tlsrig.TlsServer(8443, *chains["rsa"], tls_pages())}
    except OSError as e:
        print("FAIL gweb: can't listen (%s)" % e)
        return 1
    if "--interact-only" in sys.argv:
        ok, results, lines = gweb_boot(disk, server, tls, interact_only, log_path)
        ok = ok and bool(results) and all(g for g, _ in results)
        print("PASS gweb (interact)" if ok else "FAIL gweb (interact)")
        if not ok:
            sys.stdout.writelines(lines[-20:])
        return 0 if ok else 1
    ok, results, lines = gweb_boot(disk, server, tls, session, log_path)
    if ok and "--no-store" not in sys.argv:
        # (Wave 54) A second boot on the same disk (the profile saved at quit).
        try:
            server2 = Server()
            tls2 = {8443: tlsrig.TlsServer(8443, *chains["rsa"], tls_pages())}
        except OSError as e:
            print("FAIL gweb: can't listen (%s)" % e)
            return 1
        ok2, results2, lines2 = gweb_boot(disk, server2, tls2, store_session, "build/gweb-boot2.log")
        ok = ok and ok2
        results += results2
        lines += lines2
    if ok and "--no-desktop" not in sys.argv:
        desk_disk = "build/gweb-desk-disk.img"
        disk_image(desk_disk, ders)
        try:
            server = Server()
            tls = {8443: tlsrig.TlsServer(8443, *chains["rsa"], tls_pages())}
            results += desktop_session(server, tls, desk_disk)
        finally:
            server.close()
            for t in tls.values():
                t.close()
    text = "".join(lines)
    checks = [
        ("gweb: 6 font faces from the store" in text, "the six DejaVu faces were read from the store"),
        ("process 1 (build/gweb.elf) exited with status 0" in text, "the program exited with status 0"),
    ]
    for good, what in checks:
        print(("  ok: " if good else "FAIL gweb: ") + what)
    ok = ok and all(g for g, _ in results) and all(g for g, _ in checks)
    if not ok:
        sys.stdout.writelines(lines[-20:])
    print("  layouts: " + "; ".join(l.strip()[6:] for l in lines if l.startswith("gweb: laid out")))
    print(("PASS gweb" if ok else "FAIL gweb (log: %s)" % log_path))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
