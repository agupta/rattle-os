"""A Python transliteration of specs/Inflate.antt and specs/Huffman.antt (the format as the
proofs state it), used by gen_tests.py to choose corrupted streams that the spec refuses, and to
compare the spec with zlib on many streams. Returns None where the spec gives None."""

LEN_BASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115,
            131, 163, 195, 227, 258]
LEN_EXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0]
DIST_BASE = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537,
             2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577]
DIST_EXTRA = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13]
CLEN_ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]


def bit(b, p):
    return (b[p // 8] >> (p % 8)) & 1 if p // 8 < len(b) else 0


def has(b, p, n):
    return p + n <= 8 * len(b)


def bits(b, p, n):
    return sum(bit(b, p + i) << i for i in range(n))


def code_bits(b, p, n):
    v = 0
    for i in range(n):
        v = 2 * v + bit(b, p + i)
    return v


def prefix_ok(lens):
    k = 0
    for l in range(1, 16):
        k = 2 * k + sum(1 for x in lens if x == l)
    return k <= 32768


def codes(lens):
    count = [0] * 16
    for x in lens:
        if x:
            count[x] += 1
    nxt = [0] * 16
    code = 0
    for l in range(1, 16):
        code = (code + count[l - 1]) << 1
        nxt[l] = code
    table = {}
    for s, x in enumerate(lens):
        if x:
            table.setdefault((x, nxt[x]), s)
            nxt[x] += 1
    return table


def decode(table, b, p):
    for l in range(1, 16):
        if not has(b, p, l):
            return None
        s = table.get((l, code_bits(b, p, l)))
        if s is not None:
            return s, p + l
    return None


def symbols(lim, lit, dist, b, pos, out):
    lt, dt = codes(lit), codes(dist)
    for _ in range(8 * len(b) + 1):
        r = decode(lt, b, pos)
        if r is None:
            return None
        s, pos = r
        if s < 256:
            if len(out) >= lim:
                return None
            out.append(s)
        elif s == 256:
            return pos, out
        else:
            if s >= 286 or not has(b, pos, LEN_EXTRA[s - 257]):
                return None
            e = LEN_EXTRA[s - 257]
            n = LEN_BASE[s - 257] + bits(b, pos, e)
            pos += e
            r = decode(dt, b, pos)
            if r is None:
                return None
            ds, pos = r
            if ds >= 30 or not has(b, pos, DIST_EXTRA[ds]):
                return None
            e = DIST_EXTRA[ds]
            d = DIST_BASE[ds] + bits(b, pos, e)
            pos += e
            if not (d <= len(out) and len(out) + n <= lim):
                return None
            for _ in range(n):
                out.append(out[len(out) - d])
    return None


def coded(lim, lit, dist, b, pos, out):
    if not (prefix_ok(lit) and prefix_ok(dist)):
        return None
    return symbols(lim, lit, dist, b, pos, out)


def stored(lim, b, pos, out):
    q = (pos + 7) // 8
    if q + 4 > len(b):
        return None
    n = b[q] + 256 * b[q + 1]
    nn = b[q + 2] + 256 * b[q + 3]
    if n + nn == 65535 and q + 4 + n <= len(b) and len(out) + n <= lim:
        return 8 * (q + 4 + n), out + list(b[q + 4:q + 4 + n])
    return None


def dynamic(lim, b, pos, out):
    if not has(b, pos, 14):
        return None
    hlit, hdist, hclen = bits(b, pos, 5) + 257, bits(b, pos + 5, 5) + 1, bits(b, pos + 10, 4) + 4
    if not (hlit <= 286 and has(b, pos + 14, 3 * hclen)):
        return None
    cl = [0] * 19
    for j in range(hclen):
        cl[CLEN_ORDER[j]] = bits(b, pos + 14 + 3 * j, 3)
    if not prefix_ok(cl):
        return None
    ct = codes(cl)
    n = hlit + hdist
    p = pos + 14 + 3 * hclen
    ls = []
    for _ in range(8 * len(b) + 1):
        if n <= len(ls):
            break
        r = decode(ct, b, p)
        if r is None:
            return None
        s, p = r
        if s < 16:
            ls.append(s)
            continue
        if s == 16:
            if not (ls and has(b, p, 2)):
                return None
            c, v, p = 3 + bits(b, p, 2), ls[-1], p + 2
        elif s == 17:
            if not has(b, p, 3):
                return None
            c, v, p = 3 + bits(b, p, 3), 0, p + 3
        else:
            if not has(b, p, 7):
                return None
            c, v, p = 11 + bits(b, p, 7), 0, p + 7
        if len(ls) + c > n:
            return None
        ls += [v] * c
    else:
        return None
    return coded(lim, ls[:hlit], ls[hlit:], b, p, out)


FIXED_LIT = [8] * 144 + [9] * 112 + [7] * 24 + [8] * 8
FIXED_DIST = [5] * 32


def inflate_at(lim, b, p):
    if not (len(b) < 2 ** 32 and p <= 8 * len(b)):
        return None
    pos, out = p, []
    for _ in range(8 * len(b) + 1):
        if not has(b, pos, 3):
            return None
        last, t = bit(b, pos), bits(b, pos + 1, 2)
        pos += 3
        if t == 0:
            r = stored(lim, b, pos, out)
        elif t == 1:
            r = coded(lim, FIXED_LIT, FIXED_DIST, b, pos, out)
        elif t == 2:
            r = dynamic(lim, b, pos, out)
        else:
            r = None
        if r is None:
            return None
        pos, out = r
        if last == 1:
            return pos, bytes(out)
    return None


def inflate(lim, b):
    r = inflate_at(lim, b, 0)
    return None if r is None else r[1]
