# Generates src/tests.rt (python3 -I gen_tests.py > src/tests.rt): ECDSA on P-384 with SHA-384.
# Every expected verdict is checked against Python `cryptography` 43 (OpenSSL) unless a case says
# check=False (malformed encodings OpenSSL may parse more laxly, and lengths it never sees).
import hashlib, sys
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature
from cryptography.exceptions import InvalidSignature

P = 2**384 - 2**128 - 2**96 + 2**32 - 1
N = 0xffffffffffffffffffffffffffffffffffffffffffffffffc7634d81f4372ddf581a0db248b0a77aecec196accc52973
B = 0xb3312fa7e23ee7e4988e056be3f82d19181d9c6efe8141120314088f5013875ac656398d8a2ed19d2a85c8edd3ec2aef
GX = 0xaa87ca22be8b05378eb1c71ef320ad746e1d3b628ba79b9859f741e082542a385502f25dbf55296c3a545e3872760ab7
GY = 0x3617de4a96262c6f5d9e98bf9292dc29f8f41dbd289a147ce9da3113b5f0b8c00a60b1ce1d7e819d7a431d7c90ea0e5f
CURVE = ec.SECP384R1()

# The crate's constants against OpenSSL's: G is the public key of d = 1, and n G is the point at
# infinity (OpenSSL refuses d = n).
_g = ec.derive_private_key(1, CURVE).public_key().public_numbers()
assert (_g.x, _g.y) == (GX, GY) and (GY * GY - (GX**3 - 3 * GX + B)) % P == 0
try:
    ec.derive_private_key(N, CURVE); raise AssertionError("d = n accepted")
except ValueError:
    pass

def pub_bytes(pk):
    return pk.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)

def key_of(d):
    return ec.derive_private_key(d, CURVE)

def ref_verify(key, msg, der):
    """Independent verdict: OpenSSL through `cryptography`."""
    try:
        pk = ec.EllipticCurvePublicKey.from_encoded_point(CURVE, bytes(key))
    except Exception:
        return False
    try:
        pk.verify(bytes(der), bytes(msg), ec.ECDSA(hashes.SHA384()))
        return True
    except InvalidSignature:
        return False
    except Exception:
        return False

def raw(r, s):
    return r.to_bytes(48, 'big') + s.to_bytes(48, 'big')

def der(r, s):
    return encode_dss_signature(r, s)

def e_of(msg):
    return int.from_bytes(hashlib.sha384(msg).digest(), 'big')

cases = []  # (name, kind, key, msg, sig, expected)

def add(name, kind, key, msg, sig, expected, check=True):
    if check:
        if kind == 'raw':
            r = int.from_bytes(sig[:48], 'big'); s = int.from_bytes(sig[48:], 'big')
            ref = (len(sig) == 96 and 1 <= r < N and 1 <= s < N and ref_verify(key, msg, der(r, s)))
        else:
            ref = ref_verify(key, msg, sig)
        assert ref == expected, (name, ref, expected)
    cases.append((name, kind, bytes(key), bytes(msg), bytes(sig), expected))

msgs = [b"", b"abc", b"sample", b"The quick brown fox jumps over the lazy dog" * 3]
ds = [1, 2, N - 1, 0x6b9d3dad2e1b8c1c05b19875b6659f4de23c3b667bf297ba9aa47740787137d896d5724e4c70a825f872c9ea60d2edf5]

