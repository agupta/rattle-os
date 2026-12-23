"""Writes the expected ClientHello for fixed inputs, encoded independently from RFC 8446 4.1.2."""
import struct

def vec(n, b):
    return len(b).to_bytes(n, "big") + b

def ext(t, d):
    return struct.pack(">H", t) + vec(2, d)

def client_hello(random, public, name):
    exts = b""
    if name:
        exts += ext(0, vec(2, b"\x00" + vec(2, name)))
    exts += ext(43, vec(1, b"\x03\x04"))
    exts += ext(10, vec(2, b"\x00\x1d"))
    algs = [0x0403, 0x0804, 0x0807, 0x0503, 0x0805, 0x0806, 0x0401, 0x0501, 0x0601]
    exts += ext(13, vec(2, b"".join(struct.pack(">H", a) for a in algs)))
    exts += ext(51, vec(2, b"\x00\x1d" + vec(2, public)))
    body = b"\x03\x03" + random + vec(1, b"") + vec(2, b"\x13\x03") + vec(1, b"\x00") + vec(2, exts)
    return b"\x01" + vec(3, body)

def arr(b):
    return "[" + ", ".join("0x%02x" % x for x in b) + "]"

random = bytes(range(32))
public = bytes(range(100, 132))
for nm, name in (("HELLO_NAMED", b"example.com"), ("HELLO_UNNAMED", b"")):
    m = client_hello(random, public, name)
    print("const %s: [u8; %d] = %s;" % (nm, len(m), arr(m)))
