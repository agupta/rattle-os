#!/usr/bin/env python3
"""An independent model of render's item list, for cross-checking the demo's `--dump`.

    items_model.py PAGE.html WIDTH            print the model's dump
    items_model.py --check DEMO FONTS WIDTH PAGE...   run the demo on each page and compare

The model parses with Python's html.parser (not dom's tree builder), runs a small cascade (type,
class, id, attribute and descendant/child selectors; @import; @media min/max-width; inline
styles; display and text-transform only) over the user agent sheet (css's model/ua_box.css plus
render's model/ua_extra.css) and the page's sheets, and walks the tree as render's spec says:
head/script/style/title/template are skipped, display:none subtrees are skipped, `img` is an image
item numbered among all of the page's images, `br` is a newline text, form controls are one text
of their own, and text nodes are text items after text-transform.

The dump is a line `T <bytes>` per text item with non-white-space bytes (the white space removed),
`I <id>` per image item, then `W <bytes>`: the bytes the word frags show. The coverage theorem
says W is the concatenation of the T lines; the check confirms that too.
"""

import os
import re
import subprocess
import sys
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
        "source", "track", "wbr"}
UNRENDERED = {"head", "script", "style", "title", "template"}
WS = b" \t\n\r\f"


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.kids = []

    def attr(self, name):
        return self.attrs.get(name)


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#doc", {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag, {k: (v if v is not None else "") for k, v in attrs}, self.cur)
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.cur = self.cur.parent

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        if self.cur.kids and isinstance(self.cur.kids[-1], str):
            self.cur.kids[-1] += data
        else:
            self.cur.kids.append(data)


def preorder(n):
    for k in n.kids:
        if isinstance(k, Node):
            yield k
            yield from preorder(k)


def text_content(n):
    out = []
    for k in n.kids:
        out.append(k if isinstance(k, str) else text_content(k))
    return "".join(out)


# ---- CSS

COMPOUND = re.compile(r"([a-zA-Z][a-zA-Z0-9-]*|\*)?((?:[.#][a-zA-Z0-9_-]+|\[[^\]]*\]|:not\(\[[^\]]*\]\)|:[a-z-]+)*)$")
PART = re.compile(r"[.#][a-zA-Z0-9_-]+|\[[^\]]*\]|:not\(\[[^\]]*\]\)|:[a-z-]+")


def attr_test(n, body):
    m = re.match(r"\s*([a-zA-Z-]+)\s*(?:=\s*['\"]?([^'\"]*)['\"]?)?\s*$", body)
    if not m:
        return False
    v = n.attr(m.group(1).lower())
    if v is None:
        return False
    return m.group(2) is None or v.lower() == m.group(2).lower()


def compound(sel):
    m = COMPOUND.match(sel)
    if not m:
        return None
    tag = m.group(1)
    parts = PART.findall(m.group(2))
    spec = [0, 0, 1 if tag and tag != "*" else 0]
    for p in parts:
        spec[0 if p[0] == "#" else 1] += 1
    return (tag.lower() if tag else None, parts, spec)


def match_compound(c, n):
    tag, parts, _ = c
    if tag and tag != "*" and n.tag != tag:
        return False
    for p in parts:
        if p[0] == ".":
            if p[1:] not in (n.attr("class") or "").split():
                return False
        elif p[0] == "#":
            if n.attr("id") != p[1:]:
                return False
        elif p[0] == "[":
            if not attr_test(n, p[1:-1]):
                return False
        elif p.startswith(":not("):
            if attr_test(n, p[6:-2]):
                return False
        elif p == ":link":
            if n.tag != "a" or n.attr("href") is None:
                return False
        elif p == ":root":
            if n.parent is None or n.parent.tag != "#doc":
                return False
        else:
            return False
    return True


def parse_selector(text):
    toks = re.findall(r">|[^\s>]+", text.strip())
    comps, combs, comb = [], [], " "
    for t in toks:
        if t == ">":
            comb = ">"
            continue
        c = compound(t)
        if c is None:
            return None
        comps.append(c)
        combs.append(comb)
        comb = " "
    if not comps:
        return None
    spec = tuple(sum(c[2][i] for c in comps) for i in range(3))
    return (comps, combs, spec)


