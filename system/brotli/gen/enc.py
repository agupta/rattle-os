"""A random Brotli stream writer, written from RFC 7932 apart from the decoder model: it picks
the output and its commands at random, then writes a valid stream for them that uses every part
of the format the reference encoder rarely or never uses: several block types in all three
categories with switches, the four context modes, context maps with zero runs and the
move-to-front transform, NPOSTFIX and NDIRECT, all distance code kinds (the last distances with
their deltas, direct codes, the far ones), implicit distance 0, static dictionary references with
any of the 121 transforms, simple prefix codes of 1 to 4 symbols (both tree shapes), complex ones
with repeat codes chained, uncompressed, metadata and empty last meta-blocks, every window size.

stream(seed) -> (bytes, expected output). Run as a script to check node and the model agree."""
import json, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
T = json.load(open(os.path.join(HERE, 'tables.json')))
DICT = open(os.path.join(HERE, 'dict.bin'), 'rb').read()
NDBITS = T['sb'][:25]
DOFFSET = T['off'][:25]
TRANSFORMS = [(a.encode('latin1'), b, c.encode('latin1')) for a, b, c in T['tr']]
LUT = T['lut']

BL_BASE = [1, 5, 9, 13, 17, 25, 33, 41, 49, 65, 81, 97, 113, 145, 177, 209, 241, 305, 369, 497,
           753, 1265, 2289, 4337, 8433, 16625]
BL_EXTRA = [2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 6, 6, 7, 8, 9, 10, 11, 12, 13, 24]
INS_BASE = [0, 1, 2, 3, 4, 5, 6, 8, 10, 14, 18, 26, 34, 50, 66, 98, 130, 194, 322, 578, 1090, 2114, 6210, 22594]
INS_EXTRA = [0, 0, 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7, 8, 9, 10, 12, 14, 24]
CP_BASE = [2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 18, 22, 30, 38, 54, 70, 102, 134, 198, 326, 582, 1094, 2118]
CP_EXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7, 8, 9, 10, 24]
INS_CELL = [0, 0, 0, 0, 8, 8, 0, 16, 8, 16, 16]
CP_CELL = [0, 8, 0, 8, 0, 8, 16, 0, 16, 8, 16]
CL_ORDER = [1, 2, 3, 4, 0, 5, 17, 6, 16, 7, 8, 9, 10, 11, 12, 13, 14, 15]


