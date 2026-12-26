#!/usr/bin/env python3
"""A reference HTML tree builder, written from the HTML standard's tree construction section
(13.2.6) for cross-checking dom's (specs/Build.antt, src/build.rt). It is written in the
standard's own style (objects, an insertion-mode method per mode, the algorithms by name), over
the tokens html's tokenizer gives (html/model/reftok.py, here with the self-closing flag kept).

The choices it shares with dom's builder (README "The tree builder"):
- scripting is off for parsing (html's tokenizer reads `noscript` as markup): `noscript` in
  head is the "in head noscript" mode, in body an ordinary element;
- text comes as runs (html's tokenizer gives one Text token for each run of characters); a run
  is split where the standard treats white space apart (the leading white space);
- the content of `style`, `script`, `iframe`, `noembed`, `noframes`, `xmp`, `title`, `textarea`
  is the one token html's tokenizer gives right after the start tag (a Comment for the first
  five, text for the others): it becomes the element's text (empty: nothing);
- the DOCTYPE is no node (its name and identifiers set the quirks flag only);
- a `template`'s contents are its children (no separate fragment);
- in foreign content a comment `[CDATA[x]]` (html's bogus comment for `<![CDATA[x]]>`) is text x;
- the select insertion modes are the classic ones (before customizable select).

Output: html5lib's tree format without the DOCTYPE line: `| ` then two spaces per depth, an
element `<tag>` (`<svg tag>`, `<math tag>` in foreign namespaces), attributes `name="value"`
sorted one level deeper, text `"..."`, comments `<!-- ... -->`.
"""
import os, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "html", "model"))
import reftok  # noqa: E402

WS = b"\t\n\x0c\r "
HTML, SVG, MATH = 0, 1, 2


class Tok(reftok.Tok):
    """reftok's tokenizer with each start tag's self-closing flag: ("S", name, attrs, sc)."""

    def tag(self, i, end):
        d, n = self.d, self.n
        j = i
        name = bytearray()
        attrs = []
        names = set()
        sc = False

        def eof():
            self.flush()
            return n

        while j < n and d[j] not in WS and d[j] not in b"/>":
            name += reftok.nul(reftok.low(d[j:j + 1]))
            j += 1
        while True:
            while j < n and d[j] in WS:
                j += 1
            if j >= n:
                return eof()
            if d[j] == 47:
                if j + 1 >= n:
                    return eof()
                if d[j + 1] == 62:
                    j += 2
                    sc = True
                    break
                j += 1
                continue
            if d[j] == 62:
                j += 1
                break
            an = bytearray(reftok.nul(reftok.low(d[j:j + 1])))
            j += 1
            while j < n and d[j] not in WS and d[j] not in b"/>=":
                an += reftok.nul(reftok.low(d[j:j + 1]))
                j += 1
            while j < n and d[j] in WS:
                j += 1
            val = b""
            if j < n and d[j] == 61:
                j += 1
                while j < n and d[j] in WS:
                    j += 1
                if j >= n:
                    return eof()
                q = d[j]
                if q in b"\"'":
                    e = d.find(bytes([q]), j + 1)
                    if e < 0:
                        return eof()
                    val = d[j + 1:e]
                    j = e + 1
                elif q == 62:
                    val = b""
                else:
                    e = j
                    while e < n and d[e] not in WS and d[e] != 62:
                        e += 1
                    val = d[j:e]
                    j = e
            if bytes(an) not in names:
                names.add(bytes(an))
                attrs.append((bytes(an), reftok.decode(reftok.nul(val), True)))
            if j >= n:
                return eof()
        self.flush()
        name = bytes(name)
        if end:
            self.toks.append(("E", name))
            return j
        self.toks.append(("S", name, attrs, sc))
        if name in reftok.RCDATA or name in reftok.RAWTEXT:
            return self.raw(j, name)
        if name == b"script":
            return self.script(j)
        if name == b"plaintext":
            body = reftok.nul(d[j:])
            if body:
                self.toks.append(("T", body))
            return n
        return j


def tokenize(data):
    return Tok(data).run()


# ---- Name sets (the standard's lists)

def S(*ws):
    return frozenset(w.encode() for w in ws)

SPECIAL = S("address", "applet", "area", "article", "aside", "base", "basefont", "bgsound",
            "blockquote", "body", "br", "button", "caption", "center", "col", "colgroup", "dd",
            "details", "dir", "div", "dl", "dt", "embed", "fieldset", "figcaption", "figure",
            "footer", "form", "frame", "frameset", "h1", "h2", "h3", "h4", "h5", "h6", "head",
            "header", "hgroup", "hr", "html", "iframe", "img", "input", "keygen", "li", "link",
            "listing", "main", "marquee", "menu", "meta", "nav", "noembed", "noframes",
            "noscript", "object", "ol", "p", "param", "plaintext", "pre", "script", "search",
            "section", "select", "source", "style", "summary", "table", "tbody", "td",
            "template", "textarea", "tfoot", "th", "thead", "title", "tr", "track", "ul", "wbr",
            "xmp")
SPECIAL_MATH = S("mi", "mo", "mn", "ms", "mtext", "annotation-xml")
SPECIAL_SVG = S("foreignobject", "desc", "title")
FORMATTING = S("a", "b", "big", "code", "em", "font", "i", "nobr", "s", "small", "strike",
               "strong", "tt", "u")
HEADINGS = S("h1", "h2", "h3", "h4", "h5", "h6")
IMPLIED = S("dd", "dt", "li", "optgroup", "option", "p", "rb", "rp", "rt", "rtc")
IMPLIED_ALL = IMPLIED | S("caption", "colgroup", "tbody", "td", "tfoot", "th", "thead", "tr")
SCOPE = S("applet", "caption", "html", "table", "td", "th", "marquee", "object", "template")
BLOCKS = S("address", "article", "aside", "blockquote", "center", "details", "dialog", "dir",
           "div", "dl", "fieldset", "figcaption", "figure", "footer", "header", "hgroup", "main",
           "menu", "nav", "ol", "p", "search", "section", "summary", "ul")
END_BLOCKS = S("address", "article", "aside", "blockquote", "button", "center", "details",
               "dialog", "dir", "div", "dl", "fieldset", "figcaption", "figure", "footer",
               "header", "hgroup", "listing", "main", "menu", "nav", "ol", "pre", "search",
               "section", "summary", "ul")
HEAD_START = S("base", "basefont", "bgsound", "link", "meta", "noframes", "script", "style",
               "template", "title")
BREAKOUT = S("b", "big", "blockquote", "body", "br", "center", "code", "dd", "div", "dl", "dt",
             "em", "embed", "h1", "h2", "h3", "h4", "h5", "h6", "head", "hr", "i", "img", "li",
             "listing", "menu", "meta", "nobr", "ol", "p", "pre", "ruby", "s", "small", "span",
             "strong", "strike", "sub", "sup", "table", "tt", "u", "ul", "var")
TABLE_ISH = S("table", "tbody", "tfoot", "thead", "tr")
CELL_OR_ROW_ETC = S("caption", "col", "colgroup", "tbody", "td", "tfoot", "th", "thead", "tr")

SVG_TAGS = {k.lower().encode(): k.encode() for k in (
    "altGlyph", "altGlyphDef", "altGlyphItem", "animateColor", "animateMotion", "animateTransform",
    "clipPath", "feBlend", "feColorMatrix", "feComponentTransfer", "feComposite",
    "feConvolveMatrix", "feDiffuseLighting", "feDisplacementMap", "feDistantLight",
    "feDropShadow", "feFlood", "feFuncA", "feFuncB", "feFuncG", "feFuncR", "feGaussianBlur",
    "feImage", "feMerge", "feMergeNode", "feMorphology", "feOffset", "fePointLight",
    "feSpecularLighting", "feSpotLight", "feTile", "feTurbulence", "foreignObject", "glyphRef",
    "linearGradient", "radialGradient", "textPath")}
