#!/usr/bin/env python3
"""The browser on the network (system/browse/web) on the nucleus, driven over QMP.

Boots build/nucleus.elf with build/web.elf, a display, a disk whose store holds one object, and
the network card on a UDP backend that this script relays to a user-network hub, answering DNS
itself (as tests/fetch.py does: www.web.test is 10.0.2.2, any other name is NXDOMAIN). It serves
linked .doc pages to the guest at 10.0.2.2:8092, from its own sockets, and logs every request (on
the host the servers listen on free ports, which the relay maps to the guest's: see PORT).

The session, by keyboard and mouse: open http://www.web.test:8092/index.doc by address; follow a
relative link with Enter; click a link of the new page; go back twice; open a page that is not
there (404); a host that does not exist; a port nobody listens on; a page that never arrives
(the keys still move the selection while it loads), stopped with Esc; plain text; a redirect (the address shown is the final one); an
object of the store; then HTML: a page sent as text/html by address, a relative link on it followed
with the keyboard (to a page of tag soup), an https: link to a name that does not exist, and a
page sent with no Content-Type that is sniffed as HTML; then https: a page over TLS from a server
with an RSA chain, a link on it that redirects to http:, an http: address that redirects to https:,
an HTML page from a server with a P-256 chain, the RSA server under a name its certificate does not
have, a server with an expired leaf and one whose chain leads to a root the browser does not trust
(each an error page), and back three times (the secure mark comes back with its page); a page
sent gzipped (Content-Encoding: gzip), shown decoded; then images (wave 14): an HTML page with a
PNG wider than the page (scaled down), a baseline JPEG, an Adam7-interlaced PNG, an interlaced GIF
placed on its screen with a transparent colour (wave 16), and a broken image (its alt label stays),
and an https: page whose http: image is not fetched and whose https: JPEG is; a page with a style
sheet (wave 23: bold, italic, hidden elements and controls, headings by font-size); quit.

The TLS servers and their certificates are those of tests/https.py (made on the spot with openssl,
TLS 1.3 servers on Python's ssl). The two test roots (RSA and P-256) are added to the browser's
trust anchors through the store on the disk: objects that start with "rattle-os trust anchor\n"
(system/browse/web). The title bar's mark (secure / not secure) and the frame line's "mark" are
part of the model.

After each step the script waits for the frame line that its model of the browser predicts; it
dumps the screen at six points and compares every pixel with the model's picture. The model is
written here from the browser's description (system/browse/README.md, system/nav/README.md): the
resolution of links is Python's urllib.parse.urljoin, the doc format and its layout are the doc
demo's separate model (system/doc/demo/check.py), HTML pages are converted by html's separate
model on Python's html.parser (system/html/model/model.py), the browser's keys and screen are
system/browse/demo/session.py's model. Only the texts of the built-in and error pages are read
from system/nav/src/pages.rt. The server's request log and the DNS queries are checked too.

Pictures in the model: the PNG is made here by png's independent writer (system/png/gen/pngmake.py)
from known pixels; the JPEG is made with PIL and its pixels are those of jpeg's spec
(system/jpeg/gen/jpegspec.py, a transliteration of the decoder's specification); the layout and
drawing of pictures are session.py's model of browse's (`pic_w`, `pic_h`, nearest neighbour). The
interlaced PNG is made by pngmake.py too; the GIF by gif's independent writer
(system/gif/gen/gifmake.py), its pixels from known indices, transparent ones the page's colour.

Wave 27: /styled3.html links /s3.css (fetched after the page is shown, then the page is shown
again with it: dump v), and https://rsa.https.test:8443/sheet.html links an http: sheet (refused:
the http server never sees a second request for it) and an https: one (dump w). The model fetches
the sheets the same way (`Web.sheets`) and converts with model.py's `page(..., ext)`.

Wave 31: /controls.html has controls in the line of text (a sentence with two controls, a label
beside its checkbox, two controls side by side, a control too wide for the rest of its line, a
heading and a list item with a control, a line break between two labelled fields, a field with
`display: block` on a line of its own): dump ctl, pixel-checked like the others (doc's check.py lays each run of joined blocks out as one flow).

Wave 37 (CSS): html's corpus pages values.html (colour syntaxes, named colours, currentColor,
inherit/initial/unset, !important), selectors.html (attribute selectors, :not(), :first-child,
:nth-child(), :root, :checked, :disabled; wave 42: `+`, `~`, :last-child, :only-child and
:nth-last-child() with the siblings html now passes), props.html (text-transform, visibility, white-space, decoration, weights,
margins, indents, list-style-type, display, ::before/::after content) and atrules.html (@media
against the 1008-pixel text column, prefers-color-scheme: dark, @import listed (wave 47: and
fetched: its address answers 404, so it adds nothing), unknown at-rules skipped): dumps c37v, c37s, c37p, c37a, pixel-checked through html's model, which
reads style sheets with css's model (system/css/model/css_model.py).
Wave 41: /net/async.html awaits fetch and json() in an async function (the engine's promises,
settled by dom when nav delivers the answer) with a class, a Map and regular expressions: dump
async, its final tree given (refdom.js has no fetch) and checked against refdom.js with a stand-in
fetch when the page was written.

Wave 47: /imp/page.html's style element @imports /imp/one.css and its linked sheet /imp/two.css
@imports deep/three.css (resolved against the linked sheet's address): fetched after the linked
sheet, then the page is shown with all of them, imported sheets before the importing one in the
cascade (dump imp; the model lists the imports with html's model and converts with its `imps`).
The imported rules use sibling selectors (`h2 + p`, `h2 ~ p`, `li:last-child`, `p.x + p.y`).
/kin.html's script finds elements with sibling selectors (querySelectorAll("h2 + p"), "h2 ~ p",
"li:last-child", matches("p + p"), closest("ul ~ p, li ~ li")), which dom now matches with each
element's kin: dump kin, through refdom.js (which has those selectors too).
/over.html: `text-decoration: overline` (alone, with underline and line-through, inherited by a
span, over a colour), which html now writes as doc's `\\{o}` and the view draws as the cell's top
pixel row: dump over.

The serial log is build/web.log. Exit status 0 on a pass.
"""
import gzip, hashlib, importlib.util, os, re, socket, struct, subprocess, sys, threading, time
sys.dont_write_bytecode = True
from urllib.parse import urljoin, urldefrag, urlsplit

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


fetchrig = module("fetchrig", "tests/fetch.py")          # the relay and the DNS answers
model = module("session", "system/browse/demo/session.py")  # doc layout, font, browser keys, screen
htmlmodel = module("htmlmodel", "system/html/model/model.py")  # HTML to doc text
tlsrig = module("tlsrig", "tests/https.py")               # certificates and TLS servers
pngmake = module("pngmake", "system/png/gen/pngmake.py")  # an independent PNG writer
jpegspec = module("jpegspec", "system/jpeg/gen/jpegspec.py")  # jpeg's spec, in Python
gifmake = module("gifmake", "system/gif/gen/gifmake.py")  # an independent GIF writer
qemulock = fetchrig.qemulock                              # the machine-wide QEMU lock, free ports
TLS_NAMES = ("rsa.https.test", "ec.https.test", "wrong.https.test", "expired.https.test", "untrusted.https.test")
fetchrig.NAMES = {n: bytes([10, 0, 2, 2]) for n in ("www.web.test",) + TLS_NAMES}

PORT = 8092      # the ports the guest sees at 10.0.2.2 (in the pages, the session's addresses and the
REFUSED = 8099   # demo's start page); on the host the servers listen on free ports chosen at run
                 # time, and the relay rewrites them in the TCP frames (tests/fetch.py's remap)
SITE = "http://www.web.test:%d" % PORT
LOAD_BG, BAR_TEXT = 0x5e81ac, 0xeceff4
SECURE_BG, PLAIN_BG = 0x2e7d32, 0xbf616a
ANCHOR_TAG = b"rattle-os trust anchor\n"

# ---- The object in the store on the disk.
STORE_DOC = b"# From the store\n\nThis page is an object in the store on the disk, named by its SHA-256.\n\n=> about:home The start page\n"
STORE_HASH = hashlib.sha256(STORE_DOC).hexdigest()


def crc32c(data):
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def disk_image(path, objects):
    log = b""
    for o in objects:
        head = b"\x03" + hashlib.sha256(o).digest() + struct.pack("<Q", len(o))
        log += head + struct.pack("<I", crc32c(head)) + o
    open(path, "wb").write(log + bytes(1048576 - len(log)))


# ---- The site.
INDEX = b"""# A test site

Pages in the browser's own format, served over HTTP by the test.

=> about.doc About this site
=> sub/page.doc A page in a subdirectory
=> /missing.doc A page that is not there
=> http://nowhere.web.test:8092/ A host that does not exist
=> http://10.0.2.2:8099/ A port nobody listens on
=> slow.doc A page that never arrives
=> plain.txt Some plain text
=> /redirect A redirect
=> store:%s An object in the store
""" % STORE_HASH.encode()
ABOUT = b"# About\n\nThis page is sent as text/plain, but its path ends in .doc, so it is shown as a document.\n\n=> sub/page.doc The sub page\n=> index.doc#top Home, with a fragment\n"
SUB = b"# The sub page\n\nLinks with dot segments:\n\n=> ../index.doc Home\n=> ./../about.doc About\n"
MISSING = b"# Not here\n\nNothing at this address.\n"
PLAIN = b"Plain text, shown as it is.\r\n\tA tab, then a line that starts with backquotes:\r\n```not a fence\r\nend\r\n"

# HTML pages, written for this test: headings, paragraphs, a list, character references, inline
# styles, inline links (relative, with a fragment, https:), tag soup with block elements (a table,
# numbered and nested lists, a quote, a rule, a definition list, an image's alt text, a template), and
# a page with no Content-Type.
HTML_INDEX = b"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>HTML on the test site</title>
<style>body { color: red; }</style>
<script>document.write("<p>not shown</p>");</script>
</head>
<body>
<h1>Documents from HTML</h1>
<p>This page is sent as <code>text/html</code>. The browser converts it with
<b>html</b> &amp; shows it with <i>doc</i>: no CSS, no scripts.</p>
<h2>A list</h2>
<ul>
  <li>Headings &mdash; one or two levels</li>
  <li>Paragraphs, with   white   space collapsed</li>
  <li>References: &lt;tag&gt; &quot;quoted&quot; &copy; 2026 &#65;&#x42;C</li>
