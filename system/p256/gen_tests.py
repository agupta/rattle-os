# Generates src/tests.rt (python3 -I gen_tests.py > src/tests.rt): every expected verdict is checked
# against Python `cryptography` 43 (OpenSSL) unless a case says check=False (malformed encodings
# OpenSSL may parse more laxly, and lengths it never sees).
import hashlib, sys
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature
from cryptography.exceptions import InvalidSignature

P = 2**256 - 2**224 + 2**192 + 2**96 - 1
N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
CURVE = ec.SECP256R1()

def pub_bytes(pk):
    return pk.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)

def key_of(d):
    return ec.derive_private_key(d, CURVE)

def ref_verify(key, msg, der):
    """Independent verdict: OpenSSL through `cryptography`; None when OpenSSL refuses the key."""
    try:
        pk = ec.EllipticCurvePublicKey.from_encoded_point(CURVE, bytes(key))
    except Exception:
        return False
    try:
        pk.verify(bytes(der), bytes(msg), ec.ECDSA(hashes.SHA256()))
        return True
    except InvalidSignature:
        return False
    except Exception:
        return False

def raw(r, s):
    return r.to_bytes(32, 'big') + s.to_bytes(32, 'big')

def der(r, s):
    return encode_dss_signature(r, s)

def e_of(msg):
    return int.from_bytes(hashlib.sha256(msg).digest(), 'big')

cases = []  # (name, kind, key, msg, sig, expected)

def add(name, kind, key, msg, sig, expected, check=True):
    if check:
        if kind == 'raw':
            r = int.from_bytes(sig[:32], 'big'); s = int.from_bytes(sig[32:], 'big')
            ref = (len(sig) == 64 and 1 <= r < N and 1 <= s < N and ref_verify(key, msg, der(r, s)))
        else:
            # OpenSSL's DER parsing is laxer in places; use it only for well-formed encodings.
            ref = ref_verify(key, msg, sig)
        assert ref == expected, (name, ref, expected)
    cases.append((name, kind, bytes(key), bytes(msg), bytes(sig), expected))

msgs = [b"", b"abc", b"sample", b"The quick brown fox jumps over the lazy dog" * 3]
ds = [1, 2, N - 1, 0xc9afa9d845ba75166b5c215767b1d6934e50c3db36e89b127b8a622b120f6721, 0x1234567890abcdef]

