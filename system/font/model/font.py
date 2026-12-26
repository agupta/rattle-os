"""A Python model of font's specs (specs/*.antt), written from the specs, not from a font library.

Every function here has the name of the spec function it models, and computes the same natural
numbers: subtraction stops at 0 (`sub`), division rounds down, a read past the end gives 0.
"""

MASK32 = 4294967296


def sub(a, b):
    return a - b if a > b else 0


# ---- Bytes.antt ---------------------------------------------------------------------------------

def u8at(b, i):
    return b[i] if i < len(b) else 0


def u16at(b, i):
    return u8at(b, i) * 256 + u8at(b, i + 1)


def u32at(b, i):
    return u16at(b, i) * 65536 + u16at(b, i + 2)


def neg16(v):
    return v >= 32768


def mag16(v):
    return 65536 - v if v >= 32768 else v


def plus16(v):
    return 0 if v >= 32768 else v


def minus16(v):
    return 65536 - v if v >= 32768 else 0


# ---- Sfnt.antt ----------------------------------------------------------------------------------

HEAD, MAXP, HHEA, HMTX = 1751474532, 1835104368, 1751672161, 1752003704
CMAP, LOCA, GLYF, KERN = 1668112752, 1819239265, 1735162214, 1801810542


def rec_at(i):
    return 12 + 16 * i