def match(sel, n):
    comps, combs, _ = sel

    def go(i, node):
        if not match_compound(comps[i], node):
            return False
        if i == 0:
            return True
        p = node.parent
        if combs[i] == ">":
            return p is not None and p.tag != "#doc" and go(i - 1, p)
        while p is not None and p.tag != "#doc":
            if go(i - 1, p):
                return True
            p = p.parent
        return False

    return go(len(comps) - 1, n)


def decls(text):
    out = {}
    for d in text.split(";"):
        if ":" in d:
            k, v = d.split(":", 1)
            k = k.strip().lower()
            v = v.replace("!important", "").strip().lower()
            if k in ("display", "text-transform"):
                out[k] = v
    return out


def media_ok(cond, vw):
    cond = cond.strip().lower()
    if cond in ("", "all", "screen"):
        return True
    ok = True
    for m in re.finditer(r"\((min|max)-width\s*:\s*(\d+)px\)", cond):
        n = int(m.group(2))
        ok = ok and (vw >= n if m.group(1) == "min" else vw <= n)
    if "print" in cond or not re.search(r"\(", cond):
        return "screen" in cond or cond == "all"
    return ok


def rules_of(text, vw):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    out = []
    i = 0
    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        if text.startswith("@import", i):
            j = text.find(";", i)
            i = len(text) if j < 0 else j + 1
            continue
        if text.startswith("@media", i):
            j = text.find("{", i)
            depth, k = 1, j + 1
            while k < len(text) and depth:
                depth += {"{": 1, "}": -1}.get(text[k], 0)
                k += 1
            if media_ok(text[i + 6:j], vw):
                out.extend(rules_of(text[j + 1:k - 1], vw))
            i = k
            continue
        j = text.find("{", i)
        if j < 0:
            break
        k = text.find("}", j)
        k = len(text) if k < 0 else k
        ds = decls(text[j + 1:k])
        for s in text[i:j].split(","):
            sel = parse_selector(s)
            if sel is not None:
                out.append((sel, ds))
        i = k + 1
    return out


