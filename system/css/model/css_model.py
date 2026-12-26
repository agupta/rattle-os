"""A Python model of the css crate's specs (specs/*.antt), written from the specs, function by
function, to cross-check the crate on generated sheets and paths (gen_tests.py). Bytes are
`bytes`; a selector is a list of (comb, [simple]) parts; a simple is a tuple whose first item is
its kind; a declaration is (prop, kind, value, important); a rule is ([selector], [decl])."""

# ---- Bytes.antt

def is_ws(c): return c in (9, 10, 12, 13, 32)
def is_digit(c): return 48 <= c <= 57
def is_letter(c): return 65 <= c <= 90 or 97 <= c <= 122
def lower(c): return c + 32 if 65 <= c <= 90 else c
def lows(l): return bytes(lower(c) for c in l)
def is_start(c): return is_letter(c) or c == 95 or c >= 128
def is_name(c): return is_start(c) or is_digit(c) or c == 45

def ident_ok(l):
    if len(l) == 0 or not all(is_name(c) for c in l):
        return False
    c = l[0]
    return is_start(c) or (c == 45 and len(l) >= 2 and (is_start(l[1]) or l[1] == 45))

def hex_val(c):
    if is_digit(c): return c - 48
    if 97 <= c <= 102: return c - 87
    if 65 <= c <= 70: return c - 55
    return 16

def byte(l, i): return l[i] if i < len(l) else 0
def inc(n): return n + 1 if n < 4294967295 else n

def words(l):
    out, cur, depth = [], bytearray(), 0
    def end():
        nonlocal cur
        if cur:
            out.append(bytes(cur)); cur = bytearray()
    for c0 in l:
        c = lower(c0)
        if depth == 0:
            if is_ws(c): end()
            elif c in (33, 44): end(); out.append(bytes([c]))
            elif c == 40: cur.append(c); depth = 1
            else: cur.append(c)
        else:
            if c == 40: cur.append(c); depth = inc(depth)
            elif c == 41: cur.append(c); depth -= 1
            else: cur.append(c)
    end()
    return out

def _tokens(l):
    out, cur = [], bytearray()
    for c in l:
        if is_ws(c):
            if cur: out.append(bytes(cur)); cur = bytearray()
        else:
            cur.append(c)
    if cur: out.append(bytes(cur))
    return out

# ---- Value.antt

PROPS = {b"color": 0, b"background-color": 1, b"font-weight": 2, b"font-style": 3, b"text-decoration": 4,
         b"text-decoration-line": 4, b"text-align": 5, b"display": 6, b"white-space": 7, b"margin-left": 8,
         b"padding-left": 9, b"font-size": 10, b"background": 11, b"margin": 12, b"padding": 13, b"font": 14,
         b"text-transform": 15, b"visibility": 16, b"list-style-type": 17, b"margin-top": 18, b"margin-bottom": 19,
         b"list-style": 21}
INHERITED = {0, 2, 3, 5, 7, 10, 15, 16, 17}
TRANSFORM = {b"none": 0, b"uppercase": 1, b"lowercase": 2, b"capitalize": 3}
VIS = {b"visible": 0, b"hidden": 1, b"collapse": 1}
LST = {b"disc": 0, b"circle": 0, b"square": 0, b"decimal": 1, b"decimal-leading-zero": 1, b"lower-roman": 1,
       b"upper-roman": 1, b"lower-alpha": 1, b"upper-alpha": 1, b"lower-latin": 1, b"upper-latin": 1,
       b"lower-greek": 1, b"none": 2}
WEIGHT = {b"normal": 400, b"bold": 700}
STYLE = {b"normal": 0, b"italic": 1, b"oblique": 2}
ALIGN = {b"left": 0, b"start": 0, b"right": 1, b"end": 1, b"center": 2, b"justify": 3}
DISPLAY = {b"inline": 0, b"block": 1, b"list-item": 2, b"none": 3, b"inline-block": 0, b"flex": 1, b"grid": 1,
           b"table": 1, b"inline-flex": 0, b"inline-grid": 0, b"flow-root": 1, b"contents": 0, b"inline-table": 0}
WS = {b"normal": 0, b"nowrap": 2, b"pre-line": 4, b"pre": 1, b"pre-wrap": 3, b"break-spaces": 3}
SIZE = {b"xx-small": 0, b"x-small": 1, b"small": 2, b"medium": 3, b"large": 4, b"x-large": 5, b"xx-large": 6,
        b"xxx-large": 7, b"smaller": 8, b"larger": 9}
LINE = {b"underline": 1, b"overline": 2, b"line-through": 4}
DECO_STYLE = {b"solid", b"double", b"dotted", b"dashed", b"wavy"}
from colours import NAMED
COLOURS = dict(NAMED)
OPAQUE = 0xff000000

def wide(p, ws):
    if len(ws) != 1: return None
    w = ws[0]
    if w == b"inherit": return (1, 0)
    if w == b"initial": return (2, 0)
    if w == b"unset": return (1 if p in INHERITED else 2, 0)
    return None

def digit_in(n, d): return 99999 if n >= 10000 else min(n * 10 + d, 99999)

def num(w):
    stage, neg, i, f1, unit = 0, False, 0, 0, bytearray()
    for c in w:
        if stage == 0 and c == 43: stage = 1
        elif stage == 0 and c == 45: stage, neg = 1, True
        elif stage <= 2 and is_digit(c): stage, i = 2, digit_in(i, c - 48)
        elif stage <= 2 and c == 46: stage = 3
        elif stage == 3 and is_digit(c): stage, f1 = 4, c - 48
        elif stage == 4 and is_digit(c): pass
        elif stage in (2, 4, 5) and (is_letter(c) or c == 37): stage = 5; unit.append(c)
        else: stage = 6
    return stage, neg, i, f1, bytes(unit)

def num_ok(n): return n[0] in (2, 4, 5)
def cap(n): return min(n, 9999)

