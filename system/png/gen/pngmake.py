"""A small PNG writer for tests: any colour type at 8 bits, a chosen filter for each row, and
extra chunks. It filters with its own code from the PNG specification (9.2), so the decoder is
checked against data made independently of it."""
import struct, zlib

SIG = bytes([137, 80, 78, 71, 13, 10, 26, 10])
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def chunk(t, d):
    return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def filt(ft, row, prev, bpp):
    out = []
    for x, v in enumerate(row):
        a = row[x - bpp] if x >= bpp else 0
        b = prev[x]
        c = prev[x - bpp] if x >= bpp else 0
        pred = [0, a, b, (a + b) // 2, paeth(a, b, c)][ft]
        out.append((v - pred) % 256)
    return out


def raw_data(w, h, ct, samples, filters):
    bpp = CHANNELS[ct]
    rb = w * bpp
    prev = [0] * rb
    out = bytearray()
    for y in range(h):
        row = samples[y * rb:(y + 1) * rb]
        ft = filters[y % len(filters)]
        out.append(ft)
        out += bytes(filt(ft, row, prev, bpp))
        prev = row
    return bytes(out)


def make(w, h, ct, samples, filters=(0,), plte=None, trns=None, idat_parts=1, extra=(), level=6,
         depth=8, interlace=0):
    ihdr = struct.pack('>IIBBBBB', w, h, depth, ct, 0, 0, interlace)
    z = zlib.compress(raw_data(w, h, ct, samples, filters), level)
    out = SIG + chunk(b'IHDR', ihdr)
    for t, d in extra:
        out += chunk(t, d)
    if plte is not None:
        out += chunk(b'PLTE', plte)
    if trns is not None:
        out += chunk(b'tRNS', trns)
    n = max(1, len(z) // idat_parts)
    parts = [z[i:i + n] for i in range(0, len(z), n)] if idat_parts > 1 else [z]
    for p in parts:
        out += chunk(b'IDAT', p)
    return out + chunk(b'IEND', b'')


def expect(w, h, ct, samples, plte=None, trns=None):
    """The pixels 0xAARRGGBB the specification gives (11.3.2.1 for tRNS)."""
    c = CHANNELS[ct]
    px = []
    for i in range(w * h):
        s = samples[i * c:(i + 1) * c]
        if ct == 0:
            a = 0 if trns is not None and struct.unpack('>H', trns)[0] == s[0] else 255
            r = g = b = s[0]
        elif ct == 2:
            a = 0 if trns is not None and list(struct.unpack('>HHH', trns)) == list(s) else 255
            r, g, b = s
        elif ct == 3:
            r, g, b = plte[3 * s[0]:3 * s[0] + 3]
            a = trns[s[0]] if trns is not None and s[0] < len(trns) else 255
        elif ct == 4:
            r = g = b = s[0]
            a = s[1]
        else:
            r, g, b, a = s
        px.append(a << 24 | r << 16 | g << 8 | b)
    return px


def blend(p, bg):
    a = p >> 24
    out = 0
    for k in (16, 8, 0):
        f, g = p >> k & 255, bg >> k & 255
        out |= ((f * a + g * (255 - a) + 127) // 255) << k
    return out