for i, (d, m) in enumerate(zip(ds, msgs)):
    sk = key_of(d)
    k = pub_bytes(sk.public_key())
    sig = sk.sign(m, ec.ECDSA(hashes.SHA384()))
    r, s = decode_dss_signature(sig)
    add(f"valid_raw_{i}", 'raw', k, m, raw(r, s), True)
    add(f"valid_der_{i}", 'der', k, m, sig, True)
    add(f"high_s_raw_{i}", 'raw', k, m, raw(r, N - s), True)
    add(f"high_s_der_{i}", 'der', k, m, der(r, N - s), True)
    add(f"wrong_msg_{i}", 'raw', k, m + b"x", raw(r, s), False)
    add(f"r_plus1_{i}", 'raw', k, m, raw(r + 1 if r + 1 < N else 1, s), False)
    add(f"s_plus1_{i}", 'raw', k, m, raw(r, s + 1 if s + 1 < N else 1), False)
    add(f"r_s_swapped_{i}", 'raw', k, m, raw(s, r), False)
    other = pub_bytes(key_of(d + 7 if d + 7 < N else 7).public_key())
    add(f"wrong_key_{i}", 'raw', other, m, raw(r, s), False)
    add(f"r_zero_{i}", 'raw', k, m, raw(0, s), False)
    add(f"s_zero_{i}", 'raw', k, m, raw(r, 0), False)
    add(f"r_n_{i}", 'raw', k, m, raw(N, s), False)
    add(f"s_n_{i}", 'raw', k, m, raw(r, N), False)
    add(f"r_plus_n_{i}", 'raw', k, m, raw(r + N, s) if r + N < 2**384 else raw(N + 1, s), False)
    bad = bytearray(k); bad[96] ^= 1
    add(f"off_curve_{i}", 'raw', bad, m, raw(r, s), False)
    comp = bytearray(k); comp[0] = 2
    add(f"prefix_02_{i}", 'raw', comp, m, raw(r, s), False)
    add(f"short_key_{i}", 'raw', k[:96], m, raw(r, s), False)
    add(f"short_raw_{i}", 'raw', k, m, raw(r, s)[:95], False, check=False)
    add(f"long_raw_{i}", 'raw', k, m, raw(r, s) + b"\x00", False, check=False)

# RFC 6979 A.2.6 (P-384, SHA-384, deterministic k): its published signatures of "sample" and
# "test", checked by OpenSSL here.
sk = key_of(ds[3]); k = pub_bytes(sk.public_key())
r6 = 0x94edbb92a5ecb8aad4736e56c691916b3f88140666ce9fa73d64c4ea95ad133c81a648152e44acf96e36dd1e80fabe46
s6 = 0x99ef4aeb15f178cea1fe40db2603138f130e740a19624526203b6351d0a3a94fa329c145786e679e7b82c71a38628ac8
add("rfc6979_sample", 'der', k, b"sample", der(r6, s6), True)
add("rfc6979_sample_raw", 'raw', k, b"sample", raw(r6, s6), True)
r7 = 0x8203b63d3c853e8d77227fb377bcf7b7b772e97892a80f36ab775d509d7a5feb0542a7f0812998da8f1dd3ca3cf023db
s7 = 0xddd0760448d42d8a43af45af836fce4de8be06b485e9b61b827c2f13173923e06a739f040649a667bf3b828246baa5a5
add("rfc6979_test", 'der', k, b"test", der(r7, s7), True)
add("rfc6979_test_wrong_msg", 'der', k, b"sample", der(r7, s7), False)

# Fixed key and signature for DER malformations.
m = b"sample"
# a signature whose r has the top bit set, so DER needs the 49-byte form
while True:
    sig = sk.sign(m, ec.ECDSA(hashes.SHA384()))
    r, s = decode_dss_signature(sig)
    if r >= 2**383 and s < 2**375:
        break