def imports_of(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.findall(r"@import\s+(?:url\()?['\"]?([^'\")\s;]+)", text)


def sheets_of(root, page_dir, vw):
    ua = open(os.path.join(HERE, "..", "..", "css", "model", "ua_box.css")).read()
    ua += open(os.path.join(HERE, "ua_extra.css")).read()
    author = []
    for n in preorder(root):
        t = None
        if n.tag == "style":
            t = text_content(n)
        elif n.tag == "link" and (n.attr("rel") or "").lower() == "stylesheet" and n.attr("href") is not None:
            try:
                t = open(os.path.join(page_dir, n.attr("href")), encoding="utf-8").read()
            except OSError:
                t = ""
        if t is None:
            continue
        for a in imports_of(t):
            try:
                author.append(rules_of(open(os.path.join(page_dir, a), encoding="utf-8").read(), vw))
            except OSError:
                author.append([])
        author.append(rules_of(t, vw))
    return rules_of(ua, vw), [r for s in author for r in s]


def cascade(n, ua, author, prop):
    best = None
    for origin, rules in ((0, ua), (1, author)):
        for order, (sel, ds) in enumerate(rules):
            if prop in ds and match(sel, n):
                key = (origin, sel[2], order)
                if best is None or key >= best[0]:
                    best = (key, ds[prop])
    inline = decls(n.attr("style") or "")
    if prop in inline:
        return inline[prop]
    return None if best is None else best[1]


# ---- The walk

def tx(tr, b):
    if tr == "uppercase":
        return bytes(c - 32 if 97 <= c <= 122 else c for c in b)
    if tr == "lowercase":
        return bytes(c + 32 if 65 <= c <= 90 else c for c in b)
    return b


def ctl_text(n):
    if n.tag == "input":
        ty = (n.attr("type") or "").lower()
        v = (n.attr("value") or "").encode()
        ph = (n.attr("placeholder") or "").encode()
        ck = n.attr("checked") is not None
        if ty == "checkbox":
            return "\u2611".encode() if ck else "\u2610".encode()
        if ty == "radio":
            return "\u25c9".encode() if ck else "\u25cb".encode()
        if ty == "hidden":
            return b""
        if ty == "submit":
            return v or b"Submit"
        if ty == "reset":
            return v or b"Reset"
        if ty == "password":
            return "\u2022".encode() * len(v.decode()) or "\u00a0".encode()
        shown = v or ph
        if not shown and ty not in ("button", "image"):
            # Wave 70: an empty text field shows a no-break space (one line high)
            return "\u00a0".encode()
        return shown
    if n.tag == "select":
        opts = [k for k in preorder(n) if k.tag == "option"]
        sel = [k for k in opts if k.attr("selected") is not None]
        chosen = sel[0] if sel else (opts[0] if opts else None)
        return (text_content(chosen).encode() if chosen else b"") + " \u25be".encode()
    return text_content(n).encode()


def items(root, ua, author):
    imgs = [k for k in preorder(root) if k.tag == "img"]
    out = []

    def go(n, tr):
        for k in n.kids:
            if isinstance(k, str):
                out.append(("T", tx(tr, k.encode())))
                continue
            if k.tag in UNRENDERED:
                continue
            if cascade(k, ua, author, "display") == "none":
                continue
            t = cascade(k, ua, author, "text-transform")
            ktr = tr if t in (None, "inherit") else t
            if k.tag == "img":
                out.append(("I", imgs.index(k)))
            elif k.tag == "br":
                out.append(("T", b"\n"))
            elif k.tag in ("input", "select", "textarea"):
                out.append(("T", ctl_text(k)))
            else:
                go(k, ktr)

    go(root, None)
    return out


def nonspace(b):
    return bytes(c for c in b if c not in WS)


def model_dump(path, vw):
    t = Tree()
    t.feed(open(path, encoding="utf-8").read())
    t.close()
    ua, author = sheets_of(t.root, os.path.dirname(path), vw)
    lines, words = [], b""
    for kind, v in items(t.root, ua, author):
        if kind == "T":
            s = nonspace(v)
            if s:
                lines.append(b"T " + s)
                words += s
        else:
            lines.append(b"I " + str(v).encode())
    return lines, words


def demo_dump(demo, fonts, vw, path):
    r = subprocess.run([demo, path, "/dev/null", str(vw), "--fonts", fonts, "--dump"],
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    lines = [l for l in r.stdout.split(b"\n") if l[:2] in (b"T ", b"I ", b"W ")]
    ws = [l[2:] for l in lines if l[:2] == b"W "]
    return [l for l in lines if l[:2] != b"W "], (ws[0] if ws else None)


def main():
    if sys.argv[1] == "--check":
        demo, fonts, vw = sys.argv[2], sys.argv[3], int(sys.argv[4])
        bad = 0
        for p in sys.argv[5:]:
            ml, mw = model_dump(p, vw)
            dl, dw = demo_dump(demo, fonts, vw, p)
            joined = b"".join(l[2:] for l in dl if l[:2] == b"T ")
            problems = []
            if ml != dl:
                problems.append("items differ")
                for i in range(max(len(ml), len(dl))):
                    a = ml[i] if i < len(ml) else None
                    b = dl[i] if i < len(dl) else None
                    if a != b:
                        problems.append("  first difference at %d: model %r demo %r" % (i, a, b))
                        break
            if dw != joined:
                problems.append("words differ from the text items")
            print("%-28s %4d items  %s" % (os.path.basename(p), len(dl), "ok" if not problems else "MISMATCH"))
            for q in problems:
                print("   " + q)
            bad += bool(problems)
        print("%d of %d pages agree at width %d" % (len(sys.argv) - 5 - bad, len(sys.argv) - 5, vw))
        sys.exit(1 if bad else 0)
    lines, words = model_dump(sys.argv[1], int(sys.argv[2]))
    sys.stdout.buffer.write(b"\n".join(lines) + b"\nW " + words + b"\n")


if __name__ == "__main__":
    main()