</ul>
<p>Styles: <strong>strong</strong>, <em>em</em>, <cite>cite</cite>, <kbd>kbd</kbd>,
<var>var</var>, nested <b>bold <i>and italic</i></b>, mark-up bytes * _ [ ] shown as they are.</p>
<p>Links: <a href="sub/two.html#top">a relative link</a>,
<a href="https://secure.web.test/x">a <em>secure</em> one</a> and
<a href="bare">a page with no type</a>.</p>
<!-- a comment that is not shown -->
</body>
</html>
"""
HTML_TWO = b"""<HTML><HEAD><TITLE>Tag soup</TITLE></HEAD>
<BODY BGCOLOR=white>
<P>An unclosed paragraph
<P>Another, with <B>bold that never ends
<DIV>a div<SPAN> and a span</DIV>
<p>line one<br>line two<BR/>line three
<h3>- not an item</h3>
<pre>
  kept   as   it is
```fence in pre
</pre>
<table><tr><th>head<th>row<tr><td>cell one<td>cell two</table>
<ol start=9><li>nine<li>ten<ul><li>nested</ul></ol>
<blockquote>quoted<template>dropped</template><hr></blockquote>
<dl><dt>term<dd>its definition</dl><img src=x.png alt="a picture">
<a href=../index.doc>back to the doc site</a>
"""
HTML_BARE = b"""
   <!doctype HTML><html><head><title>No type</title></head>
<body><p>This page was sent with no Content-Type; its first bytes say it is HTML.</p></body></html>
"""
GZ_DOC = b"""# A compressed page

The server sent this page gzipped (Content-Encoding: gzip), as the browser's Accept-Encoding allows, and the browser decoded it.

=> index.doc The start of the site
"""

# ---- Images (wave 14). A 1200 x 60 PNG of eight colour bands with a darker lower half (wider
# than the page's 1008 pixels: shown 1008 x 50, 4 rows), and a 96 x 40 baseline JPEG (3 rows).
BAND_COLOURS = [0xbf616a, 0xd08770, 0xebcb8b, 0xa3be8c, 0x88c0d0, 0x5e81ac, 0xb48ead, 0xeceff4]


def bands_pixels():
    px = []
    for y in range(60):
        for x in range(1200):
            c = BAND_COLOURS[x // 150]
            if y >= 30:
                c = (c >> 1) & 0x7f7f7f
            px.append(c)
    return px


BANDS_PX = bands_pixels()
BANDS_PNG = pngmake.make(1200, 60, 2, [v for c in BANDS_PX for v in ((c >> 16) & 255, (c >> 8) & 255, c & 255)],
                         filters=(0, 1, 2, 3, 4))


def sea_jpeg():
    import io
    from PIL import Image
    im = Image.new("RGB", (96, 40))
    for y in range(40):
        for x in range(96):
            im.putpixel((x, y), (20 + x, 60 + 2 * y, 200 - x))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85, progressive=False, subsampling=0)
    return out.getvalue()


SEA_JPG = sea_jpeg()

# Wave 16: a 64 x 40 Adam7-interlaced PNG (a gradient), and an interlaced GIF: a 48 x 32 screen with
# a 40 x 24 frame at (4, 4), index 3 transparent; transparent pixels show the page's colour.
INTER_PX = [((4 * x) << 16) | ((6 * y) << 8) | (255 - 3 * x) for y in range(40) for x in range(64)]
INTER_PNG = pngmake.make(64, 40, 2, [v for c in INTER_PX for v in ((c >> 16) & 255, (c >> 8) & 255, c & 255)],
                         filters=(4, 1, 2, 0, 3), interlace=1)
GIF_PAL = bytes([230, 80, 60, 70, 170, 90, 60, 90, 200, 0, 0, 0])
GIF_ARGS = dict(sw=48, sh=32, fw=40, fh=24, left=4, top=4,
                idx=[3 if (x // 5 + y // 4) % 4 == 3 else (x // 5 + y // 4) % 4 for y in range(24) for x in range(40)],
                gpal=GIF_PAL, trans=3, interlace=True)
TILES_GIF = gifmake.make(**GIF_ARGS)
TILES_PX = [p & 0xffffff if p >> 24 else 0x101418 for p in gifmake.expect(**GIF_ARGS)]
# Wave 23: a page with a style sheet (classes, ids, display: none, font-size headings), html's
# corpus page; the model converts it with model.py's own CSS model.
STYLED_HTML = open("system/html/model/pages/styled.html", "rb").read()
# Wave 25: colours, a background, centred, right-aligned and indented text, a line-through, an
# underline, a plain and a coloured link (html's corpus page styled2.html).
STYLED2_HTML = open("system/html/model/pages/styled2.html", "rb").read()
# Wave 27: html's corpus page styled3.html (the built-in sheet losing to `*`, black, filled
# backgrounds) links /s3.css, which centres a paragraph in gold once it arrives; an https page links
# an http: sheet (refused: never asked for) and an https: one.
STYLED3_HTML = open("system/html/model/pages/styled3.html", "rb").read()
# Wave 37: html's corpus pages for the CSS values, selectors, properties and at-rules.
CSS37 = {n: open("system/html/model/pages/%s.html" % n, "rb").read() for n in ("values", "selectors", "props", "atrules")}
S3_CSS = b".late { color: #ffcc00; text-align: center } .box { padding-left: 16px }"
# Wave 47: a page whose style element and linked sheet @import sheets (one level from each, and
# the linked sheet's import resolved against the linked sheet's address), the imported rules using
# sibling selectors.
# Wave 47: text-decoration: overline (doc's \{o}, the cell's pixel row 0 in the text colour).
OVER_HTML = b"""<!DOCTYPE html><html><head><title>Overline</title><style>
.o { text-decoration: overline }
.all { text-decoration: overline underline line-through; color: #40c040 }
.none { text-decoration: none }
</style></head><body>
<h2 class="o">An overlined heading</h2>
<p class="o">Overlined, with <span class="none">a span that keeps it (decorations propagate)</span>.</p>
<p class="all">Over, under and through, in green.</p>
<p>Plain text, <span class="o">an overlined span</span>, plain again.</p>
</body></html>
"""

# Wave 47: a script that finds elements with sibling selectors (dom's `matches_k` with kin).
KIN_HTML = b"""<!DOCTYPE html><html><head><title>Kin</title></head><body>
<h2>Siblings</h2>
<p>Not changed yet.</p>
<!-- a comment between siblings -->
<p class="two">Not changed yet.</p>
<ul><li>first</li><li>second</li><li>third</li></ul>
<p id="out">No count yet.</p>
<script>
var a = document.querySelectorAll("h2 + p");
for (var i = 0; i < a.length; i = i + 1) { a[i].textContent = "Right after the heading"; }
var b = document.querySelectorAll("h2 ~ p");
document.querySelector("li:last-child").textContent = "the last item";
document.querySelector("li:nth-last-child(2)").textContent = "the one before it";
var two = document.querySelector(".two");
if (two.matches("p + p")) { two.textContent = "A paragraph after a paragraph"; }
var c = document.querySelector("li:first-child").closest("ul ~ p, li ~ li, ul");
document.getElementById("out").textContent = "After the heading: " + b.length + "; closest: " + c.tagName;
console.log("kin done " + b.length);
</script>
</body></html>
"""

IMP_HTML = b"""<!DOCTYPE html><html><head><title>Imported sheets</title>
<style>@import url(/imp/one.css); h1 { color: #ffffff }</style>
<link rel=stylesheet href="/imp/two.css"></head>
<body><h1>Imported sheets</h1><h2>Siblings</h2><p>Right after the heading: green, by h2 + p from one.css.</p>
<p>A later sibling: underlined by h2 ~ p, from deep/three.css, which two.css imports.</p>
<ul><li>one</li><li>two</li><li>the last item: bold, by li:last-child</li></ul>
<p class=x>p.x</p><p class=y>Right after p.x: italic, by p.x + p.y from two.css.</p>
<p class=gone>Hidden by one.css, then shown in gold by two.css, which comes after it.</p></body></html>
"""
IMP_ONE = b"h2 + p { color: #40c040 } li:last-child { font-weight: bold } .gone { display: none } h1 { color: #ff0000 }"
IMP_TWO = b"@import \"deep/three.css\"; p.x + p.y { font-style: italic } .gone { display: block; color: #ffcc00 }"
IMP_THREE = b"h2 ~ p { text-decoration: underline } h2 + p { text-decoration: none }"
SHEET_HTML = b"""<!DOCTYPE html><html><head><title>Sheets over TLS</title>
<link rel="stylesheet" href="http://www.web.test:8092/s3.css"><link rel=stylesheet href="/ok.css"></head>
<body><p class="late">Not gold: the http sheet is refused.</p><p class="ok">Green from the https sheet.</p></body></html>
"""
OK_CSS = b".ok { color: #80ff80; background-color: #203020 }"
PICS_HTML = b"""<!DOCTYPE html><html><head><title>Pictures</title></head><body>
<h1>Pictures</h1>
<p>A PNG wider than the page:</p>
<img src="img/bands.png" alt="Colour bands">
<p>A baseline JPEG:</p>
<img src="/img/sea.jpg" alt="The sea">
<p>An interlaced PNG:</p>
<img src="img/inter.png" alt="Interlaced">
<p>An interlaced GIF with a transparent colour:</p>
<img src="img/tiles.gif" alt="Tiles">
<p>A broken one:</p>
<img src="img/broken.png" alt="Broken picture">
<p>The end.</p>
</body></html>
"""
TLS_PICS = b"""# Pictures over TLS

!> http://www.web.test:8092/img/bands.png Not fetched: an http image on an https page

!> sea.jpg The sea, over TLS

The end.
"""


def decoded(body):
    """The picture of an image body as nav decodes it (PNG by its signature, else GIF, else JPEG), or
    None."""
    if body == BANDS_PNG:
        return (1200, 60, BANDS_PX)
    if body == INTER_PNG:
        return (64, 40, INTER_PX)
    if body == TILES_GIF:
        return (48, 32, TILES_PX)
    if body.startswith(b"\xff\xd8"):
        r = jpegspec.decode(4194304, body)
        if r is not None:
            return (r[0], r[1], [p & 0xffffff for p in r[2]])
    return None


# Wave 17: forms. /echo answers any method with a doc page naming the method, the path (with the
# query) and the body it got.
def echo_page(method, path, body):
    return b"# ECHO " + method + b" " + path + b"\n\nbody: " + body + b"\n"


FORM_HTML = b"""<!DOCTYPE html><html><head><title>Forms</title></head><body><h1>Two forms</h1>
<form action="/echo" method="get"><p>Search: <input name="q" value="old"></p>
<input type="hidden" name="h" value="x y"><input type="submit" name="go" value="Find"></form>
<form action="/echo?drop=1#f" method="POST"><p>Message: <textarea name="msg"></textarea></p>
<input type="checkbox" name="c" value="on"><button name="b" value="1">Send</button></form>
</body></html>
"""

# Wave 19 (forms2): a form whose controls are typed into in the page (tests/forms.py): a text
# field, a password, a hidden field and a submit button, posted to /echo.
INLINE_HTML = b"""<!DOCTYPE html><html><head><title>Sign in</title></head><body><h1>Sign in</h1>
<form action="/echo" method="post"><p>Name: <input name="user" value="ann"></p>
<p>Password: <input type="password" name="pw"></p>
<input type="hidden" name="t" value="7"><input type="submit" name="go" value="Sign in"></form>
<p>Values stay in the page.</p>
</body></html>
"""

# Wave 31: controls in the line of text.
CONTROLS_HTML = b"""<!DOCTYPE html><html><head><title>Controls in lines</title></head><body>
<form action="/echo" method="post"><h2>Search for <input name="q" value="tea"></h2>
<p>Send <input name="n" value="2"> cups to <input name="to" value="the kitchen"> by noon.</p>
<p><label><input type="checkbox" name="hot" checked> Hot</label> <label><input type="radio" name="s" value="b"> big</label></p>
<ul><li>Sugar: <select name="sg"><option>none</option><option selected>one</option></select> lumps</li></ul>
<p>Two side by side: <input type="submit" value="Order"><input type="reset" value="Clear"></p>
<p>Comments, as long as you like: <textarea name="c">a comment long enough that it cannot stay on the line where its label starts, so it starts the next line</textarea></p>
Name: <input name="nm"><br>Email: <input name="em">
<p>A block field <input name="bk" value="own line" style="display: block"> between lines.</p>
</form></body></html>
"""

# Its form as written, for the model's submissions: the action, POST, and its controls in order
# (name, kind: t text, p password, h hidden, s submit; own value). Control number i of the page is
# control i here (one form).
INLINE_FORM = (b"/echo", True, [("user", "t", b"ann"), ("pw", "p", b""), ("t", "h", b"7"), ("go", "s", b"Sign in")])
# The pages whose forms the model knows (a test may add its own; wave 21: a control may carry its
# checked state, a select its options (text, value) and the option chosen).
FORMS = {b"/inline.html": INLINE_FORM}


def form_body(pairs):
    """The URL Standard's urlencoded serialization of name-value pairs."""
    def enc(b):
        return b"".join(b"+" if c == 32 else bytes([c]) if c in b"*-._" or chr(c).isalnum() and c < 128
                        else b"%%%02X" % c for c in b)
    return b"&".join(enc(n) + b"=" + enc(v) for n, v in pairs)


# Wave 18: cookies (tests/cookies.py). /login.html has a form that POSTs to /login, which answers
# with a 303 to /secret and four Set-Cookie headers: a plain one, a Secure one (never sent over
# http), one for another domain (refused) and one for the parent domain web.test (kept). /secret
# says whether the request carried the session cookie.
LOGIN_HTML = b"""<!DOCTYPE html><html><head><title>Log in</title></head><body><h1>Log in</h1>
<form action="/login" method="post"><p>User: <input name="user" value="ann"></p><input type="submit" value="Go"></form>
</body></html>
"""
LOGIN_SET = (b"Set-Cookie: sid=abc123; Path=/\r\nSet-Cookie: sec=s1; Secure; Path=/\r\n"
             b"Set-Cookie: evil=1; Domain=other.test; Path=/\r\nSet-Cookie: par=1; Domain=web.test; Path=/\r\n")


def cookie_answer(path, head):
    """/login and /secret: the status line and headers after it, and the body."""
    if path == "/login":
        return b"303 See Other", LOGIN_SET + b"Location: %s/secret\r\n" % SITE.encode(), b""
    m = re.search(rb"\r\ncookie: *([^\r]*)", head, re.I)
    if m and b"sid=abc123" in m.group(1).split(b"; "):
        return b"200 OK", b"Content-Type: text/x-doc\r\n", b"# Welcome back\n\nYou are logged in.\n"
    return b"200 OK", b"Content-Type: text/x-doc\r\n", b"# Please log in\n"


# Wave 29: a page that runs its scripts. Its script builds part of the page (the heading's text
# and three paragraphs of a list); the form's submit button has a click listener that cancels
# the submission, changes the heading and sets a timer that changes another paragraph; the link
# has a click listener that cancels following it. The model gets the tree after the scripts from
# the dom crate's reference DOM on node (system/dom/gen/refdom.js, given the tree dom's demo
# parses) and converts its serialization with model.py.
SCRIPT_HTML = b"""<!DOCTYPE html><html><head><title>Scripts</title></head><body>
<h1 id="h">Not built</h1>
<div id="list"></div>
<p id="t">No timer has run.</p>
<form action="/never"><p><button id="go">Change the heading</button></p></form>
<p><a id="stay" href="/nowhere.html">A link that goes nowhere</a></p>
<script>
document.getElementById("h").textContent = "Built by a script";
var list = document.getElementById("list");
for (var i = 1; i <= 3; i = i + 1) {
  var p = document.createElement("p");
  p.textContent = "Item " + i + " of the list";
  list.appendChild(p);
}
console.log("built " + list.children.length);
document.getElementById("go").addEventListener("click", function (e) {
  e.preventDefault();
  document.getElementById("h").textContent = "Changed by a click";
  console.log("clicked");
  setTimeout(function () { document.getElementById("t").textContent = "The timer ran."; console.log("timer"); }, 300);
});
document.getElementById("stay").addEventListener("click", function (e) { e.preventDefault(); console.log("link prevented"); });
</script>
</body></html>
"""
SCRIPT_PREVENTED = {"go", "stay"}   # the elements whose click listeners call preventDefault

# Wave 38: external scripts run in document order with the inline ones (the page waits for each);
# a script of a type that is not JavaScript is skipped; an https: page's http: script is refused.
EXT_HTML = b"""<!DOCTYPE html><html><head><title>External scripts</title></head><body>
<h1 id="h">Not built</h1>
<p>The order the scripts ran in:</p>
<ol id="order"></ol>
<script>function note(t) { var li = document.createElement("li"); li.textContent = t; document.getElementById("order").appendChild(li); }
note("inline one");</script>
<script src="/js/ext-a.js"></script>
<script>note("inline two, after " + fromA);</script>
<script src="js/ext-b.js"></script>
<script type="text/template">note("never: not JavaScript");</script>
<script TYPE="Text/JavaScript">note("inline three");
document.addEventListener("DOMContentLoaded", function () { note("DOMContentLoaded"); console.log("ext loaded"); });</script>
</body></html>
"""
EXT_A_JS = b"""var fromA = "external a";
note("external a");
document.getElementById("h").textContent = "Built by external scripts";
"""
EXT_B_JS = b"""note("external b, after " + fromA);
"""
# Wave 38 (2, 4): fetch of same-origin JSON rendered into the page, an XMLHttpRequest, a POST, a
# refused cross-origin fetch, document.cookie (an HttpOnly cookie stays invisible), location's
# parts and document.title. The cookies have Path=/net, so only the requests under /net/ carry them.
NET_HTML = b"""<!DOCTYPE html><html><head><title>Network scripts</title></head><body>
<h1 id="h">Waiting for data</h1>
<p id="cookie">-</p>
<ul id="items"></ul>
<p id="xhr">-</p>
<p id="post">-</p>
<p id="cross">-</p>
<p id="loc">-</p>
<script>
document.title = "Fetched data";
document.cookie = "js=1; Path=/net";
document.getElementById("loc").textContent = "location: " + location.pathname + " on " + location.host + " (" + location.protocol + ")";
fetch("data.json").then(function (r) {
  document.getElementById("h").textContent = "Status " + r.status + (r.ok ? " ok" : " not ok") + ", " + r.headers.get("Content-Type");
  return r.json();
}).then(function (d) {
  d.items.forEach(function (it) {
    var li = document.createElement("li");
    li.textContent = it.name + ": " + it.count;
    document.getElementById("items").appendChild(li);
  });
  document.getElementById("cookie").textContent = "cookie: " + document.cookie;
  console.log("net json done");
}).catch(function (e) { console.log("net json failed: " + e); });
var x = new XMLHttpRequest();
x.open("GET", "/net/note.txt");
x.onload = function () {
  document.getElementById("xhr").textContent = "xhr " + x.readyState + " " + x.status + ": " + x.responseText;
  console.log("net xhr done");
};
x.send();
fetch("http://other.web.test:8092/net/data.json").then(function () { console.log("net cross not refused"); })
  .catch(function (e) { document.getElementById("cross").textContent = "cross-origin: " + e.name; console.log("net cross refused"); });
fetch("post.json", { method: "POST", body: "n=1", headers: { "Content-Type": "application/x-www-form-urlencoded" } })
  .then(function (r) { return r.text(); })
  .then(function (t) { document.getElementById("post").textContent = "post: " + t.trim(); console.log("net post done"); });
</script></body></html>
"""
NET_FINAL = b"""<!DOCTYPE html><html><head><title>Fetched data</title></head><body>
<h1 id="h">Status 200 ok, application/json</h1>
<p id="cookie">cookie: seen=yes; js=1</p>
<ul id="items"><li>apples: 3</li><li>pears: 5</li></ul>
<p id="xhr">xhr 4 200: a note from the server</p>
<p id="post">post: {"posted": true}</p>
<p id="cross">cross-origin: TypeError</p>
<p id="loc">location: /net/page.html on www.web.test:8092 (http:)</p>
</body></html>
"""
NET_JSON = b"""{"items": [{"name": "apples", "count": 3}, {"name": "pears", "count": 5}], "note": "caf\\u00e9"}
"""
NET_SET = b"Set-Cookie: seen=yes; Path=/net\r\nSet-Cookie: secret=s3; Path=/net; HttpOnly\r\n"
# Wave 38 (4): location.href set from a timer goes to another page.
GO_HTML = b"""<!DOCTYPE html><html><head><title>Going</title></head><body>
<p>This page goes on to the about page.</p>
<script>setTimeout(function () { location.href = "/about.doc"; }, 50);</script>
</body></html>
"""
# Wave 38 (3): an https page whose script fetches across origins: refused, and the page loses its
# Secure mark.
NETX_HTML = b"""<!DOCTYPE html><html><head><title>Secure fetch</title></head><body>
<p id="p">Fetching across origins.</p>
<script>fetch("http://www.web.test:8092/net/data.json").catch(function (e) {
  document.getElementById("p").textContent = "Refused: " + e.name + "; the page is no longer marked secure.";
  console.log("netx refused");
});</script>
</body></html>
"""
NETX_FINAL = b"""<!DOCTYPE html><html><head><title>Secure fetch</title></head><body>
<p id="p">Refused: TypeError; the page is no longer marked secure.</p>
</body></html>
"""
# Wave 41: an async function awaits fetch and json() (the engine's promises, settled by dom when
# nav delivers the answer), with a class (a getter), a Map, regular expressions and spread.
ASYNC_HTML = b"""<!DOCTYPE html><html><head><title>Async scripts</title></head><body>
<h1 id="h">Waiting</h1>
<ul id="items"></ul>
<p id="words">-</p>
<p id="total">-</p>
<script>
class Shelf {
  constructor() { this.byName = new Map(); }
  add(name, count) { this.byName.set(name, (this.byName.get(name) || 0) + count); }
  get total() { let t = 0; for (const [name, c] of this.byName) t += c; return t; }
}
async function load() {
  const r = await fetch("shelf.json");
  const d = await r.json();
  const shelf = new Shelf();
  for (const it of d.items) shelf.add(it.name, it.count);
  shelf.add("apples", 1);
  const ul = document.getElementById("items");
  for (const [name, count] of shelf.byName) {
    const li = document.createElement("li");
    li.textContent = name.replace(/^[a-z]/, c => c.toUpperCase()) + " x" + count;
    ul.appendChild(li);
  }
  const vowels = /[aeiou]/g;
  document.getElementById("words").textContent = "vowels: " + [...shelf.byName.keys()].map(n => n.match(vowels).length).join(", ");
  document.getElementById("total").textContent = "total: " + shelf.total + ", from " + r.headers.get("Content-Type");
  return r.status;
}
load().then(s => {
  document.getElementById("h").textContent = "Loaded with async/await (" + s + ")";
  console.log("async done");
}).catch(e => console.log("async failed: " + e));
</script></body></html>
"""
ASYNC_FINAL = b"""<!DOCTYPE html><html><head><title>Async scripts</title></head><body>
<h1 id="h">Loaded with async/await (200)</h1>
<ul id="items"><li>Apples x4</li><li>Pears x5</li></ul>
<p id="words">vowels: 2, 2</p>
<p id="total">total: 9, from application/json</p>
</body></html>
"""
SHELF_JSON = b"""{"items": [{"name": "apples", "count": 3}, {"name": "pears", "count": 5}]}
"""
# The serialization the model shows for the pages whose scripts reach the network (refdom.js has
# no fetch): the tree after every answer.
FINAL = {b"http://www.web.test:8092/net/page.html": NET_FINAL, b"http://www.web.test:8092/net/go.html": GO_HTML,
         b"https://rsa.https.test:8443/netx.html": NETX_FINAL, b"http://www.web.test:8092/net/async.html": ASYNC_FINAL}
# The pages whose scripts take the Secure mark away (a refused mixed script or request).
UNSECURED = {b"https://rsa.https.test:8443/mixed.html", b"https://rsa.https.test:8443/netx.html"}
MIXED_HTML = b"""<!DOCTYPE html><html><head><title>Mixed script</title></head><body>
<h1>A secure page with an http script</h1>
<p id="p">The http script ran.</p>
<script src="http://www.web.test:8092/js/ext-a.js"></script>
<script>if (typeof fromA === "undefined") { document.getElementById("p").textContent = "The http script was refused; this inline one ran."; }
console.log("mixed done");</script>
</body></html>
"""


PAGES = {
    "/script.html": (b"200 OK", b"text/html", SCRIPT_HTML, b""),
    "/ext.html": (b"200 OK", b"text/html", EXT_HTML, b""),
    "/js/ext-a.js": (b"200 OK", b"text/javascript", EXT_A_JS, b""),
    "/js/ext-b.js": (b"200 OK", b"application/javascript", EXT_B_JS, b""),
    "/net/page.html": (b"200 OK", b"text/html", NET_HTML, NET_SET),
    "/net/data.json": (b"200 OK", b"application/json", NET_JSON, b""),
    "/net/note.txt": (b"200 OK", b"text/plain", b"a note from the server\n", b""),
    "/net/post.json": (b"200 OK", b"application/json", b'{"posted": true}\n', b""),
    "/net/go.html": (b"200 OK", b"text/html", GO_HTML, b""),
    "/net/async.html": (b"200 OK", b"text/html", ASYNC_HTML, b""),
    "/net/shelf.json": (b"200 OK", b"application/json", SHELF_JSON, b""),
    "/login.html": (b"200 OK", b"text/html", LOGIN_HTML, b""),
    "/form.html": (b"200 OK", b"text/html", FORM_HTML, b""),
    "/inline.html": (b"200 OK", b"text/html", INLINE_HTML, b""),
    "/controls.html": (b"200 OK", b"text/html", CONTROLS_HTML, b""),
    "/pics.html": (b"200 OK", b"text/html", PICS_HTML, b""),
    "/styled.html": (b"200 OK", b"text/html", STYLED_HTML, b""),
    "/styled2.html": (b"200 OK", b"text/html", STYLED2_HTML, b""),
    "/styled3.html": (b"200 OK", b"text/html", STYLED3_HTML, b""),
    "/s3.css": (b"200 OK", b"text/css", S3_CSS, b""),
    "/imp/page.html": (b"200 OK", b"text/html", IMP_HTML, b""),
    "/kin.html": (b"200 OK", b"text/html", KIN_HTML, b""),
    "/over.html": (b"200 OK", b"text/html", OVER_HTML, b""),
    "/imp/one.css": (b"200 OK", b"text/css", IMP_ONE, b""),
    "/imp/two.css": (b"200 OK", b"text/css", IMP_TWO, b""),
    "/imp/deep/three.css": (b"200 OK", b"text/css", IMP_THREE, b""),
    "/css37/values.html": (b"200 OK", b"text/html", CSS37["values"], b""),
    "/css37/selectors.html": (b"200 OK", b"text/html", CSS37["selectors"], b""),
    "/css37/props.html": (b"200 OK", b"text/html", CSS37["props"], b""),
    "/css37/atrules.html": (b"200 OK", b"text/html", CSS37["atrules"], b""),
    "/img/bands.png": (b"200 OK", b"image/png", BANDS_PNG, b""),
    "/img/sea.jpg": (b"200 OK", b"image/jpeg", SEA_JPG, b""),
    "/img/inter.png": (b"200 OK", b"image/png", INTER_PNG, b""),
    "/img/tiles.gif": (b"200 OK", b"image/gif", TILES_GIF, b""),
    "/img/broken.png": (b"200 OK", b"image/png", b"this is not a PNG file", b""),
    "/index.doc": (b"200 OK", b"text/x-doc; charset=utf-8", INDEX, b""),
    "/about.doc": (b"200 OK", b"text/plain", ABOUT, b""),
    "/sub/page.doc": (b"200 OK", b"text/x-doc", SUB, b""),
    "/plain.txt": (b"200 OK", b"text/plain", PLAIN, b""),
    "/redirect": (b"302 Found", b"text/plain", b"", b"Location: %s/sub/page.doc\r\n" % SITE.encode()),
    "/to-https": (b"302 Found", b"text/plain", b"", b"Location: https://rsa.https.test:8443/index.doc\r\n"),
    "/html/index.html": (b"200 OK", b"text/html; charset=UTF-8", HTML_INDEX, b""),
    "/html/sub/two.html": (b"200 OK", b"TEXT/HTML", HTML_TWO, b""),
    "/html/bare": (b"200 OK", None, HTML_BARE, b""),
    "/gz.doc": (b"200 OK", b"text/x-doc", GZ_DOC, b"Content-Encoding: gzip\r\n"),
}
NOT_FOUND = (b"404 Not Found", b"text/x-doc", MISSING, b"")

# The TLS site: the RSA server (8443) and the P-256 server (8444).
TLS_INDEX = b"""# A secure page

This page came over TLS 1.3 from a server whose certificate chain leads to the test's RSA root.

=> /to-http A link that redirects to http
=> https://ec.https.test:8444/page.html The P-256 server
"""
TLS_HTML = b"""<!DOCTYPE html><html><head><title>Over TLS</title></head>
<body><h1>An HTML page over TLS</h1><p>Its server's chain is ECDSA P-256 with SHA-256, under
the test's P-256 root.</p><p><a href="/page.html#again">This page</a> and
<a href="http://www.web.test:8092/index.doc">the plain site</a>.</p></body></html>
"""
TLS_PAGES = {
    8443: {"/index.doc": (b"200 OK", b"text/x-doc", TLS_INDEX, b""),
           "/pics.doc": (b"200 OK", b"text/x-doc", TLS_PICS, b""),
           "/sea.jpg": (b"200 OK", b"image/jpeg", SEA_JPG, b""),
           "/sheet.html": (b"200 OK", b"text/html", SHEET_HTML, b""),
           "/ok.css": (b"200 OK", b"text/css", OK_CSS, b""),
           "/mixed.html": (b"200 OK", b"text/html", MIXED_HTML, b""),
           "/netx.html": (b"200 OK", b"text/html", NETX_HTML, b""),
           "/to-http": (b"302 Found", b"text/plain", b"", b"Location: %s/about.doc\r\n" % SITE.encode())},
    8444: {"/page.html": (b"200 OK", b"text/html", TLS_HTML, b"")},
    8445: {},
    8446: {},
}
TLS_HOSTS = {"rsa.https.test": 8443, "ec.https.test": 8444, "wrong.https.test": 8443,
             "expired.https.test": 8445, "untrusted.https.test": 8446}
# The names each port's certificate is for: any other name fails the handshake (bad_certificate),
# as do the expired leaf and the untrusted chain.
TLS_GOOD = {("rsa.https.test", 8443), ("ec.https.test", 8444)}


def tls_page(status, ctype, body, extra):
    typeline = b"" if ctype is None else b"Content-Type: %s\r\n" % ctype
    return (b"HTTP/1.1 %s\r\n%sContent-Length: %d\r\n%s\r\n" % (status, typeline, len(body), extra) + body, False)


class Server:
    """HTTP/1.1 for the guest's 10.0.2.2:PORT, on 127.0.0.1 at a free port (self.port); /slow.doc
    never answers (until the client closes)."""

    def __init__(self):
        self.sock, self.port = qemulock.tcp_listener()
        self.requests = []
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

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
            while m and len(rest) < int(m.group(1)):   # wave 17: a POST's body
                more = conn.recv(4096)
                if not more:
                    break
                rest += more
                data += more
            self.requests.append(data)
            path = data.split(b" ")[1].decode() if data.count(b" ") >= 2 else ""
            if path.startswith("/echo"):
                body = echo_page(data.split(b" ")[0], path.encode(), rest)
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/x-doc\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
            elif path in ("/login", "/secret"):
                status, extra, body = cookie_answer(path, head)
                conn.sendall(b"HTTP/1.1 %s\r\n%sContent-Length: %d\r\n\r\n" % (status, extra, len(body)) + body)
            elif path != "/slow.doc":
                status, ctype, body, extra = PAGES.get(path, NOT_FOUND)
                typeline = b"" if ctype is None else b"Content-Type: %s\r\n" % ctype
                if b"Content-Encoding: gzip" in extra:
                    body = gzip.compress(body, mtime=0)   # the model shows the page decoded
                conn.sendall(b"HTTP/1.1 %s\r\n%sContent-Length: %d\r\n%s\r\n"
                             % (status, typeline, len(body), extra) + body)
            while conn.recv(4096):
                pass
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self.sock.close()


# ---- The built-in and error pages: their texts, read from system/nav/src/pages.rt.
PAGES_RT = open("system/nav/src/pages.rt").read()


def const(name):
    body = re.search(r'pub const %s: &\[u8\] = b"(.*?)";\n' % name, PAGES_RT, re.S).group(1)
    assert "\\" not in body
    return body.encode()


def error_page(title, url):
    m = re.search(r'page\(b"%s", url,\s*b"([^"]*)", (true|false)\)' % re.escape(title), PAGES_RT)
    why, retry = m.group(1).encode(), m.group(2) == "true"
    out = b"# " + title.encode() + b"\n\n" + why + b"\n\n```\n" + url + b"\n```\n\n"
    if retry and url and all(33 <= c <= 126 for c in url):
        out += b"=> " + url + b" Try again\n"
    return out + b"=> about:home The start page\n"


ABOUT_PAGES = {b"home": const("HOME"), b"help": const("HELP"), b"proofs": const("PROOFS"), b"blank": b""}


# ---- What a page shows for a response (the render seam, as nav's README describes it).
def media(ct):
    return bytes(c for c in ct.split(b";")[0] if c not in b" \t").lower()


def is_html(ct, body):
    m = media(ct)
    if m in (b"text/html", b"application/xhtml+xml"):
        return True
    return m == b"" and body.lstrip(b"\t\n\x0c\r ").lower().startswith((b"<!doctype html", b"<html"))


# Wave 47: the browser's columns, which nav converts HTML at (`shown_for_c`, `restyled_i`): 126
# here (the whole screen); tests/desktop.py sets it to a window's columns before each step.
COLS = [126]


def render(ct, body, url):
    m = media(ct)
    path = urlsplit(url.decode()).path
    if m == b"text/x-doc" or path.endswith(".doc"):
        return body
    if is_html(ct, body):
        return htmlmodel.page(body, url.decode(), columns=COLS[0])
    if m.startswith(b"text/") or m == b"":
        lines = body.replace(b"\r", b"").replace(b"\t", b"    ").split(b"\n")
        lines = [b" " + l if l.startswith(b"`") else l for l in lines]
        return b"```\n" + b"\n".join(lines) + b"\n```\n"
    return b"# This page can't be shown\n\nIt was sent as " + m + b", which is not text.\n"


