#!/usr/bin/env python3
"""Writes ../src/model_tests.rt: generated style sheets, style attributes and element paths, with
what css_model.py (a Python model written from specs/) makes of them, as tests the crate must pass:
  - print(parse(text)) is the model's print_sheet(parse(text)), and parse(print(parse(text)))
    is parse(text) (the round trip, on the crate's side);
  - parse_declarations of a style attribute, printed as declarations;
  - matches and specificity of each generated selector against generated paths;
  - computed styles down a generated path, element by element.
Seeded, so the output is the same on every run. Run from any directory; `--check N` instead
runs the model's own round trip on N random sheets and writes nothing."""

import os
import random
import sys

import css_model as m

HERE = os.path.dirname(os.path.abspath(__file__))

TAGS = ["p", "a", "em", "div", "li", "ul", "body", "h1", "area", "P", "Em", "-x", "_y", "x-1"]
CLASSES = ["x", "Y", "big", "a-b", "\u00e9t\u00e9"]
IDS = ["main", "M", "x2", "id-1"]
ATTRS = ["href", "lang", "data-x", "TITLE", "class"]
VALS = ["en", "a b", "x", "", "a\"b", "it's", "/*no*/", "{;}", "-->", "1"]
PSEUDO = ["link", "first-child", "hover", "visited", "LINK", "nth-child(2)", "first-child(", "not(a)",
          "last-child", "only-child", "root", "checked", "disabled", "focus", "nth-child(odd)", "nth-child(2n+1)",
          "nth-child(-n+2)", "nth-child( 3n - 1 )", "nth-child(n)", "nth-child(0n+1)", "nth-child(x)",
          "not(.x, #main)", "not(p.big)", "not(a b)", "not(:not(p))", "not([href^=h])", "lang(en)", ":before",
          "before", "after", ":first-line", "nth-child(-2n+5)", "not(:nth-child(even))",
          "nth-last-child(2)", "nth-last-child(odd)", "nth-last-child(-n+2)", "NTH-LAST-CHILD(2n)", "nth-last-child(z)"]

def ident(rng, l): return rng.choice(l)

def simple(rng):
    k = rng.randrange(9)
    if k == 0: return ident(rng, TAGS)
    if k == 1: return "*"
    if k == 2: return "." + ident(rng, CLASSES)
    if k == 3: return "#" + ident(rng, IDS)
    if k == 4: return ":" + ident(rng, PSEUDO)
    if k == 5: return "[" + ident(rng, ATTRS) + "]"
    v = rng.choice(VALS)
    q = rng.choice(['"', "'", ""])
    if q == "" and not (v and all(c.isalnum() or c == "-" for c in v)): q = '"' if '"' not in v else "'"
    if q and q in v: q = "'" if q == '"' else '"'
    op = rng.choice(["=", "~=", " = ", "~ =", "|=", "^=", "$=", "*=", "^ ="])
    return "[" + ident(rng, ATTRS) + op + q + v + q + "]"

def compound(rng):
    s = "".join(simple(rng) for _ in range(rng.randint(1, 3)))
    return s

def selector(rng):
    out = compound(rng)
    for _ in range(rng.randint(0, 3)):
        out += rng.choice([" ", " > ", ">", "  ", " + ", "\t", "+", " ~ ", "~"]) + compound(rng)
    if rng.random() < 0.1: out += rng.choice(["::before", "::after", ":after", "::marker", "::before p"])
    return out

def selector_list(rng):
    return rng.choice([", ", ",", " ,"]).join(selector(rng) for _ in range(rng.randint(1, 3)))

PROPS = ["color", "background-color", "background", "font-weight", "font-style", "text-decoration",
         "text-align", "display", "white-space", "margin-left", "padding-left", "margin", "padding",
         "font-size", "font", "COLOR", "border", "colour", "text-decoration-line", "text-transform", "visibility",
         "list-style-type", "list-style", "margin-top", "margin-bottom", "content", "Content"]
VALUES = {
    "text-transform": ["uppercase", "lowercase", "capitalize", "none", "full-width", "UPPERCASE"],
    "visibility": ["hidden", "visible", "collapse", "gone"],
    "list-style-type": ["disc", "decimal", "none", "square", "lower-roman", "upper-alpha", "circle", "x"],
    "list-style": ["none", "square inside", "decimal outside", "url(x.png)", "inside", "lower-greek url(a)"],
    "margin-top": ["10px", "2em", "0", "auto", "-3px", "48px"],
    "margin-bottom": ["10px", "2em", "0", "auto", "-3px", "48px"],
    "content": ['"x"', "'it''s'", '"a" "b"', "none", "normal", '"\\201C quote\\201D"', '"\\41 B"', '"a\\"b"',
                'attr(x)', '"x" !important', '"unterminated', '"\\0"', 'none "x"', '"x" none', '""', "'\\'",
                '"\\110000"', '"\\D800z"', '"caf\u00e9"'],
    "color": ["red", "#0f0", "#123456", "#12345", "rgb(1, 2, 3)", "rgb(10%,50%,100%)", "rgb(1 2 3)",
              "transparent", "Navy", "orange", "notacolour", "rgb(300,0,-1)", "#ABCDEF",
              "#f008", "#11223380", "#1234", "rgba(255, 0, 0, 0.5)", "rgb(0 128 255 / 25%)", "rgba(1,2,3,.125)",
              "hsl(120, 100%, 50%)", "hsl(0 0% 50%)", "hsla(240deg, 50%, 25%, 0.75)", "hsl(-30, 40%, 60%)",
              "hsl(200.5, 33.3%, 70%)", "rgba(9, 9, 9, 150%)", "rgba(1, 2, 3, -1)", "hsl(1, 2, 3)",
              "currentColor", "rebeccapurple", "LightGoldenRodYellow", "darkslategrey", "papayawhip",
              "rgb(1 2 3 / 0)", "rgba(1, 2, 3)"],
    "font-weight": ["bold", "normal", "100", "900", "450", "bolder"],
    "font-style": ["italic", "oblique", "normal", "slanted"],
    "text-decoration": ["underline", "none", "underline overline", "line-through red wavy", "blink",
                        "underline underline", "none underline"],
    "text-align": ["left", "right", "center", "justify", "start", "end", "middle"],
    "display": ["block", "inline", "none", "list-item", "flex", "inline-block", "table-cell", "contents"],
    "white-space": ["pre", "normal", "nowrap", "pre-wrap", "pre-line", "break-spaces", "wrap"],
    "margin-left": ["10px", "1em", "-5px", "0", "auto", "12pt", "3", "1.5rem", "99999px", "10%"],
    "margin": ["1px", "1px 2px", "1px 2px 3px", "1px 2px 3px 4px", "1px 2px 3px 4px 5px", "auto 2em"],
    "font-size": ["small", "large", "xx-large", "12px", "2em", "80%", "100%", "smaller", "larger", "-1px"],
    "font": ["bold 12px serif", "italic small-caps 1em/2 a, b", "12px", "caption", "bold italic large x"],
    "background": ["red", "url(x) blue no-repeat", "none", "red blue", "url(\"a;b\")"],
}

