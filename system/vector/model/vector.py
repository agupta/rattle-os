"""A Python model of vector's specs (specs/*.antt), written from the specs, function for function.

Every number is a Python int (the specs' ℕ); `-` on ℕ is written `sub(a, b)` (truncated at 0).
"""

Z = 4294967296
ZC = 16777216
LIM = 8589934592
FULL = 131072
K = 2147483648
K2 = 4294967296
ZB = Z
LIMB = LIM


def sub(a, b):
    return a - b if a > b else 0


def absdiff(a, b):
    return sub(a, b) + sub(b, a)


# ---------------------------------------------------------------- Raster.antt

def cut_edge(e):
    x0, y0, x1, y1 = e
    return (min(x0, LIM), min(y0, LIM), min(x1, LIM), min(y1, LIM))


def xat(xa, ya, xb, yb, y):
    d = sub(yb, ya)
    if xa <= xb:
        return xa + (sub(xb, xa) * sub(y, ya) * 2 + d) // (2 * d) if d else xa
    return sub(xa, (sub(xa, xb) * sub(y, ya) * 2 + d) // (2 * d) if d else 0)


def order(x0, y0, x1, y1, up):
    if x0 <= x1:
        return (x0, y0, x1, y1, up)
    return (x1, y1, x0, y0, up)


def rp(xa, ya, xb, yb, up, R):
    if ya < 256 * R + 256 and 256 * R < yb:
        ty = max(ya, 256 * R)
        by = min(yb, 256 * R + 256)
        return order(xat(xa, ya, xb, yb, ty), ty, xat(xa, ya, xb, yb, by), by, up)
    return None


def rowpiece(e, R):
    x0, y0, x1, y1 = e
    if y0 < y1:
        return rp(x0, y0, x1, y1, True, R)
    if y1 < y0:
        return rp(x1, y1, x0, y0, False, R)
    return None


def yat(s, x):
    xa, ya, xb, yb, up = s
    d = sub(xb, xa)
    if d == 0:
        q = 0
    if ya <= yb:
        q = (sub(yb, ya) * sub(x, xa) * 2 + d) // (2 * d) if d else 0
        return ya + q
    q = (sub(ya, yb) * sub(x, xa) * 2 + d) // (2 * d) if d else 0
    return sub(ya, q)


def nextx(x):
    return Z if x < Z else 256 * (x // 256) + 256


def XR(w):
    return 256 * (ZC + w)


def mk(x, y, x2, y2, up):
    c = x // 256
    return (c, absdiff(y, y2), sub(x, 256 * c) + sub(x2, 256 * c), up)


def cells(w, s):
    out = []
    x, y = s[0], s[1]
    fuel = w + 2
    while fuel > 0:
        if x < XR(w):
            nx = nextx(x)
            if nx < s[2]:
                ny = yat(s, nx)
                out.append(mk(x, y, nx, ny, s[4]))
                x, y = nx, ny
                fuel -= 1
            else:
                out.append(mk(x, y, s[2], s[3], s[4]))
                fuel = 0
        else:
            fuel = 0
    return out


def cells_of(w, e, R):
    s = rowpiece(cut_edge(e), R)
    return [] if s is None else cells(w, s)


def rowcells(w, es, R):
    out = []
    for e in es:
        out += cells_of(w, e, R)
    return out


def mag(A, c):
    col, dy, fx, up = c
    dy = min(dy, 256)
    fx = min(fx, 512)
    if col < A:
        return 512 * dy
    if col == A:
        return sub(512 * dy, dy * fx)
    return 0


def area(nz, p, n):
    d = absdiff(p, n)
    if nz:
        return min(d, FULL)
    m = d % (2 * FULL)
    return min(m, 2 * FULL - m)


def covq(a):
    return (a * 255 + 65536) // 131072


def cov_cells(nz, cs, A):
    p = sum(mag(A, c) for c in cs if c[3])
    n = sum(mag(A, c) for c in cs if not c[3])
    return covq(area(nz, p, n))


def coverage(w, nz, es, i, j):
    return cov_cells(nz, rowcells(w, es, ZC + j), ZC + i)


# ---------------------------------------------------------------- Fill.antt

def ch(p, k):
    return p // (256 ** k) % 256


def pack(a, r, g, b):
    return a * 16777216 + r * 65536 + g * 256 + b


def over(s, a, d):
    return (s * a + d * sub(255, a) + 127) // 255


def eff(ca, ga, c):
    return min((ca * min(ga, 255) * min(c, 255) + 32512) // 65025, 255)


def shade_solid(color, alpha, c, d):
    return shade(Shade(color=color, alpha=alpha), 0, 0, c, d)


# ---------------------------------------------------------------- Paint.antt

def pm1(s, a):
    return (s * a + 127) // 255


def blend(op, s, a, ta, c, d, da):
    S = pm1(s, a)
    if op == 1:
        v = (pm1(s, ta) * c + d * sub(255, c) + 127) // 255
    elif op == 2:
        v = (d * 255 + S * sub(255, da) + 127) // 255
    elif op == 3:
        v = (S * sub(255, da) + d * sub(255, a) + S * d + 127) // 255
    elif op == 4:
        v = sub(S * 255 + d * 255, S * d) + 127
        v = v // 255
    elif op == 5:
        v = S + d
    else:
        v = over(s, a, d)
    return min(v, 255)


def put(op, s, ga, c, d):
    a = eff(ch(s, 3), ga, c)
    ta = eff(ch(s, 3), ga, 255)
    da = ch(d, 3)
    return pack(*[blend(op, 255 if k == 3 else ch(s, k), a, ta, c, ch(d, k), da) for k in (3, 2, 1, 0)])


def lerp(u, v, w):
    return (u * (65536 - w) + v * w + 32768) // 65536


def mix(a, b, t):
    span = sub(b[0], a[0])
    w = 0 if span == 0 else min(sub(t, a[0]) * 65536 // span, 65536)
    return pack(*[lerp(ch(a[1], k), ch(b[1], k), w) for k in (3, 2, 1, 0)])


def stops_at(ss, t):
    """ss: list of (off, color)."""
    if not ss:
        return 0
    if t <= ss[0][0]:
        return ss[0][1]
    a = ss[0]
    for b in ss[1:]:
        if t <= b[0]:
            return mix(a, b, t)
        a = b
    return a[1]


def centre(i):
    return 256 * (ZC + i) + 128


def lin_t(x0, y0, x1, y1, qx, qy):
    L = absdiff(x1, x0) ** 2 + absdiff(y1, y0) ** 2
    if L == 0:
        return 0
    P = qx * x1 + x0 * x0 + qy * y1 + y0 * y0
    N = qx * x0 + x0 * x1 + qy * y0 + y0 * y1
    return min(sub(P, N) * 65536 // L, 65536)


def isqrt(n):
    r, b = 0, 17179869184
    for _ in range(35):
        if (r + b) * (r + b) <= n:
            r += b
        b //= 2
    return r


def rad_t(x0, y0, r0, r1, qx, qy):
    d = isqrt(absdiff(qx, x0) ** 2 + absdiff(qy, y0) ** 2)
    if r0 < r1:
        return min(sub(d, r0) * 65536 // (r1 - r0), 65536)
    if r1 < r0:
        return min(sub(r0, d) * 65536 // (r0 - r1), 65536)
    return 0 if d < r0 else 65536


def wrap(q, W):
    return (q % W + W - Z % W) % W


def axis(q, n, rep, smooth):
    m = min(n, 65536)
    if m == 0:
        return (0, 0, 0, False)
    W = 256 * m
    if rep:
        u = wrap(q, W)
        if smooth:
            us = (u + W - 128) % W
            return (us // 256, (us // 256 + 1) % m, us % 256, True)
        return (u // 256, u // 256, 0, True)
    ok = Z <= q and sub(q, Z) < W
    if smooth:
        us = sub(sub(q, Z), 128)
        return (min(us // 256, m - 1), min(us // 256 + 1, m - 1), us % 256, ok)
    i = min(sub(q, Z) // 256, m - 1)
    return (i, i, 0, ok)


def bil(c00, c10, c01, c11, fx, fy):
    return min((c00 * (256 - fx) * (256 - fy) + c10 * fx * (256 - fy) + c01 * (256 - fx) * fy + c11 * fx * fy + 32768) // 65536, 255)


def texel(img, w, i, j):
    k = j * w + i
    return img[k] if k < len(img) else 0


def unpm(v, a):
    return 0 if a == 0 else min((v * 255 + a // 2) // a, 255)


def sample(sh, q):
    w = min(sh.iw, 65536)
    ax = axis(q[0], sh.iw, sh.rx, sh.smooth)
    ay = axis(q[1], sh.ih, sh.ry, sh.smooth)
    if not (ax[3] and ay[3]):
        return 0
    def bk(dv):
        g = lambda i, j: texel(sh.img, w, i, j) // dv % 256
        return bil(g(ax[0], ay[0]), g(ax[1], ay[0]), g(ax[0], ay[1]), g(ax[1], ay[1]), ax[2], ay[2])
    a = bk(16777216)
    return pack(a, unpm(bk(65536), a), unpm(bk(256), a), unpm(bk(1), a))


class Shade:
    def __init__(self, kind=0, color=0, alpha=255, op=0, inv=None, x0=0, y0=0, x1=0, y1=0, r0=0, r1=0,
                 stops=(), img=(), iw=0, ih=0, rx=False, ry=False, smooth=False):
        self.kind, self.color, self.alpha, self.op = kind, color, alpha, op
        self.inv = inv if inv is not None else IDENTITY
        self.x0, self.y0, self.x1, self.y1, self.r0, self.r1 = x0, y0, x1, y1, r0, r1
        self.stops, self.img, self.iw, self.ih = list(stops), list(img), iw, ih
        self.rx, self.ry, self.smooth = rx, ry, smooth


def src_at(sh, q):
    if sh.kind == 1:
        return stops_at(sh.stops, lin_t(min(sh.x0, LIM), min(sh.y0, LIM), min(sh.x1, LIM), min(sh.y1, LIM), q[0], q[1]))
    if sh.kind == 2:
        return stops_at(sh.stops, rad_t(min(sh.x0, LIM), min(sh.y0, LIM), min(sh.r0, LIM), min(sh.r1, LIM), q[0], q[1]))
    if sh.kind == 3:
        return sample(sh, q)
    return sh.color


def shade(sh, i, j, c, d):
    if c == 0:
        return d
    q = apply(sh.inv, centre(i), centre(j))
    return put(sh.op, src_at(sh, q), min(sh.alpha, 255), min(c, 255), d)


def clipc(m, w, i, j, c):
    if len(m) == 0:
        return c
    k = j * w + i
    v = m[k] if k < len(m) else 0
    return (c * v + 127) // 255


class Pixmap:
    def __init__(self, w, h):
        self.w = min(w, 16384)
        self.h = min(h, 16384)
        self.px = [0] * (self.w * self.h)


def fill(pm, es, nz, clip, mask, shade):
    """specs.fill_px: shade(i, j, c, d) gives the new pixel."""
    cx, cy, cw, chh = clip
    x1 = min(cx + cw, pm.w)
    y1 = min(cy + chh, pm.h)
    for row in range(cy, y1):
        cs = rowcells(pm.w, es, ZC + row)
        for col in range(cx, x1):
            c = clipc(mask, pm.w, col, row, cov_cells(nz, cs, ZC + col))
            i = row * pm.w + col
            pm.px[i] = shade(col, row, c, pm.px[i])


# ---------------------------------------------------------------- Geom.antt

def cc(v):
    return min(v, LIMB)


def ck(v):
    return min(v, K2)


def cadd(u, v):
    return min(sub(cc(u) + cc(v), ZB), LIMB)


def lin(a, c, e, x, y):
    a, c, e, x, y = ck(a), ck(c), cc(e), cc(x), cc(y)
    p = a * x + K * ZB + c * y + K * ZB + e * 65536 + 32768
    n = a * ZB + K * x + c * ZB + K * y
    return min(sub(p, n) // 65536, LIMB)


def apply(m, x, y):
    a, b, c, d, e, f = m
    return (lin(a, c, e, x, y), lin(b, d, f, x, y))


def ent(p, q, r, s):
    p, q, r, s = ck(p), ck(q), ck(r), ck(s)
    return min(sub(p * q + r * s + 2 * K * K + K * 65536 + 32768, (p + q + r + s) * K) // 65536, K2)


def compose(m, t):
    a, b, c, d, e, f = m
    ta, tb, tc, td, te, tf = t
    return (ent(a, ta, c, tb), ent(b, ta, d, tb), ent(a, tc, c, td), ent(b, tc, d, td),
            lin(a, c, e, te, tf), lin(b, d, f, te, tf))


IDENTITY = (K + 65536, K, K, K + 65536, ZB, ZB)


def translation(x, y):
    return (K + 65536, K, K, K + 65536, cc(x), cc(y))


def scaling(sx, sy):
    return (ck(sx), K, K, ck(sy), ZB, ZB)


def rotation(cs):
    c, s = cs
    return (c, s, K2 - ck(s), c, ZB, ZB)


P32 = 26986075409
PIH = 6746518852
S32 = 4294967296


def tstep(t, x2, k):
    return t * x2 // S32 // k


def sinx(x):
    x2 = x * x // S32
    a3 = tstep(x, x2, 6)
    a5 = tstep(a3, x2, 20)
    a7 = tstep(a5, x2, 42)
    a9 = tstep(a7, x2, 72)
    a11 = tstep(a9, x2, 110)
    return sub(x + a5 + a9, a3 + a7 + a11)


def cosx(x):
    x2 = x * x // S32
    b2 = x2 // 2
    b4 = tstep(b2, x2, 12)
    b6 = tstep(b4, x2, 30)
    b8 = tstep(b6, x2, 56)
    b10 = tstep(b8, x2, 90)
    b12 = tstep(b10, x2, 132)
    return sub(S32 + b4 + b8 + b12, b2 + b6 + b10)


def to16(v):
    return min((v + 32768) // 65536, 65536)


def sgn(neg, v):
    return K - v if neg else K + v


def cossin(a):
    a2 = ck(a)
    r = (absdiff(a2, K) * 65536) % P32
    q = min(r // PIH, 3)
    x = sub(r, q * PIH)
    even = q in (0, 2)
    cm = cosx(x) if even else sinx(x)
    sm = sinx(x) if even else cosx(x)
    cneg = q in (1, 2)
    low = q in (2, 3)
    sneg = (not low) if a2 < K else low
    return (sgn(cneg, to16(cm)), sgn(sneg, to16(sm)))


# ---------------------------------------------------------------- Path.antt

class Path:
    def __init__(self):
        self.pts = []          # (x, y, kind)
        self.cur = (ZB, ZB)
        self.start = (ZB, ZB)
        self.has = False

    def dmove(self, d):
        self.pts.append((d[0], d[1], 0))
        self.cur = d
        self.start = d
        self.has = True

    def dline(self, d):
        if self.has:
            self.pts.append((d[0], d[1], 1))
            self.cur = d
        else:
            self.dmove(d)

    def dclose(self):
        if self.has:
            self.pts.append((0, 0, 2))
            self.cur = self.start

    def ensure(self, d):
        if not self.has:
            self.dmove(d)

    def qto(self, c, b):
        self.pts += quad_pts(self.cur, c, b)
        self.cur = b
        self.has = True

    def cto(self, b, c, d):
        self.pts += cubic_pts(self.cur, b, c, d)
        self.cur = d
        self.has = True

    def move_to(self, m, x, y):
        self.dmove(apply(m, x, y))

    def line_to(self, m, x, y):
        self.dline(apply(m, x, y))

    def quad_to(self, m, cx, cy, x, y):
        c = apply(m, cx, cy)
        self.ensure(c)
        self.qto(c, apply(m, x, y))

    def cubic_to(self, m, bx, by, cx, cy, x, y):
        b = apply(m, bx, by)
        self.ensure(b)
        self.cto(b, apply(m, cx, cy), apply(m, x, y))

    def close(self):
        self.dclose()

    def rect(self, m, x, y, w, h):
        x1 = cadd(x, w)
        y1 = cadd(y, h)
        self.dmove(apply(m, x, y))
        self.dline(apply(m, x1, y))
        self.dline(apply(m, x1, y1))
        self.dline(apply(m, x, y1))
        self.dclose()
        self.dmove(apply(m, x, y))

    def piece(self, L, cw, h, ta, tb):
        pa = upt(ta)
        pb = upt(tb)
        hsa, hca, hsb, hcb = hoff(h, ta[1]), hoff(h, ta[0]), hoff(h, tb[1]), hoff(h, tb[0])
        b = apply(L, cadd(pa[0], negz(hsa) if cw else hsa), cadd(pa[1], hca if cw else negz(hca)))
        c = apply(L, cadd(pb[0], hsb if cw else negz(hsb)), cadd(pb[1], negz(hcb) if cw else hcb))
        self.cto(b, c, apply(L, pb[0], pb[1]))

    def arcs(self, L, a0, cw, phi, sw, h, n):
        for k in range(n):
            e = sw if k + 1 == n else (k + 1) * phi
            self.piece(L, cw, h, cossin(ang(a0, cw, k * phi)), cossin(ang(a0, cw, e)))

    def ellipse_with(self, L, a0, sw, cw):
        n = npieces(sw)
        phi = sw // n
        s = upt(cossin(a0))
        self.dline(apply(L, s[0], s[1]))
        self.arcs(L, a0, cw, phi, sw, handle(phi), n)

    def ellipse(self, m, cx, cy, rx, ry, rot, a0, a1, ccw):
        L = emat(m, cx, cy, rx, ry, rot)
        self.ellipse_with(L, a0, sweep(a0, a1, ccw), not ccw)

    def arc(self, m, cx, cy, r, a0, a1, ccw):
        self.ellipse(m, cx, cy, r, r, K, a0, a1, ccw)

    def round_rect(self, m, x, y, w, h, r):
        xa, xb, ya, yb = cc(x), cadd(x, w), cc(y), cadd(y, h)
        x0, x1, y0, y1 = min(xa, xb), max(xa, xb), min(ya, yb), max(ya, yb)
        rq = min(min(min(r, 4294967296), (x1 - x0) // 2), (y1 - y0) // 2)
        k = (rq * 36195 + 32768) // 65536
        A = lambda px, py: apply(m, px, py)
        self.dmove(A(x0 + rq, y0))
        self.dline(A(x1 - rq, y0))
        self.cto(A(x1 - rq + k, y0), A(x1, sub(y0 + rq, k)), A(x1, y0 + rq))
        self.dline(A(x1, y1 - rq))
        self.cto(A(x1, y1 - rq + k), A(x1 - rq + k, y1), A(x1 - rq, y1))
        self.dline(A(x0 + rq, y1))
        self.cto(A(sub(x0 + rq, k), y1), A(x0, y1 - rq + k), A(x0, y1 - rq))
        self.dline(A(x0, y0 + rq))
        self.cto(A(x0, sub(y0 + rq, k)), A(sub(x0 + rq, k), y0), A(x0 + rq, y0))
        self.dclose()
        self.dmove(A(x, y))


def nseg(D):
    n, f = 1, 1023
    while f > 0 and D > 128 * n * n:
        n += 1
        f -= 1
    return n


def sd(a, c, b):
    return absdiff(cc(a) + cc(b), 2 * cc(c))


def qv(a, c, b, n, k):
    return min(((n - k) * (n - k) * a + 2 * k * (n - k) * c + k * k * b + n * n // 2) // (n * n), LIMB)


def cv(a, b, c, d, n, k):
    m = n - k
    return min((m * m * m * a + 3 * k * m * m * b + 3 * k * k * m * c + k * k * k * d + n * n * n // 2) // (n * n * n), LIMB)


def quad_pts(a, c, b):
    n = nseg(max(sd(a[0], c[0], b[0]), sd(a[1], c[1], b[1])))
    return [(qv(a[0], c[0], b[0], n, k), qv(a[1], c[1], b[1], n, k), 1) for k in range(1, n + 1)]


def cubic_pts(a, b, c, d):
    dd = max(max(sd(a[0], b[0], c[0]), sd(b[0], c[0], d[0])), max(sd(a[1], b[1], c[1]), sd(b[1], c[1], d[1])))
    n = nseg(3 * dd)
    return [(cv(a[0], b[0], c[0], d[0], n, k), cv(a[1], b[1], c[1], d[1], n, k), 1) for k in range(1, n + 1)]


TP = 411775
QT = 102944


def sweep_of(hi, lo):
    h, l = ck(hi), ck(lo)
    up, dn = sub(h, l), sub(l, h)
    if TP <= up:
        return TP
    return (up + (TP - dn % TP)) % TP


def sweep(a0, a1, ccw):
    return sweep_of(a0, a1) if ccw else sweep_of(a1, a0)


def npieces(sw):
    return min(4, max(1, (sw + QT - 1) // QT))


def handle(phi):
    t = cossin(K + phi // 4)
    s = sub(t[1], K)
    c = sub(t[0], K)
    return 0 if c == 0 else (8 * s * 65536 + 3 * c) // (6 * c)


def upt(t):
    return (ck(t[0]) + (ZB - K), ck(t[1]) + (ZB - K))


def hoff(h, v):
    h = ck(h)
    return sub(h * ck(v) + ZB * 65536 + 32768, h * K) // 65536


def negz(o):
    return sub(2 * ZB, o)


def ang(a0, cw, d):
    return min(ck(a0) + d, K2) if cw else sub(ck(a0), d)


def emat(m, cx, cy, rx, ry, rot):
    return compose(compose(compose(m, translation(cx, cy)), rotation(cossin(rot))), scaling(K + min(rx, K), K + min(ry, K)))


def fill_edges(qs):
    out = []
    s = c = (ZB, ZB)
    h = False
    for (x, y, kind) in qs:
        p = (x, y)
        if kind == 0:
            if h:
                out.append((c[0], c[1], s[0], s[1]))
            s = c = p
            h = True
        elif kind == 1:
            if h:
                out.append((c[0], c[1], p[0], p[1]))
                c = p
            else:
                s = c = p
                h = True
        else:
            if h:
                out.append((c[0], c[1], s[0], s[1]))
                c = s
    if h:
        out.append((c[0], c[1], s[0], s[1]))
    return out
