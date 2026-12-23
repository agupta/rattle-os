"""Writes record-layer test vectors, computed independently with Python's `cryptography` package."""
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

def arr(b):
    return "[" + ", ".join("0x%02x" % x for x in b) + "]"

key = bytes((7 * i + 1) % 256 for i in range(32))
iv = bytes((13 * i + 5) % 256 for i in range(12))

def protect(seq, ty, content):
    inner = content + bytes([ty])
    n = len(inner) + 16
    hdr = bytes([23, 3, 3, n >> 8, n & 255])
    nonce = bytes(a ^ b for a, b in zip(iv, (0).to_bytes(4, "big") + seq.to_bytes(8, "big")))
    return hdr + ChaCha20Poly1305(key).encrypt(nonce, inner, hdr)

print("const KEY: [u8; 32] = %s;" % arr(key))
print("const IV: [u8; 12] = %s;" % arr(iv))
print("const REC0: [u8; %d] = %s;" % (len(protect(0, 23, b"hello")), arr(protect(0, 23, b"hello"))))
print("const REC1: [u8; %d] = %s;" % (len(protect(1, 22, b"world!")), arr(protect(1, 22, b"world!"))))
# A record whose inner plaintext has padding zeros after the type (we never write these, but must read them).
inner = b"pad" + bytes([23]) + bytes(5)
n = len(inner) + 16
hdr = bytes([23, 3, 3, n >> 8, n & 255])
nonce = bytes(a ^ b for a, b in zip(iv, bytes(12)))
padded = hdr + ChaCha20Poly1305(key).encrypt(nonce, inner, hdr)
print("const PADDED0: [u8; %d] = %s;" % (len(padded), arr(padded)))
