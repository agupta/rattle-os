"""A reference WOFF 1.0 / WOFF 2.0 decoder in Python, a line-by-line model of specs/Woff.antt and
specs/Glyf.antt (which were written from the W3C recommendations), so the crate can be compared
with it byte for byte on random and mutated files. zlib comes from Python, Brotli from node.

decode(bytes, lim) -> sfnt bytes or None."""
import struct, subprocess, zlib

KNOWN = [b'cmap', b'head', b'hhea', b'hmtx', b'maxp', b'name', b'OS/2', b'post', b'cvt ', b'fpgm', b'glyf',
         b'loca', b'prep', b'CFF ', b'VORG', b'EBDT', b'EBLC', b'gasp', b'hdmx', b'kern', b'LTSH', b'PCLT',
         b'VDMX', b'vhea', b'vmtx', b'BASE', b'GDEF', b'GPOS', b'GSUB', b'EBSC', b'JSTF', b'MATH', b'CBDT',
         b'CBLC', b'COLR', b'CPAL', b'SVG ', b'sbix', b'acnt', b'avar', b'bdat', b'bloc', b'bsln', b'cvar',
         b'fdsc', b'feat', b'fmtx', b'fvar', b'gvar', b'hsty', b'just', b'lcar', b'mort', b'morx', b'opbd',
         b'prop', b'trak', b'Zapf', b'Silf', b'Glat', b'Gloc', b'Feat', b'Sill']
assert len(KNOWN) == 63
KNOWN = [struct.unpack('>I', k)[0] for k in KNOWN]
GLYF, LOCA, HMTX, HEAD, HHEA, MAXP = (struct.unpack('>I', t)[0] for t in
                                      (b'glyf', b'loca', b'hmtx', b'head', b'hhea', b'maxp'))
BROTLI = None  # a function (bytes, lim) -> bytes or None; node by default


def node_brotli(data, lim):
    js = ("const z=require('zlib');const d=require('fs').readFileSync(0);"
          "try{const o=z.brotliDecompressSync(d,{maxOutputLength:%d});"
          "if(o.length>%d)process.exit(1);process.stdout.write(o)}catch(e){process.exit(1)}" % (max(lim, 1), lim))
    p = subprocess.run(['node', '-e', js], input=data, capture_output=True)
    return p.stdout if p.returncode == 0 else None