SCRIPT_EL = re.compile(rb"<!--[\s\S]*?(?:-->|$)|<style[\s\S]*?(?:</style|$)|<script(?=[\s>/])([^>]*)>([\s\S]*?)(?:</script|$)", re.I)
JS_TYPES = {b"", b"text/javascript", b"application/javascript", b"text/ecmascript", b"application/ecmascript",
            b"application/x-javascript", b"text/x-javascript"}


def tag_attr(attrs, name):
    """The value of a start tag's first attribute `name` (None if it has none; b"" for a bare one)."""
    for m in re.finditer(rb"""([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]*)))?""", attrs):
        if m.group(1).lower() == name:
            return m.group(2) if m.group(2) is not None else m.group(3) if m.group(3) is not None else m.group(4) or b""
    return None


def script_plan(body):
    """Wave 38: nav's `plan`: the page's script elements that run, in document order, as (external,
    src or text): no type, or a JavaScript one (in any case)."""
    out = []
    for m in SCRIPT_EL.finditer(body):
        if not m.group(0)[:7].lower() == b"<script":
            continue
        t = tag_attr(m.group(1) or b"", b"type")
        if t is not None and t.lower() not in JS_TYPES:
            continue
        src = tag_attr(m.group(1) or b"", b"src")
        out.append((True, src) if src is not None else (False, m.group(2)))
    return out


