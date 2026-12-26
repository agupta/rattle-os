"""A transliteration of specs/ (RFC 7932) into Python: the reference the Rattle spec is
checked against (with node's zlib.brotliDecompressSync as the second opinion).
Every function returns None on a malformed stream, else (value, next bit position)."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
_T = json.load(open(os.path.join(HERE, 'tables.json')))
ALLOW_DICT = True
STATS = {'dict': 0}
DICT = open(os.path.join(HERE, 'dict.bin'), 'rb').read()
TRANSFORMS = [(p.encode('latin1'), t, s.encode('latin1')) for p, t, s in _T['tr']]
LUT = _T['lut']
NDBITS = [0, 0, 0, 0, 10, 10, 11, 11, 10, 10, 10, 10, 10, 9, 9, 8, 7, 7, 8, 7, 7, 6, 6, 5, 5]
DOFFSET = [0] * 25
for _l in range(4, 24):
    DOFFSET[_l + 1] = DOFFSET[_l] + (_l << NDBITS[_l])

def bit(b, p):
    return (b[p >> 3] >> (p & 7)) & 1 if p >> 3 < len(b) else 0

def has(b, p, n):
    return p + n <= 8 * len(b)

def bits(b, p, n):
    return sum(bit(b, p + i) << i for i in range(n))

def rd(b, p, n):
    if not has(b, p, n):
        return None
    return bits(b, p, n), p + n

# ---- prefix codes: a code is (one, lens); one = s + 1 for the code of the single symbol s

def code_bits(b, p, n):
    v = 0
    for i in range(n):
        v = 2 * v + bit(b, p + i)
    return v

def canon(lens):
    """symbol -> (len, code) by RFC 1951 3.2.2."""
    bl = [0] * 16
    for l in lens:
        if l:
            bl[l] += 1
    nxt = [0] * 16
    c = 0
    for l in range(1, 16):
        c = (c + bl[l - 1]) << 1 if l > 1 else 0
        nxt[l] = c
    # next_code per flate's spec: next[l] = 2 * (next[l-1] + bl[l-1]), bl[0] = 0
    nxt = [0] * 16
    for l in range(1, 16):
        nxt[l] = 2 * (nxt[l - 1] + (bl[l - 1] if l - 1 >= 1 else 0))
    m = {}
    for s, l in enumerate(lens):
        if l:
            m[(l, nxt[l])] = s
            nxt[l] += 1
    return m

_canon_cache = {}
def hdecode(code, b, p):
    one, lens = code
    if one > 0:
        return one - 1, p
    key = tuple(lens)
    m = _canon_cache.get(key)
    if m is None:
        m = canon(lens)
        _canon_cache[key] = m
    for k in range(1, 16):
        if not has(b, p, k):
            return None
        c = code_bits(b, p, k)
        if (k, c) in m:
            return m[(k, c)], p + k
    return None

def kraft_ok(lens):
    return sum(1 << (15 - l) for l in lens if l) <= 32768

def abits(n):
    """ALPHABET_BITS: bits for a symbol of an alphabet of n (n >= 2)."""
    k = 0
    while (1 << k) < n:
        k += 1
    return k

def simple_code(b, p, asize):
    r = rd(b, p, 2)
    if r is None: return None
    nsym, p = r[0] + 1, r[1]
    syms = []
    w = abits(asize)
    for _ in range(nsym):
        r = rd(b, p, w)
        if r is None: return None
        s, p = r
        if s >= asize or s in syms: return None
        syms.append(s)
    lens = [0] * asize
    if nsym == 1:
        return (syms[0] + 1, lens), p
    if nsym == 2:
        ls = [1, 1]
    elif nsym == 3:
        ls = [1, 2, 2]
    else:
        r = rd(b, p, 1)
        if r is None: return None
        ts, p = r
        ls = [2, 2, 2, 2] if ts == 0 else [1, 2, 3, 3]
    for s, l in zip(syms, ls):
        lens[s] = l
    return (0, lens), p

CL_ORDER = [1, 2, 3, 4, 0, 5, 17, 6, 16, 7, 8, 9, 10, 11, 12, 13, 14, 15]

def cl_len(b, p):
    """the fixed code of a code length code length (RFC 7932 3.5)."""
    r = rd(b, p, 2)
    if r is None: return None
    v, p = r
    if v == 0: return 0, p
    if v == 1: return 4, p
    if v == 2: return 3, p
    r = rd(b, p, 1)
    if r is None: return None
    if r[0] == 0: return 2, r[1]
    r = rd(b, r[1], 1)
    if r is None: return None
    return (1 if r[0] == 0 else 5), r[1]

def complex_code(b, p, hskip, asize):
    cl = [0] * 18
    space = 32
    num = 0
    i = hskip
    while i < 18:
        r = cl_len(b, p)
        if r is None: return None
        v, p = r
        cl[CL_ORDER[i]] = v
        i += 1
        if v:
            if (32 >> v) > space: return None   # (cannot happen: space stays a multiple)
            space -= 32 >> v
            num += 1
            if space == 0: break
    if not (num == 1 or space == 0): return None
    if num == 1:
        clc = (next(s for s in range(18) if cl[s]) + 1, cl)
    else:
        clc = (0, cl)
    lens = []
    space = 32768
    prev = 8
    rep = 0
    replen = 0
    while len(lens) < asize and space > 0:
        r = hdecode(clc, b, p)
        if r is None: return None
        c, p = r
        if c < 16:
            lens.append(c)
            rep = 0
            if c:
                prev = c
                if (32768 >> c) > space: return None
                space -= 32768 >> c
        else:
            e = 2 if c == 16 else 3
            r = rd(b, p, e)
            if r is None: return None
            x, p = r
            nl = prev if c == 16 else 0
            if replen != nl:
                rep = 0
                replen = nl
            old = rep
            if rep > 0:
                rep = (rep - 2) << e
            rep += x + 3
            d = rep - old
            if len(lens) + d > asize: return None
            lens += [replen] * d
            if replen:
                if (d << (15 - replen)) > space: return None
                space -= d << (15 - replen)
    if space != 0: return None
    lens += [0] * (asize - len(lens))
    return (0, lens), p

def prefix_code(b, p, asize):
    r = rd(b, p, 2)
    if r is None: return None
    h, p = r
    if h == 1:
        return simple_code(b, p, asize)
    return complex_code(b, p, h, asize)

# ---- small fields

def varlen8(b, p):
    r = rd(b, p, 1)
    if r is None: return None
    if r[0] == 0: return 0, r[1]
    r = rd(b, r[1], 3)
    if r is None: return None
    n, p = r
    if n == 0: return 1, p
    r = rd(b, p, n)
    if r is None: return None
    return (1 << n) + r[0], r[1]

BL_BASE = [1, 5, 9, 13, 17, 25, 33, 41, 49, 65, 81, 97, 113, 145, 177, 209, 241, 305, 369, 497,
           753, 1265, 2289, 4337, 8433, 16625]
BL_EXTRA = [2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 6, 6, 7, 8, 9, 10, 11, 12, 13, 24]

def block_count(code, b, p):
    r = hdecode(code, b, p)
    if r is None: return None
    s, p = r
    r = rd(b, p, BL_EXTRA[s])
    if r is None: return None
    return BL_BASE[s] + r[0], r[1]

def imtf(m):
    l = list(range(256))
    out = []
    for i in m:
        v = l[i]
        out.append(v)
        del l[i]
        l.insert(0, v)
    return out

def context_map(b, p, ntrees, size):
    if ntrees < 2:
        return [0] * size, p
    r = rd(b, p, 1)
    if r is None: return None
    if r[0]:
        r = rd(b, r[1], 4)
        if r is None: return None
        rlemax, p = r[0] + 1, r[1]
    else:
        rlemax, p = 0, r[1]
    r = prefix_code(b, p, ntrees + rlemax)
    if r is None: return None
    code, p = r
    m = []
    while len(m) < size:
        r = hdecode(code, b, p)
        if r is None: return None
        c, p = r
        if c == 0:
            m.append(0)
        elif c <= rlemax:
            r = rd(b, p, c)
            if r is None: return None
            n = (1 << c) + r[0]
            p = r[1]
            if len(m) + n > size: return None
            m += [0] * n
        else:
            m.append(c - rlemax)
    r = rd(b, p, 1)
    if r is None: return None
    if r[0]:
        m = imtf(m)
    return m, r[1]

INS_BASE = [0, 1, 2, 3, 4, 5, 6, 8, 10, 14, 18, 26, 34, 50, 66, 98, 130, 194, 322, 578, 1090, 2114, 6210, 22594]
INS_EXTRA = [0, 0, 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7, 8, 9, 10, 12, 14, 24]
CP_BASE = [2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 18, 22, 30, 38, 54, 70, 102, 134, 198, 326, 582, 1094, 2118]
CP_EXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7, 8, 9, 10, 24]
INS_CELL = [0, 0, 0, 0, 8, 8, 0, 16, 8, 16, 16]
CP_CELL = [0, 8, 0, 8, 0, 8, 16, 0, 16, 8, 16]

def upper1(w, i):
    """uppercase the UTF-8 sequence at i (RFC 7932 8): returns its length."""
    c = w[i]
    if c < 0xc0:
        if 97 <= c <= 122:
            w[i] ^= 32
        return 1
    if c < 0xe0:
        if i + 1 < len(w):
            w[i + 1] ^= 32
        return 2
    if i + 2 < len(w):
        w[i + 2] ^= 5
    return 3

def transform(word, t):
    pre, ty, suf = TRANSFORMS[t]
    w = list(word)
    if 1 <= ty <= 9:
        w = w[:max(0, len(w) - ty)]
    elif 12 <= ty <= 20:
        w = w[ty - 11:]
    elif ty == 10 and w:
        upper1(w, 0)
    elif ty == 11:
        i = 0
        while i < len(w):
            i += upper1(w, i)
    return list(pre) + w + list(suf)

def decode(b, lim):
    r = window(b)
    if r is None: return None
    wbits, p = r
    st = dict(pos=p, out=[], dist=[4, 11, 15, 16], wsize=(1 << wbits) - 16)
    for _ in range(8 * len(b) + 1):
        r = metablock(b, lim, st)
        if r is None: return None
        if r:
            # padding up to the byte boundary must be zero
            q = st['pos']
            while q % 8:
                if not has(b, q, 1) or bit(b, q): return None
                q += 1
            return bytes(st['out'])
    return None

def window(b):
    r = rd(b, 0, 1)
    if r is None: return None
    if r[0] == 0: return 16, 1
    r = rd(b, 1, 3)
    if r is None: return None
    if r[0]: return 17 + r[0], 4
    r = rd(b, 4, 3)
    if r is None: return None
    if r[0] == 1: return None     # large window, not RFC 7932
    if r[0] == 0: return 17, 7
    return 8 + r[0], 7

def zero_to_byte(b, p):
    while p % 8:
        if not has(b, p, 1) or bit(b, p): return None
        p += 1
    return p

def metablock(b, lim, st):
    """one meta-block; True if it was the last."""
    p = st['pos']
    r = rd(b, p, 1)
    if r is None: return None
    last, p = r
    if last:
        r = rd(b, p, 1)
        if r is None: return None
        if r[0]:
            st['pos'] = r[1]
            return True
        p = r[1]
    r = rd(b, p, 2)
    if r is None: return None
    mn, p = r
    if mn == 3:
        # metadata
        r = rd(b, p, 1)
        if r is None or r[0]: return None
        r = rd(b, r[1], 2)
        if r is None: return None
        nb, p = r
        r = rd(b, p, 8 * nb)
        if r is None: return None
        skip, p = r
        if nb > 1 and skip >> (8 * (nb - 1)) == 0: return None
        if nb > 0: skip += 1
        p = zero_to_byte(b, p)
        if p is None: return None
        if not has(b, p, 8 * skip): return None
        st['pos'] = p + 8 * skip
        return bool(last)
    nib = mn + 4
    r = rd(b, p, 4 * nib)
    if r is None: return None
    mlen, p = r
    if nib > 4 and mlen >> (4 * (nib - 1)) == 0: return None
    mlen += 1
    if not last:
        r = rd(b, p, 1)
        if r is None: return None
        unc, p = r
        if unc:
            p = zero_to_byte(b, p)
            if p is None: return None
            if not has(b, p, 8 * mlen): return None
            if len(st['out']) + mlen > lim: return None
            st['out'] += list(b[p // 8: p // 8 + mlen])
            st['pos'] = p + 8 * mlen
            return False
    st['pos'] = p
    if compressed(b, lim, st, mlen) is None: return None
    return bool(last)

def compressed(b, lim, st, mlen):
    p = st['pos']
    cats = []
    for k in range(3):
        r = varlen8(b, p)
        if r is None: return None
        n, p = r
        n += 1
        if n >= 2:
            r = prefix_code(b, p, n + 2)
            if r is None: return None
            tc, p = r
            r = prefix_code(b, p, 26)
            if r is None: return None
            cc, p = r
            r = block_count(cc, b, p)
            if r is None: return None
            cnt, p = r
        else:
            tc = cc = (0, [])
            cnt = 16777216
        cats.append(dict(n=n, tc=tc, cc=cc, t=0, prev=1, cnt=cnt))
    r = rd(b, p, 6)
    if r is None: return None
    npostfix = r[0] & 3
    ndirect = (r[0] >> 2) << npostfix
    p = r[1]
    modes = []
    for _ in range(cats[0]['n']):
        r = rd(b, p, 2)
        if r is None: return None
        modes.append(r[0]); p = r[1]
    r = varlen8(b, p)
    if r is None: return None
    ntl, p = r[0] + 1, r[1]
    r = context_map(b, p, ntl, 64 * cats[0]['n'])
    if r is None: return None
    cmapl, p = r
    r = varlen8(b, p)
    if r is None: return None
    ntd, p = r[0] + 1, r[1]
    r = context_map(b, p, ntd, 4 * cats[2]['n'])
    if r is None: return None
    cmapd, p = r
    lt = []
    for _ in range(ntl):
        r = prefix_code(b, p, 256)
        if r is None: return None
        lt.append(r[0]); p = r[1]
    it = []
    for _ in range(cats[1]['n']):
        r = prefix_code(b, p, 704)
        if r is None: return None
        it.append(r[0]); p = r[1]
    dt = []
    for _ in range(ntd):
        r = prefix_code(b, p, 16 + ndirect + (48 << npostfix))
        if r is None: return None
        dt.append(r[0]); p = r[1]
    out = st['out']
    end = len(out) + mlen
    d = st['dist']

    def switch(c, p):
        if c['cnt'] == 0:
            r = hdecode(c['tc'], b, p)
            if r is None: return None
            s, p = r
            if s == 0: t = c['prev']
            elif s == 1: t = c['t'] + 1
            else: t = s - 2
            if t >= c['n']: t -= c['n']
            c['prev'] = c['t']; c['t'] = t
            r = block_count(c['cc'], b, p)
            if r is None: return None
            c['cnt'], p = r
        c['cnt'] -= 1
        return p

    for _ in range(mlen + 8 * len(b) + 1):
        if len(out) == end:
            st['pos'] = p
            return True
        p = switch(cats[1], p)
        if p is None: return None
        r = hdecode(it[cats[1]['t']], b, p)
        if r is None: return None
        cmd, p = r
        cell = cmd >> 6
        ic = INS_CELL[cell] + ((cmd >> 3) & 7)
        cc = CP_CELL[cell] + (cmd & 7)
        r = rd(b, p, INS_EXTRA[ic])
        if r is None: return None
        ins, p = INS_BASE[ic] + r[0], r[1]
        r = rd(b, p, CP_EXTRA[cc])
        if r is None: return None
        cpl, p = CP_BASE[cc] + r[0], r[1]
        if len(out) + ins > end: return None
        if len(out) + ins > lim: return None
        for _ in range(ins):
            p = switch(cats[0], p)
            if p is None: return None
            p1 = out[-1] if out else 0
            p2 = out[-2] if len(out) > 1 else 0
            m = modes[cats[0]['t']]
            ctx = LUT[512 * m + p1] | LUT[512 * m + 256 + p2]
            r = hdecode(lt[cmapl[64 * cats[0]['t'] + ctx]], b, p)
            if r is None: return None
            out.append(r[0]); p = r[1]
        if len(out) == end:
            st['pos'] = p
            return True
        if cmd < 128:
            dc = 0
        else:
            p = switch(cats[2], p)
            if p is None: return None
            ctx = min(cpl - 2, 3)
            r = hdecode(dt[cmapd[4 * cats[2]['t'] + ctx]], b, p)
            if r is None: return None
            dc, p = r
        if dc < 16:
            base = d[0] if (dc < 4 or dc >= 10) and dc != 1 else 0
            if dc < 4:
                dist = d[dc]
            else:
                j = 0 if dc < 10 else 1
                k = (dc - 4) % 6 if dc < 10 else (dc - 10)
                delta = [-1, 1, -2, 2, -3, 3][k]
                dist = d[j] + delta
            if dist <= 0: return None
        elif dc < 16 + ndirect:
            dist = dc - 15
        else:
            x = dc - ndirect - 16
            nb = 1 + (x >> (npostfix + 1))
            r = rd(b, p, nb)
            if r is None: return None
            hc = x >> npostfix
            lc = x & ((1 << npostfix) - 1)
            off = ((2 + (hc & 1)) << nb) - 4
            dist = ((off + r[0]) << npostfix) + lc + ndirect + 1
            p = r[1]
        maxd = min(st['wsize'], len(out))
        if dist <= maxd:
            if len(out) + cpl > end or len(out) + cpl > lim: return None
            for _ in range(cpl):
                out.append(out[len(out) - dist])
            if dc != 0:
                d[:] = [dist, d[0], d[1], d[2]]
        else:
            STATS['dict'] += 1
            if not ALLOW_DICT: return None
            if cpl < 4 or cpl > 24: return None
            wid = dist - maxd - 1
            nb = NDBITS[cpl]
            idx = wid & ((1 << nb) - 1)
            t = wid >> nb
            if t >= 121: return None
            o = DOFFSET[cpl] + idx * cpl
            w = transform(DICT[o:o + cpl], t)
            if len(out) + len(w) > end or len(out) + len(w) > lim: return None
            out += w
    return None
