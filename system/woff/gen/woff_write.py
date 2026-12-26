"""A WOFF 1.0 and WOFF 2.0 writer for TrueType fonts, written from the W3C recommendations
(there is no fontTools or woff2_compress here). WOFF2: glyf and loca transformed (triplet point
encoding, the seven streams, explicit bounding boxes only where needed, the overlap bitmap),
hmtx transformed when its left side bearings equal the glyphs' xMin; Brotli by node.

usage: python3 -I woff_write.py IN.ttf OUT.woff OUT.woff2"""
import struct, subprocess, sys, zlib
from woff_ref import KNOWN, u16, u32, csum
import compare


def woff1(f, mutate=None):
    """mutate (for fuzzing): bytes -> bytes, applied to each table before compression"""
    t = compare.tables(f)
    tags = sorted(t)
    n = len(tags)
    off = 44 + 20 * n
    dirs, body = [], bytearray()
    for tag in tags:
        d = t[tag]
        if mutate:
            d = mutate(d)
        z = zlib.compress(d, 9)
        c = z if len(z) < len(d) else d
        dirs.append(struct.pack('>4sIIII', tag, off + len(body), len(c), len(d), csum(d, tag == b'head')))
        body += c + b'\0' * (-len(c) % 4)
    total = 12 + 16 * n + sum(len(t[x]) + (-len(t[x]) % 4) for x in tags)
    length = off + len(body)
    head = struct.pack('>IIIHHIHHIIIII', 0x774F4646, u32(f, 0), length, n, 0, total, 1, 0, 0, 0, 0, 0, 0)
    return head + b''.join(dirs) + bytes(body)


def b128(v):
    out = [v & 0x7f]
    v >>= 7
    while v:
        out.append(0x80 | (v & 0x7f))
        v >>= 7
    return bytes(reversed(out))


def u255(v):
    if v < 253:
        return bytes([v])
    if v < 506:
        return bytes([255, v - 253])
    if v < 762:
        return bytes([254, v - 506])
    return bytes([253]) + struct.pack('>H', v)


def triplet(dx, dy, on):
    ax, ay = abs(dx), abs(dy)
    xs = 1 if dx >= 0 else 0
    ys = 2 if dy >= 0 else 0
    if dx == 0 and ay < 1280:
        f, d = ((ay >> 8) << 1) + (1 if dy >= 0 else 0), [ay & 255]
    elif dy == 0 and ax < 1280:
        f, d = 10 + ((ax >> 8) << 1) + xs, [ax & 255]
    elif 0 < ax < 65 and 0 < ay < 65:
        f, d = 20 + ((ax - 1) & 0x30) + (((ay - 1) & 0x30) >> 2) + xs + ys, [((ax - 1) & 15) << 4 | ((ay - 1) & 15)]
    elif 0 < ax < 769 and 0 < ay < 769:
        f, d = 84 + 12 * ((ax - 1) >> 8) + (((ay - 1) >> 8) << 2) + xs + ys, [(ax - 1) & 255, (ay - 1) & 255]
    elif ax < 4096 and ay < 4096:
        f, d = 120 + xs + ys, [ax >> 4, ((ax & 15) << 4) | (ay >> 8), ay & 255]
    else:
        f, d = 124 + xs + ys, [ax >> 8, ax & 255, ay >> 8, ay & 255]
    return (f | (0 if on else 0x80)), bytes(d)


