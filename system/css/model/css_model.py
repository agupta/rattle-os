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
         b"padding-left": 9, b"font-size": 10, b"background": 11, b"margin": 12, b"padding": 13, b"font": 14}
INHERITED = {0, 2, 3, 5, 7, 10}
WEIGHT = {b"normal": 400, b"bold": 700}
STYLE = {b"normal": 0, b"italic": 1, b"oblique": 2}
ALIGN = {b"left": 0, b"start": 0, b"right": 1, b"end": 1, b"center": 2, b"justify": 3}
DISPLAY = {b"inline": 0, b"block": 1, b"list-item": 2, b"none": 3, b"inline-block": 0, b"flex": 1, b"grid": 1,
           b"table": 1, b"inline-flex": 0, b"inline-grid": 0, b"flow-root": 1, b"contents": 0, b"inline-table": 0}
WS = {b"normal": 0, b"nowrap": 0, b"pre-line": 0, b"pre": 1, b"pre-wrap": 1, b"break-spaces": 1}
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

def box(pad, ws):
    if 1 <= len(ws) <= 4 and all(len_word(pad, w) is not None for w in ws):
        side = 3 if len(ws) == 4 else (0 if len(ws) == 1 else 1)
        return val0(len_word(pad, ws[side]))
    return None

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
    if c < 11: return one(c, opt_or(wide(c, ws), long(c, ws)))
    if c == 11: return one(1, opt_or(wide(1, ws), background(ws)))
    if c == 12: return one(8, opt_or(wide(8, ws), box(False, ws)))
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

# ---- Select.antt

NEVER_SEL = [(0, [("never",)])]

class Sp:
    def __init__(self, out):
        self.out, self.parts, self.cur, self.comb, self.mode = out, [], [], 0, 0
        self.buf, self.aname, self.aop, self.q, self.depth = b"", b"", 0, 0, 0

def push_part(s):
    if s.cur:
        s.parts = s.parts + [(s.comb, s.cur)]; s.cur = []

def end_sel(s):
    invalid = s.mode == 14 or (len(s.cur) == 0 and s.comb == 2)
    push_part(s)
    sel = NEVER_SEL if invalid or not s.parts else s.parts
    n = Sp(s.out + [sel])
    s.__dict__.update(n.__dict__)

def go_bad(s):
    s.depth = 1 if 5 <= s.mode <= 12 else 0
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

def mode0(s, b):
    if is_ws(b):
        if s.cur: push_part(s); s.comb = 1
    elif b == 62:
        if s.cur: push_part(s); s.comb = 2
        elif s.parts and s.comb == 1: s.comb = 2
        else: bad(s, b)
    elif b == 44: end_sel(s)
    elif is_name(b):
        if not s.cur: s.mode, s.buf = 1, bytes([lower(b)])
        else: bad(s, b)
    elif b == 42:
        if not s.cur: s.cur = [("any",)]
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

def fin_pseudo(s):
    if ident_ok(s.buf):
        x = ("link",) if s.buf == b"link" else (("first",) if s.buf == b"first-child" else ("never",))
        s.cur = s.cur + [x]; s.mode = 0
    else:
        go_bad(s)

def attr12(s, b):
    if is_ws(b): return
    if b == 93 and ident_ok(s.aname):
        x = ("eq" if s.aop == 1 else "incl", s.aname, s.buf)
        s.cur = s.cur + [x]; s.aname = b""; s.buf = b""; s.mode = 0
    else:
        bad(s, b)

def attr7(s, b):
    if is_ws(b): return
    if b == 93 and ident_ok(s.aname):
        s.cur = s.cur + [("has", s.aname)]; s.aname = b""; s.mode = 0
    elif b == 61: s.mode, s.aop = 9, 1
    elif b == 126: s.mode = 8
    else: bad(s, b)

def sel_step(s, b):
    m = s.mode
    if m == 0: mode0(s, b)
    elif m <= 3:
        if is_name(b): s.buf += bytes([lower(b) if m == 1 else b])
        else: fin_name(s); again(s, b)
    elif m == 4:
        if is_name(b): s.buf += bytes([lower(b)])
        elif b == 40: bad(s, b)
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
        if b == 61: s.mode, s.aop = 9, 2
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
    elif m == 12: attr12(s, b)
    else: bad_step(s, b)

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
    m = s.mode
    if m in (0, 14): pass
    elif m <= 3: fin_name(s)
    elif m == 4: fin_pseudo(s)
    else: go_bad(s)
    end_sel(s)
    return s.out

# ---- Sheet.antt

MAX_RULES, MAX_DECLS = 10000, 100

def is_media(buf):
    return lows(buf).startswith(b"media") and (len(buf) == 5 or is_ws(byte(buf, 5)) or byte(buf, 5) == 40)

def media_ok(buf):
    ws = words(buf[5:])
    ok = seen = good = only = False
    for w in ws:
        if w == b",": ok, seen, good, only = ok or (seen and good), False, False, False
        elif not seen and not only and w == b"only": only = True
        elif not seen: seen, good = True, w in (b"screen", b"all") or byte(w, 0) == 40
    return len(ws) == 0 or ok or (seen and good)

CLOSER = {40: 41, 91: 93, 123: 125}

