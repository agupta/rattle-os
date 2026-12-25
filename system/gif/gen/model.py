"""A transliteration of specs/Gif.antt into Python, function by function, to check the spec
against Pillow and gifmake.py. None stands for the spec's None."""

def byte(b, i): return b[i] if i < len(b) else 0
def le16(b, i): return byte(b, i) + byte(b, i + 1) * 256
def flag(v, k): return v >> k & 1 == 1
def piece(b, s, n): return list(b[s:s + n])
def table_len(v): return 3 * 2 ** (v % 8 + 1)
def gct_len(b): return table_len(byte(b, 10)) if flag(byte(b, 10), 7) else 0
def gct(b): return piece(b, 13, gct_len(b))

def sig_ok(b):
    return (byte(b, 0), byte(b, 1), byte(b, 2), byte(b, 3), byte(b, 5)) == (71, 73, 70, 56, 97) and byte(b, 4) in (55, 57)

def header_ok(lim, b):
    sw, sh = le16(b, 6), le16(b, 8)
    return (13 <= len(b) < 2 ** 32 and sig_ok(b) and 1 <= sw <= 16384 and 1 <= sh <= 16384 and sw * sh <= lim
            and 13 + gct_len(b) <= len(b))

def run(step, fuel, s):
    for _ in range(fuel):
        r = step(s)
        if r is None: return None
        done, s = r
        if done: return s
    return None

def sub_step(b, s):
    p, dat = s
    if p >= len(b): return None
    k = byte(b, p)
    if k == 0: return True, (p + 1, dat)
    if p + 1 + k <= len(b): return False, (p + 1 + k, dat + piece(b, p + 1, k))
    return None

def subs(b, p): return run(lambda s: sub_step(b, s), len(b) + 1, (p, []))

def after_ext(u, tr, ti): return None if u is None else (False, (u[0], tr, ti))

def gw_step(b, s):
    p, tr, ti = s
    if byte(b, p) == 44: return (True, s) if p < len(b) else None
    if byte(b, p) == 33 and p + 2 <= len(b):
        if byte(b, p + 1) == 249:
            if byte(b, p + 2) == 4: return after_ext(subs(b, p + 2), flag(byte(b, p + 3), 0), byte(b, p + 6))
            return None
        return after_ext(subs(b, p + 2), tr, ti)
    return None

def gws(b): return run(lambda s: gw_step(b, s), len(b) + 1, (13 + gct_len(b), False, 0))

def left(b, q): return le16(b, q + 1)
def top(b, q): return le16(b, q + 3)
def frame_w(b, q): return le16(b, q + 5)
def frame_h(b, q): return le16(b, q + 7)
def lct_len(b, q): return table_len(byte(b, q + 9)) if flag(byte(b, q + 9), 7) else 0
def interlaced(b, q): return flag(byte(b, q + 9), 6)
def palette(b, q): return piece(b, q + 10, lct_len(b, q)) if flag(byte(b, q + 9), 7) else gct(b)
def code_at(b, q): return q + 10 + lct_len(b, q)

def frame_ok(lim, b, q):
    return (q + 10 <= len(b) and 1 <= frame_w(b, q) and 1 <= frame_h(b, q) and frame_w(b, q) * frame_h(b, q) <= lim
            and code_at(b, q) < len(b) and 2 <= byte(b, code_at(b, q)) <= 8)

def has(d, p, n): return p + n <= 8 * len(d)
def bits(d, p, n): return sum((byte(d, (p + i) // 8) >> ((p + i) % 8) & 1) << i for i in range(n))
def get_or(l, i, z): return l[i] if i < len(l) else z

def copy(out, d, n):
    out = list(out)
    for _ in range(n):
        out.append(get_or(out, len(out) - d, 0) if len(out) >= d else get_or(out, 0, 0))
    return out

# state: dict pos size next more ps pl starts lens out
def lzw_clear(m, p, out): return dict(pos=p, size=m + 1, next=2 ** m + 2, more=False, ps=0, pl=0, starts=[], lens=[], out=out)
def room(s): return s['more'] and s['next'] < 4096
def starts_of(s): return s['starts'] + [s['ps']] if room(s) else s['starts']
def lens_of(s): return s['lens'] + [s['pl'] + 1] if room(s) else s['lens']
def next_of(s): return s['next'] + 1 if room(s) else s['next']
def size_of(s): return s['size'] + 1 if room(s) and s['next'] + 1 == 2 ** s['size'] and s['size'] < 12 else s['size']

def lzw_out(m, n, c, p, s):
    out = s['out']
    if c < 2 ** m:
        if len(out) + 1 <= n:
            return False, dict(pos=p, size=size_of(s), next=next_of(s), more=True, ps=len(out), pl=1,
                               starts=starts_of(s), lens=lens_of(s), out=out + [c])
        return None
    e = c - 2 ** m - 2
    ln = get_or(lens_of(s), e, 0)
    if c < next_of(s) and len(out) + ln <= n:
        st = get_or(starts_of(s), e, 0)
        return False, dict(pos=p, size=size_of(s), next=next_of(s), more=True, ps=len(out), pl=ln,
                           starts=starts_of(s), lens=lens_of(s), out=copy(out, max(0, len(out) - st), ln))
    return None

def lzw_code(m, n, c, s):
    if c == 2 ** m: return False, lzw_clear(m, s['pos'] + s['size'], s['out'])
    if c == 2 ** m + 1: return True, s
    if s['more'] or c < 2 ** m: return lzw_out(m, n, c, s['pos'] + s['size'], s)
    return None

def lzw_step(m, n, d, s):
    if has(d, s['pos'], s['size']): return lzw_code(m, n, bits(d, s['pos'], s['size']), s)
    return None

def lzw_all(m, n, d): return run(lambda s: lzw_step(m, n, d, s), 8 * len(d) + 1, lzw_clear(m, 0, []))

def row_at(il, h, y):
    if not il: return y
    if y % 8 == 0: return y // 8
    if y % 8 == 4: return (h + 7) // 8 + y // 8
    if y % 4 == 2: return (h + 7) // 8 + (h + 3) // 8 + y // 4
    return (h + 7) // 8 + (h + 3) // 8 + (h + 1) // 4 + y // 2

def colour(pal, tr, ti, v):
    if tr and v == ti: return 0
    if 3 * v + 2 < len(pal): return 0xff000000 | pal[3 * v] << 16 | pal[3 * v + 1] << 8 | pal[3 * v + 2]
    return None

def screen_px(b, q, tr, ti, idx, i):
    sw = le16(b, 6)
    x, y = i % sw, i // sw
    if left(b, q) <= x < left(b, q) + frame_w(b, q) and top(b, q) <= y < top(b, q) + frame_h(b, q):
        j = row_at(interlaced(b, q), frame_h(b, q), y - top(b, q)) * frame_w(b, q) + (x - left(b, q))
        return colour(palette(b, q), tr, ti, get_or(idx, j, 0))
    return 0

def decode(lim, b):
    if not header_ok(lim, b): return None
    g = gws(b)
    if g is None: return None
    q, tr, ti = g
    if not frame_ok(lim, b, q): return None
    u = subs(b, code_at(b, q) + 1)
    if u is None: return None
    n = frame_w(b, q) * frame_h(b, q)
    z = lzw_all(byte(b, code_at(b, q)), n, u[1])
    if z is None or len(z['out']) != n: return None
    px = []
    for i in range(le16(b, 6) * le16(b, 8)):
        v = screen_px(b, q, tr, ti, z['out'], i)
        if v is None: return None
        px.append(v)
    return le16(b, 6), le16(b, 8), px
