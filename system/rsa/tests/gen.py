#!/usr/bin/env python3
"""Writes src/tests.rt: RSA signature tests whose expected results come from Python's `cryptography`
package (OpenSSL) and from plain Python arithmetic, run on this machine. Each signature that should
verify is also checked here with `cryptography`'s own verifier before it is written.

    python3 -I tests/gen.py > src/tests.rt
"""
import hashlib
import secrets
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


def h(b):
    return b.hex()


def ib(x, k):
    return x.to_bytes(k, "big")


def klen(n):
    return (n.bit_length() + 7) // 8


def key(bits, e=65537):
    k = rsa.generate_private_key(public_exponent=e, key_size=bits)
    return k, k.private_numbers()


def pkcs1_sign(k, msg):
    return k.sign(msg, padding.PKCS1v15(), hashes.SHA256())


def pkcs1_ok(k, msg, sig):
    try:
        k.public_key().verify(sig, msg, padding.PKCS1v15(), hashes.SHA256())
        return True
    except InvalidSignature:
        return False


def pss_pad():
    return padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)


def pss_sign(k, msg):
    return k.sign(msg, pss_pad(), hashes.SHA256())


def pss_ok(k, msg, sig):
    try:
        k.public_key().verify(sig, msg, pss_pad(), hashes.SHA256())
        return True
    except InvalidSignature:
        return False


def raw_sign(priv, em_int):
    return pow(em_int, priv.d, priv.public_numbers.n)


tests = []


def case(name, doc, fn, n, e, msg, sig, expect):
    tests.append(f'''
/// {doc}
#[test]
#[partial]
fn {name}() {{
    let n = hex("{h(n)}");
    let e = hex("{h(e)}");
    let msg = hex("{h(msg)}");
    let sig = hex("{h(sig)}");
    assert!({fn}(&n, &e, &msg, &sig) == {"true" if expect else "false"});
}}
''')


def flip(b, i, bit=1):
    b = bytearray(b)
    b[i] ^= bit
    return bytes(b)