def u8(b, i): return b[i] if i < len(b) else 0
def u16(b, i): return u8(b, i) * 256 + u8(b, i + 1)
def u32(b, i): return u16(b, i) * 65536 + u16(b, i + 2)
def be16(v): return bytes([v // 256 % 256, v % 256])
def be32(v): return bytes([v >> 24 & 255, v >> 16 & 255, v >> 8 & 255, v & 255])
def pad4(b): return b + b'\0' * (-len(b) % 4)


class Fail(Exception):
    pass


def need(c):
    if not c:
        raise Fail


def csum(t, head=False):
    t = pad4(t)
    s = 0
    for j in range(len(t) // 4):
        if head and j == 2:
            continue
        s = (s + u32(t, 4 * j)) % (1 << 32)
    return s


def dir_ok(b):
    if len(b) < 12 or u32(b, 0) not in (0x10000, 0x74727565):
        return False
    n = u16(b, 4)
    if 12 + 16 * n > len(b):
        return False
    for i in range(n):
        r = 12 + 16 * i
        tag, ck, off, ln = u32(b, r), u32(b, r + 4), u32(b, r + 8), u32(b, r + 12)
        if off + ln > len(b) or csum(b[off:off + ln], tag == HEAD) != ck:
            return False
    return True


def order_ok(b):
    prev = 0
    for i in range(u16(b, 4)):
        tag = u32(b, 12 + 16 * i)
        if tag < prev or u32(b, 12 + 16 * i + 8) % 4:
            return False
        prev = tag + 1
    return True


def flog(n):
    k = 16
    while k > 0 and 2 ** k > n:
        k -= 1
    return k


def order(tags):
    """the indices of the tags in ascending order (selection, the first of equal tags)"""
    prev, ord_ = 0, []
    for _ in tags:
        bi, bt = 0, 1 << 32
        for j, t in enumerate(tags):
            if prev <= t < bt:
                bi, bt = j, t
        need(bt < 1 << 32)
        ord_.append(bi)
        prev = bt + 1
    return ord_


def finish(lim, flavor, tags, ds):
    n = len(tags)
    o = order(tags)
    tags, ds = [tags[i] for i in o], [ds[i] for i in o]
    sr = 16 * 2 ** flog(n)
    out = be32(flavor) + be16(n) + be16(sr) + be16(flog(n)) + be16(max(0, 16 * n - sr))
    base = 12 + 16 * n
    recs, body = b'', b''
    for tag, d in zip(tags, ds):
        need(len(d) < 1 << 32)
        recs += be32(tag) + be32(csum(d, tag == HEAD)) + be32(base + len(body)) + be32(len(d))
        body += pad4(d)
    s = out + recs + body
    need(len(s) <= lim and dir_ok(s) and order_ok(s))
    return s


def zlib_data(d, lim):
    o = zlib.decompressobj()
    try:
        out = o.decompress(d)
    except zlib.error:
        return None
    if not o.eof or o.unused_data or len(out) > lim:
        return None
    return out


def woff1(lim, t):
    n = u16(t, 12)
    need(44 <= len(t) and u32(t, 8) == len(t) and 0 < n <= 4096 and u16(t, 14) == 0 and 44 + 20 * n <= len(t))
    tags, tabs = [], []
    for k in range(n):
        tag, off, cl, ol = (u32(t, 44 + 20 * k + 4 * j) for j in range(4))
        need(off + cl <= len(t) and cl <= ol and ol <= lim)
        d = t[off:off + cl]
        if cl != ol:
            d = zlib_data(d, ol)
            need(d is not None and len(d) == ol)
        tags.append(tag); tabs.append(d)
    return finish(lim, u32(t, 4), tags, tabs)


def base128(t, e, p):
    need(u8(t, p) != 128)
    v = 0
    for _ in range(5):
        need(p < e and v < 33554432)
        c = u8(t, p); p += 1
        v = v * 128 + (c & 127)
        if c < 128:
            return v, p
    raise Fail


def u255(t, e, p):
    need(p < e)
    c = u8(t, p)
    if c == 253:
        need(p + 3 <= e); return u16(t, p + 1), p + 3
    if c == 255:
        need(p + 2 <= e); return 253 + u8(t, p + 1), p + 2
    if c == 254:
        need(p + 2 <= e); return 506 + u8(t, p + 1), p + 2
    return c, p + 1


def nbytes(f): return 1 if f < 84 else 2 if f < 120 else 3 if f < 124 else 4


def xmag(f, d0, d1, d2):
    if f < 10: return 0
    if f < 20: return (f - 10) // 2 * 256 + d0
    if f < 84: return 1 + (f - 20) // 16 * 16 + d0 // 16
    if f < 120: return 1 + (f - 84) // 12 * 256 + d0
    if f < 124: return d0 * 16 + d1 // 16
    return d0 * 256 + d1


def ymag(f, d0, d1, d2, d3):
    if f < 10: return f // 2 * 256 + d0
    if f < 20: return 0
    if f < 84: return 1 + (f - 20) // 4 % 4 * 16 + d0 % 16
    if f < 120: return 1 + (f - 84) % 12 // 4 * 256 + d1
    if f < 124: return d1 % 16 * 256 + d2
    return d2 * 256 + d3


def xneg(f): return f % 2 == 0
def yneg(f): return f % 2 == 0 if f < 10 else f // 2 % 2 == 0
def fits16(neg, m): return m <= 32768 if neg else m <= 32767
def enc16(neg, m): return 65536 - m if neg and m > 0 else m


def moved(v, neg, m):
    r = v - m if neg else v + m
    need(0 <= r <= 65535)
    return r


def bit_of(t, a, g): return u8(t, a + g // 8) >> (7 - g % 8) & 1 == 1


def glyf_rec(lim, t):
    need(len(t) >= 36 and u16(t, 0) == 0 and u16(t, 2) <= 1)
    ng, fmt, ov = u16(t, 4), u16(t, 6), u16(t, 2) == 1
    bml = 4 * ((ng + 31) // 32)
    s = [36]
    for k in range(7):
        s.append(s[-1] + u32(t, 8 + 4 * k))
    need(s[7] + (bml if ov else 0) <= len(t) and bml <= u32(t, 28))
    nce, (np_, npe), (fl, fle), (gs, gse), (cp, cpe) = s[1], s[1:3], s[2:4], s[3:5], s[4:6]
    bm, bb, bbe, ins, inse, ovb = s[5], s[5] + bml, s[6], s[6], s[7], s[7]
    nc = 36
    out, loca, xm = b'', [], []

    def bb8(p):
        need(p + 8 <= bbe)
        return t[p:p + 8], p + 8

    def put(r, xmin):
        nonlocal out
        r = pad4(r)
        need(len(out) + len(r) <= lim)
        out += r
        xm.append(xmin)

    for g in range(ng):
        need(nc + 2 <= nce)
        hasbb = bit_of(t, bm, g)
        n = u16(t, nc)
        nc += 2
        loca.append(len(out))
        if n == 0:
            need(not hasbb)
            xm.append(0)
        elif n < 32768:
            ends, tot = b'', 0
            for _ in range(n):
                v, np_ = u255(t, npe, np_)
                need(v > 0 and tot + v <= 65535)
                ends += be16(tot + v - 1)
                tot += v
            ovg = ov and bit_of(t, ovb, g)
            x = y = 32768
            mnx = mny = 65535
            mxx = mxy = 0
            flags, xs, ys = b'', b'', b''
            for k in range(tot):
                fb = u8(t, fl)
                f = fb % 128
                need(fl < fle and gs + nbytes(f) <= gse)
                d = [u8(t, gs + j) for j in range(4)]
                xmg, ymg = xmag(f, *d[:3]), ymag(f, *d)
                x, y = moved(x, xneg(f), xmg), moved(y, yneg(f), ymg)
                need(fits16(xneg(f), xmg) and fits16(yneg(f), ymg))
                fl += 1; gs += nbytes(f)
                mnx, mny, mxx, mxy = min(mnx, x), min(mny, y), max(mxx, x), max(mxy, y)
                flags += bytes([(1 if fb < 128 else 0) + (64 if ovg and k == 0 else 0)])
                xs += be16(enc16(xneg(f), xmg)); ys += be16(enc16(yneg(f), ymg))
            il, gs = u255(t, gse, gs)
            need(ins + il <= inse)
            if hasbb:
                bx, bb = bb8(bb)
            else:
                bx = b''.join(be16((v + 32768) % 65536) for v in (mnx, mny, mxx, mxy))
            r = be16(n) + bx + ends + be16(il) + t[ins:ins + il] + flags + xs + ys
            ins += il
            put(r, u16(bx, 0))
        elif n == 65535:
            need(hasbb)
            bx, bb = bb8(bb)
            comps, have, more = b'', False, True
            while more:
                f = u16(t, cp)
                need(cp + 2 <= cpe)
                cs = 2 + (4 if f % 2 else 2) + (2 if f & 8 else 4 if f & 64 else 8 if f & 128 else 0)
                need(cp + 2 + cs <= cpe)
                comps += t[cp:cp + 2 + cs]
                cp += 2 + cs
                have = have or bool(f & 256)
                more = bool(f & 32)
            r = be16(65535) + bx + comps
            if have:
                il, gs = u255(t, gse, gs)
                need(ins + il <= inse)
                r += be16(il) + t[ins:ins + il]
                ins += il
            put(r, u16(bx, 0))
        else:
            raise Fail
    loca.append(len(out))
    if fmt == 0:
        need(len(out) < 131072)
        return out, b''.join(be16(o // 2) for o in loca), xm, 0
    need(fmt == 1)
    return out, b''.join(be32(o) for o in loca), xm, 1


def hmtx_rec(t, nhm, ng, xm):
    f = u8(t, 0)
    need(len(t) > 0 and 0 < f < 4 and 0 < nhm <= ng)
    need(len(t) == 1 + 2 * nhm + (0 if f % 2 else 2 * nhm) + (0 if f // 2 else 2 * (ng - nhm)))
    x = lambda g: xm[g] if g < len(xm) else 0
    out = b''
    for g in range(ng):
        if g < nhm:
            out += be16(u16(t, 1 + 2 * g)) + be16(x(g) if f % 2 else u16(t, 1 + 2 * nhm + 2 * g))
        else:
            out += be16(x(g) if f // 2 else u16(t, 1 + 2 * nhm + (0 if f % 2 else 2 * nhm) + 2 * (g - nhm)))
    return out


def woff2(lim, t):
    n = u16(t, 12)
    need(len(t) >= 48 and u32(t, 4) != 0x74746366 and u32(t, 8) == len(t) and 0 < n <= 4096 and u16(t, 14) == 0)
    p, es = 48, []
    for _ in range(n):
        need(p < len(t))
        fb = u8(t, p)
        if fb % 64 == 63:
            need(p + 5 <= len(t)); tag, q = u32(t, p + 1), p + 5
        else:
            tag, q = KNOWN[fb % 64], p + 1
        v = fb // 64
        if tag in (GLYF, LOCA):
            need(v in (0, 3)); tr = v == 0
        else:
            need(v == 0 or (tag == HMTX and v == 1)); tr = v != 0
        ol, q = base128(t, len(t), q)
        tl = ol
        if tr:
            tl, q = base128(t, len(t), q)
        es.append((tag, tr, ol, tl))
        p = q
    tot = sum(e[3] for e in es)
    tc = u32(t, 20)
    need(p + tc <= len(t) and tot <= lim)
    d = (BROTLI or node_brotli)(t[p:p + tc], tot)
    need(d is not None and len(d) == tot)
    ds, off = [], 0
    for e in es:
        ds.append(d[off:off + e[3]]); off += e[3]
    tags = [e[0] for e in es]
    idx = lambda tag: tags.index(tag) if tag in tags else len(tags)
    tr = lambda i: es[i][1] if i < len(es) else False
    gi, li = idx(GLYF), idx(LOCA)
    xm = []
    if gi < len(es) or li < len(es):
        need(gi < len(es) and li < len(es) and tr(gi) == tr(li))
        if tr(gi):
            hi = idx(HEAD)
            need(es[li][3] == 0 and hi < len(es) and len(ds[gi]) < 1 << 32)
            g, l, xm, fmt = glyf_rec(lim, ds[gi])
            need(len(ds[hi]) >= 54 and u16(ds[hi], 50) == fmt)
            ds[gi], ds[li] = g, l
    hi = idx(HMTX)
    if hi < len(es) and tr(hi):
        hh, mx = idx(HHEA), idx(MAXP)
        need(hh < len(es) and mx < len(es) and len(ds[hh]) >= 36 and len(ds[mx]) >= 6 and len(xm) == u16(ds[mx], 4))
        ds[hi] = hmtx_rec(ds[hi], u16(ds[hh], 34), u16(ds[mx], 4), xm)
    return finish(lim, u32(t, 4), tags, ds)


def decode(t, lim=1 << 26):
    try:
        need(4 <= len(t) < 1 << 32)
        if u32(t, 0) == 0x774F4646:
            return woff1(lim, t)
        if u32(t, 0) == 0x774F4632:
            return woff2(lim, t)
        return None
    except Fail:
        return None