def has_inline_script(body):
    """Wave 29, wave 38: whether an HTML page has a script that runs (inline or external)."""
    return len(script_plan(body)) > 0


def script_programs(url, body):
    """Wave 38: the program run for each entry of the plan: an inline script's text, or the body
    of the 2xx response to an external one's resolved src if the page may fetch it (else empty)."""
    progs = []
    for external, t in script_plan(body):
        if not external:
            progs.append(t)
            continue
        u = resolve(url, t)
        text = b""
        if img_allowed(url, u):
            status, _, b = raw_ct(u)
            text = b if 200 <= status < 300 else b""
        progs.append(text)
    return progs


def scripted_html(body, clicks, url):
    """Wave 29: the page's serialization after its scripts, load listeners and timers, then a click
    on each element named (by id), each followed by the timers it set: refdom.js on node, given the
    tree dom's demo parses (build/domdemo). Wave 38: refdom runs the programs nav runs, in order
    (external ones as fetched), given as inline scripts of a page of their own."""
    if url in FINAL:
        return FINAL[url]
    tmp = "build/web-refdom"
    os.makedirs(tmp, exist_ok=True)
    tree = subprocess.run(["build/domdemo"], input=b"#tree\n" + body, capture_output=True, check=True).stdout
    open(tmp + "/tree", "wb").write(tree)
    progs = b"".join(b"<script>" + p + b"</script>" for p in script_programs(url, body))
    open(tmp + "/page.html", "wb").write(progs + b"".join(b"<!--click:%s-->" % c.encode() for c in clicks))
    out = subprocess.run(["node", "system/dom/gen/refdom.js", tmp + "/tree", tmp + "/page.html"],
                         capture_output=True, check=True).stdout
    # refdom.js reads the files as Latin-1 and node writes UTF-8: back to the page's bytes.
    return out.decode("utf-8").encode("latin-1").split(b"\n--- log\n")[0]