def value_for(rng, p):
    lp = p.lower()
    key = {"background-color": "color", "padding-left": "margin-left", "padding": "margin",
           "text-decoration-line": "text-decoration"}.get(lp, lp)
    vals = VALUES.get(key, ["1px", "red", "x"])
    v = rng.choice(vals + ["inherit", "initial", "unset"] if rng.random() < 0.2 else vals)
    if rng.random() < 0.08:   # (wave 37) var()
        v = rng.choice(["var(--c)", "var(--d)", "var(--nope, %s)" % v, "VAR( --c )", "var(--cyc)", "var(--c", "x var(--e) y",
                        "var(--nope)", "var(--nope, var(--c))", "myvar(--c)"])
    if rng.random() < 0.15: v += rng.choice([" !important", "!IMPORTANT", " ! important", " !imp"])
    return v

def declarations(rng):
    out = []
    for _ in range(rng.randint(0, 5)):
        p = rng.choice(PROPS)
        d = p + rng.choice([":", ": ", " : "]) + value_for(rng, p)
        if rng.random() < 0.05: d = p + " " + value_for(rng, p)
        out.append(d)
    return rng.choice([";", "; ", ";;"]).join(out) + rng.choice(["", ";"])

def rule(rng):
    k = rng.random()
    if k < 0.05: return rng.choice(["@import \"x;y\";", "@import url(a.css);", "@import url( 'b c' ) screen;", "@IMPORT'd';",
                                     "@import foo;", "@importx \"no\";"])
    if k < 0.08: return "@font-face { src: url(x) }"
    if k < 0.11: return rng.choice([":root { --c: %s; --d: var(--c) }" % rng.choice(["red", "#00f", "bold", "12px", "italic"]),
                                    "html { --e: %s; --cyc: var(--cyc2); --cyc2: var(--cyc) }" % rng.choice(["blue", "1em", "underline"]),
                                    "p { --c: lime }"])
    if k < 0.14:
        q = rng.choice(["screen", "print", "all", "screen, print", "only screen and (min-width: 1px)", "not screen",
                        "(min-width: %dpx)" % rng.choice([600, 1008, 1009]), "(max-width: %dem)" % rng.choice([40, 63, 70]),
                        "screen and (prefers-color-scheme: dark)", "(prefers-color-scheme: light)", "not print and (width: 1008px)",
                        "(hover: hover), print", "(color)", "screen and (min-width: 30em) and (max-width: 50em)", ", screen",
                        "(min-width: 600px", "tv, (MIN-WIDTH:500PX)", "not (max-width: 500px)"])
        return "@media " + q + " { " + " ".join(rule(rng) for _ in range(rng.randint(0, 2))) + " }"
    if k < 0.17: return "/* " + selector_list(rng) + " { color: red } */"
    if k < 0.19: return "<!-- " + selector_list(rng) + " { color: red } -->"
    if k < 0.21: return selector_list(rng) + " { a { color: red } " + declarations(rng) + " }"
    if k < 0.23: return selector_list(rng) + " { color: \"}\"; " + declarations(rng) + " }"
    return selector_list(rng) + rng.choice(["{", " { "]) + declarations(rng) + rng.choice(["}", " }"])

def sheet(rng):
    s = "\n".join(rule(rng) for _ in range(rng.randint(0, 6)))
    if rng.random() < 0.1: s = s[:rng.randint(0, len(s))]
    return s.encode()

def element(rng, index):
    attrs = []
    for a in rng.sample(["href", "lang", "data-x", "title"], rng.randint(0, 2)):
        attrs.append((a.encode(), rng.choice(VALS).encode()))
    cls = [c.encode() for c in rng.sample(["x", "Y", "big", "a-b"], rng.randint(0, 2))]
    return (rng.choice(["p", "a", "em", "div", "li", "ul", "area"]).encode(), rng.choice(["", "main", "M"]).encode(),
            cls, attrs, index)

def path(rng):
    return [element(rng, rng.randint(0, 2)) for _ in range(rng.randint(1, 5))]

def kin_of(rng, p):
    """For each element of the path (some of them), siblings before it and its parent's child count."""
    out = []
    for e in p[:rng.randint(0, len(p))]:
        idx = e[4]
        before = [element(rng, idx - 1 - j) for j in range(rng.randint(0, idx))]
        out.append((before, rng.choice([0, idx + 1, idx + 2])))
    return out

def kin_lines(k):
    lines = ["    let mut k = Vec::new();"]
    for before, count in k:
        lines.append("    { let mut b = Vec::new();")
        lines += ["      b.push(%s);" % el_lit(e) for e in before]
        lines.append("      k.push(Kin { before: b, count: %d }); }" % count)
    return lines

def lit(b):
    out = []
    for c in b:
        if c == 0x22: out.append('\\"')
        elif c == 0x5C: out.append("\\\\")
        elif c == 10: out.append("\\n")
        elif c == 9: out.append("\\t")
        elif 32 <= c < 127: out.append(chr(c))
        else: out.append("\\x%02x" % c)
    return 'b"' + "".join(out) + '"'

def el_lit(e):
    tag, eid, cls, attrs, index = e
    return "el(%s, %s, %s, %s, %d)" % (lit(tag), lit(eid), lit(b" ".join(cls)),
                                       lit(b"|".join(a + b"=" + v for a, v in attrs)), index)

def check(n):
    rng = random.Random(7)
    bad = 0
    for i in range(n):
        t = sheet(rng)
        s = m.parse(t)
        if m.parse(m.print_sheet(s)) != s:
            bad += 1
            if bad < 5: print("round trip fails:", t, m.print_sheet(s))
    print(n, "sheets,", bad, "round-trip failures")