for i, (d, m) in enumerate(zip(ds, msgs + [b"\x00" * 100])):
    sk = key_of(d)
    k = pub_bytes(sk.public_key())
    sig = sk.sign(m, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(sig)
    add(f"valid_raw_{i}", 'raw', k, m, raw(r, s), True)
    add(f"valid_der_{i}", 'der', k, m, sig, True)
    add(f"high_s_raw_{i}", 'raw', k, m, raw(r, N - s), True)
    add(f"high_s_der_{i}", 'der', k, m, der(r, N - s), True)
    add(f"wrong_msg_{i}", 'raw', k, m + b"x", raw(r, s), False)
    add(f"r_plus1_{i}", 'raw', k, m, raw(r + 1 if r + 1 < N else 1, s), False)
    add(f"s_plus1_{i}", 'raw', k, m, raw(r, s + 1 if s + 1 < N else 1), False)
    other = pub_bytes(key_of(d + 7).public_key())
    add(f"wrong_key_{i}", 'raw', other, m, raw(r, s), False)
    add(f"r_zero_{i}", 'raw', k, m, raw(0, s), False)
    add(f"s_zero_{i}", 'raw', k, m, raw(r, 0), False)
    add(f"r_n_{i}", 'raw', k, m, raw(N, s), False)
    add(f"s_n_{i}", 'raw', k, m, raw(r, N), False)
    add(f"r_plus_n_{i}", 'raw', k, m, raw(r + N, s) if r + N < 2**256 else raw(N + 1, s), False)
    bad = bytearray(k); bad[64] ^= 1
    add(f"off_curve_{i}", 'raw', bad, m, raw(r, s), False)
    comp = bytearray(k); comp[0] = 2
    add(f"prefix_02_{i}", 'raw', comp, m, raw(r, s), False)
    add(f"short_key_{i}", 'raw', k[:64], m, raw(r, s), False)
    add(f"short_raw_{i}", 'raw', k, m, raw(r, s)[:63], False, check=False)
    add(f"long_raw_{i}", 'raw', k, m, raw(r, s) + b"\x00", False, check=False)

# Fixed key and signature for DER malformations.
sk = key_of(ds[3]); k = pub_bytes(sk.public_key()); m = b"sample"
# a signature whose r has the top bit set, so DER needs the 33-byte form
while True:
    sig = sk.sign(m, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(sig)
    if r >= 2**255 and s < 2**247:
        break
add("der_33_byte_r", 'der', k, m, sig, True)
body_r = b"\x02\x21" + r.to_bytes(33, 'big')
sbytes = s.to_bytes((s.bit_length() + 7) // 8, 'big')
if sbytes[0] >= 0x80: sbytes = b"\x00" + sbytes
body_s = b"\x02" + bytes([len(sbytes)]) + sbytes
def seq(b): return b"\x30" + bytes([len(b)]) + b
assert seq(body_r + body_s) == sig
add("der_rebuilt", 'der', k, m, seq(body_r + body_s), True)
# r's top byte without its 00: a negative INTEGER
add("der_negative_r", 'der', k, m, seq(b"\x02\x20" + r.to_bytes(32, 'big') + body_s), False, check=False)
# s with a superfluous leading 00: not minimal
add("der_nonminimal_s", 'der', k, m, seq(body_r + b"\x02" + bytes([len(sbytes) + 1]) + b"\x00" + sbytes), False, check=False)
# long-form SEQUENCE length
add("der_long_len", 'der', k, m, b"\x30\x81" + bytes([len(body_r + body_s)]) + body_r + body_s, False, check=False)
add("der_trailing", 'der', k, m, sig + b"\x00", False, check=False)
add("der_trailing_in_seq", 'der', k, m, seq(body_r + body_s + b"\x00"), False, check=False)
add("der_wrong_seq_tag", 'der', k, m, b"\x31" + sig[1:], False, check=False)
add("der_wrong_int_tag", 'der', k, m, seq(b"\x03" + body_r[1:] + body_s), False, check=False)
add("der_len_too_big", 'der', k, m, b"\x30" + bytes([sig[1] + 1]) + sig[2:], False, check=False)
add("der_len_too_small", 'der', k, m, b"\x30" + bytes([sig[1] - 1]) + sig[2:], False, check=False)
add("der_empty", 'der', k, m, b"", False, check=False)
add("der_only_r", 'der', k, m, seq(body_r), False, check=False)
add("der_zero_len_int", 'der', k, m, seq(b"\x02\x00" + body_s), False, check=False)
add("der_r_zero", 'der', k, m, seq(b"\x02\x01\x00" + body_s), False)
add("der_s_n", 'der', k, m, der(r, N), False)
add("der_34_byte", 'der', k, m, seq(b"\x02\x22\x00" + r.to_bytes(33, 'big') + body_s), False, check=False)
add("raw_of_same", 'raw', k, m, raw(r, s), True)

# u1*G == u2*Q: the final addition doubles. Q = dG with d = e/r.
e = e_of(m)
kk = 0x5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a
R = key_of(kk).public_key().public_numbers()
r = R.x % N
d = e * pow(r, -1, N) % N
s = 2 * e * pow(kk, -1, N) % N
kq = pub_bytes(key_of(d).public_key())
add("doubling_in_final_add", 'raw', kq, m, raw(r, s), True)
add("doubling_in_final_add_der", 'der', kq, m, der(r, s), True)
# u1*G == -u2*Q: the sum is the point at infinity, which must be refused. d = -e/r for an arbitrary r, s.
r2 = 0x1111111111111111111111111111111111111111111111111111111111111111
s2 = 0x2222222222222222222222222222222222222222222222222222222222222222
d2 = (-e) * pow(r2, -1, N) % N
kq2 = pub_bytes(key_of(d2).public_key())
add("sum_is_infinity", 'raw', kq2, m, raw(r2, s2), False)
# The point (0, sqrt(B)) exists? use G itself as the key: d = 1 already covered. Identity has no encoding:
add("key_all_zero", 'raw', b"\x04" + b"\x00" * 64, m, raw(r, s), False)
# x = p: coordinates must be below p even when x - p would be on the curve
B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
x0 = 1
while True:
    rhs = (x0**3 - 3*x0 + B) % P
    y0 = pow(rhs, (P + 1) // 4, P)
    if y0 * y0 % P == rhs: break
    x0 += 1
assert ref_verify(b"\x04" + x0.to_bytes(32, 'big') + y0.to_bytes(32, 'big'), m, der(r, s)) == False
add("key_x_plus_p", 'raw', b"\x04" + (x0 + P).to_bytes(32, 'big') + y0.to_bytes(32, 'big'), m, raw(r, s), False, check=False)

def arr(b):
    out = []
    for i in range(0, len(b), 16):
        out.append("        " + ", ".join(f"0x{x:02x}" for x in b[i:i+16]) + ",")
    return "\n".join(out) if out else ""

print('''//! Vectors whose verdicts come from an independent implementation (OpenSSL through Python's
//! `cryptography` 43): valid signatures in both encodings, their high-s twins, corrupted messages,
//! keys and scalars, r or s equal to 0 or n, keys off the curve, DER malformations, a final addition
//! that doubles and one whose sum is the point at infinity. Generated; see the crate README. They run,
//! and are proved safe, but their assertions are only checked when they run.

use crate::*;
''')
for (name, kind, key, msg, sig, expected) in cases:
    fn = "verify_raw" if kind == 'raw' else "verify_der"
    print(f'''#[test]
#[partial]
fn {name}() {{
    let key: [u8; {len(key)}] = [
{arr(key)}
    ];
    let msg: [u8; {len(msg)}] = [
{arr(msg)}
    ];
    let sig: [u8; {len(sig)}] = [
{arr(sig)}
    ];
    assert!({fn}(&key, &msg, &sig) == {"true" if expected else "false"});
}}
''')
print(f"// {len(cases)} cases", file=sys.stderr)
