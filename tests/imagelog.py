"""Reads or damages the store's log on a disk image from the host (system/store/README.md, format).
  imagelog.py check DISK OBJECTS ROOT [torn]
                                        the log replays to OBJECTS objects and ROOT (64 hex digits or none),
                                        and the byte after it is 0 (with torn: any byte, the torn record's)
  imagelog.py tear DISK                 zeroes the second half of the log's last record, as a write torn
                                        in its middle would leave it
  imagelog.py tear-object DISK          zeroes the second half of the object of the log's last record (a
                                        put), its header left whole: a write torn in the object
  imagelog.py old DISK                  writes a log of format 1 (before wave 15: put = 0x01, length, object,
                                        checksum) holding "hello world", on a blank image
  imagelog.py sum DISK                  prints a checksum of the whole image

The log format (format 2, wave 15): put = 0x03, SHA-256 of the object (32 bytes), its length (8 bytes
little-endian), the CRC-32C of those 41 bytes (4 bytes little-endian), then the object; set_root =
0x02, the hash (32 bytes), the CRC-32C of those 33 bytes."""
import hashlib, struct, sys

def crc32c(data):
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF

def put_record(o):
    """A put record of format 2."""
    head = b"\x03" + hashlib.sha256(o).digest() + struct.pack("<Q", len(o))
    return head + struct.pack("<I", crc32c(head)) + o

def records(img):
    """Yields (offset, length, kind, payload) for each valid record, as recover replays them: a put's
    header must carry its checksum, its object fit and hash to the header's hash."""
    at = 0
    while at < len(img):
        tag = img[at]
        if tag == 3 and at + 45 <= len(img):
            if struct.unpack_from("<I", img, at + 41)[0] != crc32c(img[at:at + 41]):
                return
            n = struct.unpack_from("<Q", img, at + 33)[0]
            if at + 45 + n > len(img):
                return
            obj = bytes(img[at + 45:at + 45 + n])
            if hashlib.sha256(obj).digest() != bytes(img[at + 1:at + 33]):
                return
            yield at, 45 + n, "put", obj
            at += 45 + n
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
    if cmd == "old":
        o = b"hello world"
        body = b"\x01" + struct.pack("<Q", len(o)) + o
        rec = body + struct.pack("<I", crc32c(body))
        img[:] = bytes(len(img))
        img[0:len(rec)] = rec
        open(path, "wb").write(img)
        print("wrote a log of format 1 (%d bytes)" % len(rec))
        return
    recs = list(records(img))
    if cmd == "tear-object":
        at, n, kind, _ = recs[-1]
        if kind != "put":
            sys.exit("the last record is not a put")
        size = n - 45
        start = at + 45 + size // 2
        img[start:at + n] = bytes(at + n - start)
        open(path, "wb").write(img)
        print("tore the object of the record at %d (%d bytes) from byte %d" % (at, n, start))
        return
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
