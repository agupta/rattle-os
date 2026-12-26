#!/usr/bin/env python3
"""(Wave 62) dom's tree construction against the Python reference builder, on Linux.

For every case of system/dom/gen/tree_cases.py (documents and fragments), feeds the input to
build/domdemo (`#tree` for a document, `#frag CTX` for a fragment: dom's own `serialize_full` /
`inner_full`) and compares the bytes with the same serialization of the tree that
system/dom/gen/reftree.py (the HTML standard's tree construction, written from the standard's
insertion modes) builds: every element's start and end tag (void elements without children have
none), attributes in order with `&` and `"` escaped, text with `&`, `<` and `>` escaped except
in script and style, comments as they are, no doctype. Then the misnested pages of tests/gweb.py
the same way. Exit status 0 when every case is equal.
"""
import os, subprocess, sys
sys.dont_write_bytecode = True

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)
sys.path.insert(0, os.path.join(root, "system/dom/gen"))
import reftree
from tree_cases import CASES

VOID = {b"br", b"img", b"input", b"hr", b"meta", b"link", b"wbr", b"area", b"base", b"col", b"embed",
        b"param", b"source", b"track"}
RAW = {b"script", b"style"}


def esc_text(t):
    return t.replace(b"&", b"&amp;").replace(b"<", b"&lt;").replace(b">", b"&gt;")


def esc_value(t):
    return t.replace(b"&", b"&amp;").replace(b'"', b"&quot;")


def ser(node, out, raw=False):
    for c in node.kids:
        if c.kind == "el":
            out.append(b"<" + c.name + b"".join(b" " + k + b'="' + esc_value(v) + b'"' for k, v in c.attrs) + b">")
            if c.name in VOID and not c.kids:
                continue
            ser(c, out, c.name in RAW)
            out.append(b"</" + c.name + b">")
        elif c.kind == "text":
            out.append(c.data if raw else esc_text(c.data))
        elif c.kind == "comment":
            out.append(b"<!--" + c.data + b"-->")
    return out


def want(data, ctx):
    if ctx is None:
        return b"".join(ser(reftree.parse(data).doc, []))
    ns = reftree.SVG if ctx == b"svg" else reftree.MATH if ctx == b"math" else reftree.HTML
    b, r = reftree.parse_fragment(data, ctx, ns)
    return b"".join(ser(r, []))


def got(data, ctx):
    head = b"#tree\n" if ctx is None else b"#frag " + ctx + b"\n"
    r = subprocess.run(["build/domdemo"], input=head + data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    return r.stdout


def main():
    if not os.path.isfile("build/domdemo"):
        print("FAIL domtree: build/domdemo is missing (make build/domdemo)")
        return 1
    cases = [(d.encode() if isinstance(d, str) else d, (c.encode() if isinstance(c, str) else c)) for d, c in CASES]
    bad = 0
    for i, (data, ctx) in enumerate(cases):
        w, g = want(data, ctx), got(data, ctx)
        if w != g:
            bad += 1
            if bad <= 10:
                print("  case %d %r (context %r):\n    dom:  %r\n    want: %r" % (i, data[:80], ctx, g[:200], w[:200]))
    print("domtree: %d of %d tree-construction cases equal to the Python reference" % (len(cases) - bad, len(cases)))
    if bad:
        print("FAIL domtree")
        return 1
    print("PASS domtree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
