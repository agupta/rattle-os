#!/usr/bin/env python3
"""Writes a disk for the desktop: a store whose root directory holds the DejaVu faces.

  tools/mkdisk.py OUT [SIZE_MIB]      (default 64)

The graphical browser (F5) reads its fonts from the root directory of the store on /disk
(system/desktop/README.md); on a blank disk it has none. The format is the store's log
(system/store/README.md): one record per object, then a directory object binding each name to
its object's SHA-256, then a root record naming the directory. The desktop appends to it.
"""
import hashlib, os, struct, sys

FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "system", "font", "data")


def crc32c(data):
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def put_record(o):
    head = b"\x03" + hashlib.sha256(o).digest() + struct.pack("<Q", len(o))
    return head + struct.pack("<I", crc32c(head)) + o


def root_record(h):
    head = b"\x02" + h
    return head + struct.pack("<I", crc32c(head))


def directory(entries):
    return b"RDIR" + b"".join(bytes([len(n)]) + n + h for n, h in sorted(entries))


def main():
    out = sys.argv[1]
    size = (int(sys.argv[2]) if len(sys.argv) > 2 else 64) << 20
    faces = [(n.encode(), open(os.path.join(FONTS, n), "rb").read())
             for n in sorted(os.listdir(FONTS)) if n.endswith(".ttf")]
    d = directory([(n, hashlib.sha256(b).digest()) for n, b in faces])
    log = b"".join(put_record(b) for _, b in faces) + put_record(d) + root_record(hashlib.sha256(d).digest())
    with open(out, "wb") as f:
        f.write(log)
        f.truncate(size)


main()
