"""Converts the demo's raw output (or a PPM) to PNG, composited over a light checkerboard.

    python3 -I topng.py IN OUT.png [SCALE]
"""
import struct
import sys
import zlib


def read(path):
    b = open(path, 'rb').read()
    if b[:2] == b'P6':
        parts = b.split(maxsplit=4)
        w, h = int(parts[1]), int(parts[2])
        data = parts[4]
        return w, h, [0xff000000 | data[3 * i] << 16 | data[3 * i + 1] << 8 | data[3 * i + 2] for i in range(w * h)]
    w, h = struct.unpack('<II', b[:8])
    return w, h, list(struct.unpack('<%dI' % (w * h), b[8:8 + 4 * w * h]))


def png(path, w, h, rows):
    def chunk(t, d):
        c = struct.pack('>I', len(d)) + t + d
        return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    raw = b''.join(b'\x00' + bytes(r) for r in rows)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def main():
    w, h, px = read(sys.argv[1])
    s = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    rows = []
    for y in range(h * s):
        r = []
        for x in range(w * s):
            p = px[(y // s) * w + x // s]
            a = p >> 24 & 255
            bg = 235 if ((x // s // 8 + y // s // 8) % 2) else 255
            for sh in (16, 8, 0):
                c = p >> sh & 255
                r.append(min(255, c + (bg * (255 - a) + 127) // 255))
        rows.append(r)
    png(sys.argv[2], w * s, h * s, rows)


if __name__ == '__main__':
    main()
