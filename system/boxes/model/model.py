"""A Python model of boxes' specs (specs/*.antt), written function by function from them, with the
console font (`Console`: gfx's character font scaled by `scale_of`) and of the painter (display
list, glyph masks blended in the text colour, pictures scaled by nearest neighbour), and of the
demo's random pages and picture. `check.py` compares its pictures with the Rattle demo's, pixel
for pixel.

Natural-number subtraction in the specs is truncated at 0: here `sub`.
"""

import os
import re

TOP = 2**32 - 1
MAXD = 65535


def sat(x):
    return min(x, TOP)


def sadd(a, b):
    return sat(a + b)


def sub(a, b):
    return a - b if a > b else 0


# ---------------------------------------------------------------- data
class Len:
    def __init__(self, kind=0, v=0):
        self.kind, self.v = kind, v


def auto():
    return Len(0, 0)


def px(v):
    return Len(1, v)


def pct(v):
    return Len(2, v)


class Style:
    def __init__(self, display):
        self.display = display
        self.width = auto()
        self.height = auto()
        self.min_width = auto()
        self.max_width = auto()
        self.min_height = auto()
        self.max_height = auto()
        self.margin_top = px(0)
        self.margin_right = px(0)
        self.margin_bottom = px(0)
        self.margin_left = px(0)
        self.padding_top = self.padding_right = self.padding_bottom = self.padding_left = 0
        self.border_top = self.border_right = self.border_bottom = self.border_left = 0
        self.border_box = False
        self.text_align = 0
        self.line_height = 20
        self.font_size = 16
        self.bold = False
        self.white_space = 0
        self.color = 0xFF1E2430
        self.background = 0
        self.border_color = 0
        self.list_style = 0
        self.list_number = 0


class Rec:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def copy(self, **kw):
        r = Rec(**self.__dict__)
        r.__dict__.update(kw)
        return r