def main():
    rng = random.Random(1)
    lines = ["// Generated by model/gen_tests.py from model/css_model.py: do not edit.", "",
             "use crate::tests::{boxes3_are, ua_boxes3_are, shadows_are, layers_are, text3_is, boxes_are, to_boxes_are, ua_boxes_are, content_is, content_v_is, decls_text, el, round_trips, sel_list, styles_are, styles_v_are};",
             "use crate::{imports, matches, matches_k, parse, parse_declarations, parse_w, print, specificity, Kin};",
             "use crate::bytes::same;", ""]
    # Sheets: print(parse(text)) and the round trip.
    for t in range(4):
        lines += ["#[test]", "#[partial]", "fn sheets_%d() {" % t]
        for _ in range(40):
            text = sheet(rng)
            want = m.print_sheet(m.parse(text))
            lines.append("    assert!(same(print(&parse(%s)).as_slice(), %s));" % (lit(text), lit(want)))
            lines.append("    assert!(round_trips(%s));" % lit(text))
        lines += ["}", ""]
    # (Wave 37) Media queries at other widths, and the @import addresses.
    lines += ["#[test]", "#[partial]", "fn media_widths() {"]
    for _ in range(40):
        text = sheet(rng)
        w = rng.choice([0, 320, 480, 640, 800, 1008, 1120, 2000])
        want = m.print_sheet(m.parse_w(text, w))
        lines.append("    assert!(same(print(&parse_w(%s, %d)).as_slice(), %s));" % (lit(text), w, lit(want)))
    lines += ["}", ""]
    lines += ["#[test]", "#[partial]", "fn import_lists() {"]
    for _ in range(40):
        text = sheet(rng)
        want = m.imports(text)
        lines.append("    { let l = imports(%s); assert!(l.len() == %d); %s}" % (lit(text), len(want),
                     "".join("assert!(same(l[%d].as_slice(), %s)); " % (i, lit(u)) for i, u in enumerate(want))))
    lines += ["}", ""]
    # Style attributes.
    lines += ["#[test]", "#[partial]", "fn style_attributes() {"]
    for _ in range(40):
        text = declarations(rng).encode()
        if rng.random() < 0.2: text += b" } p { color: red"
        want = b"".join(m.decl_text(d) for d in m.parse_declarations(text))
        lines.append("    assert!(same(decls_text(parse_declarations(%s).as_slice()).as_slice(), %s));"
                     % (lit(text), lit(want)))
    lines += ["}", ""]
    # Selectors against paths.
    for t in range(5):
        lines += ["#[test]", "#[partial]", "fn selectors_%d() {" % t]
        for _ in range(12):
            p = path(rng)
            k = kin_of(rng, p)
            lines.append("    let mut p = Vec::new();")
            lines += ["    p.push(%s);" % el_lit(e) for e in p]
            lines += kin_lines(k)
            for _ in range(6):
                text = selector(rng).encode()
                sels = [s for sl, *_ in m.parse(text + b"{}") for s in sl]
                if not sels: continue
                s0 = sels[0]
                lines.append("    { let l = sel_list(%s); assert!(l.len() > 0 && matches(&l[0], p.as_slice()) == %s && matches_k(&l[0], p.as_slice(), k.as_slice()) == %s && specificity(&l[0]) == %d); }"
                             % (lit(text), "true" if m.matches(s0, p) else "false", "true" if m.matches(s0, p, k) else "false",
                                m.specificity(s0)))
        lines += ["}", ""]
    # Selectors built from the path and its kin (so that many match).
    for t in range(3):
        lines += ["#[test]", "#[partial]", "fn kin_selectors_%d() {" % t]
        for _ in range(12):
            p = path(rng)
            k = kin_of(rng, p)
            lines.append("    let mut p = Vec::new();")
            lines += ["    p.push(%s);" % el_lit(e) for e in p]
            lines += kin_lines(k)
            for _ in range(8):
                text = near_selector(rng, p, k).encode()
                sels = [s for sl, *_ in m.parse(text + b"{}") for s in sl]
                if not sels: continue
                s0 = sels[0]
                lines.append("    { let l = sel_list(%s); assert!(l.len() > 0 && matches_k(&l[0], p.as_slice(), k.as_slice()) == %s && specificity(&l[0]) == %d); }"
                             % (lit(text), "true" if m.matches(s0, p, k) else "false", m.specificity(s0)))
        lines += ["}", ""]
    # Cascade down a path.
    pseudo = []
    for t in range(3):
        lines += ["#[test]", "#[partial]", "fn cascade_%d() {" % t]
        for _ in range(10):
            text = b"\n".join(rule_for_path(rng) for _ in range(rng.randint(1, 8)))
            p = path(rng)
            inline = declarations(rng).encode() if rng.random() < 0.5 else b""
            st = m.initial()
            rules = m.parse(text)
            for k in range(len(p) - 1, 0, -1):
                st = m.computed([rules], p[k:], [], st)
            st = m.computed([rules], p, m.parse_declarations(inline), st)
            want = ", ".join("%d" % st[f] for f in m.FIELDS)
            for e in (1, 2):
                c = m.content_k([rules], p, [], e)
                pseudo.append("    assert!(content_is(%s, p.as_slice(), %d, %s));" % (lit(text), e, "None" if c is None else "Some(%s)" % lit(c)))
            lines.append("    let mut p = Vec::new();")
            lines += ["    p.push(%s);" % el_lit(e) for e in p]
            lines.append("    assert!(styles_are(%s, p.as_slice(), %s, &[%s]));" % (lit(text), lit(inline), want))
            lines += pseudo
            pseudo = []
        lines += ["}", ""]
    # (Wave 42) Custom properties per element: each element's environment from its parent's, its
    # style with computed_v, its ::before/::after with content_v.
    for t in range(3):
        lines += ["#[test]", "#[partial]", "fn env_cascade_%d() {" % t]
        for _ in range(10):
            text = b"\n".join(rule_for_vars(rng) for _ in range(rng.randint(1, 8)))
            p = path(rng)
            inline = vdeclarations(rng).encode() if rng.random() < 0.6 else b""
            rules = m.parse_v(text)
            sh = [[], rules]
            st, env = m.initial(), []
            for k in range(len(p) - 1, 0, -1):
                env = m.env_k(sh, p[k:], [], [], [], env)
                st = m.computed_v(sh, p[k:], [], [], [], st, env)
            d, its = m.parse_inline_v(inline)
            env = m.env_k(sh, p, [], its, d, env)
            st = m.computed_v(sh, p, [], its, d, st, env)
            want = ", ".join("%d" % st[f] for f in m.FIELDS)
            lines.append("    let mut p = Vec::new();")
            lines += ["    p.push(%s);" % el_lit(e) for e in p]
            lines.append("    assert!(styles_v_are(%s, p.as_slice(), %s, &[%s]));" % (lit(text), lit(inline), want))
            for e in (1, 2):
                c = m.content_v(sh, p, [], e, env)
                lines.append("    assert!(content_v_is(%s, p.as_slice(), %s, %d, %s));" % (lit(text), lit(inline), e, "None" if c is None else "Some(%s)" % lit(c)))
        lines += ["}", ""]
    # (Wave 46) The box properties: a user agent sheet and a page, down a path.
    for t in range(4):
        lines += ["#[test]", "#[partial]", "fn box_cascade_%d() {" % t]
        for _ in range(8):
            ua = b"\n".join(rule_for_box(rng) for _ in range(rng.randint(0, 3)))
            text = b"\n".join(rule_for_box(rng) for _ in range(rng.randint(1, 6)))
            p = path(rng)
            inline = bdeclarations(rng).encode() if rng.random() < 0.6 else b""
            vw, vh = rng.choice([(1008, 700), (320, 480), (0, 0)])
            sh = [m.parse_bw(ua, 1008), m.parse_bw(text, 1008)]
            st, env = m.initial_box(vw, vh), []
            for k in range(len(p) - 1, 0, -1):
                env = m.env_k(sh, p[k:], [], [], [], env)
                st = m.computed_box(sh, p[k:], [], [], [], st, env)
            d, its = m.parse_inline_b(inline)
            env = m.env_k(sh, p, [], its, d, env)
            st = m.computed_box(sh, p, [], its, d, st, env)
            want = ", ".join("%d" % v for v in box_nums(st))
            lines.append("    let mut p = Vec::new();")
            lines += ["    p.push(%s);" % el_lit(e) for e in p]
            lines.append("    assert!(boxes_are(%s, %s, p.as_slice(), %s, %d, %d, &[%s]));" % (lit(ua), lit(text), lit(inline), vw, vh, want))
        lines += ["}", ""]
    # (Wave 46) The user agent's box sheet (model/ua_box.css, ua_box()) before a page.
    ua_text = b"".join(l for l in open(os.path.join(HERE, "ua_box.css"), "rb").read().split(b"\n") if l)
    ua_rules = m.parse_bw(ua_text, 1008)
    for t in range(2):
        lines += ["#[test]", "#[partial]", "fn ua_box_cascade_%d() {" % t]
        for _ in range(8):
            text = b"\n".join(rule_for_box(rng) for _ in range(rng.randint(0, 3)))
            p = ua_path(rng)
            sh = [ua_rules, m.parse_bw(text, 1008)]
            st, env = m.initial_box(1008, 700), []
            for k in range(len(p) - 1, 0, -1):
                env = m.env_k(sh, p[k:], [], [], [], env)
                st = m.computed_box(sh, p[k:], [], [], [], st, env)
            env = m.env_k(sh, p, [], [], [], env)
            st = m.computed_box(sh, p, [], [], [], st, env)
            want = ", ".join("%d" % v for v in box_nums(st))
            lines.append("    let mut p = Vec::new();")
            lines += ["    p.push(%s);" % el_lit(e) for e in p]
            lines.append("    assert!(ua_boxes_are(%s, p.as_slice(), &[%s]));" % (lit(text), want))
        lines += ["}", ""]
    # (Wave 46) to_boxes of the box styles of pages after the user agent's box sheet.
    for t in range(2):
        lines += ["#[test]", "#[partial]", "fn to_boxes_%d() {" % t]
        for _ in range(8):
            text = b"\n".join(rule_for_box(rng) for _ in range(rng.randint(0, 4)))
            p = ua_path(rng)
            inline = bdeclarations(rng).encode() if rng.random() < 0.5 else b""
            sh = [ua_rules, m.parse_bw(text, 1008)]
            st, env = m.initial_box(1008, 700), []
            for k in range(len(p) - 1, 0, -1):
                env = m.env_k(sh, p[k:], [], [], [], env)
                st = m.computed_box(sh, p[k:], [], [], [], st, env)
            d, its = m.parse_inline_b(inline)
            env = m.env_k(sh, p, [], its, d, env)
            st = m.computed_box(sh, p, [], its, d, st, env)
            n = rng.randint(0, 30)
            bs = m.to_boxes(st, n)
            want = []
            for f in m.BSTYLE_FIELDS:
                v = bs[f]
                want += list(v) if isinstance(v, tuple) else [int(v)]
            lines.append("    let mut p = Vec::new();")
            lines += ["    p.push(%s);" % el_lit(e) for e in p]
            lines.append("    assert!(to_boxes_are(%s, p.as_slice(), %s, %d, &[%s]));" % (lit(text), lit(inline), n, ", ".join("%d" % v for v in want)))
        lines += ["}", ""]
    # (Wave 61) Pseudo-classes of state and forms, :is(), :where(), :nth-child(of S), the i flag,
    # new pseudo-elements: matching, specificity and the printer's round trip.
    rng5 = random.Random(5)
    for t in range(4):
        lines += ["#[test]", "#[partial]", "fn selectors5_%d() {" % t]
        for _ in range(10):
            p = path5(rng5)
            k = kin5(rng5, p)
            lines.append("    let mut p = Vec::new();")
            lines += ["    p.push(%s);" % el_lit(e) for e in p]
            lines += kin_lines(k)
            for _ in range(8):
                text = selector5(rng5).encode()
                sels = [s for sl, *_ in m.parse(text + b"{}") for s in sl]
                if not sels: continue
                s0 = sels[0]
                lines.append("    { let l = sel_list(%s); assert!(l.len() > 0 && matches_k(&l[0], p.as_slice(), k.as_slice()) == %s && specificity(&l[0]) == %d); }"
                             % (lit(text), "true" if m.matches(s0, p, k) else "false", m.specificity(s0)))
                want = m.print_sheet(m.parse(text + b"{}"))
                lines.append("    assert!(same(print(&parse(%s)).as_slice(), %s) && round_trips(%s));" % (lit(text + b"{}"), lit(want), lit(text + b"{}")))
        lines += ["}", ""]
    # (Wave 61) Box3: math functions in the box lengths, down a path; and after ua_box3().
    rng3 = random.Random(61)
    for t in range(4):
        lines += ["#[test]", "#[partial]", "fn box3_math_%d() {" % t]
        for _ in range(8): box3_lines(rng3, lines)
        lines += ["}", ""]
    ua3 = m.parse_b3w(ua_text, 1008)
    for t in range(2):
        lines += ["#[test]", "#[partial]", "fn ua_box3_math_%d() {" % t]
        for _ in range(6): box3_lines(rng3, lines, ua3)
        lines += ["}", ""]
    # (Wave 61) box-shadow and background values; the text of a text-valued property.
    rngd = random.Random(63)
    for t in range(2):
        lines += ["#[test]", "#[partial]", "fn deco3_%d() {" % t]
        for _ in range(12):
            v = shadow_text(rngd).encode()
            lines.append("    assert!(shadows_are(%s, &[%s]));" % (lit(v), ", ".join("%d" % x for x in shadow_nums(m.shadows(v)))))
        for _ in range(12):
            v = bg_text(rngd).encode()
            lines.append("    assert!(layers_are(%s, &[%s]));" % (lit(v), ", ".join("%d" % x for x in layer_nums(m.bg_layers(v)))))
        for _ in range(4):
            text = ("div { box-shadow: %s; --s: %s } p { background: %s } * { box-shadow: %s }" % (
                rngd.choice(["var(--s)", shadow_text(rngd), "inherit", "initial"]), shadow_text(rngd), bg_text(rngd),
                rngd.choice(["none", "unset", shadow_text(rngd)]))).encode()
            pth = [(b"div", b"", [], [], 0)] if rngd.random() < 0.5 else [(b"p", b"", [], [], 0), (b"div", b"", [], [], 0)]
            sh = [m.parse_b3w(b"", 1008), m.parse_b3w(text, 1008)]
            env = m.env_k(sh, pth, [], [], [], [])
            for prop in (135, 136):
                want = m.computed_text3(sh, pth, [], [], [], env, prop, b"par")
                lines.append("    { let mut p = Vec::new();")
                lines += ["      p.push(%s);" % el_lit(e) for e in pth]
                lines.append("      assert!(text3_is(%s, p.as_slice(), %d, %s)); }" % (lit(text), prop, lit(want)))
        lines += ["}", ""]
    # (Wave 61) Box3: flexbox, grid lines, tables, outline, logical and other properties.
    rngx = random.Random(62)
    for t in range(4):
        lines += ["#[test]", "#[partial]", "fn box3_x3_%d() {" % t]
        for _ in range(8): box3_lines(rngx, lines, None, xdeclarations)
        lines += ["}", ""]
    with open(os.path.join(HERE, "..", "src", "model_tests.rt"), "w") as f:
        f.write("\n".join(lines))

