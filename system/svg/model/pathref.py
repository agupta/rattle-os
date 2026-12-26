"""Reference for specs/PathData.antt, function for function (SVG path data).

parse_path(bytes) -> list of (cmd byte, [args]) as the spec's `parse_path`; arguments are numbers
in 1/65536 units biased by 2^48. Also `check`, the random cross-check that model/check.py runs.
"""
import random

B = 2 ** 48
CAP = 2 ** 47
MCAP = 10 ** 17
EXCAP = 100000


def is_ws(b): return b in (32, 9, 10, 13)
def is_digit(b): return 48 <= b <= 57


# (past k = 400 the values are CAP and 0, as the spec gives; Python is spared the huge powers)
def scale_up(m, k): return min(CAP, m * 65536 * 10 ** k) if k < 400 or m == 0 else CAP
def scale_down(m, k): return min(CAP, (m * 131072 + 10 ** k) // (2 * 10 ** k)) if k < 400 else 0
def biased(neg, mag): return B - mag if neg else B + mag


def arity(c):
    if c in b'MmLlTt': return 2
    if c in b'HhVv': return 1
    if c in b'Cc': return 6
    if c in b'SsQq': return 4
    if c in b'Aa': return 7
    return 0


def is_cmd(c): return arity(c) > 0 or c in (90, 122)
def is_z(c): return c in (90, 122)
def is_m(c): return c in (77, 109)
def next_cmd(c): return 76 if c == 77 else 108 if c == 109 else c
def is_e(b): return b in (101, 69)
def is_sign(b): return b in (43, 45)


class Pd:
    def __init__(s):
        s.segs = []; s.cmd = 0; s.args = []; s.got = False; s.ca = False; s.comma = False
        s.ns = 0; s.neg = False; s.mant = 0; s.up = 0; s.down = 0; s.eneg = False; s.ex = 0
        s.err = False


def numval(s):
    p = s.up + (0 if s.eneg else s.ex)
    n = s.down + (s.ex if s.eneg else 0)
    mag = scale_up(s.mant, p - n) if n <= p else scale_down(s.mant, n - p)
    return biased(s.neg, mag)


def at_flag(s): return s.cmd in (65, 97) and len(s.args) in (3, 4)


def push_arg(s, v):
    s.args = s.args + [v]
    if len(s.args) == arity(s.cmd):
        s.segs.append((s.cmd, s.args)); s.args = []; s.cmd = next_cmd(s.cmd); s.got = True
    s.ca = True; s.comma = False


def end_num(s):
    v = numval(s); s.ns = 0; push_arg(s, v)


def start_num(s, b):
    s.neg = False; s.mant = 0; s.up = 0; s.down = 0; s.eneg = False; s.ex = 0
    if is_digit(b): s.ns = 2; s.mant = b - 48
    elif b == 46: s.ns = 5
    else: s.ns = 1; s.neg = b == 45


def int_digit(s, d):
    s.ns = 2
    if s.mant < MCAP: s.mant = s.mant * 10 + d
    else: s.up = min(s.up + 1, EXCAP)


def frac_digit(s, d):
    s.ns = 4
    if s.mant < MCAP: s.mant = s.mant * 10 + d; s.down = min(s.down + 1, EXCAP)


def exp_digit(s, d):
    s.ns = 8; s.ex = min(s.ex * 10 + d, EXCAP)


def cmd_letter(s, c):
    if s.comma or len(s.args) > 0: s.err = True
    elif s.cmd == 0 and not is_m(c): s.err = True
    elif s.cmd > 0 and not is_z(s.cmd) and not s.got: s.err = True
    elif is_z(c): s.cmd = c; s.segs.append((c, [])); s.got = True; s.ca = False
    else: s.cmd = c; s.got = False; s.ca = False


def idle_step(s, b):
    if is_ws(b): return
    if b == 44:
        if s.ca: s.ca = False; s.comma = True
        else: s.err = True
    elif at_flag(s):
        if b == 48: push_arg(s, B)
        elif b == 49: push_arg(s, B + 65536)
        else: s.err = True
    elif is_digit(b) or b == 46 or is_sign(b):
        if s.cmd == 0 or is_z(s.cmd): s.err = True
        else: start_num(s, b)
    elif is_cmd(b): cmd_letter(s, b)
    else: s.err = True


def num_step(s, b):
    ns = s.ns
    if ns == 1:
        if is_digit(b): int_digit(s, b - 48)
        elif b == 46: s.ns = 5
        else: s.err = True
    elif ns == 2:
        if is_digit(b): int_digit(s, b - 48)
        elif b == 46: s.ns = 3
        elif is_e(b): s.ns = 6
        else: end_num(s); idle_step(s, b)
    elif ns in (3, 4):
        if is_digit(b): frac_digit(s, b - 48)
        elif is_e(b): s.ns = 6
        else: end_num(s); idle_step(s, b)
    elif ns == 5:
        if is_digit(b): frac_digit(s, b - 48)
        else: s.err = True
    elif ns == 6:
        if is_digit(b): exp_digit(s, b - 48)
        elif is_sign(b): s.ns = 7; s.eneg = b == 45
        else: s.err = True
    elif ns == 7:
        if is_digit(b): exp_digit(s, b - 48)
        else: s.err = True
    elif is_digit(b): exp_digit(s, b - 48)
    else: end_num(s); idle_step(s, b)


def p_step(s, b):
    if s.err: return
    if s.ns == 0: idle_step(s, b)
    else: num_step(s, b)


def parse_path(data):
    s = Pd()
    for b in data:
        p_step(s, b)
    if not s.err and s.ns in (2, 3, 4, 8):
        end_num(s)
    return s.segs


def dump(segs):
    """The text form the demo's `path` command prints: a line a segment."""
    out = b''
    for (c, a) in segs:
        out += bytes([c]) + b''.join(b' %d' % v for v in a) + b'\n'
    return out


def gen_num(r):
    t = r.random()
    if t < 0.1:
        return r.choice([b'1e-3', b'.5.5', b'-1-2', b'1.', b'1.e2', b'.5e+1', b'0.0000001', b'123456789012345678901234',
                         b'1e99999999', b'1e-99999', b'9' * 40 + b'.5', b'0.' + b'0' * 30 + b'7', b'+3', b'-.75', b'1e', b'-', b'.'])
    s = r.choice([b'', b'', b'-', b'+'])
    s += str(r.randint(0, 2000)).encode() if r.random() < 0.8 else b''
    if r.random() < 0.4:
        s += b'.' + str(r.randint(0, 999)).encode()
    if s in (b'', b'-', b'+'):
        s += b'0'
    if r.random() < 0.1:
        s += r.choice([b'e', b'E']) + r.choice([b'', b'-', b'+']) + str(r.randint(0, 12)).encode()
    return s


def gen_path(r):
    out = r.choice([b'', b' ', b'\n'])
    for i in range(r.randint(1, 8)):
        c = r.choice(b'MmLlHhVvCcSsQqTtAaZz') if i > 0 or r.random() < 0.1 else r.choice(b'Mm')
        out += bytes([c]) + r.choice([b'', b' ', b'  '])
        n = arity(c) * r.choice([1, 1, 1, 2, 3])
        for j in range(n):
            if c in b'Aa' and j % 7 in (3, 4):
                out += r.choice([b'0', b'1']) + r.choice([b'', b' ', b','])
            else:
                out += gen_num(r) + r.choice([b' ', b',', b'', b', ', b'\t'])
    return out


def mutate(r, data):
    data = bytearray(data)
    for _ in range(r.randint(1, 3)):
        if not data or r.random() < 0.4:
            data.insert(r.randrange(len(data) + 1), r.choice(b'0123456789.-+eE, MLZzaA\n'))
        elif r.random() < 0.5:
            del data[r.randrange(len(data))]
        else:
            data[r.randrange(len(data))] = r.randrange(256)
    return bytes(data)


def check(demo, n, seed, tmp, run):
    r = random.Random(seed)
    ok = bad = 0
    import os
    for i in range(n):
        d = gen_path(r)
        if r.random() < 0.3:
            d = mutate(r, d)
        want = dump(parse_path(d))
        got = run(demo, 'path', d, tmp)
        if want:
            ok += 1
        if got != want:
            bad += 1
            with open(os.path.join(tmp, 'bad%d.path' % bad), 'wb') as f:
                f.write(d)
    return ok, bad
