"""A line-by-line transliteration of the decoder's specification (specs/Bits.antt,
specs/Huffman.antt, specs/Idct.antt, specs/Jpeg.antt) into Python, for the tests: what
`specs.decode lim b` is for a file b. Each function has the name of the spec's, and computes
the same thing in the same way (lists are Python lists, `get_or` is `go`, ℤ is int, ℕ's
subtraction is `sub`), so that the crate's tests check the code against the spec on real files."""


def go(l, i, d):
    return l[i] if 0 <= i < len(l) else d


def sub(a, b):
    return a - b if a >= b else 0


def nat_div(a, b):
    return a // b if b != 0 else 0


def nat_mod(a, b):
    return a % b if b != 0 else a


def setl(l, i, v):
    if 0 <= i < len(l):
        l = list(l)
        l[i] = v
    return l


def run(step, fuel, a):
    for _ in range(fuel):
        r = step(a)
        if r is None:
            return None
        done, a = r
        if done:
            return a
    return None


# ---- Bits.antt

def bit(d, p):
    return go(d, p // 8, 0) // 2 ** (7 - p % 8) % 2


def has(e, p, n):
    return p + n <= e


def bits(d, p, n):
    v = 0
    for i in range(n):
        v = 2 * v + bit(d, p + i)
    return v


# ---- Huffman.antt

def nbits(t, o, l):
    return 0 if l == 0 else go(t, o + l - 1, 0)


def huffval(t, o, k):
    return go(t, o + 16 + k, 0)


def upto(t, o, l):
    return sum(nbits(t, o, j) for j in range(1, l + 1))


def total(t, o):
    return upto(t, o, 16)


def sizes_upto(t, o, l):
    out = []
    for j in range(1, l + 1):
        out += [j] * nbits(t, o, j)
    return out


def first_code(t, o, l):
    c = 0
    for j in range(l):
        c = 2 * (c + nbits(t, o, j))
    return c


def codes_upto(t, o, l):
    out = []
    for j in range(1, l + 1):
        fc = first_code(t, o, j)
        out += [fc + i for i in range(nbits(t, o, j))]
    return out


def find_upto(sizes, codes, l, c, n):
    # the first k < n with huffsize = l and huffcode = c
    for k in range(n):
        if go(sizes, k, 0) == l and go(codes, k, 0) == c:
            return k
    return None


_tables = {}


def table(t, o):
    key = (id(t), o)
    if key not in _tables:
        _tables[key] = (sizes_upto(t, o, 16), codes_upto(t, o, 16), total(t, o))
    return _tables[key]


def hdecode(t, o, d, e, p):
    sizes, codes, tot = table(t, o)
    for k in range(16):           # scan t o d e p (16 - k) k
        if not has(e, p, k + 1):
            return None
        f = find_upto(sizes, codes, k + 1, bits(d, p, k + 1), tot)
        if f is not None:
            return (huffval(t, o, f), p + k + 1)
    return None


def kraft_upto(t, o, l):
    k = 0
    for j in range(1, l + 1):
        k = 2 * k + nbits(t, o, j)
    return k


def table_ok(t, o):
    return total(t, o) <= 256 and kraft_upto(t, o, 16) <= 65536


# ---- Idct.antt

ZIGZAG = [0, 1, 5, 6, 14, 15, 27, 28, 2, 4, 7, 13, 16, 26, 29, 42, 3, 8, 12, 17, 25, 30, 41, 43, 9, 11, 18, 24, 31,
          40, 44, 53, 10, 19, 23, 32, 39, 45, 52, 54, 20, 22, 33, 38, 46, 51, 55, 60, 21, 34, 37, 47, 50, 56, 59, 61,
          35, 36, 48, 49, 57, 58, 62, 63]


def deq(cs, base, b, qo, i):
    z = go(ZIGZAG, i, 0)
    return go(cs, base + z, 0) * go(b, qo + z, 0)


def even(x0, x2, x4, x6):
    tmp2 = (x2 + x6) * 4433 - x6 * 15137
    tmp3 = (x2 + x6) * 4433 + x2 * 6270
    return ((x0 + x4) * 8192 + tmp3, (x0 - x4) * 8192 + tmp2, (x0 - x4) * 8192 - tmp2, (x0 + x4) * 8192 - tmp3)


def odd(t0, t1, t2, t3):
    z5 = (t0 + t2 + (t1 + t3)) * 9633
    return (t0 * 2446 - (t0 + t3) * 7373 + (z5 - (t0 + t2) * 16069),
            t1 * 16819 - (t1 + t2) * 20995 + (z5 - (t1 + t3) * 3196),
            t2 * 25172 - (t1 + t2) * 20995 + (z5 - (t0 + t2) * 16069),
            t3 * 12299 - (t0 + t3) * 7373 + (z5 - (t1 + t3) * 3196))


def descale(x, n):
    return (x + 2 ** n // 2) // 2 ** n      # floor division, as floor_div


def column_of(e, o, f):
    return [f(e[0] + o[3]), f(e[1] + o[2]), f(e[2] + o[1]), f(e[3] + o[0]),
            f(e[3] - o[0]), f(e[2] - o[1]), f(e[1] - o[2]), f(e[0] - o[3])]


def clamp(x):
    return 0 if x < 0 else 255 if x > 255 else x


def level(x):
    return clamp(descale(x, 18) + 128)


def idct(cs, base, b, qo):
    w = []
    for u in range(8):
        d = lambda i: deq(cs, base, b, qo, i)
        w += column_of(even(d(u), d(16 + u), d(32 + u), d(48 + u)), odd(d(56 + u), d(40 + u), d(24 + u), d(8 + u)),
                       lambda x: descale(x, 11))
    out = []
    for v in range(8):
        ws = lambda i: go(w, i, 0)
        out += column_of(even(ws(v), ws(16 + v), ws(32 + v), ws(48 + v)), odd(ws(56 + v), ws(40 + v), ws(24 + v), ws(8 + v)),
                         level)
    return out


# ---- Jpeg.antt

def byte(b, i):
    return go(b, i, 0)


def be16(b, i):
    return byte(b, i) * 256 + byte(b, i + 1)


def hdr0():
    return dict(pos=2, q=[0] * 4, h=[0] * 8, jfif=False, adobe=0, frame=0, ri=0)


def upd(w, **kw):
    w = dict(w)
    w.update(kw)
    return w


def dqt_step(b, e, w):
    if w['pos'] == e:
        return (True, w)
    if byte(b, w['pos']) < 4 and w['pos'] + 65 <= e:
        return (False, upd(w, pos=w['pos'] + 65, q=setl(w['q'], byte(b, w['pos']), w['pos'] + 1)))
    return None


def dht_step(b, e, w):
    p = w['pos']
    if p == e:
        return (True, w)
    t = byte(b, p)
    if t // 16 < 2 and t % 16 < 4 and p + 17 <= e and table_ok(b, p + 1) and p + 17 + total(b, p + 1) <= e:
        return (False, upd(w, pos=p + 17 + total(b, p + 1), h=setl(w['h'], t // 16 * 4 + t % 16, p + 1)))
    return None


def then_next(x):
    return None if x is None else (False, x)


def is_jfif(b, s, e):
    return s + 5 <= e and byte(b, s) == 74 and byte(b, s + 1) == 70 and byte(b, s + 2) == 73 \
        and byte(b, s + 3) == 70 and byte(b, s + 4) == 0


def adobe_of(b, s, e, a):
    if s + 12 <= e and byte(b, s) == 65 and byte(b, s + 1) == 100 and byte(b, s + 2) == 111 \
            and byte(b, s + 3) == 98 and byte(b, s + 4) == 101:
        return 1 + byte(b, s + 11)
    return a


def segment(m, b, s, e, w):
    if m == 218:
        return (True, upd(w, pos=s))
    if m == 219:
        return then_next(run(lambda x: dqt_step(b, e, x), len(b) + 1, upd(w, pos=s)))
    if m == 196:
        return then_next(run(lambda x: dht_step(b, e, x), len(b) + 1, upd(w, pos=s)))
    if (m == 192 or m == 193) and w['frame'] == 0:
        return (False, upd(w, pos=e, frame=s))
    if m == 221 and sub(e, s) == 2:
        return (False, upd(w, pos=e, ri=be16(b, s)))
    if m == 224:
        return (False, upd(w, pos=e, jfif=w['jfif'] or is_jfif(b, s, e)))
    if m == 238:
        return (False, upd(w, pos=e, adobe=adobe_of(b, s, e, w['adobe'])))
    if (225 <= m <= 239) or m == 254:
        return (False, upd(w, pos=e))
    return None


def seg_step(b, w):
    p = w['pos']
    if byte(b, p) == 255 and p + 2 <= len(b):
        if byte(b, p + 1) == 255:
            return (False, upd(w, pos=p + 1))
        if p + 4 <= len(b) and 2 <= be16(b, p + 2) and p + 2 + be16(b, p + 2) <= len(b):
            return segment(byte(b, p + 1), b, p + 4, p + 2 + be16(b, p + 2), w)
        return None
    return None


def header(b):
    if byte(b, 0) == 255 and byte(b, 1) == 216:
        return run(lambda w: seg_step(b, w), len(b) + 1, hdr0())
    return None


def comp_id(b, f, i): return byte(b, f + 6 + 3 * i)
def hs(b, f, i): return byte(b, f + 7 + 3 * i) // 16
def vs(b, f, i): return byte(b, f + 7 + 3 * i) % 16
def tq(b, f, i): return byte(b, f + 8 + 3 * i)
def td(b, s, j): return byte(b, s + 2 + 2 * j) // 16
def ta(b, s, j): return byte(b, s + 2 + 2 * j) % 16


def comp_ok(b, w, i):
    f, p = w['frame'], w['pos']
    return (hs(b, f, i) in (1, 2)) and (vs(b, f, i) in (1, 2)) and tq(b, f, i) < 4 and go(w['q'], tq(b, f, i), 0) != 0 \
        and byte(b, p + 1 + 2 * i) == comp_id(b, f, i) \
        and td(b, p, i) < 4 and go(w['h'], td(b, p, i), 0) != 0 \
        and ta(b, p, i) < 4 and go(w['h'], 4 + ta(b, p, i), 0) != 0


def nf(b, w):
    return byte(b, w['frame'] + 5)


def frame_ok(lim, b, w):
    f, p = w['frame'], w['pos']
    n = nf(b, w)
    return f != 0 and byte(b, f) == 8 \
        and 1 <= be16(b, f + 1) <= 16384 and 1 <= be16(b, f + 3) <= 16384 \
        and be16(b, f + 3) * be16(b, f + 1) <= lim \
        and n in (1, 3) \
        and be16(b, sub(f, 2)) == 8 + 3 * n \
        and byte(b, p) == n and be16(b, sub(p, 2)) == 6 + 2 * n \
        and comp_ok(b, w, 0) \
        and (n == 1 or (comp_ok(b, w, 1) and comp_ok(b, w, 2)
                        and comp_id(b, f, 0) != comp_id(b, f, 1) and comp_id(b, f, 0) != comp_id(b, f, 2)
                        and comp_id(b, f, 1) != comp_id(b, f, 2)
                        and hs(b, f, 0) * vs(b, f, 0) + hs(b, f, 1) * vs(b, f, 1) + hs(b, f, 2) * vs(b, f, 2) <= 10)) \
        and byte(b, p + 1 + 2 * n) == 0 and byte(b, p + 2 + 2 * n) == 63 and byte(b, p + 3 + 2 * n) == 0


def frame_of(b, w):
    f, p = w['frame'], w['pos']
    X, Y = be16(b, f + 3), be16(b, f + 1)
    if nf(b, w) == 1:
        return dict(width=X, height=Y, nf=1, hmax=1, vmax=1, mcux=(X + 7) // 8, mcuy=(Y + 7) // 8, bpm=1, ri=w['ri'],
                    rgb=False, h=[1, 1, 1], v=[1, 1, 1], off=[0, 1, 1],
                    q=[go(w['q'], tq(b, f, 0), 0), 0, 0], dc=[go(w['h'], td(b, p, 0), 0), 0, 0],
                    ac=[go(w['h'], 4 + ta(b, p, 0), 0), 0, 0])
    h = [hs(b, f, i) for i in range(3)]
    v = [vs(b, f, i) for i in range(3)]
    hm, vm = max(h), max(v)
    return dict(width=X, height=Y, nf=3, hmax=hm, vmax=vm,
                mcux=nat_div(X + 8 * hm - 1, 8 * hm), mcuy=nat_div(Y + 8 * vm - 1, 8 * vm),
                bpm=h[0] * v[0] + h[1] * v[1] + h[2] * v[2], ri=w['ri'], rgb=(not w['jfif']) and w['adobe'] == 1,
                h=h, v=v, off=[0, h[0] * v[0], h[0] * v[0] + h[1] * v[1]],
                q=[go(w['q'], tq(b, f, i), 0) for i in range(3)],
                dc=[go(w['h'], td(b, p, i), 0) for i in range(3)],
                ac=[go(w['h'], 4 + ta(b, p, i), 0) for i in range(3)])


def mcus(fr): return fr['mcux'] * fr['mcuy']
def blocks(fr): return mcus(fr) * fr['bpm']


def intervals(fr):
    return 1 if fr['ri'] == 0 else nat_div(mcus(fr) + fr['ri'] - 1, fr['ri'])


def ecs(b, p):
    # run (ecs_step b) (length b + 1) (ecs0 p), the state kept in place (bytes grows by appends)
    pos, data, cuts, rst = p, bytearray(), [0], 0
    for _ in range(len(b) + 1):
        if len(b) <= pos:
            return None
        if byte(b, pos) != 255:
            data.append(byte(b, pos)); pos += 1
            continue
        if len(b) <= pos + 1:
            return None
        m = byte(b, pos + 1)
        if m == 0:
            data.append(255); pos += 2
        elif m == 255:
            pos += 1
        elif m == 208 + rst:
            cuts.append(len(data)); pos += 2; rst = (rst + 1) % 8
        else:
            cuts.append(len(data))
            return dict(pos=pos, bytes=bytes(data), cuts=cuts, rst=rst)
    return None


def extend(v, t):
    return v - (2 ** t - 1) if v < 2 ** sub(t, 1) else v


def in16(v):
    return -32768 <= v <= 32767


def ac_run(b, o, d, e, base, k, p, coefs):
    # run (ac_step b o d e base) 65 (ac k p coefs); coefs is changed in place (only this block's part)
    for _ in range(65):
        if k == 64:
            return p
        r = hdecode(b, o, d, e, p)
        if r is None:
            return None
        rs, q = r
        if rs % 16 == 0:
            if rs // 16 == 15:
                if k + 16 <= 64:
                    k, p = k + 16, q
                    continue
                return None
            return q
        rr, s = rs // 16, rs % 16
        if k + rr <= 63 and s <= 10 and has(e, q, s):
            coefs[base + k + rr] = extend(bits(d, q, s), s)
            k, p = k + rr + 1, q + s
            continue
        return None
    return None


def comp_of(fr, s):
    return 0 if s < go(fr['off'], 1, 0) else 1 if s < go(fr['off'], 2, 0) else 2


def interval_of(fr, n):
    return 0 if fr['ri'] == 0 else nat_div(nat_div(n, fr['bpm']), fr['ri'])


def blks(b, fr, d, cuts):
    # run (blk_step b fr d cuts) (blocks fr + 1) dec0
    n, pos, preds, coefs = 0, 0, [0, 0, 0], []
    for _ in range(blocks(fr) + 1):
        if n == blocks(fr):
            return coefs
        e = 8 * go(cuts, interval_of(fr, n) + 1, 0)
        c = comp_of(fr, nat_mod(n, fr['bpm']))
        if nat_mod(n, fr['bpm']) == 0 and 0 < fr['ri'] and nat_mod(nat_div(n, fr['bpm']), fr['ri']) == 0:
            pos, preds = 8 * go(cuts, interval_of(fr, n), 0), [0, 0, 0]
        r = hdecode(b, go(fr['dc'], c, 0), d, e, pos)
        if r is None:
            return None
        t, q = r
        if not (t <= 11 and has(e, q, t)):
            return None
        dc = go(preds, c, 0) + extend(bits(d, q, t), t)
        if not in16(dc):
            return None
        coefs += [dc] + [0] * 63
        p = ac_run(b, go(fr['ac'], c, 0), d, e, 64 * n, 1, q + t, coefs)
        if p is None:
            return None
        n, pos, preds = n + 1, p, setl(preds, c, dc)
    return None


def bw(fr, c): return fr['mcux'] * go(fr['h'], c, 0)
def bh(fr, c): return fr['mcuy'] * go(fr['v'], c, 0)


def bindex(fr, c, bx, by):
    h, v = go(fr['h'], c, 0), go(fr['v'], c, 0)
    return (nat_div(by, v) * fr['mcux'] + nat_div(bx, h)) * fr['bpm'] + go(fr['off'], c, 0) \
        + nat_mod(by, v) * h + nat_mod(bx, h)


def plane(b, fr, cs, c):
    out = []
    q = go(fr['q'], c, 0)
    for by in range(bh(fr, c)):
        for bx in range(bw(fr, c)):
            out += idct(cs, 64 * bindex(fr, c, bx, by), b, q)
    return out


def sample(fr, pl, c, x, y):
    sy = nat_div(y * go(fr['v'], c, 0), fr['vmax'])
    sx = nat_div(x * go(fr['h'], c, 0), fr['hmax'])
    return go(pl, (sy // 8 * bw(fr, c) + sx // 8) * 64 + sy % 8 * 8 + sx % 8, 0)


def argb(r, g, b):
    return 4278190080 + r * 65536 + g * 256 + b


def ycc(y, cb, cr):
    return argb(clamp(y + ((cr - 128) * 91881 + 32768) // 65536),
                clamp(y + (32768 - (cb - 128) * 22554 - (cr - 128) * 46802) // 65536),
                clamp(y + ((cb - 128) * 116130 + 32768) // 65536))


def pixel(fr, p0, p1, p2, i):
    x, y = nat_mod(i, fr['width']), nat_div(i, fr['width'])
    if fr['nf'] == 1:
        s = sample(fr, p0, 0, x, y)
        return argb(s, s, s)
    s0, s1, s2 = sample(fr, p0, 0, x, y), sample(fr, p1, 1, x, y), sample(fr, p2, 2, x, y)
    return argb(s0, s1, s2) if fr['rgb'] else ycc(s0, s1, s2)


def decode(lim, b):
    """specs.decode lim b: None, or (width, height, pixels)."""
    _tables.clear()
    b = bytes(b)
    w = header(b)
    if w is None or not frame_ok(lim, b, w):
        return None
    fr = frame_of(b, w)
    x = ecs(b, w['pos'] + 4 + 2 * nf(b, w))
    if x is None:
        return None
    if not (byte(b, x['pos'] + 1) == 217 and len(x['cuts']) == intervals(fr) + 1):
        return None
    cs = blks(b, fr, x['bytes'], x['cuts'])
    if cs is None:
        return None
    p0 = plane(b, fr, cs, 0)
    if fr['nf'] == 1:
        p1 = p2 = []
    else:
        p1, p2 = plane(b, fr, cs, 1), plane(b, fr, cs, 2)
    n = fr['width'] * fr['height']
    return (fr['width'], fr['height'], [pixel(fr, p0, p1, p2, i) for i in range(n)])