add("der_49_byte_r", 'der', k, m, sig, True)
body_r = b"\x02\x31" + r.to_bytes(49, 'big')
sbytes = s.to_bytes((s.bit_length() + 7) // 8, 'big')
if sbytes[0] >= 0x80: sbytes = b"\x00" + sbytes
body_s = b"\x02" + bytes([len(sbytes)]) + sbytes
def seq(b): return b"\x30" + bytes([len(b)]) + b
assert seq(body_r + body_s) == sig
add("der_rebuilt", 'der', k, m, seq(body_r + body_s), True)
# r's top byte without its 00: a negative INTEGER
add("der_negative_r", 'der', k, m, seq(b"\x02\x30" + r.to_bytes(48, 'big') + body_s), False, check=False)
# s with a superfluous leading 00: not minimal
add("der_nonminimal_s", 'der', k, m, seq(body_r + b"\x02" + bytes([len(sbytes) + 1]) + b"\x00" + sbytes), False, check=False)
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
add("der_50_byte", 'der', k, m, seq(b"\x02\x32\x00" + r.to_bytes(49, 'big') + body_s), False, check=False)
add("der_49_byte_nonzero_first", 'der', k, m, seq(b"\x02\x31\x01" + r.to_bytes(48, 'big') + body_s), False, check=False)
add("raw_of_same", 'raw', k, m, raw(r, s), True)
# A short r (few bytes) with a matching key: d = (s k - e) / r for a chosen small r is not possible
# to sign for, so take a signature with the smallest r of a few tries instead.
best = None
for _ in range(64):
    sg = sk.sign(m, ec.ECDSA(hashes.SHA384()))
    rr, ss = decode_dss_signature(sg)
    if best is None or rr < best[0]:
        best = (rr, ss, sg)
add("der_shortest_r_of_64", 'der', k, m, best[2], True)

# u1 G == u2 Q: the final addition doubles. Q = d G with d = e/r.
e = e_of(m)
kk = 0x5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a
R = key_of(kk).public_key().public_numbers()
r = R.x % N
d = e * pow(r, -1, N) % N
s = 2 * e * pow(kk, -1, N) % N
kq = pub_bytes(key_of(d).public_key())
add("doubling_in_final_add", 'raw', kq, m, raw(r, s), True)
add("doubling_in_final_add_der", 'der', kq, m, der(r, s), True)
# u1 G == -u2 Q: the sum is the point at infinity, which must be refused.
r2 = int("11" * 48, 16)
s2 = int("22" * 48, 16)
d2 = (-e) * pow(r2, -1, N) % N
kq2 = pub_bytes(key_of(d2).public_key())
add("sum_is_infinity", 'raw', kq2, m, raw(r2, s2), False)
add("key_all_zero", 'raw', b"\x04" + b"\x00" * 96, m, raw(r, s), False)
# coordinates must be below p even when x - p (or y - p) is on the curve
x0 = 1
while True:
    rhs = (x0**3 - 3*x0 + B) % P
    y0 = pow(rhs, (P + 1) // 4, P)
    if y0 * y0 % P == rhs: break
    x0 += 1
good = b"\x04" + x0.to_bytes(48, 'big') + y0.to_bytes(48, 'big')
assert ref_verify(good, m, der(r, s)) == False
add("key_small_x_on_curve", 'raw', good, m, raw(r, s), False)
add("key_x_plus_p", 'raw', b"\x04" + (x0 + P).to_bytes(48, 'big') + y0.to_bytes(48, 'big'), m, raw(r, s), False, check=False)
add("key_y_is_p", 'raw', b"\x04" + x0.to_bytes(48, 'big') + P.to_bytes(48, 'big'), m, raw(r, s), False, check=False)
add("key_x_is_p", 'raw', b"\x04" + P.to_bytes(48, 'big') + y0.to_bytes(48, 'big'), m, raw(r, s), False, check=False)
# A valid signature under a key whose y is replaced by p - y (the negated point): refused.
negk = b"\x04" + kq[1:49] + (P - int.from_bytes(kq[49:], 'big')).to_bytes(48, 'big')
add("negated_key", 'raw', negk, m, raw(r, s), False)

def arr(b):
    out = []
    for i in range(0, len(b), 16):
        out.append("        " + ", ".join(f"0x{x:02x}" for x in b[i:i+16]) + ",")
    return "\n".join(out) if out else ""

print('''//! Vectors whose verdicts come from an independent implementation (OpenSSL through Python's
//! `cryptography` 43): valid signatures in both encodings, their high-s twins, corrupted messages,
//! keys and scalars, r or s equal to 0 or n, keys off the curve or with a coordinate of p or more,
//! DER malformations, RFC 6979 A.2.6's published signatures, a final addition that doubles and one
//! whose sum is the point at infinity. Generated by `gen_tests.py`; see the crate README. They run,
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