SVG_ATTRS = {k.lower().encode(): k.encode() for k in (
    "attributeName", "attributeType", "baseFrequency", "baseProfile", "calcMode",
    "clipPathUnits", "diffuseConstant", "edgeMode", "filterUnits", "glyphRef",
    "gradientTransform", "gradientUnits", "kernelMatrix", "kernelUnitLength", "keyPoints",
    "keySplines", "keyTimes", "lengthAdjust", "limitingConeAngle", "markerHeight",
    "markerUnits", "markerWidth", "maskContentUnits", "maskUnits", "numOctaves", "pathLength",
    "patternContentUnits", "patternTransform", "patternUnits", "pointsAtX", "pointsAtY",
    "pointsAtZ", "preserveAlpha", "preserveAspectRatio", "primitiveUnits", "refX", "refY",
    "repeatCount", "repeatDur", "requiredExtensions", "requiredFeatures", "specularConstant",
    "specularExponent", "spreadMethod", "startOffset", "stdDeviation", "stitchTiles",
    "surfaceScale", "systemLanguage", "tableValues", "targetX", "targetY", "textLength",
    "viewBox", "viewTarget", "xChannelSelector", "yChannelSelector", "zoomAndPan")}

QUIRKS_PREFIXES = [p.lower().encode() for p in (
    "+//Silmaril//dtd html Pro v0r11 19970101//", "-//AS//DTD HTML 3.0 asWedit + extensions//",
    "-//AdvaSoft Ltd//DTD HTML 3.0 asWedit + extensions//", "-//IETF//DTD HTML 2.0 Level 1//",
    "-//IETF//DTD HTML 2.0 Level 2//", "-//IETF//DTD HTML 2.0 Strict Level 1//",
    "-//IETF//DTD HTML 2.0 Strict Level 2//", "-//IETF//DTD HTML 2.0 Strict//",
    "-//IETF//DTD HTML 2.0//", "-//IETF//DTD HTML 2.1E//", "-//IETF//DTD HTML 3.0//",
    "-//IETF//DTD HTML 3.2 Final//", "-//IETF//DTD HTML 3.2//", "-//IETF//DTD HTML 3//",
    "-//IETF//DTD HTML Level 0//", "-//IETF//DTD HTML Level 1//", "-//IETF//DTD HTML Level 2//",
    "-//IETF//DTD HTML Level 3//", "-//IETF//DTD HTML Strict Level 0//",
    "-//IETF//DTD HTML Strict Level 1//", "-//IETF//DTD HTML Strict Level 2//",
    "-//IETF//DTD HTML Strict Level 3//", "-//IETF//DTD HTML Strict//", "-//IETF//DTD HTML//",
    "-//Metrius//DTD Metrius Presentational//",
    "-//Microsoft//DTD Internet Explorer 2.0 HTML Strict//",
    "-//Microsoft//DTD Internet Explorer 2.0 HTML//",
    "-//Microsoft//DTD Internet Explorer 2.0 Tables//",
    "-//Microsoft//DTD Internet Explorer 3.0 HTML Strict//",
    "-//Microsoft//DTD Internet Explorer 3.0 HTML//",
    "-//Microsoft//DTD Internet Explorer 3.0 Tables//", "-//Netscape Comm. Corp.//DTD HTML//",
    "-//Netscape Comm. Corp.//DTD Strict HTML//", "-//O'Reilly and Associates//DTD HTML 2.0//",
    "-//O'Reilly and Associates//DTD HTML Extended 1.0//",
    "-//O'Reilly and Associates//DTD HTML Extended Relaxed 1.0//",
    "-//SQ//DTD HTML 2.0 HoTMetaL + extensions//",
    "-//SoftQuad Software//DTD HoTMetaL PRO 6.0::19990601::extensions to HTML 4.0//",
    "-//SoftQuad//DTD HoTMetaL PRO 4.0::19971010::extensions to HTML 4.0//",
    "-//Spyglass//DTD HTML 2.0 Extended//", "-//Sun Microsystems Corp.//DTD HotJava HTML//",
    "-//Sun Microsystems Corp.//DTD HotJava Strict HTML//", "-//W3C//DTD HTML 3 1995-03-24//",
    "-//W3C//DTD HTML 3.2 Draft//", "-//W3C//DTD HTML 3.2 Final//", "-//W3C//DTD HTML 3.2//",
    "-//W3C//DTD HTML 3.2S Draft//", "-//W3C//DTD HTML 4.0 Frameset//",
    "-//W3C//DTD HTML 4.0 Transitional//", "-//W3C//DTD HTML Experimental 19960712//",
    "-//W3C//DTD HTML Experimental 970421//", "-//W3C//DTD W3 HTML//",
    "-//W3O//DTD W3 HTML 3.0//", "-//WebTechs//DTD Mozilla HTML 2.0//",
    "-//WebTechs//DTD Mozilla HTML//")]
QUIRKS_PUBLIC = [b"-//w3o//dtd w3 html strict 3.0//en//", b"-/w3c/dtd html 4.0 transitional/en", b"html"]
QUIRKS_SYSTEM = b"http://www.ibm.com/data/dtd/v11/ibmxhtml1-transitional.dtd"
HTML401 = (b"-//w3c//dtd html 4.01 frameset//", b"-//w3c//dtd html 4.01 transitional//")
XHTML10 = (b"-//w3c//dtd xhtml 1.0 frameset//", b"-//w3c//dtd xhtml 1.0 transitional//")


def low(b):
    return bytes(c + 32 if 65 <= c <= 90 else c for c in b)


def doctype_parts(content):
    """(name, public id or None, system id or None, force quirks) of a DOCTYPE token's content
    ("DOCTYPE html PUBLIC ..."), after the standard's DOCTYPE states: html's tokenizer ends the
    token at its first '>', so an identifier without its closing quote means a '>' inside it."""
    d = content[7:]
    i, n = 0, len(d)

    def skip(i):
        while i < n and d[i] in WS:
            i += 1
        return i

    def quoted(i):
        """(identifier or None, position, ok)."""
        if i >= n or d[i] not in b"\"'":
            return None, i, False
        e = d.find(bytes([d[i]]), i + 1)
        if e < 0:
            return d[i + 1:], n, False
        return d[i + 1:e], e + 1, True

    i = skip(i)
    if i >= n:
        return None, None, None, True
    j = i
    while j < n and d[j] not in WS:
        j += 1
    name = low(d[i:j])
    i = skip(j)
    if i >= n:
        return name, None, None, False
    word = low(d[i:i + 6])
    i = skip(i + 6)
    if word == b"public":
        pub, i, ok = quoted(i)
        if not ok:
            return name, pub, None, True
        i = skip(i)
        if i >= n:
            return name, pub, None, False
        sysid, i, ok = quoted(i)
        return name, pub, sysid, not ok
    if word == b"system":
        sysid, i, ok = quoted(i)
        return name, None, sysid, not ok
    return name, None, None, True