def shown_for(url, status, ct, body):
    if 200 <= status < 300 and is_html(ct, body) and has_inline_script(body):
        path = urlsplit(url.decode()).path
        if media(ct) != b"text/x-doc" and not path.endswith(".doc"):
            # Wave 29: nav's `scripts_begin`: the page's scripts run, the serialization shown.
            return htmlmodel.page(scripted_html(body, [], url), url.decode(), columns=COLS[0])
    page = render(ct, body, url)
    return page if 200 <= status < 300 else b"# HTTP %d\n\n" % status + page


LAST = [None]   # (wave 27) the status, type and body of the response `answer` last showed, if any


def answer(url):
    """The address shown, the bytes of the page and its mark (True: came over TLS), for a load of
    the resolved address url; None for a load that never ends."""
    LAST[0] = None
    if url.startswith(b"about:"):
        return url, ABOUT_PAGES.get(url[6:]) or error_page("No such page", url), False
    if url.startswith(b"store:"):
        if url == b"store:" + STORE_HASH.encode():
            return url, STORE_DOC, False
        return url, error_page("Not in the store", url), False
    if not url.startswith(b"http://") and not url.startswith(b"https://"):
        return url, error_page("Unknown kind of address", url), False
    for _ in range(6):
        u = url.decode()
        p = urlsplit(u)
        tls = p.scheme == "https"
        if tls:
            if p.hostname not in TLS_HOSTS:
                return url, error_page("No such host", url), False
            port = p.port or 443
            if port != TLS_HOSTS[p.hostname]:
                return url, error_page("Connection refused", url), False
            if (p.hostname, port) not in TLS_GOOD:
                return url, error_page("Certificate not accepted", url), False
            pages = TLS_PAGES[port]
        else:
            if p.hostname == "nowhere.web.test":
                return url, error_page("No such host", url), False
            if p.port != PORT:
                return url, error_page("Connection refused", url), False
            pages = PAGES
        path = p.path + ("?" + p.query if p.query else "")
        if path == "/slow.doc" and not tls:
            return None
        status, ct, body, extra = pages.get(path, NOT_FOUND)
        if extra.startswith(b"Location: "):
            url = extra[10:].strip()
            continue
        LAST[0] = (int(status[:3]), ct or b"", body)
        return url, shown_for(url, int(status[:3]), ct or b"", body), tls


