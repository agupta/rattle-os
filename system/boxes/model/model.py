"""A Python model of boxes' specs (specs/*.antt), written function by function from them, and of
the demo's random pages. `check.py` compares its pictures with the Rattle demo's, pixel for pixel.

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


# ---------------------------------------------------------------- Metrics
def scale_of(p):
    return min(4, max(1, (p + 8) // 16))


def adv(s):
    return 8 * s


def ascent(s):
    return 13 * s


def em(s):
    return 16 * s


def text_width(s, n):
    return sat(8 * s * n)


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


def tscale(t):
    return scale_of(t.font_size)


def lh_of(t):
    return max(t.line_height, em(tscale(t)))


def t_a(t):
    return ascent(tscale(t)) + sub(lh_of(t), em(tscale(t))) // 2


def t_d(t):
    return sub(lh_of(t), t_a(t))


def gap_of(t, sp, empty):
    if collapses(t.white_space):
        return adv(tscale(t)) if sp > 0 and not empty else 0
    return sat(sp * adv(tscale(t)))


def brk_of(t, sp):
    return sp > 0 and wraps(t.white_space)


def piece(**kw):
    d = dict(kind=0, src=0, x=0, w=0, up=0, bh=0, a=0, dn=0, brk=False, scale=0, bold=False, color=0,
             img=0, off=0, len=0, num=0)
    d.update(kw)
    return Rec(**d)


def word_piece(i, st):
    t = st.tx
    s = tscale(t)
    return piece(kind=2, src=i, w=text_width(s, len(st.text) - st.ws), up=ascent(s), bh=em(s), a=t_a(t),
                 dn=t_d(t), brk=brk_of(t, st.sp), scale=s, bold=t.bold, color=t.color, off=st.ws,
                 len=len(st.text) - st.ws)


def image_piece(i, st, w, h, ident):
    return piece(kind=3, src=i, w=w, up=h, bh=h, a=h, dn=0, brk=wraps(st.tx.white_space), img=ident)


def mdigits(n):
    return 1 if n < 10 else (2 if n < 100 else 3)


def marker_piece(i, st, s):
    t = st.tx
    sc = tscale(t)
    w = adv(sc) if s.list_style == 1 else (mdigits(s.list_number) + 1) * adv(sc)
    return piece(kind=4, src=i, w=w, up=ascent(sc), bh=em(sc), a=t_a(t), dn=t_d(t), brk=False, scale=sc,
                 bold=t.bold, color=t.color, num=0 if s.list_style == 1 else s.list_number)


def frag(**kw):
    d = dict(kind=0, depth=0, src=0, x=0, y=0, w=0, h=0, cx=0, cy=0, cw=0, mx0=0, mx1=0, want=0, brk=False,
             scale=0, bold=False, color=0, img=0, off=0, len=0, num=0)
    d.update(kw)
    return Rec(**d)


def l_top(st):
    return sadd(st.cur.y, st.cur.pm)


def l_a(st, l):
    return max([t_a(st.cur.style)] + [p.a for p in l])


def l_d(st, l):
    return max([t_d(st.cur.style)] + [p.dn for p in l])


def l_off(st, l):
    r = max([0] + [p.x + p.w for p in l])
    if st.cur.style.text_align == 1:
        return sub(st.cur.cw, r)
    if st.cur.style.text_align == 2:
        return sub(st.cur.cw, r) // 2
    return 0


def piece_frag(b, y, a, d, p):
    x = sadd(b, p.x)
    top = sadd(y, sub(a, p.up))
    w = sadd(x, p.w) - x
    return frag(kind=p.kind, depth=d, src=p.src, x=x, y=top, w=w, h=sadd(top, p.bh) - top, cx=x, cy=top, cw=w,
                mx0=x, mx1=sadd(x, p.w), brk=p.brk, scale=p.scale, bold=p.bold, color=p.color, img=p.img,
                off=p.off, len=p.len, num=p.num)


def emit(st, l):
    y, a, d = l_top(st), l_a(st, l), l_d(st, l)
    b = sadd(st.cur.cx, l_off(st, l))
    for p in l:
        st.out.append(piece_frag(b, y, a, st.cur.depth + 1, p))
    c = st.cur
    st.out.append(frag(kind=1, depth=c.depth, x=c.cx, y=y, w=c.cw, h=sadd(y, a + d) - y, cx=c.cx, cy=y, cw=c.cw,
                       mx0=c.cx, mx1=sadd(c.cx, c.cw)))
    st.cur = c.copy(y=sadd(y, a + d), pm=0)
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
    if len(st.line) == 0 or st.lw + g + p.w <= st.cur.cw:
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
    if b == 10 and keeps_nl(st.tx.white_space):
        emit(st, st.line)
        st.sp = 0
    else:
        st.sp = 1 if collapses(st.tx.white_space) else sat(st.sp + 1)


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


def mark(i, s, st):
    if s.display == 4 and s.list_style in (1, 2):
        add_piece(st, marker_piece(i, st, s), 0)
        st.sp = 1


# ---------------------------------------------------------------- Flow
def f_top(c, s):
    return sadd(c.y, max(c.pm, mtv(s, c.cw)))


def f_left(c, s):
    return sadd(c.cx, used_ml(s, c.cw))


def f_right(c, s):
    return sadd(f_left(c, s), used_w(s, c.cw) + hpad(s))


def open_frame(i, n, m, c, tx, s):
    return Rec(saved=c, tx=tx, style=s, src=i, start=n, slot=m, x=f_left(c, s), y=f_top(c, s),
               w=f_right(c, s) - f_left(c, s), mx0=c.cx, mx1=sadd(f_right(c, s), used_mr(s, c.cw)),
               want=sat(wanted(s, c.cw)), ccx=sadd(f_left(c, s), s.border_left + s.padding_left),
               ccw=sat(used_w(s, c.cw)), ccy=sadd(f_top(c, s), s.border_top + s.padding_top))


def child_cur(c, s, f):
    h = hspec(s, c.hset, c.ch)
    return Rec(depth=c.depth + 1, cx=f.ccx, cw=f.ccw, cy=f.ccy, hset=h is not None, ch=0 if h is None else sat(h),
               y=f.ccy, pm=0, style=s)


def open_block(i, st, s):
    f = open_frame(i, len(st.out), len(st.boxes), st.cur, st.tx, s)
    st.frames.append(f)
    st.boxes.append(None)
    st.kinds.append(True)
    st.cur = child_cur(st.cur, s, f)
    st.tx = s


def open_el(i, st, s):
    if s.display == 3:
        st.skip = 1
    elif s.display in (1, 4) and st.cur.depth < MAXD:
        bound(st)
        open_block(i, st, s)
        mark(i, s, st)
    else:
        st.txs.append(st.tx)
        st.kinds.append(False)
        st.tx = s


def used_h(f, c):
    if c.hset:
        return c.ch
    return hclamp(f.style, f.saved.hset, f.saved.ch, sub(sat(c.y + c.pm), c.cy))


def bottom_of(f, c):
    return sadd(c.cy, used_h(f, c) + f.style.padding_bottom + f.style.border_bottom)


def close_el(st):
    if not st.kinds:
        return
    k = st.kinds.pop()
    if k:
        bound(st)
        if not st.frames:
            return
        f = st.frames.pop()
        c = st.cur
        bot = bottom_of(f, c)
        st.out.append(frag(kind=0, depth=f.saved.depth, src=f.src, x=f.x, y=f.y, w=f.w, h=sub(bot, f.y), cx=c.cx,
                           cy=c.cy, cw=c.cw, mx0=f.mx0, mx1=f.mx1, want=f.want))
        if f.slot < len(st.boxes):
            st.boxes[f.slot] = Rec(x=f.x, y=f.y, w=f.w, h=sub(bot, f.y), bg=f.style.background,
                                   bt=f.style.border_top, br=f.style.border_right, bb=f.style.border_bottom,
                                   bl=f.style.border_left, bc=f.style.border_color)
        st.cur = f.saved.copy(y=bot, pm=sat(mbv(f.style, f.saved.cw)))
        st.tx = f.tx
    elif st.txs:
        st.tx = st.txs.pop()


def layout(items, vw, root):
    st = Rec(out=[], boxes=[], frames=[], txs=[], kinds=[], tx=root, skip=0, line=[], lw=0, sp=0, text=[], ws=0,
             cur=Rec(depth=0, cx=0, cw=vw, cy=0, hset=False, ch=0, y=0, pm=0, style=root))
    for i, it in enumerate(items):
        tag = it[0]
        if tag == 'open':
            if st.skip > 0:
                st.skip = st.skip + 1 if st.skip < TOP else st.skip
            else:
                open_el(i, st, it[1])
        elif tag == 'close':
            if st.skip > 0:
                st.skip -= 1
            else:
                close_el(st)
        elif tag == 'text':
            if st.skip == 0:
                text_run(i, st, it[1])
        else:
            if st.skip == 0:
                image_run(i, st, it[1], it[2], it[3])
    for _ in range(len(st.kinds)):
        close_el(st)
    bound(st)
    return Rec(frags=st.out, boxes=st.boxes, text=st.text, height=sat(st.cur.y + st.cur.pm))


# ---------------------------------------------------------------- Paint
def load_font():
    here = os.path.dirname(os.path.abspath(__file__))
    src = open(os.path.join(here, '..', '..', 'gfx', 'src', 'font.rt')).read()
    body = src[src.index('pub const FONT'):]
    body = body[body.index('= [') + 3:body.index('];')]
    vals = [int(v, 0) for v in re.findall(r'0x[0-9a-fA-F]+|\d+', re.sub(r'//[^\n]*', '', body))]
    assert len(vals) == 1536, len(vals)
    return vals


FONT = load_font()


def clip(x, y, w, h, color, sy, sw, sh):
    if x >= sw or w == 0 or h == 0 or y + h <= sy:
        return None
    x1 = sw if w > sw - x else x + w
    y0 = y - sy if y > sy else 0
    ye = y + h - sy
    y1 = sh if ye > sh else ye
    if y1 <= y0:
        return None
    return (x, y0, x1 - x, y1 - y0, color & 0xFFFFFF)


def font_bit(c, gx, gy):
    g = c - 32 if 32 <= c <= 126 else 95
    return (FONT[g * 16 + gy] >> (7 - gx)) % 2 == 1


def ink(c, gx, gy, bold):
    return font_bit(c, gx, gy) or (bold and gx > 0 and font_bit(c, gx - 1, gy))


def display_list(l, sy, sw, sh):
    out = []

    def push(x, y, w, h, color):
        r = clip(x, y, w, h, color, sy, sw, sh)
        if r is not None:
            out.append(r)

    def glyph(c, x, y, s, bold, color):
        for gy in range(16):
            gx = 0
            while gx < 8:
                if ink(c, gx, gy, bold):
                    e = gx + 1
                    while e < 8 and ink(c, e, gy, bold):
                        e += 1
                    push(x + gx * s, y + gy * s, (e - gx) * s, s, color)
                    gx = e
                else:
                    gx += 1

    for b in l.boxes:
        if b is None:
            b = Rec(x=0, y=0, w=0, h=0, bg=0, bt=0, br=0, bb=0, bl=0, bc=0)
        if b.bg >> 24 != 0:
            push(b.x, b.y, b.w, b.h, b.bg)
        if b.bc >> 24 != 0:
            push(b.x, b.y, b.w, b.bt, b.bc)
            bb = min(b.bb, b.h)
            push(b.x, b.y + b.h - bb, b.w, bb, b.bc)
            push(b.x, b.y, b.bl, b.h, b.bc)
            br = min(b.br, b.w)
            push(b.x + b.w - br, b.y, br, b.h, b.bc)
    for f in l.frags:
        s = min(4, f.scale)
        if f.kind == 2:
            k, p = 0, f.x
            while k < f.len and p < 2**32:
                if f.off < len(l.text) and k < len(l.text) - f.off:
                    glyph(l.text[f.off + k], p, f.y, s, f.bold, f.color)
                k += 1
                p += 8 * s
        elif f.kind == 3:
            push(f.x, f.y, f.w, f.h, 0x606060)
            if f.w > 2 and f.h > 2:
                push(f.x + 1, f.y + 1, f.w - 2, f.h - 2, 0xC8C8C8)
        elif f.kind == 4:
            if f.num == 0:
                push(f.x + 2 * s, f.y + 6 * s, 4 * s, 4 * s, f.color)
            else:
                p = f.x
                if f.num >= 100:
                    glyph(48 + (f.num // 100) % 10, p, f.y, s, f.bold, f.color)
                    p += 8 * s
                if f.num >= 10:
                    glyph(48 + (f.num // 10) % 10, p, f.y, s, f.bold, f.color)
                    p += 8 * s
                glyph(48 + f.num % 10, p, f.y, s, f.bold, f.color)
                p += 8 * s
                glyph(46, p, f.y, s, f.bold, f.color)
    return out


def paint(l, sy, bg, sw, sh):
    pix = [[bg & 0xFFFFFF] * sw for _ in range(sh)]
    for (x, y, w, h, c) in display_list(l, sy, sw, sh):
        for yy in range(y, min(y + h, sh)):
            row = pix[yy]
            for xx in range(x, min(x + w, sw)):
                row[xx] = c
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
    s.padding_top = g.pick(12)
    s.padding_right = g.pick(12)
    s.padding_bottom = g.pick(12)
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
        s.list_number = g.pick(150)
    return s


def random_contents(g, items, depth):
    items.append(('text', words(g)))
    if g.pick(2) == 0:
        items.append(('open', random_style(g, 0)))
        items.append(('text', words(g)))
        items.append(('close',))
        items.append(('text', words(g)))
    if g.pick(3) == 0:
        w = g.pick(120) + 4
        h = g.pick(60) + 4
        items.append(('image', w, h, 1))
    if g.pick(4) == 0:
        none = Style(0)
        none.display = 3
        items.append(('open', none))
        items.append(('text', words(g)))
        items.append(('close',))
    if depth < 3 and g.pick(3) == 0:
        d = 4 if g.pick(3) == 0 else 1
        items.append(('open', random_style(g, d)))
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
        items.append(('open', random_style(g, d)))
        random_contents(g, items, 0)
        items.append(('close',))
        k += 1
    items.append(('close',))
    return items


def render_seed(seed, width=800, height=1000):
    l = layout(random_page(seed), width, Style(1))
    return ppm(paint(l, 0, 0xFFFFFF, width, height)), l
