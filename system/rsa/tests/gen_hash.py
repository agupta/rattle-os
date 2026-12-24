#!/usr/bin/env python3
"""Writes src/hash_tests.rt: RSASSA-PKCS1-v1_5 and RSASSA-PSS with SHA-384 and SHA-512 (and the
generic entry points at SHA-256). Valid signatures are made and checked by Python's
`cryptography` package (OpenSSL) on this machine; each test's expected verdict is that
package's verdict for the same hash, padding and salt length (sLen = hLen, MGF1 with the same hash).

    python3 -I tests/gen_hash.py > src/hash_tests.rt
"""
import sys
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

H = {"Sha256": hashes.SHA256(), "Sha384": hashes.SHA384(), "Sha512": hashes.SHA512()}
HLEN = {"Sha256": 32, "Sha384": 48, "Sha512": 64}
tests = []


def lit(b):
    return 'b"' + "".join("\\x%02x" % x for x in b) + '"'


def ok(k, sig, msg, pad, hname):
    try:
        k.public_key().verify(sig, msg, pad, H[hname])
        return True
    except (InvalidSignature, ValueError):
        return False


def pss(hname, salt=None, mgf=None):
    return padding.PSS(mgf=padding.MGF1(H[mgf or hname]), salt_length=HLEN[hname] if salt is None else salt)


def case(name, doc, kind, hname, k, msg, sig, expect):
    n = k.public_key().public_numbers()
    nb = n.n.to_bytes((n.n.bit_length() + 7) // 8, "big")
    eb = n.e.to_bytes(3, "big")
    fn = "verify_pkcs1_v15" if kind == "pkcs1" else "verify_pss"
    tests.append(f'''
/// {doc}
#[test]
#[partial]
fn {name}() {{
    assert!({fn}(Hash::{hname}, {lit(nb)}, {lit(eb)}, {lit(msg)}, {lit(sig)}) == {"true" if expect else "false"});
}}
''')


def flip(b, i):
    b = bytearray(b)
    b[i] ^= 1
    return bytes(b)


keys = {bits: rsa.generate_private_key(public_exponent=65537, key_size=bits) for bits in (2048, 2049, 3072)}
msg = b"rattle-os: SHA-384 and SHA-512 signatures"
for hname in ("Sha384", "Sha512", "Sha256"):
    lo = hname.lower()
    for bits in (2048, 3072):
        k = keys[bits]
        s = k.sign(msg, padding.PKCS1v15(), H[hname])
        assert ok(k, s, msg, padding.PKCS1v15(), hname)
        case(f"pkcs1_{lo}_{bits}_valid", f"PKCS #1 v1.5, {hname}, {bits}-bit key: valid.", "pkcs1", hname, k, msg, s, True)
        case(f"pkcs1_{lo}_{bits}_flipped", f"PKCS #1 v1.5, {hname}: one bit of the signature flipped.", "pkcs1", hname, k, msg, flip(s, 7), ok(k, flip(s, 7), msg, padding.PKCS1v15(), hname))
        case(f"pkcs1_{lo}_{bits}_other_message", f"PKCS #1 v1.5, {hname}: another message.", "pkcs1", hname, k, msg + b"!", s, ok(k, s, msg + b"!", padding.PKCS1v15(), hname))
        p = pss(hname)
        s2 = k.sign(msg, p, H[hname])
        assert ok(k, s2, msg, p, hname)
        case(f"pss_{lo}_{bits}_valid", f"PSS, {hname}, MGF1-{hname}, salt of hLen, {bits}-bit key: valid.", "pss", hname, k, msg, s2, True)
        case(f"pss_{lo}_{bits}_flipped", f"PSS, {hname}: one bit of the signature flipped.", "pss", hname, k, msg, flip(s2, 9), ok(k, flip(s2, 9), msg, p, hname))
        case(f"pss_{lo}_{bits}_other_message", f"PSS, {hname}: another message.", "pss", hname, k, b"", s2, ok(k, s2, b"", p, hname))
        case(f"pss_{lo}_{bits}_pkcs1_sig", f"PSS, {hname}: a PKCS #1 v1.5 signature is refused.", "pss", hname, k, msg, s, False)
        case(f"pkcs1_{lo}_{bits}_pss_sig", f"PKCS #1 v1.5, {hname}: a PSS signature is refused.", "pkcs1", hname, k, msg, s2, False)
    k = keys[2048]
    if hname != "Sha256":
        # the hash must match
        s256 = k.sign(msg, padding.PKCS1v15(), hashes.SHA256())
        case(f"pkcs1_{lo}_given_sha256_sig", f"PKCS #1 v1.5 checked with {hname}: a SHA-256 signature is refused.", "pkcs1", hname, k, msg, s256, False)
        p256 = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)
        s256p = k.sign(msg, p256, hashes.SHA256())
        case(f"pss_{lo}_given_sha256_sig", f"PSS checked with {hname}: a SHA-256 PSS signature is refused.", "pss", hname, k, msg, s256p, False)
        # salt length other than hLen; MGF1 with another hash
        p32 = pss(hname, salt=32)
        s32 = k.sign(msg, p32, H[hname])
        assert ok(k, s32, msg, p32, hname)
        case(f"pss_{lo}_salt32", f"PSS, {hname} with a 32-byte salt (not hLen): refused.", "pss", hname, k, msg, s32, False)
        pm = pss(hname, mgf="Sha256")
        sm = k.sign(msg, pm, H[hname])
        assert ok(k, sm, msg, pm, hname)
        case(f"pss_{lo}_mgf1_sha256", f"PSS, {hname} with MGF1-SHA-256: refused.", "pss", hname, k, msg, sm, False)
        # a 2049-bit key: emLen = k - 1
        k9 = keys[2049]
        p = pss(hname)
        s9 = k9.sign(msg, p, H[hname])
        assert ok(k9, s9, msg, p, hname)
        case(f"pss_{lo}_2049_valid", f"PSS, {hname}, 2049-bit key (emLen = k - 1): valid.", "pss", hname, k9, msg, s9, True)
# SHA-384 against SHA-512 and back
k = keys[2048]
s = k.sign(msg, padding.PKCS1v15(), hashes.SHA384())
case("pkcs1_sha512_given_sha384_sig", "PKCS #1 v1.5 checked with SHA-512: a SHA-384 signature is refused.", "pkcs1", "Sha512", k, msg, s, False)
s = k.sign(msg, pss("Sha512"), hashes.SHA512())
case("pss_sha384_given_sha512_sig", "PSS checked with SHA-384: a SHA-512 signature is refused.", "pss", "Sha384", k, msg, s, False)

HEADER = '''//! Written by `tests/gen_hash.py` (do not edit by hand): RSASSA-PKCS1-v1_5 and RSASSA-PSS with
//! SHA-384 and SHA-512, and the generic entry points at SHA-256. Expected verdicts are Python
//! `cryptography`'s (OpenSSL) for the same hash, padding and salt length.

use crate::*;
'''
sys.stdout.write(HEADER + "".join(tests))
