# p256: ECDSA verification on P-256 with SHA-256 or SHA-384, proved equal to FIPS 186-5

This crate verifies ECDSA signatures with SHA-256 (and, DER-encoded, SHA-384) on the curve P-256 (FIPS 186-5 §6.4.2, curve from
SP 800-186 / SEC 2). Each public function's `ensures` says that its result equals a definition in
`specs/`, written from the standard over ℕ. SHA-256 comes from `//store`, where it is proved equal to
`store/specs/Sha256.antt` (FIPS 180-4); SHA-384 from `//crypto` (`crypto/specs/Sha512.antt`).

```rattle
// public_key: 04 ‖ X ‖ Y (65 bytes, SEC 1 §2.3.3 uncompressed); signature: r ‖ s, 32 bytes each
pub fn verify_raw(public_key: &[u8], message: &[u8], signature: &[u8]) -> bool;
// the same, with the signature as a strict DER Ecdsa-Sig-Value (RFC 5480 / X.690)
pub fn verify_der(public_key: &[u8], message: &[u8], signature: &[u8]) -> bool;
// ecdsa-with-SHA384 under a P-256 key: e is the first 256 bits of SHA-384(message), DER signature
pub fn verify_der_sha384(public_key: &[u8], message: &[u8], signature: &[u8]) -> bool;
```

The crate is `#![total]`: the build proves that every function ends and never panics, for every
input (the public functions have no `requires`). No function uses `unsafe`, an axiom,
`#[unconfined]` or an unproved goal. `tools/rbuild build //p256/...` checks all of it.

## The spec (`specs/`)

- `Field.antt`: p and n as literals; `fadd`, `fsub`, `fmul` mod p; `finv a = a^(p-2) mod p` and
  `ninv s = s^(n-2) mod n`.
- `Curve.antt`: a = p - 3, b, G; points as `Option (ℕ × ℕ)` with `None` the point at infinity;
  `on_curve`; the affine group law `add` with every case of SEC 1 §2.2.1 (either point at
  infinity; x1 = x2 and y1 = y2 ≠ 0 doubles; x1 = x2 otherwise gives infinity, which covers
  P + (-P) and doubling a point with y = 0; else the chord); `scalar_mul k Q` by the binary method,
  256 steps from bit 255 down: `R ← R + R`, then `R ← R + Q` if the bit is 1.
- `Ecdsa.antt`: the standard's steps, quoted at the top. `parse_public_key` (65 bytes, first byte 4,
  X < p, Y < p, on the curve); `parse_raw` (exactly 64 bytes); `parse_der` (SEQUENCE tag 0x30,
  short-form length equal to the rest, two INTEGERs, nothing after them; each INTEGER has tag 2,
  a length of 1 to 33 that fits, a non-negative first byte, a minimal encoding, and 33 bytes only
  with a leading 0); `verify_rs`: r and s in [1, n-1], e = SHA-256(M) read big-endian, w = s⁻¹,
  u = e w mod n, v = r w mod n, R = u G + v Q, accept iff R is not infinity and R.x mod n = r.
  `verify_raw` and `verify_der` compose these. `verify_rs_e` is the same steps for a given hash
  value e (step 3 done by the caller); `hash_value H = be_num (take 32 H)` is step 3 for P-256
  (the leftmost min(256, hashlen) bits); `verify_der_sha384` uses it on SHA-384(M).

The code uses affine coordinates and the same inversion `a^(p-2)` as the spec, so no step relies on
p or n being prime.

## What is proved

For all inputs:

- `verify_raw`: `result ≡ specs.verify_raw public_key message signature` (`ecdsa-verify_raw-returns`).
- `verify_der`: `result ≡ specs.verify_der public_key message signature` (proved by the default
  tactic from the clauses below).
- `verify_der_sha384`: `result ≡ specs.verify_der_sha384 public_key message signature` (default
  tactic).
- The code's `verify_rs_e` equals `specs.verify_rs_e` (`ecdsa-verify_rs_e-returns*`, the former
  `verify_rs` proofs over e); `verify_rs` (SHA-256) hashes, reads e with `be32` and calls it, and
  `vr-sha256` (by computation) shows `verify_rs q m r s ≡ verify_rs_e q (be_num (sha256 m)) r s`, so
  `verify_raw`/`verify_der` keep their clauses and specs unchanged.