def compound_for(rng, e):
    tag, eid, cls, attrs, index = e
    opts = [tag.decode(), "*", ":nth-child(%s)" % rng.choice(["odd", "even", "%d" % (index + 1), "2n", "-n+2", "n+2"]),
            ":first-child", ":last-child", ":only-child", ":nth-last-child(%s)" % rng.choice(["odd", "1", "2", "-n+2"]), ":not(%s)" % rng.choice(["p", "a", ".x", "em, li"]),
            "div", "p"]
    opts += ["." + c.decode() for c in cls]
    if attrs:
        a, v = rng.choice(attrs)
        if v and all(32 < c < 127 and chr(c).isalnum() for c in v):
            opts += ["[%s^=%s]" % (a.decode(), v[:1].decode()), "[%s$=%s]" % (a.decode(), v[-1:].decode()),
                     "[%s*=%s]" % (a.decode(), v.decode()), "[%s|=%s]" % (a.decode(), v.decode())]
    return "".join(rng.sample(opts, rng.randint(1, 2))) if rng.random() < 0.3 else rng.choice(opts)

def near_selector(rng, p, k):
    """A selector for p[0] built from the path and its kin: an ancestor or a sibling before."""
    out = compound_for(rng, p[0])
    if rng.random() < 0.2: out = ":root" if len(p) == 1 else out + ":root"
    if k and k[0][0] and rng.random() < 0.6:
        b = k[0][0]
        sib = rng.choice(b) if rng.random() < 0.5 else b[0]
        return compound_for(rng, sib) + rng.choice([" + ", " ~ ", "+", "~"]) + out
    if len(p) > 1 and rng.random() < 0.6:
        return compound_for(rng, rng.choice(p[1:])) + rng.choice([" ", " > "]) + out
    return out

