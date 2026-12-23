"""Reads or damages the store's log on a disk image from the host (system/store/README.md, format).
  imagelog.py check DISK OBJECTS ROOT [torn]
                                        the log replays to OBJECTS objects and ROOT (64 hex digits or none),
                                        and the byte after it is 0 (with torn: any byte, the torn record's)
  imagelog.py tear DISK                 zeroes the second half of the log's last record, as a write torn
                                        in its middle would leave it
  imagelog.py sum DISK                  prints a checksum of the whole image"""
import hashlib, struct, sys

def crc32c(data):
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF

def records(img):
    """Yields (offset, length, kind, payload) for each valid record, as recover replays them."""
    at = 0
    while at < len(img):
        tag = img[at]
        if tag == 1 and at + 13 <= len(img):
            n = struct.unpack_from("<Q", img, at + 1)[0]
            if at + 13 + n > len(img):
                return
            body = img[at:at + 9 + n]
            if struct.unpack_from("<I", img, at + 9 + n)[0] != crc32c(body):
                return
            yield at, 13 + n, "put", bytes(img[at + 9:at + 9 + n])
            at += 13 + n
        elif tag == 2 and at + 37 <= len(img):
            if struct.unpack_from("<I", img, at + 33)[0] != crc32c(img[at:at + 33]):
                return
            yield at, 37, "root", bytes(img[at + 1:at + 33])
            at += 37
        else:
            return

def main():
    cmd, path = sys.argv[1], sys.argv[2]
    img = bytearray(open(path, "rb").read())
    if cmd == "sum":
        print(hashlib.sha256(img).hexdigest())
        return
    recs = list(records(img))
    if cmd == "tear":
        at, n, _, _ = recs[-1]
        img[at + n // 2:at + n] = bytes(n - n // 2)
        open(path, "wb").write(img)
        print("tore the record at %d (%d bytes) from byte %d" % (at, n, at + n // 2))
        return
    objects, root = {}, None
    for _, _, kind, payload in recs:
        if kind == "put":
            objects.setdefault(hashlib.sha256(payload).hexdigest(), payload)
        else:
            root = payload.hex()
    end = recs[-1][0] + recs[-1][1] if recs else 0
    want_n, want_root = int(sys.argv[3]), sys.argv[4]
    stops = end == len(img) or img[end] == 0 or sys.argv[5:] == ["torn"]
    ok = len(objects) == want_n and (root or "none") == want_root and stops
    print("%s: log of %d records ends at %d, %d objects, root %s" % (path, len(recs), end, len(objects), root or "none"))
    if not ok:
        print("FAIL: wanted %d objects, root %s, and a 0 after the log" % (want_n, want_root))
        sys.exit(1)

main()
