"""A small progressive JPEG writer, for the tests: it takes a baseline file (written by Pillow),
reads its quantised coefficients with the transliteration of the spec (jpegspec.py), and writes
them again as a progressive file (SOF2) with a given scan script, so that the tests cover scan
scripts Pillow cannot write: DC scans of one component, several DC and AC refinements, other
band splits, restart intervals changed between scans (DRI), and Huffman tables redefined for every
scan (each scan's tables are optimal for it, T.81 Annex K.2, as the IJG library builds them). The
entropy coding follows the IJG library's encoder (jcphuff.c), including its EOB runs and the
buffered correction bits of AC refinement scans. The coefficients are those of the baseline file,
so the image is the same: Pillow decodes both files alike."""
import struct
import jpegspec


def segments(b):
    """(marker, bytes of the whole segment) for each marker segment before SOS."""
    out, p = [], 2
    while True:
        while b[p] == 255 and b[p + 1] == 255:
            p += 1
        m = b[p + 1]
        n = struct.unpack('>H', b[p + 2:p + 4])[0]
        out.append((m, b[p:p + 2 + n]))
        if m == 218:
            return out
        p += 2 + n


def coefficients(b):
    """The frame (jpegspec's dict) and every quantised coefficient, 64 to a block, zig-zag order,
    blocks in the order of a baseline scan."""
    w = jpegspec.header(b)
    fr = jpegspec.frame_of(b, w)
    x = jpegspec.ecs(b, w['pos'] + 4 + 2 * jpegspec.nf(b, w))
    return fr, jpegspec.blks(b, fr, x['bytes'], x['cuts'])


def huffman_table(freq):
    """BITS (16 counts) and HUFFVAL from symbol frequencies (Annex K.2, jpeg_gen_optimal_table)."""
    freq = list(freq) + [1]          # symbol 256 reserves the all-ones code
    codesize = [0] * 257
    others = [-1] * 257
    while True:
        c1 = c2 = -1
        v = 1 << 60
        for i in range(257):
            if freq[i] and freq[i] <= v:
                v, c1 = freq[i], i
        v = 1 << 60
        for i in range(257):
            if freq[i] and freq[i] <= v and i != c1:
                v, c2 = freq[i], i
        if c2 < 0:
            break
        freq[c1] += freq[c2]
        freq[c2] = 0
        codesize[c1] += 1
        while others[c1] >= 0:
            c1 = others[c1]
            codesize[c1] += 1
        others[c1] = c2
        codesize[c2] += 1
        while others[c2] >= 0:
            c2 = others[c2]
            codesize[c2] += 1
    bits = [0] * 33
    for i in range(257):
        if codesize[i]:
            bits[codesize[i]] += 1
    for i in range(32, 16, -1):      # K.2, Figure K.3: no code longer than 16 bits
        while bits[i] > 0:
            j = i - 2
            while bits[j] == 0:
                j -= 1
            bits[i] -= 2
            bits[i - 1] += 1
            bits[j + 1] += 2
            bits[j] -= 1
    i = 16
    while bits[i] == 0:
        i -= 1
    bits[i] -= 1                     # take the reserved code away
    vals = [s for l in range(1, 33) for s in range(256) if codesize[s] == l]
    return bits[1:17], vals


def codes_of(bits, vals):
    """symbol -> (code, length), as Annex C assigns them."""
    out, code, k = {}, 0, 0
    for l in range(1, 17):
        for _ in range(bits[l - 1]):
            out[vals[k]] = (code, l)
            code += 1
            k += 1
        code <<= 1
    return out


def nbits(v):
    return abs(v).bit_length()


class Scan:
    """One scan's symbols and bits, before the Huffman tables are known: a list of events
    ('dc', table, symbol), ('ac', symbol), ('bits', value, n), ('rst',)."""

    def __init__(self):
        self.ev = []
        self.eobrun = 0
        self.be = []                 # correction bits buffered with an EOB run

    def bits(self, v, n):
        if n:
            self.ev.append(('bits', v & ((1 << n) - 1), n))

    def flush_eob(self):
        if self.eobrun:
            r = self.eobrun.bit_length() - 1
            self.ev.append(('ac', r << 4))
            self.bits(self.eobrun, r)
            self.eobrun = 0
            for x in self.be:
                self.bits(x, 1)
            self.be = []