def csum(b, off, ln, hd):
    def tb(k):
        return u8at(b, off + k) if k < ln else 0
    acc = 0
    for j in range((ln + 3) // 4):
        w = 0 if (hd and j == 2) else ((tb(4 * j) * 256 + tb(4 * j + 1)) * 256 + tb(4 * j + 2)) * 256 + tb(4 * j + 3)
        acc = (acc + w) % MASK32
    return acc


def rec_ok(b, i):
    off, ln = u32at(b, rec_at(i) + 8), u32at(b, rec_at(i) + 12)
    return off + ln <= len(b) and csum(b, off, ln, u32at(b, rec_at(i)) == HEAD) == u32at(b, rec_at(i) + 4)


def dir_ok(b):
    n = u16at(b, 4)
    return (len(b) >= 12 and u32at(b, 0) in (65536, 1953658213) and rec_at(n) <= len(b)
            and all(rec_ok(b, i) for i in range(n)))


def find(b, tag):
    for i in range(u16at(b, 4)):
        if u32at(b, rec_at(i)) == tag:
            return (u32at(b, rec_at(i) + 8), u32at(b, rec_at(i) + 12))
    return None


# ---- Tables.antt --------------------------------------------------------------------------------

def head_ok(b, h):
    off, ln = h
    return (ln >= 54 and u32at(b, off + 12) == 1594834165 and 16 <= u16at(b, off + 18) <= 16384
            and u16at(b, off + 50) <= 1)


def fmt12_ok(b, c, clen, s):
    return s + 16 <= c + clen and 16 + 12 * u32at(b, s + 12) <= u32at(b, s + 4) and s + u32at(b, s + 4) <= c + clen


def fmt4_ok(b, c, clen, s):
    x2 = u16at(b, s + 6)
    return (s + 14 <= c + clen and x2 % 2 == 0 and x2 >= 2 and 16 + 4 * x2 <= u16at(b, s + 2)
            and s + u16at(b, s + 2) <= c + clen)


def want(b, c, clen, w, i):
    p, e, s = u16at(b, c + 4 + 8 * i), u16at(b, c + 6 + 8 * i), c + u32at(b, c + 8 + 8 * i)
    if w:
        return ((p == 3 and e == 10) or (p == 0 and e in (4, 6))) and u16at(b, s) == 12 and fmt12_ok(b, c, clen, s)
    return ((p == 3 and e == 1) or (p == 0 and e <= 3)) and u16at(b, s) == 4 and fmt4_ok(b, c, clen, s)


def pick(b, c):
    off, ln = c
    for w in (True, False):
        for i in range(u16at(b, off + 2)):
            if want(b, off, ln, w, i):
                return off + u32at(b, off + 8 + 8 * i)
    return None


def kern_count(b, k):
    if k is None:
        return 0
    off, ln = k
    if (ln >= 18 and u16at(b, off) == 0 and u16at(b, off + 2) >= 1 and u16at(b, off + 8) == 1
            and 18 + 6 * u16at(b, off + 10) <= ln):
        return u16at(b, off + 10)
    return 0


class Face:
    pass


def parse(b):
    if not dir_ok(b):
        return None
    t = {}
    for name, tag in (('head', HEAD), ('maxp', MAXP), ('hhea', HHEA), ('hmtx', HMTX), ('loca', LOCA),
                      ('glyf', GLYF), ('cmap', CMAP)):
        t[name] = find(b, tag)
        if t[name] is None:
            return None
    h, m, hh, hm, lo, gl, c = (t[k] for k in ('head', 'maxp', 'hhea', 'hmtx', 'loca', 'glyf', 'cmap'))
    ng = u16at(b, m[0] + 4)
    nhm = u16at(b, hh[0] + 34)
    long = u16at(b, h[0] + 50) == 1
    if not (head_ok(b, h) and m[1] >= 6 and ng >= 1 and hh[1] >= 36 and 1 <= nhm <= ng
            and 4 * nhm + 2 * sub(ng, nhm) <= hm[1] and (ng + 1) * (4 if long else 2) <= lo[1]
            and c[1] >= 4 and 4 + 8 * u16at(b, c[0] + 2) <= c[1]):
        return None
    s = pick(b, c)
    if s is None:
        return None
    k = find(b, KERN)
    f = Face()
    f.bytes = b
    f.upem = u16at(b, h[0] + 18)
    f.ng = ng
    f.long_loca = long
    f.loca, f.glyf, f.glyf_len, f.hmtx, f.nhm, f.csub = lo[0], gl[0], gl[1], hm[0], nhm, s
    f.asc, f.desc, f.gap = u16at(b, hh[0] + 4), u16at(b, hh[0] + 6), u16at(b, hh[0] + 8)
    f.kern = 0 if k is None else k[0] + 18
    f.kern_n = kern_count(b, k)
    return f


# ---- Cmap.antt ----------------------------------------------------------------------------------

def cmap4(b, s, c):
    if c > 65535:
        return 0
    x2 = u16at(b, s + 6)
    for i in range(x2 // 2):
        if c <= u16at(b, s + 14 + 2 * i):
            start = u16at(b, s + 16 + x2 + 2 * i)
            delta = u16at(b, s + 16 + 2 * x2 + 2 * i)
            ro_at = s + 16 + 3 * x2 + 2 * i
            if start > c:
                return 0
            if u16at(b, ro_at) == 0:
                return (c + delta) % 65536
            a = ro_at + u16at(b, ro_at) + 2 * sub(c, start)
            if a + 2 <= s + u16at(b, s + 2):
                g = u16at(b, a)
                return 0 if g == 0 else (g + delta) % 65536
            return 0
    return 0


def cmap12(b, s, c):
    for i in range(u32at(b, s + 12)):
        lo = u32at(b, s + 16 + 12 * i)
        if lo <= c <= u32at(b, s + 20 + 12 * i):
            return u32at(b, s + 24 + 12 * i) + (c - lo)
    return 0


def glyph_id(f, c):
    g = cmap12(f.bytes, f.csub, c) if u16at(f.bytes, f.csub) == 12 else cmap4(f.bytes, f.csub, c)
    return g if g < f.ng else 0


# ---- Metrics.antt -------------------------------------------------------------------------------

MAX_PX = 2048


def size(px):
    return min(px, MAX_PX)


def fu64(f, v, px):
    return (v * size(px) * 64 + f.upem // 2) // f.upem


def advance64(f, g, px):
    return fu64(f, u16at(f.bytes, f.hmtx + 4 * min(g, f.nhm - 1)), px)


def ascent(f, px):
    return (plus16(f.asc) * size(px) + f.upem - 1) // f.upem


def descent(f, px):
    return (minus16(f.desc) * size(px) + f.upem - 1) // f.upem


def line_gap(f, px):
    return (plus16(f.gap) * size(px) + f.upem // 2) // f.upem


def kern_raw(f, l, r):
    for i in range(f.kern_n):
        p = f.kern + 6 * i
        if u16at(f.bytes, p) == l and u16at(f.bytes, p + 2) == r:
            return u16at(f.bytes, p + 4)
    return 0


# ---- Glyf.antt: glyph outlines in font units --------------------------------------------------
# A point is (x, y, f, end): x, y biased by FB (font unit v is stored as FB + v, kept in [0, MAXC]),
# f the point's flag byte (bit 0: on the curve), end: the last point of its contour.

FB = 1048576
MAXC = 2097152
MAXDEPTH = 8
BUDGET = 131072
MAXCOMP = 256


def bit(v, k):
    return (v >> k) & 1 == 1


def addc(x, d):
    return min(x + d, MAXC)


def loca_at(f, g):
    return u32at(f.bytes, f.loca + 4 * g) if f.long_loca else 2 * u16at(f.bytes, f.loca + 2 * g)


def glyph_range(f, g):
    """(gs, ge) of a glyph that has one: g < ng, loca offsets increasing by at least the 10-byte
    header, ending inside glyf. None otherwise."""
    a, e = loca_at(f, g), loca_at(f, g + 1)
    if g < f.ng and a + 10 <= e and e <= f.glyf_len:
        return (f.glyf + a, f.glyf + e)
    return None


def dx(b, pos, x, fl):
    if bit(fl, 1):
        d = u8at(b, pos)
        return (addc(x, d) if bit(fl, 4) else sub(x, d)), pos + 1
    if bit(fl, 4):
        return x, pos
    v = u16at(b, pos)
    return (sub(x, 65536 - v) if v >= 32768 else addc(x, v)), pos + 2


def dy(b, pos, y, fl):
    if bit(fl, 2):
        d = u8at(b, pos)
        return (addc(y, d) if bit(fl, 5) else sub(y, d)), pos + 1
    if bit(fl, 5):
        return y, pos
    v = u16at(b, pos)
    return (sub(y, 65536 - v) if v >= 32768 else addc(y, v)), pos + 2


def simple(f, gs, ge, nc, bud):
    b = f.bytes
    endpt = lambda k: u16at(b, gs + 10 + 2 * k)
    ends_ok = all(endpt(k) < endpt(k + 1) for k in range(sub(nc, 1)))
    n = 0 if nc == 0 else endpt(nc - 1) + 1
    if 1 + n > bud:
        return [], 0
    pos = gs + 12 + 2 * nc + u16at(b, gs + 10 + 2 * nc)
    fl, rep, k = 0, 0, 0
    pts = []
    for i in range(n):
        if rep > 0:
            rep -= 1
        else:
            fl = u8at(b, pos)
            if bit(fl, 3):
                rep = u8at(b, pos + 1)
                pos += 2
            else:
                rep = 0
                pos += 1
        end = i == endpt(k)
        pts.append([0, 0, fl, end])
        if end:
            k += 1
    x = FB
    for p in pts:
        x, pos = dx(b, pos, x, p[2])
        p[0] = x
    y = FB
    for p in pts:
        y, pos = dy(b, pos, y, p[2])
        p[1] = y
    if ends_ok and pos <= ge:
        return [tuple(p) for p in pts], bud - (1 + n)
    return [], bud - (1 + n)


def s8(v):
    return (True, 256 - v) if v >= 128 else (False, v)


def s16(v):
    return (True, 65536 - v) if v >= 32768 else (False, v)


def shift(pts, ox, oy):
    def mv(x, o):
        return sub(x, o[1]) if o[0] else addc(x, o[1])
    return [(mv(x, ox), mv(y, oy), fl, e) for (x, y, fl, e) in pts]


def gp(f, g, d, bud):
    if d == 0:
        return [], bud
    if bud == 0:
        return [], 0
    r = glyph_range(f, g)
    if r is None:
        return [], bud - 1
    gs, ge = r
    b = f.bytes
    nc = u16at(b, gs)
    if not neg16(nc):
        return simple(f, gs, ge, nc, bud)
    bud -= 1
    pos = gs + 10
    acc = []
    for _ in range(MAXCOMP):
        fl = u16at(b, pos)
        cg = u16at(b, pos + 2)
        words = bit(fl, 0)
        if words:
            a1, a2 = s16(u16at(b, pos + 4)), s16(u16at(b, pos + 6))
        else:
            a1, a2 = s8(u8at(b, pos + 4)), s8(u8at(b, pos + 5))
        nxt = pos + (8 if words else 6) + (2 if bit(fl, 3) else 4 if bit(fl, 6) else 8 if bit(fl, 7) else 0)
        if nxt > ge:
            break
        if not bit(fl, 1):
            a1, a2 = (False, 0), (False, 0)
        pts, bud = gp(f, cg, d - 1, bud)
        acc = acc + shift(pts, a1, a2)
        if not bit(fl, 5):
            break
        pos = nxt
    return acc, bud


def outline(f, g):
    return gp(f, g, MAXDEPTH, BUDGET)[0]


# ---- Outline.antt: scaling, contours, flattening ------------------------------------------------
# Scaled coordinates are in 26.6 fixed point (1/64 pixel), biased by zero64 f px.

def kb(f):
    return (FB // f.upem + 1) * f.upem


def zero64(f, px):
    return (FB // f.upem + 1) * size(px) * 64


def scale(f, px, u):
    return ((min(u, MAXC) + kb(f) - FB) * size(px) * 64 + f.upem // 2) // f.upem


def scaled(f, px, pts):
    return [(scale(f, px, x), scale(f, px, y), fl, e) for (x, y, fl, e) in pts]


def split(pts):
    out, cur = [], []
    for p in pts:
        cur.append(p)
        if p[3]:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def on(p):
    return p[2] % 2 == 1


def mid(a, c):
    return ((a[0] + c[0]) // 2, (a[1] + c[1]) // 2, 1, False)


MAXSEG = 64
TOP = 281474976710656


def absdiff(a, b):
    return sub(a, b) + sub(b, a)


def nseg(a, c, b):
    dd = max(absdiff(a[0] + b[0], 2 * c[0]), absdiff(a[1] + b[1], 2 * c[1]))
    n = 1
    while n < MAXSEG and dd > 32 * n * n:
        n += 1
    return n


def bz(p0, p1, p2, n, i):
    return min(((n - i) * (n - i) * p0 + 2 * i * (n - i) * p1 + i * i * p2 + n * n // 2) // (n * n), TOP)


def quad(a, c, b):
    n = nseg(a, c, b)
    pts = [(bz(a[0], c[0], b[0], n, i), bz(a[1], c[1], b[1], n, i)) for i in range(n + 1)]
    return [(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(n)]


def line(a, b):
    return [(a[0], a[1], b[0], b[1])]


def walk(cur, ctrl, seq):
    out = []
    for q in seq:
        if ctrl is None:
            if on(q):
                out += line(cur, q)
                cur = q
            else:
                ctrl = q
        else:
            if on(q):
                out += quad(cur, ctrl, q)
                cur, ctrl = q, None
            else:
                m = mid(ctrl, q)
                out += quad(cur, ctrl, m)
                cur, ctrl = m, q
    return out


def contour_edges(c):
    if not c:
        return []
    first, last = c[0], c[-1]
    if on(first):
        start, seq = first, c[1:]
    elif on(last):
        start, seq = last, c[:-1]
    else:
        start, seq = mid(first, last), c
    return walk(start, None, seq + [start])


def edges(f, g, px):
    out = []
    for c in split(scaled(f, px, outline(f, g))):
        out += contour_edges(c)
    return out


# ---- Raster.antt --------------------------------------------------------------------------------

MAXSIDE = 4096
MAXEDGES = 1048576


def bbox(es):
    xs = [e[0] for e in es] + [e[2] for e in es]
    ys = [e[1] for e in es] + [e[3] for e in es]
    return min(xs), min(ys), max(xs), max(ys)


def xing(e, sy):
    x0, y0, x1, y1 = e
    if y0 <= sy < y1:
        up, xa, ya, xb, yb = 1, x0, y0, x1, y1
    elif y1 <= sy < y0:
        up, xa, ya, xb, yb = 0, x1, y1, x0, y0
    else:
        return None
    if xa <= xb:
        cx = xa + (xb - xa) * (sy - ya) // (yb - ya)
    else:
        cx = xa - (xa - xb) * (sy - ya) // (yb - ya)
    return cx * 2 + up


def xings(es, sy):
    return [v for v in (xing(e, sy) for e in es) if v is not None]


def hit(l, sx):
    ups = sum(1 for v in l if v // 2 > sx and v % 2 == 1)
    downs = sum(1 for v in l if v // 2 > sx and v % 2 == 0)
    return 1 if ups != downs else 0


def c8(l, px):
    return sum(hit(l, 64 * px + 8 * j + 4) for j in range(8))


def cov(c):
    return (min(c, 64) * 255 + 32) // 64


def raster_edges(es):
    """(left, top, w, h, alpha) in biased whole pixels, or None if too large."""
    if not es:
        return (0, 0, 0, 0, [])
    if len(es) > MAXEDGES:
        return None
    xmin, ymin, xmax, ymax = bbox(es)
    left, right = xmin // 64, (xmax + 63) // 64
    bot, top = ymin // 64, (ymax + 63) // 64
    w, h = right - left, top - bot
    if not (xmin <= xmax and ymin <= ymax and xmax <= TOP and ymax <= TOP and w <= MAXSIDE and h <= MAXSIDE):
        return None
    alpha = []
    for y in range(h):
        ty = 64 * (top - y)
        cs = [0] * w
        for i in range(8):
            l = xings(es, sub(ty, 8 * i + 4))
            cs = [min(c + c8(l, left + x), 64) for x, c in enumerate(cs)]
        alpha += [cov(c) for c in cs]
    return (left, top, w, h, alpha)


def zero_px(f, px):
    return (FB // f.upem + 1) * size(px)


def glyph_bitmap(f, g, px):
    """raster_edges of the glyph's edges: (x0, y0, w, h, alpha), x0 and y0 biased by zero_px."""
    return raster_edges(edges(f, g, px))


def raster(f, g, px):
    """The glyph's bitmap: (left, top, w, h, alpha) with left and top in pixels from the pen
    position (top: rows above the baseline), or None if larger than MAXSIDE."""
    r = glyph_bitmap(f, g, px)
    if r is None:
        return None
    left, top, w, h, alpha = r
    z = zero_px(f, px)
    return (left - z, top - z, w, h, alpha)


# ---- Text.antt ----------------------------------------------------------------------------------

def kern_mag(f, l, r, px):
    return fu64(f, mag16(kern_raw(f, l, r)), px)


def kern_neg(f, l, r):
    return neg16(kern_raw(f, l, r))


def kerning(f, l, r, px):
    m = kern_mag(f, l, r, px)
    return -m if kern_neg(f, l, r) else m


def utf8_decode(text):
    """gfx's utf8_decode: each maximal subpart of an ill-formed sequence is one U+FFFD, which is
    what Python's 'replace' error handler does too."""
    return [ord(c) for c in bytes(text).decode('utf-8', errors='replace')]


def measure64(f, text, px):
    cps = utf8_decode(text)
    a = p = n = 0
    prev = None
    for c in cps:
        g = glyph_id(f, c)
        a += advance64(f, g, px)
        if prev is not None:
            if kern_neg(f, prev, g):
                n += kern_mag(f, prev, g, px)
            else:
                p += kern_mag(f, prev, g, px)
        prev = g
    return sub(a + p, n)


def measure(f, text, px):
    return min((measure64(f, text, px) + 32) // 64, 4294967295)


# ---- Style.antt ---------------------------------------------------------------------------------

def shear(z, x, y):
    return min(sub(x + y * 13 // 64, z * 13 // 64), TOP)


def slants(z, es):
    return [(shear(z, x0, y0), y0, shear(z, x1, y1), y1) for x0, y0, x1, y1 in es]


def smear_row(row):
    out, p = [], 0
    for a in row:
        out.append(max(a, p))
        p = a
    return out + [p]


def smear1(b):
    x0, y0, w, h, alpha = b
    out, rest = [], alpha
    for _ in range(h):
        out += smear_row(rest[:w])
        rest = rest[w:]
    return (x0, y0, w + 1, h, out)


def bold_k(px):
    return max(1, (size(px) + 16) // 32)


def styled_bitmap(f, g, px, bold, obl):
    es = edges(f, g, px)
    if obl:
        es = slants(zero64(f, px), es)
    b = raster_edges(es)
    if b is None:
        return None
    if bold:
        for _ in range(bold_k(px)):
            b = smear1(b)
    return b


def styled_advance64(f, g, px, bold):
    return advance64(f, g, px) + (64 * bold_k(px) if bold else 0)


# ---- Names.antt ---------------------------------------------------------------------------------

NAME = 1851878757


def family(f):
    b = f.bytes
    t = find(b, NAME)
    if t is None:
        return b''
    t = t[0] if isinstance(t, tuple) else t
    n = u16at(b, t + 2)
    st = t + u16at(b, t + 4)
    for i in range(n):
        r = t + 6 + 12 * i
        win = u16at(b, r) == 3 and u16at(b, r + 2) == 1
        mac = u16at(b, r) == 1 and u16at(b, r + 2) == 0
        if u16at(b, r + 6) == 1 and (win or mac):
            p = st + u16at(b, r + 10)
            ln = u16at(b, r + 8)
            if win:
                us = [u16at(b, p + 2 * k) for k in range(ln // 2)]
                cs = [u if u < 55296 or u >= 57344 else 65533 for u in us]
            else:
                cs = [u8at(b, p + k) for k in range(ln)]
            return ''.join(chr(c) for c in cs).encode('utf-8', errors='surrogatepass')
    return b''