def raw_ct(url):
    """The status, content type and body an address answers with (no redirects)."""
    p = urlsplit(url.decode())
    pages = TLS_PAGES[TLS_HOSTS[p.hostname]] if p.scheme == "https" else PAGES
    status, ct, body, extra = pages.get(p.path, NOT_FOUND)
    return int(status[:3]), ct or b"", body


def raw(url):
    """The status and body an image address answers with (no redirects among the images)."""
    p = urlsplit(url.decode())
    pages = TLS_PAGES[TLS_HOSTS[p.hostname]] if p.scheme == "https" else PAGES
    status, ct, body, extra = pages.get(p.path, NOT_FOUND)
    return int(status[:3]), body


def img_allowed(page, u):
    """nav's `img_allowed`: an https: image, or an http: one on a page that is not https:."""
    return u.startswith(b"https://") or (u.startswith(b"http://") and not page.startswith(b"https://"))


def resolve(base, target):
    t = urldefrag(target.decode())[0]
    if base.startswith(b"http://") or base.startswith(b"https://") or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", t):
        return urljoin(base.decode(), t).encode() if not re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", t) else t.encode()
    return t.encode()


class Web(model.Browser):
    """The browser with network targets: a load is resolved against the page's address and answered
    with `answer`, under the address shown; a load that never ends stays pending until Esc."""

    def __init__(self):
        self.page, self.history = model.Page(b"about:home", ABOUT_PAGES[b"home"]), []
        self.page.secure = False
        self.editing, self.address, self.missing = False, b"", None
        self.px, self.py, self.loads, self.pending = 512, 384, [], None
        self.sheet_requests = []
        self.js = None   # wave 29: (address, source, clicks so far) of the scripted page shown
        self.kept_js = {}  # wave 29: (address, depth) -> source of the scripted pages left
        self.src = None  # wave 47: (address, depth, HTML, sheet texts, import texts) of the HTML page shown (nav's page_html)

    def key(self, c):
        back = c == ord("b") and not self.editing and self.page.typing() is None and self.history
        if back:
            self.leave_js()
        out = model.Browser.key(self, c)
        if back:
            # nav's `script_back`: a scripted page gone back to runs its scripts again from its
            # source; the page the history kept is shown again from the new tree (`restyle`).
            body = self.kept_js.get((self.page.target, len(self.history)))
            if body is not None:
                self.js = (self.page.target, body, [])
                self.script_click(None)
        return out

    def leave_js(self):
        """nav's `leave_script`: the source of the scripted page left is kept, by address and depth."""
        if self.js is not None:
            self.kept_js[(self.js[0], len(self.history))] = self.js[1]
        self.js = None

    def script_click(self, node_id):
        """Wave 29: `click` dispatched at the element with that id on the scripted page shown: the
        page shown again from the tree after it (and the timers it set), in place (browse's
        `restyle`: top line and selection kept). True if a listener prevented the default."""
        url, body, clicks = self.js
        if node_id is not None:
            clicks.append(node_id)
        p = self.page
        html = scripted_html(body, clicks, url)
        texts, imps = self.src[3:] if self.src is not None and self.src[0] == p.target else ([], [])
        page = model.Page(p.target, htmlmodel.page(html, url.decode(), texts, columns=COLS[0], imps=imps), p.cols, p.rows)
        if self.src is not None and self.src[0] == p.target:
            self.src = (self.src[0], self.src[1], html, texts, imps)
        page.secure, page.top = p.secure, min(p.top, max(0, len(page.lines) - page.rows))
        page.sel = p.sel if p.sel is not None and p.sel < len(page.links) else None
        self.page = page
        return node_id in SCRIPT_PREVENTED

    def script_html(self):
        url, body, clicks = self.js
        return scripted_html(body, clicks, url)

    def link_id(self, target):
        """dom's `link_node` rule: the first a element with an href whose resolved href is target
        (the test's pages give such links an id or have no listeners)."""
        for m in re.finditer(rb"<a\b([^>]*)>", self.script_html()):
            h = re.search(rb'href="([^"]*)"', m.group(1))
            if h and resolve(self.page.target, h.group(1)) == target:
                i = re.search(rb'id="([^"]*)"', m.group(1))
                return i.group(1).decode() if i else None
        return None

    def control_id(self, j):
        """dom's `control_node` rule: control number n (from field j's key) is the n-th input,
        textarea, button or select inside a form in document order."""
        n = int(model.fields_of(self.page.data)[j][0][1:5])
        html = self.script_html()
        found = []
        for f in re.finditer(rb"<form\b[\s\S]*?</form>", html):
            found += re.findall(rb"<(?:input|textarea|button|select)\b([^>]*)>", f.group(0))
        if n < len(found):
            i = re.search(rb'id="([^"]*)"', found[n])
            return i.group(1).decode() if i else None
        return None

    def activate(self, j):
        if self.js is not None and self.js[0] == self.page.target:
            node_id = self.control_id(j)
            if node_id is not None and self.script_click(node_id):
                return
        model.Browser.activate(self, j)

    def load(self, target):
        if self.js is not None and self.js[0] == self.page.target and not self.editing:
            node_id = self.link_id(resolve(self.page.target, target))
            if node_id is not None and self.script_click(node_id):
                return
        url = resolve(self.page.target, target)
        got = answer(url)
        self.loads.append((target, url))
        if got is None:
            self.pending = url
            return
        self.pending = None
        self.leave_js()
        self.history.append(self.page)
        self.page = model.Page(got[0], got[1])
        self.page.secure = got[2] and got[0] not in UNSECURED
        self.js = None
        if LAST[0] is not None and 200 <= LAST[0][0] < 300 and is_html(LAST[0][1], LAST[0][2]) \
                and has_inline_script(LAST[0][2]) and not got[1].startswith(b"# HTTP"):
            self.js = (got[0], LAST[0][2], [])
        self.src = None
        if LAST[0] is not None and 200 <= LAST[0][0] < 300 and is_html(LAST[0][1], LAST[0][2]) \
                and media(LAST[0][1]) != b"text/x-doc" and not urlsplit(got[0].decode()).path.endswith(".doc"):
            html = scripted_html(LAST[0][2], [], got[0]) if self.js is not None else LAST[0][2]
            self.src = (got[0], len(self.history), html, [], [])
        if url.startswith((b"http://", b"https://")):
            self.sheets()
            self.pictures()

    def sheets(self):
        """Wave 27: an HTML page shown from a success has its linked sheets fetched (the first 16,
        allowed addresses only, before the images); then it is converted again with each 2xx body
        as its link's text (empty for the others) and shown (browse's `restyle`: nothing was typed,
        the top line was the first)."""
        p = self.page
        if LAST[0] is None:
            return
        status, ct, body = LAST[0]
        path = urlsplit(p.target.decode()).path
        if not (200 <= status < 300) or media(ct) == b"text/x-doc" or path.endswith(".doc") or not is_html(ct, body):
            return
        if has_inline_script(body):
            body = scripted_html(body, [], p.target)   # wave 29: the sheets of the document shown
        targets = htmlmodel.links_of(body)[:16]
        allowed = [img_allowed(p.target, resolve(p.target, t)) for t in targets]
        texts = []
        for t, ok in zip(targets, allowed):
            text = b""
            if ok:
                s, _, b = raw_ct(resolve(p.target, t))
                self.sheet_requests.append(resolve(p.target, t))
                text = b if 200 <= s < 300 else b""
            texts.append(text)
        # Wave 47: then the @imports of the page's sheets (html's sheet_imports with those texts),
        # the first 16, each resolved against its sheet's address; the allowed ones fetched.
        imps = []
        for k, a in htmlmodel.imports_of(body, texts)[:16]:
            base = p.target if k == 0 else resolve(p.target, targets[k - 1] if k - 1 < len(targets) else b"")
            u = resolve(base, a.encode() if isinstance(a, str) else a)
            text = b""
            if img_allowed(p.target, u) and resolve(p.target, u) == u:
                s, _, b = raw_ct(u)
                self.sheet_requests.append(u)
                text = b if 200 <= s < 300 else b""
                imps.append((True, text))
            else:
                imps.append((False, text))
        if self.src is not None and self.src[0] == p.target:
            self.src = (self.src[0], self.src[1], self.src[2], texts, [t for _, t in imps])
        if not any(allowed) and not any(ok for ok, _ in imps):
            return
        secure = p.secure
        self.page = model.Page(p.target, htmlmodel.page(body, p.target.decode(), texts, columns=COLS[0], imps=[t for _, t in imps]))
        self.page.secure = secure

    def pictures(self):
        """The page's images fetched in order (nav: the first 32, allowed addresses only), each
        2xx body that decodes becoming a picture (browse's `add_picture`)."""
        p = self.page
        self.images = []
        for b in model.parse(p.data):
            if b[0] == "image" and len(self.images) < 32:
                self.images.append(b[1])
        self.pics = 0
        for t in self.images:
            u = resolve(p.target, t)
            if not img_allowed(p.target, u):
                continue
            status, body = raw(u)
            pic = decoded(body) if 200 <= status < 300 else None
            if pic is not None:
                p.add_picture(t, pic)
                self.pics += 1

    def submit(self, j):
        """Wave 19: `Effect::Submit(j)` on a page whose form is known here (`FORMS`; one form a
        page, control number i its control i): the form data from the controls' values and states
        shown in the page (field blocks: a key's number is its control's; wave 21: a checkbox
        checked when its letter is upper case, a select's option by its key's pick), the button
        pressed if control j is one; answered by the echo page."""
        f = self.page_form()
        if f is None:
            return
        action, post, controls = f
        fields = model.fields_of(self.page.data)
        shown = {int(k[1:5]): (k, v) for k, v in fields}
        key = fields[j][0]
        pressed = int(key[1:5]) if key[:1] == b"s" else None
        pairs = []
        for i, c in enumerate(controls):
            name, kind, own = c[0], c[1], c[2]
            on = c[3] if len(c) > 3 else False
            if kind in "tp":
                pairs.append((name.encode(), shown[i][1] if i in shown else own))
            elif kind == "h" or (kind == "s" and i == pressed):
                pairs.append((name.encode(), own))
            elif kind in "cr" and (shown[i][0][:1] in (b"C", b"R") if i in shown else on):
                pairs.append((name.encode(), own or b"on"))
            elif kind == "o":
                pick = int(shown[i][0][5:9]) if i in shown else on
                if pick < len(own):
                    pairs.append((name.encode(), own[pick][1]))
        body = form_body(pairs)
        url = resolve(self.page.target, action)
        self.loads.append((action, url))
        self.history.append(self.page)
        self.page = model.Page(url, echo_page(b"POST", action, body))
        self.page.secure = False

    def page_form(self):
        return next((f for path, f in FORMS.items() if self.page.target.endswith(path)), None)

    def choose(self, j):
        """Wave 21: `Effect::Choose(j)` (nav's `form::choose`) for a select: its next option."""
        f = self.page_form()
        if f is None:
            return
        key = model.fields_of(self.page.data)[j][0]
        n = int(key[1:5])
        if key[:1] == b"o" and f[2][n][1] == "o" and f[2][n][2]:
            opts = f[2][n][2]
            pick = (int(key[5:9]) + 1) % len(opts)
            self.page.set_field(j, b"o%04d%04d" % (n, pick), opts[pick][0])

    def mark(self):
        if self.page.secure:
            return "secure"
        if self.page.target.startswith((b"http://", b"https://")):
            return "not-secure"
        return "local"

    def stop(self):
        self.pending = None

    def picture(self):
        s = model.Browser.picture(self)
        if self.mark() != "local":
            text, bg = (b"secure", SECURE_BG) if self.page.secure else (b"not secure", PLAIN_BG)
            width = 8 * len(text) + 16
            s.fill_rect(model.W - width, 0, width, 24, bg)
            s.text(model.W - width + 8, 4, text, BAR_TEXT, bg)
        if self.pending is not None:
            s.fill_rect(0, model.H - 24, model.W, 24, LOAD_BG)
            s.text(8, model.H - 20, b"loading " + self.pending + b"   (Esc stops)", BAR_TEXT, LOAD_BG)
        return s

    def frame(self, keys, clicks):
        line = model.Browser.frame(self, keys, clicks).replace("browse: shown", "web: shown", 1)
        return line + " mark " + self.mark() + (" loading" if self.pending is not None else "")

    def link(self, target):
        """Where the first link to target on the page shown is: its first cell's line and column
        (prefix included)."""
        p = self.page
        return [(i, len(l[1]) + j) for i, l in enumerate(p.lines) for j, (_, m) in enumerate(l[4])
                if model.link_of_mark(m) and p.links[model.link_of_mark(m) - 1] == target][0]