def rule_for_path(rng):
    sel = rng.choice(["p", "a", "em", "div", "li", "ul", "*", ".x", ".Y", "#main", "#M", "[href]", "a:link",
                      ":first-child", "[lang=en]", "[data-x~=b]", "div p", "ul > li", "p em", "li a", "a:hover"])
    if rng.random() < 0.3: sel += rng.choice([" ", " > "]) + rng.choice(["em", "a", "p", ".big", "*"])
    if rng.random() < 0.3:
        if rng.random() < 0.5: sel = rng.choice(["*", "p", "a", "li", "em"])
        sel += rng.choice(["::before", "::after"])
        return (sel + " { content: " + rng.choice(VALUES["content"]) + "; " + declarations(rng) + " }").encode()
    return (sel + " { " + declarations(rng) + " }").encode()

VNAMES = ["--c", "--d", "--e", "--cyc", "--cyc2", "--Big"]

def vvalue(rng):
    return rng.choice(["red", "#0f0", "bold", "italic", "12px", "underline", "none", "\"t\"", "var(--c)", "var(--d, blue)",
                       "var(--cyc)", "var(--cyc2, 1em)", "var(--nope)", "var(--nope, var(--e))", "x var(--c) y", "var(--c",
                       " ", "inherit", "var(--Big)", "var(--big, lime)"])

def vdeclarations(rng):
    out = []
    for _ in range(rng.randint(0, 5)):
        if rng.random() < 0.5:
            d = rng.choice(VNAMES) + rng.choice([":", ": "]) + vvalue(rng)
        else:
            pr = rng.choice(["color", "background-color", "font-weight", "font-style", "text-decoration", "margin-left",
                             "font", "padding", "display", "font-size"])
            d = pr + ": " + rng.choice([vvalue(rng), value_for(rng, pr)])
        if rng.random() < 0.15: d += rng.choice([" !important", "!important"])
        out.append(d)
    return "; ".join(out)

