"""Compares two sfnt fonts table by table: every table but glyf, loca and hmtx byte for byte
(head without checkSumAdjustment); glyf glyph by glyph by meaning (contour ends, instructions,
points with on-curve bits, bounding box; composite component records byte for byte); hmtx by
metrics. usage: compare(a, b) -> list of differences."""
import struct

def u16(b, i): return struct.unpack_from('>H', b, i)[0]
def u32(b, i): return struct.unpack_from('>I', b, i)[0]

def tables(f):
    n = u16(f, 4)
    t = {}
    for i in range(n):
        tag, ck, off, ln = struct.unpack_from('>4sIII', f, 12 + 16 * i)
        t[tag] = f[off:off + ln]
    return t

def glyphs(t):
    head, loca, glyf, maxp = t[b'head'], t[b'loca'], t[b'glyf'], t[b'maxp']
    ng = u16(maxp, 4)
    long_ = u16(head, 50) == 1
    offs = [(u32(loca, 4 * i) if long_ else 2 * u16(loca, 2 * i)) for i in range(ng + 1)]
    out = []
    for g in range(ng):
        d = glyf[offs[g]:offs[g + 1]]
        if not d:
            out.append(None); continue
        nc = struct.unpack_from('>h', d, 0)[0]
        bb = struct.unpack_from('>hhhh', d, 2)
        if nc < 0:
            # components: up to the end of the last one, then instructions
            p = 10; comps = []
            while True:
                fl = u16(d, p)
                n = 4 + (4 if fl & 1 else 2) + (2 if fl & 8 else 4 if fl & 0x40 else 8 if fl & 0x80 else 0)
                comps.append(d[p:p + n]); p += n
                if not fl & 0x20: break
            ins = b''
            if any(u16(c, 0) & 0x100 for c in comps):
                k = u16(d, p); ins = d[p + 2:p + 2 + k]
            # flag bits that only say how the record is written are kept: compare as bytes
            out.append(('c', bb, comps, ins)); continue
        ends = [u16(d, 10 + 2 * i) for i in range(nc)]
        p = 10 + 2 * nc
        k = u16(d, p); ins = d[p + 2:p + 2 + k]; p += 2 + k
        npts = ends[-1] + 1
        flags = []
        while len(flags) < npts:
            f = d[p]; p += 1
            flags.append(f)
            if f & 8:
                r = d[p]; p += 1
                flags += [f] * r
        flags = flags[:npts]
        def coords(p, short, same):
            v = 0; out = []
            for f in flags:
                if f & short:
                    dv = d[p]; p += 1
                    v += dv if f & same else -dv
                elif not f & same:
                    v += struct.unpack_from('>h', d, p)[0]; p += 2
                out.append(v)
            return out, p
        xs, p = coords(p, 2, 16)
        ys, p = coords(p, 4, 32)
        pts = [(x, y, f & 1) for x, y, f in zip(xs, ys, flags)]
        out.append(('s', bb, ends, ins, pts, bool(flags[0] & 0x40)))
    return out

def hmtx(t):
    ng = u16(t[b'maxp'], 4); nh = u16(t[b'hhea'], 34); h = t[b'hmtx']
    m = []
    for g in range(ng):
        a = u16(h, 4 * min(g, nh - 1))
        l = struct.unpack_from('>h', h, 4 * g + 2 if g < nh else 4 * nh + 2 * (g - nh))[0]
        m.append((a, l))
    return m

def compare(a, b):
    ta, tb = tables(a), tables(b)
    diffs = []
    if set(ta) != set(tb):
        diffs.append(('tags', sorted(set(ta) ^ set(tb))))
    for tag in sorted(set(ta) & set(tb)):
        if tag in (b'glyf', b'loca', b'hmtx', b'DSIG'):
            continue
        x, y = ta[tag], tb[tag]
        if tag == b'head':
            # checkSumAdjustment, and flags bit 11 ("losslessly modified", which WOFF2
            # encoders set)
            x, y = x[:8] + bytes([x[16] & ~8]) + x[12:16] + x[17:], y[:8] + bytes([y[16] & ~8]) + y[12:16] + y[17:]
        if x != y:
            diffs.append(('table', tag))
    if b'glyf' in ta and b'glyf' in tb:
        ga, gb = glyphs(ta), glyphs(tb)
        if len(ga) != len(gb):
            diffs.append(('glyph count', len(ga), len(gb)))
        for g, (x, y) in enumerate(zip(ga, gb)):
            if x != y:
                diffs.append(('glyph', g))
    if b'hmtx' in ta and b'hmtx' in tb and hmtx(ta) != hmtx(tb):
        diffs.append(('hmtx',))
    return diffs