def encode_scan(fr, cs, comps, ss, se, ah, al, ri):
    sc = Scan()
    nf = fr['nf']
    if len(comps) == 1:
        c = comps[0]
        cw, ch = jpegspec.comp_w(fr, c), jpegspec.comp_h(fr, c)
        units = [(c, jpegspec.bindex(fr, c, n % cw, n // cw)) for n in range(cw * ch)]
        upm = 1
    else:
        assert comps == list(range(nf))
        units = [(jpegspec.comp_of(fr, n % fr['bpm']), n) for n in range(jpegspec.blocks(fr))]
        upm = fr['bpm']
    preds = [0, 0, 0]
    for n, (c, i) in enumerate(units):
        if ri and n % upm == 0 and n > 0 and (n // upm) % ri == 0:
            sc.flush_eob()
            sc.ev.append(('rst',))
            preds = [0, 0, 0]
        blk = cs[64 * i:64 * i + 64]
        if ss == 0 and ah == 0:                  # DC first: the arithmetic shift of the IJG library
            v = blk[0] >> al
            d = v - preds[c]
            preds[c] = v
            sc.ev.append(('dc', c, nbits(d)))
            sc.bits(d if d >= 0 else d - 1, nbits(d))
        elif ss == 0:                            # DC refinement: bit Al
            sc.bits(blk[0] >> al, 1)
        elif ah == 0:                            # AC first
            r = 0
            for k in range(ss, se + 1):
                v = blk[k]
                t = (abs(v) >> al) * (1 if v >= 0 else -1)
                if t == 0:
                    r += 1
                    continue
                sc.flush_eob()
                while r > 15:
                    sc.ev.append(('ac', 0xF0))
                    r -= 16
                sc.ev.append(('ac', (r << 4) | nbits(t)))
                sc.bits(t if t >= 0 else t - 1, nbits(t))
                r = 0
            if r > 0:
                sc.eobrun += 1
                if sc.eobrun == 0x7FFF:
                    sc.flush_eob()
        else:                                    # AC refinement (jcphuff.c encode_mcu_AC_refine)
            absv = [abs(blk[k]) >> al for k in range(64)]
            eob = 0
            for k in range(ss, se + 1):
                if absv[k] == 1:
                    eob = k
            r, br = 0, []
            for k in range(ss, se + 1):
                t = absv[k]
                if t == 0:
                    r += 1
                    continue
                while r > 15 and k <= eob:
                    sc.flush_eob()
                    sc.ev.append(('ac', 0xF0))
                    r -= 16
                    for x in br:
                        sc.bits(x, 1)
                    br = []
                if t > 1:
                    br.append(t & 1)
                    continue
                sc.flush_eob()
                sc.ev.append(('ac', (r << 4) | 1))
                sc.bits(0 if blk[k] < 0 else 1, 1)
                for x in br:
                    sc.bits(x, 1)
                br, r = [], 0
            if r > 0 or br:
                sc.eobrun += 1
                sc.be += br
                if sc.eobrun == 0x7FFF or len(sc.be) > 937:
                    sc.flush_eob()
    sc.flush_eob()
    return sc


def write_scan(sc, comps, ss, se, ah, al):
    """The DHT segment(s), SOS and entropy-coded data of a scan."""
    out = b''
    dc_freq = {c: [0] * 256 for c in comps}
    ac_freq = [0] * 256
    for e in sc.ev:
        if e[0] == 'dc':
            dc_freq[e[1]][e[2]] += 1
        elif e[0] == 'ac':
            ac_freq[e[1]] += 1
    tables = {}
    dht = b''
    if ss == 0 and ah == 0:
        for c in comps:
            bits, vals = huffman_table(dc_freq[c])
            tables[('dc', c)] = codes_of(bits, vals)
            dht += bytes([c]) + bytes(bits) + bytes(vals)
    if ss != 0:
        bits, vals = huffman_table(ac_freq)
        tables['ac'] = codes_of(bits, vals)
        dht += bytes([0x10]) + bytes(bits) + bytes(vals)
    if dht:
        out += b'\xff\xc4' + struct.pack('>H', 2 + len(dht)) + dht
    sos = bytes([len(comps)])
    for c in comps:
        sos += bytes([CIDS[c], (c << 4) | 0])
    sos += bytes([ss, se, (ah << 4) | al])
    out += b'\xff\xda' + struct.pack('>H', 2 + len(sos)) + sos
    data, acc, n, rst = bytearray(), 0, 0, 0

    def put(v, k):
        nonlocal acc, n
        acc = (acc << k) | v
        n += k
        while n >= 8:
            byte = (acc >> (n - 8)) & 255
            data.append(byte)
            if byte == 255:
                data.append(0)
            n -= 8
        acc &= (1 << n) - 1

    def pad():
        nonlocal n
        if n:
            put((1 << (8 - n)) - 1, 8 - n)

    for e in sc.ev:
        if e[0] == 'dc':
            put(*tables[('dc', e[1])][e[2]])
        elif e[0] == 'ac':
            put(*tables['ac'][e[1]])
        elif e[0] == 'bits':
            put(e[1], e[2])
        else:
            pad()
            data += bytes([255, 208 + rst])
            rst = (rst + 1) % 8
    pad()
    return out + bytes(data)


CIDS = [1, 2, 3]


def progressive(base, script):
    """The progressive file with the coefficients of baseline file `base`; `script` lists the scans
    as (components, Ss, Se, Ah, Al, restart interval)."""
    fr, cs = coefficients(base)
    segs = segments(base)
    out = b'\xff\xd8'
    for m, s in segs:
        if m in (0xe0, 0xdb):
            out += s
        elif m == 0xc0:
            out += b'\xff\xc2' + s[2:]
            CIDS[:] = [s[10 + 3 * i] for i in range(fr['nf'])]
    ri = 0
    for comps, ss, se, ah, al, r in script:
        if r != ri:
            out += b'\xff\xdd\x00\x04' + struct.pack('>H', r)
            ri = r
        out += write_scan(encode_scan(fr, cs, comps, ss, se, ah, al, ri), comps, ss, se, ah, al)
    return out + b'\xff\xd9'