def quirks_of(content):
    """0 no-quirks, 1 quirks, 2 limited-quirks."""
    name, pub, sysid, force = doctype_parts(content)
    p = low(pub) if pub is not None else None
    s = low(sysid) if sysid is not None else None
    if force or name != b"html":
        return 1
    if p is not None and (p in QUIRKS_PUBLIC or any(p.startswith(x) for x in QUIRKS_PREFIXES)):
        return 1
    if s == QUIRKS_SYSTEM:
        return 1
    if p is not None and s is None and any(p.startswith(x) for x in HTML401):
        return 1
    if p is not None and any(p.startswith(x) for x in XHTML10):
        return 2
    if p is not None and s is not None and any(p.startswith(x) for x in HTML401):
        return 2
    return 0


# ---- Nodes

class Node:
    def __init__(self, kind, name=b"", ns=HTML, attrs=None, data=b""):
        self.kind = kind            # "doc", "el", "text", "comment"
        self.name = name
        self.ns = ns
        self.attrs = list(attrs or [])
        self.data = data
        self.kids = []
        self.parent = None

    def append(self, c):
        self.insert(len(self.kids), c)

    def insert(self, i, c):
        if c.parent is not None:
            c.parent.kids.remove(c)
        self.kids.insert(i, c)
        c.parent = self

    def attr(self, k):
        for a, v in self.attrs:
            if a == k:
                return v
        return None


MARKER = None