def rule_for_vars(rng):
    sel = rng.choice(["p", "a", "em", "div", "li", "ul", "*", ".x", "#main", ":root", "html", "div p", "ul > li", "p em"])
    if rng.random() < 0.25:
        sel = rng.choice(["*", "p", "a", "li", "em"]) + rng.choice(["::before", "::after"])
        return (sel + " { content: " + rng.choice(["var(--c)", "var(--nope, \"n\")", "\"a\" var(--d)", "var(--cyc)", "\"k\""]) + "; "
                + vdeclarations(rng) + " }").encode()
    return (sel + " { " + vdeclarations(rng) + " }").encode()

BLENS = ["0", "1px", "-2px", "1.5em", "2rem", "50%", "12pt", "1in", "3mm", "10vw", "5vh", "1ex", "auto", "none",
         "thin", "thick", "-0.25em", "007.129px", "5", "1e3px", "calc(1px)", "1px 2px", "1px 2px 3px", "1px 2px 3px 4px",
         "inherit", "initial", "unset", "var(--l)", "var(--w, 3px)"]
BPROPS = ["width", "height", "min-width", "max-width", "min-height", "max-height", "margin", "margin-top", "margin-left",
          "margin-right", "margin-bottom", "padding", "padding-left", "padding-top", "border-width", "border-top-width",
          "border-left-width"]

def bvalue(rng, pr):
    if pr.startswith("border") and not pr.endswith("width") and not pr.endswith("radius"):
        parts = rng.sample(["1px", "thick", "solid", "dashed", "none", "hidden", "double", "red", "#00f", "currentcolor",
                            "medium", "0", "50%", "inherit", "wavy"], rng.randint(1, 4))
        return " ".join(parts)
    if pr == "box-sizing": return rng.choice(["border-box", "content-box", "padding-box", "inherit"])
    if pr == "display": return rng.choice(["block", "inline", "inline-block", "none", "list-item", "table-cell", "flex",
                                           "contents", "run-in", "unset"])
    if pr == "color": return rng.choice(["red", "blue", "inherit"])
    if pr == "font-size": return rng.choice(["20px", "2em", "small", "larger", "smaller", "150%", "1.2rem", "xx-large",
                                             "-1px", "medium", "inherit", "initial", "3vw", "0", "x"])
    if pr == "text-indent": return rng.choice(["2em", "-10px", "5%", "0", "auto", "inherit"])
    if pr == "vertical-align": return rng.choice(["middle", "sub", "-2px", "10%", "top", "text-bottom", "x", "1em"])
    if pr == "overflow": return rng.choice(["hidden", "auto", "visible", "scroll", "clip", "hidden auto", "inherit"])
    if pr in ("float", "clear"): return rng.choice(["left", "right", "none", "both", "inherit", "start"])
    if pr == "position": return rng.choice(["static", "relative", "absolute", "fixed", "sticky", "center"])
    if pr in ("top", "left", "right", "bottom"): return rng.choice(["0", "-5px", "10%", "auto", "1.5em", "x"])
    if pr == "z-index": return rng.choice(["auto", "3", "-1", "+7", "1.5", "100000", "1px"])
    if pr == "opacity": return rng.choice(["0.5", "50%", "1", "2", "-1", "0", ".25", "1px"])
    if pr.endswith("radius"): return rng.choice(["4px", "50%", "1px 2px", "1px 2px 3px 4px", "-1px", "1em / 2em", "0"])
    if pr == "cursor": return rng.choice(["pointer", "default"])
    if pr == "line-height": return rng.choice(["normal", "1.5", "150%", "20px", "2em", "-1", "0", "inherit", "1.25rem"])
    if pr == "font-family": return rng.choice(["serif", "Arial, sans-serif", "'Courier New', monospace", "\"Times\"",
                                               "Foo, Bar", "inherit", "MONOSPACE", "a , cursive"])
    if pr == "font": return rng.choice(["12px serif", "bold 1.5em/2 Arial, sans-serif", "italic small-caps 700 large/120% x",
                                        "16px", "inherit", "caption", "bold", "normal normal 10px/normal monospace",
                                        "2em/1x serif", "smaller 'Menlo'"])
    return rng.choice(BLENS)

def bdeclarations(rng):
    out = []
    for _ in range(rng.randint(0, 5)):
        r = rng.random()
        if r < 0.1:
            out.append(rng.choice(["--l", "--w"]) + ": " + rng.choice(["4px", "1em", "auto", "x", "-3px"]))
            continue
        pr = rng.choice(BPROPS + ["border", "border-top", "border-left", "border-style", "border-color", "border-top-style",
                                  "border-right-color", "box-sizing", "display", "color", "font-size", "font-size",
                                  "line-height", "font-family", "font", "text-indent", "vertical-align", "overflow",
                                  "float", "clear", "position", "top", "left", "right", "bottom", "z-index",
                                  "opacity", "border-radius", "border-top-left-radius", "border-bottom-right-radius",
                                  "cursor"])
        d = pr + ": " + bvalue(rng, pr)
        if rng.random() < 0.15: d += " !important"
        out.append(d)
    return "; ".join(out)

UA_TAGS = [b"h1", b"h2", b"h3", b"h4", b"h5", b"h6", b"p", b"ul", b"ol", b"li", b"pre", b"code", b"blockquote", b"hr",
           b"td", b"th", b"table", b"small", b"big", b"a", b"b", b"em", b"span", b"div", b"head", b"title", b"input",
           b"fieldset", b"dd", b"mark", b"center", b"sub"]

def ua_path(rng):
    out = []
    n = rng.randint(1, 4)
    for i in range(n):
        tag = rng.choice(UA_TAGS) if i < n - 2 else (b"body" if i == n - 2 else b"html")
        attrs = [(b"href", b"x")] if tag == b"a" and rng.random() < 0.7 else []
        if rng.random() < 0.1: attrs.append((b"hidden", b""))
        out.append((tag, b"", [b"x"] if rng.random() < 0.3 else [], attrs, rng.randint(0, 2)))
    return out

def rule_for_box(rng):
    sel = rng.choice(["p", "a", "em", "div", "li", "ul", "*", ".x", "#main", ":root", "html", "div p", "ul > li", "p em"])
    return (sel + " { " + bdeclarations(rng) + " }").encode()

