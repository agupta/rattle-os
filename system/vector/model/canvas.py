"""A Python model of src/canvas.rt (the canvas state glue), on top of vector.py."""
import copy
import vector as V

K, Z, LIM = V.K, V.Z, V.LIM


def bz(v):
    return min(max(v + Z, 0), LIM)


def bk(v):
    return min(max(v + K, 0), 2 * K)


def off(v, base):
    return (v < base, abs(v - base))


def smul(a, ab, b, bb):
    x, y = off(a, ab), off(b, bb)
    return (x[0] != y[0], min(x[1], LIM) * min(y[1], LIM))


def ssub(p, q):
    if p[0] == q[0]:
        return (p[0], p[1] - q[1]) if p[1] >= q[1] else (not p[0], q[1] - p[1])
    return (p[0], p[1] + q[1])


def rebias(n, d, base, top):
    q = (n[1] * 2 + d[1]) // (d[1] * 2)
    if n[0] != d[0]:
        return 0 if q >= base else base - q
    return top if q >= top else min(base + q, top)


def invert(m):
    a, b, c, d = [min(v, Z) for v in m[:4]]
    e, f = min(m[4], LIM), min(m[5], LIM)
    det = ssub(smul(a, K, d, K), smul(b, K, c, K))
    if det[1] == 0:
        return None
    sa, sb, sc, sd = off(d, K), off(b, K), off(c, K), off(a, K)
    na = rebias((sa[0], sa[1] * 2 ** 32), det, K, Z)
    nb = rebias((not sb[0], sb[1] * 2 ** 32), det, K, Z)
    nc = rebias((not sc[0], sc[1] * 2 ** 32), det, K, Z)
    nd = rebias((sd[0], sd[1] * 2 ** 32), det, K, Z)
    ne = ssub(smul(c, K, f, Z), smul(d, K, e, Z))
    nf = ssub(smul(b, K, e, Z), smul(a, K, f, Z))
    return (na, nb, nc, nd, rebias((ne[0], ne[1] * 65536), det, Z, LIM), rebias((nf[0], nf[1] * 65536), det, Z, LIM))


class Style:
    def __init__(self, kind=0, color=0):
        self.kind, self.color = kind, color
        self.x0 = self.y0 = self.x1 = self.y1 = self.r0 = self.r1 = 0
        self.stops, self.img, self.iw, self.ih, self.rx, self.ry = [], [], 0, 0, False, False

    def add_stop(self, o, color):
        o = min(o, 65536)
        out, placed = [], False
        for s in self.stops:
            if not placed and o < s[0]:
                out.append((o, color))
                placed = True
            out.append(s)
        if not placed:
            out.append((o, color))
        self.stops = out


def linear(x0, y0, x1, y1):
    s = Style(1)
    s.x0, s.y0, s.x1, s.y1 = bz(x0), bz(y0), bz(x1), bz(y1)
    return s


def radial(x, y, r0, r1):
    s = Style(2)
    s.x0, s.y0, s.r0, s.r1 = bz(x), bz(y), r0, r1
    return s


def pattern(img, rx, ry):
    s = Style(3)
    s.img, s.iw, s.ih, s.rx, s.ry = list(img.px), img.w, img.h, rx, ry
    return s


IDENTITY = V.IDENTITY


class State:
    def __init__(self):
        self.m = IDENTITY
        self.fill = Style(0, 0xff000000)
        self.stroke = Style(0, 0xff000000)
        self.alpha, self.op, self.smooth = 255, 0, True
        self.width, self.cap, self.join, self.miter = 256, 0, 0, 655360
        self.dash, self.dash_off = [], 0
        self.clip = []
        self.font_px = 10
        self.align = 0


