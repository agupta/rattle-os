"""A small GIF writer for tests, written from the GIF89a specification independently of the
decoder: an LZW encoder (appendix F) with a chosen minimum code size, clear codes when the table
is full or never (a "deferred clear"), sub-blocks of a chosen size, interlacing (appendix E),
local and global colour tables, a frame placed on the screen, a graphic control extension with
transparency, and other extensions. `expect` gives the pixels the specification means."""
import struct

ADAM = [(0, 8), (4, 8), (2, 4), (1, 2)]   # appendix E: (first row, step) of the four passes


def lzw(indices, m, clear_full=True, clear_first=True):
    clear, end = 1 << m, (1 << m) + 1
    out = []                       # (code, size)
    def reset():
        return {(i,): i for i in range(clear)}, end + 1, m + 1
    table, nxt, size = reset()
    if clear_first:
        out.append((clear, size))
    w = ()
    for k in indices:
        assert k < clear
        wk = w + (k,)
        if wk in table:
            w = wk
            continue
        out.append((table[w], size))
        if nxt < 4096:
            table[wk] = nxt
            nxt += 1
            if nxt > (1 << size) and size < 12:
                size += 1
        elif clear_full:
            out.append((clear, size))
            table, nxt, size = reset()
        w = (k,)
    if w:
        out.append((table[w], size))
    out.append((end, size))
    bits, n, acc = bytearray(), 0, 0
    for c, s in out:
        acc |= c << n
        n += s
        while n >= 8:
            bits.append(acc & 255); acc >>= 8; n -= 8
    if n:
        bits.append(acc)
    return bytes(bits)


def subblocks(data, size=255):
    out = b''
    for i in range(0, len(data), size):
        part = data[i:i + size]
        out += bytes([len(part)]) + part
    return out + b'\0'


def table_bits(pal):
    n = len(pal) // 3
    k = 0
    while (2 << k) < n:
        k += 1
    return k, pal + bytes(3 * (2 << k) - len(pal))


def interlace_rows(w, h, idx):
    rows = [idx[y * w:(y + 1) * w] for y in range(h)]
    out = []
    for y0, dy in ADAM:
        for y in range(y0, h, dy):
            out += rows[y]
    return out


def make(sw, sh, fw, fh, idx, gpal=None, lpal=None, left=0, top=0, interlace=False, trans=None, m=None,
         clear_full=True, clear_first=True, sub=255, extra=b'', version=b'89a', more=b''):
    out = b'GIF' + version
    flags = 0
    gt = b''
    if gpal is not None:
        k, gt = table_bits(gpal)
        flags = 0x80 | (k << 4) | k
    out += struct.pack('<HHBBB', sw, sh, flags, 0, 0) + gt
    out += extra
    if trans is not None:
        out += b'\x21\xf9\x04' + bytes([1 | 8]) + struct.pack('<H', 10) + bytes([trans]) + b'\0'
    lflags = 0
    lt = b''
    if lpal is not None:
        k, lt = table_bits(lpal)
        lflags = 0x80 | k
    if interlace:
        lflags |= 0x40
    out += b'\x2c' + struct.pack('<HHHHB', left, top, fw, fh, lflags) + lt
    if m is None:
        m = max(2, max(idx).bit_length())
    data = interlace_rows(fw, fh, idx) if interlace else idx
    out += bytes([m]) + subblocks(lzw(data, m, clear_full, clear_first), sub)
    return out + more + b'\x3b'


def expect(sw, sh, fw, fh, idx, gpal=None, lpal=None, left=0, top=0, trans=None, **_):
    pal = lpal if lpal is not None else gpal
    px = []
    for y in range(sh):
        for x in range(sw):
            if left <= x < left + fw and top <= y < top + fh:
                v = idx[(y - top) * fw + x - left]
                if trans is not None and v == trans:
                    px.append(0)
                else:
                    r, g, b = pal[3 * v:3 * v + 3]
                    px.append(0xff000000 | r << 16 | g << 8 | b)
            else:
                px.append(0)
    return px