def box_nums(b):
    s = b["base"]
    out = [s[f] for f in m.FIELDS] + [b["display"]]
    for f in ["width", "height", "min_width", "max_width", "min_height", "max_height", "margin_top", "margin_right",
              "margin_bottom", "margin_left", "padding_top", "padding_right", "padding_bottom", "padding_left"]:
        k, n, v = b[f]
        out += [k, 1 if n else 0, v]
    out += [b[f] for f in ["style_top", "style_right", "style_bottom", "style_left", "border_top", "border_right",
                           "border_bottom", "border_left", "colour_top", "colour_right", "colour_bottom", "colour_left",
                           "box_sizing", "font_size", "root_size"]]
    k, n, v = b["line_height"]
    out += [k, 1 if n else 0, v, b["font_family"]]
    for f in ["text_indent", "vertical_align", "overflow", "float_side", "clear_side", "position", "pos_top",
              "pos_right", "pos_bottom", "pos_left", "z_index", "opacity", "radius_tl", "radius_tr", "radius_br",
              "radius_bl"]:
        v = b[f]
        out += [v[0], 1 if v[1] else 0, v[2]] if isinstance(v, tuple) else [v]
    return out

PSEUDO5 = ["hover", "focus", "focus-visible", "focus-within", "active", "target", "visited", "empty", "enabled",
           "required", "optional", "placeholder-shown", "any-link", "link", "HOVER", "is(p, .x)", "where(#main, a)",
           "is(a b, em)", "is()", "where(.x.Y)", "is(:hover, [href])", "nth-child(2n+1 of .x)", "nth-child(odd of p, a)",
           "nth-child(1 OF li)", "nth-child(2n of)", "nth-child(-n+2 of :not(p))", "not(:is(p))", "is(:not(p))",
           "nth-child(n of *)", "checked", "disabled", "first-child", "not(.x)"]

def simple5(rng):
    k = rng.randrange(7)
    if k == 0: return rng.choice(["p", "a", "em", "li", "input", "textarea", "button"])
    if k == 1: return "." + rng.choice(["x", "Y"])
    if k <= 4: return ":" + rng.choice(PSEUDO5)
    if k == 5: return rng.choice(["::placeholder", "::selection", "::marker", ":marker"]) if rng.random() < 0.2 else ":hover"
    op = rng.choice(["=", "^=", "$=", "*=", "~=", "|="])
    return "[" + rng.choice(["type", "lang", "data-x"]) + op + rng.choice(['"TEXT"', '"en"', '"a"', "x"]) + rng.choice([" i", " I", "i", " s", "", " i i"]) + "]"

def selector5(rng):
    out = "".join(simple5(rng) for _ in range(rng.randint(1, 3)))
    for _ in range(rng.randint(0, 2)):
        out += rng.choice([" ", " > ", " + ", " ~ "]) + "".join(simple5(rng) for _ in range(rng.randint(1, 2)))
    return out

def element5(rng, index):
    attrs = []
    for a in rng.sample(["type", "lang", "placeholder", "value", "required", "disabled", "href"], rng.randint(0, 3)):
        attrs.append((a.encode(), rng.choice(["text", "TEXT", "en", "En-us", "", "a"]).encode()))
    for k in rng.sample(range(8), rng.randint(0, 2)):
        attrs.append((bytes([0, k]), b""))
    cls = [c.encode() for c in rng.sample(["x", "Y"], rng.randint(0, 2))]
    return (rng.choice(["p", "a", "em", "li", "input", "textarea", "button"]).encode(), b"", cls, attrs, index)

def path5(rng):
    return [element5(rng, rng.randint(0, 2)) for _ in range(rng.randint(1, 4))]

def kin5(rng, p):
    """Full kin for the first element (all its siblings before it), so that nth-child(of S) can match."""
    out = []
    for j, e in enumerate(p[:rng.randint(0, len(p))]):
        idx = e[4]
        before = [element5(rng, idx - 1 - i) for i in range(idx if rng.random() < 0.8 else rng.randint(0, idx))]
        out.append((before, rng.choice([0, idx + 1, idx + 2])))
    return out

MPARTS = ["1px", "2em", "10%", "50%", "1rem", "3vw", "2vh", "5vmin", "1vmax", "-4px", "0", "1.5", "2", "var(--l)",
          "x", "auto", "100%"]

def mexpr(rng, d=0):
    r = rng.random()
    if d >= 2 or r < 0.35: return rng.choice(MPARTS)
    if r < 0.6:
        return "calc(%s %s %s)" % (mexpr(rng, d + 1), rng.choice(["+", "-", "*", "/"]), mexpr(rng, d + 1))
    if r < 0.85:
        return "%s(%s)" % (rng.choice(["min", "max"]), ", ".join(mexpr(rng, d + 1) for _ in range(rng.randint(1, 3))))
    return "clamp(%s, %s, %s)" % (mexpr(rng, d + 1), mexpr(rng, d + 1), mexpr(rng, d + 1))

MPROPS = ["width", "height", "min-width", "max-width", "min-height", "max-height", "margin", "margin-top",
          "margin-left", "padding", "padding-right", "border-width", "border-top-width", "font-size", "line-height",
          "text-indent", "vertical-align", "top", "left", "inset", "border-radius", "border-top-left-radius"]

def mdeclarations(rng):
    out = []
    for _ in range(rng.randint(1, 4)):
        if rng.random() < 0.25:
            out.append(bdeclarations(rng))
            continue
        pr = rng.choice(MPROPS)
        v = " ".join(mexpr(rng) for _ in range(rng.randint(1, 2 if pr in ("margin", "padding", "border-radius") else 1)))
        if rng.random() < 0.1: v += " !important"
        out.append(pr + ": " + v)
    return "; ".join(x for x in out if x)

def box3_nums(b):
    s = dict(b["base"])
    for f, v in list(s.items()):
        if isinstance(v, tuple) and len(v) == 5: s[f] = v[:3]
    out = box_nums(s)
    for f in ["width", "height", "min_width", "max_width", "min_height", "max_height", "margin_top", "margin_right",
              "margin_bottom", "margin_left", "padding_top", "padding_right", "padding_bottom", "padding_left",
              "line_height", "text_indent", "vertical_align", "pos_top", "pos_right", "pos_bottom", "pos_left",
              "z_index", "radius_tl", "radius_tr", "radius_br", "radius_bl"]:
        v = b["base"][f]
        out += [v[3], 1 if v[4] else 0] if len(v) == 5 else [0, 0]
    import gen_x3 as X
    for st, fs in X.FIELDS.items():
        for f, p, how, inh, ini in fs:
            v = b[X.LOW[st]][f]
            out += [v[0], 1 if v[1] else 0, v[2], v[3], 1 if v[4] else 0] if how == "l" else [v]
    return out