def glyf_transform(t):
    gl = compare.glyphs(t)
    ng = len(gl)
    fmt = u16(t[b'head'], 50)
    nc, npt, fl, gs, cp, bbm, bbs, ins = (bytearray() for _ in range(8))
    bbm = bytearray(4 * ((ng + 31) // 32))
    ovl = bytearray(len(bbm))
    any_ovl = False
    for g, x in enumerate(gl):
        if x is None:
            nc += struct.pack('>h', 0)
            continue
        if x[0] == 'c':
            _, bb, comps, instr = x
            nc += struct.pack('>h', -1)
            for c in comps:
                cp += c
            if instr or any(u16(c, 0) & 0x100 for c in comps):
                gs += u255(len(instr))
                ins += instr
            bbm[g >> 3] |= 0x80 >> (g & 7)
            bbs += struct.pack('>hhhh', *bb)
            continue
        _, bb, ends, instr, pts, ov = x
        nc += struct.pack('>h', len(ends))
        prev = -1
        for e in ends:
            npt += u255(e - prev)
            prev = e
        px = py = 0
        for (x_, y_, on) in pts:
            f, d = triplet(x_ - px, y_ - py, on)
            fl.append(f)
            gs += d
            px, py = x_, y_
        gs += u255(len(instr))
        ins += instr
        calc = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        if tuple(bb) != calc:
            bbm[g >> 3] |= 0x80 >> (g & 7)
            bbs += struct.pack('>hhhh', *bb)
        if ov:
            any_ovl = True
            ovl[g >> 3] |= 0x80 >> (g & 7)
    bbox = bytes(bbm) + bytes(bbs)
    streams = [nc, npt, fl, gs, cp, bbox, ins]
    hdr = struct.pack('>HHHH', 0, 1 if any_ovl else 0, ng, fmt) + b''.join(struct.pack('>I', len(s)) for s in streams)
    out = hdr + b''.join(bytes(s) for s in streams)
    if any_ovl:
        out += bytes(ovl)
    xmins = [0 if x is None else x[1][0] for x in gl]
    return out, xmins


def hmtx_transform(t, xmins):
    ng = u16(t[b'maxp'], 4)
    nh = u16(t[b'hhea'], 34)
    h = t[b'hmtx']
    adv = [u16(h, 4 * i) for i in range(nh)]
    lsb = [struct.unpack_from('>h', h, 4 * i + 2)[0] for i in range(nh)]
    rest = [struct.unpack_from('>h', h, 4 * nh + 2 * i)[0] for i in range(ng - nh)]
    f = 0
    if lsb == xmins[:nh]:
        f |= 1
    if rest == xmins[nh:]:
        f |= 2
    if ng == nh and f & 1:
        f |= 2
    if not f:
        return None
    out = bytearray([f])
    for a in adv:
        out += struct.pack('>H', a)
    if not f & 1:
        for l in lsb:
            out += struct.pack('>h', l)
    if not f & 2:
        for l in rest:
            out += struct.pack('>h', l)
    return bytes(out)


def brotli(data):
    js = ("const z=require('zlib');const d=require('fs').readFileSync(0);"
          "process.stdout.write(z.brotliCompressSync(d,{params:{[z.constants.BROTLI_PARAM_QUALITY]:11,"
          "[z.constants.BROTLI_PARAM_LGWIN]:22,[z.constants.BROTLI_PARAM_MODE]:z.constants.BROTLI_MODE_FONT,"
          "[z.constants.BROTLI_PARAM_SIZE_HINT]:%d}}))" % len(data))
    return subprocess.run(['node', '-e', js], input=data, capture_output=True, check=True).stdout


def woff2(f, transform_hmtx=True, loca_after_glyf=False, mutate=None):
    """mutate (for fuzzing): bytes -> bytes of the same length, applied to the tables' data
    (transformed glyf included) before compression"""
    t = compare.tables(f)
    tags = sorted(t)
    if loca_after_glyf and b'loca' in tags:
        # WOFF 2.0 5.3: the reference encoder puts loca right after glyf in the directory
        tags.remove(b'loca')
        tags.insert(tags.index(b'glyf') + 1, b'loca')
    gt, xmins = glyf_transform(t)
    ht = hmtx_transform(t, xmins) if transform_hmtx else None
    dirs, data = bytearray(), bytearray()
    for tag in tags:
        d = t[tag]
        flag = KNOWN.index(tag) if tag in KNOWN else 63
        ent = bytearray()
        if tag == b'glyf':
            ent += bytes([flag]) + b128(len(d)) + b128(len(gt))
            data += gt
        elif tag == b'loca':
            ent += bytes([flag]) + b128(len(d)) + b128(0)
        elif tag == b'hmtx' and ht is not None:
            ent += bytes([flag | 0x40]) + b128(len(d)) + b128(len(ht))
            data += ht
        else:
            ent += bytes([flag]) + b128(len(d))
            data += d
        if flag == 63:
            ent = ent[:1] + tag + ent[1:]
        dirs += ent
    if mutate:
        data = mutate(bytes(data))
    comp = brotli(bytes(data))
    total = 12 + 16 * len(tags) + sum(len(t[x]) + (-len(t[x]) % 4) for x in tags)
    body = bytes(dirs) + comp
    length = 48 + len(body)
    length += -length % 4
    head = struct.pack('>IIIHHIIHHIIIII', 0x774F4632, u32(f, 0), length, len(tags), 0, total, len(comp), 1, 0,
                       0, 0, 0, 0, 0)
    out = head + body
    return out + b'\0' * (length - len(out))


if __name__ == '__main__':
    f = open(sys.argv[1], 'rb').read()
    open(sys.argv[2], 'wb').write(woff1(f))
    open(sys.argv[3], 'wb').write(woff2(f))
