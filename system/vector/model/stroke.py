"""A Python model of src/stroke.rt (and canvas.rt's stroke_of), integer for integer."""
import vector as V

Z, K, TP = V.Z, V.K, 411775
B33 = 8589934592


def c33(v):
    return max(-B33, min(B33, v))


def tdiv(a, b):
    """Rust's integer division (towards zero)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def unb(p):
    return (c33(p[0] - Z), c33(p[1] - Z))


def rb(v):
    return max(0, min(B33, v + Z))


def length(dx, dy):
    x, y = abs(c33(dx)), abs(c33(dy))
    return V.isqrt(x * x + y * y)


def scale(v, m, d):
    if d == 0:
        return 0
    p = c33(v) * c33(m)
    if p >= 0:
        return c33((2 * p + d) // (2 * d))
    return c33(-((-2 * p + d) // (2 * d)))


def add(a, b):
    return (c33(a[0] + b[0]), c33(a[1] + b[1]))


def sub(a, b):
    return (c33(a[0] - b[0]), c33(a[1] - b[1]))


def neg(a):
    return (c33(-a[0]), c33(-a[1]))


def area2(ps):
    if len(ps) < 3:
        return 0
    s = 0
    prev = ps[-1]
    for p in ps:
        t = c33(prev[0]) * c33(p[1]) - c33(p[0]) * c33(prev[1])
        if -(1 << 100) < s < (1 << 100):
            s += t
        prev = p
    return s


def emit(out, ps):
    if len(ps) < 3:
        return
    a = area2(ps)
    if a == 0:
        return
    p = ps[-1]
    for q in ps:
        if a > 0:
            out.append((rb(p[0]), rb(p[1]), rb(q[0]), rb(q[1])))
        else:
            out.append((rb(q[0]), rb(q[1]), rb(p[0]), rb(p[1])))
        p = q


def normal(p, q, hw):
    d = sub(q, p)
    l = length(d[0], d[1])
    return (scale(c33(-d[1]), hw, l), scale(d[0], hw, l))


def disc(out, c, hw):
    if hw == 0:
        return
    n = min(hw // 128 + 8, 128) if hw // 128 + 8 < 128 else 128
    ps = []
    for k in range(n):
        cs = V.cossin(K + k * TP // n)
        cx, sy = cs[0] - K, cs[1] - K
        ps.append((c33(c[0] + scale(cx, hw, 65536)), c33(c[1] + scale(sy, hw, 65536))))
    emit(out, ps)


def join(out, v, n1, n2, hw, kind, miter):
    if kind == 1:
        disc(out, v, hw)
        return
    cross = c33(n1[0]) * c33(n2[1]) - c33(n1[1]) * c33(n2[0])
    a, b = (neg(n1), neg(n2)) if cross >= 0 else (n1, n2)
    if cross == 0:
        return
    tri = [v, add(v, a)]
    if kind == 0:
        h = c33(min(hw, 16777216))
        h2 = h * h
        ax, ay, bx, by = c33(a[0]), c33(a[1]), c33(b[0]), c33(b[1])
        den = h2 + ax * bx + ay * by
        lim = c33(min(miter, 16777216))
        if den > 0 and h2 >= 0 and h2 <= 1125899906842624 and tdiv(2 * h2 * 4294967296, den) <= lim * lim:
            tx = c33(tdiv((ax + bx) * h2, den))
            ty = c33(tdiv((ay + by) * h2, den))
            tri.append((c33(v[0] + tx), c33(v[1] + ty)))
    tri.append(add(v, b))
    emit(out, tri)


def cap(out, e, n, hw, kind):
    if kind == 1:
        disc(out, e, hw)
    elif kind == 2:
        t = (n[1], c33(-n[0]))
        emit(out, [add(e, n), add(add(e, n), t), add(sub(e, n), t), sub(e, n)])


def outline(out, ps, closed, hw, capk, joink, miter):
    n = len(ps)
    if n == 0 or hw == 0:
        return
    if n == 1:
        if not closed:
            if capk == 1:
                disc(out, ps[0], hw)
            elif capk == 2:
                p, h = ps[0], c33(hw)
                emit(out, [(c33(p[0] - h), c33(p[1] - h)), (c33(p[0] + h), c33(p[1] - h)),
                           (c33(p[0] + h), c33(p[1] + h)), (c33(p[0] - h), c33(p[1] + h))])
        return
    segs = n if closed else n - 1
    for k in range(segs):
        p, q = ps[k], ps[(k + 1) % n]
        nn = normal(p, q, hw)
        emit(out, [add(p, nn), add(q, nn), sub(q, nn), sub(p, nn)])
        if closed or n - k > 2:
            r = ps[((k + 1) % n + 1) % n]
            join(out, q, nn, normal(q, r, hw), hw, joink, miter)
    if not closed:
        n0 = normal(ps[0], ps[1], hw)
        cap(out, ps[0], neg(n0), hw, capk)
        nl = normal(ps[n - 2], ps[n - 1], hw)
        cap(out, ps[n - 1], nl, hw, capk)


def along(p, q, t, l):
    d = sub(q, p)
    return (c33(p[0] + scale(d[0], t, l)), c33(p[1] + scale(d[1], t, l)))


def dashes(out, ps, closed, hw, capk, joink, miter, dash, off):
    nd = len(dash)
    total = 0
    for d in dash:
        if total < (1 << 40):
            total += min(d, 1 << 30)
    if total == 0 or nd == 0:
        outline(out, ps, closed, hw, capk, joink, miter)
        return
    idx, left = 0, min(dash[0], 1 << 30)
    skip, fuel = off % (2 * total), 4096
    while skip > 0 and fuel > 0:
        if skip >= left:
            skip -= left
            idx = (idx + 1) % (2 * nd)
            left = min(dash[idx % nd], 1 << 30)
        else:
            left -= skip
            skip = 0
        fuel -= 1
    n = len(ps)
    segs = n if closed else (n - 1 if n > 0 else 0)
    cur = [ps[0]] if idx % 2 == 0 and n > 0 else []
    budget = 65536
    for k in range(segs):
        p, q = ps[k], ps[(k + 1) % n]
        d = sub(q, p)
        l = length(d[0], d[1])
        at = 0
        while at < l and budget > 0:
            budget -= 1
            step = min(left, l - at)
            at += step
            left -= step
            pt = along(p, q, at, l)
            if idx % 2 == 0 and len(cur) < 65536:
                cur.append(pt)
            if left == 0:
                if idx % 2 == 0:
                    outline(out, cur, False, hw, capk, joink, miter)
                    cur = []
                else:
                    cur = [pt]
                idx = (idx + 1) % (2 * nd)
                left = min(dash[idx % nd], 1 << 30)
    if idx % 2 == 0 and len(cur) > 1:
        outline(out, cur, False, hw, capk, joink, miter)


def stroke_edges(qs, hw, capk, joink, miter, dash, off):
    out = []
    cur = []
    start = (0, 0)
    for (x, y, kind) in qs:
        if kind == 0:
            dashes(out, cur, False, hw, capk, joink, miter, dash, off)
            start = unb((x, y))
            cur = [start]
        elif kind == 1:
            p = unb((x, y))
            same = len(cur) > 0 and cur[-1] == p
            if not same and len(cur) < 1000000:
                cur.append(p)
        else:
            if len(cur) > 1 and cur[-1] == start:
                cur.pop()
            if cur:
                dashes(out, cur, True, hw, capk, joink, miter, dash, off)
            cur = [start]
    dashes(out, cur, False, hw, capk, joink, miter, dash, off)
    return out


def length_scale(m):
    import canvas as CV
    a, b, c, d = [min(v, Z) for v in m[:4]]
    det = CV.ssub(CV.smul(a, K, d, K), CV.smul(b, K, c, K))
    return V.isqrt(det[1])


def by_scale(v, s):
    return min((min(v, 1 << 40) * min(s, 1 << 40) + 32768) // 65536, 1 << 40)


def stroke_of(st, qs):
    s = length_scale(st.m)
    hw = by_scale(st.width, s) // 2
    dash = [by_scale(d, s) for d in st.dash]
    if len(dash) % 2 == 1:
        dash = dash + dash
    return stroke_edges(qs, hw, st.cap, st.join, st.miter, dash, by_scale(st.dash_off, s))