# ---- The session.
QCODES = {":": "shift-semicolon", "/": "slash", ".": "dot", "-": "minus", "_": "shift-minus", "#": "shift-3"}


def typed(text):
    return [QCODES.get(ch, ch) for ch in text]


def key_byte(k):
    named = {"ret": 10, "backspace": 8, "spc": 32, "shift-semicolon": 58, "slash": 47, "dot": 46, "minus": 45, "shift-minus": 95, "shift-3": 35}
    return named[k] if k in named else ord(k)


def session():
    """The steps: ("keys", [...]), ("click-link", target), ("dump", name), ("esc",)."""
    return [
        ("keys", ["g"] + typed(SITE + "/index.doc") + ["ret"]),
        ("dump", "a"),
        ("keys", ["n", "ret"]),
        ("click-link", b"sub/page.doc"),
        ("keys", ["b"]),
        ("dump", "b"),
        ("keys", ["b", "n", "n", "ret"]),
        ("dump", "c"),
        ("keys", ["b", "n", "ret"]),
        ("keys", ["b", "n", "ret"]),
        ("keys", ["b", "n", "ret"]),
        ("dump", "d"),
        ("keys", ["p", "n"]),
        ("esc",),
        ("keys", ["n", "ret"]),
        ("dump", "e"),
        ("keys", ["b", "n", "ret"]),
        ("keys", ["b", "n", "ret"]),
        ("dump", "f"),
        ("keys", ["g"] + typed(SITE + "/html/index.html") + ["ret"]),
        ("dump", "g"),
        ("keys", ["n", "ret"]),
        ("dump", "h"),
        ("wait", "web: images done 0"),   # the tag soup's img is asked for (404) before the page is left
        ("keys", ["b", "n", "ret"]),
        ("dump", "i"),
        ("keys", ["b", "n", "ret"]),
        ("dump", "j"),
        ("keys", ["g"] + typed("https://rsa.https.test:8443/index.doc") + ["ret"]),
        ("dump", "k"),
        ("keys", ["n", "ret"]),
        ("dump", "l"),
        ("keys", ["g"] + typed(SITE + "/to-https") + ["ret"]),
        ("keys", ["n", "n", "ret"]),
        ("dump", "m"),
        ("keys", ["g"] + typed("https://wrong.https.test:8443/index.doc") + ["ret"]),
        ("dump", "n"),
        ("keys", ["g"] + typed("https://expired.https.test:8445/index.doc") + ["ret"]),
        ("keys", ["g"] + typed("https://untrusted.https.test:8446/index.doc") + ["ret"]),
        ("dump", "o"),
        ("keys", ["b", "b", "b"]),
        ("dump", "p"),
        ("keys", ["g"] + typed(SITE + "/gz.doc") + ["ret"]),
        ("dump", "q"),
        ("keys", ["g"] + typed(SITE + "/pics.html") + ["ret"]),
        ("wait", "web: images done 4"),
        ("dump", "r"),
        ("keys", ["g"] + typed("https://rsa.https.test:8443/pics.doc") + ["ret"]),
        ("wait", "web: images done 1"),
        ("dump", "s"),
        ("keys", ["g"] + typed(SITE + "/styled.html") + ["ret"]),   # wave 23: style sheets
        ("dump", "t"),
        ("keys", ["g"] + typed(SITE + "/styled2.html") + ["ret"]),   # wave 25: colours and places
        ("dump", "u"),
        ("keys", ["g"] + typed(SITE + "/styled3.html") + ["ret"]),   # wave 27: origins, fills, a linked sheet
        ("wait", "web: sheet got " + SITE + "/s3.css"),
        ("dump", "v"),
        ("keys", ["g"] + typed("https://rsa.https.test:8443/sheet.html") + ["ret"]),   # wave 27: mixed content
        ("wait", "web: sheet got https://rsa.https.test:8443/ok.css"),
        ("dump", "w"),
        ("keys", ["g"] + typed(SITE + "/script.html") + ["ret"]),   # wave 29: scripts
        ("wait", "web: console: built 3"),
        ("dump", "x"),
        ("keys", ["n", "ret"]),                     # the button: its click listener cancels the submission
        ("wait", "web: console: timer"),
        ("dump", "y"),
        ("click-link", SITE.encode() + b"/nowhere.html"),   # the link: its listener cancels following it
        ("wait", "web: console: link prevented"),
        ("dump", "z"),
        ("keys", ["g"] + typed(SITE + "/index.doc") + ["ret"]),   # leave the scripted page, then back:
        ("keys", ["b"]),                                         # its scripts run again from its source
        ("dump", "back"),
        ("keys", ["g"] + typed(SITE + "/ext.html") + ["ret"]),   # wave 38: external scripts, in order
        ("wait", "web: console: ext loaded"),
        ("dump", "ext"),
        ("keys", ["g"] + typed("https://rsa.https.test:8443/mixed.html") + ["ret"]),   # an http script refused
        ("wait", "web: console: mixed done"),
        ("dump", "mixed"),
        ("keys", ["g"] + typed(SITE + "/net/page.html") + ["ret"]),   # wave 38: fetch, XHR, cookies
        ("wait", "web: console: net post done"),
        ("dump", "net"),
        ("keys", ["g"] + typed("https://rsa.https.test:8443/netx.html") + ["ret"]),   # a refused fetch
        ("wait", "web: console: netx refused"),
        ("dump", "netx"),
        ("keys", ["g"] + typed(SITE + "/net/go.html") + ["ret"]),   # location.href = from a timer
        ("load", "/about.doc", "web: script go " + SITE + "/about.doc"),
        ("dump", "go"),
        ("keys", ["g"] + typed(SITE + "/net/async.html") + ["ret"]),   # wave 41: async/await with fetch
        ("wait", "web: console: async done"),
        ("dump", "async"),
        ("keys", ["g"] + typed(SITE + "/controls.html") + ["ret"]),   # wave 31: controls in the line of text
        ("dump", "ctl"),
        ("keys", ["g"] + typed(SITE + "/css37/values.html") + ["ret"]),   # wave 37: CSS values
        ("dump", "c37v"),
        ("keys", ["g"] + typed(SITE + "/css37/selectors.html") + ["ret"]),   # wave 37: selectors
        ("dump", "c37s"),
        ("keys", ["g"] + typed(SITE + "/css37/props.html") + ["ret"]),   # wave 37: properties
        ("dump", "c37p"),
        ("keys", ["g"] + typed(SITE + "/css37/atrules.html") + ["ret"]),   # wave 37: at-rules
        ("wait", "web: import got " + SITE + "/css37/never-fetched.css"),   # wave 47: its @import (404)
        ("dump", "c37a"),
        ("keys", ["g"] + typed("/imp/page.html") + ["ret"]),   # wave 47: imported sheets
        ("wait", "web: import got " + SITE + "/imp/deep/three.css"),
        ("dump", "imp"),
        ("keys", ["g"] + typed("/kin.html") + ["ret"]),   # wave 47: sibling selectors in scripts
        ("wait", "web: console: kin done 3"),
        ("dump", "kin"),
        ("keys", ["g"] + typed("/over.html") + ["ret"]),   # wave 47: overline
        ("dump", "over"),
        ("keys", ["q"]),
    ]