class Builder:
    def __init__(self):
        self.doc = Node("doc")
        self.stack = []
        self.afe = []
        self.mode = "initial"
        self.orig = None
        self.tmodes = []
        self.head = None
        self.form = None
        self.fs_ok = True
        self.quirks = 0
        self.foster = False
        self.skip_lf = False
        self.ctx = None        # the context element of a fragment (a Node not in the tree)

    # -- names and predicates
    def cur(self):
        return self.stack[-1] if self.stack else None

    def adjusted(self):
        if self.ctx is not None and len(self.stack) == 1:
            return self.ctx
        return self.cur()

    @staticmethod
    def is_html(n, names):
        return n.ns == HTML and n.name in names

    @staticmethod
    def special(n):
        if n.ns == HTML:
            return n.name in SPECIAL
        if n.ns == MATH:
            return n.name in SPECIAL_MATH
        return n.name in SPECIAL_SVG

    @staticmethod
    def mathml_text_ip(n):
        return n.ns == MATH and n.name in S("mi", "mo", "mn", "ms", "mtext")

    @staticmethod
    def html_ip(n):
        if n.ns == MATH and n.name == b"annotation-xml":
            e = n.attr(b"encoding")
            return e is not None and low(e) in (b"text/html", b"application/xhtml+xml")
        return n.ns == SVG and n.name in (b"foreignObject", b"desc", b"title")

    def in_scope(self, names, kind="default"):
        for n in reversed(self.stack):
            if n.ns == HTML and n.name in names:
                return True
            if kind == "table":
                if n.ns == HTML and n.name in (b"html", b"table", b"template"):
                    return False
                continue
            if kind == "select":
                if not (n.ns == HTML and n.name in (b"optgroup", b"option")):
                    return False
                continue
            if n.ns == HTML and n.name in SCOPE:
                return False
            if n.ns == MATH and n.name in S("mi", "mo", "mn", "ms", "mtext", "annotation-xml"):
                return False
            if n.ns == SVG and n.name in (b"foreignObject", b"desc", b"title"):
                return False
            if kind == "list" and n.ns == HTML and n.name in (b"ol", b"ul"):
                return False
            if kind == "button" and n.ns == HTML and n.name == b"button":
                return False
        return False

    def pop_until(self, names):
        while self.stack:
            n = self.stack.pop()
            if n.ns == HTML and n.name in names:
                return

    def gen_implied(self, except_=None, thorough=False):
        names = IMPLIED_ALL if thorough else IMPLIED
        while self.stack and self.cur().ns == HTML and self.cur().name in names and self.cur().name != except_:
            self.stack.pop()

    def close_p(self):
        self.gen_implied(b"p")
        self.pop_until({b"p"})

    def clear_to(self, names):
        while self.stack and not (self.cur().ns == HTML and self.cur().name in names):
            self.stack.pop()

    def template_on_stack(self):
        return any(n.ns == HTML and n.name == b"template" for n in self.stack)

    # -- insertion
    def place(self, target=None):
        t = target if target is not None else self.cur()
        if self.foster and t.ns == HTML and t.name in TABLE_ISH:
            lt = lb = None
            for i in range(len(self.stack) - 1, -1, -1):
                n = self.stack[i]
                if n.ns == HTML and n.name == b"template" and lt is None:
                    lt = i
                if n.ns == HTML and n.name == b"table" and lb is None:
                    lb = i
            if lt is not None and (lb is None or lt > lb):
                return self.stack[lt], None
            if lb is None:
                return self.stack[0], None
            table = self.stack[lb]
            if table.parent is not None:
                return table.parent, table.parent.kids.index(table)
            return self.stack[lb - 1], None
        return t, None

    def put(self, node, where):
        p, i = where
        if i is None:
            p.append(node)
        else:
            p.insert(i, node)

    def insert_text(self, data, where=None):
        if not data:
            return
        p, i = where if where is not None else self.place()
        if p.kind == "doc":
            return
        k = len(p.kids) if i is None else i
        if k > 0 and p.kids[k - 1].kind == "text":
            p.kids[k - 1].data += data
        else:
            self.put(Node("text", data=data), (p, i))

    def insert_comment(self, data, where=None):
        p, i = where if where is not None else self.place()
        self.put(Node("comment", data=data), (p, i))

    def create(self, name, attrs, ns=HTML):
        return Node("el", name, ns, attrs)

    def insert_el(self, name, attrs, ns=HTML, push=True):
        e = self.create(name, attrs, ns)
        self.put(e, self.place())
        if push:
            self.stack.append(e)
        return e

    def insert_foreign(self, name, attrs, ns, sc):
        if ns == SVG:
            name = SVG_TAGS.get(name, name)
            attrs = [(SVG_ATTRS.get(k, k), v) for k, v in attrs]
        elif ns == MATH:
            attrs = [(b"definitionURL" if k == b"definitionurl" else k, v) for k, v in attrs]
        e = self.insert_el(name, attrs, ns)
        if sc:
            self.stack.pop()
        return e

    # -- active formatting elements
    def push_afe(self, e):
        same = []
        for i in range(len(self.afe) - 1, -1, -1):
            x = self.afe[i]
            if x is MARKER:
                break
            if x.name == e.name and x.ns == e.ns and sorted(x.attrs) == sorted(e.attrs):
                same.append(i)
        if len(same) >= 3:
            del self.afe[same[-1]]
        self.afe.append(e)

    def reconstruct(self):
        if not self.afe:
            return
        last = self.afe[-1]
        if last is MARKER or last in self.stack:
            return
        i = len(self.afe) - 1
        while i > 0:
            x = self.afe[i - 1]
            if x is MARKER or x in self.stack:
                break
            i -= 1
        while i < len(self.afe):
            x = self.afe[i]
            e = self.insert_el(x.name, x.attrs, x.ns)
            self.afe[i] = e
            i += 1

    def clear_afe(self):
        while self.afe:
            x = self.afe.pop()
            if x is MARKER:
                return

    def adoption(self, subject):
        """True: act as "any other end tag"."""
        c = self.cur()
        if c is not None and c.ns == HTML and c.name == subject and c not in self.afe:
            self.stack.pop()
            return False
        for _ in range(8):
            fe = None
            for x in reversed(self.afe):
                if x is MARKER:
                    break
                if x.name == subject:
                    fe = x
                    break
            if fe is None:
                return True
            if fe not in self.stack:
                self.afe.remove(fe)
                return False
            if not self.in_scope_el(fe):
                return False
            fi = self.stack.index(fe)
            fb = None
            for n in self.stack[fi + 1:]:
                if self.special(n):
                    fb = n
                    break
            if fb is None:
                while self.stack.pop() is not fe:
                    pass
                self.afe.remove(fe)
                return False
            ca = self.stack[fi - 1]
            bookmark = self.afe.index(fe)
            node = last = fb
            ni = self.stack.index(fb)
            inner = 0
            while True:
                inner += 1
                ni -= 1
                node = self.stack[ni]
                if node is fe:
                    break
                if inner > 3 and node in self.afe:
                    k = self.afe.index(node)
                    del self.afe[k]
                    if k < bookmark:
                        bookmark -= 1
                if node not in self.afe:
                    del self.stack[ni]
                    continue
                e = self.create(node.name, node.attrs, node.ns)
                self.afe[self.afe.index(node)] = e
                self.stack[ni] = e
                node = e
                if last is fb:
                    bookmark = self.afe.index(e) + 1
                node.append(last)
                last = node
            self.put(last, self.place(ca))
            e = self.create(fe.name, fe.attrs, fe.ns)
            for k in list(fb.kids):
                e.append(k)
            fb.append(e)
            k = self.afe.index(fe)
            del self.afe[k]
            if k < bookmark:
                bookmark -= 1
            self.afe.insert(bookmark, e)
            self.stack.remove(fe)
            self.stack.insert(self.stack.index(fb) + 1, e)
        return False

    def in_scope_el(self, el):
        for n in reversed(self.stack):
            if n is el:
                return True
            if (n.ns == HTML and n.name in SCOPE) or \
               (n.ns == MATH and n.name in S("mi", "mo", "mn", "ms", "mtext", "annotation-xml")) or \
               (n.ns == SVG and n.name in (b"foreignObject", b"desc", b"title")):
                return False
        return False

    def reset_mode(self):
        last = False
        for i in range(len(self.stack) - 1, -1, -1):
            n = self.stack[i]
            if i == 0:
                last = True
                if self.ctx is not None:
                    n = self.ctx
            nm = n.name if n.ns == HTML else None
            if nm == b"select":
                if not last:
                    for j in range(i - 1, 0, -1):
                        a = self.stack[j]
                        if a.ns == HTML and a.name == b"template":
                            break
                        if a.ns == HTML and a.name == b"table":
                            self.mode = "in select in table"
                            return
                self.mode = "in select"
                return
            if nm in (b"td", b"th") and not last:
                self.mode = "in cell"; return
            if nm == b"tr":
                self.mode = "in row"; return
            if nm in (b"tbody", b"thead", b"tfoot"):
                self.mode = "in table body"; return
            if nm == b"caption":
                self.mode = "in caption"; return
            if nm == b"colgroup":
                self.mode = "in column group"; return
            if nm == b"table":
                self.mode = "in table"; return
            if nm == b"template":
                self.mode = self.tmodes[-1] if self.tmodes else "in template"; return
            if nm == b"head" and not last:
                self.mode = "in head"; return
            if nm == b"body":
                self.mode = "in body"; return
            if nm == b"frameset":
                self.mode = "in frameset"; return
            if nm == b"html":
                self.mode = "before head" if self.head is None else "after head"; return
            if last:
                self.mode = "in body"; return
        self.mode = "in body"

    # -- the dispatcher
    def token(self, t):
        if t[0] == "T" and self.skip_lf:
            self.skip_lf = False
            if t[1].startswith(b"\n"):
                t = ("T", t[1][1:])
                if not t[1]:
                    return
        elif t[0] != "T":
            self.skip_lf = False
        while t is not None:
            if self.foreign_now(t):
                t = self.foreign(t)
            else:
                t = getattr(self, "m_" + self.mode.replace(" ", "_"))(t)

    def foreign_now(self, t):
        if not self.stack or t[0] == "EOF":
            return False
        a = self.adjusted()
        if a.ns == HTML:
            return False
        if self.mathml_text_ip(a):
            if t[0] == "S" and t[1] not in (b"mglyph", b"malignmark"):
                return False
            if t[0] == "T":
                return False
        if a.ns == MATH and a.name == b"annotation-xml" and t[0] == "S" and t[1] == b"svg":
            return False
        if self.html_ip(a) and t[0] in ("S", "T"):
            return False
        return True

    def foreign(self, t):
        k = t[0]
        if k == "T":
            data = t[1].replace(b"\0", "\ufffd".encode())
            self.insert_text(data)
            if data.strip(WS):
                self.fs_ok = False
            return None
        if k == "C":
            c = self.cur()
            if c.name in (b"style", b"script"):
                self.insert_text(t[1])
                return None
            d = t[1]
            if d.startswith(b"[CDATA["):
                body = d[7:]
                if body.endswith(b"]]"):
                    body = body[:-2]
                self.insert_text(body)
                return None
            self.insert_comment(d)
            return None
        if k == "D":
            return None
        if k == "S":
            name, attrs, sc = t[1], t[2], t[3]
            if name in BREAKOUT or (name == b"font" and any(a in (b"color", b"face", b"size") for a, _ in attrs)):
                while not (self.cur().ns == HTML or self.mathml_text_ip(self.cur()) or self.html_ip(self.cur())):
                    self.stack.pop()
                return self.dispatch_mode(t)
            self.insert_foreign(name, attrs, self.adjusted().ns, sc)
            return None
        # end tag
        name = t[1]
        if name in (b"br", b"p"):
            while not (self.cur().ns == HTML or self.mathml_text_ip(self.cur()) or self.html_ip(self.cur())):
                self.stack.pop()
            return self.dispatch_mode(t)
        i = len(self.stack) - 1
        while True:
            n = self.stack[i]
            if i == 0:
                return None
            if low(n.name) == name:
                del self.stack[i:]
                return None
            i -= 1
            if self.stack[i].ns == HTML:
                return self.dispatch_mode(t)

    def dispatch_mode(self, t):
        return getattr(self, "m_" + self.mode.replace(" ", "_"))(t)

    @staticmethod
    def split_ws(data):
        i = 0
        while i < len(data) and data[i] in WS:
            i += 1
        return data[:i], data[i:]

    # -- insertion modes; each returns the token to reprocess (None: done)
    def m_initial(self, t):
        k = t[0]
        if k == "T":
            ws, rest = self.split_ws(t[1])
            if not rest:
                return None
            t = ("T", rest)
        elif k == "C":
            self.doc.append(Node("comment", data=t[1]))
            return None
        elif k == "D":
            self.quirks = quirks_of(t[1])
            self.mode = "before html"
            return None
        self.quirks = 1
        self.mode = "before html"
        return t

    def m_before_html(self, t):
        k = t[0]
        if k == "D":
            return None
        if k == "C":
            self.doc.append(Node("comment", data=t[1]))
            return None
        if k == "T":
            ws, rest = self.split_ws(t[1])
            if not rest:
                return None
            t = ("T", rest)
        elif k == "S" and t[1] == b"html":
            e = self.create(b"html", t[2])
            self.doc.append(e)
            self.stack.append(e)
            self.mode = "before head"
            return None
        elif k == "E" and t[1] not in (b"head", b"body", b"html", b"br"):
            return None
        e = self.create(b"html", [])
        self.doc.append(e)
        self.stack.append(e)
        self.mode = "before head"
        return t

    def m_before_head(self, t):
        k = t[0]
        if k == "T":
            ws, rest = self.split_ws(t[1])
            if not rest:
                return None
            t = ("T", rest)
        elif k == "C":
            self.insert_comment(t[1])
            return None
        elif k == "D":
            return None
        elif k == "S" and t[1] == b"html":
            return self.m_in_body(t)
        elif k == "S" and t[1] == b"head":
            self.head = self.insert_el(b"head", t[2])
            self.mode = "in head"
            return None
        elif k == "E" and t[1] not in (b"head", b"body", b"html", b"br"):
            return None
        self.head = self.insert_el(b"head", [])
        self.mode = "in head"
        return t

    def m_in_head(self, t):
        k = t[0]
        if k == "T":
            ws, rest = self.split_ws(t[1])
            self.insert_text(ws)
            if not rest:
                return None
            t = ("T", rest)
        elif k == "C":
            self.insert_comment(t[1])
            return None
        elif k == "D":
            return None
        elif k == "S":
            n = t[1]
            if n == b"html":
                return self.m_in_body(t)
            if n in (b"base", b"basefont", b"bgsound", b"link", b"meta"):
                self.insert_el(n, t[2])
                self.stack.pop()
                return None
            if n in (b"title", b"noframes", b"style", b"script"):
                self.insert_el(n, t[2])
                self.orig = self.mode
                self.mode = "text"
                return None
            if n == b"noscript":
                self.insert_el(n, t[2])
                self.mode = "in head noscript"
                return None
            if n == b"template":
                self.insert_el(n, t[2])
                self.afe.append(MARKER)
                self.fs_ok = False
                self.mode = "in template"
                self.tmodes.append("in template")
                return None
            if n == b"head":
                return None
        elif k == "E":
            n = t[1]
            if n == b"head":
                self.stack.pop()
                self.mode = "after head"
                return None
            if n == b"template":
                if not self.template_on_stack():
                    return None
                self.gen_implied(thorough=True)
                self.pop_until({b"template"})
                self.clear_afe()
                self.tmodes.pop()
                self.reset_mode()
                return None
            if n not in (b"body", b"html", b"br"):
                return None
        self.stack.pop()
        self.mode = "after head"
        return t

    def m_in_head_noscript(self, t):
        k = t[0]
        if k == "D":
            return None
        if k == "S" and t[1] == b"html":
            return self.m_in_body(t)
        if k == "E" and t[1] == b"noscript":
            self.stack.pop()
            self.mode = "in head"
            return None
        if k == "T":
            ws, rest = self.split_ws(t[1])
            self.insert_text(ws)
            if not rest:
                return None
            t = ("T", rest)
        elif k == "C" or (k == "S" and t[1] in (b"basefont", b"bgsound", b"link", b"meta", b"noframes", b"style")):
            return self.m_in_head(t)
        elif k == "S" and t[1] in (b"head", b"noscript"):
            return None
        elif k == "E" and t[1] != b"br":
            return None
        self.stack.pop()
        self.mode = "in head"
        return t

    def m_after_head(self, t):
        k = t[0]
        if k == "T":
            ws, rest = self.split_ws(t[1])
            self.insert_text(ws)
            if not rest:
                return None
            t = ("T", rest)
        elif k == "C":
            self.insert_comment(t[1])
            return None
        elif k == "D":
            return None
        elif k == "S":
            n = t[1]
            if n == b"html":
                return self.m_in_body(t)
            if n == b"body":
                self.insert_el(n, t[2])
                self.fs_ok = False
                self.mode = "in body"
                return None
            if n == b"frameset":
                self.insert_el(n, t[2])
                self.mode = "in frameset"
                return None
            if n in HEAD_START:
                self.stack.append(self.head)
                r = self.m_in_head(t)
                if self.head in self.stack:
                    self.stack.remove(self.head)
                return r
            if n == b"head":
                return None
        elif k == "E":
            if t[1] == b"template":
                return self.m_in_head(t)
            if t[1] not in (b"body", b"html", b"br"):
                return None
        self.insert_el(b"body", [])
        self.mode = "in body"
        return t

    def any_other_end(self, name):
        for i in range(len(self.stack) - 1, -1, -1):
            n = self.stack[i]
            if n.ns == HTML and n.name == name:
                self.gen_implied(name)
                del self.stack[i:]
                return
            if self.special(n):
                return

    def m_in_body(self, t):
        k = t[0]
        if k == "T":
            data = t[1].replace(b"\0", b"")
            if not data:
                return None
            self.reconstruct()
            self.insert_text(data)
            if data.strip(WS):
                self.fs_ok = False
            return None
        if k == "C":
            self.insert_comment(t[1])
            return None
        if k == "D":
            return None
        if k == "EOF":
            if self.tmodes:
                return self.m_in_template(t)
            return None
        if k == "S":
            return self.body_start(t)
        return self.body_end(t)

    def body_start(self, t):
        n, attrs, sc = t[1], t[2], t[3]
        if n == b"html":
            if self.template_on_stack():
                return None
            top = self.stack[0]
            for a, v in attrs:
                if top.attr(a) is None:
                    top.attrs.append((a, v))
            return None
        if n in HEAD_START:
            return self.m_in_head(t)
        if n == b"body":
            if len(self.stack) < 2 or not self.is_html(self.stack[1], {b"body"}) or self.template_on_stack():
                return None
            self.fs_ok = False
            b = self.stack[1]
            for a, v in attrs:
                if b.attr(a) is None:
                    b.attrs.append((a, v))
            return None
        if n == b"frameset":
            if len(self.stack) < 2 or not self.is_html(self.stack[1], {b"body"}) or not self.fs_ok:
                return None
            b = self.stack[1]
            if b.parent is not None:
                b.parent.kids.remove(b)
                b.parent = None
            del self.stack[1:]
            self.insert_el(n, attrs)
            self.mode = "in frameset"
            return None
        if n in BLOCKS:
            if self.in_scope({b"p"}, "button"):
                self.close_p()
            self.insert_el(n, attrs)
            return None
        if n in HEADINGS:
            if self.in_scope({b"p"}, "button"):
                self.close_p()
            if self.cur().ns == HTML and self.cur().name in HEADINGS:
                self.stack.pop()
            self.insert_el(n, attrs)
            return None
        if n in (b"pre", b"listing"):
            if self.in_scope({b"p"}, "button"):
                self.close_p()
            self.insert_el(n, attrs)
            self.skip_lf = True
            self.fs_ok = False
            return None
        if n == b"form":
            if self.form is not None and not self.template_on_stack():
                return None
            if self.in_scope({b"p"}, "button"):
                self.close_p()
            e = self.insert_el(n, attrs)
            if not self.template_on_stack():
                self.form = e
            return None
        if n in (b"li", b"dd", b"dt"):
            self.fs_ok = False
            names = {b"li"} if n == b"li" else {b"dd", b"dt"}
            for i in range(len(self.stack) - 1, -1, -1):
                x = self.stack[i]
                if x.ns == HTML and x.name in names:
                    self.gen_implied(x.name)
                    self.pop_until({x.name})
                    break
                if self.special(x) and not (x.ns == HTML and x.name in (b"address", b"div", b"p")):
                    break
            if self.in_scope({b"p"}, "button"):
                self.close_p()
            self.insert_el(n, attrs)
            return None
        if n == b"plaintext":
            if self.in_scope({b"p"}, "button"):
                self.close_p()
            self.insert_el(n, attrs)
            return None
        if n == b"button":
            if self.in_scope({b"button"}):
                self.gen_implied()
                self.pop_until({b"button"})
            self.reconstruct()
            self.insert_el(n, attrs)
            self.fs_ok = False
            return None
        if n == b"a":
            for x in reversed(self.afe):
                if x is MARKER:
                    break
                if x.name == b"a":
                    self.adoption(b"a")
                    if x in self.afe:
                        self.afe.remove(x)
                    if x in self.stack:
                        self.stack.remove(x)
                    break
            self.reconstruct()
            self.push_afe(self.insert_el(n, attrs))
            return None
        if n in FORMATTING and n != b"nobr":
            self.reconstruct()
            self.push_afe(self.insert_el(n, attrs))
            return None
        if n == b"nobr":
            self.reconstruct()
            if self.in_scope({b"nobr"}):
                self.adoption(b"nobr")
                self.reconstruct()
            self.push_afe(self.insert_el(n, attrs))
            return None
        if n in (b"applet", b"marquee", b"object"):
            self.reconstruct()
            self.insert_el(n, attrs)
            self.afe.append(MARKER)
            self.fs_ok = False
            return None
        if n == b"table":
            if self.quirks != 1 and self.in_scope({b"p"}, "button"):
                self.close_p()
            self.insert_el(n, attrs)
            self.fs_ok = False
            self.mode = "in table"
            return None
        if n in (b"area", b"br", b"embed", b"img", b"keygen", b"wbr"):
            self.reconstruct()
            self.insert_el(n, attrs)
            self.stack.pop()
            self.fs_ok = False
            return None
        if n == b"input":
            self.reconstruct()
            self.insert_el(n, attrs)
            self.stack.pop()
            ty = dict(attrs).get(b"type")
            if ty is None or low(ty) != b"hidden":
                self.fs_ok = False
            return None
        if n in (b"param", b"source", b"track"):
            self.insert_el(n, attrs)
            self.stack.pop()
            return None
        if n == b"hr":
            if self.in_scope({b"p"}, "button"):
                self.close_p()
            self.insert_el(n, attrs)
            self.stack.pop()
            self.fs_ok = False
            return None
        if n == b"image":
            return ("S", b"img", attrs, sc)
        if n == b"textarea":
            self.insert_el(n, attrs)
            self.skip_lf = True
            self.orig = self.mode
            self.fs_ok = False
            self.mode = "text"
            return None
        if n == b"xmp":
            if self.in_scope({b"p"}, "button"):
                self.close_p()
            self.reconstruct()
            self.fs_ok = False
            self.insert_el(n, attrs)
            self.orig = self.mode
            self.mode = "text"
            return None
        if n == b"iframe":
            self.fs_ok = False
            self.insert_el(n, attrs)
            self.orig = self.mode
            self.mode = "text"
            return None
        if n == b"noembed":
            self.insert_el(n, attrs)
            self.orig = self.mode
            self.mode = "text"
            return None
        if n == b"select":
            self.reconstruct()
            self.insert_el(n, attrs)
            self.fs_ok = False
            if self.mode in ("in table", "in caption", "in table body", "in row", "in cell"):
                self.mode = "in select in table"
            else:
                self.mode = "in select"
            return None
        if n in (b"optgroup", b"option"):
            if self.is_html(self.cur(), {b"option"}):
                self.stack.pop()
            self.reconstruct()
            self.insert_el(n, attrs)
            return None
        if n in (b"rb", b"rtc"):
            if self.in_scope({b"ruby"}):
                self.gen_implied()
            self.insert_el(n, attrs)
            return None
        if n in (b"rp", b"rt"):
            if self.in_scope({b"ruby"}):
                self.gen_implied(b"rtc")
            self.insert_el(n, attrs)
            return None
        if n == b"math":
            self.reconstruct()
            self.insert_foreign(n, attrs, MATH, sc)
            return None
        if n == b"svg":
            self.reconstruct()
            self.insert_foreign(n, attrs, SVG, sc)
            return None
        if n in (b"caption", b"col", b"colgroup", b"frame", b"head", b"tbody", b"td", b"tfoot",
                 b"th", b"thead", b"tr"):
            return None
        self.reconstruct()
        self.insert_el(n, attrs)
        return None

    def body_end(self, t):
        n = t[1]
        if n == b"template":
            return self.m_in_head(t)
        if n == b"body":
            if not self.in_scope({b"body"}):
                return None
            self.mode = "after body"
            return None
        if n == b"html":
            if not self.in_scope({b"body"}):
                return None
            self.mode = "after body"
            return t
        if n in END_BLOCKS:
            if not self.in_scope({n}):
                return None
            self.gen_implied()
            self.pop_until({n})
            return None
        if n == b"form":
            if not self.template_on_stack():
                node = self.form
                self.form = None
                if node is None or not self.in_scope_el(node):
                    return None
                self.gen_implied()
                self.stack.remove(node)
                return None
            if not self.in_scope({b"form"}):
                return None
            self.gen_implied()
            self.pop_until({b"form"})
            return None
        if n == b"p":
            if not self.in_scope({b"p"}, "button"):
                self.insert_el(b"p", [])
            self.close_p()
            return None
        if n == b"li":
            if not self.in_scope({b"li"}, "list"):
                return None
            self.gen_implied(b"li")
            self.pop_until({b"li"})
            return None
        if n in (b"dd", b"dt"):
            if not self.in_scope({n}):
                return None
            self.gen_implied(n)
            self.pop_until({n})
            return None
        if n in HEADINGS:
            if not self.in_scope(HEADINGS):
                return None
            self.gen_implied()
            self.pop_until(HEADINGS)
            return None
        if n in FORMATTING:
            if self.adoption(n):
                self.any_other_end(n)
            return None
        if n in (b"applet", b"marquee", b"object"):
            if not self.in_scope({n}):
                return None
            self.gen_implied()
            self.pop_until({n})
            self.clear_afe()
            return None
        if n == b"br":
            return ("S", b"br", [], False)
        self.any_other_end(n)
        return None

    def m_text(self, t):
        k = t[0]
        if k in ("T", "C"):
            self.insert_text(t[1])
            return None
        if k == "E":
            self.stack.pop()
            self.mode = self.orig
            return None
        self.stack.pop()
        self.mode = self.orig
        return t

    def table_anything(self, t):
        self.foster = True
        r = self.m_in_body(t)
        self.foster = False
        return r

    def m_in_table(self, t):
        k = t[0]
        if k == "T":
            if self.is_html(self.cur(), TABLE_ISH | {b"template"}):
                data = t[1].replace(b"\0", b"")
                if not data:
                    return None
                if data.strip(WS):
                    self.table_anything(("T", data))
                else:
                    self.insert_text(data)
                return None
            return self.table_anything(t)
        if k == "C":
            self.insert_comment(t[1])
            return None
        if k == "D":
            return None
        if k == "EOF":
            return self.m_in_body(t)
        if k == "S":
            n, attrs = t[1], t[2]
            if n == b"caption":
                self.clear_to({b"table", b"template", b"html"})
                self.afe.append(MARKER)
                self.insert_el(n, attrs)
                self.mode = "in caption"
                return None
            if n == b"colgroup":
                self.clear_to({b"table", b"template", b"html"})
                self.insert_el(n, attrs)
                self.mode = "in column group"
                return None
            if n == b"col":
                self.clear_to({b"table", b"template", b"html"})
                self.insert_el(b"colgroup", [])
                self.mode = "in column group"
                return t
            if n in (b"tbody", b"tfoot", b"thead"):
                self.clear_to({b"table", b"template", b"html"})
                self.insert_el(n, attrs)
                self.mode = "in table body"
                return None
            if n in (b"td", b"th", b"tr"):
                self.clear_to({b"table", b"template", b"html"})
                self.insert_el(b"tbody", [])
                self.mode = "in table body"
                return t
            if n == b"table":
                if not self.in_scope({b"table"}, "table"):
                    return None
                self.pop_until({b"table"})
                self.reset_mode()
                return t
            if n in (b"style", b"script", b"template"):
                return self.m_in_head(t)
            if n == b"input":
                ty = dict(attrs).get(b"type")
                if ty is not None and low(ty) == b"hidden":
                    self.insert_el(n, attrs)
                    self.stack.pop()
                    return None
            if n == b"form":
                if self.template_on_stack() or self.form is not None:
                    return None
                self.form = self.insert_el(n, attrs)
                self.stack.pop()
                return None
            return self.table_anything(t)
        n = t[1]
        if n == b"table":
            if not self.in_scope({b"table"}, "table"):
                return None
            self.pop_until({b"table"})
            self.reset_mode()
            return None
        if n in (b"body", b"caption", b"col", b"colgroup", b"html", b"tbody", b"td", b"tfoot",
                 b"th", b"thead", b"tr"):
            return None
        if n == b"template":
            return self.m_in_head(t)
        return self.table_anything(t)

    def m_in_caption(self, t):
        k = t[0]
        if k == "E" and t[1] == b"caption":
            if not self.in_scope({b"caption"}, "table"):
                return None
            self.gen_implied()
            self.pop_until({b"caption"})
            self.clear_afe()
            self.mode = "in table"
            return None
        if (k == "S" and t[1] in CELL_OR_ROW_ETC) or (k == "E" and t[1] == b"table"):
            if not self.in_scope({b"caption"}, "table"):
                return None
            self.gen_implied()
            self.pop_until({b"caption"})
            self.clear_afe()
            self.mode = "in table"
            return t
        if k == "E" and t[1] in (b"body", b"col", b"colgroup", b"html", b"tbody", b"td",
                                 b"tfoot", b"th", b"thead", b"tr"):
            return None
        return self.m_in_body(t)

    def m_in_column_group(self, t):
        k = t[0]
        if k == "T":
            ws, rest = self.split_ws(t[1])
            self.insert_text(ws)
            if not rest:
                return None
            t = ("T", rest)
        elif k == "C":
            self.insert_comment(t[1])
            return None
        elif k == "D":
            return None
        elif k == "S" and t[1] == b"html":
            return self.m_in_body(t)
        elif k == "S" and t[1] == b"col":
            self.insert_el(b"col", t[2])
            self.stack.pop()
            return None
        elif k == "E" and t[1] == b"colgroup":
            if not self.is_html(self.cur(), {b"colgroup"}):
                return None
            self.stack.pop()
            self.mode = "in table"
            return None
        elif k == "E" and t[1] == b"col":
            return None
        elif (k == "S" or k == "E") and t[1] == b"template":
            return self.m_in_head(t)
        elif k == "EOF":
            return self.m_in_body(t)
        if not self.is_html(self.cur(), {b"colgroup"}):
            return None
        self.stack.pop()
        self.mode = "in table"
        return t

    def m_in_table_body(self, t):
        k = t[0]
        ctx = {b"tbody", b"tfoot", b"thead", b"template", b"html"}
        if k == "S" and t[1] == b"tr":
            self.clear_to(ctx)
            self.insert_el(b"tr", t[2])
            self.mode = "in row"
            return None
        if k == "S" and t[1] in (b"th", b"td"):
            self.clear_to(ctx)
            self.insert_el(b"tr", [])
            self.mode = "in row"
            return t
        if k == "E" and t[1] in (b"tbody", b"tfoot", b"thead"):
            if not self.in_scope({t[1]}, "table"):
                return None
            self.clear_to(ctx)
            self.stack.pop()
            self.mode = "in table"
            return None
        if (k == "S" and t[1] in (b"caption", b"col", b"colgroup", b"tbody", b"tfoot", b"thead")) or \
           (k == "E" and t[1] == b"table"):
            if not self.in_scope({b"tbody", b"thead", b"tfoot"}, "table"):
                return None
            self.clear_to(ctx)
            self.stack.pop()
            self.mode = "in table"
            return t
        if k == "E" and t[1] in (b"body", b"caption", b"col", b"colgroup", b"html", b"td", b"th", b"tr"):
            return None
        return self.m_in_table(t)

    def m_in_row(self, t):
        k = t[0]
        ctx = {b"tr", b"template", b"html"}
        if k == "S" and t[1] in (b"th", b"td"):
            self.clear_to(ctx)
            self.insert_el(t[1], t[2])
            self.mode = "in cell"
            self.afe.append(MARKER)
            return None
        if k == "E" and t[1] == b"tr":
            if not self.in_scope({b"tr"}, "table"):
                return None
            self.clear_to(ctx)
            self.stack.pop()
            self.mode = "in table body"
            return None
        if (k == "S" and t[1] in (b"caption", b"col", b"colgroup", b"tbody", b"tfoot", b"thead", b"tr")) or \
           (k == "E" and t[1] == b"table"):
            if not self.in_scope({b"tr"}, "table"):
                return None
            self.clear_to(ctx)
            self.stack.pop()
            self.mode = "in table body"
            return t
        if k == "E" and t[1] in (b"tbody", b"tfoot", b"thead"):
            if not self.in_scope({t[1]}, "table"):
                return None
            if not self.in_scope({b"tr"}, "table"):
                return None
            self.clear_to(ctx)
            self.stack.pop()
            self.mode = "in table body"
            return t
        if k == "E" and t[1] in (b"body", b"caption", b"col", b"colgroup", b"html", b"td", b"th"):
            return None
        return self.m_in_table(t)

    def close_cell(self):
        self.gen_implied()
        self.pop_until({b"td", b"th"})
        self.clear_afe()
        self.mode = "in row"

    def m_in_cell(self, t):
        k = t[0]
        if k == "E" and t[1] in (b"td", b"th"):
            if not self.in_scope({t[1]}, "table"):
                return None
            self.gen_implied()
            self.pop_until({t[1]})
            self.clear_afe()
            self.mode = "in row"
            return None
        if k == "S" and t[1] in CELL_OR_ROW_ETC:
            if not self.in_scope({b"td", b"th"}, "table"):
                return None
            self.close_cell()
            return t
        if k == "E" and t[1] in (b"body", b"caption", b"col", b"colgroup", b"html"):
            return None
        if k == "E" and t[1] in (b"table", b"tbody", b"tfoot", b"thead", b"tr"):
            if not self.in_scope({t[1]}, "table"):
                return None
            self.close_cell()
            return t
        return self.m_in_body(t)

    def m_in_select(self, t):
        k = t[0]
        if k == "T":
            self.insert_text(t[1].replace(b"\0", b""))
            return None
        if k == "C":
            self.insert_comment(t[1])
            return None
        if k == "D":
            return None
        if k == "EOF":
            return self.m_in_body(t)
        if k == "S":
            n = t[1]
            if n == b"html":
                return self.m_in_body(t)
            if n == b"option":
                if self.is_html(self.cur(), {b"option"}):
                    self.stack.pop()
                self.insert_el(n, t[2])
                return None
            if n == b"optgroup":
                if self.is_html(self.cur(), {b"option"}):
                    self.stack.pop()
                if self.is_html(self.cur(), {b"optgroup"}):
                    self.stack.pop()
                self.insert_el(n, t[2])
                return None
            if n == b"hr":
                if self.is_html(self.cur(), {b"option"}):
                    self.stack.pop()
                if self.is_html(self.cur(), {b"optgroup"}):
                    self.stack.pop()
                self.insert_el(n, t[2])
                self.stack.pop()
                return None
            if n == b"select":
                if not self.in_scope({b"select"}, "select"):
                    return None
                self.pop_until({b"select"})
                self.reset_mode()
                return None
            if n in (b"input", b"keygen", b"textarea"):
                if not self.in_scope({b"select"}, "select"):
                    return None
                self.pop_until({b"select"})
                self.reset_mode()
                return t
            if n in (b"script", b"template"):
                return self.m_in_head(t)
            return None
        n = t[1]
        if n == b"optgroup":
            if self.is_html(self.cur(), {b"option"}) and len(self.stack) > 1 and \
               self.is_html(self.stack[-2], {b"optgroup"}):
                self.stack.pop()
            if self.is_html(self.cur(), {b"optgroup"}):
                self.stack.pop()
            return None
        if n == b"option":
            if self.is_html(self.cur(), {b"option"}):
                self.stack.pop()
            return None
        if n == b"select":
            if not self.in_scope({b"select"}, "select"):
                return None
            self.pop_until({b"select"})
            self.reset_mode()
            return None
        if n == b"template":
            return self.m_in_head(t)
        return None

    def m_in_select_in_table(self, t):
        k = t[0]
        names = (b"caption", b"table", b"tbody", b"tfoot", b"thead", b"tr", b"td", b"th")
        if k == "S" and t[1] in names:
            self.pop_until({b"select"})
            self.reset_mode()
            return t
        if k == "E" and t[1] in names:
            if not self.in_scope({t[1]}, "table"):
                return None
            self.pop_until({b"select"})
            self.reset_mode()
            return t
        return self.m_in_select(t)

    def m_in_template(self, t):
        k = t[0]
        if k in ("T", "C", "D"):
            return self.m_in_body(t)
        if k == "S":
            n = t[1]
            if n in HEAD_START:
                return self.m_in_head(t)
            new = None
            if n in (b"caption", b"colgroup", b"tbody", b"tfoot", b"thead"):
                new = "in table"
            elif n == b"col":
                new = "in column group"
            elif n == b"tr":
                new = "in table body"
            elif n in (b"td", b"th"):
                new = "in row"
            else:
                new = "in body"
            self.tmodes.pop()
            self.tmodes.append(new)
            self.mode = new
            return t
        if k == "E":
            if t[1] == b"template":
                return self.m_in_head(t)
            return None
        # EOF
        if not self.template_on_stack():
            return None
        self.pop_until({b"template"})
        self.clear_afe()
        self.tmodes.pop()
        self.reset_mode()
        return t

    def m_after_body(self, t):
        k = t[0]
        if k == "T":
            ws, rest = self.split_ws(t[1])
            if ws:
                self.m_in_body(("T", ws))
            if not rest:
                return None
            t = ("T", rest)
        elif k == "C":
            self.stack[0].append(Node("comment", data=t[1]))
            return None
        elif k == "D":
            return None
        elif k == "S" and t[1] == b"html":
            return self.m_in_body(t)
        elif k == "E" and t[1] == b"html":
            if self.ctx is None:
                self.mode = "after after body"
            return None
        elif k == "EOF":
            return None
        self.mode = "in body"
        return t

    def m_in_frameset(self, t):
        k = t[0]
        if k == "T":
            self.insert_text(bytes(c for c in t[1] if c in WS))
            return None
        if k == "C":
            self.insert_comment(t[1])
            return None
        if k == "S":
            n = t[1]
            if n == b"html":
                return self.m_in_body(t)
            if n == b"frameset":
                self.insert_el(n, t[2])
                return None
            if n == b"frame":
                self.insert_el(n, t[2])
                self.stack.pop()
                return None
            if n == b"noframes":
                return self.m_in_head(t)
            return None
        if k == "E" and t[1] == b"frameset":
            if len(self.stack) == 1:
                return None
            self.stack.pop()
            if self.ctx is None and not self.is_html(self.cur(), {b"frameset"}):
                self.mode = "after frameset"
            return None
        return None

    def m_after_frameset(self, t):
        k = t[0]
        if k == "T":
            self.insert_text(bytes(c for c in t[1] if c in WS))
            return None
        if k == "C":
            self.insert_comment(t[1])
            return None
        if k == "S" and t[1] == b"html":
            return self.m_in_body(t)
        if k == "E" and t[1] == b"html":
            self.mode = "after after frameset"
            return None
        if k == "S" and t[1] == b"noframes":
            return self.m_in_head(t)
        return None

    def m_after_after_body(self, t):
        k = t[0]
        if k == "C":
            self.doc.append(Node("comment", data=t[1]))
            return None
        if k == "D" or (k == "S" and t[1] == b"html"):
            return self.m_in_body(t)
        if k == "T":
            ws, rest = self.split_ws(t[1])
            if ws:
                self.m_in_body(("T", ws))
            if not rest:
                return None
            t = ("T", rest)
        elif k == "EOF":
            return None
        self.mode = "in body"
        return t

    def m_after_after_frameset(self, t):
        k = t[0]
        if k == "C":
            self.doc.append(Node("comment", data=t[1]))
            return None
        if k == "D" or (k == "S" and t[1] == b"html"):
            return self.m_in_body(t)
        if k == "T":
            ws = bytes(c for c in t[1] if c in WS)
            if ws:
                self.m_in_body(("T", ws))
            return None
        if k == "S" and t[1] == b"noframes":
            return self.m_in_head(t)
        return None

    def finish(self):
        self.token(("EOF",))


