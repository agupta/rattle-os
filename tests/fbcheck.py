#!/usr/bin/env python3
"""Check a screendump (PPM) against the picture tests/fb.c draws, every pixel.

usage: fbcheck.py NAME FILE.ppm
The picture is computed here independently: byte order in /fb is B, G, R, X,
so the screen shows (R, G, B) = (byte 2, byte 1, byte 0) and never byte 3.
"""
import sys

W, H = 1024, 768
name, path = sys.argv[1], sys.argv[2]


def fail(why):
    print("FAIL %s: %s" % (name, why))
    sys.exit(1)


try:
    data = open(path, "rb").read()
except OSError as e:
    fail(e)
parts = data.split(maxsplit=4)               # P6, width, height, maxval, pixels
if parts[:4] != [b"P6", str(W).encode(), str(H).encode(), b"255"] or len(parts[4]) != W * H * 3:
    fail("not a %dx%d P6 PPM: %r" % (W, H, parts[:4]))
got = parts[4]

want = bytearray(W * H * 3)
for y in range(H):
    for x in range(W):
        b, g, r = x & 255, y & 255, ((x >> 8) * 64 + (y >> 8) * 16 + ((x ^ y) & 15)) & 255
        want[3 * (y * W + x):3 * (y * W + x) + 3] = bytes([r, g, b])


def put(x, y, r, g, b):
    want[3 * (y * W + x):3 * (y * W + x) + 3] = bytes([r, g, b])


put(100, 100, 0xBB, 0xAA, 100)               # bytes B, AA, BB, CC
for y in range(400, 420):
    for i in range(40):
        put(500 + i, y, 0xFF if i >= 20 else 0, 0xFF if 10 <= i < 20 or i >= 30 else 0,
            0xFF if i < 10 or i >= 30 else 0)
put(W - 1, H - 1, 3, 2, 1)                   # bytes 1, 2, 3, 4

bad = [i // 3 for i in range(0, len(want), 3) if got[i:i + 3] != want[i:i + 3]]
if bad:
    p = bad[0]
    fail("%d pixels differ, first at (%d, %d): got %s want %s" % (
        len(bad), p % W, p // W, got[3 * p:3 * p + 3].hex(), want[3 * p:3 * p + 3].hex()))
# spot checks spelled out, so the byte order is visible here and not only in the loop
for (x, y, rgb) in [(500, 400, "0000ff"), (510, 400, "00ff00"), (520, 400, "ff0000"),
                    (530, 419, "ffffff"), (100, 100, "bbaa64"), (1023, 767, "030201")]:
    if got[3 * (y * W + x):3 * (y * W + x) + 3].hex() != rgb:
        fail("pixel (%d, %d) is not %s" % (x, y, rgb))
print("PASS %s: all %d pixels exact" % (name, W * H))
