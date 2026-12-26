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


def key_of(bold, e):
    return (e.family if e.family < 3 else 0) * 4 + (2 if bold else 0) + (1 if e.italic else 0)


# ---------------------------------------------------------------- Width
def is_auto(l):
    return not (l.kind == 1 or l.kind == 2)


def px_of(l, base):
    if l.kind == 1:
        return l.v
    if l.kind == 2:
        return sat(l.v * base // 100)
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
             br=0, bb=0, bl=0, ov=0, slot=0, fl=0, layer=0, bfc=0, nf=0)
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


def layout(items, vw, root):
    rt = ts_of(root, Ext())
    st = Rec(out=[], boxes=[], frames=[], txs=[], kinds=[], tx=rt, skip=0, line=[], lw=0, sp=0, text=[], ws=0, ibs=[],
             flog=[],
             cur=Rec(cnt=0, depth=0, cx=0, cw=vw, cy=0, hset=False, ch=0, y=0, pm=0, style=rt, ab=False, fc=0,
                     fa=False, bfc=0, layer=0, cl=0, nl=0, nr=0))
    for i, it in enumerate(items):
        tag = it[0]
        if tag in ('open', 'openx'):
            if st.skip > 0:
                st.skip = st.skip + 1 if st.skip < TOP else st.skip
            else:
                open_el(i, st, it[1], it[2] if tag == 'openx' else Ext(), items[i + 1:])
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
    for _ in range(len(st.kinds)):
        close_el(0, st)
    bound(st)
    return Rec(frags=st.out, boxes=st.boxes, text=st.text,
               height=max(sat(st.cur.y + st.cur.pm), sat(fbot(0, st.flog))), ibs=st.ibs, floats=st.flog)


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
                stk.append((f.depth, pad_clip(f, cur, sy)))
    return fcl, bcl


def display_list(l, fonts, npics, sy, sw, sh):
    ops, masks = [], []
    fcl, bcl = clips(l, sy)
    cl = FULL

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

    top = max([0] + [b.layer for b in l.boxes if b is not None])
    for ly in range(top + 1):
        for bi, b in enumerate(l.boxes):
            cl = bcl[bi]
            if b is None:
                b = Rec(x=0, y=0, w=0, h=0, bg=0, bt=0, br=0, bb=0, bl=0, bc=0, layer=0)
            if b.layer != ly:
                continue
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
        ents = {}
        for gi, f in enumerate(l.frags):
            cl = fcl[gi]
            if f.kind >= 2:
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
                continue
            if f.kind == 1 and f.layer == ly:
                for i in sorted(ents):
                    bx, en = l.ibs[i - 1], ents[i]
                    base = f.y + f.base
                    up = bx.asc + bx.pt + bx.bt
                    top = base - up if base > up else 0
                    bot = base + bx.desc + bx.pb + bx.bb
                    box(Rec(x=cap(en.x0), y=cap(top), w=cap(max(en.x1 - en.x0, 0)), h=cap(max(bot - top, 0)), bg=bx.bg,
                            bt=bx.bt, br=bx.br if en.right else 0, bb=bx.bb, bl=bx.bl if en.left else 0, bc=bx.bc))
            ents = {}
        for fi, f in enumerate(l.frags):
            if f.layer != ly:
                continue
            cl = fcl[fi]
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
                    top = y + f.base - f.base // 3
                    top = top - side // 2 if top > side // 2 else 0
                    push(0, BIAS + x + (f.w - side) // 2, BIAS + top - sy, side, side, f.color, 0)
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


def random_contents(g, items, depth):
    if depth < 3 and g.pick(3) == 0:
        random_float(g, items, depth)
    if depth < 3 and g.pick(4) == 0:
        s = random_style(g, 1)
        e = random_ext(g, 1)
        if g.pick(4) == 0:
            e.clear = 1 + g.pick(3)
        items.append(('openx', s, e))
        random_contents(g, items, depth + 1)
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
        random_contents(g, items, depth + 1)
        items.append(('close',))
        items.append(('text', words(g)))


def random_page(seed):
    g = Gen(seed)
    items = []
    body = Style(1)
    body.padding_left = 8
    body.padding_right = 8
    body.background = 0xFFF4F1EA
    items.append(('open', body))
    n = g.pick(6) + 3
    k = 0
    while k < n and k < 10:
        d = 4 if g.pick(4) == 0 else 1
        s = random_style(g, d)
        items.append(('openx', s, random_ext(g, d)))
        random_contents(g, items, 0)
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
    l = layout(random_page(seed), width, Style(1))
    return ppm(paint(l, console_glyphs, [picture()], 0, 0xFFFFFF, width, height)), l
