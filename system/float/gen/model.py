"""Reference results from this machine's hardware doubles (Python's float, struct, math).

Every function takes and returns 64-bit patterns. A NaN result is the crate's NaN,
0x7FF8000000000000, whatever NaN the hardware made (IEEE 754 leaves the choice open).
"""
import math, struct

NAN = 0x7FF8000000000000
M64 = (1 << 64) - 1

def f(b):
    return struct.unpack('<d', struct.pack('<Q', b))[0]

def bits(x):
    if x != x:
        return NAN
    return struct.unpack('<Q', struct.pack('<d', x))[0]

def add(a, b): return bits(f(a) + f(b))
def sub(a, b): return bits(f(a) - f(b))

def mul(a, b): return bits(f(a) * f(b))

def div(a, b):
    x, y = f(a), f(b)
    if y == 0.0:
        if x != x or x == 0.0:
            return NAN
        neg = (math.copysign(1.0, x) < 0) != (math.copysign(1.0, y) < 0)
        return bits(-math.inf if neg else math.inf)
    return bits(x / y)

def rem(a, b):
    x, y = f(a), f(b)
    try:
        return bits(math.fmod(x, y))
    except ValueError:
        return NAN

def sqrt(a):
    x = f(a)
    if x != x:
        return NAN
    try:
        return bits(math.sqrt(x))
    except ValueError:
        return NAN

# The test's pseudo-random generator (xorshift64*), as in src/tests.rt.
class Rng:
    def __init__(self, seed):
        self.s = seed
    def next(self):
        x = self.s
        x ^= x >> 12
        x ^= (x << 25) & M64
        x ^= x >> 27
        self.s = x
        return (x * 0x2545F4914F6CDD1D) & M64

SPECIAL = [0, 1, 0x000FFFFFFFFFFFFF, 0x0010000000000000, 0x3FF0000000000000, 0x3FF0000000000001,
           0x7FEFFFFFFFFFFFFF, 0x7FF0000000000000, 0x7FF8000000000000, 0x4340000000000000,
           0x433FFFFFFFFFFFFF, 0x3FE0000000000000, 0x3CA0000000000000, 0x0000000000000003,
           0x4330000000000000, 0x7FF0000000000001]

def operand(r):
    k = r.next()
    m = r.next()
    kind = k % 8
    if kind < 2:
        return m
    if kind < 5:
        return (m & 0x800FFFFFFFFFFFFF) | ((((k >> 8) % 64) + 992) << 52)
    if kind == 5:
        return (m & 0x800FFFFFFFFFFFFF) | ((((k >> 8) % 4)) << 52)
    if kind == 6:
        return (m & 0x800FFFFFFFFFFFFF) | ((((k >> 8) % 8) + 2040) << 52)
    return SPECIAL[(k >> 8) % 16] | ((k >> 20) & 1) << 63

def second(r, a):
    k = r.next()
    kind = k % 4
    if kind == 0:
        m = r.next()
        return (m & 0x800FFFFFFFFFFFFF) | (a & 0x7FF0000000000000)
    if kind == 1:
        return (a ^ 0x8000000000000000) ^ ((k >> 8) % 16)
    return operand(r)

def fnv(h, x):
    return ((h ^ x) * 0x100000001B3) & M64

def checksum(op, seed, n, unary=False):
    r = Rng(seed)
    h = 0xCBF29CE484222325
    for _ in range(n):
        a = operand(r)
        if unary:
            h = fnv(h, op(a))
        else:
            b = second(r, a)
            h = fnv(h, op(a, b))
    return h

from fractions import Fraction

def _whole(a, rnd):
    x = f(a)
    if x != x:
        return NAN
    if x in (math.inf, -math.inf):
        return a
    q = Fraction(x)
    n = rnd(q)
    neg = math.copysign(1.0, x) < 0
    if n == 0:
        return bits(-0.0 if neg else 0.0)
    return bits(float(n))

def trunc(a): return _whole(a, lambda q: math.trunc(q))
def floor(a): return _whole(a, lambda q: math.floor(q))
def ceil(a): return _whole(a, lambda q: math.ceil(q))
def round_js(a): return _whole(a, lambda q: math.floor(q + Fraction(1, 2)))

def to_uint32(a):
    x = f(a)
    if x != x or x in (math.inf, -math.inf):
        return 0
    return math.trunc(Fraction(x)) % (1 << 32)

def to_int32(a):
    u = to_uint32(a)
    return u - (1 << 32) if u >= (1 << 31) else u

def to_i64(a):
    """(1, v + 2^63) for Some(v), (0, 0) for None."""
    x = f(a)
    if x != x or x in (math.inf, -math.inf):
        return (0, 0)
    q = Fraction(x)
    if q.denominator != 1 or not (-(1 << 63) <= q < (1 << 63)):
        return (0, 0)
    return (1, int(q) + (1 << 63))

def from_i64(n): return bits(float(n))
def from_u64(n): return bits(float(n))

def int_operand(r):
    k = r.next()
    m = r.next()
    return m >> (k % 64)