class Lx:
    def __init__(self):
        self.mode, self.media, self.inline, self.quote = 0, 0, False, 0
        self.esc = self.incom = self.star = self.slash = False
        self.stack, self.buf, self.val, self.pre, self.decls, self.rules = [], b"", b"", b"", [], []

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

    def open_block(self): self.mode, self.pre, self.buf, self.val, self.decls = 3, self.buf, b"", b"", []

    def end_decl(self):
        self.mode = 3; self.decls = self.decls + decl_of(self.buf, self.val); self.buf = self.val = b""

    def close_rule(self):
        self.mode = 0
        if len(self.rules) < MAX_RULES: self.rules.append((selectors(self.pre), self.decls[:MAX_DECLS]))
        self.pre, self.decls, self.buf, self.val = b"", [], b"", b""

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
            if b == 59: self.mode, self.buf = 0, b""
            elif b == 123:
                if is_media(self.buf) and media_ok(self.buf) and self.media < 1000:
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

def parse(b):
    if b.startswith(b"\xef\xbb\xbf"): b = b[3:]
    s = Lx()
    for c in b: s.step(c)
    if s.mode == 3: s.close_rule()
    elif s.mode == 4: s.end_decl(); s.close_rule()
    return s.rules

def parse_declarations(b):
    s = Lx(); s.mode, s.inline = 3, True
    for c in b: s.step(c)
    if s.mode == 4: s.end_decl()
    return s.decls[:MAX_DECLS]

# ---- Match.antt. An element is (tag, id, [class], [(name, value)], index).

def attr_value(attrs, n):
    for a, v in attrs:
        if a == n: return v
    return None

def simple_ok(x, e):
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
    if k == "link": return tag in (b"a", b"area") and attr_value(attrs, b"href") is not None
    if k == "first": return index == 0
    return False

def sel_k(parts, k, path):
    if k == 0: return True
    if not path: return False
    comb, simples = parts[k - 1] if k - 1 < len(parts) else (0, [])
    if not all(simple_ok(x, path[0]) for x in simples): return False
    if k - 1 == 0: return True
    if comb == 2: return sel_k(parts, k - 1, path[1:])
    return any(sel_k(parts, k - 1, path[j:]) for j in range(1, len(path)))

def matches(sel, path): return sel_k(sel, len(sel), path)

def specificity(sel):
    a = b = c = 0
    for _, simples in sel:
        for x in simples:
            if x[0] == "id": a += 1
            elif x[0] == "tag": c += 1
            elif x[0] == "any": pass
            else: b += 1
    return min(a, 1023) * 1048576 + min(b, 1023) * 1024 + min(c, 1023)

def rule_match(sels, path):
    best = None
    for s in sels:
        if matches(s, path):
            sp = specificity(s)
            best = sp if best is None else max(best, sp)
    return best

# ---- Cascade.antt. A style is a dict of the twelve fields.

FIELDS = ["color", "background", "weight", "italic", "decoration", "lines", "align", "display", "white_space",
          "margin_left", "padding_left", "size"]

def initial():
    return dict(color=0xff000000, background=0, weight=400, italic=0, decoration=0, lines=0, align=0, display=0,
                white_space=0, margin_left=0, padding_left=0, size=3)

def computed(sheets, path, inline, par):
    wins = [None] * 11  # (rank, kind, value)
    def offer(att, sp, d):
        prop, kind, value, imp = d
        r = (2 ** 31 if imp else 0) + (2 ** 30 if att else 0) + sp
        if prop < 11 and (wins[prop] is None or wins[prop][0] <= r):
            wins[prop] = (r, kind, value)
    for rules in sheets:
        for sels, decls in rules:
            sp = rule_match(sels, path)
            if sp is not None:
                for d in decls: offer(False, sp, d)
    for d in inline: offer(True, 0, d)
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
                size=size)

# ---- Print.antt

NAMES = [b"color", b"background-color", b"font-weight", b"font-style", b"text-decoration", b"text-align",
         b"display", b"white-space", b"margin-left", b"padding-left", b"font-size"]

def value_text(p, v):
    if p < 2: return b"transparent" if v == 0 else b"#%06x" % (v % 2 ** 24)
    if p == 2: return b"%d" % v
    if p == 3: return {1: b"italic", 2: b"oblique"}.get(v, b"normal")
    if p == 4:
        if v % 8 == 0: return b"none"
        return b"".join(w + b" " for b_, w in ((1, b"underline"), (2, b"overline"), (4, b"line-through")) if has_bit(v, b_))
    if p == 5: return {1: b"right", 2: b"center", 3: b"justify"}.get(v, b"left")
    if p == 6: return {1: b"block", 2: b"list-item", 3: b"none"}.get(v, b"inline")
    if p == 7: return b"pre" if v == 1 else b"normal"
    if p < 10: return b"%dpx" % v
    return {0: b"xx-small", 1: b"x-small", 2: b"small", 4: b"large", 5: b"x-large", 6: b"xx-large", 7: b"xxx-large",
            8: b"smaller", 9: b"larger"}.get(v, b"medium")

def decl_text(d):
    p, k, v, imp = d
    if p >= 11: return b""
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
    if k == "eq": return b"[" + x[1] + b"=" + quoted(x[2]) + b"]"
    if k == "incl": return b"[" + x[1] + b"~=" + quoted(x[2]) + b"]"
    if k == "link": return b":link"
    if k == "first": return b":first-child"
    return b":never"

def sel_text(sel):
    out = b""
    for comb, simples in sel:
        if out: out += b" > " if comb == 2 else b" "
        out += b"".join(simple_text(x) for x in simples)
    return out

def print_sheet(rules):
    out = b""
    for sels, decls in rules:
        out += b", ".join(sel_text(s) for s in sels) + b"{" + b"".join(decl_text(d) for d in decls) + b"}\n"
    return out