def shade_of(st, m, alpha, op, smooth):
    inv = invert(m)
    if inv is None:
        return None
    return V.Shade(kind=st.kind, color=st.color, alpha=alpha, op=op, inv=inv, x0=st.x0, y0=st.y0, x1=st.x1, y1=st.y1,
                   r0=st.r0, r1=st.r1, stops=st.stops, img=st.img, iw=st.iw, ih=st.ih, rx=st.rx, ry=st.ry, smooth=smooth)


def unpm(v, a):
    return 0 if a == 0 else min((v * 255 + a // 2) // a, 255)


def fill_mask(pm, es, nz, mask, sh):
    clip = (0, 0, pm.w, pm.h)
    V.fill(pm, es, nz, clip, mask, lambda i, j, c, d: V.shade(sh, i, j, c, d))


class Canvas:
    def __init__(self, w, h):
        self.pm = V.Pixmap(w, h)
        self.st = State()
        self.saved = []
        self.path = V.Path()

    def save(self):
        if len(self.saved) < 1024:
            self.saved.append(copy.deepcopy(self.st))

    def restore(self):
        if self.saved:
            self.st = self.saved.pop()

    def translate(self, x, y):
        self.st.m = V.compose(self.st.m, (K + 65536, K, K, K + 65536, bz(x), bz(y)))

    def scale(self, sx, sy):
        self.st.m = V.compose(self.st.m, (bk(sx), K, K, bk(sy), Z, Z))

    def rotate(self, a):
        c, s = V.cossin(bk(a))
        self.st.m = V.compose(self.st.m, (c, s, 2 * K - min(s, 2 * K), c, Z, Z))

    def transform(self, a, b, c, d, e, f):
        self.st.m = V.compose(self.st.m, (bk(a), bk(b), bk(c), bk(d), bz(e), bz(f)))

    def set_transform(self, a, b, c, d, e, f):
        self.st.m = (bk(a), bk(b), bk(c), bk(d), bz(e), bz(f))

    def reset_transform(self):
        self.st.m = IDENTITY

    def set_alpha(self, a):
        self.st.alpha = min(a, 255)

    def begin_path(self):
        self.path = V.Path()

    def move_to(self, x, y):
        self.path.move_to(self.st.m, bz(x), bz(y))

    def line_to(self, x, y):
        self.path.line_to(self.st.m, bz(x), bz(y))

    def quadratic_curve_to(self, cx, cy, x, y):
        self.path.quad_to(self.st.m, bz(cx), bz(cy), bz(x), bz(y))

    def bezier_curve_to(self, bx, by, cx, cy, x, y):
        self.path.cubic_to(self.st.m, bz(bx), bz(by), bz(cx), bz(cy), bz(x), bz(y))

    def arc(self, x, y, r, a0, a1, ccw):
        self.path.arc(self.st.m, bz(x), bz(y), r, bk(a0), bk(a1), ccw)

    def ellipse(self, x, y, rx, ry, rot, a0, a1, ccw):
        self.path.ellipse(self.st.m, bz(x), bz(y), rx, ry, bk(rot), bk(a0), bk(a1), ccw)

    def rect(self, x, y, w, h):
        self.path.rect(self.st.m, bz(x), bz(y), bz(w), bz(h))

    def round_rect(self, x, y, w, h, r):
        self.path.round_rect(self.st.m, bz(x), bz(y), bz(w), bz(h), r)

    def close_path(self):
        self.path.close()

    def fill_with(self, es, nz, style):
        sh = shade_of(style, self.st.m, self.st.alpha, self.st.op, self.st.smooth)
        if sh is not None:
            fill_mask(self.pm, es, nz, self.st.clip, sh)

    def stroke(self):
        import stroke as SK
        self.fill_with(SK.stroke_of(self.st, self.path.pts), True, self.st.stroke)

    def stroke_rect(self, x, y, w, h):
        import stroke as SK
        p = V.Path()
        p.rect(self.st.m, bz(x), bz(y), bz(w), bz(h))
        self.fill_with(SK.stroke_of(self.st, p.pts), True, self.st.stroke)

    def text_x(self, f, text, x):
        import text as TX
        w = TX.text_width(f, text, self.st.font_px)
        d = w // 2 if self.st.align == 1 else (w if self.st.align == 2 else 0)
        return max(x - min(d, 1 << 62), -(1 << 62))

    def fill_text(self, f, text, x, y):
        import text as TX
        pts = TX.text_pts(f, text, self.st.font_px, self.st.m, self.text_x(f, text, x), y)
        self.fill_with(V.fill_edges(pts), True, self.st.fill)

    def stroke_text(self, f, text, x, y):
        import text as TX
        import stroke as SK
        pts = TX.text_pts(f, text, self.st.font_px, self.st.m, self.text_x(f, text, x), y)
        self.fill_with(SK.stroke_of(self.st, pts), True, self.st.stroke)

    def set_dash(self, d, off):
        self.st.dash = [min(x, 1 << 24) for x in d[:64]]
        self.st.dash_off = min(off, 1 << 32)

    def fill(self, nz):
        self.fill_with(V.fill_edges(self.path.pts), nz, self.st.fill)

    def clip(self, nz):
        tmp = V.Pixmap(self.pm.w, self.pm.h)
        sh = V.Shade(color=0xffffffff, op=1)
        fill_mask(tmp, V.fill_edges(self.path.pts), nz, self.st.clip, sh)
        self.st.clip = [p // 16777216 % 256 for p in tmp.px]

    def rect_edges(self, x, y, w, h):
        p = V.Path()
        p.rect(self.st.m, bz(x), bz(y), bz(w), bz(h))
        return V.fill_edges(p.pts)

    def fill_rect(self, x, y, w, h):
        self.fill_with(self.rect_edges(x, y, w, h), True, self.st.fill)

    def clear_rect(self, x, y, w, h):
        fill_mask(self.pm, self.rect_edges(x, y, w, h), True, self.st.clip, V.Shade(color=0, op=1))

    def draw_image(self, img, dx, dy, dw, dh):
        if img.w == 0 or img.h == 0:
            return
        es = self.rect_edges(dx, dy, dw, dh)
        def tdiv(a, b):
            q = abs(a) // abs(b)
            return q if (a >= 0) == (b >= 0) else -q
        c40 = lambda v: max(-2 ** 40, min(2 ** 40, v))
        sx, sy = c40(tdiv(dw * 256, img.w)), c40(tdiv(dh * 256, img.h))
        m1 = V.compose(self.st.m, (K + 65536, K, K, K + 65536, bz(dx), bz(dy)))
        m2 = V.compose(m1, (bk(sx), K, K, bk(sy), Z, Z))
        sh = shade_of(pattern(img, False, False), m2, self.st.alpha, self.st.op, self.st.smooth)
        if sh is not None:
            fill_mask(self.pm, es, True, self.st.clip, sh)

    def get_image_data(self, x, y, w, h):
        out = []
        for j in range(min(h, 16384)):
            for i in range(min(w, 16384)):
                px, py = x + i, y + j
                v = 0
                if 0 <= px < self.pm.w and 0 <= py < self.pm.h:
                    v = self.pm.px[py * self.pm.w + px]
                a = v // 16777216 % 256
                out += [unpm(v // 65536 % 256, a), unpm(v // 256 % 256, a), unpm(v % 256, a), a]
        return out

    def put_image_data(self, data, dx, dy, w, h):
        ww, hh = min(w, 16384), min(h, 16384)
        for j in range(hh):
            for i in range(ww):
                px, py = dx + i, dy + j
                s = (j * ww + i) * 4
                if 0 <= px < self.pm.w and 0 <= py < self.pm.h and s + 3 < len(data):
                    a = data[s + 3]
                    r, g, b = [(data[s + k] * a + 127) // 255 for k in range(3)]
                    self.pm.px[py * self.pm.w + px] = a * 16777216 + r * 65536 + g * 256 + b