def shadow_one(rng):
    parts = [rng.choice(["1px", "0", "2em", "-3px", "4px", "1rem", "5%", "x"]) for _ in range(rng.choice([1, 2, 2, 3, 4, 5]))]
    if rng.random() < 0.5: parts.insert(rng.randint(0, len(parts)), rng.choice(["red", "#fff", "currentcolor", "rgba(0, 0, 0, 0.5)", "blue"]))
    if rng.random() < 0.3: parts.insert(rng.randint(0, len(parts)), "inset")
    return " ".join(parts)

def shadow_text(rng):
    if rng.random() < 0.1: return "none"
    t = ", ".join(shadow_one(rng) for _ in range(rng.randint(1, 3)))
    return t + (" !important" if rng.random() < 0.1 else "")

def grad_text(rng):
    k = rng.choice(["linear-gradient", "radial-gradient", "repeating-linear-gradient", "repeating-radial-gradient"])
    args = []
    if rng.random() < 0.5: args.append(rng.choice(["to right", "to top left", "45deg", "0.25turn", "to left right", "circle", "-10deg"]))
    for _ in range(rng.randint(1, 3)):
        args.append(rng.choice(["red", "blue", "#00ff00", "transparent", "currentcolor"]) + rng.choice(["", " 10%", " 2em", " 0", " x"]))
    return "%s(%s)" % (k, ", ".join(args))

def bg_layer_text(rng):
    parts = []
    for _ in range(rng.randint(1, 4)):
        parts.append(rng.choice([grad_text(rng), "url(a.png)", "none", "no-repeat", "repeat-x", "fixed", "local", "border-box",
                                 "content-box", "center", "top", "10px", "50%", "/", "cover", "red", "#123", "bogus"]))
    return " ".join(parts)

def bg_text(rng):
    return ", ".join(bg_layer_text(rng) for _ in range(rng.randint(1, 3)))

def shadow_nums(l):
    if l is None: return [9999]
    out = [len(l)]
    for sh in l: out += [1 if sh[0] else 0] + list(sh[1:])
    return out

def bytes_nums(b): return [len(b)] + list(b)

def layer_nums(l):
    if l is None: return [9999]
    out = [len(l)]
    for L in l:
        out += [L["kind"], L["dir"], L["repeat"], L["attach"], L["origin"], L["clip"], L["ck"], L["col"]] + bytes_nums(L["url"])
        out.append(len(L["stops"]))
        for st in L["stops"]: out += [st[0], st[1], 1 if st[2] else 0, st[3]]
        out.append(len(L["rest"]))
        for w in L["rest"]: out += bytes_nums(w)
    return out

def xword(rng):
    import gen_x3 as X
    r = rng.random()
    if r < 0.3:
        t = rng.choice(list(X.TABLES.values()))
        return rng.choice(t)
    if r < 0.4: return rng.choice(["inherit", "initial", "unset", "/", "/", "span", "auto", "none", "content", "normal"])
    if r < 0.5: return rng.choice(["thin", "solid", "dashed", "red", "currentcolor", "pre", "pre-wrap", "-webkit-box"])
    if r < 0.6: return mexpr(rng)
    return rng.choice(["0", "1", "2", "3", "-1", "-2", "1000", "1.5", "0.5", "16", "9", "10px", "2em", "5%", "-3px",
                       "1rem", "3vw", "0%", "12.25px", "x"])

def xdeclarations(rng):
    import gen_x3 as X
    names = [n for n, c in X.names_table()]
    out = []
    for _ in range(rng.randint(1, 5)):
        if rng.random() < 0.15:
            out.append(mdeclarations(rng))
            continue
        pr = rng.choice(names)
        v = " ".join(xword(rng) for _ in range(rng.choice([1, 1, 1, 2, 2, 3, 4, 5])))
        if rng.random() < 0.1: v = "var(--l)" if rng.random() < 0.5 else v + " var(--l)"
        if rng.random() < 0.1: v += " !important"
        out.append(pr + ": " + v)
    if rng.random() < 0.3: out.append("--l: " + xword(rng))
    return "; ".join(x for x in out if x)

def box3_lines(rng, lines, ua_rules=None, decls=None):
    if decls is None: decls = mdeclarations
    if ua_rules is None:
        ua = b"\n".join(rule_for_box(rng) for _ in range(rng.randint(0, 2)))
        uar = m.parse_b3w(ua, 1008)
    else:
        uar = ua_rules
    text = b"\n".join(("%s { %s }" % (rng.choice(["p", "div", "*", "html", "div p", ".x", ":root"]), decls(rng))).encode()
                      for _ in range(rng.randint(1, 5)))
    p = path(rng) if ua_rules is None else ua_path(rng)
    inline = decls(rng).encode() if rng.random() < 0.5 else b""
    vw, vh = (rng.choice([(1008, 700), (320, 480), (0, 0)]) if ua_rules is None else (1008, 700))
    sh = [uar, m.parse_b3w(text, 1008)]
    st, env = m.initial_box3(vw, vh), []
    for k in range(len(p) - 1, 0, -1):
        env = m.env_k(sh, p[k:], [], [], [], env)
        st = m.computed_box3(sh, p[k:], [], [], [], st, env)
    d, its = m.parse_inline_b3(inline)
    env = m.env_k(sh, p, [], its, d, env)
    st = m.computed_box3(sh, p, [], its, d, st, env)
    want = ", ".join("%d" % v for v in box3_nums(st))
    lines.append("    let mut p = Vec::new();")
    lines += ["    p.push(%s);" % el_lit(e) for e in p]
    if ua_rules is None:
        lines.append("    assert!(boxes3_are(%s, %s, p.as_slice(), %s, %d, %d, &[%s]));" % (lit(ua), lit(text), lit(inline), vw, vh, want))
    else:
        lines.append("    assert!(ua_boxes3_are(%s, p.as_slice(), %s, &[%s]));" % (lit(text), lit(inline), want))

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--check":
        check(int(sys.argv[2]))
    else:
        main()
