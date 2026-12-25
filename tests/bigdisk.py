"""Writes a disk image whose log holds many objects (system/store/README.md, the log format, format 2).
  bigdisk.py DISK SIZE_MIB COUNT OBJECT_BYTES
      a disk of SIZE_MIB MiB: COUNT distinct objects of OBJECT_BYTES bytes each (object k is the line
      "object k" repeated), then a set_root to the last one, then zeros. Prints, one a line: the
      first object's hash, the last one's, and the log's end."""
import hashlib, struct, sys

def crc32c(data):
    crc = 0xFFFFFFFF
    table = crc32c.table
    for b in data:
        crc = (crc >> 8) ^ table[(crc ^ b) & 0xFF]
    return crc ^ 0xFFFFFFFF

def _table():
    t = []
    for n in range(256):
        c = n
        for _ in range(8):
            c = (c >> 1) ^ (0x82F63B78 if c & 1 else 0)
        t.append(c)
    return t

crc32c.table = _table()

def sealed(body):
    return body + struct.pack("<I", crc32c(body))

def obj(k, size):
    line = b"object %d\n" % k
    return (line * (size // len(line) + 1))[:size]

def main():
    path, mib, count, size = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    total = mib << 20
    hashes = []
    with open(path, "wb") as f:
        at = 0
        for k in range(count):
            o = obj(k, size)
            h = hashlib.sha256(o).digest()
            rec = sealed(b"\x03" + h + struct.pack("<Q", len(o))) + o
            f.write(rec)
            at += len(rec)
            hashes.append(h)
        rec = sealed(b"\x02" + hashes[-1])
        f.write(rec)
        at += len(rec)
        if at + 1 > total:
            sys.exit("the log does not fit")
        f.truncate(total)
    print(hashes[0].hex())
    print(hashes[-1].hex())
    print(at)

main()