def px_of(n):
    _, _, i, f1, u = n
    if u == b"px": return cap(i)
    if u in (b"em", b"rem"): return cap(i * 16 + f1 * 16 // 10)
    if u == b"pt": return cap(i * 4 // 3)
    if u == b"" and i == 0 and f1 == 0: return 0
    return None

def margin_word(w):
    if w == b"auto": return 0
    n = num(w)
    if not num_ok(n): return None
    v = px_of(n)
    return None if v is None else (0 if n[1] else v)

def padding_word(w):
    n = num(w)
    if not num_ok(n): return None
    v = px_of(n)
    if v is None: return None
    return None if n[1] and v > 0 else v

def len_word(pad, w): return padding_word(w) if pad else margin_word(w)

def class_of_px(px):
    for lim, k in ((9, 0), (11, 1), (14, 2), (17, 3), (21, 4), (28, 5), (40, 6)):
        if px <= lim: return k
    return 7

def rel(pct): return (0, 9) if pct >= 120 else ((0, 8) if pct <= 85 else (1, 0))

def size_n(n):
    if not (num_ok(n) and not n[1]): return None
    if n[4] == b"em": return rel(n[2] * 100 + n[3] * 10)
    if n[4] == b"%": return rel(n[2])
    px = px_of(n)
    return None if px is None else (0, class_of_px(px))

def size_word(w):
    if w in SIZE: return (0, SIZE[w])
    return size_n(num(w))

def weight_word(w):
    if w in WEIGHT: return WEIGHT[w]
    if len(w) == 3 and 49 <= w[0] <= 57 and w[1] == 48 and w[2] == 48: return (w[0] - 48) * 100
    return None

def mixc(c, p, a): return min((c * a + p * (255 - a) + 127) // 255, 255)

def over(c, a):
    """Composite c (0xRRGGBB in its low bits) with alpha a over the page background 0x101418."""
    if a == 0: return 0
    return OPAQUE + mixc(c >> 16 & 255, 16, a) * 65536 + mixc(c >> 8 & 255, 20, a) * 256 + mixc(c & 255, 24, a)

def alpha_word(w):
    st, i, f, n, seen = 0, 0, 0, 0, 0
    for c in w:
        if st == 0 and is_digit(c): i, seen = digit_in(i, c - 48), 1
        elif st == 0 and c == 46: st = 1
        elif st == 1 and is_digit(c):
            if n < 3: f, n = f * 10 + c - 48, n + 1
            seen = 1
        elif st <= 1 and c == 37: st = 2
        else: st = 3
    if seen == 0 or st == 3: return None
    t = min(i, 1000) * 1000 + f * 10 ** (3 - n) if n else min(i, 1000) * 1000
    if st == 2: t //= 100
    return (min(t, 1000) * 255 + 500) // 1000

def hash_colour(h):
    if not all(hex_val(c) < 16 for c in h): return None
    if len(h) == 3: return OPAQUE + sum(hex_val(h[i]) * 17 << (8 * (2 - i)) for i in range(3))
    if len(h) == 6: return OPAQUE + int(h.decode(), 16)
    if len(h) == 4: return over(sum(hex_val(h[i]) * 17 << (8 * (2 - i)) for i in range(3)), hex_val(h[3]) * 17)
    if len(h) == 8: return over(int(h[:6].decode(), 16), int(h[6:].decode(), 16))
    return None

def hsl_rgb(h, s, l):
    a = s * min(l, 100 - l)
    def ch(n):
        k = (n * 30 + h) % 360
        if k < 90: f = l * 30000 + a * min(90 - k, 30) * 10
        elif k > 270: f = l * 30000 + a * min(k - 270, 30) * 10
        else: f = l * 30000 - a * min(k - 90, 270 - k, 30) * 10
        return min((255 * f + 1500000) // 3000000, 255)
    return OPAQUE + ch(0) * 65536 + ch(8) * 256 + ch(4)

def hsl3(h, s, l):
    nh, ns, nl = num(h), num(s), num(l)
    if not (num_ok(nh) and nh[4] in (b"", b"deg")): return None
    x = (360 - nh[2] % 360) % 360 if nh[1] else nh[2] % 360
    ps = []
    for n in (ns, nl):
        if not (num_ok(n) and not n[1] and n[4] == b"%"): return None
        ps.append(min(n[2], 100))
    return hsl_rgb(x, ps[0], ps[1])

def channel(c):
    if len(c) > 0 and all(is_digit(x) for x in c): return min(dec(c), 255)
    if len(c) > 1 and c[-1] == 37 and all(is_digit(x) for x in c[:-1]):
        return (min(dec(c[:-1]), 100) * 255 + 50) // 100
    return None

def dec(l):
    n = 0
    for c in l: n = digit_in(n, max(c - 48, 0))
    return n

def rgb3(r, g, b):
    x, y, z = channel(r), channel(g), channel(b)
    if x is None or y is None or z is None: return None
    return OPAQUE + x * 65536 + y * 256 + z

def col_args(hsl, a):
    def col(x, y, z, al):
        c = hsl3(x, y, z) if hsl else rgb3(x, y, z)
        if c is None or al is None: return None
        return over(c, al)
    if len(a) == 5 and a[1] == b"," and a[3] == b",": return col(a[0], a[2], a[4], 255)
    if len(a) == 7 and a[1] == b"," and a[3] == b"," and a[5] == b",": return col(a[0], a[2], a[4], alpha_word(a[6]))
    if len(a) == 3: return col(a[0], a[1], a[2], 255)
    if len(a) == 5 and a[3] == b"/": return col(a[0], a[1], a[2], alpha_word(a[4]))
    return None

def colour(w):
    if byte(w, 0) == 35: return hash_colour(w[1:])
    for name, hsl in ((b"rgb(", False), (b"rgba(", False), (b"hsl(", True), (b"hsla(", True)):
        if w.startswith(name):
            n = len(name)
            if len(w) >= n + 1 and w[-1] == 41: return col_args(hsl, words(w[n:len(w) - 1]))
            return None
    if w == b"transparent": return 0
    return OPAQUE + COLOURS[w] if w in COLOURS else None

def has_bit(v, b): return (v // b) % 2 == 1

def deco(ws):
    lines, none, bad = 0, False, False
    for w in ws:
        if w in LINE:
            b = LINE[w]
            if has_bit(lines, b): bad = True
            else: lines += b
        elif w == b"none":
            if none: bad = True
            else: none = True
        elif w in DECO_STYLE or colour(w) is not None: pass
        else: bad = True
    if len(ws) == 0 or bad or (none and lines > 0): return None
    return (0, lines)

def val0(v): return None if v is None else (0, v)

def long1(p, w):
    if p in (0, 1): return (3, 0) if w == b"currentcolor" else val0(colour(w))
    if p == 2: return val0(weight_word(w))
    if p == 3: return val0(STYLE.get(w))
    if p == 5: return val0(ALIGN.get(w))
    if p == 6: return val0(DISPLAY.get(w))
    if p == 7: return val0(WS.get(w))
    if p == 8: return val0(margin_word(w))
    if p == 9: return val0(padding_word(w))
    if p == 15: return val0(TRANSFORM.get(w))
    if p == 16: return val0(VIS.get(w))
    if p == 17: return val0(LST.get(w))
    if p in (18, 19): return val0(margin_word(w))
    return size_word(w)

def long(p, ws):
    if p == 4: return deco(ws)
    return long1(p, ws[0]) if len(ws) == 1 else None

def background(ws):
    n, c = 0, 0
    for w in ws:
        v = colour(w)
        if v is not None: n, c = min(n + 1, 2), v
    if len(ws) == 0 or n >= 2: return None
    return (0, c)

def box_at(pad, ws, i):
    if 1 <= len(ws) <= 4 and all(len_word(pad, w) is not None for w in ws):
        return val0(len_word(pad, ws[i]))
    return None

def box(pad, ws):
    return box_at(pad, ws, 3 if len(ws) == 4 else (0 if len(ws) == 1 else 1))

def list_style(ws):
    if not ws: return None
    for w in ws:
        if w in LST: return (0, LST[w])
    return (0, 0)

def before_slash(w):
    i = w.find(b"/")
    return w if i < 0 else w[:i]

def font_pre(ws, st, wt):
    for i, w in enumerate(ws):
        if w in (b"normal", b"small-caps"): continue
        if w == b"italic": st = 1; continue
        if w == b"oblique": st = 2; continue
        v = weight_word(w)
        if v is not None: wt = v; continue
        kv = size_word(before_slash(w))
        if kv is None or i + 1 == len(ws): return None
        return (st, wt, kv[0], kv[1])
    return None

SYSTEM = {b"caption", b"icon", b"menu", b"message-box", b"small-caption", b"status-bar"}

def font(ws):
    if (ws[0] if ws else b"") in SYSTEM: return None
    return font_pre(ws, 0, 400)

def opt_or(a, b): return a if a is not None else b

def expand(c, ws, imp):
    def one(p, v): return [] if v is None else [(p, v[0], v[1], imp)]
    if c < 11 or 15 <= c < 20: return one(c, opt_or(wide(c, ws), long(c, ws)))
    if c == 11: return one(1, opt_or(wide(1, ws), background(ws)))
    if c == 12:
        return (one(8, opt_or(wide(8, ws), box(False, ws))) + one(18, opt_or(wide(18, ws), box_at(False, ws, 0)))
                + one(19, opt_or(wide(19, ws), box_at(False, ws, 2 if len(ws) >= 3 else 0))))
    if c == 21: return one(17, opt_or(wide(17, ws), list_style(ws)))
    if c == 13: return one(9, opt_or(wide(9, ws), box(True, ws)))
    kv = wide(3, ws)
    if kv is not None: return [(3, kv[0], kv[1], imp), (2, kv[0], kv[1], imp), (10, kv[0], kv[1], imp)]
    f = font(ws)
    if f is None: return []
    return [(3, 0, f[0], imp), (2, 0, f[1], imp), (10, f[2], f[3], imp)]

def decl_of(name, val):
    nws = words(name)
    if len(nws) != 1 or nws[0] not in PROPS: return []
    c = PROPS[nws[0]]
    ws = words(val)
    imp = len(ws) >= 2 and ws[-2] == b"!" and ws[-1] == b"important"
    body = ws[:-2] if imp else ws
    if b"!" in body: return []
    return expand(c, body, imp)

def utf8_of(c):
    if c == 0 or 0xD800 <= c <= 0xDFFF or c > 0x10FFFF: c = 0xFFFD
    return chr(c).encode("utf-8", "surrogatepass")

def content_val(v):
    """The text of a content value and whether it is important, or None (Value.antt, cv_step)."""
    mode, quote, text, cp, nd, word, strs, kw = 0, 0, b"", 0, 0, b"", False, False
    def fin_word():
        nonlocal kw, word, mode
        if word in (b"none", b"normal") and not strs and not kw: kw, word = True, b""
        else: mode = 6
    for b in v:
        if mode == 0:
            if is_ws(b): pass
            elif b in (34, 39) and not kw: mode, quote = 1, b
            elif b == 33: mode, word = 5, b""
            elif is_letter(b): mode, word = 4, bytes([lower(b)])
            else: mode = 6
        elif mode in (1, 3):
            if mode == 3:
                if hex_val(b) < 16 and nd < 6:
                    cp = min(cp * 16 + hex_val(b), 16777215); nd += 1; continue
                mode = 1; text += utf8_of(cp)
                if is_ws(b): continue
            if b == quote: mode, strs = 0, True
            elif b == 92: mode = 2
            elif b == 10: mode = 6
            else: text += bytes([b])
        elif mode == 2:
            if hex_val(b) < 16: mode, cp, nd = 3, hex_val(b), 1
            elif b == 10: mode = 1
            else: mode = 1; text += bytes([b])
        elif mode == 4:
            if is_letter(b) or b == 45: word += bytes([lower(b)])
            else:
                fin_word()
                if mode != 6:
                    mode = 0 if is_ws(b) else (5 if b == 33 else 6)
        elif mode == 5:
            if is_ws(b):
                if word: mode = 7
            elif is_letter(b): word += bytes([lower(b)])
            else: mode = 6
        elif mode == 7:
            if not is_ws(b): mode = 6
    if mode == 0: return (text, False) if strs or kw else None
    if mode == 4:
        return (text, False) if word in (b"none", b"normal") and not strs and not kw else None
    if mode in (5, 7) and word == b"important" and (strs or kw): return (text, True)
    return None

def is_content(name):
    nws = words(name)
    return len(nws) == 1 and nws[0] == b"content"

# ---- Select.antt

NEVER_SEL = ([(0, [("never",)], [], [])], 0)

class Sp:
    def __init__(self, out):
        self.out, self.parts, self.cur, self.comb, self.mode = out, [], [], 0, 0
        self.buf, self.aname, self.aop, self.q, self.depth = b"", b"", 0, 0, 0
        self.nots, self.elt, self.fname = [], 0, b""
        self.fns = []   # (wave 61) (k, an, a, bn, b, alts): 0 :is, 1 :where, 2 :nth-child(of S)

def cempty(s): return not s.cur and not s.nots and not s.fns

def push_part(s):
    if not cempty(s):
        s.parts = s.parts + [(s.comb, s.cur, s.nots, s.fns)]; s.cur = []; s.nots = []; s.fns = []

def end_sel(s):
    invalid = s.mode == 14 or (cempty(s) and s.comb >= 2)
    push_part(s)
    sel = NEVER_SEL if invalid or not s.parts else (s.parts, s.elt)
    n = Sp(s.out + [sel])
    s.__dict__.update(n.__dict__)

def go_bad(s):
    s.depth = 1 if 5 <= s.mode <= 13 else 0
    s.q = s.q if s.mode == 11 else 0
    s.mode = 14

def bad_step(s, b):
    if s.q > 0:
        if b == s.q: s.q = 0
    elif b in (34, 39): s.q = b
    elif b in (40, 91): s.depth = inc(s.depth)
    elif b in (41, 93) and s.depth > 0: s.depth -= 1
    elif b == 44 and s.depth == 0: end_sel(s)

def bad(s, b): go_bad(s); bad_step(s, b)

def comb_at(s, b, c):
    if not cempty(s): push_part(s); s.comb = c
    elif s.parts and s.comb == 1: s.comb = c
    else: bad(s, b)

def mode0(s, b):
    if s.elt > 0:
        if is_ws(b): pass
        elif b == 44: end_sel(s)
        else: bad(s, b)
    elif is_ws(b):
        if not cempty(s): push_part(s); s.comb = 1
    elif b == 62: comb_at(s, b, 2)
    elif b == 43: comb_at(s, b, 3)
    elif b == 126: comb_at(s, b, 4)
    elif b == 44: end_sel(s)
    elif is_name(b):
        if cempty(s): s.mode, s.buf = 1, bytes([lower(b)])
        else: bad(s, b)
    elif b == 42:
        if cempty(s): s.cur = [("any",)]
        else: bad(s, b)
    elif b == 46: s.mode, s.buf = 2, b""
    elif b == 35: s.mode, s.buf = 3, b""
    elif b == 58: s.mode, s.buf = 4, b""
    elif b == 91: s.mode, s.aname, s.buf, s.aop = 5, b"", b"", 0
    else: bad(s, b)

def again(s, b):
    if s.mode == 14: bad_step(s, b)
    else: mode0(s, b)

def fin_name(s):
    if ident_ok(s.buf):
        kind = {1: "tag", 2: "class", 3: "id"}[s.mode]
        s.cur = s.cur + [(kind, s.buf)]; s.buf = b""; s.mode = 0
    else:
        go_bad(s)

PSEUDO = {b"link": "link", b"first-child": "first", b"last-child": "last", b"only-child": "only", b"root": "root",
          b"checked": "checked", b"disabled": "disabled"}
STATES = [b"hover", b"focus", b"focus-visible", b"focus-within", b"active", b"target", b"visited", b"empty",
          b"enabled", b"required", b"optional", b"placeholder-shown", b"any-link"]
for _k, _n in enumerate(STATES): PSEUDO[_n] = ("state", _k)

def elt_of(n): return {b"before": 1, b"after": 2}.get(n, 0)
def elt_of2(n): return {b"before": 1, b"after": 2, b"placeholder": 3, b"selection": 4, b"marker": 5}.get(n, 0)

def set_elt(s, e):
    if cempty(s): s.cur = [("any",)]
    s.mode, s.elt = 0, e

def fin_pseudo(s):
    if ident_ok(s.buf):
        if elt_of(s.buf): set_elt(s, elt_of(s.buf))
        else:
            x = PSEUDO.get(s.buf, "never")
            s.cur = s.cur + [x if isinstance(x, tuple) else (x,)]; s.mode = 0
    else:
        go_bad(s)

def fin_pelt(s):
    if elt_of2(s.buf): set_elt(s, elt_of2(s.buf))
    else: go_bad(s)

def nth_of(b):
    t = bytes(lower(c) for c in b if not is_ws(c))
    if t == b"odd": return (False, 2, False, 1)
    if t == b"even": return (False, 2, False, 0)
    def digits(neg, d): return (neg, dec(d)) if d and all(is_digit(c) for c in d) else None
    def signed(t):
        if t[:1] == b"+": return digits(False, t[1:])
        if t[:1] == b"-": return digits(True, t[1:])
        return digits(False, t)
    if b"n" in t:
        k = t.index(b"n")
        ta, tb = t[:k], t[k + 1:]
        a = (False, 1) if ta in (b"", b"+") else ((True, 1) if ta == b"-" else signed(ta))
        bb = (False, 0) if tb == b"" else (signed(tb) if tb[:1] in (b"+", b"-") else None)
        if a is None or bb is None: return None
        return (a[0], a[1], bb[0], bb[1])
    bb = signed(t)
    return None if bb is None else (False, 0, bb[0], bb[1])

def fin_fn(s):
    if s.fname == b"nth-child":
        t = nth_of(s.buf)
        if t is None: go_bad(s)
        else: s.cur = s.cur + [("nth",) + t]; s.mode, s.buf = 0, b""
    elif s.fname == b"nth-last-child":   # wave 42
        t = nth_of(s.buf)
        if t is None: go_bad(s)
        else: s.cur = s.cur + [("nthl",) + t]; s.mode, s.buf = 0, b""
    elif s.fname == b"not": go_bad(s)
    else: s.cur = s.cur + [("never",)]; s.mode, s.buf = 0, b""

def attr12(s, b):
    if is_ws(b): return
    if b == 93 and ident_ok(s.aname):
        if s.aop >= 10: x = ("attri", s.aop - 10, s.aname, lows(s.buf))
        else: x = ({1: "eq", 2: "incl", 3: "pre", 4: "suf", 5: "sub"}.get(s.aop, "dash"), s.aname, s.buf)
        s.cur = s.cur + [x]; s.aname = b""; s.buf = b""; s.mode = 0
    elif b in (105, 73) and s.mode == 12 and s.aop <= 6: s.mode, s.aop = 13, s.aop + 10
    elif b in (115, 83) and s.mode == 12: s.mode = 13
    else:
        bad(s, b)

def attr7(s, b):
    if is_ws(b): return
    if b == 93 and ident_ok(s.aname):
        s.cur = s.cur + [("has", s.aname)]; s.aname = b""; s.mode = 0
    elif b == 61: s.mode, s.aop = 9, 1
    elif b in (126, 94, 36, 42, 124): s.mode, s.aop = 8, {126: 2, 94: 3, 36: 4, 42: 5, 124: 6}[b]
    else: bad(s, b)

def sel_step1(s, b):
    m = s.mode
    if m == 0: mode0(s, b)
    elif m <= 3:
        if is_name(b): s.buf += bytes([lower(b) if m == 1 else b])
        else: fin_name(s); again(s, b)
    elif m == 4:
        if is_name(b): s.buf += bytes([lower(b)])
        elif b == 58 and s.buf == b"": s.mode = 16
        elif b == 40:
            if ident_ok(s.buf): s.mode, s.fname, s.buf, s.depth, s.q = 15, s.buf, b"", 0, 0
            else: bad(s, b)
        else: fin_pseudo(s); again(s, b)
    elif m == 5:
        if is_ws(b): pass
        elif is_name(b): s.mode, s.aname = 6, bytes([lower(b)])
        else: bad(s, b)
    elif m == 6:
        if is_name(b): s.aname += bytes([lower(b)])
        else: s.mode = 7; attr7(s, b)
    elif m == 7: attr7(s, b)
    elif m == 8:
        if b == 61: s.mode = 9
        else: bad(s, b)
    elif m == 9:
        if is_ws(b): pass
        elif b in (34, 39): s.mode, s.q, s.buf = 11, b, b""
        elif is_name(b): s.mode, s.buf = 10, bytes([b])
        else: bad(s, b)
    elif m == 10:
        if is_name(b): s.buf += bytes([b])
        elif ident_ok(s.buf): s.mode = 12; attr12(s, b)
        else: bad(s, b)
    elif m == 11:
        if b == s.q: s.mode, s.q = 12, 0
        elif b in (92, 10): bad(s, b)
        else: s.buf += bytes([b])
    elif m in (12, 13): attr12(s, b)
    elif m == 15:
        if s.q > 0:
            s.buf += bytes([b])
            if b == s.q: s.q = 0
        elif b in (34, 39): s.buf += bytes([b]); s.q = b
        elif b == 40: s.buf += bytes([b]); s.depth = inc(s.depth)
        elif b == 41 and s.depth > 0: s.buf += bytes([b]); s.depth -= 1
        elif b == 41: fin_fn(s)
        else: s.buf += bytes([b])
    elif m == 16:
        if is_name(b): s.buf += bytes([lower(b)])
        else: fin_pelt(s); again(s, b)
    else: bad_step(s, b)

def sel_finish(s):
    m = s.mode
    if m in (0, 14): pass
    elif m <= 3: fin_name(s)
    elif m == 4: fin_pseudo(s)
    elif m == 16: fin_pelt(s)
    else: go_bad(s)
    end_sel(s)
    return s.out

def sel_list1(b):
    s = Sp([])
    for c in b: sel_step1(s, c)
    return sel_finish(s)

def strict_alts(sels):
    alts = []
    for parts, elt in sels:
        if len(parts) == 1 and elt == 0 and not parts[0][3]: alts.append(parts[0][1])
        else: return None
    return alts

def ofpos(b):
    for i in range(len(b)):
        if lower(b[i]) == 111 and lower(byte(b, i + 1)) == 102: return i
    return len(b)

def sel_step(s, b):
    if s.mode == 15 and b == 41 and s.depth == 0 and s.q == 0 and s.fname == b"not":
        alts = strict_alts(sel_list1(s.buf))
        if alts is None: go_bad(s)
        else: s.nots = s.nots + [alts]; s.mode, s.buf = 0, b""
    elif s.mode == 15 and b == 41 and s.depth == 0 and s.q == 0 and s.fname in (b"is", b"where"):
        alts = [parts[0][1] for parts, elt in sel_list1(s.buf) if len(parts) == 1 and elt == 0 and not parts[0][3]]
        s.fns = s.fns + [(1 if s.fname == b"where" else 0, False, 0, False, 0, alts)]; s.mode, s.buf = 0, b""
    elif s.mode == 15 and b == 41 and s.depth == 0 and s.q == 0 and s.fname == b"nth-child" and ofpos(s.buf) < len(s.buf):
        i = ofpos(s.buf)
        if i > 0 and is_ws(s.buf[i - 1]) and is_ws(byte(s.buf, i + 2)):
            t = nth_of(s.buf[:i])
            alts = None if t is None else strict_alts(sel_list1(s.buf[i + 2:]))
            if alts is None: go_bad(s)
            else: s.fns = s.fns + [(2,) + t + (alts,)]; s.mode, s.buf = 0, b""
        else:
            go_bad(s)
    else:
        sel_step1(s, b)

def strip_cdo(l):
    i, f = 0, len(l)
    while f > 0:
        if i < len(l):
            if is_ws(l[i]): i += 1
            elif l[i:].startswith(b"<!--"): i = min(i + 4, len(l))
            elif l[i:].startswith(b"-->"): i = min(i + 3, len(l))
            else: break
        else:
            break
        f -= 1
    return l[i:]

def selectors(pre):
    s = Sp([])
    for b in strip_cdo(pre): sel_step(s, b)
    return sel_finish(s)

# ---- Sheet.antt

MAX_RULES, MAX_DECLS = 10000, 100

def is_media(buf):
    return lows(buf).startswith(b"media") and (len(buf) == 5 or is_ws(byte(buf, 5)) or byte(buf, 5) == 40)

COLUMN_PX = 1008
VAR_DEPTH = 8

def no_ws(b): return bytes(c for c in b if not is_ws(c))

def sub(f, env, v):
    """var() replaced from the global variables env (name -> value), f levels at most."""
    if f == 0: return None
    out, i = b"", 0
    while i < len(v):
        c = v[i]
        if c == 40 and len(out) >= 3 and lows(out[-3:]) == b"var" and (len(out) == 3 or not is_name(out[-4])):
            out = out[:-3]
            j, depth, comma = i + 1, 0, None
            while j < len(v):
                if comma is None and v[j] == 41: break
                if comma is None and v[j] == 44: comma = j
                elif comma is not None and v[j] == 40: depth = min(depth + 1, 1000)
                elif comma is not None and v[j] == 41:
                    if depth == 0: break
                    depth -= 1
                j += 1
            if j >= len(v): return None
            name = no_ws(v[i + 1:comma if comma is not None else j])
            if name in env: r = sub(f - 1, env, env[name])
            elif comma is not None: r = sub(f - 1, env, v[comma + 1:j])
            else: r = None
            if r is None: return None
            out += r
            i = j + 1
            continue
        out += bytes([c])
        i += 1
    return out

def feat_ok(w, f):
    f = bytes(c for c in f if not is_ws(c))
    if b":" not in f: return lows(f) == b"color"
    n, v = (lows(x) for x in f.split(b":", 1))
    nm = num(v)
    ln = px_of(nm) if num_ok(nm) and not nm[1] else None
    if n == b"min-width": return ln is not None and ln <= w
    if n == b"max-width": return ln is not None and w <= ln
    if n == b"width": return ln is not None and w == ln
    if n == b"prefers-color-scheme": return v == b"dark"
    return False

def query_ok(w, q):
    """Words and parenthesised conditions; the first word may be only or not."""
    toks, i, word = [], 0, b""
    while i < len(q):
        c = q[i]
        if c == 40:
            if word: toks.append(word); word = b""
            depth, j = 1, i + 1
            while j < len(q) and depth > 0:
                if q[j] == 40: depth += 1
                elif q[j] == 41: depth -= 1
                j += 1
            if depth > 0: return False
            toks.append(("cond", q[i + 1:j - 1])); i = j; continue
        if is_ws(c):
            if word: toks.append(word); word = b""
        else: word += bytes([c])
        i += 1
    if word: toks.append(word)
    if not toks: return False
    ok, neg = True, False
    for k, t in enumerate(toks):
        if isinstance(t, tuple): ok = ok and feat_ok(w, t[1]); continue
        t = lows(t)
        if k == 0 and t == b"not": neg = True
        elif k == 0 and t == b"only": pass
        elif t not in (b"screen", b"all", b"and"): ok = False
    return ok != neg

def media_ok(w, buf):
    qs, depth, cur = [], 0, b""
    for c in buf[5:]:
        if depth == 0 and c == 44: qs.append(cur); cur = b""; continue
        if c == 40: depth += 1
        elif c == 41 and depth > 0: depth -= 1
        cur += bytes([c])
    qs.append(cur)
    if len(qs) == 1 and not any(not is_ws(c) for c in qs[0]): return True
    return any(query_ok(w, q) for q in qs)

def dropws(r):
    i = 0
    while i < len(r) and is_ws(r[i]): i += 1
    return r[i:]

def is_import(buf):
    return lows(buf).startswith(b"import") and (len(buf) == 6 or is_ws(byte(buf, 6)) or byte(buf, 6) in (34, 39, 117, 85))

def iurl(r):
    def upto(q, x):
        out = b""
        for c in x:
            if c == q or (q == 41 and is_ws(c)): break
            out += bytes([c])
        return out
    if r[:1] in (b'"', b"'"): return upto(r[0], r[1:])
    if lows(r).startswith(b"url("):
        r2 = dropws(r[4:])
        return upto(r2[0], r2[1:]) if r2[:1] in (b'"', b"'") else upto(41, r2)
    return b""

CLOSER = {40: 41, 91: 93, 123: 125}

class Lx:
    def __init__(self, width=COLUMN_PX):
        self.width, self.imps = width, []
        self.vars, self.root = {}, False
        self.pv = False  # (wave 42) per-element mode
        self.bx = False  # (wave 46) box mode
        self.b3 = False  # (wave 61) box3 mode
        self.mode, self.media, self.inline, self.quote = 0, 0, False, 0
        self.esc = self.incom = self.star = self.slash = False
        self.stack, self.buf, self.val, self.pre, self.decls, self.rules = [], b"", b"", b"", [], []
        self.texts = []

    def put(self, b):
        if self.mode == 4: self.val += bytes([b])
        elif self.mode in (1, 2, 3): self.buf += bytes([b])

    def unput(self):
        if self.mode == 4: self.val = self.val[:-1]
        elif self.mode == 1 and len(self.buf) == 1: self.mode, self.buf = 0, b""
        elif self.mode in (1, 2, 3): self.buf = self.buf[:-1]

    def nested(self, b):
        if b in (34, 39): self.put(b); self.quote = b
        elif b == 92: self.put(b); self.esc = True
        elif b in CLOSER: self.put(b); self.stack.append(CLOSER[b])
        elif b in (41, 93, 125) and self.stack and self.stack[-1] == b:
            self.put(b); self.stack.pop()
            if self.mode == 5 and not self.stack: self.mode = 0
        else: self.put(b)

    def open_block(self):
        self.root = lows(no_ws(self.buf)) in (b":root", b"html")
        self.mode, self.pre, self.buf, self.val, self.decls, self.texts = 3, self.buf, b"", b"", [], []

    def end_decl(self):
        if self.pv: return self.end_decl_v()
        c = content_val(self.val) if not self.inline and is_content(self.buf) else None
        v = sub(VAR_DEPTH, self.vars, self.val)
        self.mode = 3; self.decls = self.decls + decl_of(self.buf, b"unset" if v is None else v)
        if c is not None:
            self.decls = self.decls + [(20, 0, len(self.texts), c[1])]
            self.texts = self.texts + [c[0]]
        n = no_ws(self.buf)
        if self.root and not self.inline and len(n) >= 3 and n[:2] == b"--": self.vars[n] = self.val
        self.buf = self.val = b""

    def dfun(self): return decl_3 if self.b3 else (decl_b if self.bx else decl_of)

    def end_decl_v(self):
        """(Wave 42) Sheet.antt end_decl_v: custom properties (21) and declarations with var() (kind 4)
        are kept with their texts for the cascade."""
        n = no_ws(self.buf)
        i = min(len(self.texts), 4294967295)
        ws = words(self.val)
        imp = len(ws) >= 2 and ws[-2] == b"!" and ws[-1] == b"important"
        if len(n) >= 3 and n[:2] == b"--":
            body = self.val[:self.val.rindex(b"!")] if imp else self.val
            self.decls = self.decls + [(21, 0, i, imp)]
            self.texts = self.texts + [n, body]
        elif sub(1, {}, self.val) is None or (self.b3 and needs_t(self.buf, self.val)):
            ps = [d[0] for d in self.dfun()(self.buf, b"inherit")]
            if not self.inline and is_content(self.buf): ps.append(20)
            self.decls = self.decls + [(p, 4, i, imp) for p in ps]
            self.texts = self.texts + [self.buf, self.val]
        else:
            c = content_val(self.val) if not self.inline and is_content(self.buf) else None
            self.decls = self.decls + self.dfun()(self.buf, self.val)
            if c is not None:
                self.decls = self.decls + [(20, 0, i, c[1])]
                self.texts = self.texts + [c[0]]
        self.mode = 3
        self.buf = self.val = b""

    def close_rule(self):
        self.mode = 0
        if len(self.rules) < MAX_RULES: self.rules.append((selectors(self.pre), self.decls[:MAX_DECLS], self.texts))
        self.pre, self.decls, self.buf, self.val, self.texts = b"", [], b"", b"", []

    def close_media(self): self.mode, self.media, self.buf = 0, max(self.media - 1, 0), b""

    def prelude(self, b):
        if b == 123: self.open_block()
        elif b == 125 and self.media > 0: self.close_media()
        else: self.nested(b)

    def structural(self, b):
        m = self.mode
        if m == 0:
            if is_ws(b): pass
            elif b == 64: self.mode, self.buf = 2, b""
            elif b == 125 and self.media > 0: self.media -= 1
            else: self.mode, self.buf = 1, b""; self.prelude(b)
        elif self.stack or m == 5: self.nested(b)
        elif m == 1: self.prelude(b)
        elif m == 2:
            if b == 59:
                if is_import(self.buf) and not self.rules and self.media == 0:
                    u = iurl(dropws(self.buf[6:]))
                    if u: self.imps.append(u)
                self.mode, self.buf = 0, b""
            elif b == 123:
                if is_media(self.buf) and media_ok(self.width, self.buf) and self.media < 1000:
                    self.mode, self.media, self.buf = 0, self.media + 1, b""
                else:
                    self.mode, self.buf, self.stack = 5, b"", [125]
            elif b == 125 and self.media > 0: self.close_media()
            else: self.nested(b)
        elif m == 3:
            if b == 58: self.mode, self.val = 4, b""
            elif b == 59: self.buf = b""
            elif b == 125 and not self.inline: self.close_rule()
            else: self.nested(b)
        else:
            if b == 59: self.end_decl()
            elif b == 125 and not self.inline: self.end_decl(); self.close_rule()
            else: self.nested(b)

    def step(self, b):
        if self.incom:
            if self.star and b == 47: self.incom = self.star = False
            else: self.star = b == 42
        elif self.quote > 0:
            if self.esc: self.put(b); self.esc = False
            elif b == 92: self.put(b); self.esc = True
            elif b == self.quote or b == 10: self.put(b); self.quote = 0
            else: self.put(b)
        elif self.esc: self.put(b); self.esc = False
        elif self.slash and b == 42:
            self.unput(); self.incom = True; self.star = self.slash = False
        else:
            self.slash = b == 47
            self.structural(b)

def run(b, width=COLUMN_PX, pv=False, bx=False, b3=False):
    if b.startswith(b"\xef\xbb\xbf"): b = b[3:]
    s = Lx(width)
    s.pv = pv
    s.bx = bx
    s.b3 = b3
    for c in b: s.step(c)
    if s.mode == 3: s.close_rule()
    elif s.mode == 4: s.end_decl(); s.close_rule()
    return s

def parse_w(b, width): return run(b, width).rules
def parse(b): return run(b).rules
def imports(b): return run(b).imps

def parse_declarations(b):
    s = Lx(); s.mode, s.inline = 3, True
    for c in b: s.step(c)
    if s.mode == 4: s.end_decl()
    return s.decls[:MAX_DECLS]

# (Wave 42) Per-element mode.
def parse_vw(b, width): return run(b, width, True).rules
def parse_v(b): return run(b, COLUMN_PX, True).rules

def parse_inline_v(b):
    s = Lx(); s.mode, s.inline, s.pv = 3, True, True
    for c in b: s.step(c)
    if s.mode == 4: s.end_decl()
    return s.decls[:MAX_DECLS], s.texts

# ---- Match.antt. An element is (tag, id, [class], [(name, value)], index).

def attr_value(attrs, n):
    for a, v in attrs:
        if a == n: return v
    return None

def simple_ok(x, e, c, r):
    tag, eid, classes, attrs, index = e
    k = x[0]
    if k == "tag": return x[1] == tag
    if k == "any": return True
    if k == "class": return x[1] in classes
    if k == "id": return x[1] == eid
    if k == "has": return attr_value(attrs, x[1]) is not None
    if k == "eq": return attr_value(attrs, x[1]) == x[2]
    if k == "incl":
        v = attr_value(attrs, x[1])
        return v is not None and len(x[2]) > 0 and not any(is_ws(c) for c in x[2]) and x[2] in _tokens(v)
    if k in ("pre", "suf", "sub", "dash"):
        v, w = attr_value(attrs, x[1]), x[2]
        if v is None: return False
        if k == "pre": return len(w) > 0 and v.startswith(w)
        if k == "suf": return len(w) > 0 and v.endswith(w)
        if k == "sub": return len(w) > 0 and w in v
        return v == w or v.startswith(w + b"-")
    if k == "link": return tag in (b"a", b"area") and attr_value(attrs, b"href") is not None and \
        attr_value(attrs, bytes([0, 6])) is None
    if k == "state":
        st = x[1]
        if st <= 7: return attr_value(attrs, bytes([0, st])) is not None
        if st == 8: return tag in (b"button", b"input", b"select", b"textarea", b"optgroup", b"option", b"fieldset") \
            and attr_value(attrs, b"disabled") is None
        if st in (9, 10):
            return tag in (b"input", b"select", b"textarea") and (attr_value(attrs, b"required") is not None) == (st == 9)
        if st == 11:
            if attr_value(attrs, b"placeholder") is None: return False
            if tag == b"input": return not attr_value(attrs, b"value")
            return tag == b"textarea" and attr_value(attrs, bytes([0, 7])) is not None
        if st == 12: return tag in (b"a", b"area") and attr_value(attrs, b"href") is not None
        return False
    if k == "attri":
        _, op, n, w = x
        v = attr_value(attrs, n)
        if v is None: return False
        v = lows(v)
        if op == 1: return v == w
        if op == 2: return len(w) > 0 and not any(is_ws(c) for c in w) and w in _tokens(v)
        if op == 3: return len(w) > 0 and v.startswith(w)
        if op == 4: return len(w) > 0 and v.endswith(w)
        if op == 5: return len(w) > 0 and w in v
        return v == w or v.startswith(w + b"-")
    if k == "first": return index == 0
    if k == "last": return c > 0 and index + 1 == c
    if k == "only": return c == 1 and index == 0
    if k == "root": return r
    if k == "checked":
        return (tag == b"input" and attr_value(attrs, b"checked") is not None) or \
               (tag == b"option" and attr_value(attrs, b"selected") is not None)
    if k == "disabled":
        return attr_value(attrs, b"disabled") is not None and \
            tag in (b"button", b"input", b"select", b"textarea", b"optgroup", b"option", b"fieldset")
    if k in ("nth", "nthl"):
        _, an, a, bn, b = x
        i = index + 1
        if k == "nthl":   # wave 42: counted from the last child; needs the count
            if not index < c: return False
            i = c - index
        av = -a if an else a
        bv = -b if bn else b
        if av == 0: return i == bv
        return (i - bv) % av == 0 and (i - bv) // av >= 0
    return False

def any_alt(g, e, c, r): return any(all(simple_ok(x, e, c, r) for x in alt) for alt in g)

def part_ok(p, e, bef, c, r):
    comb, simples, nots, fns = p
    if not (all(simple_ok(x, e, c, r) for x in simples) and not any(any_alt(g, e, c, r) for g in nots)): return False
    for k, an, a, bn, b, alts in fns:
        if not any_alt(alts, e, c, r): return False
        if k == 2:
            if len(bef) != e[4]: return False
            i = 1 + sum(1 for x in bef if any_alt(alts, x, c, False))
            av, bv = (-a if an else a), (-b if bn else b)
            if av == 0:
                if i != bv: return False
            elif not ((i - bv) % av == 0 and (i - bv) // av >= 0): return False
    return True

def kin_at(kin, j): return kin[j] if j < len(kin) else ([], 0)

def sk(parts, k, e, bef, cnt, up, ks):
    """The first k compounds match at e; bef its siblings before it, cnt its parent's child count,
    up the elements above it and ks their kin."""
    if k == 0: return True
    p = parts[k - 1]
    if not part_ok(p, e, bef, cnt, len(up) == 0): return False
    if k - 1 == 0: return True
    comb = p[0]
    if comb == 2:
        if not up: return False
        b2, c2 = kin_at(ks, 0)
        return sk(parts, k - 1, up[0], b2, c2, up[1:], ks[1:])
    if comb == 3:
        return bool(bef) and sk(parts, k - 1, bef[0], bef[1:], cnt, up, ks)
    if comb == 4:
        return any(sk(parts, k - 1, bef[j], bef[j + 1:], cnt, up, ks) for j in range(len(bef)))
    for j in range(len(up)):
        b2, c2 = kin_at(ks, j)
        if sk(parts, k - 1, up[j], b2, c2, up[j + 1:], ks[j + 1:]): return True
    return False

def matches(sel, path, kin=()):
    parts, elt = sel
    kin = list(kin)
    if elt != 0: return False
    if not path: return len(parts) == 0
    b0, c0 = kin_at(kin, 0)
    return sk(parts, len(parts), path[0], b0, c0, path[1:], kin[1:])

def sp_simples(t, simples):
    a, b, c = t
    for x in simples:
        if x[0] == "id": a += 1
        elif x[0] == "tag": c += 1
        elif x[0] == "any": pass
        else: b += 1
    return (a, b, c)

def pack(t): return min(t[0], 1023) * 1048576 + min(t[1], 1023) * 1024 + min(t[2], 1023)

def best_alt(g):
    best = (0, 0, 0)
    for alt in g:
        u = sp_simples((0, 0, 0), alt)
        if pack(u) > pack(best): best = u
    return best

def specificity(sel):
    t = (0, 0, 0)
    for _, simples, nots, fns in sel[0]:
        t = sp_simples(t, simples)
        for g in nots:
            best = best_alt(g)
            t = (t[0] + best[0], t[1] + best[1], t[2] + best[2])
        for f in fns:
            if f[0] == 1: continue
            best = best_alt(f[5])
            t = (t[0] + best[0], t[1] + best[1] + (1 if f[0] == 2 else 0), t[2] + best[2])
    return pack(t)

def rule_match(sels, path, kin=()):
    best = None
    for s in sels:
        if matches(s, path, kin):
            sp = specificity(s)
            best = sp if best is None else max(best, sp)
    return best

# ---- Cascade.antt. A style is a dict of the twelve fields.

FIELDS = ["color", "background", "weight", "italic", "decoration", "lines", "align", "display", "white_space",
          "margin_left", "padding_left", "size", "transform", "visibility", "list_style", "margin_top", "margin_bottom"]

def initial():
    return dict(color=0xff000000, background=0, weight=400, italic=0, decoration=0, lines=0, align=0, display=0,
                white_space=0, margin_left=0, padding_left=0, size=3, transform=0, visibility=0, list_style=0,
                margin_top=0, margin_bottom=0)

def rule_match_e(sels, path, kin, e):
    best = None
    for s in sels:
        if s[1] == e and matches((s[0], 0), path, kin):
            sp = specificity(s)
            best = sp if best is None else max(best, sp)
    return best

def content_k(sheets, path, kin, e):
    best = None
    for rules in sheets:
        for sels, decls, texts in rules:
            sp = rule_match_e(sels, path, kin, e)
            if sp is None: continue
            for prop, kind, value, imp in decls:
                if prop != 20: continue
                r = (2 ** 31 if imp else 0) + sp
                if best is None or best[0] <= r:
                    best = (r, texts[value] if value < len(texts) else b"")
    return None if best is None else best[1]

def wins_k(sheets, path, inline, kin=()):
    wins = [None] * 20  # (rank, kind, value)
    def offer(att, sp, d):
        prop, kind, value, imp = d
        r = (2 ** 31 if imp else 0) + (2 ** 30 if att else 0) + sp
        if prop < 20 and (wins[prop] is None or wins[prop][0] <= r):
            wins[prop] = (r, kind, value)
    for rules in sheets:
        for sels, decls, *_ in rules:
            sp = rule_match(sels, path, kin)
            if sp is not None:
                for d in decls: offer(False, sp, d)
    for d in inline: offer(True, 0, d)
    return wins

def resolve(wins, par):
    def val(p, inh, ini, pv):
        w = wins[p]
        if w is None: return pv if inh else ini
        if w[1] == 1: return pv
        if w[1] == 2: return ini
        return w[2]
    deco = val(4, False, 0, par["decoration"])
    size = val(10, True, 3, par["size"])
    if size == 8: size = max(par["size"] - 1, 0)
    elif size == 9: size = min(par["size"] + 1, 7)
    def cur(p, v, c): return c if wins[p] is not None and wins[p][1] == 3 else v
    color = cur(0, val(0, True, 0xff000000, par["color"]), par["color"])
    return dict(color=color, background=cur(1, val(1, False, 0, par["background"]), color),
                weight=val(2, True, 400, par["weight"]), italic=val(3, True, 0, par["italic"]), decoration=deco,
                lines=par["lines"] | deco, align=val(5, True, 0, par["align"]),
                display=val(6, False, 0, par["display"]), white_space=val(7, True, 0, par["white_space"]),
                margin_left=val(8, False, 0, par["margin_left"]), padding_left=val(9, False, 0, par["padding_left"]),
                size=size, transform=val(15, True, 0, par["transform"]), visibility=val(16, True, 0, par["visibility"]),
                list_style=val(17, True, 0, par["list_style"]), margin_top=val(18, False, 0, par["margin_top"]),
                margin_bottom=val(19, False, 0, par["margin_bottom"]))

def computed(sheets, path, inline, par, kin=()):
    return resolve(wins_k(sheets, path, inline, kin), par)

def computed_ua(sheets, path, inline, par, kin=()):
    """Cascade.antt computed_k: the first sheet is the user agent's origin (wave 27)."""
    u = wins_k(sheets[:1], path, [], kin)
    a = wins_k(sheets[1:], path, inline, kin)
    return resolve([uw if (uw is not None and uw[0] >= 2 ** 31) else (aw if aw is not None else uw)
                    for uw, aw in zip(u, a)], par)

# ---- Print.antt

NAMES = {0: b"color", 1: b"background-color", 2: b"font-weight", 3: b"font-style", 4: b"text-decoration",
         5: b"text-align", 6: b"display", 7: b"white-space", 8: b"margin-left", 9: b"padding-left", 10: b"font-size",
         15: b"text-transform", 16: b"visibility", 17: b"list-style-type", 18: b"margin-top", 19: b"margin-bottom"}

def value_text(p, v):
    if p < 2: return b"transparent" if v == 0 else b"#%06x" % (v % 2 ** 24)
    if p == 2: return b"%d" % v
    if p == 3: return {1: b"italic", 2: b"oblique"}.get(v, b"normal")
    if p == 4:
        if v % 8 == 0: return b"none"
        return b"".join(w + b" " for b_, w in ((1, b"underline"), (2, b"overline"), (4, b"line-through")) if has_bit(v, b_))
    if p == 5: return {1: b"right", 2: b"center", 3: b"justify"}.get(v, b"left")
    if p == 6: return {1: b"block", 2: b"list-item", 3: b"none"}.get(v, b"inline")
    if p == 7: return {1: b"pre", 2: b"nowrap", 3: b"pre-wrap", 4: b"pre-line"}.get(v, b"normal")
    if p == 15: return {1: b"uppercase", 2: b"lowercase", 3: b"capitalize"}.get(v, b"none")
    if p == 16: return b"hidden" if v == 1 else b"visible"
    if p == 17: return {1: b"decimal", 2: b"none"}.get(v, b"disc")
    if p < 10 or p in (18, 19): return b"%dpx" % v
    return {0: b"xx-small", 1: b"x-small", 2: b"small", 4: b"large", 5: b"x-large", 6: b"xx-large", 7: b"xxx-large",
            8: b"smaller", 9: b"larger"}.get(v, b"medium")

def str_text(t):
    out = b'"'
    for b in t:
        out += {34: b"\\22 ", 92: b"\\5c ", 10: b"\\a "}.get(b, bytes([b]))
    return out + b'"'

def decl_text_t(texts, d):
    p, k, v, imp = d
    if p == 20:
        return b"content:" + str_text(texts[v] if v < len(texts) else b"") + (b"!important" if imp else b"") + b";"
    return decl_text(d)

def decl_text(d):
    p, k, v, imp = d
    if p not in NAMES: return b""
    body = b"inherit" if k == 1 else (b"initial" if k == 2 else (b"currentcolor" if k == 3 else value_text(p, v)))
    return NAMES[p] + b":" + body + (b"!important" if imp else b"") + b";"

def simple_text(x):
    k = x[0]
    def quoted(v):
        q = b"'" if b'"' in v else b'"'
        return q + v + q
    if k == "tag": return x[1]
    if k == "any": return b"*"
    if k == "class": return b"." + x[1]
    if k == "id": return b"#" + x[1]
    if k == "has": return b"[" + x[1] + b"]"
    ops = {"eq": b"=", "incl": b"~=", "pre": b"^=", "suf": b"$=", "sub": b"*=", "dash": b"|="}
    if k in ops: return b"[" + x[1] + ops[k] + quoted(x[2]) + b"]"
    if k == "nth":
        _, an, a, bn, b = x
        return b":nth-child(" + (b"-" if an else b"+") + b"%dn" % a + (b"-" if bn else b"+") + b"%d)" % b
    if k == "nthl":
        _, an, a, bn, b = x
        return b":nth-last-child(" + (b"-" if an else b"+") + b"%dn" % a + (b"-" if bn else b"+") + b"%d)" % b
    if k == "state": return b":" + STATES[x[1]]
    if k == "attri":
        return b"[" + x[2] + [b"=", b"~=", b"^=", b"$=", b"*=", b"|="][x[1] - 1] + quoted(x[3]) + b" i]"
    names = {"link": b"link", "first": b"first-child", "last": b"last-child", "only": b"only-child", "root": b"root",
             "checked": b"checked", "disabled": b"disabled"}
    return b":" + names.get(k, b"never")

def sel_text(sel):
    parts, elt = sel
    out = b""
    def alts_t(g): return b", ".join(b"".join(simple_text(x) for x in alt) for alt in g)
    for comb, simples, nots, fns in parts:
        if out: out += {2: b" > ", 3: b" + ", 4: b" ~ "}.get(comb, b" ")
        out += b"".join(simple_text(x) for x in simples)
        for g in nots:
            out += b":not(" + alts_t(g) + b")"
        for k, an, a, bn, b, alts in fns:
            if k == 2:
                out += b":nth-child(" + (b"-" if an else b"+") + b"%dn" % a + (b"-" if bn else b"+") + b"%d of " % b \
                    + alts_t(alts) + b")"
            else:
                out += (b":where(" if k == 1 else b":is(") + (alts_t(alts) if alts else b"* *") + b")"
    return out + {1: b"::before", 2: b"::after", 3: b"::placeholder", 4: b"::selection", 5: b"::marker"}.get(elt, b"")

def print_sheet(rules):
    out = b""
    for sels, decls, texts in rules:
        out += b", ".join(sel_text(s) for s in sels) + b"{" + b"".join(decl_text_t(texts, d) for d in decls) + b"}\n"
    return out


# ---- (Wave 42) Cascade.antt: custom properties per element. An environment is a list of
# (name, value), the last binding of a name counting.

def env_dict(env):
    d = {}
    for n, v in env: d[n] = v
    return d

def text_at(ts, i): return ts[i] if i < len(ts) else b""

def env_k(sheets, path, kin, its, inline, penv):
    cws = []  # [name, value, rank]
    def offer(att, sp, ts, d):
        prop, kind, value, imp = d
        if prop != 21: return
        c = [text_at(ts, value), text_at(ts, value + 1), (2 ** 31 if imp else 0) + (2 ** 30 if att else 0) + sp]
        for k, w in enumerate(cws):
            if w[0] == c[0]:
                if w[2] <= c[2]: cws[k] = c
                break
        else:
            cws.append(c)
    for rules in sheets:
        for sels, decls, texts in rules:
            sp = rule_match(sels, path, kin)
            if sp is not None:
                for d in decls: offer(False, sp, texts, d)
    for d in inline: offer(True, 0, its, d)
    names = {c[0] for c in cws}
    raw = env_dict(list(penv) + [(c[0], c[1]) for c in cws])
    out = [(n, v) for n, v in penv if n not in names]
    for n, v, _ in cws:
        r = sub(VAR_DEPTH, raw, v)
        if r is not None: out.append((n, r))
    return out

def eff(env, ts, d):
    prop, kind, value, imp = d
    if kind != 4 or prop == 20: return d
    name, v = text_at(ts, value), sub(VAR_DEPTH, env_dict(env), text_at(ts, value + 1))
    a = [x for x in decl_of(name, b"unset" if v is None else v) if x[0] == prop]
    u = [x for x in decl_of(name, b"unset") if x[0] == prop]
    if a: return (prop, a[-1][1], a[-1][2], imp)
    if u: return (prop, u[-1][1], u[-1][2], imp)
    return (prop, 2, 0, imp)

def wins_v(env, sheets, path, kin, its, inline):
    wins = [None] * 20
    def offer(att, sp, d):
        prop, kind, value, imp = d
        r = (2 ** 31 if imp else 0) + (2 ** 30 if att else 0) + sp
        if prop < 20 and (wins[prop] is None or wins[prop][0] <= r):
            wins[prop] = (r, kind, value)
    for rules in sheets:
        for sels, decls, texts in rules:
            sp = rule_match(sels, path, kin)
            if sp is not None:
                for d in decls: offer(False, sp, eff(env, texts, d))
    for d in inline: offer(True, 0, eff(env, its, d))
    return wins

def computed_v(sheets, path, kin, its, inline, par, env):
    u = wins_v(env, sheets[:1], path, kin, [], [])
    a = wins_v(env, sheets[1:], path, kin, its, inline)
    return resolve([uw if (uw is not None and uw[0] >= 2 ** 31) else (aw if aw is not None else uw)
                    for uw, aw in zip(u, a)], par)

def content_v(sheets, path, kin, e, env):
    best = None
    for rules in sheets:
        for sels, decls, texts in rules:
            sp = rule_match_e(sels, path, kin, e)
            if sp is None: continue
            for prop, kind, value, imp in decls:
                if prop != 20: continue
                r = (2 ** 31 if imp else 0) + sp
                if best is None or best[0] <= r:
                    if kind == 4:
                        v = sub(VAR_DEPTH, env_dict(env), text_at(texts, value + 1))
                        cv = None if v is None else content_val(v)
                        t = b"" if cv is None else cv[0]
                    else:
                        t = text_at(texts, value)
                    best = (r, t)
    return None if best is None else best[1]

# ---- (Wave 46) BoxVal.antt: the box properties, read in box mode. A declaration's length is
# sign << 31 | kind << 24 | magnitude (hundredths).

CAPM = 9999999
def capm(n): return min(n, CAPM)

def bnum(w):
    stage, neg, i, frac, nf, unit = 0, False, 0, 0, 0, b""
    for c in w:
        if stage == 0 and c == 43: stage = 1
        elif stage == 0 and c == 45: stage, neg = 1, True
        elif stage <= 2 and is_digit(c): stage, i = 2, digit_in(i, c - 48)
        elif stage <= 2 and c == 46: stage = 3
        elif stage in (3, 4) and is_digit(c):
            if nf < 2:
                frac = min(frac + ((c - 48) * 10 if nf == 0 else c - 48), 99)
                nf += 1
            stage = 4
        elif stage in (2, 4, 5) and (is_letter(c) or c == 37): stage, unit = 5, unit + bytes([c])
        else: stage = 6
    return (stage, neg, i, frac, nf, unit)

def blen_u(u, m):
    if u == b"px": return (1, m)
    if u == b"em": return (3, m)
    if u == b"rem": return (4, m)
    if u == b"%": return (2, m)
    if u == b"pt": return (1, capm(m * 4 // 3))
    if u == b"pc": return (1, capm(m * 16))
    if u == b"in": return (1, capm(m * 96))
    if u == b"cm": return (1, capm(m * 4800 // 127))
    if u == b"mm": return (1, capm(m * 480 // 127))
    if u == b"q": return (1, capm(m * 120 // 127))
    if u in (b"ex", b"ch"): return (3, m // 2)
    if u == b"vw": return (5, m)
    if u == b"vh": return (6, m)
    if u == b"" and m == 0: return (1, 0)
    return None

def lenv(neg, k, m): return (2 ** 31 if neg and m > 0 else 0) + k * 2 ** 24 + m

def lval(c, n):
    stage, neg, i, frac, nf, unit = n
    if stage not in (2, 4, 5): return None
    m = capm(i * 100 + frac)
    km, nounit = blen_u(unit, m), len(unit) == 0
    if c == 6 and nounit: return lenv(False, 8, m) if (not neg or m == 0) else None
    if km is None: return None
    if neg and km[1] > 0 and c not in (0, 5): return None
    if c == 4 and km[0] == 2: return None
    return lenv(neg, km[0], km[1])

BW = {b"thin": 2 ** 24 + 100, b"medium": 2 ** 24 + 300, b"thick": 2 ** 24 + 500}

def lkw(c, w):
    if c in (0, 1) and w == b"auto": return 0
    if c == 2 and w == b"none": return 7 * 2 ** 24
    if c == 4: return BW.get(w)
    if c == 6 and w == b"normal": return 9 * 2 ** 24
    if c == 7: return FSIZE.get(w)
    return None

FSIZE = {b"xx-small": 2 ** 24 + 960, b"x-small": 2 ** 24 + 1200, b"small": 2 ** 24 + 1422, b"medium": 2 ** 24 + 1600,
         b"large": 2 ** 24 + 1920, b"x-large": 2 ** 24 + 2400, b"xx-large": 2 ** 24 + 3200, b"xxx-large": 2 ** 24 + 4800,
         b"larger": 11 * 2 ** 24, b"smaller": 12 * 2 ** 24}

def bword(c, w): return opt_or(lkw(c, w), lval(c, bnum(w)))

BSTYLE = {b"none": 0, b"hidden": 1, b"solid": 2, b"dotted": 3, b"dashed": 4, b"double": 5, b"groove": 6,
          b"ridge": 7, b"inset": 8, b"outset": 9}
BSIZING = {b"content-box": 0, b"border-box": 1}
BDISPLAY = {w: i for i, w in enumerate(
    b"inline block inline-block none list-item flex inline-flex grid inline-grid table inline-table table-row-group "
    b"table-header-group table-footer-group table-row table-cell table-column-group table-column table-caption "
    b"flow-root contents".split())}

def bcolour(w): return (3, 0) if w == b"currentcolor" else val0(colour(w))

def bclass(p):
    if p <= 34 or p == 36: return 1
    if p in (35, 37): return 2
    if p <= 41: return 0
    if p <= 45: return 3
    if p <= 49: return 4
    if p == 59: return 7
    if p == 60: return 6
    if p in (62, 63): return 5
    if p <= 71: return 0
    return 3

def blong1(p, w):
    if p <= 49: return val0(bword(bclass(p), w))
    if p <= 53: return val0(BSTYLE.get(w))
    if p <= 57: return bcolour(w)
    if p == 58: return val0(BSIZING.get(w))
    if p in (59, 60, 62): return val0(bword(bclass(p), w))
    if p == 63: return val0(opt_or(VALIGN.get(w), bword(5, w)))
    if p == 64: return val0(OVERFLOW.get(w))
    if p == 65: return val0(FLOAT.get(w))
    if p == 66: return val0(CLEAR.get(w))
    if p == 67: return val0(POSITION.get(w))
    if p <= 71: return val0(bword(0, w))
    if p == 72: return val0(zword(w))
    if p == 73: return val0(oword(w))
    if p <= 77: return val0(bword(3, w))
    return val0(BDISPLAY.get(w))

VALIGN = {w: 13 * 2 ** 24 + i for i, w in enumerate(b"baseline sub super text-top text-bottom middle top bottom".split())}
OVERFLOW = {b"visible": 0, b"hidden": 1, b"auto": 2, b"scroll": 3, b"clip": 4}
FLOAT = {b"none": 0, b"left": 1, b"right": 2}
CLEAR = {b"none": 0, b"left": 1, b"right": 2, b"both": 3}
POSITION = {b"static": 0, b"relative": 1, b"absolute": 2, b"fixed": 3, b"sticky": 4}

def zword(w):
    if w == b"auto": return 0
    n = bnum(w)
    return lenv(n[1], 10, n[2]) if n[0] == 2 else None

def oword(w):
    n = bnum(w)
    if n[0] not in (2, 4, 5): return None
    m = capm(n[2] * 100 + n[3])
    if n[5] == b"": return 0 if n[1] else min(m, 100)
    if n[5] == b"%": return 0 if n[1] else min(m // 100, 100)
    return None

FAM = {b"serif": 1, b"sans-serif": 2, b"monospace": 3, b"cursive": 4, b"fantasy": 5, b"system-ui": 2, b"ui-serif": 1,
       b"ui-sans-serif": 2, b"ui-monospace": 3, b"times": 1, b"georgia": 1, b"garamond": 1, b"cambria": 1,
       b"palatino": 1, b"arial": 2, b"helvetica": 2, b"verdana": 2, b"tahoma": 2, b"segoe": 2, b"roboto": 2,
       b"courier": 3, b"consolas": 3, b"menlo": 3, b"monaco": 3, b"-apple-system": 2, b"blinkmacsystemfont": 2}

def unq(w):
    if w[:1] in (b'"', b"'"): w = w[1:]
    if w[-1:] in (b'"', b"'"): w = w[:-1]
    return w

def fam_step(a, w): return FAM.get(unq(w), 0) if a == 0 else a

def bfamily(ws):
    if not ws: return None
    a = 0
    for w in ws: a = fam_step(a, w)
    return (0, a)

def blong(p, ws):
    if p == 61: return bfamily(ws)
    return blong1(p, ws[0]) if len(ws) == 1 else None

def is_fpre(w): return w in (b"normal", b"small-caps", b"italic", b"oblique") or weight_word(w) is not None

def bfsz(w):
    i = w.find(b"/")
    z = bword(7, w if i < 0 else w[:i])
    if z is None: return None
    if i < 0: return (z, 9 * 2 ** 24)
    l = bword(6, w[i + 1:])
    return None if l is None else (z, l)

def bfont(ws, imp):
    kv = bwide(59, ws)
    if kv is not None: return [(59, kv[0], kv[1], imp), (60, kv[0], kv[1], imp), (61, kv[0], kv[1], imp)]
    st, z, l, f = 0, 0, 0, 0
    for w in ws:
        if st == 0:
            if is_fpre(w): continue
            r = bfsz(w)
            if r is None: st = 3
            else: st, z, l = 1, r[0], r[1]
        elif st != 3:
            st, f = 2, fam_step(f, w)
    return [(59, 0, z, imp), (60, 0, l, imp), (61, 0, f, imp)] if st == 2 else []

def binherited(p): return 59 <= p <= 62

def bwide(p, ws):
    if len(ws) != 1: return None
    if ws[0] == b"inherit": return (1, 0)
    if ws[0] == b"initial": return (2, 0)
    if ws[0] == b"unset": return (1 if binherited(p) else 2, 0)
    return None

def qword(q, w):
    if q == 0: return val0(bword(0, w))
    if q == 1: return val0(bword(3, w))
    if q == 2: return val0(bword(4, w))
    if q == 3: return val0(BSTYLE.get(w))
    return bcolour(w)

def quad(q, p, ws, imp):
    n = len(ws)
    ok = 1 <= n <= 4 and all(qword(q, w) is not None for w in ws)
    out = []
    for k, i in enumerate([0, 0 if n == 1 else 1, 2 if n >= 3 else 0, 3 if n == 4 else (0 if n == 1 else 1)]):
        v = opt_or(bwide(p + k, ws), qword(q, ws[i]) if ok else None)
        if v is not None: out.append((p + k, v[0], v[1], imp))
    return out

def border_parts(ws):
    w = s = c = None
    bad = False
    for x in ws:
        if x in BSTYLE:
            if s is not None: bad = True
            else: s = BSTYLE[x]
        elif bword(4, x) is not None:
            if w is not None: bad = True
            else: w = bword(4, x)
        elif bcolour(x) is not None:
            if c is not None: bad = True
            else: c = bcolour(x)
        else: bad = True
    if not (1 <= len(ws) <= 3) or bad: return None
    return ((0, 2 ** 24 + 300 if w is None else w), (0, 0 if s is None else s), (3, 0) if c is None else c)

def bside(k, ws, imp):
    r = border_parts(ws)
    out = []
    for j, p in enumerate([46 + k, 50 + k, 54 + k]):
        v = opt_or(bwide(p, ws), None if r is None else r[j])
        if v is not None: out.append((p, v[0], v[1], imp))
    return out

BPROPS = {w: 32 + i for i, w in enumerate(
    b"width height min-width max-width min-height max-height margin-top margin-right margin-bottom margin-left "
    b"padding-top padding-right padding-bottom padding-left border-top-width border-right-width border-bottom-width "
    b"border-left-width border-top-style border-right-style border-bottom-style border-left-style border-top-color "
    b"border-right-color border-bottom-color border-left-color box-sizing".split())}
BPROPS.update({b"display": 78, b"margin": 100, b"padding": 101, b"border": 102, b"border-top": 103, b"border-right": 104,
               b"border-bottom": 105, b"border-left": 106, b"border-width": 107, b"border-style": 108,
               b"border-color": 109, b"font-size": 59, b"line-height": 60, b"font-family": 61, b"font": 111,
               b"text-indent": 62, b"vertical-align": 63, b"overflow": 64, b"float": 65, b"clear": 66,
               b"position": 67, b"top": 68, b"right": 69, b"bottom": 70, b"left": 71, b"z-index": 72, b"opacity": 73,
               b"border-top-left-radius": 74, b"border-top-right-radius": 75, b"border-bottom-right-radius": 76,
               b"border-bottom-left-radius": 77, b"border-radius": 110, b"cursor": 113})

def bexpand(c, ws, imp):
    if c < 100:
        v = opt_or(bwide(c, ws), blong(c, ws))
        return [] if v is None else [(c, v[0], v[1], imp)]
    if c == 100: return quad(0, 38, ws, imp)
    if c == 101: return quad(1, 42, ws, imp)
    if c == 102: return bside(0, ws, imp) + bside(1, ws, imp) + bside(2, ws, imp) + bside(3, ws, imp)
    if c <= 106: return bside(c - 103, ws, imp)
    if c == 107: return quad(2, 46, ws, imp)
    if c == 108: return quad(3, 50, ws, imp)
    if c == 109: return quad(4, 54, ws, imp)
    if c == 110: return quad(1, 74, ws, imp)
    if c == 111: return bfont(ws, imp)
    return []

def box_of(name, val):
    nws = words(name)
    if len(nws) != 1 or nws[0] not in BPROPS: return []
    ws = words(val)
    imp = len(ws) >= 2 and ws[-2] == b"!" and ws[-1] == b"important"
    body = ws[:-2] if imp else ws
    if b"!" in body: return []
    return bexpand(BPROPS[nws[0]], body, imp)

def decl_b(name, val): return decl_of(name, val) + box_of(name, val)

def parse_bw(b, width): return run(b, width, True, True).rules

def parse_inline_b(b):
    s = Lx(); s.mode, s.inline, s.pv, s.bx = 3, True, True, True
    for c in b: s.step(c)
    if s.mode == 4: s.end_decl()
    return s.decls[:MAX_DECLS], s.texts

# ---- (Wave 46) BoxCascade.antt. A box style is a dict; a computed length (kind, neg, v).

NBOX = 79

def eff_b(env, ts, d):
    prop, kind, value, imp = d
    if kind != 4 or prop == 20: return d
    name, v = text_at(ts, value), sub(VAR_DEPTH, env_dict(env), text_at(ts, value + 1))
    a = [x for x in decl_b(name, b"unset" if v is None else v) if x[0] == prop]
    u = [x for x in decl_b(name, b"unset") if x[0] == prop]
    if a: return (prop, a[-1][1], a[-1][2], imp)
    if u: return (prop, u[-1][1], u[-1][2], imp)
    return (prop, 2, 0, imp)

def wins_b(env, sheets, path, kin, its, inline):
    wins = [None] * NBOX
    def offer(att, sp, d):
        prop, kind, value, imp = d
        r = (2 ** 31 if imp else 0) + (2 ** 30 if att else 0) + sp
        if prop < NBOX and (wins[prop] is None or wins[prop][0] <= r):
            wins[prop] = (r, kind, value)
    for rules in sheets:
        for sels, decls, texts in rules:
            sp = rule_match(sels, path, kin)
            if sp is not None:
                for d in decls: offer(False, sp, eff_b(env, texts, d))
    for d in inline: offer(True, 0, eff_b(env, its, d))
    return wins

def mk_len(k, neg, m): return (k, neg and m > 0, m)

def lcomp(v, fs, rfs, vw, vh):
    k, neg, m = (v >> 24) & 127, v >= 2 ** 31, v & 0xFFFFFF
    base = {3: fs, 4: rfs, 5: vw, 6: vh}.get(k)
    if base is not None: return mk_len(1, neg, capm(m * base // 100))
    return mk_len(k, neg, m)

LAUTO, LNONE, LNORMAL = (0, False, 0), (7, False, 0), (9, False, 0)
def lpx(v): return (1, False, v)

BOX_FIELDS = ["display", "width", "height", "min_width", "max_width", "min_height", "max_height", "margin_top",
              "margin_right", "margin_bottom", "margin_left", "padding_top", "padding_right", "padding_bottom",
              "padding_left", "style_top", "style_right", "style_bottom", "style_left", "border_top", "border_right",
              "border_bottom", "border_left", "colour_top", "colour_right", "colour_bottom", "colour_left",
              "box_sizing", "font_size", "root_size", "vw", "vh"]

def initial_box(vw, vh):
    return dict(base=initial(), display=0, width=LAUTO, height=LAUTO, min_width=LAUTO, max_width=LNONE,
                min_height=LAUTO, max_height=LNONE, margin_top=lpx(0), margin_right=lpx(0), margin_bottom=lpx(0),
                margin_left=lpx(0), padding_top=lpx(0), padding_right=lpx(0), padding_bottom=lpx(0),
                padding_left=lpx(0), style_top=0, style_right=0, style_bottom=0, style_left=0, border_top=0,
                border_right=0, border_bottom=0, border_left=0, colour_top=OPAQUE, colour_right=OPAQUE,
                colour_bottom=OPAQUE, colour_left=OPAQUE, box_sizing=0, font_size=1600, root_size=1600, vw=vw, vh=vh,
                line_height=LNORMAL, font_family=0, text_indent=lpx(0), vertical_align=(13, False, 0), overflow=0,
                float_side=0, clear_side=0, position=0, pos_top=LAUTO, pos_right=LAUTO, pos_bottom=LAUTO,
                pos_left=LAUTO, z_index=LAUTO, opacity=100, radius_tl=lpx(0), radius_tr=lpx(0), radius_br=lpx(0),
                radius_bl=lpx(0))

def font_size_of(wins, par):
    w = wins[59]
    pf = par["font_size"]
    if w is None or w[1] == 1: return pf
    if w[1] == 2: return 1600
    v = w[2]
    k, m = (v >> 24) & 127, v & 0xFFFFFF
    if k == 1: return m
    if k == 2: return capm(m * pf // 10000)
    if k == 3: return capm(m * pf // 100)
    if k == 4: return capm(m * par["root_size"] // 100)
    if k == 5: return capm(m * par["vw"] // 100)
    if k == 6: return capm(m * par["vh"] // 100)
    if k == 11: return capm(pf * 6 // 5)
    if k == 12: return capm(pf * 5 // 6)
    return pf

def resolve_b(wins, par, n):
    base = resolve(wins, par["base"])
    fs = font_size_of(wins, par)
    rfs = fs if n == 1 else par["root_size"]
    vw, vh = par["vw"], par["vh"]
    def val(p, inh, ini, pv):
        w = wins[p]
        if w is None: return pv if inh else ini
        if w[1] == 1: return pv
        if w[1] == 2: return ini
        return w[2]
    def ln(p, inh, ini, pv):
        w = wins[p]
        if w is None: return pv if inh else ini
        if w[1] == 1: return pv
        if w[1] == 2: return ini
        return lcomp(w[2], fs, rfs, vw, vh)
    def col(p, pv):
        w = wins[p]
        if w is None or w[1] in (2, 3): return base["color"]
        if w[1] == 1: return pv
        return w[2]
    out = dict(base=base, display=val(78, False, 0, par["display"]), font_size=fs, root_size=rfs, vw=vw, vh=vh,
               box_sizing=val(58, False, 0, par["box_sizing"]), font_family=val(61, True, 0, par["font_family"]))
    w = wins[60]
    if w is None or w[1] == 1: out["line_height"] = par["line_height"]
    elif w[1] == 2: out["line_height"] = LNORMAL
    elif (w[2] >> 24) & 127 == 2: out["line_height"] = mk_len(1, False, capm((w[2] & 0xFFFFFF) * fs // 10000))
    else: out["line_height"] = lcomp(w[2], fs, rfs, vw, vh)
    out["text_indent"] = ln(62, True, lpx(0), par["text_indent"])
    out["vertical_align"] = ln(63, False, (13, False, 0), par["vertical_align"])
    for p, f, ini in [(64, "overflow", 0), (65, "float_side", 0), (66, "clear_side", 0), (67, "position", 0),
                      (73, "opacity", 100)]:
        out[f] = val(p, False, ini, par[f])
    for p, f, ini in [(68, "pos_top", LAUTO), (69, "pos_right", LAUTO), (70, "pos_bottom", LAUTO),
                      (71, "pos_left", LAUTO), (72, "z_index", LAUTO), (74, "radius_tl", lpx(0)),
                      (75, "radius_tr", lpx(0)), (76, "radius_br", lpx(0)), (77, "radius_bl", lpx(0))]:
        out[f] = ln(p, False, ini, par[f])
    for p, f, ini in [(32, "width", LAUTO), (33, "height", LAUTO), (34, "min_width", LAUTO), (35, "max_width", LNONE),
                      (36, "min_height", LAUTO), (37, "max_height", LNONE)]:
        out[f] = ln(p, False, ini, par[f])
    for k, side in enumerate(["top", "right", "bottom", "left"]):
        out["margin_" + side] = ln(38 + k, False, lpx(0), par["margin_" + side])
        out["padding_" + side] = ln(42 + k, False, lpx(0), par["padding_" + side])
        st = val(50 + k, False, 0, par["style_" + side])
        out["style_" + side] = st
        out["border_" + side] = 0 if st <= 1 else ln(46 + k, False, lpx(300), lpx(par["border_" + side]))[2]
        out["colour_" + side] = col(54 + k, par["colour_" + side])
    return out

def computed_box(sheets, path, kin, its, inline, par, env):
    u = wins_b(env, sheets[:1], path, kin, [], [])
    a = wins_b(env, sheets[1:], path, kin, its, inline)
    return resolve_b([uw if (uw is not None and uw[0] >= 2 ** 31) else (aw if aw is not None else uw)
                      for uw, aw in zip(u, a)], par, len(path))

# ---- (Wave 46) ToBoxes.antt: a box style as boxes' Style (a dict of its fields; Len as (kind, v)).

def rpx(v): return (v + 50) // 100

def to_boxes(b, n):
    def blen(l):
        k, neg, v = l
        return (k, 0 if neg else rpx(v)) if k in (1, 2) else (0, 0)
    def bpad(l): return rpx(l[2]) if l[0] == 1 else 0
    d = b["display"]
    disp = d if d <= 4 else (2 if d in (6, 8, 10) else (0 if d == 20 else 1))
    lk, _, lv = b["line_height"]
    lh = rpx(lv) if lk == 1 else (rpx(capm(lv * b["font_size"] // 100)) if lk == 8 else 0)
    bc = b["colour_top"]
    for side in ["top", "right", "bottom", "left"]:
        if b["border_" + side] > 0:
            bc = b["colour_" + side]
            break
    base = b["base"]
    out = dict(display=disp, border_box=b["box_sizing"] == 1, line_height=lh, font_size=rpx(b["font_size"]),
               bold=base["weight"] >= 600, text_align=base["align"] if base["align"] <= 3 else 0,
               white_space=base["white_space"] if base["white_space"] <= 4 else 0, color=base["color"],
               background=base["background"], border_color=bc,
               list_style={0: 1, 1: 2}.get(base["list_style"], 0), list_number=n)
    for f in ["width", "height", "min_width", "max_width", "min_height", "max_height", "margin_top", "margin_right",
              "margin_bottom", "margin_left"]:
        out[f] = blen(b[f])
    for side in ["top", "right", "bottom", "left"]:
        out["padding_" + side] = bpad(b["padding_" + side])
        out["border_" + side] = rpx(b["border_" + side])
    return out

BSTYLE_FIELDS = ["display", "width", "height", "min_width", "max_width", "min_height", "max_height", "margin_top",
                 "margin_right", "margin_bottom", "margin_left", "padding_top", "padding_right", "padding_bottom",
                 "padding_left", "border_top", "border_right", "border_bottom", "border_left", "border_box",
                 "text_align", "line_height", "font_size", "bold", "white_space", "color", "background",
                 "border_color", "list_style", "list_number"]

# ---- (Wave 61) Math.antt: math functions, written with signed Python integers (the spec keeps
# sign and magnitude apart). A value is ("n", x), ("l", p, x), ("min"/"max", p, x) or None.

MCAP = 10 ** 9
def mc(v): return max(-MCAP, min(MCAP, v))
def tq(a, b):  # a / b toward zero
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q

def munit(fs, rfs, vw, vh, u, m):
    t = {b"": (0, m), b"%": (2, m), b"px": (1, m), b"em": (1, m * fs // 100), b"rem": (1, m * rfs // 100),
         b"ex": (1, m * fs // 200), b"ch": (1, m * fs // 200), b"vw": (1, m * vw // 100), b"vh": (1, m * vh // 100),
         b"vmin": (1, m * min(vw, vh) // 100), b"vmax": (1, m * max(vw, vh) // 100), b"pt": (1, m * 4 // 3),
         b"pc": (1, m * 16), b"in": (1, m * 96), b"cm": (1, m * 4800 // 127), b"mm": (1, m * 480 // 127),
         b"q": (1, m * 120 // 127)}
    return t.get(u)

def mnum(ctx, w):
    n = bnum(w)
    if n[0] not in (2, 4, 5): return None
    km = munit(*ctx, n[5], capm(n[2] * 100 + n[3]))
    if km is None: return None
    v = min(km[1], MCAP) * (-1 if n[1] else 1)
    return ("n", v) if km[0] == 0 else (("l", v, 0) if km[0] == 2 else ("l", 0, v))

def madd(op, a, b):
    if a is None or b is None: return None
    s = -1 if op == 2 else 1
    if a[0] == "n" and b[0] == "n": return ("n", mc(a[1] + s * b[1]))
    if a[0] == "l" and b[0] == "l": return ("l", mc(a[1] + s * b[1]), mc(a[2] + s * b[2]))
    return None

def mscale(op, v, n):
    f = (lambda m: mc(tq(m * n, 100))) if op == 3 else (lambda m: mc(tq(m * 100, n)) if n != 0 else 0)
    return (v[0],) + tuple(f(m) for m in v[1:])

def mop(op, a, b):
    if a is None or b is None: return None
    if b[0] == "n" and a[0] in ("n", "l") and (op == 3 or b[1] != 0): return mscale(op, a, b[1])
    if op == 3 and a[0] == "n" and b[0] == "l": return mscale(3, b, a[1])
    return None

def mmm(f, a, b):
    if a is None or b is None: return None
    lo = f == "min"
    pick = (lambda x, y: a if (x <= y) == lo else b)
    if a[0] == "n" and b[0] == "n": return pick(a[1], b[1])
    if a[0] == "l" and b[0] == "l":
        if a[1] == 0 and b[1] == 0: return pick(a[2], b[2])
        if a[2] == 0 and b[2] == 0: return pick(a[1], b[1])
        if a[1] == 0 and b[2] == 0: return (f, b[1], a[2])
        if a[2] == 0 and b[1] == 0: return (f, a[1], b[2])
    return None

def mtoks(w):
    out, cur, ok = [], bytearray(), True
    def flush():
        nonlocal cur
        if cur:
            out.append(("+",) if cur == b"+" else (("-",) if cur == b"-" else ("num", bytes(cur))))
            cur = bytearray()
    for c in w:
        if is_letter(c) or is_digit(c) or c in (46, 37, 43, 45): cur.append(lower(c))
        elif c == 40: out.append(("(", bytes(cur))); cur = bytearray()
        elif is_ws(c): flush()
        elif c in (44, 41, 42, 47): flush(); out.append((chr(c),))
        else: ok = False
    flush()
    return out if ok else None

FCODE = {b"": "calc", b"calc": "calc", b"min": "min", b"max": "max", b"clamp": "clamp"}

def mval(ctx, w):
    """Recursive descent over the tokens (the spec runs a stack machine)."""
    toks = mtoks(w)
    if toks is None: return None
    pos = 0
    class Bad(Exception): pass
    def peek(): return toks[pos] if pos < len(toks) else None
    def take():
        nonlocal pos
        t = peek()
        if t is None: raise Bad()
        pos += 1
        return t
    def operand():
        t = take()
        if t[0] == "num": return mnum(ctx, t[1])
        if t[0] == "(":
            f = FCODE.get(t[1])
            if f is None: raise Bad()
            args = [expr()]
            while peek() == (",",):
                take(); args.append(expr())
            if take() != (")",): raise Bad()
            if f == "calc": 
                if len(args) != 1: raise Bad()
                return args[0]
            if f == "clamp":
                if len(args) != 3: return None
                return mmm("max", args[0], mmm("min", args[1], args[2]))
            v = args[0]
            for a in args[1:]: v = mmm(f, v, a)
            return v
        raise Bad()
    def term():
        v = operand()
        while peek() in (("*",), ("/",)):
            op = 3 if take() == ("*",) else 4
            v = mop(op, v, operand())
        return v
    def expr():
        v = term()
        while peek() in (("+",), ("-",)):
            op = 1 if take() == ("+",) else 2
            v = madd(op, v, term())
        return v
    try:
        v = expr()
        if pos != len(toks): return None
        return v
    except Bad:
        return None

def is_mword(w):
    if any(w.startswith(p) for p in (b"calc(", b"min(", b"max(", b"clamp(")): return True
    n = bnum(w)
    return n[0] in (2, 4, 5) and n[5] in (b"vmin", b"vmax")


# ---- (Wave 61) X3.antt: box3 mode's other properties. The keyword and name tables are shared with
# model/gen_x3.py (data); the reading below is written again from the spec.
import gen_x3 as _X
X3NAMES = dict((n.encode(), c) for n, c in _X.names_table())
X3KW = {t: {w.encode(): i for i, w in enumerate(ws)} for t, ws in _X.TABLES.items()}
X3WS = {w.encode(): v for w, v in _X.WS}
X3LONG = {c: r for c, _, r, _ in _X.LONG}
X3INH = set(c for c, _, _, i in _X.LONG if i)
X3T = set(c for c, _, r, _ in _X.LONG if r == "t")
MPROP3 = set(_X.MPROPS3)

def nnum(w):
    n = bnum(w)
    return capm(n[2] * 100 + n[3]) if n[0] in (2, 4, 5) and n[5] == b"" and not n[1] else None

def iword(w):
    n = bnum(w)
    return lenv(n[1], 10, n[2]) if n[0] == 2 else None

def basis_w(w): return 20 * 2 ** 24 if w == b"content" else bword(1, w)
def gap_w(w): return 9 * 2 ** 24 if w == b"normal" else bword(3, w)
def sp_w(w): return lval(4, bnum(w))
def ostyle_w(w): return 10 if w == b"auto" else BSTYLE.get(w)

def clamp_w(w):
    if w == b"none": return 0
    n = bnum(w)
    return n[2] if n[0] == 2 and not n[1] and n[2] > 0 else None

def kwf(p, w, o):
    if o is None: return None
    return None if w == b"auto" and p in (82, 151) else o

def ratio(a, b): return capm(a * 10000 // b) if a > 0 and b > 0 else None

def ar_ws(ws):
    if len(ws) == 1:
        if ws[0] == b"auto": return 0
        a = nnum(ws[0])
        return None if a is None else ratio(a, 100)
    if len(ws) == 3 and ws[1] == b"/":
        a, b = nnum(ws[0]), nnum(ws[2])
        return None if a is None or b is None else ratio(a, b)
    return None

def gl_n(neg, n): return None if n == 0 or n >= 1000 else (1000 - n if neg else 1000 + n)

def line1(w):
    if w == b"auto": return 0
    n = bnum(w)
    return gl_n(n[1], n[2]) if n[0] == 2 else None

def line_ws(ws):
    if len(ws) == 1: return line1(ws[0])
    if len(ws) == 2 and ws[0] == b"span":
        n = bnum(ws[1])
        if n[0] == 2 and not n[1] and 0 < n[2] < 1000: return 2000 + n[2]
    return None

def gflow_ws(ws):
    t = X3KW["gflow"]
    if len(ws) == 1: return t.get(ws[0])
    if len(ws) == 2 and ws[0] in t and ws[1] in t:
        a, b = t[ws[0]], t[ws[1]]
        if a == 2 and b < 2: return b + 2
        if b == 2 and a < 2: return a + 2
    return None

def x3long1(p, w):
    r = X3LONG.get(p)
    if r is None or r in ("ar", "line"): return None
    if r == "t": return (5, 0)
    if isinstance(r, tuple) and r[0] == "k": return val0(kwf(p, w, X3KW[r[1]].get(w)))
    if isinstance(r, tuple) and r[0] == "l": return val0(bword(r[1], w))
    if r == "colour": return bcolour(w)
    return val0({"n": nnum, "i": iword, "basis": basis_w, "gapw": gap_w, "sp": sp_w, "ostyle": ostyle_w,
                 "clamp": clamp_w}[r](w))

def x3long(p, ws):
    if p == 120: return val0(ar_ws(ws))
    if 147 <= p <= 150: return val0(line_ws(ws))
    if p == 144: return val0(gflow_ws(ws))
    return x3long1(p, ws[0]) if len(ws) == 1 else None

def binh3(p): return binherited(p) or p in X3INH

def bwide3(p, ws):
    if len(ws) != 1: return None
    if ws[0] == b"inherit": return (1, 0)
    if ws[0] == b"initial": return (2, 0)
    if ws[0] == b"unset": return (1 if binh3(p) else 2, 0)
    return None

def one3(p, imp, v): return [] if v is None else [(p, v[0], v[1], imp)]

def rword(r, i, w):
    if r == 0: return bword(0, w)
    if r == 1: return bword(3, w)
    if r == 2: return gap_w(w)
    if r == 3: return sp_w(w)
    if r == 4: return X3KW["ac"].get(w) if i == 0 else X3KW["jc"].get(w)
    if r == 5: return kwf(83, w, X3KW["ai"].get(w)) if i == 0 else kwf(152, w, X3KW["ji"].get(w))
    return kwf(82, w, X3KW["ai"].get(w)) if i == 0 else kwf(151, w, X3KW["ji"].get(w))

def pair3(r, a, b, ws, imp):
    ok = (len(ws) == 1 and rword(r, 0, ws[0]) is not None and rword(r, 1, ws[0]) is not None) or \
         (len(ws) == 2 and rword(r, 0, ws[0]) is not None and rword(r, 1, ws[1]) is not None)
    va = val0(rword(r, 0, ws[0])) if ok else None
    vb = val0(rword(r, 1, ws[0 if len(ws) == 1 else 1])) if ok else None
    return one3(a, imp, opt_or(bwide3(a, ws), va)) + one3(b, imp, opt_or(bwide3(b, ws), vb))

def slash_at(ws): return ws.index(b"/") if b"/" in ws else len(ws)

def gline3(a, b, ws, imp):
    kv = bwide3(a, ws)
    if kv is not None: return one3(a, imp, kv) + one3(b, imp, kv)
    i = slash_at(ws)
    st = line_ws(ws[:i])
    if st is None: return []
    if i == len(ws): return one3(a, imp, (0, st)) + one3(b, imp, (0, 0))
    e = line_ws(ws[i + 1:])
    return [] if e is None else one3(a, imp, (0, st)) + one3(b, imp, (0, e))

def garea3(ws, imp):
    kv = bwide3(149, ws)
    if kv is not None: return [(p, kv[0], kv[1], imp) for p in (149, 147, 150, 148)]
    n = len(ws)
    ok = all(w == b"/" or line1(w) is not None for w in ws) and n % 2 == 1 and n <= 7 and ws[0] != b"/" and \
        all(ws[k] == b"/" for k in (1, 3, 5) if k < n)
    if not ok: return []
    return [(p, 0, line1(ws[2 * i]) if 2 * i < n else 0, imp) for i, p in enumerate((149, 147, 150, 148))] \
        if all(2 * i >= n or line1(ws[2 * i]) is not None for i in range(4)) else []

def fflow3(ws, imp):
    kv = bwide3(79, ws)
    if kv is not None: return one3(79, imp, kv) + one3(80, imp, kv)
    D, W = X3KW["fdir"], X3KW["fwrap"]
    ok = (len(ws) == 1 and (ws[0] in D or ws[0] in W)) or \
         (len(ws) == 2 and ((ws[0] in D and ws[1] in W) or (ws[0] in W and ws[1] in D)))
    if not ok: return []
    d = next((D[w] for w in ws[:2] if w in D), 0)
    wr = next((W[w] for w in ws[:2] if w in W), 0)
    return [(79, 0, d, imp), (80, 0, wr, imp)]

def flex3d(ws, imp):
    kv = bwide3(85, ws)
    if kv is not None: return [(p, kv[0], kv[1], imp) for p in (85, 86, 87)]
    def f(g, sh, b): return [(85, 0, g, imp), (86, 0, sh, imp), (87, 0, b, imp)]
    if len(ws) == 1 and ws[0] == b"none": return f(0, 0, 0)
    if len(ws) == 1 and ws[0] == b"auto": return f(100, 100, 0)
    cls = [1 if nnum(w) is not None else (2 if basis_w(w) is not None else 0) for w in ws]
    N = lambda w: nnum(w) or 0
    B = lambda w: basis_w(w) or 0
    P = 2 * 2 ** 24
    if cls == [1]: return f(N(ws[0]), 100, P)
    if cls == [2]: return f(100, 100, B(ws[0]))
    if cls == [1, 1]: return f(N(ws[0]), N(ws[1]), P)
    if cls == [1, 2]: return f(N(ws[0]), 100, B(ws[1]))
    if cls == [2, 1]: return f(N(ws[1]), 100, B(ws[0]))
    if cls == [1, 1, 2]: return f(N(ws[0]), N(ws[1]), B(ws[2]))
    if cls == [2, 1, 1]: return f(N(ws[1]), N(ws[2]), B(ws[0]))
    return []

def quad3m(q, p, ws, imp):
    n = len(ws)
    ok = 1 <= n <= 4 and all(qword(q, w) is not None for w in ws)
    out = []
    for k in range(4):
        v = opt_or(bwide3(p + k, ws), qword(q, ws[qi(k, n)]) if ok else None)
        out += one3(p + k, imp, v)
    return out

def radius3(ws, imp):
    i = slash_at(ws)
    if i < len(ws):
        return quad3m(1, 74, ws[:i], imp) + quad3m(1, 91, ws[i + 1:], imp) if 0 < i and i + 1 < len(ws) else []
    return quad3m(1, 91, ws, imp)

def corner3(k, ws, imp):
    if len(ws) == 2 and bword(3, ws[0]) is not None and bword(3, ws[1]) is not None:
        return [(74 + k, 0, bword(3, ws[0]), imp), (91 + k, 0, bword(3, ws[1]), imp)]
    v = val0(bword(3, ws[0])) if len(ws) == 1 else None
    return one3(91 + k, imp, opt_or(bwide3(91 + k, ws), v))

def outline3(ws, imp):
    r = border_parts(ws)
    out = []
    for j, p in enumerate((123, 122, 124)):
        out += one3(p, imp, opt_or(bwide3(p, ws), None if r is None else r[[0, 1, 2][j]]))
    return out

def wspace3(ws, imp):
    kv = bwide3(129, ws)
    if kv is not None: return one3(129, imp, kv) + one3(130, imp, kv)
    if len(ws) == 1 and ws[0] in X3WS:
        v = X3WS[ws[0]]
        return [(129, 0, v // 10, imp), (130, 0, v % 10, imp)]
    return []

def x3expand(c, ws, imp):
    if c < 79: return bexpand(c, ws, imp)
    if c < 200: return one3(c, imp, opt_or(bwide3(c, ws), x3long(c, ws)))
    if c == 200: return fflow3(ws, imp)
    if c == 201: return flex3d(ws, imp)
    if c == 204: return quad3m(0, 68, ws, imp)
    if c == 211: return radius3(ws, imp)
    if 212 <= c <= 215: return corner3(c - 212, ws, imp)
    if c == 216: return outline3(ws, imp)
    if c == 217: return wspace3(ws, imp)
    if c == 220: return gline3(147, 148, ws, imp)
    if c == 221: return gline3(149, 150, ws, imp)
    if c == 222: return garea3(ws, imp)
    if c in _X.PAIRS:
        _, r, a, b = _X.PAIRS[c]
        if r != 6: return pair3(r, a, b, ws, imp)
    return []

def x3_of(name, val):
    nws = words(name)
    if len(nws) != 1 or nws[0] not in X3NAMES: return []
    ws = words(val)
    imp = len(ws) >= 2 and ws[-2] == b"!" and ws[-1] == b"important"
    body = ws[:-2] if imp else ws
    if b"!" in body: return []
    return x3expand(X3NAMES[nws[0]], body, imp)

def bclass3(p):
    if p < 79: return bclass(p)
    if p == 87: return 1
    if p in (95, 96, 123): return 4
    if p == 125: return 5
    return 3

def lword_x3(c, p, ws):
    n = len(ws)
    if c == p and n == 1: return ws[0]
    def q4(b):
        return ws[qi(p - b, n)] if b <= p < b + 4 and 1 <= n <= 4 else None
    if c == 204: return q4(68)
    if c == 211: return q4(91) if slash_at(ws) == n else None
    if 212 <= c <= 215:
        if p == c - 121: return ws[0] if n == 1 else (ws[1] if n == 2 else None)
        if p == c - 138 and n == 2: return ws[0]
        return None
    if c in _X.PAIRS and _X.PAIRS[c][1] <= 3:
        _, r, a, b = _X.PAIRS[c]
        if 1 <= n <= 2:
            if p == a: return ws[0]
            if p == b: return ws[0 if n == 1 else 1]
    return None

# ---- (Wave 61) Box3.antt and Cascade3.antt. Box3 lengths are (kind, neg, v, pc, pc_neg).

def mprop(p): return 32 <= p <= 49 or p in (59, 60, 62, 63) or 68 <= p <= 71 or 74 <= p <= 77 or p in MPROP3

def math_name(n):
    ds = box_of(n, b"inherit")
    xs = x3_of(n, b"inherit")
    return (bool(ds) and all(mprop(d[0]) for d in ds)) or (bool(xs) and all(mprop(d[0]) for d in xs))

def tname(n):
    nws = words(n)
    return len(nws) == 1 and X3NAMES.get(nws[0]) in X3T

def needs_t(n, v): return (math_name(n) and any(is_mword(w) for w in words(v))) or tname(n)

def decl_3(n, v): return decl_b(n, v) + x3_of(n, v)

def parse_b3w(b, width): return run(b, width, True, True, True).rules

def parse_inline_b3(b):
    s = Lx(); s.mode, s.inline, s.pv, s.bx, s.b3 = 3, True, True, True, True
    for c in b: s.step(c)
    if s.mode == 4: s.end_decl()
    return s.decls[:MAX_DECLS], s.texts

def L5(l): return l if len(l) == 5 else (l[0], l[1], l[2], 0, False)

def mk_len3(k, p, x):
    xv, pv = capm(abs(x)), capm(abs(p))
    return (k, x < 0 and xv > 0, xv, pv, p < 0 and pv > 0)

def nonneg_c(c): return c not in (0, 5)

def mlen3(c, v):
    if v is None: return None
    if v[0] == "l":
        p, x = v[1], v[2]
        if p == 0: return mk_len3(1, 0, 0 if (x < 0 and nonneg_c(c)) else x)
        if c == 4: return None
        if x == 0: return mk_len3(2, 0, 0 if (p < 0 and nonneg_c(c)) else p)
        return mk_len3(14, p, x)
    if v[0] in ("min", "max") and c != 4: return mk_len3(15 if v[0] == "min" else 16, v[1], v[2])
    return None

def pct_px(v, base):
    q = tq(v[1] * base, 10000)
    q = max(-MCAP, min(MCAP, q))
    return v[2] + q

def fsm(v, pfs):
    if v is None or v[0] != "l": return None
    t = pct_px(v, pfs)
    return 0 if t < 0 else capm(t)

def lhm(v, fs):
    if v is None: return None
    if v[0] == "n": return (8, False, 0 if v[1] < 0 else capm(v[1]), 0, False)
    if v[0] == "l":
        t = pct_px(v, fs)
        return (1, False, 0 if t < 0 else capm(t), 0, False)
    return None

QBASE = {100: 38, 101: 42, 107: 46, 110: 74}
def qi(k, n): return [0, 0 if n == 1 else 1, 2 if n >= 3 else 0, 3 if n == 4 else (0 if n == 1 else 1)][k]

def lword(p, name, ws):
    nws = words(name)
    if len(nws) == 1 and nws[0] not in BPROPS and nws[0] in X3NAMES: return lword_x3(X3NAMES[nws[0]], p, ws)
    if len(nws) != 1 or nws[0] not in BPROPS: return None
    c = BPROPS[nws[0]]
    if c == p and len(ws) == 1: return ws[0]
    b = QBASE.get(c, 1000)
    if b <= p < b + 4 and 1 <= len(ws) <= 4: return ws[qi(p - b, len(ws))]
    return None

def vbody(ws):
    return ws[:-2] if len(ws) >= 2 and ws[-2] == b"!" and ws[-1] == b"important" else ws

def tword(p, t): return lword(p, t[0], vbody(words(t[1])))

def eff3(env, ts, d):
    prop, kind, value, imp = d
    if kind != 4 or prop == 20: return d, (b"", b"")
    name = text_at(ts, value)
    v = sub(VAR_DEPTH, env_dict(env), text_at(ts, value + 1))
    v = b"unset" if v is None else v
    if mprop(prop) and needs_t(name, v): return (prop, 5, 0, imp), (name, v)
    a = [x for x in decl_3(name, v) if x[0] == prop]
    u = [x for x in decl_3(name, b"unset") if x[0] == prop]
    if a: return (prop, a[-1][1], a[-1][2], imp), (name, v)
    if u: return (prop, u[-1][1], u[-1][2], imp), (name, v)
    return (prop, 2, 0, imp), (name, v)

def wins3(env, sheets, path, kin, its, inline):
    wins, txs = [None] * NBOX3, [(b"", b"")] * NBOX3
    def offer(att, sp, d0, ts):
        d, t = eff3(env, ts, d0)
        prop, kind, value, imp = d
        r = (2 ** 31 if imp else 0) + (2 ** 30 if att else 0) + sp
        if prop < NBOX3 and (wins[prop] is None or wins[prop][0] <= r):
            wins[prop] = (r, kind, value)
            txs[prop] = t
    for rules in sheets:
        for sels, decls, texts in rules:
            sp = rule_match(sels, path, kin)
            if sp is not None:
                for d in decls: offer(False, sp, d, texts)
    for d in inline: offer(True, 0, d, its)
    return wins, txs

def fsv(v, par):
    k, m = (v >> 24) & 127, v & 0xFFFFFF
    pf = par["font_size"]
    if k == 1: return m
    if k == 2: return capm(m * pf // 10000)
    if k == 3: return capm(m * pf // 100)
    if k == 4: return capm(m * par["root_size"] // 100)
    if k == 5: return capm(m * par["vw"] // 100)
    if k == 6: return capm(m * par["vh"] // 100)
    if k == 11: return capm(pf * 6 // 5)
    if k == 12: return capm(pf * 5 // 6)
    return pf

def lhc(v, fs, rfs, vw, vh):
    if (v >> 24) & 127 == 2: return mk_len(1, False, capm((v & 0xFFFFFF) * fs // 10000))
    return lcomp(v, fs, rfs, vw, vh)

BOX3_LENS = [(32, "width", False, LAUTO), (33, "height", False, LAUTO), (34, "min_width", False, LAUTO),
             (35, "max_width", False, LNONE), (36, "min_height", False, LAUTO), (37, "max_height", False, LNONE)] + \
    [(38 + k, "margin_" + s, False, lpx(0)) for k, s in enumerate(["top", "right", "bottom", "left"])] + \
    [(42 + k, "padding_" + s, False, lpx(0)) for k, s in enumerate(["top", "right", "bottom", "left"])] + \
    [(62, "text_indent", True, lpx(0)), (63, "vertical_align", False, (13, False, 0))] + \
    [(68 + k, "pos_" + s, False, LAUTO) for k, s in enumerate(["top", "right", "bottom", "left"])] + \
    [(72, "z_index", False, LAUTO)] + \
    [(74 + k, "radius_" + s, False, lpx(0)) for k, s in enumerate(["tl", "tr", "br", "bl"])]

def initial_box3(vw, vh):
    b = initial_box(vw, vh)
    for _, f, _, _ in BOX3_LENS: b[f] = L5(b[f])
    b["line_height"] = L5(b["line_height"])
    return dict(base=b, **initial_x3())

def resolve_b3(wins, txs, par, n):
    base = resolve(wins, par["base"])
    pf = par["font_size"]
    w = wins[59]
    if w is not None and w[1] == 5:
        word = tword(59, txs[59])
        fs = pf
        if word is not None:
            v = bword(7, word)
            r = fsv(v, par) if v is not None else fsm(mval((pf, par["root_size"], par["vw"], par["vh"]), word), pf)
            if r is not None: fs = r
    else:
        fs = font_size_of(wins, par)
    rfs = fs if n == 1 else par["root_size"]
    vw, vh = par["vw"], par["vh"]
    ctx = (fs, rfs, vw, vh)
    def val(p, inh, ini, pv):
        w = wins[p]
        if w is None: return pv if inh else ini
        if w[1] == 1: return pv
        if w[1] == 2: return ini
        return w[2]
    def ln(p, inh, ini, pv):
        w = wins[p]
        if w is None: return pv if inh else ini
        if w[1] == 1: return pv
        if w[1] == 2: return L5(ini)
        if w[1] == 5:
            word = tword(p, txs[p])
            r = None
            if word is not None:
                v = bword(bclass3(p), word)
                r = L5(lcomp(v, *ctx)) if v is not None else mlen3(bclass3(p), mval(ctx, word))
            return r if r is not None else (pv if inh else L5(ini))
        return L5(lcomp(w[2], *ctx))
    def col(p, pv):
        w = wins[p]
        if w is None or w[1] in (2, 3): return base["color"]
        if w[1] == 1: return pv
        return w[2]
    out = dict(base=base, display=val(78, False, 0, par["display"]), font_size=fs, root_size=rfs, vw=vw, vh=vh,
               box_sizing=val(58, False, 0, par["box_sizing"]), font_family=val(61, True, 0, par["font_family"]))
    w = wins[60]
    if w is None or w[1] == 1: out["line_height"] = par["line_height"]
    elif w[1] == 2: out["line_height"] = L5(LNORMAL)
    elif w[1] == 5:
        word = tword(60, txs[60])
        r = None
        if word is not None:
            v = bword(6, word)
            r = L5(lhc(v, *ctx)) if v is not None else lhm(mval(ctx, word), fs)
        out["line_height"] = r if r is not None else par["line_height"]
    else: out["line_height"] = L5(lhc(w[2], *ctx))
    for p, f, ini in [(64, "overflow", 0), (65, "float_side", 0), (66, "clear_side", 0), (67, "position", 0),
                      (73, "opacity", 100)]:
        out[f] = val(p, False, ini, par[f])
    for p, f, inh, ini in BOX3_LENS:
        out[f] = ln(p, inh, ini, par[f])
    for k, side in enumerate(["top", "right", "bottom", "left"]):
        st = val(50 + k, False, 0, par["style_" + side])
        out["style_" + side] = st
        out["border_" + side] = 0 if st <= 1 else ln(46 + k, False, lpx(300), L5(lpx(par["border_" + side])))[2]
        out["colour_" + side] = col(54 + k, par["colour_" + side])
    out["_fns"] = (val, ln, col)
    return out

NBOX3 = _X.NWIN
def x3_init(f, how, ini):
    if how != "l": return int(ini) if not isinstance(ini, tuple) else 0
    return L5({"lauto": LAUTO, "lnormal": LNORMAL, "lpx 0": lpx(0), "mk_len 10 false 0": (10, False, 0)}[ini[0]])

def initial_x3():
    return {_X.LOW[st]: {f: x3_init(f, how, ini) for f, p, how, inh, ini in fs} for st, fs in _X.FIELDS.items()}

def resolve_x3(b, par):
    val, ln, col = b["_fns"]
    out = {}
    for st, fs in _X.FIELDS.items():
        lo, pp, d = _X.LOW[st], par[_X.LOW[st]], {}
        for f, p, how, inh, ini in fs:
            if how == "v": d[f] = val(p, inh, int(ini), pp[f])
            elif how == "l": d[f] = ln(p, inh, x3_init(f, how, ini), pp[f])
            elif how == "w":
                st_ = val(122, False, 0, pp["outline_style"])
                d[f] = 0 if st_ <= 1 else ln(123, False, lpx(300), L5(lpx(pp["outline_width"])))[2]
            else: d[f] = col(124, pp["outline_color"])
        out[lo] = d
    return out

def computed_box3(sheets, path, kin, its, inline, par, env):
    u, ut = wins3(env, sheets[:1], path, kin, [], [])
    a, at = wins3(env, sheets[1:], path, kin, its, inline)
    ws, xs = [], []
    for uw, utx, aw, atx in zip(u, ut, a, at):
        if uw is not None and uw[0] >= 2 ** 31: ws.append(uw); xs.append(utx)
        elif aw is not None: ws.append(aw); xs.append(atx)
        else: ws.append(uw); xs.append(utx)
    b = resolve_b3(ws, xs, par["base"], len(path))
    r = dict(base=b, **resolve_x3(b, par))
    del b["_fns"]
    return r


# ---- (Wave 61) Shadow.antt and Bg.antt, and Cascade3.antt computed_text3.

def vbody_ws(v):
    ws = words(v)
    return ws[:-2] if len(ws) >= 2 and ws[-2] == b"!" and ws[-1] == b"important" else ws

def sh_len(w):
    v = lval(5, bnum(w))
    return None if v is None or (v >> 24) & 127 == 2 else v

def shadows(v):
    ws = vbody_ws(v)
    if ws == [b"none"]: return []
    out, groups, cur = [], [], []
    for w in ws:
        if w == b",": groups.append(cur); cur = []
        else: cur.append(w)
    groups.append(cur)
    for g in groups:
        inset, ls, col, done = False, [], None, False
        for w in g:
            if w == b"inset":
                if inset: return None
                inset, done = True, done or len(ls) > 0
                continue
            l = sh_len(w)
            if l is not None:
                if done or len(ls) >= 4 or (len(ls) == 2 and l >= 2 ** 31): return None
                ls.append(l)
                continue
            c = bcolour(w)
            if c is None or col is not None: return None
            col, done = c, done or len(ls) > 0
        if len(ls) < 2: return None
        ls += [0] * (4 - len(ls))
        col = col or (3, 0)
        out.append((inset, ls[0], ls[1], ls[2], ls[3], col[0], col[1]))
    return out

def split_commas(ws):
    groups, cur = [], []
    for w in ws:
        if w == b",": groups.append(cur); cur = []
        else: cur.append(w)
    return groups + [cur]

SIDES = {b"top": 0, b"right": 9000, b"bottom": 18000, b"left": 27000}
CORNERS = {frozenset((0, 9000)): 100001, frozenset((18000, 9000)): 100002, frozenset((18000, 27000)): 100003,
           frozenset((0, 27000)): 100004}

def stop_of(g):
    c = bcolour(g[0]) if g else None
    if c is None: return None
    if len(g) == 1: return (c[0], c[1], False, 0)
    if len(g) == 2:
        p = lval(5, bnum(g[1]))
        return None if p is None else (c[0], c[1], True, p)
    return None

def dir_of(g):
    if len(g) == 1:
        n = bnum(g[0])
        if n[0] in (2, 4, 5) and not n[1]:
            m = capm(n[2] * 100 + n[3])
            if n[5] == b"deg": return m % 36000
            if n[5] == b"turn": return m * 360 % 36000
        return None
    if g and g[0] == b"to":
        if len(g) == 2: return SIDES.get(g[1])
        if len(g) == 3 and g[1] in SIDES and g[2] in SIDES: return CORNERS.get(frozenset((SIDES[g[1]], SIDES[g[2]])))
    return None

GK = [(b"linear-gradient(", 2), (b"radial-gradient(", 3), (b"repeating-linear-gradient(", 4), (b"repeating-radial-gradient(", 5)]

def gradient(k, w):
    n = 16 if k in (2, 3) else 26
    if len(w) < n + 1 or w[-1] != 41: return None
    gs = split_commas(words(w[n:-1]))
    def stops(l):
        r = [stop_of(g) for g in l]
        return None if any(x is None for x in r) else r
    if stop_of(gs[0]) is not None: d, st = 18000, stops(gs)
    else:
        d = dir_of(gs[0]) if k in (2, 4) else 18000
        st = None if d is None else stops(gs[1:])
    if st is None or len(st) < 2: return None
    return (d, st)

REPEAT = {w: i for i, w in enumerate([b"repeat", b"repeat-x", b"repeat-y", b"no-repeat", b"space", b"round"])}
ATTACH = {b"scroll": 0, b"fixed": 1, b"local": 2}
BBOX = {b"border-box": 0, b"padding-box": 1, b"content-box": 2}
POSW = set(b"left right top bottom center auto cover contain /".split())

def layer(g):
    L = dict(kind=0, url=b"", dir=18000, stops=[], repeat=0, attach=0, origin=0, clip=0, ck=9, col=0, rest=[])
    hi = hr = ha = False
    nb = 0
    for w in g:
        if w == b"none":
            if hi: return None
            hi = True
        elif w.startswith(b"url(") or any(w.startswith(p) for p, _ in GK):
            if hi: return None
            if w.startswith(b"url("): L["kind"], L["url"] = 1, w
            else:
                k = next(k for p, k in GK if w.startswith(p))
                gr = gradient(k, w)
                if gr is None: return None
                L["kind"], L["dir"], L["stops"] = k, gr[0], gr[1]
            hi = True
        elif w in REPEAT:
            if hr: return None
            L["repeat"], hr = REPEAT[w], True
        elif w in ATTACH:
            if ha: return None
            L["attach"], ha = ATTACH[w], True
        elif w in BBOX:
            if nb == 0: L["origin"] = L["clip"] = BBOX[w]
            elif nb == 1: L["clip"] = BBOX[w]
            else: return None
            nb += 1
        else:
            c = bcolour(w)
            if c is not None:
                if L["ck"] != 9: return None
                L["ck"], L["col"] = c
            elif w in POSW or lval(3, bnum(w)) is not None or lval(5, bnum(w)) is not None: L["rest"].append(w)
            else: return None
    return L

def bg_layers(v):
    ls = [layer(g) for g in split_commas(vbody_ws(v))]
    if any(l is None for l in ls): return None
    if any(l["ck"] != 9 for l in ls[:-1]): return None
    return ls

def computed_text3(sheets, path, kin, its, inline, env, p, par):
    u, ut = wins3(env, sheets[:1], path, kin, [], [])
    a, at = wins3(env, sheets[1:], path, kin, its, inline)
    if u[p] is not None and u[p][0] >= 2 ** 31: w, t = u[p], ut[p]
    elif a[p] is not None: w, t = a[p], at[p]
    else: w, t = u[p], ut[p]
    if w is None: return b""
    if w[1] == 1: return par
    if w[1] == 5: return t[1]
    return b""
