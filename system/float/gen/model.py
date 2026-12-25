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