def run_model():
    b, keys, clicks = Web(), 0, 0
    for step in session():
        quit, extra = False, None
        if step[0] == "keys":
            for k in step[1]:
                keys += 1
                quit = b.key(key_byte(k)) == "quit" or quit
        elif step[0] == "esc":
            b.stop()
        elif step[0] == "load":   # wave 38: a load a page's script asked for
            b.load(step[1].encode())
        elif step[0] == "click-link":
            i, col = b.link(step[1])
            x, y = model.VIEW_X + 8 * col + 4, model.VIEW_Y + 16 * (i - b.page.top) + 8
            extra = (x - b.px, y - b.py)
            b.mouse(x, y, False)
            clicks += 1
            b.mouse(b.px, b.py, True)
        yield step, extra, (None if quit else b.frame(keys, clicks)), b


def qmp(sock, *args):
    subprocess.run([sys.executable, "tests/qmp.py", args[0], sock] + list(args[1:]), check=True,
                   stdout=subprocess.DEVNULL)


def wait(lines, text, seconds=60):
    for _ in range(seconds * 10):
        if any(text == l.replace("\r", "") for l in lines):
            return True
        time.sleep(0.1)
    print("FAIL web: %r never appeared" % text.strip())
    return False


def drive(lines, sock):
    if not wait(lines, "web: ready\n", 90):
        return False
    for step, extra, line, _ in run_model():
        kind = step[0]
        if kind == "dump":
            qmp(sock, "dump", "build/web-%s.ppm" % step[1])
            continue
        if kind == "wait":
            if not wait(lines, step[1] + "\n", 120):
                return False
            time.sleep(1)   # the redraw after the last picture
            continue
        if kind == "load":
            if not wait(lines, step[2] + "\n", 120):
                return False
            if not wait(lines, (line + "\n") if line else "web: bye\n"):
                return False
            continue
        if kind == "keys":
            qmp(sock, "keys", *step[1])
        elif kind == "esc":
            qmp(sock, "keys", "esc")
        else:
            qmp(sock, "move", str(extra[0]), str(extra[1]))
            qmp(sock, "click", )
        if not wait(lines, (line + "\n") if line else "web: bye\n"):
            return False
    return True


REQUESTS = [b"GET %s HTTP/1.1\r\nHost: www.web.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n" % p for p in
            [b"/index.doc", b"/about.doc", b"/sub/page.doc", b"/missing.doc", b"/slow.doc", b"/plain.txt",
             b"/redirect", b"/sub/page.doc", b"/html/index.html", b"/html/sub/two.html",
             b"/html/sub/x.png",   # wave 14: the tag soup's img (404: its alt label stays)
             b"/html/bare",
             b"/about.doc", b"/to-https", b"/gz.doc", b"/pics.html", b"/img/bands.png", b"/img/sea.jpg",
             b"/img/inter.png", b"/img/tiles.gif", b"/img/broken.png", b"/styled.html", b"/styled2.html",
             b"/styled3.html", b"/s3.css", b"/script.html", b"/index.doc",
             b"/ext.html", b"/js/ext-a.js", b"/js/ext-b.js"]]   # wave 38: the scripts in order, after the page


def net_request(method, path, cookie, body=b""):
    """Wave 38: a request with the cookies of /net (none: no Cookie header) and, for a POST, its body."""
    head = b"%s %s HTTP/1.1\r\nHost: www.web.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n" % (method, path)
    if method == b"POST":
        head += b"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n" % len(body)
    if cookie:
        head += b"Cookie: %s\r\n" % cookie
    return head + b"\r\n" + body


NET_COOKIE = b"seen=yes; secret=s3; js=1"   # the HttpOnly one is sent, though scripts never see it
REQUESTS += [net_request(b"GET", b"/net/page.html", b""), net_request(b"GET", b"/net/data.json", NET_COOKIE),
             net_request(b"GET", b"/net/note.txt", NET_COOKIE), net_request(b"POST", b"/net/post.json", NET_COOKIE, b"n=1"),
             net_request(b"GET", b"/net/go.html", NET_COOKIE), net_request(b"GET", b"/about.doc", b""),
             net_request(b"GET", b"/net/async.html", NET_COOKIE), net_request(b"GET", b"/net/shelf.json", NET_COOKIE),
             net_request(b"GET", b"/controls.html", b"")]
REQUESTS += [net_request(b"GET", p, b"") for p in (b"/css37/values.html", b"/css37/selectors.html", b"/css37/props.html", b"/css37/atrules.html",
                                                  b"/css37/never-fetched.css",   # wave 47: its @import is now fetched (404)
                                                  b"/imp/page.html", b"/imp/two.css", b"/imp/one.css", b"/imp/deep/three.css",
                                                  b"/kin.html", b"/over.html")]   # wave 47
TLS_REQUESTS = {
    8443: [b"GET %s HTTP/1.1\r\nHost: rsa.https.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n" % p for p in (b"/index.doc", b"/to-http", b"/index.doc", b"/pics.doc", b"/sea.jpg", b"/sheet.html", b"/ok.css", b"/mixed.html", b"/netx.html")],
    8444: [b"GET /page.html HTTP/1.1\r\nHost: ec.https.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n"],
    8445: [],
    8446: [],
}


def main():
    log_path = "build/web.log"
    disk = "build/web-disk.img"
    qemulock.hold()
    ders, chains = tlsrig.make_certs()
    disk_image(disk, [STORE_DOC, ANCHOR_TAG + ders["rroot"], ANCHOR_TAG + ders["eroot"]])
    for name in list("abcdefghijklmnopqrstuvwxyz") + ["back", "ctl", "ext", "mixed", "net", "netx", "go", "c37v", "c37s", "c37p", "c37a", "async", "imp", "kin", "over"]:
        if os.path.exists("build/web-%s.ppm" % name):
            os.remove("build/web-%s.ppm" % name)
    try:
        server = Server()
        tls = {port: tlsrig.TlsServer(port, *chains[name], {path: tls_page(*page) for path, page in TLS_PAGES[port].items()})
               for port, name in ((8443, "rsa"), (8444, "ec"), (8445, "old"), (8446, "untrusted"))}
        refused, refused_port = qemulock.closed_port()   # bound, not listening: connections refused
    except OSError as e:
        print("FAIL web: can't listen (%s)" % e)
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
                                     stop, counts, dns, False,
                                     {**{p: t.host_port for p, t in tls.items()}, PORT: server.port, REFUSED: refused_port}))
    relayer.start()
    sock = "build/web.qmp"
    cmd = ["timeout", "900", "qemu-system-x86_64", "-cpu", "max", "-smp", os.environ.get("SMP", "1"), "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none", "-vga", "std",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4", "-qmp", "unix:%s,server=on,wait=off" % sock,
           "-drive", "file=%s,format=raw,if=none,id=d0" % disk, "-device", "virtio-blk-pci,drive=d0,disable-modern=on"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/web.elf"]
    log = open(log_path, "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            pass_fds=qemulock.pass_fds())
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace")
            lines.append(line)
            log.write(line)
            log.flush()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    ok = True
    try:
        ok = drive(lines, sock)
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
        refused.close()
        for t in tls.values():
            t.close()
        log.close()
    if not ok:
        sys.stdout.writelines(lines[-15:])
    text = "".join(lines).replace("\r", "")
    b = None
    for step, _, _, b in run_model():
        if step[0] == "dump":
            path = "build/web-%s.ppm" % step[1]
            if not os.path.exists(path):
                print("FAIL web: no dump %s" % path)
                ok = False
            elif not model.compare(path, b.picture()):
                ok = False
    checks = [
        ("web: the store on /disk has 3 objects" in text, "the store on the disk was read"),
        # roots ships 146; the browser keeps those x509's strict parse_certificate reads (135) and
        # the 2 test roots. Once browse/web's `anchors` reads with x509::parse_anchor (as trust's
        # Trust::new does), this is "148 trust anchors (146 built in)".
        ("web: 148 trust anchors (146 built in)" in text, "the 146 built-in anchors and the 2 test roots"),
        ("web: stopped %s/slow.doc" % SITE in text, "the slow page was stopped with Esc"),
        ("web: bye" in text, "web: bye"),
        ("web: console: error: script refused: http://www.web.test:8092/js/ext-a.js (not allowed on this page)" in text,
         "wave 38: the https page's http script was refused and logged"),
        ("web: console: error: fetch refused: http://other.web.test:8092/net/data.json (cross-origin request refused)" in text,
         "wave 38: the cross-origin fetch was refused and logged"),
        ("web: console: error: fetch refused: http://www.web.test:8092/net/data.json (cross-origin request refused)" in text,
         "wave 38: the https page's fetch of the http site was refused and logged"),
        ("web: title Fetched data" in text, "wave 38: document.title set by the script is the page's title"),
        ("web: script go %s/about.doc" % SITE in text, "wave 38: location.href = went to the about page"),
        ("process 1 (build/web.elf) exited with status 0" in text, "the program exited with status 0"),
        (server.requests == REQUESTS, "the server's requests, in order: %d" % len(REQUESTS)),
        (all(q[3] and q[1] == 1 and q[2] == 1 for q in dns.queries), "every DNS query was one A query"),
        ({q[0] for q in dns.queries} == {"www.web.test", "nowhere.web.test", "secure.web.test"} | set(TLS_NAMES),
         "DNS asked for the test names"),
        (all(tls[p].requests == TLS_REQUESTS[p] for p in tls), "each TLS server's decrypted requests"),
        (all(tls[p].failures for p in (8445, 8446)) and len(tls[8443].failures) == 1,
         "a failed handshake each for the wrong name, the expired leaf and the untrusted chain"),
    ]
    for good, what in checks:
        print(("  ok: " if good else "FAIL web: ") + what)
        ok = ok and good
    if server.requests != REQUESTS:
        print("  the server got: %r" % server.requests)
    for p in sorted(tls):
        print("  tls %d: %d requests, %d failed handshakes" % (p, len(tls[p].requests), len(tls[p].failures)))
    print("  times: " + "; ".join(l.strip()[5:] for l in lines if l.startswith("web: took") or l.startswith("web: got") or l.startswith("web: failed")))
    print("  loads: %s" % "; ".join("%s -> %s" % (t.decode(), u.decode()) for t, u in b.loads))
    print(("PASS web" if ok else "FAIL web (log: %s)" % log_path))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
