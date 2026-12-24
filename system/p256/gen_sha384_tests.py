# Writes src/sha384_tests.rt: ECDSA P-256 with SHA-384 (`verify_der_sha384`). Signatures are made
# and checked by Python's `cryptography` (OpenSSL); each expected verdict is that package's.
# Usage: python3 -I gen_sha384_tests.py > src/sha384_tests.rt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature

N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
out = ["//! Written by `gen_sha384_tests.py` (do not edit by hand): ECDSA on P-256 with SHA-384.",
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

msg = b"P-256 with SHA-384"
for i in range(3):
    k = ec.generate_private_key(ec.SECP256R1()); pub = k.public_key()
    s = k.sign(msg, ec.ECDSA(hashes.SHA384()))
    assert ok(pub, s, msg, hashes.SHA384())
    case("sha384_valid_%d" % i, "verify_der_sha384", pub, msg, s, True)
    r, ss = decode_dss_signature(s)
    twin = encode_dss_signature(r, N - ss)
    case("sha384_high_s_%d" % i, "verify_der_sha384", pub, msg, twin, ok(pub, twin, msg, hashes.SHA384()))
    case("sha384_other_message_%d" % i, "verify_der_sha384", pub, msg + b".", s, ok(pub, s, msg + b".", hashes.SHA384()))
    bad = encode_dss_signature(r, ss ^ 1)
    case("sha384_s_flipped_%d" % i, "verify_der_sha384", pub, msg, bad, ok(pub, bad, msg, hashes.SHA384()))
    case("sha384_sig_as_sha256_%d" % i, "verify_der", pub, msg, s, ok(pub, s, msg, hashes.SHA256()))
    s256 = k.sign(msg, ec.ECDSA(hashes.SHA256()))
    case("sha256_sig_as_sha384_%d" % i, "verify_der_sha384", pub, msg, s256, ok(pub, s256, msg, hashes.SHA384()))
print("\n".join(out).rstrip())