- Inside, each with its own clause: `parse_key` returns `Some q` with `point q` equal to the spec's
  point exactly when `parse_public_key` does, else `None` (`KeyIs`; `ecdsa-parse_key-returns*`,
  `parse-shape`); `der_integer` and `parse_der` agree with the spec's DER parser (`IntIs`, `SigIs`;
  `ecdsa-der_integer-returns*`, `ecdsa-parse_der-returns*`, `der-int-shape`, `der-shape`);
  `verify_rs` equals `specs.verify_rs` on the decoded point (`ecdsa-verify_rs-returns*`, `vr-true`,
  `vr-false-r`, `vr-false-s`).
- `point_add` equals the spec's `add` on the points its arguments stand for, in every case
  including infinity, doubling, y = 0 and P + (-P); `double`, `chord`, `third` equal the spec's
  formulas (default tactic over the field clauses).
- `scalar_mul` equals `specs.scalar_mul` (loop invariant `curve-scalar_mul loop-j`:
  `point r ≡ mul_steps (point q) K j`; `mul_steps-next`, `curve-scalar_mul-returns`).
- Field arithmetic: 5 limbs of 52 bits in Montgomery form (R = 2^260), one generic Montgomery
  multiplication for both moduli. `mul`, `add`, `sub`, `eq`, `to_mont`, `from_mont`, `pow` equal
  the operation mod p or mod n on the element a value stands for (`el f x = value5 x · R⁻¹ mod m`,
  with `rinv-ok` checking the R⁻¹ literals); `field-mont_mul-returns`, `mont-el`, `mont-cong`,
  `field-mul-returns`, `field-pow-loop-j-*`, `pow-sq`, `pow-times`, `bit-high`, `bit-low`.
- Bytes: `be16`/`be32` equal the spec's big-endian `be_num` (`bytes-be16-*`, `bytes-be32-returns`).

Mutation checks (each made `tools/rbuild build //p256` fail, then restored): a wrong digit of R² mod p
(`to_mont`); `point_add` without the y ≠ 0 test; `point_add` doubling on P + (-P); `scalar_mul`
taking high bits from the low word; `in_range_n` accepting s = n; `verify_rs` comparing y instead of
x with r; `parse_key` comparing y² with itself; `der_integer` with the minimality bound 127;
`verify_der` swapping r and s; `be16` in radix 255; `mont_mul` with a wrong limb in one product;
`verify_der_sha384` reading bytes 16..48 of the digest; `verify_rs_e` loading e with its halves
swapped.

## What is only tested

`src/sha384_tests.rt` (18 cases, `gen_sha384_tests.py`): for three keys, a valid SHA-384
signature, its high-s twin (accepted), another message, s with a bit flipped, the SHA-384
signature given to `verify_der` (SHA-256) and a SHA-256 signature given to `verify_der_sha384`
(both refused); every expected verdict is OpenSSL's.


`src/tests.rt` (113 cases, generated by `gen_tests.py`; `tools/rbuild test //p256:all`): valid
signatures from Python `cryptography` 43 (OpenSSL) for five keys (including d = 1 and d = n - 1) in
both encodings, their high-s twins (accepted), wrong message, r + 1, s + 1, wrong key, r or s equal
to 0 or n, r + n, a key off the curve, prefix 02, short keys and raw signatures, DER with a 33-byte
r, a negative INTEGER, a non-minimal INTEGER, long-form length, trailing bytes inside and after
the SEQUENCE, wrong tags, wrong lengths, an empty INTEGER, r = 0 and s = n; a signature whose final
addition is a doubling (accepted), one whose sum is the point at infinity (refused), the all-zero
key and a key with X + p. Every verdict on a well-formed input was checked against OpenSSL when the
file was generated. That the spec's constants equal the standard's (p, n, a, b, G, and that n is
G's order) was checked against OpenSSL by script, not proved.

## What is not established

- That p and n are prime. Nothing here depends on it: inverses are defined as powers. It does mean
  the spec's `finv`/`ninv` are inverses only because p and n are prime, which is not proved.
- That `scalar_mul` (the binary method) equals k-fold repeated addition `Q + Q + … + Q`. That needs
  associativity of the group law, which is not proved; the spec states the binary method, as the
  code computes it.
- Constant time. The code branches and its time depends on the inputs. Verification uses only
  public data, but this is not a signing implementation.
- Speed is measured, not proved: the 113 tests (about 90 full verifications) run in 5 s.