class W:
    """Bits, least significant first."""
    def __init__(self):
        self.bits = []

    def put(self, v, n):
        assert 0 <= v < (1 << n) or n == 0 and v == 0, (v, n)
        for i in range(n):
            self.bits.append((v >> i) & 1)

    def code(self, c, n):
        """a prefix code word, its most significant bit first"""
        for i in reversed(range(n)):
            self.bits.append((c >> i) & 1)

    def align(self):
        while len(self.bits) % 8:
            self.bits.append(0)

    def bytes(self):
        b = self.bits + [0] * (-len(self.bits) % 8)
        return bytes(sum(b[8 * i + j] << j for j in range(8)) for i in range(len(b) // 8))


# ---- code lengths

def limited_lengths(freq, limit):
    """package-merge: optimal lengths at most `limit` for the symbols of nonzero frequency
    (at least two of them); the code is complete."""
    syms = [s for s in range(len(freq)) if freq[s] > 0]
    assert len(syms) >= 2 and len(syms) <= (1 << limit)
    leaves = sorted((freq[s], [s]) for s in syms)
    cur = list(leaves)
    for _ in range(limit - 1):
        pk = [(cur[i][0] + cur[i + 1][0], cur[i][1] + cur[i + 1][1]) for i in range(0, len(cur) - 1, 2)]
        cur = sorted(leaves + pk, key=lambda x: x[0])
    lens = [0] * len(freq)
    for w, ss in cur[:2 * len(syms) - 2]:
        for s in ss:
            lens[s] += 1
    assert sum(2 ** -l for l in lens if l) == 1
    return lens


def canon(lens):
    """symbol -> code (RFC 7932 3.2, the DEFLATE canonical code)"""
    bl = [0] * 16
    for l in lens:
        if l:
            bl[l] += 1
    nxt = [0] * 16
    c = 0
    for l in range(1, 16):
        c = (c + bl[l - 1]) << 1 if l > 1 else 0
        nxt[l] = c
    codes = {}
    for s, l in enumerate(lens):
        if l:
            codes[s] = (nxt[l], l)
            nxt[l] += 1
    return codes


class Code:
    """A prefix code over an alphabet, for the symbols with nonzero counts."""
    def __init__(self, r, asize, freq):
        self.asize = asize
        used = [s for s in range(asize) if freq[s] > 0]
        if not used:
            used = [r.randrange(asize)]
        self.used = used
        if len(used) <= 4 and (len(used) == 1 or r.random() < 0.6):
            self.simple = True
            syms = list(used)
            r.shuffle(syms)
            if len(syms) == 4 and r.random() < 0.5:
                self.ts = 1
                ls = [1, 2, 3, 3]
            else:
                self.ts = 0
                ls = {1: [0], 2: [1, 1], 3: [1, 2, 2], 4: [2, 2, 2, 2]}[len(syms)]
            self.syms = syms
            self.lens = [0] * asize
            for s, l in zip(syms, ls):
                self.lens[s] = l
        else:
            self.simple = False
            f = list(freq)
            if len(used) == 1:
                # a complex code needs two symbols at least: add one
                o = r.choice([s for s in range(asize) if s != used[0]])
                f[o] = 1
            self.lens = limited_lengths([x if x > 0 else 0 for x in f], 15)
        self.codes = canon(self.lens)

    def emit(self, w, s):
        if self.simple and len(self.syms) == 1:
            assert s == self.syms[0]
            return
        c, l = self.codes[s]
        w.code(c, l)

    def write(self, r, w):
        if self.simple:
            w.put(1, 2)
            w.put(len(self.syms) - 1, 2)
            ab = max(1, (self.asize - 1).bit_length())
            for s in self.syms:
                w.put(s, ab)
            if len(self.syms) == 4:
                w.put(self.ts, 1)
            return
        write_complex(r, w, self.lens)


def rle_lengths(r, lens):
    """the code length symbols [(symbol, extra)] for lens up to the last nonzero one; runs are
    written with repeat codes (chained when long) or plainly"""
    last = max(i for i in range(len(lens)) if lens[i])
    seq = lens[:last + 1]
    out = []
    prev = 8
    i = 0
    while i < len(seq):
        l = seq[i]
        j = i
        while j < len(seq) and seq[j] == l:
            j += 1
        run = j - i
        if run >= 3 and (l == 0 or l == prev) and r.random() < 0.8:
            c = chain(r, 17 if l == 0 else 16, run)
            if c is not None:
                out += c
                i = j
                continue
        out.append((l, 0))
        if l:
            prev = l
        i += 1
    return out


def chain(r, c, run):
    """repeat codes c (16 or 17) for exactly `run` repetitions (run >= 3), chained if needed:
    each code after the first in a row gives rep = (rep - 2) * 2^e + x + 3."""
    e = 2 if c == 16 else 3
    hi = 3 + (1 << e) - 1
    if run <= hi:
        return [(c, run - 3)]
    x = (run - 3) % (1 << e)
    before = (run - 3 - x) // (1 << e) + 2
    if before < 3:
        # cannot chain to exactly this: end with a plain run instead
        return None
    head = chain(r, c, before)
    if head is None:
        return None
    return head + [(c, x)]


def write_complex(r, w, lens):
    fixed = rle_lengths(r, lens)
    freq = [0] * 18
    for c, _ in fixed:
        freq[c] += 1
    used = [c for c in range(18) if freq[c]]
    hskip = 0
    if len(used) == 1:
        cl = [0] * 18
        cl[used[0]] = r.randrange(1, 6)
    else:
        cl = limited_lengths(freq, 5)
    # HSKIP 2 or 3 when the first entries of the order are zero
    if cl[1] == 0 and cl[2] == 0:
        hskip = 2
        if cl[3] == 0 and r.random() < 0.5:
            hskip = 3
    if r.random() < 0.3:
        hskip = 0
    w.put(hskip, 2)
    order = CL_ORDER[hskip:]
    if len(used) == 1:
        upto = len(order)
    else:
        space = 32
        upto = 0
        for k, s in enumerate(order):
            if cl[s]:
                space -= 32 >> cl[s]
                if space == 0:
                    upto = k + 1
                    break
    for s in order[:upto]:
        v = cl[s]
        if v == 0:
            w.put(0, 2)
        elif v == 4:
            w.put(1, 2)
        elif v == 3:
            w.put(2, 2)
        elif v == 2:
            w.put(3, 2); w.put(0, 1)
        elif v == 1:
            w.put(3, 2); w.put(1, 1); w.put(0, 1)
        else:
            w.put(3, 2); w.put(1, 1); w.put(1, 1)
    codes = canon(cl)
    for c, x in fixed:
        if len(used) > 1:
            cc, l = codes[c]
            w.code(cc, l)
        if c == 16:
            w.put(x, 2)
        elif c == 17:
            w.put(x, 3)


# ---- small fields

def varlen8(w, n):
    if n == 0:
        w.put(0, 1)
        return
    w.put(1, 1)
    k = n.bit_length() - 1
    w.put(k, 3)
    if k:
        w.put(n - (1 << k), k)


def count_code(n):
    for c in range(26):
        if BL_BASE[c] <= n < BL_BASE[c] + (1 << BL_EXTRA[c]):
            return c, n - BL_BASE[c]
    raise ValueError(n)


def len_code(base, extra, n):
    for c in range(24):
        if base[c] <= n < base[c] + (1 << extra[c]):
            return c, n - base[c]
    raise ValueError(n)


def upper1(w, i):
    c = w[i]
    if c < 192:
        if 97 <= c <= 122:
            w[i] ^= 32
        return 1
    if c < 224:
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
    return bytes(pre) + bytes(w) + bytes(suf)


def ctx_of(mode, p1, p2):
    return LUT[512 * mode + p1] | LUT[512 * mode + 256 + p2]


# ---- blocks

def blocks_for(r, n, ntypes):
    """types and counts of the blocks for n symbols: [(type, count)], first type 0"""
    if ntypes == 1 or n == 0:
        return [(0, max(n, 1) + r.randrange(3))]
    out = []
    left = n
    t = 0
    while left > 0:
        c = min(left, r.choice([1, 1, 2, 3, 5, 8, 20, 100]))
        out.append((t, c))
        left -= c
        nt = r.randrange(ntypes)
        while nt == t:
            nt = r.randrange(ntypes)
        t = nt
    t0, c0 = out[-1]
    out[-1] = (t0, c0 + r.randrange(3))
    return out


def seq_types(blocks, n):
    s = []
    for t, c in blocks:
        s += [t] * c
    return s[:n]


def type_symbol(ntypes, t, cur, prev):
    """the block type symbol for switching from cur (prev before it) to t"""
    if t == prev:
        return 0
    if t == (cur + 1) % ntypes:
        return 1
    return t + 2


class Cat:
    def __init__(self, r, n, ntypes):
        self.ntypes = ntypes
        self.blocks = blocks_for(r, n, ntypes)
        self.types = seq_types(self.blocks, n)
        self.r = r

    def prepare(self):
        """the block type and count codes (from the switches' symbols)"""
        tf = [0] * (self.ntypes + 2)
        cf = [0] * 26
        cur, prev = 0, 1
        self.syms = []
        for k, (t, c) in enumerate(self.blocks):
            cc, x = count_code(c)
            cf[cc] += 1
            if k > 0:
                s = type_symbol(self.ntypes, t, cur, prev)
                tf[s] += 1
                prev, cur = cur, t
                self.syms.append((s, cc, x))
            else:
                self.first = (cc, x)
        if self.ntypes > 1:
            self.tc = Code(self.r, self.ntypes + 2, tf)
            self.cc = Code(self.r, 26, cf)

    def write_header(self, w):
        varlen8(w, self.ntypes - 1)
        if self.ntypes > 1:
            self.tc.write(self.r, w)
            self.cc.write(self.r, w)
            cc, x = self.first
            self.cc.emit(w, cc)
            w.put(x, BL_EXTRA[cc])
        self.k = 0       # the block now
        self.left = self.blocks[0][1]

    def step(self, w):
        """before a symbol of this category: a switch when the block is used up"""
        if self.left == 0:
            s, cc, x = self.syms[self.k]
            self.k += 1
            self.tc.emit(w, s)
            self.cc.emit(w, cc)
            w.put(x, BL_EXTRA[cc])
            self.left = self.blocks[self.k][1]
        self.left -= 1
        return self.blocks[self.k][0]


def mtf(m):
    l = list(range(256))
    out = []
    for v in m:
        i = l.index(v)
        out.append(i)
        del l[i]
        l.insert(0, v)
    return out


def write_cmap(r, w, m, ntrees):
    varlen8(w, ntrees - 1)
    if ntrees == 1:
        return
    use_mtf = r.random() < 0.5
    vals = mtf(m) if use_mtf else list(m)
    rlemax = r.choice([0, 0, 1, 2, 3, 4, 6, 16])
    syms = []
    i = 0
    while i < len(vals):
        if vals[i] == 0 and rlemax > 0:
            j = i
            while j < len(vals) and vals[j] == 0:
                j += 1
            run = j - i
            while run > 0:
                if run == 1:
                    syms.append((0, None))
                    run -= 1
                    continue
                k = min(run.bit_length() - 1, rlemax)
                n = min(run, (1 << (k + 1)) - 1)
                syms.append((k, n - (1 << k)))
                run -= n
            i = j
        else:
            syms.append((vals[i] + rlemax if vals[i] else 0, None))
            i += 1
    if rlemax:
        w.put(1, 1)
        w.put(rlemax - 1, 4)
    else:
        w.put(0, 1)
    freq = [0] * (ntrees + rlemax)
    for s, _ in syms:
        freq[s] += 1
    code = Code(r, ntrees + rlemax, freq)
    code.write(r, w)
    for s, x in syms:
        code.emit(w, s)
        if x is not None:
            w.put(x, s)
    w.put(1 if use_mtf else 0, 1)


def mlen_header(w, n, last):
    """ISLAST (and ISLASTEMPTY 0), MNIBBLES, MLEN - 1"""
    w.put(1 if last else 0, 1)
    if last:
        w.put(0, 1)
    m = n - 1
    nib = 4
    while m >= (1 << (4 * nib)):
        nib += 1
    w.put(nib - 4, 2)
    w.put(m, 4 * nib)


class Gen:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.out = bytearray()
        self.dist = [4, 11, 15, 16]

    def lit_byte(self, alpha):
        return self.r.choice(alpha)

    def commands(self, mlen_target, wsize):
        """random commands: (insert bytes, copy) with copy one of None, ('back', dist, len, implicit),
        ('dict', dist, len); the output they make is appended to self.out as they are chosen"""
        r = self.r
        cmds = []
        alpha = r.choice([list(range(256)), list(b'ab'), list(b'abcdefgh \n'), [r.randrange(256)],
                          list(b'The quick brown fox \xc3\xa9\xe2\x82\xac')])
        start = len(self.out)
        dist = list(self.dist)
        while True:
            made = len(self.out) - start
            room = mlen_target - made
            if room <= 0 and cmds:
                break
            ins = r.choice([0, 0, 1, 2, 3, 5, 9, 17, 40, 130])
            ins = min(ins, room)
            lits = bytes(self.lit_byte(alpha) for _ in range(ins))
            self.out += lits
            made += ins
            if made >= mlen_target or (made > 0 and r.random() < 0.05):
                if ins > 0:
                    cmds.append((lits, None))
                break
            maxd = min(wsize, len(self.out))
            kind = r.random()
            if kind < 0.18 and dist[0] <= maxd and maxd > 0:
                # implicit distance 0 (the last distance), when the lengths allow it
                ln = r.choice([2, 3, 4, 5, 9, 17, 30])
                if ins < 130 and ln < 134 and len_code(INS_BASE, INS_EXTRA, ins)[0] < 8 and \
                        len_code(CP_BASE, CP_EXTRA, ln)[0] < 16:
                    self.copy(dist[0], ln)
                    cmds.append((lits, ('back', dist[0], ln, True)))
                    continue
            if kind < 0.45 and maxd > 0:
                ln = r.choice([2, 3, 4, 5, 6, 9, 13, 30, 100, 300])
                if r.random() < 0.3:
                    # a distance the last distances give
                    i = r.randrange(16)
                    d = short_dist(dist, i)
                    if d is None or d < 1 or d > maxd:
                        d = r.randrange(1, maxd + 1)
                else:
                    d = r.randrange(1, maxd + 1)
                self.copy(d, ln)
                cmds.append((lits, ('back', d, ln, False)))
                dist = [d] + dist[:3]
                continue
            if kind < 0.8:
                ln = r.randrange(4, 25)
                nb = NDBITS[ln]
                idx = r.randrange(1 << nb)
                t = r.randrange(121)
                word = DICT[DOFFSET[ln] + idx * ln:DOFFSET[ln] + (idx + 1) * ln]
                piece = transform(word, t)
                self.out += piece
                cmds.append((lits, ('dict', maxd + 1 + ((t << nb) | idx), ln, piece)))
                continue
            if ins > 0:
                cmds.append((lits, None))
            break
        # the decoder ends the meta-block as soon as its bytes are out: a last copy that outputs
        # nothing (a dictionary word whose transform is empty) is never read
        while cmds and cmds[-1][1] is not None and cmds[-1][1][0] == 'dict' and not cmds[-1][1][3]:
            if cmds[-1][0]:
                cmds[-1] = (cmds[-1][0], None)
                break
            cmds.pop()
        self.dist = dist
        return cmds, len(self.out) - start

    def copy(self, d, n):
        for _ in range(n):
            self.out.append(self.out[len(self.out) - d])

    def compressed(self, w, wsize, last):
        r = self.r
        before = len(self.out)
        dist_before = list(self.dist)
        cmds, mlen = self.commands(r.choice([1, 5, 30, 200, 1000, 3000]), wsize)
        if mlen == 0:
            # nothing came out: drop it, write an empty last or an uncompressed byte
            return False
        mlen_header(w, mlen, last)
        if not last:
            w.put(0, 1)     # ISUNCOMPRESSED
        npost = r.randrange(4)
        ndirect = r.randrange(16) << npost
        dsize = 16 + ndirect + (48 << npost)
        # the distance codes of the commands (with the ring as the decoder keeps it)
        ring = list(dist_before)
        out_len = before
        dcodes = []
        ncmd = len(cmds)
        nlit = sum(len(l) for l, _ in cmds)
        for lits, cp in cmds:
            out_len += len(lits)
            if cp is None:
                dcodes.append(None)
                continue
            if cp[0] == 'back' and cp[3]:
                dcodes.append(('implicit',))
                out_len += cp[2]
                continue
            d = cp[1]
            choices = [i for i in range(16) if short_dist(ring, i) == d]
            if choices and r.random() < 0.7:
                dc = r.choice(choices)
                dcodes.append((dc, 0, 0))
            elif d <= ndirect and r.random() < 0.8:
                dcodes.append((d + 15, 0, 0))
            else:
                if d <= ndirect:
                    choices = [i for i in range(16) if short_dist(ring, i) == d]
                    if choices:
                        dcodes.append((choices[0], 0, 0))
                    else:
                        dcodes.append((d + 15, 0, 0))
                else:
                    dcodes.append(far_code(d, npost, ndirect))
            if cp[0] == 'back':
                out_len += cp[2]
                if dcodes[-1][0] != 0:
                    ring = [d] + ring[:3]
            else:
                out_len += len(cp[3])
        # which commands read a distance code: those with a copy and not implicit
        ndist = sum(1 for x in dcodes if x is not None and x[0] != 'implicit')
        nbl = r.choice([1, 1, 2, 3, 5])
        nbi = r.choice([1, 1, 2, 4])
        nbd = r.choice([1, 1, 2, 3])
        L = Cat(r, nlit, nbl)
        I = Cat(r, ncmd, nbi)
        D = Cat(r, ndist, nbd)
        modes = [r.randrange(4) for _ in range(nbl)]
        ntl = r.choice([1, 1, 2, 3, 7])
        ntd = r.choice([1, 1, 2, 4])
        cmapl = [r.randrange(ntl) if r.random() < 0.6 else 0 for _ in range(64 * nbl)]
        cmapd = [r.randrange(ntd) if r.random() < 0.6 else 0 for _ in range(4 * nbd)]
        # symbol frequencies, walking the commands as the decoder will
        lf = [[0] * 256 for _ in range(ntl)]
        cf = [[0] * 704 for _ in range(nbi)]
        df = [[0] * dsize for _ in range(ntd)]
        o = self.out[:before]
        li = ii = di = 0
        isyms = []
        for (lits, cp), dcode in zip(cmds, dcodes):
            t = I.types[ii]; ii += 1
            sym, ix, cx = ic_symbol(r, len(lits), cp, dcode)
            isyms.append((sym, ix, cx))
            cf[t][sym] += 1
            for c in lits:
                lt = L.types[li]; li += 1
                p1 = o[-1] if o else 0
                p2 = o[-2] if len(o) > 1 else 0
                tree = cmapl[64 * lt + ctx_of(modes[lt], p1, p2)]
                lf[tree][c] += 1
                o.append(c)
            if cp is None:
                continue
            if dcode[0] != 'implicit':
                dt = D.types[di]; di += 1
                cl = cp[2]
                tree = cmapd[4 * dt + min(cl - 2, 3)]
                df[tree][dcode[0]] += 1
            o += self.produced(cp, o)
        L.prepare(); I.prepare(); D.prepare()
        lcodes = [Code(r, 256, f) for f in lf]
        icodes = [Code(r, 704, f) for f in cf]
        dcodes_ = [Code(r, dsize, f) for f in df]
        L.write_header(w); I.write_header(w); D.write_header(w)
        w.put(npost | (ndirect >> npost) << 2, 6)
        for m in modes:
            w.put(m, 2)
        write_cmap(r, w, cmapl, ntl)
        write_cmap(r, w, cmapd, ntd)
        for c in lcodes:
            c.write(r, w)
        for c in icodes:
            c.write(r, w)
        for c in dcodes_:
            c.write(r, w)
        o = self.out[:before]
        for (lits, cp), dcode, (sym, ix, cx) in zip(cmds, dcodes, isyms):
            t = I.step(w)
            icodes[t].emit(w, sym)
            ic = INS_CELL[sym >> 6] + ((sym >> 3) & 7)
            cc = CP_CELL[sym >> 6] + (sym & 7)
            w.put(ix, INS_EXTRA[ic])
            w.put(cx, CP_EXTRA[cc])
            for c in lits:
                lt = L.step(w)
                p1 = o[-1] if o else 0
                p2 = o[-2] if len(o) > 1 else 0
                lcodes[cmapl[64 * lt + ctx_of(modes[lt], p1, p2)]].emit(w, c)
                o.append(c)
            if cp is None:
                continue
            if dcode[0] != 'implicit':
                dt = D.step(w)
                dcodes_[cmapd[4 * dt + min(cp[2] - 2, 3)]].emit(w, dcode[0])
                if len(dcode) == 3 and dcode[2]:
                    w.put(dcode[1], dcode[2])
            o += self.produced(cp, o)
        assert bytes(o) == bytes(self.out), 'walk'
        self.dist = ring
        return True

    def produced(self, cp, o):
        if cp[0] == 'back':
            d, n = cp[1], cp[2]
            x = list(o)
            for _ in range(n):
                x.append(x[len(x) - d])
            return bytes(x[len(o):])
        return cp[3]


def short_dist(ring, i):
    idx = [0, 1, 2, 3, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1][i]
    delta = [0, 0, 0, 0, -1, 1, -2, 2, -3, 3, -1, 1, -2, 2, -3, 3][i]
    return ring[idx] + delta


def far_code(d, npost, ndirect):
    v = d - ndirect - 1
    lcode = v & ((1 << npost) - 1)
    u = v >> npost
    nb = (u + 4).bit_length() - 2
    h1 = ((u + 4) >> nb) - 2
    extra = u + 4 - ((2 + h1) << nb)
    hcode = 2 * (nb - 1) + h1
    x = (hcode << npost) + lcode
    dc = x + 16 + ndirect
    assert 1 <= nb <= 24
    return (dc, extra, nb)


def ic_symbol(r, ins, cp, dcode):
    """an insert-and-copy symbol for the lengths, with its extra bits"""
    icode, ix = len_code(INS_BASE, INS_EXTRA, ins)
    cl = cp[2] if cp is not None else r.choice([2, 3, 4, 7, 50])
    ccode, cx = len_code(CP_BASE, CP_EXTRA, cl)
    implicit = cp is not None and dcode[0] == 'implicit'
    cells = range(0, 2) if implicit else range(2, 11)
    for cell in cells:
        if INS_CELL[cell] <= icode < INS_CELL[cell] + 8 and CP_CELL[cell] <= ccode < CP_CELL[cell] + 8:
            return 64 * cell + ((icode - INS_CELL[cell]) << 3) + (ccode - CP_CELL[cell]), ix, cx
    raise ValueError((ins, cl, implicit))


def stream(seed):
    g = Gen(seed)
    r = g.r
    w = W()
    wbits = r.choice([10, 11, 12, 15, 16, 17, 18, 20, 22, 24])
    if wbits == 16:
        w.put(0, 1)
    elif wbits >= 18:
        w.put(1, 1); w.put(wbits - 17, 3)
    elif wbits == 17:
        w.put(1, 1); w.put(0, 3); w.put(0, 3)
    else:
        w.put(1, 1); w.put(0, 3); w.put(wbits - 8, 3)
    wsize = (1 << wbits) - 16
    nmb = r.choice([1, 1, 2, 3, 5])
    for k in range(nmb):
        last = k == nmb - 1
        kind = r.random()
        if kind < 0.12 and not last:
            # uncompressed
            n = r.randrange(1, 300)
            data = bytes(r.randrange(256) for _ in range(n))
            mlen_header(w, n, False)
            w.put(1, 1)
            w.align()
            for c in data:
                w.put(c, 8)
            g.out += data
            continue
        if kind < 0.2:
            # metadata
            w.put(1 if last else 0, 1)
            if last:
                w.put(0, 1)
            w.put(3, 2)
            w.put(0, 1)
            n = r.choice([0, 1, 5, 300])
            if n == 0:
                w.put(0, 2)
            else:
                nb = (n - 1).bit_length()
                nbytes = max(1, (nb + 7) // 8)
                if nbytes > 1 and (n - 1) >> (8 * (nbytes - 1)) == 0:
                    nbytes -= 1
                w.put(nbytes, 2)
                w.put(n - 1, 8 * nbytes)
            w.align()
            for _ in range(n):
                w.put(r.randrange(256), 8)
            if last:
                break
            continue
        if not g.compressed(w, wsize, last) and last:
            w.put(1, 1); w.put(1, 1)
    if nmb == 0:
        w.put(1, 1); w.put(1, 1)
    return w.bytes(), bytes(g.out)


if __name__ == '__main__':
    pass