def parse(data):
    b = Builder()
    for t in tokenize(data):
        b.token(t)
    b.finish()
    return b


RAW_CTX = (b"title", b"textarea", b"style", b"xmp", b"iframe", b"noembed", b"noframes",
           b"script", b"plaintext")


def parse_fragment(data, ctx_name, ctx_ns=HTML):
    """The HTML fragment parsing algorithm with a context element (13.4): the children of the
    root `html` element it builds."""
    b = Builder()
    root = b.create(b"html", [])
    b.doc.append(root)
    if ctx_ns == HTML and ctx_name in RAW_CTX:
        # html's tokenizer cannot start in RCDATA/RAWTEXT: the whole input is the text.
        b.insert_text(reftok.decode(data) if ctx_name in (b"title", b"textarea") else data, (root, None))
        return b, root
    b.ctx = Node("el", ctx_name, ctx_ns)
    b.stack = [root]
    if ctx_ns == HTML and ctx_name == b"template":
        b.tmodes.append("in template")
    b.reset_mode()
    b.quirks = 0
    for t in tokenize(data):
        b.token(t)
    b.finish()
    return b, root


def dump(node, depth=0, out=None):
    if out is None:
        out = []
    for c in node.kids:
        pad = "| " + "  " * depth
        if c.kind == "el":
            pre = {HTML: "", SVG: "svg ", MATH: "math "}[c.ns]
            out.append(pad + "<" + pre + c.name.decode("utf-8", "replace") + ">")
            for k, v in sorted(c.attrs):
                out.append(pad + "  " + k.decode("utf-8", "replace") + '="' + v.decode("utf-8", "replace") + '"')
            dump(c, depth + 1, out)
        elif c.kind == "text":
            out.append(pad + '"' + c.data.decode("utf-8", "replace") + '"')
        elif c.kind == "comment":
            out.append(pad + "<!-- " + c.data.decode("utf-8", "replace") + " -->")
    return out


def tree(data):
    return "\n".join(dump(parse(data).doc))


def frag_tree(data, ctx):
    ns = SVG if ctx == b"svg" else MATH if ctx == b"math" else HTML
    b, root = parse_fragment(data, ctx, ns)
    return "\n".join(dump(root))


if __name__ == "__main__":
    src = sys.argv[1].encode() if len(sys.argv) > 1 else sys.stdin.buffer.read()
    print(tree(src))