# ---------------------------------------------------------------- Metrics (the console font)
def scale_of(p):
    return min(4, max(1, (p + 8) // 16))


def utf8_decode(bs):
    """gfx's decoder (specs/Decode.antt): each maximal subpart of an ill-formed sequence is U+FFFD,
    as Python's own decoder does it."""
    return [ord(c) for c in bytes(bs).decode('utf-8', 'replace')]


def cwidth(k, p, t):
    return sat(8 * scale_of(p) * len(utf8_decode(t)))


class Ext:
    def __init__(self):
        self.family = 0
        self.italic = False
        self.valign = 0
        self.decoration = 0
        self.text_indent = Len(0, 0)
        self.letter_spacing = 0
        self.word_spacing = 0
        self.overflow = 0
        self.hidden = False
        self.opacity = 255
        self.radius = 0
        self.marker_outside = False
        self.line_break = False
        self.float = 0
        self.clear = 0
        self.vbase = 0
        self.position = 0
        self.off_top = Len(0, 0)
        self.off_right = Len(0, 0)
        self.off_bottom = Len(0, 0)
        self.off_left = Len(0, 0)
        self.off_neg = 0
        self.z_index = 0
        self.colspan = 0
        self.bspace = 0
        self.flex_dir = 0
        self.flex_wrap = 0
        self.justify = 0
        self.align_items = 0
        self.align_self = 0
        self.align_content = 0
        self.grow = 0
        self.shrink = 100
        self.basis = Len(0, 0)
        self.order = 0
        self.row_gap = Len(0, 0)
        self.col_gap = Len(0, 0)


def key_of(bold, e):
    return (e.family if e.family < 3 else 0) * 4 + (2 if bold else 0) + (1 if e.italic else 0)


# ---------------------------------------------------------------- Width
def is_calc(l):
    return 16 <= l.kind < 28


def calc_px(l, base):
    """Wave 70: kind 16 + 4 op + 2 pn + xn, v = P * 65536 + X (specs.calc_px)."""
    k = l.kind - 16
    op, an, bn = k // 4, (k // 2) % 2 == 1, k % 2 == 1
    a = sat(l.v // 65536 * base // 10000)
    b = l.v % 65536
    if op == 0:
        r = (0 if bn else b - a) if an else ((a - b) if bn else a + b)
    elif op == 1:
        r = 0 if (an or bn) else min(a, b)
    else:
        r = (0 if bn else b) if an else (a if bn else max(a, b))
    return sat(max(r, 0))


def is_auto(l):
    return not (l.kind == 1 or l.kind == 2 or is_calc(l))


def px_of(l, base):
    if l.kind == 1:
        return l.v
    if l.kind == 2:
        return sat(l.v * base // 100)
    if is_calc(l):
        return calc_px(l, base)
    return 0


def hpad(s):
    return s.padding_left + s.padding_right + s.border_left + s.border_right


def vpad(s):
    return s.padding_top + s.padding_bottom + s.border_top + s.border_bottom


def content_of(s, pad, v):
    return sub(v, pad) if s.border_box else v


def mlv(s, cw):
    return px_of(s.margin_left, cw)


def mrv(s, cw):
    return px_of(s.margin_right, cw)


def mtv(s, cw):
    return px_of(s.margin_top, cw)


def mbv(s, cw):
    return px_of(s.margin_bottom, cw)


def wspec(s, cw):
    return None if is_auto(s.width) else content_of(s, hpad(s), px_of(s.width, cw))


def wmin(s, cw):
    return 0 if is_auto(s.min_width) else content_of(s, hpad(s), px_of(s.min_width, cw))


def wclamp(s, cw, t):
    m = t if is_auto(s.max_width) else min(t, content_of(s, hpad(s), px_of(s.max_width, cw)))
    return max(wmin(s, cw), m)


def used_w(s, cw):
    w = wspec(s, cw)
    return wclamp(s, cw, sub(cw, mlv(s, cw) + mrv(s, cw) + hpad(s)) if w is None else w)


def wrest(s, cw):
    return sub(cw, used_w(s, cw) + hpad(s))


def used_ml(s, cw):
    if is_auto(s.margin_left):
        return wrest(s, cw) // 2 if is_auto(s.margin_right) else sub(wrest(s, cw), mrv(s, cw))
    return mlv(s, cw)


def used_mr(s, cw):
    return sub(wrest(s, cw), used_ml(s, cw))


def wanted(s, cw):
    w = wspec(s, cw)
    return mlv(s, cw) + mrv(s, cw) + hpad(s) + max(wmin(s, cw), 0 if w is None else w)


def hlen(l, hs, ch):
    if l.kind == 1:
        return l.v
    if l.kind == 2 and hs:
        return sat(l.v * ch // 100)
    if is_calc(l) and hs:
        return calc_px(l, ch)
    return None


def hclamp(s, hs, ch, t):
    a = hlen(s.min_height, hs, ch)
    b = hlen(s.max_height, hs, ch)
    lo = 0 if a is None else content_of(s, vpad(s), a)
    hi = t if b is None else min(t, content_of(s, vpad(s), b))
    return max(lo, hi)


def hspec(s, hs, ch):
    v = hlen(s.height, hs, ch)
    return None if v is None else hclamp(s, hs, ch, content_of(s, vpad(s), v))


# ---------------------------------------------------------------- Inline
def is_ws(b):
    return b in (32, 9, 10, 13, 12)


def collapses(m):
    return not (m == 1 or m == 3)


def wraps(m):
    return not (m == 1 or m == 2)


def keeps_nl(m):
    return m in (1, 3, 4)


def ts_of(s, e):
    sc = scale_of(s.font_size)
    k = key_of(s.bold, e)
    return Rec(s=s, e=e, asc=13 * sc, desc=3 * sc, lgap=0,
               spw=sat(cwidth(k, s.font_size, [32]) + e.letter_spacing + e.word_spacing), ib=0)


def tkey(t):
    return key_of(t.s.bold, t.e)


def em_of(t):
    return sat(t.asc + t.desc)


def lh_of(t):
    n = sat(em_of(t) + t.lgap) if t.s.line_height == 0 else t.s.line_height
    return max(n, em_of(t))


def t_a(t):
    return t.asc + sub(lh_of(t), em_of(t)) // 2


def t_d(t):
    return sub(lh_of(t), t_a(t))


def gap_of(t, sp, empty):
    if collapses(t.s.white_space):
        return t.spw if sp > 0 and not empty else 0
    return sat(sp * t.spw)


def brk_of(t, sp):
    return sp > 0 and wraps(t.s.white_space)


def vis_color(t):
    return 0 if t.e.hidden else t.s.color


def piece(**kw):
    d = dict(kind=0, src=0, x=0, w=0, up=0, bh=0, a=0, dn=0, brk=False, key=0, px=0, color=0,
             img=0, off=0, len=0, num=0, deco=0, ls=0, va=0, ib=0, ly=0)
    d.update(kw)
    return Rec(**d)


def word_piece(i, st):
    t = st.tx
    word = st.text[st.ws:]
    w = sat(cwidth(tkey(t), t.s.font_size, word) + t.e.letter_spacing * len(utf8_decode(word)))
    return piece(kind=2, src=i, w=w, up=t.asc, bh=em_of(t), a=t_a(t), dn=t_d(t), brk=brk_of(t, st.sp),
                 key=tkey(t), px=t.s.font_size, color=vis_color(t), off=st.ws, len=len(st.text) - st.ws,
                 deco=t.e.decoration, ls=t.e.letter_spacing, ib=t.ib, ly=st.cur.layer)


def va_up(t, v, h):
    if v == 1:
        return t_a(t)
    if v == 2:
        return h // 2 + t.asc // 4
    if v == 3:
        return sub(h, t_d(t))
    if v == 4:
        return t.asc
    if v == 5:
        return sub(h, t.desc)
    if v == 6:
        return min(t.e.vbase, h)
    return h


def va_of(v):
    return 1 if v == 1 else 2 if v == 3 else 0


def image_piece(i, st, w, h, ident):
    up = sat(va_up(st.tx, st.tx.e.valign, h))
    return piece(kind=3, src=i, w=w, up=up, bh=h, a=up, dn=sub(h, up), brk=wraps(st.tx.s.white_space),
                 color=0 if st.tx.e.hidden else 0xFF000000, img=ident, va=va_of(st.tx.e.valign), ib=st.tx.ib,
                 ly=st.cur.layer)


def deco_inl(s):
    return hpad(s) + vpad(s) > 0 or s.background // 16777216 > 0


def ibox_of(st, t):
    return Rec(parent=st.tx.ib, bg=0 if t.e.hidden else t.s.background, bc=0 if t.e.hidden else t.s.border_color,
               bt=t.s.border_top, br=t.s.border_right, bb=t.s.border_bottom, bl=t.s.border_left,
               pt=t.s.padding_top, pb=t.s.padding_bottom, asc=t.asc, desc=t.desc)


def spacer(k, i, b, w, ident, ly):
    return piece(kind=k, src=i, w=w, brk=b, ib=ident, ly=ly)


def mtext(n):
    if n < 10:
        return [48 + n % 10, 46]
    if n < 100:
        return [48 + n // 10 % 10, 48 + n % 10, 46]
    return [48 + n // 100 % 10, 48 + n // 10 % 10, 48 + n % 10, 46]


def marker_piece(i, st, s):
    t = st.tx
    w = t.spw if s.list_style == 1 else sat(cwidth(tkey(t), t.s.font_size, mtext(s.list_number)))
    return piece(kind=4, src=i, w=w, up=t.asc, bh=em_of(t), a=t_a(t), dn=t_d(t), brk=False, key=tkey(t),
                 px=t.s.font_size, color=vis_color(t), num=0 if s.list_style == 1 else s.list_number, ly=st.cur.layer)


def frag(**kw):
    d = dict(kind=0, depth=0, src=0, x=0, y=0, w=0, h=0, cx=0, cy=0, cw=0, mx0=0, mx1=0, want=0, brk=False,
             key=0, px=0, base=0, color=0, img=0, off=0, len=0, num=0, deco=0, ls=0, ib=0, bg=0, bc=0, bt=0,
             br=0, bb=0, bl=0, ov=0, slot=0, fl=0, layer=0, bfc=0, nf=0, fix=False)
    d.update(kw)
    return Rec(**d)


def l_top(st):
    return sadd(st.cur.y, st.cur.pm)


def is_va(p):
    return p.va in (1, 2)


def l_a(st, l):
    return max([t_a(st.cur.style)] + [p.a for p in l if not is_va(p)])


def l_d(st, l):
    return max([t_d(st.cur.style)] + [p.dn for p in l if not is_va(p)])


def l_h(st, l):
    return max([l_a(st, l) + l_d(st, l)] + [p.bh for p in l if is_va(p)])


def l_off(st, w, l):
    r = max([0] + [p.x + p.w for p in l])
    if st.cur.style.s.text_align == 1:
        return sub(w, r)
    if st.cur.style.s.text_align == 2:
        return sub(w, r) // 2
    return 0


# ---------------------------------------------------------------- Floats (specs/Float.antt)
def meets(b, y, hh, g):
    return g.bfc == b and g.y < y + hh and y < g.y + g.h


def sp_l(cx, cw, b, fs, y, hh):
    m = cx
    for g in fs:
        if meets(b, y, hh, g) and g.side == 1:
            m = max(m, g.x + g.w)
    return sat(min(cx + cw, m))


def sp_r(cx, cw, b, fs, y, hh):
    m = cx + cw
    for g in fs:
        if meets(b, y, hh, g) and g.side != 1:
            m = min(m, g.x)
    return sat(max(sp_l(cx, cw, b, fs, y, hh), min(cx + cw, m)))


def any_meet(b, fs, y, hh):
    return any(meets(b, y, hh, g) for g in fs)


def sp_room(cx, cw, b, fs, y, hh, need):
    l, r = sp_l(cx, cw, b, fs, y, hh), sp_r(cx, cw, b, fs, y, hh)
    return l < r and need <= r - l


def sp_fits(cx, cw, b, fs, y, hh, need):
    return not any_meet(b, fs, y, hh) or sp_room(cx, cw, b, fs, y, hh, need)


def fbot(b, fs):
    return max([0] + [g.y + g.h for g in fs if g.bfc == b])


def cbot(b, k, fs):
    return sat(max([0] + [g.y + g.h for g in fs if g.bfc == b and (k == 3 or g.side == k)]))


def ftop(b, fs):
    return max([0] + [g.y for g in fs if g.bfc == b])


def next_y(b, fs, y, hh):
    m = max(y, fbot(b, fs))
    for g in fs:
        if meets(b, y, hh, g):
            m = min(m, g.y + g.h)
    return m


def band(ks, cx, cw, b, fs, hh, need, y):
    for _ in ks:
        if sp_fits(cx, cw, b, fs, y, hh, need):
            return y
        y = next_y(b, fs, y, hh)
    return max(y, fbot(b, fs))


def fl_x(side, cx, cw, b, fs, w, y):
    if sp_room(cx, cw, b, fs, y, TOP, w):
        return sp_l(cx, cw, b, fs, y, TOP) if side == 1 else sub(sp_r(cx, cw, b, fs, y, TOP), w)
    return cx


def apart(f, g):
    return f.y + f.h <= g.y or g.y + g.h <= f.y or f.x + f.w <= g.x or g.x + g.w <= f.x


def fone(g):
    return (g.cx <= g.x and (g.x + g.w <= g.cx + g.cw or g.cw < g.w) and g.top0 <= g.y
            and g.x + g.w <= TOP and g.y + g.h <= TOP)


def fok(fs, g):
    return fone(g) and all(f.bfc != g.bfc or (apart(f, g) and f.y <= g.y) for f in fs)


def lplace(st, hh, need):
    c = st.cur
    y = sat(band(st.flog, c.cx, c.cw, c.bfc, st.flog, hh, need, l_top(st)))
    if sp_room(c.cx, c.cw, c.bfc, st.flog, y, hh, need):
        l = sp_l(c.cx, c.cw, c.bfc, st.flog, y, hh)
        return y, l, sp_r(c.cx, c.cw, c.bfc, st.flog, y, hh) - l
    return y, c.cx, c.cw


def lavail(st):
    return lplace(st, t_a(st.cur.style) + t_d(st.cur.style), 0)[2]


def ptop(y, a, hh, p):
    if p.va == 1:
        return y
    if p.va == 2:
        return sadd(y, sub(hh, p.bh))
    return sadd(y, sub(a, p.up))


def piece_frag(b, y, a, hh, d, p):
    x = sadd(b, p.x)
    top = ptop(y, a, hh, p)
    w = sadd(x, p.w) - x
    return frag(kind=p.kind, depth=d, src=p.src, x=x, y=top, w=w, h=sadd(top, p.bh) - top, cx=x, cy=top, cw=w,
                mx0=x, mx1=sadd(x, p.w), brk=p.brk, key=p.key, px=p.px, base=p.up, color=p.color, img=p.img,
                off=p.off, len=p.len, num=p.num, deco=p.deco, ls=p.ls, ib=p.ib, layer=p.ly)


def emit(st, l):
    a, hh = l_a(st, l), l_h(st, l)
    r = max([0] + [p.x + p.w for p in l])
    y, lx, lw = lplace(st, hh, r)
    b = sadd(lx, l_off(st, lw, l))
    for p in l:
        st.out.append(piece_frag(b, y, a, hh, st.cur.depth + 1, p))
    c = st.cur
    st.out.append(frag(kind=1, depth=c.depth, x=lx, y=y, w=lw, h=sadd(y, hh) - y, cx=lx, cy=y, cw=lw,
                       mx0=lx, mx1=sadd(lx, lw), want=sat(r), base=a, layer=c.layer, bfc=c.bfc,
                       nf=len(st.flog)))
    st.cur = c.copy(y=sadd(y, hh), pm=0, ab=False)
    st.line = []
    st.lw = 0


def put(p, x):
    return p.copy(x=x, w=sadd(x, p.w) - x)


def append_at(st, p, x):
    st.line.append(put(p, x))
    st.lw = sadd(x, p.w)


def lbk(l):
    b = 0
    for j in range(1, len(l)):
        if l[j].brk:
            b = j
    return b


def carry(st, p, g, k):
    line, lw = st.line, st.lw
    xk = line[k].x if k < len(line) else 0
    emit(st, line[:k])
    st.line = [q.copy(x=sub(q.x, xk)) for q in line[k:]]
    st.lw = sub(lw, xk)
    append_at(st, p, sadd(st.lw, g))


def add_piece(st, p, g):
    if len(st.line) == 0 or st.lw + g + p.w <= lavail(st):
        append_at(st, p, sadd(st.lw, g))
    elif p.brk:
        emit(st, st.line)
        append_at(st, p, 0)
    elif lbk(st.line) > 0:
        carry(st, p, g, lbk(st.line))
    else:
        append_at(st, p, sadd(st.lw, g))


def end_word(i, st):
    if st.ws < len(st.text):
        p = word_piece(i, st)
        g = gap_of(st.tx, st.sp, len(st.line) == 0)
        add_piece(st, p, g)
        st.ws = len(st.text)
        st.sp = 0


def ws_byte(st, b):
    if b == 10 and keeps_nl(st.tx.s.white_space):
        emit(st, st.line)
        st.sp = 0
    else:
        st.sp = 1 if collapses(st.tx.s.white_space) else sat(st.sp + 1)


def text_run(i, st, t):
    for b in t:
        if is_ws(b):
            end_word(i, st)
            ws_byte(st, b)
        else:
            st.text.append(b)
    end_word(i, st)


def image_run(i, st, w, h, ident):
    add_piece(st, image_piece(i, st, w, h, ident), gap_of(st.tx, st.sp, len(st.line) == 0))
    st.sp = 0


def bound(st):
    if st.line:
        emit(st, st.line)
    st.sp = 0
    st.lw = 0


def mark(i, s, st):
    if s.display == 4 and s.list_style in (1, 2):
        add_piece(st, marker_piece(i, st, s), 0)
        st.sp = 1


# ---------------------------------------------------------------- Flow
def f_top(c, s):
    t = c.y if c.ab else sadd(c.y, max(c.pm, max(mtv(s, c.cw), c.fc)))
    return max(t, sat(c.cl))


def icx(c):
    return sadd(c.cx, min(c.nl, c.cw))


def icw(c):
    return sub(c.cw, c.nl + c.nr)


def f_left(c, s):
    return sadd(icx(c), used_ml(s, icw(c)))


def f_right(c, s):
    return sadd(f_left(c, s), used_w(s, icw(c)) + hpad(s))


def open_frame(i, n, m, c, tx, t):
    s = t.s
    return Rec(saved=c, tx=tx, style=t, src=i, start=n, slot=m, x=f_left(c, s), y=f_top(c, s),
               w=f_right(c, s) - f_left(c, s), mx0=icx(c), mx1=sadd(f_right(c, s), used_mr(s, icw(c))),
               want=sat(sat(wanted(s, icw(c))) + sub(c.cw, icw(c))),
               ccx=sadd(f_left(c, s), s.border_left + s.padding_left),
               ccw=sat(used_w(s, icw(c))), ccy=sadd(f_top(c, s), s.border_top + s.padding_top), fl=0, root=t.e.overflow > 0, my=0,
               y0=0)


def child_cur(c, t, f):
    h = hspec(t.s, c.hset, c.ch)
    s = t
    return Rec(cnt=0, depth=c.depth + 1, cx=f.ccx, cw=f.ccw, cy=f.ccy, hset=h is not None, ch=0 if h is None else sat(h),
               y=f.ccy, pm=0, style=s, ab=c.fa, fc=0, fa=False, bfc=sat(f.src + 1) if f.root else c.bfc,
               layer=c.layer, cl=0, nl=0, nr=0)


def open_block(i, st, s):
    f = open_frame(i, len(st.out), len(st.boxes), st.cur, st.tx, s)
    st.frames.append(f)
    st.boxes.append(None)
    st.kinds.append(True)
    st.cur = child_cur(st.cur, s, f)
    st.tx = s
    st.lw = sat(px_of(s.e.text_indent, st.cur.cw))


def li_num(c, s):
    if s.list_number == 0:
        return c.cnt + 1 if c.cnt < TOP else c.cnt
    return s.list_number


def thin_top(s):
    return s.border_top + s.padding_top == 0


def fc_step(s, inner):
    if s.display in (1, 4) and s.margin_top.kind != 2:
        w = (0 if inner is None else inner) if s.display == 1 and thin_top(s) else 0
        return max(px_of(s.margin_top, 0), w)
    return None


def fc_go(m, items):
    if not items:
        return None
    it = items[0]
    if it[0] in ('open', 'openx'):
        s = it[1]
        if it[0] == 'openx' and (it[2].line_break or it[2].float > 0 or it[2].clear > 0):
            return None
        if it[0] == 'openx' and it[2].overflow > 0:
            return fc_step(s, None)
        return fc_step(s, fc_go(s.white_space, items[1:]))
    if it[0] == 'text':
        if collapses(m) and not keeps_nl(m) and all(is_ws(b) for b in it[1]):
            return fc_go(m, items[1:])
    return None


def fc_of(st, s, e, rest):
    if s.display == 1 and e.overflow == 0 and thin_top(s) and st.cur.depth + 1 < MAXD:
        return fc_go(s.white_space, rest)
    return None


def nauto(l):
    return Len(1, 0) if is_auto(l) else l


def fl_style(s):
    t = Style(1)
    t.__dict__.update(s.__dict__)
    t.display = 1
    t.margin_left = nauto(s.margin_left)
    t.margin_right = nauto(s.margin_right)
    t.list_style = 0
    return t


def bfc_set(st, s):
    c = st.cur
    y = f_top(c, s)
    if any_meet(c.bfc, st.flog, y, TOP):
        l = sp_l(c.cx, c.cw, c.bfc, st.flog, y, TOP)
        r = sp_r(c.cx, c.cw, c.bfc, st.flog, y, TOP)
        if wanted(s, sub(r, l)) <= sub(r, l):
            st.cur = c.copy(nl=min(sub(l, c.cx), c.cw), nr=min(sub(c.cx + c.cw, r), c.cw))
        else:
            st.cur = c.copy(cl=cbot(c.bfc, 3, st.flog))


def clset(st, s, e):
    if e.clear > 0:
        st.cur = st.cur.copy(cl=cbot(st.cur.bfc, e.clear, st.flog))
    elif e.overflow > 0:
        bfc_set(st, s)


def wpx(t, w):
    return sat(cwidth(tkey(t), t.s.font_size, w) + t.e.letter_spacing * len(utf8_decode(w)))


def tw_flush(t, line, w):
    if not w:
        return line
    return sat(line + (t.spw if line > 0 else 0) + wpx(t, w))


def tw(t, line, b):
    s = 0
    for k, c in enumerate(b):
        if is_ws(c):
            line = tw_flush(t, line, b[s:k])
            s = k + 1
    return tw_flush(t, line, b[s:])


def fit_atom(t, line, w):
    return sat(line + (t.spw if line > 0 else 0) + w)


def fit_bw(s, cw):
    return 0 if is_auto(s.width) else sat(mlv(s, cw) + (used_w(s, cw) + hpad(s)) + mrv(s, cw))


def fit_w(t, cw, rest):
    sk, ks, line, best = 0, [], 0, 0
    for it in rest:
        tag = it[0]
        if tag in ('open', 'openx'):
            s = it[1]
            e = it[2] if tag == 'openx' else Ext()
            if sk > 0 or s.display == 3:
                sk = (sk + 1 if sk < TOP else sk) if sk > 0 else 1
            else:
                blk = s.display in (1, 4) or e.float > 0
                ks.append(blk and not e.line_break)
                if e.line_break:
                    best, line = max(best, line), 0
                elif blk:
                    best, line = max(max(best, line), fit_bw(s, cw)), 0
        elif tag == 'close':
            if sk > 0:
                sk -= 1
            elif not ks:
                return max(best, line)
            elif ks.pop():
                best, line = max(best, line), 0
        elif tag == 'text':
            if sk == 0:
                line = tw(t, line, it[1])
        elif tag == 'img':
            if sk == 0:
                line = fit_atom(t, line, img_w(cw, it[1], it[2], it[3]))
        else:
            if sk == 0:
                line = fit_atom(t, line, it[1])
    return max(best, line)


def fl_u(cw, t, rest):
    s = t.s
    if is_auto(s.width):
        return wclamp(s, cw, min(sub(cw, mlv(s, cw) + mrv(s, cw) + hpad(s)), sat(fit_w(t, cw, rest))))
    return used_w(s, cw)


def fl_w(c, s, u):
    return sat(mlv(s, c.cw) + (u + hpad(s)) + mrv(s, c.cw))


def float_frame(i, n, m, st, tx, t, u):
    c, s = st.cur, t.s
    side = 1 if t.e.float == 1 else 2
    W = fl_w(c, s, u)
    y0 = max(max(l_top(st), ftop(c.bfc, st.flog)), cbot(c.bfc, t.e.clear, st.flog) if t.e.clear > 0 else 0)
    top = sat(band(st.flog, c.cx, c.cw, c.bfc, st.flog, TOP, W, y0))
    left = fl_x(side, c.cx, c.cw, c.bfc, st.flog, W, top)
    x = sadd(left, mlv(s, c.cw))
    y = sadd(top, mtv(s, c.cw))
    return Rec(saved=c, tx=tx, style=t, src=i, start=n, slot=m, x=x, y=y, w=sadd(x, u + hpad(s)) - x,
               mx0=left, mx1=sadd(left, W), want=W, ccx=sadd(x, s.border_left + s.padding_left),
               ccw=sat(u), ccy=sadd(y, s.border_top + s.padding_top), fl=side, root=True, my=top,
               y0=y0)


def open_float(i, st, s, u):
    f = float_frame(i, len(st.out), len(st.boxes), st, st.tx, s, u)
    st.frames.append(f)
    st.boxes.append(None)
    st.kinds.append(True)
    st.cur = child_cur(st.cur, s, f).copy(ab=False, layer=min(255, st.cur.layer + 1))
    st.tx = s
    st.lw = sat(px_of(s.e.text_indent, st.cur.cw))


def open_el(i, st, s, e, rest):
    if s.display == 3:
        st.skip = 1
    elif e.line_break:
        t = inl_ts(st, s, e)
        emit(st, st.line)
        st.sp = 0
        open_inline(st, t)
    elif e.float > 0 and st.cur.depth < MAXD:
        bound(st)
        t = ts_of(fl_style(s), e)
        open_float(i, st, t, fl_u(st.cur.cw, t, rest))
    elif s.display in (1, 4) and st.cur.depth < MAXD:
        n = li_num(st.cur, s)
        if s.display == 4:
            st.cur = st.cur.copy(cnt=n)
        k = fc_of(st, s, e, rest)
        st.cur = st.cur.copy(fc=sat(0 if k is None else k), fa=k is not None)
        bound(st)
        clset(st, s, e)
        open_block(i, st, ts_of(s, e))
        s2 = Rec(**s.__dict__)
        s2.list_number = n
        mark(i, s2, st)
    else:
        open_inl(i, st, s, e)


def open_inline(st, t):
    st.txs.append(st.tx)
    st.kinds.append(False)
    st.tx = t


def inl_ts(st, s, e):
    t = ts_of(s, e)
    t.ib = st.tx.ib
    return t


def open_inl(i, st, s, e):
    if deco_inl(s):
        t = ts_of(s, e)
        t.ib = sat(len(st.ibs) + 1)
        bx = ibox_of(st, t)
        g = gap_of(st.tx, st.sp, len(st.line) == 0)
        p = spacer(5, i, brk_of(st.tx, st.sp), sat(s.border_left + s.padding_left), t.ib, st.cur.layer)
        open_inline(st, t)
        st.ibs.append(bx)
        add_piece(st, p, g)
        st.sp = 0
    else:
        open_inline(st, inl_ts(st, s, e))


def bthru(f, c):
    return f.style.s.padding_bottom + f.style.s.border_bottom == 0 and not c.hset and not f.root


def used_h(f, c):
    if c.hset:
        return c.ch
    top = c.y if bthru(f, c) else sat(c.y + c.pm)
    return hclamp(f.style.s, f.saved.hset, f.saved.ch, sub(top, c.cy))


def bottom_of(f, c):
    return sadd(c.cy, used_h(f, c) + f.style.s.padding_bottom + f.style.s.border_bottom)


def close_el(i, st):
    if not st.kinds:
        return
    k = st.kinds.pop()
    if k:
        bound(st)
        if not st.frames:
            return
        f = st.frames.pop()
        if f.fl > 0:
            end_float(st, f)
            return
        fs = f.style.s
        e = (len(st.out) == f.start and vpad(fs) == 0 and used_h(f, st.cur) == 0 and not f.root
             and f.saved.cl == 0)
        c = grow(st) if f.root else st.cur
        top = f.saved.y if e else f.y
        bot = f.saved.y if e else bottom_of(f, c)
        mb = sat(mbv(fs, f.saved.cw))
        if e:
            pm = max(f.saved.pm, mb) if f.saved.ab else max(f.saved.pm, max(sat(mtv(fs, f.saved.cw)), mb))
        elif bthru(f, c):
            pm = max(mb, c.pm)
        else:
            pm = mb
        st.out.append(frag(kind=0, depth=f.saved.depth, src=f.src, x=f.x, y=top, w=f.w, h=sub(bot, top), cx=c.cx,
                           cy=c.cy, cw=c.cw, mx0=f.mx0, mx1=f.mx1, want=f.want,
                           bg=0 if f.style.e.hidden else f.style.s.background,
                           bc=0 if f.style.e.hidden else f.style.s.border_color,
                           bt=f.style.s.border_top, br=f.style.s.border_right, bb=f.style.s.border_bottom,
                           bl=f.style.s.border_left, ov=f.style.e.overflow, slot=f.slot, layer=f.saved.layer,
                           bfc=f.saved.bfc))
        fs = f.style.s
        if f.slot < len(st.boxes):
            hid = f.style.e.hidden
            st.boxes[f.slot] = Rec(x=f.x, y=top, w=f.w, h=sub(bot, top), bg=0 if hid else fs.background,
                                   bt=fs.border_top, br=fs.border_right, bb=fs.border_bottom,
                                   bl=fs.border_left, bc=0 if hid else fs.border_color, layer=f.saved.layer)
        st.cur = f.saved.copy(y=bot, pm=pm, ab=False, fc=0, fa=False, cl=0, nl=0, nr=0)
        st.tx = f.tx
    elif st.txs:
        t = st.txs.pop()
        if t.ib != st.tx.ib:
            add_piece(st, spacer(6, i, False, sat(st.tx.s.padding_right + st.tx.s.border_right), st.tx.ib,
                                 st.cur.layer), 0)
        st.tx = t


def grow(st):
    return st.cur.copy(y=max(sat(st.cur.y + st.cur.pm), sat(fbot(st.cur.bfc, st.flog))), pm=0)


def end_float(st, f):
    c = grow(st)
    fs = f.style.s
    bot = bottom_of(f, c)
    hid = f.style.e.hidden
    st.out.append(frag(kind=0, depth=f.saved.depth, src=f.src, x=f.x, y=f.y, w=f.w, h=sub(bot, f.y), cx=c.cx, cy=c.cy,
                       cw=c.cw, mx0=f.mx0, mx1=f.mx1, want=f.want, bg=0 if hid else fs.background,
                       bc=0 if hid else fs.border_color, bt=fs.border_top, br=fs.border_right, bb=fs.border_bottom,
                       bl=fs.border_left, ov=f.style.e.overflow, slot=f.slot, fl=f.fl, layer=c.layer,
                       bfc=f.saved.bfc))
    if f.slot < len(st.boxes):
        st.boxes[f.slot] = Rec(x=f.x, y=f.y, w=f.w, h=sub(bot, f.y), bg=0 if hid else fs.background,
                               bt=fs.border_top, br=fs.border_right, bb=fs.border_bottom, bl=fs.border_left,
                               bc=0 if hid else fs.border_color, layer=c.layer)
    g = Rec(bfc=f.saved.bfc, side=f.fl, x=f.mx0, y=f.my, w=sub(f.mx1, f.mx0),
            h=sub(sadd(bot, sat(mbv(fs, f.saved.cw))), f.my), cx=f.saved.cx, cw=f.saved.cw, top0=f.y0, src=f.src)
    if fok(st.flog, g):
        st.flog.append(g)
    st.cur = f.saved
    st.tx = f.tx


def img_w(cw, s, iw, ih):
    if is_auto(s.width):
        if s.height.kind == 1:
            return iw if ih == 0 else sat(s.height.v * iw // ih)
        return iw
    return px_of(s.width, cw)


def img_h(cw, s, iw, ih):
    if s.height.kind == 1:
        return s.height.v
    if is_auto(s.width) or iw == 0:
        return ih
    return sat(px_of(s.width, cw) * ih // iw)


def init(vw, rt):
    return Rec(out=[], boxes=[], frames=[], txs=[], kinds=[], tx=rt, skip=0, line=[], lw=0, sp=0, text=[], ws=0, ibs=[],
               flog=[],
               cur=Rec(cnt=0, depth=0, cx=0, cw=vw, cy=0, hset=False, ch=0, y=0, pm=0, style=rt, ab=False, fc=0,
                       fa=False, bfc=0, layer=0, cl=0, nl=0, nr=0))


def step(st, i, it, rest):
    tag = it[0]
    if tag in ('open', 'openx'):
        if st.skip > 0:
            st.skip = st.skip + 1 if st.skip < TOP else st.skip
        else:
            open_el(i, st, it[1], it[2] if tag == 'openx' else Ext(), rest)
    elif tag == 'close':
        if st.skip > 0:
            st.skip -= 1
        else:
            close_el(i, st)
    elif tag == 'text':
        if st.skip == 0:
            text_run(i, st, it[1])
    elif tag == 'img':
        if st.skip == 0:
            cw = st.cur.cw
            image_run(i, st, img_w(cw, it[1], it[2], it[3]), img_h(cw, it[1], it[2], it[3]), it[4])
    else:
        if st.skip == 0:
            image_run(i, st, it[1], it[2], it[3])


def finish(st):
    for _ in range(len(st.kinds)):
        close_el(0, st)
    bound(st)
    return Rec(frags=st.out, boxes=st.boxes, text=st.text,
               height=max(sat(st.cur.y + st.cur.pm), sat(fbot(0, st.flog))), ibs=st.ibs, floats=st.flog)


def layout(items, vw, root):
    st = init(vw, ts_of(root, Ext()))
    for i, it in enumerate(items):
        step(st, i, it, items[i + 1:])
    return finish(st)


# ---------------------------------------------------------------- Paint
def load_glyphs():
    here = os.path.dirname(os.path.abspath(__file__))
    src = open(os.path.join(here, '..', '..', 'gfx', 'src', 'glyphs.rt')).read()
    src = re.sub(r'//[^\n]*', '', src)
    def arr(name):
        body = src[src.index('pub const ' + name):]
        body = body[body.index('= [') + 3:body.index('];')]
        return [int(v, 0) for v in re.findall(r'0x[0-9a-fA-F]+|\d+', body)]
    return arr('GLYPHS'), arr('RANGES')


GLYPHS, RANGES = load_glyphs()
BIAS = 2**34


def glyph_index(c):
    for i in range(0, len(RANGES) - 2, 3):
        a, n, g = RANGES[i], RANGES[i + 1], RANGES[i + 2]
        if a <= c and c - a < n:
            return g + (c - a)
    return 95


def char_pixel(c, gx, gy):
    g = glyph_index(c)
    glyph = GLYPHS[g] if g < len(GLYPHS) else 0
    bits = (glyph >> (8 * (15 - gy))) % 256
    return (bits >> (7 - gx)) % 2 == 1


def console_glyph(c, s, bold, x):
    w, h = 8 * s, 16 * s
    alpha = [0] * (w * h)
    for gy in range(16):
        for gx in range(8):
            if char_pixel(c, gx, gy) or (bold and gx > 0 and char_pixel(c, gx - 1, gy)):
                for dy in range(s):
                    for dx in range(s):
                        alpha[(gy * s + dy) * w + gx * s + dx] = 255
    return Rec(x=x, top=13 * s, w=w, h=h, alpha=alpha)


def console_glyphs(key, p, text):
    cps = utf8_decode(text)
    s = scale_of(p)
    bold = key // 2 % 2 == 1
    out, x = [], 0
    for c in cps:
        if x >= 2**32:
            break
        out.append(console_glyph(c, s, bold, x))
        x += 8 * s
    return out


def clip(bx, by, w, h, sw, sh):
    ox = BIAS - bx if bx < BIAS else 0
    oy = BIAS - by if by < BIAS else 0
    if ox >= w or oy >= h:
        return None
    x0 = bx - BIAS if bx > BIAS else 0
    y0 = by - BIAS if by > BIAS else 0
    if x0 >= sw or y0 >= sh:
        return None
    x1 = min(x0 + (w - ox), sw)
    y1 = min(y0 + (h - oy), sh)
    return Rec(x=x0, y=y0, w=x1 - x0, h=y1 - y0, ox=ox, oy=oy)


def shift(base, v):
    if v >= 0:
        return BIAS + base + min(v, 2**32)
    return BIAS + base - min(-v, 2**32)


BIG = 2**40
FULL = (0, 0, BIG, BIG)


def pad_clip(f, cl, sy):
    x0 = BIAS + f.x + f.bl
    y0 = BIAS + f.y + f.bt - sy
    xe = BIAS + f.x + f.w
    ye = BIAS + f.y + f.h - sy
    x1 = xe - f.br if xe > f.br else 0
    y1 = ye - f.bb if ye > f.bb else 0
    return (max(cl[0], x0), max(cl[1], y0), min(cl[2], x1), min(cl[3], y1))


def clips(l, sy):
    fcl = [FULL] * len(l.frags)
    bcl = [FULL] * len(l.boxes)
    stk = []
    for j in range(len(l.frags) - 1, -1, -1):
        f = l.frags[j]
        while stk and stk[-1][0] >= f.depth:
            stk.pop()
        cur = stk[-1][1] if stk else FULL
        fcl[j] = cur
        if f.kind == 0:
            if f.slot < len(bcl):
                bcl[f.slot] = cur
            if f.ov != 0:
                stk.append((f.depth, pad_clip(f, cur, 0 if f.fix else sy)))
    return fcl, bcl


def display_list(l, fonts, npics, sy0, sw, sh):
    ops, masks = [], []
    fcl, bcl = clips(l, sy0)
    cl = FULL
    S = [sy0]

    def push(kind, bx, by, w, h, color, m):
        nx = max(bx, min(cl[0], BIG))
        ny = max(by, min(cl[1], BIG))
        ex = min(bx + w, min(cl[2], BIG))
        ey = min(by + h, min(cl[3], BIG))
        if ex <= nx or ey <= ny:
            return
        r = clip(nx, ny, ex - nx, ey - ny, sw, sh)
        if r is not None:
            ops.append(Rec(kind=kind, x=r.x, y=r.y, w=r.w, h=r.h, color=color, m=m, ox=max(nx, BIAS) - bx,
                           oy=max(ny, BIAS) - by, fw=w, fh=h))

    def glyph_ops(gs, x, base_y, color, ls):
        sy = S[0]
        c = (color % 16777216) | 0xFF000000
        gs = list(gs)
        while gs:
            k = len(gs)
            g = gs.pop()
            o = min((k - 1) * ls, 2**32 - 1)
            bx = shift(x + o, g.x)
            top = max(-2**32, min(2**32, g.top))
            by = shift(base_y, -top) - sy
            push(1, bx, by, g.w, g.h, c, len(masks))
            masks.append(g)

    def box(b):
        sy = S[0]
        x, y = BIAS + b.x, BIAS + b.y - sy
        if b.bg >> 24 != 0:
            push(0, x, y, b.w, b.h, b.bg, 0)
        if b.bc >> 24 != 0:
            push(0, x, y, b.w, b.bt, b.bc, 0)
            bb = min(b.bb, b.h)
            push(0, x, y + b.h - bb, b.w, bb, b.bc, 0)
            push(0, x, y, b.bl, b.h, b.bc, 0)
            br = min(b.br, b.w)
            push(0, x + b.w - br, y, br, b.h, b.bc, 0)

    def cap(v):
        return min(v, 2**32 - 1)

    def note(ents, f):
        i = f.ib
        while i != 0 and i <= len(l.ibs):
            if i in ents:
                en = ents[i]
                en.x0 = min(en.x0, f.x)
                en.x1 = max(en.x1, f.x + f.w)
                en.left = en.left or (f.kind == 5 and f.ib == i)
                en.right = en.right or (f.kind == 6 and f.ib == i)
            else:
                ents[i] = Rec(x0=f.x, x1=f.x + f.w, left=f.kind == 5 and f.ib == i, right=f.kind == 6 and f.ib == i)
            nx = l.ibs[i - 1].parent
            i = nx if nx < i else 0

    top = max([0] + [b.layer for b in l.boxes if b is not None] + [f.layer for f in l.frags])
    for ly in range(top + 1):
        for bi, b in enumerate(l.boxes):
            cl = bcl[bi]
            if b is None:
                b = Rec(x=0, y=0, w=0, h=0, bg=0, bt=0, br=0, bb=0, bl=0, bc=0, layer=0)
            if b.layer != ly:
                continue
            S[0] = 0 if getattr(b, 'fix', False) else sy0
            box(b)
        for gi, f in enumerate(l.frags):
            if f.kind == 1 and f.layer == ly:
                cl = fcl[gi]
                ents = {}
                pj = gi
                while pj > 0 and l.frags[pj - 1].depth > f.depth:
                    pj -= 1
                    p = l.frags[pj]
                    if p.kind >= 2 and p.ib != 0 and p.depth == f.depth + 1:
                        note(ents, p)
                S[0] = 0 if f.fix else sy0
                for i in sorted(ents):
                    bx, en = l.ibs[i - 1], ents[i]
                    base = f.y + f.base
                    up = bx.asc + bx.pt + bx.bt
                    tp = base - up if base > up else 0
                    bot = base + bx.desc + bx.pb + bx.bb
                    box(Rec(x=cap(en.x0), y=cap(tp), w=cap(max(en.x1 - en.x0, 0)), h=cap(max(bot - tp, 0)), bg=bx.bg,
                            bt=bx.bt, br=bx.br if en.right else 0, bb=bx.bb, bl=bx.bl if en.left else 0, bc=bx.bc))
        for fi, f in enumerate(l.frags):
            if f.layer != ly:
                continue
            cl = fcl[fi]
            sy = S[0] = 0 if f.fix else sy0
            x, y = f.x, f.y
            visible = f.color >> 24 != 0
            if f.kind == 2:
                if visible and f.off <= len(l.text) and f.len <= len(l.text) - f.off:
                    glyph_ops(fonts(f.key, f.px, l.text[f.off:f.off + f.len]), x, y + f.base, f.color, f.ls)
                    bx, by, h = BIAS + f.x, BIAS + f.y - sy, f.h
                    b = min(f.base, h)
                    t = h // 16 if h // 16 > 1 else 1
                    c = f.color | 0xFF000000
                    if f.deco & 1:
                        push(0, bx, by + b + (h - b) // 3, f.w, t, c, 0)
                    if f.deco & 2:
                        push(0, bx, by + b - b // 3, f.w, t, c, 0)
                    if f.deco & 4:
                        push(0, bx, by, f.w, t, c, 0)
                # Wave 72 (src/gap.rt `gap_frag`): the lines run on under the space to the next
                # word of the same run on the same line.
                if fi + 1 < len(l.frags):
                    n = l.frags[fi + 1]
                    a, e = f.x + f.w, n.x
                    if (n.kind == 2 and f.deco != 0 and n.deco == f.deco and n.color == f.color and visible
                            and n.y == f.y and n.h == f.h and n.layer == f.layer and n.fix == f.fix
                            and (f.src == n.src or (f.ib != 0 and f.ib == n.ib)) and a < e and e - a <= f.h):
                        bx, by, h = BIAS + a, BIAS + f.y - sy, f.h
                        b = min(f.base, h)
                        t = h // 16 if h // 16 > 1 else 1
                        c = f.color | 0xFF000000
                        if f.deco & 1:
                            push(0, bx, by + b + (h - b) // 3, e - a, t, c, 0)
                        if f.deco & 2:
                            push(0, bx, by + b - b // 3, e - a, t, c, 0)
                        if f.deco & 4:
                            push(0, bx, by, e - a, t, c, 0)
            elif f.kind == 3:
                if not visible:
                    pass
                elif f.img < npics:
                    push(2, BIAS + x, BIAS + y - sy, f.w, f.h, 0xFF000000, f.img)
                else:
                    push(0, BIAS + x, BIAS + y - sy, f.w, f.h, 0x606060, 0)
                    if f.w > 2 and f.h > 2:
                        push(0, BIAS + x + 1, BIAS + y + 1 - sy, f.w - 2, f.h - 2, 0xC8C8C8, 0)
            elif f.kind == 4 and visible:
                if f.num == 0:
                    side = min(f.base // 3 + 1, f.w)
                    tp = y + f.base - f.base // 3
                    tp = tp - side // 2 if tp > side // 2 else 0
                    push(0, BIAS + x + (f.w - side) // 2, BIAS + tp - sy, side, side, f.color, 0)
                else:
                    glyph_ops(fonts(f.key, f.px, mtext_paint(f.num)), x, y + f.base, f.color, 0)
    return ops, masks


def mtext_paint(n):
    t = []
    if n >= 100:
        t.append(48 + n // 100 % 10)
    if n >= 10:
        t.append(48 + n // 10 % 10)
    t.append(48 + n % 10)
    t.append(46)
    return t


def blend1(s, d, a):
    return (s * a + d * (255 - a) + 127) // 255


def blend(c, a, old):
    return (blend1(c // 65536 % 256, old // 65536 % 256, a) * 65536 + blend1(c // 256 % 256, old // 256 % 256, a) * 256
            + blend1(c % 256, old % 256, a))


def paint(l, fonts, pics, sy, bg, sw, sh):
    pix = [[bg & 0xFFFFFF] * sw for _ in range(sh)]
    ops, masks = display_list(l, fonts, len(pics), sy, sw, sh)
    for o in ops:
        x1, y1 = min(o.x + o.w, sw), min(o.y + o.h, sh)
        if o.kind == 0:
            c = o.color % 16777216
            for yy in range(o.y, y1):
                row = pix[yy]
                for xx in range(o.x, x1):
                    row[xx] = c
        elif o.kind == 1 and o.m < len(masks):
            m = masks[o.m]
            rgb, op = o.color % 16777216, o.color // 16777216
            for yy in range(o.y, y1):
                row = pix[yy]
                r = yy - o.y + o.oy
                for xx in range(o.x, x1):
                    c = xx - o.x + o.ox
                    j = r * m.w + c
                    cov = m.alpha[j] if c < m.w and j < len(m.alpha) else 0
                    a = cov * op // 255
                    if a != 0:
                        row[xx] = blend(rgb, a, row[xx])
        elif o.kind == 2 and o.m < len(pics):
            p = pics[o.m]
            op = o.color // 16777216
            for yy in range(o.y, y1):
                row = pix[yy]
                rr = 0 if o.fh == 0 else (yy - o.y + o.oy) * p.h // o.fh
                for xx in range(o.x, x1):
                    cc = 0 if o.fw == 0 else (xx - o.x + o.ox) * p.w // o.fw
                    j = rr * p.w + cc
                    v = p.px[j] if j < len(p.px) else 0
                    row[xx] = blend(v % 16777216, (v // 16777216) * op // 255, row[xx])
    return pix


def ppm(pix):
    h, w = len(pix), len(pix[0])
    out = bytearray(b'P6\n%d %d\n255\n' % (w, h))
    for row in pix:
        for c in row:
            out += bytes(((c >> 16) & 255, (c >> 8) & 255, c & 255))
    return bytes(out)


# ---------------------------------------------------------------- the demo's random pages
class Gen:
    def __init__(self, seed):
        self.r = seed % 2147483648

    def pick(self, n):
        self.r = (self.r % 2147483648 * 1103515245 + 12345) % 2147483648
        return 0 if n == 0 else (self.r >> 8) % n


COLOURS = [0xFF1E2430, 0xFFBF616A, 0xFFD08770, 0xFFA3BE8C, 0xFF5E81AC, 0xFFB48EAD, 0xFFEBCB8B, 0xFF88C0D0]
WORDS = [b"box", b"layout", b"a", b"proved", b"integer", b"pixels", b"margin", b"collapsing", b"of", b"text,",
         b"line", b"wrap."]
SEPS = [b"  ", b"\n", b"\t ", b" ", b" ", b" ", b" ", b" "]


def words(g):
    n = g.pick(12) + 1
    out = bytearray()
    k = 0
    while k < n and k < 20:
        if k > 0:
            out += SEPS[g.pick(8)]
        out += WORDS[g.pick(12)]
        k += 1
    return list(out)


def len_of(g, m):
    k = g.pick(4)
    if k == 1:
        return px(g.pick(m) + 20)
    if k == 2:
        return pct(g.pick(81) + 20)
    return auto()


def random_style(g, display):
    s = Style(display)
    s.font_size = 12 + 4 * g.pick(8)
    s.line_height = 0 if g.pick(2) == 0 else 16 + g.pick(24)
    s.bold = g.pick(4) == 0
    s.white_space = g.pick(5)
    s.text_align = g.pick(4)
    s.color = COLOURS[g.pick(8)]
    if display == 0:
        if g.pick(3) == 0:
            s.background = COLOURS[g.pick(8)] ^ 0x00303030
            s.padding_left = g.pick(8)
            s.padding_right = g.pick(8)
            s.padding_top = g.pick(4)
            s.padding_bottom = g.pick(4)
            if g.pick(2) == 0:
                s.border_top = g.pick(3)
                s.border_right = g.pick(3)
                s.border_bottom = g.pick(3)
                s.border_left = g.pick(3)
                s.border_color = COLOURS[g.pick(8)]
        return s
    s.background = (COLOURS[g.pick(8)] ^ 0x00303030) if g.pick(3) == 0 else 0
    s.width = len_of(g, 600)
    if g.pick(5) == 0:
        s.min_width = len_of(g, 300)
    if g.pick(5) == 0:
        s.max_width = len_of(g, 500)
    if g.pick(6) == 0:
        s.height = len_of(g, 120)
    s.margin_top = px(g.pick(24))
    s.margin_bottom = px(g.pick(24))
    s.margin_left = auto() if g.pick(4) == 0 else px(g.pick(30))
    s.margin_right = auto() if g.pick(4) == 0 else px(g.pick(30))
    s.padding_top = 0 if g.pick(2) == 0 else g.pick(12)
    s.padding_right = g.pick(12)
    s.padding_bottom = 0 if g.pick(2) == 0 else g.pick(12)
    s.padding_left = g.pick(12)
    if g.pick(3) == 0:
        s.border_top = g.pick(6)
        s.border_right = g.pick(6)
        s.border_bottom = g.pick(6)
        s.border_left = g.pick(6)
        s.border_color = COLOURS[g.pick(8)]
    s.border_box = g.pick(4) == 0
    if display == 4:
        s.list_style = g.pick(3)
        s.list_number = 0 if g.pick(2) == 0 else g.pick(150)
    return s


def random_ext(g, display):
    e = Ext()
    if g.pick(4) == 0:
        e.decoration = g.pick(8)
    if g.pick(5) == 0:
        e.letter_spacing = g.pick(4)
    if g.pick(5) == 0:
        e.word_spacing = g.pick(10)
    e.valign = g.pick(6)
    if g.pick(10) == 0:
        e.hidden = True
    if display != 0 and g.pick(3) == 0:
        e.text_indent = len_of(g, 40)
    if display != 0 and g.pick(4) == 0:
        e.overflow = 1 + g.pick(4)
    return e


def random_image(g, items):
    if g.pick(2) == 0:
        w = g.pick(120) + 4
        h = g.pick(60) + 4
        items.append(('image', w, h, 1))
    else:
        s = Style(0)
        s.width = len_of(g, 200)
        if g.pick(2) == 0:
            s.height = px(g.pick(80) + 4)
        ident = g.pick(2)
        iw = g.pick(40) + 1
        ih = g.pick(30) + 1
        items.append(('img', s, iw, ih, ident))


def random_float(g, items, depth):
    s = random_style(g, 1)
    if g.pick(4) != 0:
        s.width = px(g.pick(200) + 40)
    e = random_ext(g, 1)
    e.float = 1 + g.pick(2)
    if g.pick(4) == 0:
        e.clear = 1 + g.pick(3)
    items.append(('openx', s, e))
    items.append(('text', words(g)))
    if depth < 2 and g.pick(4) == 0:
        random_float(g, items, depth + 1)
        items.append(('text', words(g)))
    if g.pick(3) == 0:
        random_image(g, items)
    items.append(('close',))


def random_ib(g, items, depth):
    s = random_style(g, 1)
    s.display = 2
    if g.pick(2) == 0:
        s.width = auto()
    e = random_ext(g, 1)
    items.append(('openx', s, e))
    items.append(('text', words(g)))
    if depth < 2 and g.pick(3) == 0:
        random_ib(g, items, depth + 1)
        items.append(('text', words(g)))
    if g.pick(4) == 0:
        random_image(g, items)
    items.append(('close',))


def random_table(g, items, depth):
    t = random_style(g, 1)
    t.display = 5
    if g.pick(2) == 0:
        t.width = auto()
    te = Ext()
    te.bspace = g.pick(5)
    items.append(('openx', t, te))
    if g.pick(3) == 0:
        items.append(('open', Style(10)))
        items.append(('text', words(g)))
        items.append(('close',))
    rows = g.pick(3) + 1
    cols = g.pick(3) + 1
    for _ in range(rows):
        el = g.pick(4) != 0
        if el:
            items.append(('open', Style(8)))
        for _ in range(cols):
            c = random_style(g, 1)
            c.display = 9
            c.margin_left = px(0)
            c.margin_right = px(0)
            if g.pick(2) == 0:
                c.width = auto()
            ce = Ext()
            ce.valign = g.pick(4)
            if g.pick(5) == 0:
                ce.colspan = 2
            items.append(('openx', c, ce))
            items.append(('text', words(g)))
            if depth < 2 and g.pick(4) == 0:
                random_ib(g, items, depth + 1)
            items.append(('close',))
        if el:
            items.append(('close',))
    items.append(('close',))


def random_fitem(g, items):
    c = random_style(g, 1)
    if g.pick(2) == 0:
        c.width = auto()
    ce = random_ext(g, 1)
    ce.grow = g.pick(3) * 100
    ce.shrink = g.pick(3) * 50
    b = g.pick(4)
    ce.basis = px(g.pick(150)) if b == 1 else pct(g.pick(60)) if b == 2 else Len(3, 0) if b == 3 else auto()
    ce.order = g.pick(3) - 1
    ce.align_self = g.pick(6)
    if g.pick(8) == 0:
        ce.position = 2
    items.append(('openx', c, ce))
    items.append(('text', words(g)))
    if g.pick(4) == 0:
        random_image(g, items)
    items.append(('close',))


def random_flex(g, items, depth):
    s = random_style(g, 1)
    s.display = 13 if g.pick(4) == 0 else 12
    if g.pick(2) == 0:
        s.width = auto()
    if g.pick(3) == 0:
        s.height = px(g.pick(120) + 20)
    e = random_ext(g, 1)
    e.flex_dir = g.pick(4)
    e.flex_wrap = g.pick(3)
    e.justify = g.pick(6)
    e.align_items = g.pick(5)
    e.align_content = g.pick(7)
    if g.pick(2) == 0:
        e.col_gap = px(g.pick(20))
    if g.pick(3) == 0:
        e.row_gap = px(g.pick(20))
    items.append(('openx', s, e))
    n = g.pick(5) + 1
    for _ in range(n):
        w = g.pick(6)
        if w == 0:
            items.append(('text', words(g)))
        elif w == 1 and depth < 2:
            random_flex(g, items, depth + 1)
        elif w == 2:
            random_image(g, items)
        else:
            random_fitem(g, items)
    items.append(('close',))


def random_off(g):
    k = g.pick(4)
    if k == 1:
        return px(g.pick(120))
    if k == 2:
        return pct(g.pick(50))
    return auto()


def random_pos(g, items, depth):
    s = random_style(g, 1)
    if g.pick(2) == 0:
        s.width = auto()
    e = random_ext(g, 1)
    e.position = 1 + g.pick(3)
    e.off_top = random_off(g)
    e.off_right = random_off(g)
    e.off_bottom = random_off(g)
    e.off_left = random_off(g)
    a = g.pick(16)
    e.off_neg = a & g.pick(16)
    e.z_index = g.pick(5) - 2
    items.append(('openx', s, e))
    items.append(('text', words(g)))
    if depth < 2 and g.pick(3) == 0:
        random_contents(g, items, depth + 1, True)
    items.append(('close',))


def random_contents(g, items, depth, w56=False, w65=False):
    if depth < 3 and g.pick(3) == 0:
        random_float(g, items, depth)
    if depth < 3 and g.pick(4) == 0:
        s = random_style(g, 1)
        e = random_ext(g, 1)
        if g.pick(4) == 0:
            e.clear = 1 + g.pick(3)
        items.append(('openx', s, e))
        random_contents(g, items, depth + 1, w56, w65)
        items.append(('close',))
    if g.pick(5) == 0:
        s = random_style(g, 1)
        s.padding_top = 0
        s.padding_bottom = 0
        s.border_top = 0
        s.border_bottom = 0
        s.height = auto()
        items.append(('openx', s, Ext()))
        items.append(('close',))
    items.append(('text', words(g)))
    if g.pick(5) == 0:
        random_float(g, items, depth)
        items.append(('text', words(g)))
    if g.pick(4) == 0:
        e = Ext()
        e.line_break = True
        items.append(('openx', Style(0), e))
        items.append(('close',))
    if g.pick(2) == 0:
        s = random_style(g, 0)
        items.append(('openx', s, random_ext(g, 0)))
        items.append(('text', words(g)))
        if g.pick(3) == 0:
            s2 = random_style(g, 0)
            items.append(('openx', s2, random_ext(g, 0)))
            items.append(('text', words(g)))
            items.append(('close',))
        if g.pick(3) == 0:
            random_image(g, items)
        items.append(('close',))
        items.append(('text', words(g)))
    if g.pick(3) == 0:
        random_image(g, items)
    if g.pick(4) == 0:
        none = Style(0)
        none.display = 3
        items.append(('open', none))
        items.append(('text', words(g)))
        items.append(('close',))
    if depth < 3 and g.pick(3) == 0:
        d = 4 if g.pick(3) == 0 else 1
        s = random_style(g, d)
        items.append(('openx', s, random_ext(g, d)))
        random_contents(g, items, depth + 1, w56, w65)
        items.append(('close',))
        items.append(('text', words(g)))
    if w56:
        if g.pick(2) == 0:
            random_ib(g, items, depth)
            items.append(('text', words(g)))
        if depth < 2 and g.pick(4) == 0:
            random_table(g, items, depth)
        if depth < 2 and g.pick(4) == 0:
            random_pos(g, items, depth)
            items.append(('text', words(g)))
    if w65 and depth < 2 and g.pick(2) == 0:
        random_flex(g, items, depth)
        items.append(('text', words(g)))


def random_page(seed):
    w56 = seed >= 1000000
    w65 = seed >= 2000000
    g = Gen(seed)
    items = []
    body = Style(1)
    body.padding_left = 8
    body.padding_right = 8
    body.background = 0xFFF4F1EA
    if w56 and g.pick(3) == 0:
        e = Ext()
        e.position = 1
        items.append(('openx', body, e))
    else:
        items.append(('open', body))
    n = g.pick(6) + 3
    k = 0
    while k < n and k < 10:
        d = 4 if g.pick(4) == 0 else 1
        s = random_style(g, d)
        items.append(('openx', s, random_ext(g, d)))
        random_contents(g, items, 0, w56, w65)
        items.append(('close',))
        k += 1
    items.append(('close',))
    return items


def picture():
    """The demo's 16 x 12 picture."""
    px_ = []
    for y in range(12):
        for x in range(16):
            a = 0x80 if (x + y) % 5 == 0 else 0xFF
            px_.append(a * 16777216 + (x * 16) * 65536 + (y * 20) * 256 + 0x80)
    return Rec(w=16, h=12, px=px_)


def render_seed(seed, width=800, height=1000):
    sy = seed % 3 * 150 if seed >= 1000000 else 0
    l = layout_full(random_page(seed), width, height, Style(1))
    return ppm(paint(l, console_glyphs, [picture()], sy, 0xFFFFFF, width, height)), l


# ---------------------------------------------------------------- Wave 56: layout_full (src/compose.rt)
PH = 4026531840
FUEL = 24
NOANC = -1
MAXCELLS = 4096
MAXCOLS = 256
C40 = 1099511627776


def s32(v):
    return min(max(v, 0), TOP)


def add32(a, b):
    return s32(a + b)


def addi(a, d):
    d = max(-TOP, min(TOP, d))
    return s32(a + d)


def lyadd(a, b):
    return min(255, a + b)


def zlayer(z):
    return 128 + max(-127, min(127, z))


def scopy(s, **kw):
    t = Style(s.display)
    t.__dict__.update(s.__dict__)
    t.__dict__.update(kw)
    return t


def ecopy(e, **kw):
    f = Ext()
    f.__dict__.update(e.__dict__)
    f.__dict__.update(kw)
    return f


def new_st(s, e):
    return s.display == 2 or 5 <= s.display or e.position != 0


def plain(items):
    for it in items:
        if it[0] == 'open' and new_st(it[1], Ext()):
            return False
        if it[0] == 'openx' and new_st(it[1], it[2]):
            return False
    return True


def off_of(l, neg, bit, base):
    if is_auto(l):
        return None
    v = px_of(l, base)
    return -v if neg & bit else v


def close_of(items, i, end):
    end = min(end, len(items))
    if i >= end:
        return end
    d = 0
    for k in range(i + 1, end):
        t = items[k][0]
        if t in ('open', 'openx'):
            if d < k:
                d += 1
        elif t == 'close':
            if d == 0:
                return k
            d -= 1
    return end


def opened(it):
    if it[0] == 'open':
        return it[1], Ext()
    if it[0] == 'openx':
        return it[1], it[2]
    return None


def kind_of(s, e):
    if s.display == 3:
        return 0
    if e.position == 2:
        return 2
    if e.position == 3:
        return 3
    if s.display in (5, 12):
        return 4
    if s.display in (6, 13):
        return 5
    if s.display == 11:
        return 6
    if 7 <= s.display <= 10:
        return 7
    if s.display == 2 and e.float == 0:
        return 1
    return 0


def empty():
    return Rec(frags=[], boxes=[], text=[], height=0, ibs=[], floats=[])


def last_base(l, h):
    b = None
    for f in l.frags:
        if f.kind == 1 and f.layer == 0:
            b = add32(f.y, f.base)
    return h if b is None else b


def right_of(l):
    m = 0
    for f in l.frags:
        if f.kind != 1:
            m = max(m, add32(f.x, f.w))
    return m


def blank_box():
    return Rec(x=0, y=0, w=0, h=0, bg=0, bt=0, br=0, bb=0, bl=0, bc=0, layer=0, fix=False)


def box_of(b):
    return blank_box() if b is None else b


def mv(f, dx, dy, dd, ly, slot0, ib0, off0, bfc0, fix):
    g = f.copy(x=add32(f.x, dx), cx=add32(f.cx, dx), mx0=add32(f.mx0, dx), mx1=add32(f.mx1, dx),
               y=add32(f.y, dy), cy=add32(f.cy, dy), depth=f.depth + dd, layer=lyadd(ly, f.layer),
               fix=f.fix or fix)
    if f.kind == 0:
        g.slot = f.slot + slot0
    if f.ib != 0:
        g.ib = add32(f.ib, ib0)
    if f.kind == 2:
        g.off = f.off + off0
    if f.bfc == 0:
        g.bfc = bfc0
    return g


def add_sub(out, sub_, dx, dy, dd, ly, bfc0, fix, off0=None):
    slot0 = len(out.boxes)
    ib0 = s32(len(out.ibs))
    if off0 is None:
        off0 = len(out.text)
        out.text.extend(sub_.text)
    for b in sub_.boxes:
        b = box_of(b)
        out.boxes.append(b.copy(x=add32(b.x, dx), y=add32(b.y, dy), layer=lyadd(ly, b.layer),
                                fix=getattr(b, 'fix', False) or fix))
    for ib in sub_.ibs:
        out.ibs.append(ib.copy(parent=add32(ib.parent, ib0) if ib.parent != 0 else 0))
    for g in sub_.floats:
        out.floats.append(g.copy(x=add32(g.x, dx), y=add32(g.y, dy), cx=add32(g.cx, dx), top0=add32(g.top0, dy),
                                 bfc=bfc0 if g.bfc == 0 else g.bfc))
    for f in sub_.frags:
        out.frags.append(mv(f, dx, dy, dd, ly, slot0, ib0, off0, bfc0, fix))


def sub_of(subs, f):
    # A waiting layout's token: a word (kind 2) whose image id is the layout's.
    for k, sb in enumerate(subs):
        if f.kind == 2 and f.img == sb.id:
            return k
    return len(subs)


def splice(base, subs):
    out = Rec(frags=[], boxes=[box_of(b) for b in base.boxes], text=base.text, height=base.height, ibs=base.ibs,
              floats=base.floats)
    for f in base.frags:
        g = f.copy()
        k = sub_of(subs, f)
        if k < len(subs) and f.len == len(subs[k].lay.text):
            sb = subs[k]
            add_sub(out, sb.lay, add32(f.x, sb.dx), add32(f.y, sb.dy), f.depth + 1, f.layer, s32(sb.src + 1), f.fix,
                    f.off)
            if sb.block:
                continue
            g.kind = 7
        elif f.kind == 3 and f.img >= PH:
            g.kind = 7
        out.frags.append(g)
    return out


def shift_frag(l, k, dx, dy, zl):
    g = l.frags[k]
    g = g.copy(x=addi(g.x, dx), cx=addi(g.cx, dx), mx0=addi(g.mx0, dx), mx1=addi(g.mx1, dx), y=addi(g.y, dy),
               cy=addi(g.cy, dy), layer=lyadd(zl, g.layer) if g.layer < 128 else lyadd(g.layer, 1))
    l.frags[k] = g
    if g.kind == 0 and g.slot < len(l.boxes):
        b = l.boxes[g.slot]
        l.boxes[g.slot] = b.copy(x=addi(b.x, dx), y=addi(b.y, dy), layer=g.layer)


def shift_tree(l, q, dx, dy, zl):
    if q >= len(l.frags):
        return
    d = l.frags[q].depth
    lo = q
    while lo > 0 and l.frags[lo - 1].depth > d:
        lo -= 1
    for k in range(lo, q + 1):
        shift_frag(l, k, dx, dy, zl)


def box_frag(l, src):
    for k, f in enumerate(l.frags):
        if f.src == src and f.kind in (0, 7):
            return k
    return None


def place_rel(l, r, e):
    dx = off_of(e.off_left, e.off_neg, 8, r.cw)
    if dx is None:
        v = off_of(e.off_right, e.off_neg, 2, r.cw)
        dx = 0 if v is None else -v
    dy = off_of(e.off_top, e.off_neg, 1, 0)
    if dy is None:
        v = off_of(e.off_bottom, e.off_neg, 4, 0)
        dy = 0 if v is None else -v
    zl = zlayer(e.z_index)
    q = box_frag(l, r.lo)
    if q is not None:
        shift_tree(l, q, dx, dy, zl)
    else:
        for k in range(len(l.frags)):
            f = l.frags[k]
            if r.lo <= f.src <= r.hi and f.kind != 1:
                shift_frag(l, k, dx, dy, zl)


def cb_of(l, anc, ahi):
    for f in l.frags:
        if f.src == anc and f.kind == 0:
            return Rec(x=add32(f.x, f.bl), y=add32(f.y, f.bt), w=s32(sub(f.w, f.bl + f.br)), h=s32(sub(f.h, f.bt + f.bb)))
    x0, y0, x1, y1, any_ = TOP, TOP, 0, 0, False
    for f in l.frags:
        if (anc <= f.src <= ahi and f.kind >= 2 and f.kind != 7) or (f.src == anc and f.kind == 7):
            any_ = True
            x0, y0 = min(x0, f.x), min(y0, f.y)
            x1, y1 = max(x1, add32(f.x, f.w)), max(y1, add32(f.y, f.h))
    if any_:
        return Rec(x=x0, y=y0, w=sub(x1, x0), h=sub(y1, y0))
    return None


def static_of(l, ph, src, blk):
    # Placeholder ids are numbered per run: a nested run's inline-block may have the same one.
    found, px_, py, pd = False, 0, 0, 0
    for f in l.frags:
        if not found:
            if f.kind in (3, 7) and f.img == ph and f.src == src:
                found, px_, py, pd = True, f.x, f.y, f.depth
        elif f.kind == 1 and f.depth < pd:
            if blk:
                return f.x, add32(f.y, f.h)
            return px_, f.y
    return (px_, py) if found else None


def root_block(s, u):
    t = scopy(s, display=1)
    if u is not None:
        t.width = Len(1, s32(u))
        t.border_box = False
        t.min_width = auto()
        t.max_width = auto()
    t.margin_left = nauto(s.margin_left)
    t.margin_right = nauto(s.margin_right)
    return t


def root_ext(e):
    return ecopy(e, float=0, clear=0, position=0, line_break=False)


def atom_run(i, st, w, h, ident, t):
    # An inline-block's token: placed as an image of its margin box would be, but a word whose bytes
    # are the nested run's text.
    p = image_piece(i, st, w, h, ident)
    p.kind, p.off, p.len = 2, st.ws, len(t)
    add_piece(st, p, gap_of(st.tx, st.sp, len(st.line) == 0))
    st.sp = 0
    st.text.extend(t)
    st.ws += len(t)


def push_token(st, i, ident, t, th):
    # A table's token: a 0 x 0 word where the block just opened will have its frag; it carries the
    # table's text. The block's contents start after it.
    if st.line:
        bound(st)
    x = y = d = ly = 0
    if st.frames:
        f = st.frames[-1]
        x = f.x
        y = f.saved.y if f.fl == 0 and th == 0 and f.saved.cl == 0 else f.y
        d = f.saved.depth
        ly = st.cur.layer if f.fl > 0 else f.saved.layer
    st.out.append(frag(kind=2, depth=d, src=i, x=x, y=y, cx=x, cy=y, mx0=x, mx1=x, img=ident, off=st.ws, len=len(t),
                       layer=ly))
    st.text.extend(t)
    st.ws += len(t)
    if st.frames:
        st.frames[-1].start += 1


def layout_full(items, vw, vh, root):
    if plain(items):
        return layout(items, vw, root)
    return drive(items, 0, len(items), vw, vh, root, root, Ext(), False, True, 0, FUEL)


def flow_only(items, lo, hi, w, root, ovs, ove, ov):
    end = min(hi, len(items))
    st = init(w, ts_of(root, Ext()))
    for i in range(lo, end):
        if i == lo and ov:
            step(st, i, ('openx', ovs, ove), items[i + 1:end])
        else:
            step(st, i, items[i], items[i + 1:end])
    return finish(st)


def drive(items, lo, hi, w, vh, root, ovs, ove, ov, top, mode, fuel):
    if fuel == 0:
        return flow_only(items, lo, hi, w, root, ovs, ove, ov)
    if mode == 1:
        return table(items, lo, hi, w, vh, root, fuel)
    if mode == 2:
        return flex(items, lo, hi, w, vh, ovs, ove, fuel - 1)
    end = min(hi, len(items))
    st = init(w, ts_of(root, Ext()))
    subs, abss, rels, anc = [], [], [], []
    nph = 0
    nxt = lo
    for i in range(lo, end):
        if i < nxt:
            continue
        if i == lo and ov:
            step(st, i, ('openx', ovs, ove), items[i + 1:end])
            anc.append((i, True))
            continue
        o = opened(items[i])
        if o is None:
            if items[i][0] == 'close' and st.skip == 0 and anc:
                anc.pop()
            step(st, i, items[i], items[i + 1:end])
            continue
        s, e = o
        k = kind_of(s, e) if st.skip == 0 else 0
        if k == 0:
            if st.skip == 0 and s.display != 3:
                p = e.position in (1, 4)
                if p:
                    rels.append(Rec(lo=i, hi=close_of(items, i, end), cw=st.cur.cw))
                anc.append((i, p))
            step(st, i, items[i], items[i + 1:end])
        elif k == 7:
            step(st, i, ('openx', scopy(s, display=1), e), items[i + 1:end])
            anc.append((i, False))
        else:
            j = close_of(items, i, end)
            nxt = j + 1 if j < end else end
            if k in (1, 4, 5) and e.position in (1, 4):
                rels.append(Rec(lo=i, hi=j, cw=st.cur.cw))
            if k in (1, 5):
                cw = st.cur.cw
                if k == 1:
                    t = ts_of(s, e)
                    u = fl_u(cw, t, items[i + 1:end])
                    mw = sat(mlv(s, cw) + (u + hpad(s)) + mrv(s, cw))
                    lay = drive(items, i, nxt, s32(mw), vh, st.tx.s, root_block(s, u), root_ext(e), True, False, 0,
                                fuel - 1)
                    h = lay.height
                    base = h if e.overflow not in (0, 4) else last_base(lay, h)
                    mw, mh, dx, dy = s32(mw), h, 0, 0
                else:
                    lay = drive(items, i, nxt, cw, vh, st.tx.s, s, e, False, False, 1, fuel - 1)
                    tw = right_of(lay)
                    ml = s32(mlv(s, cw))
                    mt = s32(mtv(s, cw))
                    mw = add32(add32(ml, tw), s32(mrv(s, cw)))
                    mh = add32(add32(mt, lay.height), s32(mbv(s, cw)))
                    base = add32(mt, last_base(lay, lay.height))
                    dx, dy = ml, mt
                ident = add32(PH, nph)
                nph = add32(nph, 1)
                ws = scopy(s, display=0, padding_top=0, padding_right=0, padding_bottom=0, padding_left=0,
                           border_top=0, border_right=0, border_bottom=0, border_left=0, background=0,
                           border_color=0, white_space=st.tx.s.white_space)
                we = root_ext(e)
                we.overflow = 0
                if not (1 <= e.valign <= 5):
                    we.valign = 6
                we.vbase = base
                step(st, i, ('openx', ws, we), [])
                atom_run(i, st, mw, mh, ident, lay.text)
                step(st, j, ('close',), [])
                subs.append(Rec(lay=lay, id=ident, src=i, block=False, dx=dx, dy=dy))
            elif k == 4:
                bound(st)
                c = st.cur
                cw = c.cw
                y = f_top(c, s)
                m = e.clear == 0 and any_meet(c.bfc, st.flog, y, TOP)
                if m:
                    room = s32(sub(sp_r(c.cx, c.cw, c.bfc, st.flog, y, TOP), sp_l(c.cx, c.cw, c.bfc, st.flog, y, TOP)))
                else:
                    room = cw
                lay = drive(items, i, nxt, room, vh, st.tx.s, s, e, False, False, 1, fuel - 1)
                if m and room < right_of(lay):
                    lay = drive(items, i, nxt, cw, vh, st.tx.s, s, e, False, False, 1, fuel - 1)
                tw = right_of(lay)
                ps = scopy(s, display=1, width=Len(1, s32(tw)), height=Len(1, s32(lay.height)), min_width=auto(),
                           max_width=auto(), min_height=auto(), max_height=auto(), border_box=False, padding_top=0,
                           padding_right=0, padding_bottom=0, padding_left=0, border_top=0, border_right=0,
                           border_bottom=0, border_left=0, background=0, border_color=0, list_style=0)
                pe = ecopy(e, overflow=1 if m else 0, position=0)
                step(st, i, ('openx', ps, pe), [])
                ident = add32(PH, nph)
                nph = add32(nph, 1)
                push_token(st, i, ident, lay.text, lay.height)
                step(st, j, ('close',), [])
                subs.append(Rec(lay=lay, id=ident, src=i, block=True, dx=0, dy=0))
            elif k in (2, 3):
                blk = s.display in (1, 4, 5, 12)
                a = NOANC
                for p in anc:
                    if p[1]:
                        a = p[0]
                if not st.line:
                    x = st.cur.cx if blk else add32(st.cur.cx, st.lw)
                    sx, sy, ph = x, l_top(st), 0
                else:
                    ident = add32(PH, nph)
                    nph = add32(nph, 1)
                    step(st, i, ('image', 0, 0, ident), [])
                    sx, sy, ph = 0, 0, ident
                abss.append(Rec(lo=i, hi=nxt, anc=a, sx=sx, sy=sy, ph=ph, blk=blk, fixed=k == 3 and top,
                                root=st.tx.s))
    base = finish(st)
    lay = splice(base, subs)
    for r in rels:
        o = opened(items[r.lo]) if r.lo < len(items) else None
        if o is not None:
            place_rel(lay, r, o[1])
    h0 = lay.height
    for a in abss:
        place_abs(lay, items, a, w, vh, top, fuel)
    if top:
        m = lay.height
        for f in lay.frags:
            if not f.fix and m < s32(f.y + f.h):
                m = s32(f.y + f.h)
        lay.height = m
    else:
        lay.height = h0
    return lay


def place_abs(l, items, a, vw, vh, top, fuel):
    if a.lo >= len(items) or fuel == 0:
        return
    s, e = opened(items[a.lo])
    area = Rec(x=0, y=0, w=vw, h=vh if top and vh > l.height else l.height)
    if a.fixed:
        cb = Rec(x=0, y=0, w=vw, h=vh)
    elif a.anc == NOANC:
        cb = area
    else:
        cb = cb_of(l, a.anc, close_of(items, a.anc, len(items)))
        if cb is None:
            cb = area
    if a.ph != 0:
        p = static_of(l, a.ph, a.lo, a.blk)
        sx, sy = p if p is not None else (cb.x, cb.y)
    else:
        sx, sy = a.sx, a.sy
    cw = cb.w
    left = off_of(e.off_left, e.off_neg, 8, cb.w)
    right = off_of(e.off_right, e.off_neg, 2, cb.w)
    topo = off_of(e.off_top, e.off_neg, 1, cb.h)
    bot = off_of(e.off_bottom, e.off_neg, 4, cb.h)
    pad = hpad(s)
    ml0, mr0 = mlv(s, cw), mrv(s, cw)
    if not is_auto(s.width):
        u = used_w(s, cw)
    elif left is not None and right is not None:
        u = max(cw - (left + right + ml0 + mr0 + pad), 0)
    else:
        used = (left or 0) + (right or 0)
        avail = max(cw - used, 0)
        hi2 = min(a.hi, len(items))
        lo2 = min(a.lo + 1, hi2)
        u = fl_u(sat(avail), ts_of(s, e), items[lo2:hi2])
    bw = sat(u + pad)
    both = is_auto(s.margin_left) and is_auto(s.margin_right) and not is_auto(s.width)
    ml, mr = ml0, mr0
    if left is not None and right is not None and both:
        room = cw - left - right - bw
        m = room // 2 if room > 0 else 0
        ml, mr = m, m
    if left is not None:
        x = addi(cb.x, left + ml)
    elif right is not None:
        x = addi(cb.x, cw - right - mr - bw)
    else:
        x = add32(sx, s32(ml))
    mt, mb = mtv(s, cw), mbv(s, cw)
    bs = root_block(s, u)
    bs.margin_left = Len(1, 0)
    bs.margin_right = Len(1, 0)
    if bs.height.kind == 2:
        bs.height = Len(1, s32(sat(px_of(bs.height, cb.h))))
    if topo is not None and bot is not None and is_auto(s.height):
        r = cb.h - (topo + bot + mt + mb + vpad(s))
        bs.height = Len(1, s32(r if r > 0 else 0))
    sub_ = drive(items, a.lo, a.hi, s32(bw), vh, a.root, bs, root_ext(e), True, False, 0, fuel - 1)
    hh = sub_.height
    if topo is not None:
        oy = addi(cb.y, topo)
    elif bot is not None:
        oy = addi(cb.y, cb.h - bot - hh)
    else:
        oy = sy
    add_sub(l, sub_, x, oy, 1, zlayer(e.z_index), s32(a.lo + 1), a.fixed)
    if not a.fixed:
        l.height = max(l.height, add32(oy, hh))


# ---- tables
def ws_text(t):
    return all(is_ws(b) for b in t)


def stray_end(items, k, end, cells_only):
    end = min(end, len(items))
    nxt = k
    for m in range(k, end):
        if m < nxt:
            continue
        o = opened(items[m])
        if o is not None:
            s = o[0]
            part = s.display == 9 if cells_only else 7 <= s.display <= 11
            if part and m > k:
                return m
            c = close_of(items, m, end)
            nxt = c + 1 if c < end else end
        elif items[m][0] == 'close':
            return m
    return end


def span_of(e):
    if e.colspan <= 1:
        return 1
    return min(e.colspan, MAXCOLS)


def t_row(items, k, c, ts, te, r, cells):
    c = min(c, len(items))
    if k >= c:
        return
    nxt = k + 1
    col = 0
    for m in range(k + 1, c):
        if m < nxt or len(cells) >= MAXCELLS:
            continue
        o = opened(items[m])
        if o is not None:
            s, e = o
            cl = close_of(items, m, c)
            after = cl + 1 if cl < c else c
            if s.display in (3, 11):
                nxt = after
            elif s.display == 9:
                sp = span_of(e)
                cells.append(Rec(lo=m, hi=after, el=True, row=r, col=col, span=sp, s=s, e=e))
                col = col + sp if col < MAXCOLS else col
                nxt = after
            else:
                n = stray_end(items, m, c, True)
                cells.append(Rec(lo=m, hi=n, el=False, row=r, col=col, span=1, s=ts, e=te))
                col = col + 1 if col < MAXCOLS else col
                nxt = n
        else:
            tag = items[m][0]
            if tag == 'close':
                pass
            elif tag == 'text' and ws_text(items[m][1]):
                pass
            else:
                n = stray_end(items, m, c, True)
                cells.append(Rec(lo=m, hi=n, el=False, row=r, col=col, span=1, s=ts, e=te))
                col = col + 1 if col < MAXCOLS else col
                nxt = n


def t_scan(items, lo, tend, ts, te, rows, cells, caps):
    tend = min(tend, len(items))
    if lo >= tend:
        return
    nxt = lo + 1
    anon = False
    col = 0
    for k in range(lo + 1, tend):
        if k < nxt or len(cells) >= MAXCELLS or len(rows) >= MAXCELLS:
            continue
        o = opened(items[k])
        if o is not None:
            s, e = o
            c = close_of(items, k, tend)
            after = c + 1 if c < tend else tend
            if s.display in (3, 11):
                nxt = after
            elif s.display == 10:
                caps.append((k, after))
                nxt = after
                anon = False
            elif s.display == 7:
                anon = False
            elif s.display == 8:
                rows.append(Rec(src=k, el=True, s=s, e=e))
                t_row(items, k, c, ts, te, len(rows) - 1, cells)
                nxt = after
                anon = False
            elif s.display == 9:
                if not anon:
                    rows.append(Rec(src=lo, el=False, s=ts, e=te))
                    anon = True
                    col = 0
                sp = span_of(e)
                cells.append(Rec(lo=k, hi=after, el=True, row=len(rows) - 1, col=col, span=sp, s=s, e=e))
                col = col + sp if col < MAXCOLS else col
                nxt = after
            else:
                n = stray_end(items, k, tend, False)
                rows.append(Rec(src=lo, el=False, s=ts, e=te))
                cells.append(Rec(lo=k, hi=n, el=False, row=len(rows) - 1, col=0, span=1, s=ts, e=te))
                anon = False
                nxt = n
        else:
            tag = items[k][0]
            stray = tag != 'close' and not (tag == 'text' and ws_text(items[k][1]))
            if stray:
                n = stray_end(items, k, tend, False)
                rows.append(Rec(src=lo, el=False, s=ts, e=te))
                cells.append(Rec(lo=k, hi=n, el=False, row=len(rows) - 1, col=0, span=1, s=ts, e=te))
                anon = False
                nxt = n


def bframe(src, depth, x, y, w, h, s, e, el, slot):
    vis = el and not e.hidden
    return frag(kind=0, depth=depth, src=src, x=x, y=y, w=w, h=h, cx=add32(x, add32(s.border_left, s.padding_left)),
                cy=add32(y, add32(s.border_top, s.padding_top)), cw=s32(sub(w, hpad(s))), mx0=x, mx1=add32(x, w),
                want=w, bg=s.background if vis else 0, bc=s.border_color if vis else 0,
                bt=s.border_top if el else 0, br=s.border_right if el else 0, bb=s.border_bottom if el else 0,
                bl=s.border_left if el else 0, ov=e.overflow if el else 0, slot=slot)


def bpaint(f):
    return Rec(x=f.x, y=f.y, w=f.w, h=f.h, bg=f.bg, bt=f.bt, br=f.br, bb=f.bb, bl=f.bl, bc=f.bc, layer=f.layer,
               fix=f.fix)


def vshift(l, a, b, d):
    if d == 0:
        return
    for k in range(a, min(b, len(l.frags))):
        g = l.frags[k].copy()
        g.y = add32(g.y, d)
        g.cy = add32(g.cy, d)
        l.frags[k] = g
        if g.kind == 0 and g.slot < len(l.boxes):
            l.boxes[g.slot] = l.boxes[g.slot].copy(y=add32(l.boxes[g.slot].y, d))


def cell_root(s):
    t = root_block(s, None)
    t.width = auto()
    t.min_width = auto()
    t.max_width = auto()
    t.margin_top = Len(1, 0)
    t.margin_bottom = Len(1, 0)
    t.margin_left = Len(1, 0)
    t.margin_right = Len(1, 0)
    return t


def muldiv(a, b, c):
    if c == 0:
        return 0
    return min(a * b // c, C40)


def cut40(v):
    return min(v, C40)


def distribute(cmin, cmax, inner, cfix=None):
    # Wave 72: cfix[c] 1 marks a column with a px width; with room beyond the preferred widths,
    # only the other columns share it (when their preferred widths sum to more than 0).
    n = min(len(cmin), len(cmax))
    out = []
    if n == 0:
        return out
    cfix = cfix or []
    fx = lambda c: cfix[c] if c < len(cfix) else 0
    inner = cut40(inner)
    smin = smax = sw = 0
    for c in range(n):
        smin = cut40(smin + cut40(cmin[c]))
        smax = cut40(smax + cut40(max(cmin[c], cmax[c])))
        if fx(c) == 0:
            sw = cut40(sw + cut40(max(cmin[c], cmax[c])))
    tot = 0
    for c in range(n):
        lo = cut40(cmin[c])
        hi = cut40(max(cmin[c], cmax[c]))
        if inner >= smax:
            extra = inner - smax
            if sw > 0:
                v = cut40(hi + muldiv(extra, hi, sw)) if fx(c) == 0 else hi
            else:
                v = cut40(hi + muldiv(extra, hi, smax)) if smax > 0 else cut40(hi + extra // n)
        elif inner > smin and smax > smin:
            v = cut40(lo + muldiv(inner - smin, sub(hi, lo), smax - smin))
        else:
            v = lo
        tot = cut40(tot + v)
        out.append(v)
    if tot < inner and inner >= smin:
        out[n - 1] = cut40(out[n - 1] + (inner - tot))
    return out


def table(items, lo, hi, cw, vh, root, fuel):
    end = min(hi, len(items))
    if lo >= end or fuel == 0:
        return empty()
    o = opened(items[lo])
    if o is None:
        return empty()
    ts, te = o
    if isflex(ts):
        return flex_el(items, lo, end, cw, vh, ts, te, ts, fuel - 1)
    tend = close_of(items, lo, end)
    rows, cells, caps = [], [], []
    t_scan(items, lo, tend, ts, te, rows, cells, caps)
    ncol = 0
    for c in cells:
        ncol = max(ncol, c.col + c.span if c.col < MAXCOLS and c.span <= MAXCOLS else MAXCOLS)
    ncol = min(ncol, MAXCOLS)
    sp = te.bspace
    tt = ts_of(ts, te)
    mins, maxs = [], []
    for c in cells:
        l = drive(items, c.lo, c.hi, 0, vh, ts, cell_root(c.s), root_ext(c.e), c.el, False, 0, fuel - 1)
        pad = hpad(c.s) if c.el else 0
        m1 = 0
        for f in l.frags:
            root_frag = c.el and f.kind == 0 and f.src == c.lo
            if f.kind != 1 and not root_frag:
                m1 = max(m1, f.x + f.w)
        rpad = c.s.padding_right + c.s.border_right if c.el else 0
        mn = max(cut40(m1 + rpad), pad)
        if c.el:
            mx = cut40(fit_w(ts_of(c.s, c.e), cw, items[c.lo + 1:c.hi]) + pad) if c.lo < c.hi <= len(items) else pad
        elif c.lo < c.hi <= len(items):
            mx = fit_w(tt, cw, items[c.lo:c.hi])
        else:
            mx = 0
        if c.el and c.s.width.kind == 1:
            wv = cut40(used_w(c.s, cw) + pad)
            mn = max(mn, wv)
            mx = wv
        mins.append(mn)
        maxs.append(max(mx, mn))
    cmin = [0] * ncol
    cmax = [0] * ncol
    for k, c in enumerate(cells):
        if c.span == 1 and c.col < ncol:
            cmin[c.col] = max(cmin[c.col], mins[k])
            cmax[c.col] = max(cmax[c.col], maxs[k])
    for k, c in enumerate(cells):
        if c.span > 1:
            a = c.col
            b = c.col + c.span if c.col < MAXCOLS and c.span <= MAXCOLS and c.col + c.span < ncol else ncol
            if a < b:
                hmin = hmax = 0
                for j in range(a, b):
                    hmin = cut40(hmin + cmin[j])
                    hmax = cut40(hmax + cmax[j])
                gaps = cut40((b - a - 1) * sp)
                hmin = cut40(hmin + gaps)
                hmax = cut40(hmax + gaps)
                n = b - a
                if mins[k] > hmin:
                    d = mins[k] - hmin
                    for j in range(a, b):
                        cmin[j] = cut40(cmin[j] + d // n + (d % n if j + 1 == b else 0))
                if maxs[k] > hmax:
                    d = maxs[k] - hmax
                    for j in range(a, b):
                        cmax[j] = cut40(cmax[j] + d // n + (d % n if j + 1 == b else 0))
    smin = smax = 0
    for j in range(ncol):
        cmax[j] = max(cmax[j], cmin[j])
        smin = cut40(smin + cmin[j])
        smax = cut40(smax + cmax[j])
    nsp = cut40((ncol + 1) * sp) if ncol > 0 else 0
    minsum = cut40(smin + nsp)
    maxsum = cut40(smax + nsp)
    tpad = hpad(ts)
    used = cut40(mlv(ts, cw) + mrv(ts, cw) + tpad)
    avail = sub(cw, used)
    if not is_auto(ts.width):
        wc = max(used_w(ts, cw), minsum)
    else:
        wc = max(min(maxsum, avail), minsum)
    inner = sub(wc, nsp)
    cfix = [0] * ncol
    for c in cells:
        if c.span == 1 and c.el and c.s.width.kind == 1 and c.col < ncol:
            cfix[c.col] = 1
    colw = distribute(cmin, cmax, inner, cfix)
    colx = []
    x = sp
    for j in range(ncol):
        colx.append(x)
        x = cut40(x + (colw[j] if j < len(colw) else 0) + sp)
    bw = s32(wc + tpad)
    out = empty()
    y = 0
    for (c0, c1) in caps:
        o = opened(items[c0])
        if o is not None:
            s, e = o
            l = drive(items, c0, c1, bw, vh, ts, root_block(s, None), root_ext(e), True, False, 0, fuel - 1)
            add_sub(out, l, 0, y, 0, 0, s32(lo + 1), False)
            y = add32(y, l.height)
    y0 = y
    tslot = len(out.boxes)
    out.boxes.append(blank_box())
    bl = add32(ts.border_left, ts.padding_left)
    bt = add32(ts.border_top, ts.padding_top)
    sp32 = s32(sp)
    ry = add32(add32(y0, bt), sp32 if rows else 0)
    for r, row in enumerate(rows):
        rslot = len(out.boxes)
        out.boxes.append(blank_box())
        rh = 0
        done = []
        for c in cells:
            if c.row == r and c.col < ncol:
                b = c.col + c.span if c.span <= MAXCOLS and c.col + c.span < ncol else ncol
                wk = 0
                for j in range(c.col, b):
                    wk = cut40(wk + colw[j])
                if b > c.col:
                    wk = cut40(wk + (b - c.col - 1) * sp)
                cx = colx[c.col] if c.col < len(colx) else 0
                l = drive(items, c.lo, c.hi, s32(wk), vh, ts, cell_root(c.s), root_ext(c.e), c.el, False, 0, fuel - 1)
                fa = len(out.frags)
                add_sub(out, l, add32(bl, s32(cx)), ry, 2, 0, s32(lo + 1), False)
                fb = len(out.frags)
                done.append((fa, fb, l.height, c.e.valign, c.el, c.lo))
                rh = max(rh, l.height)
        if row.el and row.s.height.kind == 1 and rh < row.s.height.v:
            rh = row.s.height.v
        for (fa, fb, h, va, el, clo) in done:
            ch = min(h, rh)
            off = (rh - ch) // 2 if va == 2 else rh - ch if va == 3 else 0
            q = fb
            if el:
                for k in range(fa, fb):
                    if out.frags[k].kind == 0 and out.frags[k].src == clo and q == fb:
                        q = k
            if q < fb:
                vshift(out, fa, q, off)
                vshift(out, q + 1, fb, off)
                g = out.frags[q].copy(h=rh)
                out.frags[q] = g
                if g.slot < len(out.boxes):
                    out.boxes[g.slot] = out.boxes[g.slot].copy(h=rh)
            else:
                vshift(out, fa, fb, off)
        rw = s32(wc - 2 * sp if wc > 2 * sp else 0)
        rf = bframe(row.src, 1, add32(bl, sp32), ry, rw, rh, row.s, row.e, row.el, rslot)
        out.boxes[rslot] = bpaint(rf)
        out.frags.append(rf)
        ry = add32(add32(ry, rh), sp32)
    top_c = add32(y0, bt)
    content = ry - top_c if ry > top_c else 0
    bh = add32(add32(bt, content), add32(ts.padding_bottom, ts.border_bottom))
    if ts.height.kind == 1:
        bh = max(bh, add32(ts.height.v, s32(vpad(ts))))
    tf = bframe(lo, 0, 0, y0, bw, bh, ts, te, True, tslot)
    out.boxes[tslot] = bpaint(tf)
    out.frags.append(tf)
    out.height = add32(y0, bh)
    return out


# ---------------------------------------------------------------- Wave 65: flexbox (src/flex.rt)
F40 = 2**40


def fa(a, b):
    return min(a + b, F40)


def fclamp(mn, mx, v):
    return max(mn, min(v, mx))


def isflex(s):
    return s.display in (12, 13)


def fx_scan(items, lo, tend, ts):
    tend = min(tend, len(items))
    its = []
    nxt, plo, pon, pvis = lo, 0, False, False

    def end(k):
        nonlocal pon, pvis
        if pon and pvis:
            its.append(Rec(lo=plo, hi=k, el=False, abs=False, s=ts, e=Ext()))
        pon, pvis = False, False

    for k in range(lo + 1 if lo < tend else tend, tend):
        if not (k >= nxt and len(its) < 4096):
            continue
        it = items[k]
        o = opened(it)
        if o is not None:
            s, e = o
            c = close_of(items, k, tend)
            end(k)
            a = c + 1 if c < tend else tend
            if s.display != 3:
                its.append(Rec(lo=k, hi=a, el=True, abs=e.position in (2, 3), s=s, e=e))
            nxt = a
        elif it[0] == 'text':
            if not pon:
                plo = k
            pon = True
            pvis = pvis or not ws_text(it[1])
        elif it[0] != 'close':
            end(k)
            its.append(Rec(lo=k, hi=k + 1, el=False, abs=False, s=ts, e=Ext()))
    end(tend)
    return its


def f_al(ce, it):
    return it.e.align_self - 1 if it.el and it.e.align_self != 0 else ce.align_items


def fi_mg(it, l, iw):
    return px_of(l, sat(iw)) if it.el else 0


def fi_au(it, l):
    return it.el and is_auto(l)


def fi_hp(it):
    return hpad(it.s) if it.el else 0


def fi_vp(it):
    return vpad(it.s) if it.el else 0


def fi_ov(it):
    return it.el and not it.abs and not isflex(it.s)


def fi_mode(it):
    return 2 if it.el and not it.abs and isflex(it.s) else 0


def fi_root(s, w, h):
    return scopy(s, display=12 if isflex(s) else 1, width=Len(1, s32(w)), height=h, border_box=False,
                 min_width=auto(), max_width=auto(), min_height=auto(), max_height=auto(),
                 margin_top=Len(1, 0), margin_bottom=Len(1, 0), margin_left=Len(1, 0), margin_right=Len(1, 0))


def fi_maxc(items, tx, w, it):
    if it.el and isflex(it.s) and it.e.flex_dir < 2:
        m, n = 0, 0
        for x in fx_scan(items, it.lo, close_of(items, it.lo, it.hi), it.s):
            if x.abs:
                continue
            o = fa(fa(fi_maxc0(items, ts_of(it.s, it.e), w, x), fi_hp(x)),
                   fa(fi_mg(x, x.s.margin_left, w), fi_mg(x, x.s.margin_right, w)))
            m = fa(fa(m, 0 if n == 0 else px_of(it.e.col_gap, sat(w))), o)
            n += 1
        return m
    return fi_maxc0(items, tx, w, it)


def fi_maxc0(items, tx, w, it):
    if it.lo < it.hi <= len(items):
        if it.el:
            return fit_w(ts_of(it.s, it.e), sat(w), items[it.lo + 1:it.hi])
        return fit_w(tx, sat(w), items[it.lo:it.hi])
    return 0


def fi_outw(items, tx, w, it):
    return fa(fa(fi_maxc(items, tx, w, it), fi_hp(it)), fa(fi_mg(it, it.s.margin_left, w), fi_mg(it, it.s.margin_right, w)))


def fx_maxw(items, tx, w, row, g, its):
    m, n = 0, 0
    for it in its:
        if it.abs:
            continue
        if row:
            m = fa(fa(m, 0 if n == 0 else g), fi_outw(items, tx, w, it))
        else:
            m = max(m, fi_outw(items, tx, w, it))
        n += 1
    return m


def f_iw(items, s, ex, cw, its):
    if s.display == 13 and is_auto(s.width):
        avail = sub(cw, mlv(s, cw) + mrv(s, cw) + hpad(s))
        return wclamp(s, cw, min(avail, sat(fx_maxw(items, ts_of(s, ex), cw, ex.flex_dir < 2, px_of(ex.col_gap, cw), its))))
    return used_w(s, cw)


def fl_ctx(items, lo, cw, s, ex, its):
    iw = sat(f_iw(items, s, ex, cw, its))
    oh = hspec(s, False, 0)
    row = ex.flex_dir < 2
    ih = sat(oh if oh is not None else 0)
    return Rec(s=s, e=ex, tx=ts_of(s, ex), row=row, rev=ex.flex_dir in (1, 3), wrap=ex.flex_wrap != 0,
               wrev=ex.flex_wrap == 2, iw=iw,
               g=px_of(ex.col_gap, sat(iw)) if row else px_of(ex.row_gap, ih),
               cg=px_of(ex.row_gap, ih) if row else px_of(ex.col_gap, sat(iw)),
               ihd=oh is not None, ih=ih, cx0=add32(s.border_left, s.padding_left),
               cy0=add32(s.border_top, s.padding_top), lo=lo)


def m1_of(l, el, lo):
    m1 = 0
    for f in l.frags:
        if f.kind != 1 and not (el and f.kind == 0 and f.src == lo):
            m1 = max(m1, f.x + f.w)
    return m1


def fi_minc(items, vh, c, it, fuel):
    if it.el:
        l = drive(items, it.lo, it.hi, 0, vh, c.s, cell_root(it.s), root_ext(it.e), True, False, 0, fuel)
        return sub(m1_of(l, True, it.lo), it.s.border_left + it.s.padding_left)
    l = drive(items, it.lo, it.hi, 0, vh, c.s, c.s, c.e, False, False, 0, fuel)
    return m1_of(l, False, it.lo)


def fstr(c, it):
    if f_al(c.e, it) != 0:
        return False
    if not it.el:
        return True
    s = it.s
    if c.row:
        return s.height.kind != 1 and not is_auto(s.margin_top) and not is_auto(s.margin_bottom)
    return is_auto(s.width) and not is_auto(s.margin_left) and not is_auto(s.margin_right)


def fx_of(c, it, k, base, mn, mx, cr):
    s, iw = it.s, c.iw
    if c.row:
        ms_l, me_l = (s.margin_right, s.margin_left) if c.rev else (s.margin_left, s.margin_right)
        cs_l, ce_l = (s.margin_bottom, s.margin_top) if c.wrev else (s.margin_top, s.margin_bottom)
    else:
        ms_l, me_l = (s.margin_bottom, s.margin_top) if c.rev else (s.margin_top, s.margin_bottom)
        cs_l, ce_l = (s.margin_right, s.margin_left) if c.wrev else (s.margin_left, s.margin_right)
    return Rec(it=it, k=k, base=base, hyp=fclamp(mn, mx, base), mn=mn, mx=mx,
               fg=min(it.e.grow, 1048576) if it.el else 0, fs=min(it.e.shrink, 1048576) if it.el else 100,
               ms=fi_mg(it, ms_l, iw), me=fi_mg(it, me_l, iw), pp=fi_hp(it) if c.row else fi_vp(it),
               mas=fi_au(it, ms_l), mae=fi_au(it, me_l), cs=fi_mg(it, cs_l, iw), ce=fi_mg(it, ce_l, iw),
               cp=fi_vp(it) if c.row else fi_hp(it), cas=fi_au(it, cs_l), cae=fi_au(it, ce_l), cross=cr,
               st=fstr(c, it), al=f_al(c.e, it))


def fm_row(items, vh, c, it, k, fuel):
    mx0 = fi_maxc(items, c.tx, c.iw, it)
    if it.el and it.e.basis.kind in (1, 2):
        b = content_of(it.s, hpad(it.s), px_of(it.e.basis, sat(c.iw)))
    elif it.el and it.e.basis.kind == 0:
        w = wspec(it.s, sat(c.iw))
        b = w if w is not None else mx0
    else:
        b = mx0
    b = cut40(b)
    mx = cut40(content_of(it.s, hpad(it.s), px_of(it.s.max_width, sat(c.iw)))) if it.el and not is_auto(it.s.max_width) else F40
    if it.el and not is_auto(it.s.min_width):
        mn = cut40(content_of(it.s, hpad(it.s), px_of(it.s.min_width, sat(c.iw))))
    elif not it.el or it.e.overflow == 0:
        w = wspec(it.s, sat(c.iw)) if it.el else None
        mn = min(min(cut40(fi_minc(items, vh, c, it, fuel)), w if w is not None else F40), mx)
    else:
        mn = 0
    return fx_of(c, it, k, b, mn, mx, 0)


def fm_col(items, vh, c, it, k, fuel):
    col_st = not c.wrap and fstr(c, it)
    if it.el:
        if col_st:
            w = sat(c.iw)
            cr = wclamp(it.s, w, sub(w, mlv(it.s, w) + mrv(it.s, w) + hpad(it.s)))
        elif it.lo < it.hi <= len(items):
            cr = fl_u(sat(c.iw), ts_of(it.s, it.e), items[it.lo + 1:it.hi])
        else:
            cr = 0
    elif col_st:
        cr = c.iw
    else:
        cr = min(c.iw, fi_maxc(items, c.tx, c.iw, it))
    cr = cut40(cr)
    if it.el:
        l = drive(items, it.lo, it.hi, s32(cr + hpad(it.s)), vh, c.s, fi_root(it.s, cr, auto()), root_ext(it.e),
                  fi_ov(it), False, fi_mode(it), fuel)
        ch = sub(l.height, vpad(it.s))
    else:
        ch = drive(items, it.lo, it.hi, s32(cr), vh, c.s, c.s, c.e, False, False, 0, fuel).height
    ch = cut40(ch)
    if it.el and it.e.basis.kind == 1:
        b = content_of(it.s, vpad(it.s), it.e.basis.v)
    elif it.el and it.e.basis.kind == 2 and c.ihd:
        b = content_of(it.s, vpad(it.s), px_of(it.e.basis, sat(c.ih)))
    elif it.el and it.e.basis.kind == 0 and it.s.height.kind == 1:
        b = content_of(it.s, vpad(it.s), it.s.height.v)
    else:
        b = ch
    mx = cut40(content_of(it.s, vpad(it.s), it.s.max_height.v)) if it.el and it.s.max_height.kind == 1 else F40
    if it.el and it.s.min_height.kind == 1:
        mn = cut40(content_of(it.s, vpad(it.s), it.s.min_height.v))
    elif not it.el or it.e.overflow == 0:
        h = content_of(it.s, vpad(it.s), it.s.height.v) if it.el and it.s.height.kind == 1 else F40
        mn = min(min(ch, h), mx)
    else:
        mn = 0
    return fx_of(c, it, k, cut40(b), mn, mx, cr)


def fo(t, x):
    return fa(fa(fa(t, x.ms), x.me), x.pp)


def fx_sort(xs):
    s = []
    for x in xs:
        out, done = [], False
        for y in s:
            if not done and x.it.e.order < y.it.e.order:
                out += [x, y]
                done = True
            else:
                out.append(y)
        if not done:
            out.append(x)
        s = out
    return s


def fx_lines(xs, im, g, wrap):
    lines, a, used = [], 0, 0
    for j, x in enumerate(xs):
        o = fo(x.hyp, x)
        if a < j and wrap and im < fa(fa(used, g), o):
            lines.append((a, j))
            a, used = j, o
        else:
            used = o if j == a else fa(fa(used, g), o)
    if a < len(xs):
        lines.append((a, len(xs)))
    return lines


def gaps(g, a, b):
    return muldiv(g, max(b - a - 1, 0), 1)


def r_line(xs, im, g, t, z, a, b):
    gr = fa(sum_hyp(xs, a, b), gaps(g, a, b)) < im
    for j in range(a, min(b, len(xs))):
        x = xs[j]
        fz = (x.fg == 0 or x.hyp < x.base) if gr else (x.fs == 0 or x.base < x.hyp)
        t[j] = x.hyp if fz else x.base
        z[j] = fz

    def used():
        s = gaps(g, a, b)
        for j in range(a, min(b, len(xs))):
            s = fa(s, fo(t[j] if z[j] else xs[j].base, xs[j]))
        return s

    def fac(x):
        return x.fg if gr else min(x.fs, 1048576) * cut40(x.base)

    u0 = used()
    free0 = sub(im, u0) if gr else sub(u0, im)
    for _ in range(max(b - a, 0) + 1):
        js = [j for j in range(a, min(b, len(xs))) if not z[j]]
        u = used()
        sraw = sum((xs[j].fg if gr else xs[j].fs) for j in js)
        free = sub(im, u) if gr else sub(u, im)
        if sraw < 100:
            free = min(free, muldiv(free0, sraw, 100))
        sumf = min(sum(fac(xs[j]) for j in js), 2**64 - 1)
        last = js[-1] if js else b

        def share(x):
            return 0 if sumf == 0 else muldiv(free, fac(x), sumf)
        oth = sum(share(xs[j]) for j in js if j != last)

        def uu(j):
            x = xs[j]
            sh = (0 if sumf == 0 else sub(free, oth)) if j == last else share(x)
            return fa(x.base, sh) if gr else sub(x.base, sh)
        cc = {j: fclamp(xs[j].mn, xs[j].mx, uu(j)) for j in js}
        pv = sum(sub(cc[j], uu(j)) for j in js)
        nv = sum(sub(uu(j), cc[j]) for j in js)
        for j in js:
            t[j] = cc[j]
            z[j] = pv == nv or (nv < pv and uu(j) < cc[j]) or (pv < nv and cc[j] < uu(j))


def sum_hyp(xs, a, b):
    s = 0
    for j in range(a, min(b, len(xs))):
        s = fa(s, fo(xs[j].hyp, xs[j]))
    return s


def fx_resolve(xs, lines, im, g):
    t = [0] * len(xs)
    z = [False] * len(xs)
    for a, b in lines:
        r_line(xs, im, g, t, z, a, b)
    return [fclamp(x.mn, x.mx, t[j]) for j, x in enumerate(xs)]


def j_off(jc, free, n):
    if jc == 1:
        return free
    if jc == 2:
        return free // 2
    if jc == 4 and n > 0:
        return free // n // 2
    if jc == 5:
        return free // (n + 1)
    return 0


def j_btw(jc, free, n):
    if jc == 3:
        return free // (n - 1) if n > 1 else 0
    if jc == 4 and n > 0:
        return free // n
    if jc == 5:
        return free // (n + 1)
    return 0


def fx_mpos(xs, t, lines, im, g, jc, rev):
    p = [0] * len(xs)
    for a, b in lines:
        rng = range(a, min(b, len(xs)))
        used = gaps(g, a, b)
        for j in rng:
            used = fa(used, fo(t[j], xs[j]))
        mm = max(im, used)
        free = sub(im, used)
        na = sum((1 if xs[j].mas else 0) + (1 if xs[j].mae else 0) for j in rng)
        n = max(b - a, 0)
        au = na > 0 and free > 0
        sh = free // na if au else 0
        cur = 0 if au else j_off(jc, free, n)
        btw = 0 if au else j_btw(jc, free, n)
        for j in rng:
            x = xs[j]
            st0 = fa(fa(cur, sh if x.mas else 0), x.ms)
            p[j] = st0
            cur = fa(fa(fa(fa(fa(st0, fa(t[j], x.pp)), x.me), sh if x.mae else 0), g), btw)
        if rev:
            for j in rng:
                p[j] = sub(mm, fa(p[j], fa(t[j], xs[j].pp)))
    return p


def fx_hcc(items, vh, c, xs, t, fuel):
    out = []
    for j, x in enumerate(xs):
        it = x.it
        if not c.row:
            out.append(x.cross)
        elif it.el:
            hs = hspec(it.s, False, 0)
            if hs is not None:
                v = hs
            else:
                l = drive(items, it.lo, it.hi, s32(t[j] + hpad(it.s)), vh, c.s, fi_root(it.s, t[j], auto()),
                          root_ext(it.e), fi_ov(it), False, fi_mode(it), fuel)
                v = hclamp(it.s, False, 0, sub(l.height, vpad(it.s)))
            out.append(cut40(v))
        else:
            out.append(cut40(drive(items, it.lo, it.hi, s32(t[j]), vh, c.s, c.s, c.e, False, False, 0, fuel).height))
    return out


def fco(v, x):
    return fa(fa(fa(v, x.cp), x.cs), x.ce)


def lsum(g, ls):
    s = 0
    for k, v in enumerate(ls):
        s = fa(fa(s, 0 if k == 0 else g), v)
    return s


def fx_lcs(c, xs, hcc, lines):
    out = []
    for a, b in lines:
        m = 0
        for j in range(a, min(b, len(xs))):
            m = max(m, fco(hcc[j], xs[j]))
        if c.wrap:
            out.append(m)
        elif c.row:
            out.append(c.ih if c.ihd else hclamp(c.s, False, 0, sat(m)))
        else:
            out.append(c.iw)
    return out


def ac_off(ac, free, n):
    if ac == 2:
        return free
    if ac == 3:
        return free // 2
    if ac == 5 and n > 0:
        return free // n // 2
    if ac == 6:
        return free // (n + 1)
    return 0


def ac_btw(ac, free, n):
    if ac == 4:
        return free // (n - 1) if n > 1 else 0
    if ac == 5 and n > 0:
        return free // n
    if ac == 6:
        return free // (n + 1)
    return 0


def fx_lpos(c, lcs, ic):
    n = len(lcs)
    free = sub(ic, lsum(c.cg, lcs))
    stt = c.wrap and c.e.align_content == 0 and n > 0
    add = free // n if stt else 0
    rem = free % n if stt else 0
    btw = ac_btw(c.e.align_content, free, n) if c.wrap else 0
    cur = ac_off(c.e.align_content, free, n) if c.wrap else 0
    ps, sz = [], []
    for k, v in enumerate(lcs):
        lv = fa(v, fa(add, rem if k + 1 == n else 0))
        ps.append(cur)
        sz.append(lv)
        cur = fa(fa(fa(cur, lv), c.cg), btw)
    return ps, sz


def al_off(al, free):
    return free if al == 2 else free // 2 if al == 3 else 0


def cclamp(c, x, v):
    if x.it.el:
        return hclamp(x.it.s, False, 0, sat(v)) if c.row else wclamp(x.it.s, sat(c.iw), sat(v))
    return v


def fx_places(c, xs, t, mp, hcc, lines, lps, lsz, ic, n):
    ps = [Rec(mp=0, mb=0, mc=0, cp=0, cc=0, cb=0) for _ in range(n)]
    mm = max(ic, lsum(c.cg, lsz))
    for li, (a, b) in enumerate(lines):
        lp = lps[li] if li < len(lps) else 0
        ls = lsz[li] if li < len(lsz) else 0
        for j in range(a, min(b, len(xs))):
            x = xs[j]
            cc = cut40(cclamp(c, x, sub(sub(sub(ls, x.cs), x.ce), x.cp))) if x.st else hcc[j]
            free = sub(ls, fco(cc, x))
            if x.st:
                off = 0
            elif x.cas and x.cae:
                off = free // 2
            elif x.cas:
                off = free
            elif x.cae:
                off = 0
            else:
                off = al_off(x.al, free)
            p = fa(fa(lp, off), x.cs)
            cb = fa(cc, x.cp)
            if x.k < n:
                ps[x.k] = Rec(mp=mp[j], mb=fa(t[j], x.pp), mc=t[j], cc=cc, cb=cb, cp=sub(mm, fa(p, cb)) if c.wrev else p)
    return ps


# Wave 65's flex theorems checked on every flex container the model lays out (props.py): None
# (off) or a dict counting the cases checked and the violations.
PROPS = None


def flex_props(c, xs, lines, t, mp, lps, lsz, im):
    P = PROPS
    for j, x in enumerate(xs):
        P['minmax'] += 1
        if not (x.mn <= t[j] <= max(x.mn, x.mx)):
            P['bad_minmax'] += 1
    for j in range(len(xs) - 1):
        P['order'] += 1
        if xs[j].it.e.order > xs[j + 1].it.e.order:
            P['bad_order'] += 1
    for a, b in lines:
        u = gaps(c.g, a, b)
        for j in range(a, b):
            u = fa(u, fo(t[j], xs[j]))
        if u >= F40:
            continue
        for j in range(a, b - 1):
            x, y = xs[j], xs[j + 1]
            P['overlap'] += 1
            if not c.rev:
                ok = fa(fa(fa(mp[j], t[j]), x.pp), x.me) <= sub(mp[j + 1], y.ms)
            else:
                ok = fa(fa(fa(mp[j + 1], t[j + 1]), y.pp), y.ms) <= sub(mp[j], x.me)
            if not ok:
                P['bad_overlap'] += 1
                if P.get('show', 0) > 0:
                    P['show'] -= 1
                    print('overlap', c.rev, c.e.justify, im, [(mp[k], t[k], xs[k].pp, xs[k].ms, xs[k].me, xs[k].mas, xs[k].mae) for k in range(a, b)])
        sh = fa(sum_hyp(xs, a, b), gaps(c.g, a, b))
        gr = sh < im
        fac = [(xs[j].fg if gr else xs[j].fs) for j in range(a, b)]
        if sh != im and sum(fac) >= 100 and all(
                (xs[j].mn < t[j] < xs[j].mx) or (fac[j - a] == 0 and t[j] == xs[j].base == xs[j].hyp) for j in range(a, b)):
            P['sum'] += 1
            if u != im:
                P['bad_sum'] += 1
    for k in range(len(lps) - 1):
        P['lines'] += 1
        if fa(lps[k], lsz[k]) > lps[k + 1]:
            P['bad_lines'] += 1


def flex_el(items, lo, e, cw, vh, s, ex, ss, fuel):
    its = fx_scan(items, lo, close_of(items, lo, e), ss)
    c = fl_ctx(items, lo, cw, s, ex, its)
    xs0 = []
    for k, it in enumerate(its):
        if not it.abs:
            xs0.append(fm_row(items, vh, c, it, k, fuel) if c.row else fm_col(items, vh, c, it, k, fuel))
    xs = fx_sort(xs0)
    if c.row:
        im = c.iw
    elif c.ihd:
        im = c.ih
    else:
        im = cut40(hclamp(c.s, False, 0, sat(fa(sum_hyp(xs, 0, len(xs)), gaps(c.g, 0, len(xs))))))
    lines = fx_lines(xs, im, c.g, c.wrap)
    t = fx_resolve(xs, lines, im, c.g)
    mp = fx_mpos(xs, t, lines, im, c.g, c.e.justify, c.rev)
    hcc = fx_hcc(items, vh, c, xs, t, fuel)
    lcs = fx_lcs(c, xs, hcc, lines)
    ic = (c.ih if c.ihd else hclamp(c.s, False, 0, sat(lsum(c.cg, lcs)))) if c.row else c.iw
    lps, lsz = fx_lpos(c, lcs, ic)
    if PROPS is not None:
        flex_props(c, xs, lines, t, mp, lps, lsz, im)
    ps = fx_places(c, xs, t, mp, hcc, lines, lps, lsz, ic, len(its))
    l = empty()
    l.boxes.append(blank_box())
    bfc = s32(c.lo + 1)
    for k, it in enumerate(its):
        p = ps[k]
        if it.abs:
            sub_ = drive(items, it.lo, it.hi, s32(c.iw), vh, c.s, c.s, c.e, False, False, 0, fuel)
            add_sub(l, sub_, c.cx0, c.cy0, 1, 0, bfc, False)
        else:
            rw = s32(p.mc if c.row else p.cc)
            rh = s32(p.cc if c.row else p.mc)
            w = s32(p.mb if c.row else p.cb)
            sub_ = drive(items, it.lo, it.hi, w, vh, c.s, fi_root(it.s, rw, Len(1, s32(rh))), root_ext(it.e), fi_ov(it),
                         False, fi_mode(it), fuel)
            add_sub(l, sub_, add32(c.cx0, s32(p.mp if c.row else p.cp)), add32(c.cy0, s32(p.cp if c.row else p.mp)),
                    1, 0, bfc, False)
    bw = s32(fa(c.iw, hpad(c.s)))
    bh = s32(fa(ic if c.row else im, vpad(c.s)))
    tf = bframe(c.lo, 0, 0, 0, bw, bh, c.s, c.e, True, 0)
    l.boxes[0] = bpaint(tf)
    l.frags.append(tf)
    l.height = add32(0, bh)
    return l


def flex(items, lo, hi, cw, vh, s, ex, fuel):
    end = min(hi, len(items))
    if lo >= end:
        return empty()
    o = opened(items[lo])
    if o is None:
        return empty()
    return flex_el(items, lo, end, cw, vh, s, ex, o[0], fuel)
