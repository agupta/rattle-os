# Writes src/sha256_tests.rt: ECDSA P-384 with SHA-256 (`verify_der_sha256`, ecdsa-with-SHA256 by a
# P-384 key). Signatures are made and checked by Python's `cryptography` (OpenSSL); each expected
# verdict is that package's.
# Usage: python3 -I gen_sha256_tests.py > src/sha256_tests.rt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature

N = 0xffffffffffffffffffffffffffffffffffffffffffffffffc7634d81f4372ddf581a0db248b0a77aecec196accc52973
out = ["//! Written by `gen_sha256_tests.py` (do not edit by hand): ECDSA on P-384 with SHA-256.",
       "//! Expected verdicts are Python `cryptography`'s (OpenSSL).", "", "use crate::*;", ""]

def lit(b): return 'b"' + "".join("\\x%02x" % x for x in b) + '"'

def ok(pub, sig, msg, h):
    try:
        pub.verify(sig, msg, ec.ECDSA(h)); return True
    except InvalidSignature:
        return False

def case(name, fn, pub, msg, sig, expect):
    kb = pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    out.extend(["#[test]", "#[partial]", "fn %s() {" % name,
                "    assert!(%s(%s, %s, %s) == %s);" % (fn, lit(kb), lit(msg), lit(sig), "true" if expect else "false"), "}", ""])

msg = b"P-384 with SHA-256"
for i in range(2):
    k = ec.generate_private_key(ec.SECP384R1()); pub = k.public_key()
    s = k.sign(msg, ec.ECDSA(hashes.SHA256()))
    assert ok(pub, s, msg, hashes.SHA256())
    case("sha256_valid_%d" % i, "verify_der_sha256", pub, msg, s, True)
    r, ss = decode_dss_signature(s)
    twin = encode_dss_signature(r, N - ss)
    case("sha256_high_s_%d" % i, "verify_der_sha256", pub, msg, twin, ok(pub, twin, msg, hashes.SHA256()))
    case("sha256_other_message_%d" % i, "verify_der_sha256", pub, msg + b".", s, ok(pub, s, msg + b".", hashes.SHA256()))
    bad = encode_dss_signature(r, ss ^ 1)
    case("sha256_s_flipped_%d" % i, "verify_der_sha256", pub, msg, bad, ok(pub, bad, msg, hashes.SHA256()))
    case("sha256_sig_as_sha384_%d" % i, "verify_der", pub, msg, s, ok(pub, s, msg, hashes.SHA384()))
    s384 = k.sign(msg, ec.ECDSA(hashes.SHA384()))
    case("sha384_sig_as_sha256_%d" % i, "verify_der_sha256", pub, msg, s384, ok(pub, s384, msg, hashes.SHA256()))
print("\n".join(out).rstrip())