def icbrt(x):
    lo, hi = 0, 1 << ((x.bit_length() + 2) // 3 + 1)
    while lo < hi:
        mid = (lo + hi) // 2
        if mid ** 3 < x:
            lo = mid + 1
        else:
            hi = mid
    return lo


def pkcs1_cases():
    f = "verify_pkcs1_v15_sha256"
    for bits in (2048, 3072, 4096):
        k, priv = key(bits)
        n = priv.public_numbers.n
        e = priv.public_numbers.e
        kk = klen(n)
        nb, eb = ib(n, kk), ib(e, 3)
        msg = secrets.token_bytes(37)
        sig = pkcs1_sign(k, msg)
        assert pkcs1_ok(k, msg, sig)
        case(f"pkcs1_{bits}_valid", f"PKCS#1 v1.5, {bits}-bit key: a signature made by `cryptography` verifies.", f, nb, eb, msg, sig, True)
        bad = flip(sig, len(sig) // 2)
        assert not pkcs1_ok(k, msg, bad)
        case(f"pkcs1_{bits}_flipped_sig", f"PKCS#1 v1.5, {bits}-bit key: one bit of the signature flipped.", f, nb, eb, msg, bad, False)
        badm = flip(msg, 0, 0x80)
        assert not pkcs1_ok(k, badm, sig)
        case(f"pkcs1_{bits}_other_message", f"PKCS#1 v1.5, {bits}-bit key: the signature of another message.", f, nb, eb, badm, sig, False)
        if bits == 2048:
            empty = b""
            sig0 = pkcs1_sign(k, empty)
            assert pkcs1_ok(k, empty, sig0)
            case("pkcs1_2048_empty_message", "PKCS#1 v1.5: the empty message.", f, nb, eb, empty, sig0, True)
            big = secrets.token_bytes(1000)
            sigb = pkcs1_sign(k, big)
            assert pkcs1_ok(k, big, sigb)
            case("pkcs1_2048_long_message", "PKCS#1 v1.5: a 1000-byte message (several SHA-256 blocks).", f, nb, eb, big, sigb, True)
            case("pkcs1_2048_n_leading_zero", "PKCS#1 v1.5: the modulus with a leading zero byte (as DER writes it) still gives k = 256.", f, b"\0" + nb, b"\0" + eb, msg, sig, True)
            case("pkcs1_2048_sig_short", "PKCS#1 v1.5: the signature without its first byte (length k - 1).", f, nb, eb, msg, sig[1:], False)
            case("pkcs1_2048_sig_long", "PKCS#1 v1.5: the signature with a zero byte in front (length k + 1).", f, nb, eb, msg, b"\0" + sig, False)
            s_plus_n = int.from_bytes(sig, "big") + n
            if s_plus_n < 256 ** kk:
                case("pkcs1_2048_sig_plus_n", "PKCS#1 v1.5: s + n, which is congruent but not below n (RSAVP1 must refuse it).", f, nb, eb, msg, ib(s_plus_n, kk), False)
            case("pkcs1_2048_sig_is_n", "PKCS#1 v1.5: s = n.", f, nb, eb, msg, nb, False)
            case("pkcs1_2048_wrong_e", "PKCS#1 v1.5: the right signature checked with e = 3.", f, nb, b"\x03", msg, sig, False)
            # Encodings that lenient parsers have accepted, signed with the private key.
            H = hashlib.sha256(msg).digest()
            T = SHA256_PREFIX + H
            def em(ps_len, t, tail=b""):
                return b"\x00\x01" + b"\xff" * ps_len + b"\x00" + t + tail
            good = em(kk - len(T) - 3, T)
            assert ib(raw_sign(priv, int.from_bytes(good, "big")), kk) == sig
            no_null = bytes.fromhex("302f300b0609608648016503040201") + bytes.fromhex("0420") + H
            v = em(kk - len(no_null) - 3, no_null)
            case("pkcs1_2048_digestinfo_without_null", "PKCS#1 v1.5: DigestInfo without the NULL parameters (a valid BER-ish variant), signed with d.", f, nb, eb, msg, ib(raw_sign(priv, int.from_bytes(v, "big")), kk), False)
            v = em(kk - len(T) - 3 - 8, T, secrets.token_bytes(8))
            case("pkcs1_2048_trailing_garbage", "PKCS#1 v1.5: 8 bytes of garbage after the hash (PS shortened), signed with d.", f, nb, eb, msg, ib(raw_sign(priv, int.from_bytes(v, "big")), kk), False)
            v = bytearray(good)
            v[5] = 0xfe
            case("pkcs1_2048_ps_not_ff", "PKCS#1 v1.5: one PS byte is 0xfe, signed with d.", f, nb, eb, msg, ib(raw_sign(priv, int.from_bytes(bytes(v), "big")), kk), False)
            v = b"\x00\x02" + good[2:]
            case("pkcs1_2048_block_type_2", "PKCS#1 v1.5: block type 02 instead of 01, signed with d.", f, nb, eb, msg, ib(raw_sign(priv, int.from_bytes(v, "big")), kk), False)
            v = em(6, T)
            v = b"\x00" * (kk - len(v)) + v
            case("pkcs1_2048_short_ps_left_padded", "PKCS#1 v1.5: PS of 6 bytes, the rest zeros in front, signed with d.", f, nb, eb, msg, ib(raw_sign(priv, int.from_bytes(v, "big")), kk), False)
    # e = 3: a real signature verifies, and Bleichenbacher's 2006 forgery shape does not.
    k3, priv3 = key(3072, 3)
    n3 = priv3.public_numbers.n
    kk3 = klen(n3)
    msg = b"Bleichenbacher e=3"
    sig = pkcs1_sign(k3, msg)
    assert pkcs1_ok(k3, msg, sig)
    case("pkcs1_e3_valid", "PKCS#1 v1.5, e = 3, 3072-bit key: a real signature verifies.", "verify_pkcs1_v15_sha256", ib(n3, kk3), b"\x03", msg, sig, True)
    T = SHA256_PREFIX + hashlib.sha256(msg).digest()
    prefix = b"\x00\x01\xff\xff\xff\xff\x00" + T
    garbage_len = kk3 - len(prefix)
    lo = int.from_bytes(prefix + b"\x00" * garbage_len, "big")
    hi = int.from_bytes(prefix + b"\xff" * garbage_len, "big")
    s = icbrt(lo)
    assert lo <= s ** 3 <= hi and s ** 3 < n3
    forged = ib(s, kk3)
    assert not pkcs1_ok(k3, msg, forged)
    case("pkcs1_e3_bleichenbacher_forgery", "PKCS#1 v1.5, e = 3: a cube root whose cube is 00 01 ff ff ff ff 00 T followed by garbage (Bleichenbacher 2006) is refused.", "verify_pkcs1_v15_sha256", ib(n3, kk3), b"\x03", msg, forged, False)
    # Degenerate keys: no panic, never valid.
    case("pkcs1_modulus_empty", "PKCS#1 v1.5: modulus 0 (no bytes) and an empty signature.", "verify_pkcs1_v15_sha256", b"", b"\x01\x00\x01", b"x", b"", False)
    case("pkcs1_modulus_zero_bytes", "PKCS#1 v1.5: modulus 0 written as zero bytes.", "verify_pkcs1_v15_sha256", b"\0\0\0", b"\x01\x00\x01", b"x", b"", False)
    nb2 = ib(n3, kk3)
    even = ib(n3 - 1, kk3)
    case("pkcs1_modulus_even", "PKCS#1 v1.5: an even modulus (n - 1 of a real key) with that key's signature.", "verify_pkcs1_v15_sha256", even, b"\x03", msg, sig, False)
    case("pkcs1_exponent_empty", "PKCS#1 v1.5: e = 0 (no bytes): m = 1, which is no valid encoding.", "verify_pkcs1_v15_sha256", nb2, b"", msg, sig, False)
    case("pkcs1_small_modulus", "PKCS#1 v1.5: a 61-byte modulus is too short for SHA-256's T (k < tLen + 11).", "verify_pkcs1_v15_sha256", b"\xff" * 61, b"\x03", msg, b"\x01" * 61, False)


HEADER = '''//! Tests, written by `tests/gen.py` (do not edit by hand). Signatures that should verify were made
//! and checked by Python's `cryptography` package (OpenSSL) on this machine; the others are
//! corrupted or forged in plain Python. They run, and are proved safe, but their assertions are
//! only checked when they run.

use crate::*;
use crate::big::*;

fn nibble(c: u8) -> u8
    ensures { result < 16 }
{
    if c >= 97 {
        (c - 87) % 16
    } else if c >= 65 {
        (c - 55) % 16
    } else if c >= 48 {
        (c - 48) % 16
    } else {
        0
    }
}

#[partial]
fn hex(s: &str) -> Vec<u8> {
    let mut out = Vec::new();
    let mut high: u8 = 0;
    let mut odd = false;
    for &c in s.as_bytes() {
        if odd {
            out.push((high % 16) * 16 + nibble(c));
            odd = false;
        } else {
            high = nibble(c);
            odd = true;
        }
    }
    out
}
'''


def bignum_cases():
    n = secrets.randbits(4096) | (1 << 4095) | 1
    s = secrets.randbelow(n)
    m = pow(s, 65537, n)
    tests.append(f'''
/// A 4096-bit modular power with e = 65537 (expected value from Python's pow).
#[test]
#[partial]
fn mod_pow_4096() {{
    let n = from_be_bytes(&hex("{h(ib(n, 512))}"));
    let s = from_be_bytes(&hex("{h(ib(s, 512))}"));
    let e = from_be_bytes(&hex("010001"));
    assert!(positive(&n));
    let m = mod_pow(&s, &e, &n);
    assert!(to_be_bytes(&m, 512) == hex("{h(ib(m, 512))}"));
}}
''')
    a = secrets.randbits(1500)
    b = secrets.randbits(900)
    md = secrets.randbits(1000) | 1
    ea = secrets.randbits(70)
    tests.append(f'''
/// BigUint operations against Python's integers.
#[test]
#[partial]
fn biguint_ops() {{
    let a = BigUint::from_be_bytes(&hex("{h(ib(a, 188))}"));
    let b = BigUint::from_be_bytes(&hex("{h(ib(b, 113))}"));
    let m = BigUint::from_be_bytes(&hex("{h(ib(md, 125))}"));
    let ea = BigUint::from_be_bytes(&hex("{h(ib(ea, 9))}"));
    let zero = BigUint::from_be_bytes(&hex(""));
    assert!(a.add(&b).to_be_bytes(189) == Some(hex("{h(ib(a + b, 189))}")));
    assert!(a.sub(&b).to_be_bytes(188) == Some(hex("{h(ib(a - b, 188))}")));
    assert!(b.sub(&a).to_be_bytes(1) == Some(hex("00")));
    assert!(a.mul(&b).to_be_bytes(301) == Some(hex("{h(ib(a * b, 301))}")));
    assert!(a.lt(&b) == {str(a < b).lower()});
    assert!(b.lt(&a) == {str(b < a).lower()});
    assert!(a.eq(&a));
    assert!(!a.eq(&b));
    assert!(a.to_be_bytes(10) == None);
    match a.mod_mul(&b, &m) {{
        Some(r) => assert!(r.to_be_bytes(125) == Some(hex("{h(ib(a * b % md, 125))}"))),
        None => assert!(false),
    }}
    match a.mod_pow(&ea, &m) {{
        Some(r) => assert!(r.to_be_bytes(125) == Some(hex("{h(ib(pow(a, ea, md), 125))}"))),
        None => assert!(false),
    }}
    match a.mod_pow(&ea, &zero) {{
        Some(_) => assert!(false),
        None => {{}}
    }}
}}
''')


def mgf1(seed, length):
    t = b""
    c = 0
    while len(t) < length:
        t += hashlib.sha256(seed + c.to_bytes(4, "big")).digest()
        c += 1
    return t[:length]


def pss_em(msg, em_bits, salt=None, trailer=0xBC, ps_byte=0, sep=1):
    """EMSA-PSS-ENCODE (RFC 8017 9.1.1) written here from the RFC, with knobs to break it."""
    em_len = (em_bits + 7) // 8
    salt = secrets.token_bytes(32) if salt is None else salt
    m_hash = hashlib.sha256(msg).digest()
    hh = hashlib.sha256(b"\0" * 8 + m_hash + salt).digest()
    ps = bytes([ps_byte]) + b"\0" * (em_len - len(salt) - 32 - 3) if ps_byte else b"\0" * (em_len - len(salt) - 34)
    db = ps + bytes([sep]) + salt
    masked = bytearray(x ^ y for x, y in zip(db, mgf1(hh, em_len - 33)))
    masked[0] &= 0xFF >> (8 * em_len - em_bits)
    return bytes(masked) + hh + bytes([trailer])


def pss_cases():
    f = "verify_pss_sha256"
    for bits in (2048, 3072, 4096):
        k, priv = key(bits)
        n = priv.public_numbers.n
        e = priv.public_numbers.e
        kk = klen(n)
        nb, eb = ib(n, kk), ib(e, 3)
        msg = secrets.token_bytes(41)
        sig = pss_sign(k, msg)
        assert pss_ok(k, msg, sig)
        case(f"pss_{bits}_valid", f"PSS, {bits}-bit key: a signature made by `cryptography` verifies.", f, nb, eb, msg, sig, True)
        bad = flip(sig, len(sig) // 3)
        assert not pss_ok(k, msg, bad)
        case(f"pss_{bits}_flipped_sig", f"PSS, {bits}-bit key: one bit of the signature flipped.", f, nb, eb, msg, bad, False)
        badm = flip(msg, 5, 0x10)
        assert not pss_ok(k, badm, sig)
        case(f"pss_{bits}_other_message", f"PSS, {bits}-bit key: the signature of another message.", f, nb, eb, badm, sig, False)
        if bits == 2048:
            empty = b""
            sig0 = pss_sign(k, empty)
            assert pss_ok(k, empty, sig0)
            case("pss_2048_empty_message", "PSS: the empty message.", f, nb, eb, empty, sig0, True)
            big = secrets.token_bytes(1000)
            sigb = pss_sign(k, big)
            assert pss_ok(k, big, sigb)
            case("pss_2048_long_message", "PSS: a 1000-byte message.", f, nb, eb, big, sigb, True)
            case("pss_2048_sig_short", "PSS: the signature without its first byte.", f, nb, eb, msg, sig[1:], False)
            case("pss_2048_sig_long", "PSS: the signature with a zero byte in front.", f, nb, eb, msg, b"\0" + sig, False)
            case("pss_2048_n_leading_zero", "PSS: the modulus with a leading zero byte still verifies.", f, b"\0" + nb, eb, msg, sig, True)
            s20 = k.sign(msg, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=20), hashes.SHA256())
            case("pss_2048_salt_20", "PSS: a signature with a 20-byte salt (only sLen = 32 is accepted).", f, nb, eb, msg, s20, False)
            s0 = k.sign(msg, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=0), hashes.SHA256())
            case("pss_2048_salt_0", "PSS: a signature with an empty salt.", f, nb, eb, msg, s0, False)
            sh1 = k.sign(msg, padding.PSS(mgf=padding.MGF1(hashes.SHA1()), salt_length=32), hashes.SHA256())
            case("pss_2048_mgf1_sha1", "PSS: MGF1 with SHA-1 instead of SHA-256.", f, nb, eb, msg, sh1, False)
            p1 = pkcs1_sign(k, msg)
            case("pss_2048_pkcs1_sig", "PSS: a PKCS#1 v1.5 signature of the same message.", f, nb, eb, msg, p1, False)
            case("pkcs1_2048_pss_sig", "PKCS#1 v1.5: a PSS signature of the same message.", "verify_pkcs1_v15_sha256", nb, eb, msg, sig, False)
            # Our own encoder, cross-checked against cryptography's verifier.
            em_bits = n.bit_length() - 1
            own = ib(raw_sign(priv, int.from_bytes(pss_em(msg, em_bits), "big")), kk)
            assert pss_ok(k, msg, own)
            case("pss_2048_own_encoding", "PSS: an encoding written here from 9.1.1, which `cryptography` also accepts.", f, nb, eb, msg, own, True)
            for name, doc, kw in [
                ("trailer", "the last byte 0xbd instead of 0xbc", dict(trailer=0xBD)),
                ("ps_nonzero", "a nonzero byte in the padding PS", dict(ps_byte=1)),
                ("no_separator", "0x02 instead of the 0x01 before the salt", dict(sep=2)),
            ]:
                em = pss_em(msg, em_bits, **kw)
                bs = ib(raw_sign(priv, int.from_bytes(em, "big")), kk)
                assert not pss_ok(k, msg, bs)
                case(f"pss_2048_{name}", f"PSS: {doc}.", f, nb, eb, msg, bs, False)
    # modBits = 8 (k - 1) + 1: emLen = k - 1, so EM is one byte shorter than the signature.
    for bits in (2049, 2050):
        k, priv = key(bits)
        n = priv.public_numbers.n
        kk = klen(n)
        nb, eb = ib(n, kk), ib(65537, 3)
        msg = secrets.token_bytes(19)
        sig = pss_sign(k, msg)
        assert pss_ok(k, msg, sig)
        case(f"pss_{bits}_valid", f"PSS, {bits}-bit key (emBits = {bits - 1}): a valid signature.", f, nb, eb, msg, sig, True)
        if bits == 2050:
            while True:
                em = pss_em(msg, bits - 1)
                em = bytes([em[0] | 0x02]) + em[1:]
                if int.from_bytes(em, "big") < n:
                    break
            bs = ib(raw_sign(priv, int.from_bytes(em, "big")), kk)
            assert not pss_ok(k, msg, bs)
            case("pss_2050_top_bit_set", "PSS, 2050-bit key: a bit above emBits set in the first byte of EM.", f, nb, eb, msg, bs, False)
        else:
            m_big = n - 1
            bs = ib(raw_sign(priv, m_big), kk)
            case("pss_2049_m_too_large", "PSS, 2049-bit key: m = n - 1 does not fit in emLen = k - 1 bytes.", f, nb, eb, msg, bs, False)
    case("pss_modulus_empty", "PSS: an empty modulus.", f, b"", b"\x01\x00\x01", b"x", b"", False)
    case("pss_modulus_zero", "PSS: a modulus of zero bytes.", f, b"\0\0", b"\x01\x00\x01", b"x", b"\0\0", False)
    case("pss_modulus_even", "PSS: an even 2048-bit modulus.", f, b"\xc0" + b"\0" * 255, b"\x01\x00\x01", b"x", b"\x05" * 256, False)
    case("pss_modulus_small", "PSS: a 61-byte modulus, too small for emLen >= 66.", f, b"\xff" * 61, b"\x03", b"x", b"\x02" * 61, False)


def main():
    sections = sys.argv[1:] or ["bignum", "pkcs1", "pss"]
    if "bignum" in sections:
        bignum_cases()
    if "pkcs1" in sections:
        pkcs1_cases()
    if "pss" in sections and "pss_cases" in globals():
        globals()["pss_cases"]()
    sys.stdout.write(HEADER + "".join(tests))


if __name__ == "__main__":
    main()
