# p384: ECDSA verification on P-384 with SHA-384, proved equal to FIPS 186-5

This crate verifies ECDSA signatures with SHA-384 on the curve P-384 (FIPS 186-5 §6.4.2, curve from
SP 800-186 / SEC 2). Each public function's `ensures` says that its result equals a definition in
`specs/`, written from the standard over ℕ. SHA-384 comes from `//crypto`, where it is proved equal
to `crypto/specs/Sha512.antt` (FIPS 180-4).

```rattle
// public_key: 04 ‖ X ‖ Y (97 bytes, SEC 1 §2.3.3 uncompressed); signature: r ‖ s, 48 bytes each
pub fn verify_raw(public_key: &[u8], message: &[u8], signature: &[u8]) -> bool;
// the same, with the signature as a strict DER Ecdsa-Sig-Value (RFC 5480 / X.690)
pub fn verify_der(public_key: &[u8], message: &[u8], signature: &[u8]) -> bool;
// ECDSA with SHA-256 on P-384 (ecdsa-with-SHA256 by a P-384 key, RFC 5758), DER signature (wave 9)
pub fn verify_der_sha256(public_key: &[u8], message: &[u8], signature: &[u8]) -> bool;
```

The crate is `#![total]`: the build proves that every function ends and never panics, for every
input (the public functions have no `requires`). No function uses `unsafe`, an axiom,
`#[unconfined]` or an unproved goal. `tools/rbuild build //p384/...` checks all of it.

The layout follows `system/p256`; only the sizes differ.

## The spec (`specs/`)

- `Field.antt`: p = 2^384 - 2^128 - 2^96 + 2^32 - 1 and n as literals; `fadd`, `fsub`, `fmul` mod p;
  `finv a = a^(p-2) mod p` and `ninv s = s^(n-2) mod n`.
- `Curve.antt`: a = p - 3, b, G; points as `Option (ℕ × ℕ)` with `None` the point at infinity;
  `on_curve`; the affine group law `add` with every case of SEC 1 §2.2.1 (either point at
  infinity; x1 = x2 and y1 = y2 ≠ 0 doubles; x1 = x2 otherwise gives infinity, which covers
  P + (-P) and doubling a point with y = 0; else the chord); `scalar_mul k Q` by the binary method,
  384 steps from bit 383 down: `R ← R + R`, then `R ← R + Q` if the bit is 1.
- `Ecdsa.antt`: the standard's steps, quoted at the top. `parse_public_key` (97 bytes, first byte 4,
  X < p, Y < p, on the curve); `parse_raw` (exactly 96 bytes); `parse_der` (SEQUENCE tag 0x30,
  short-form length equal to the rest, two INTEGERs, nothing after them; each INTEGER has tag 2,
  a length of 1 to 49 that fits, a non-negative first byte, a minimal encoding, and 49 bytes only
  with a leading 0); `verify_rs_e q e r s`: r and s in [1, n-1], w = s⁻¹, u = e w mod n,
  v = r w mod n, R = u G + v Q, accept iff R is not infinity and R.x mod n = r;
  `verify_rs q M r s = verify_rs_e q (be_num (sha384 M)) r s` (step 3: bitlen(n) = hashlen = 384,
  so e is all 48 bytes of the digest read big-endian). `verify_raw` and `verify_der` compose these.
  `verify_rs_sha256 q M r s = verify_rs_e q (be_num (sha256 M)) r s` with store's SHA-256 spec
  (step 3: hashlen 256 < bitlen(n) 384, so E is the whole digest, e < 2^256 < n, nothing is
  truncated); `verify_der_sha256` is `verify_der` with it.
- `Limbs.antt` (not from any standard): how the code holds numbers. A field element is eight
  52-bit limbs in Montgomery form with R = 2^416 (`value8`, `el f x = value8 x · R⁻¹ mod m`,
  `Canon`); a 384-bit number is three u128 parts lo + mid 2^128 + hi 2^256; `Columns` relates the
  fifteen columns of a limb product (held as 8 + 7, since a 15-tuple is not a plain product type
  in the logic) to the product; `KeyIs`, `IntIs`, `SigIs` relate the parsers' results to the spec's.

The code uses affine coordinates and computes the spec's inversion `a^(p-2)` exactly (since wave 9
by an addition chain, still that power), so no step relies on p or n being prime.

## What is proved

For all inputs:

- `verify_raw`: `result ≡ specs.verify_raw public_key message signature` (`ecdsa-verify_raw-returns`).
- `verify_der`: `result ≡ specs.verify_der public_key message signature` (default tactic from the
  clauses below).
- `verify_der_sha256`: `result ≡ specs.verify_der_sha256 public_key message signature`, and
  `verify_rs_sha256` (store's `sha256`, `be48` of its 32 bytes) equals `specs.verify_rs_sha256`
  (both by the default tactic from the clauses of `parse_key`, `parse_der`, `be48`, `verify_rs_e`).
- `verify_rs` (SHA-384, `be48` of the digest) equals `specs.verify_rs` (default tactic);
  `verify_rs_e` equals `specs.verify_rs_e` on the decoded point (`ecdsa-verify_rs_e-returns*`,
  `vr-true`, `vr-false-r`, `vr-false-s`).
- `parse_key` returns `Some q` with `point q` equal to the spec's point exactly when
  `parse_public_key` does, else `None` (`KeyIs`; `ecdsa-parse_key-returns*`, `parse-shape`);
  `der_integer` and `parse_der` agree with the spec's DER parser (`IntIs`, `SigIs`;
  `ecdsa-der_integer-returns*`, `ecdsa-parse_der-returns*`, `der-int-shape`, `der-shape`).
- `point_add` equals the spec's `add` on the points its arguments stand for, in every case
  including infinity, doubling, y = 0 and P + (-P); `double`, `chord`, `third` equal the spec's
  formulas (default tactic over the field clauses).
- `scalar_mul` equals `specs.scalar_mul` (loop invariant `curve-scalar_mul loop-j`:
  `point r ≡ mul_steps (point q) K j`; `mul_steps-next`, `curve-scalar_mul-returns`).
- `bit384 lo mid hi t` is bit t of lo + mid 2^128 + hi 2^256 (`field-bit384-returns*`, from
  `bit-high`/`bit-low` applied twice through `three-parts`); `pow` and `scalar_mul` both use it.
- Inversion mod p (`inv`, wave 9) by an addition chain for p - 2 = 2^384 - 2^128 - 2^96 + 2^32 - 3:
  with xk = a^(2^k - 1), the steps x2, x3, x6, x12, x15, x30, x32, x60, x120, x240, x255, then
  x255·2^33 + x32, ·2^94 + x30, ·2^2 + 1, each a `sqmul` (a^(2^k) b, default tactic) over `sqn`
  (k squarings; loop invariant `field-sqn loop-i`: `el acc ≡ el a ^ (2 ^ i) % modulus`,
  `field-sqn-loop-i-preserved`). 385 squarings and 14 products, instead of 383 squarings and 318
  products along the bits. `curve-inv-returns` composes the steps with `chain-step`
  ((X^E1)^(2^k) X^E2 ≡ X^(E1 2^k + E2) mod P, from `mod-pow-mod`, `pow-mul-nat`, `pow-add`), the
  exponent of each step checked by computation (`refl`), the last against `P - 2`; so `inv`'s
  clause (`≡ finv`) is unchanged.
- Squaring (`sqr`, wave 9): `columns_sq` computes the fifteen columns of a·a with 36 limb products
  (a_i·2a_j for i < j, and the squares) and proves the same `Columns a a` as `columns` (default
  tactic, with `mac2` for a doubled limb); `mont_sq`/`sqr` mirror `mont_mul`/`mul`
  (`field-mont_sq-redc-requires`, `field-mont_sq-returns`, `field-sqr-returns` by `mul-case`).
  `sqn`, the squaring step of `pow`, and the λ² and x² of `third`/`double` use it.
- Field arithmetic: one generic Montgomery multiplication for both moduli, split into
  `columns` (default tactic), `redc` (`field-redc-returns`: h R ≡ t mod m and h < 2m, from one
  `omega only` over the 64 per-step facts, then `mont-bound`, `mont-cong`) and `sub_if_ge`.
  `mul`, `add`, `sub`, `eq`, `to_mont`, `from_mont`, `pow`, `reduce_n` equal the operation mod p or
  mod n on the element a value stands for (`rinv-ok` checks the R⁻¹ literals by computation;
  `field-mont_mul-returns`, `mont-el`, `field-mul-returns`, `sub-el`/`fix-sub`/`field-sub-returns`,
  `field-pow-loop-j-*`, `pow-sq`, `pow-times`, `halve`; `one-p`/`one-n` check the Montgomery ones).
- Bytes: `be16`/`be32`/`be48` equal the spec's big-endian `be_num` (`bytes-be16-*`,
  `bytes-be32-returns`, `bytes-be48-returns`); `load`/`store` convert between three parts and
  limbs exactly (default tactic).

Mutation checks (each made `tools/rbuild build //p384:p384` fail, then was restored; the goal that
failed in brackets): a wrong digit of R² mod p (`field-to_mont`); a wrong limb in the last
reduction step of `redc` (`field-redc-returns`, the `omega only` for the whole equation); a wrong
product in `columns` (`field-columns`); `bit384` shifting `mid` by t - 127 (`field-bit384`); the
inverse exponent p - 1 for p - 2 (`curve-inv`); s⁻¹ computed as s^n (`ecdsa-verify_rs_e`, at
`hw`); `point_add` without the y ≠ 0 test, and `point_add` doubling on P + (-P)
(`curve-point_add`); `scalar_mul` reading the bits with mid and hi swapped
(`curve-scalar_mul-loop-j-preserved`); `in_range_n` accepting n (`ecdsa-in_range_n`); `below_p`
accepting p (`ecdsa-below_p`); `verify_rs_e` comparing y with r, and loading e with lo and mid
swapped (`ecdsa-verify_rs_e-returns`); `verify_rs` hashing digest bytes 16..48 (`ecdsa-verify_rs`);
`parse_key` comparing y² with itself, and a wrong limb of b (`ecdsa-parse_key-returns*`);
`der_integer` allowing 50 bytes, with the proof's fact names renamed to match so that only the
semantics changed (`ecdsa-der_integer-returns`, at `leb n 48`), and reading a 49-byte INTEGER
from byte 0 (`ecdsa-der_integer-returns`); `verify_der` swapping r and s (`ecdsa-verify_der`);
`verify_raw` reading r as s (`ecdsa-verify_raw-returns`); `be16` in radix 255
(`bytes-be16-loop-i-preserved`); `verify_rs_sha256` reading digest bytes 1..32
(`ecdsa-verify_rs_sha256`); the last step of `inv`'s chain multiplying by x2 instead of a
(`curve-inv-returns`, at the step's `refl`/hypothesis); a square term a_2 a_1 for a_2 a_2 in
column 4 of `columns_sq` (`field-columns_sq`); `sqn` squaring `a` instead of `acc` each time
(`field-sqn-loop-i-preserved`).

## What is only tested

`src/sha256_tests.rt` (12 cases, `gen_sha256_tests.py`): for two keys, a SHA-256 signature by
`cryptography` accepted, its high-s twin accepted, another message, s with a bit flipped and a
SHA-384 signature refused by `verify_der_sha256`, and the SHA-256 signature refused by
`verify_der` (SHA-384); each verdict is OpenSSL's.

`src/tests.rt` (109 cases, generated by `gen_tests.py`; `tools/rbuild test //p384:all`, about 21 s):
valid signatures from Python `cryptography` 43 (OpenSSL) for four keys (d = 1, 2, n - 1 and RFC
6979's key) in both encodings, their high-s twins (accepted), wrong message, r + 1, s + 1, r and s
swapped, wrong key, r or s equal to 0 or n, r + n, a key off the curve, prefix 02, short keys and
raw signatures; RFC 6979 A.2.6's published SHA-384 signatures of "sample" and "test"; DER with a
49-byte r, a negative INTEGER, a non-minimal INTEGER, a 49-byte INTEGER without its leading 0, a
50-byte INTEGER, long-form length, trailing bytes inside and after the SEQUENCE, wrong tags, wrong
lengths, an empty INTEGER, r = 0 and s = n; a signature whose final addition is a doubling
(accepted), one whose sum is the point at infinity (refused), the all-zero key, keys with X + p,
X = p or Y = p, and the negated key. Every verdict on a well-formed input was checked against
OpenSSL when the file was generated. That the spec's constants equal the standard's was checked
by script, not proved: the generator asserts that G is OpenSSL's public key for d = 1 and lies on
y² = x³ - 3x + b mod p, and that OpenSSL refuses d = n; the OpenSSL-checked verdicts above depend on
p, n, b and G as well.

## What is not established

- That p and n are prime. Nothing here depends on it: inverses are defined as powers. It does mean
  the spec's `finv`/`ninv` are inverses only because p and n are prime, which is not proved.
- That n is the order of G, and that `scalar_mul` (the binary method) equals k-fold repeated
  addition `Q + Q + … + Q`. The latter needs associativity of the group law, which is not proved;
  the spec states the binary method, as the code computes it.
- Constant time. The code branches and its time depends on the inputs. Verification uses only
  public data, but this is not a signing implementation.
- Speed is measured, not proved: the 109 tests (about 90 full verifications) run in about 21 s on
  the build host (P-256's 113 take 5 s).

## Speed (wave 9)

`bench/` (`//p384/bench:bench`, its `main` unconfined, outside the proof) times `verify_der` on one
valid signature three times and prints microseconds. Dev build (the level the OS programs use):

| | Linux (this VPS, x86-64) | the nucleus under QEMU TCG (`tests/run.sh`, no KVM) |
|---|---|---|
| before (pow(p-2) along the bits, `mul` for squares) | 370–377 ms | 9.39–9.84 s |
| addition-chain inversion | 208–214 ms | not measured separately |
| + dedicated squaring | 201–203 ms | 5.30–5.67 s |

(The same bench built with `o3 = True` before the change: 171–188 ms; the level is per binary,
and web.elf is not built at O3.) Nearly all the time is the 1152 inversions of the affine
formulas (two 384-bit scalar multiplications, a doubling and on average half an addition per
bit, each one inversion): an inversion is now 399 field operations against about 8 for the rest
of a point operation. The bigger wins all need facts that are not proved here, so they were not
made: Jacobian or projective coordinates (one inversion per scalar multiplication) need z·z⁻¹ = 1,
that is Fermat's little theorem for p, hence the primality of p; Shamir's trick (u1 G + u2 Q in
one pass), windows or wNAF, and fixed-base tables for G need the associativity of the group law
to equal the spec's binary method. Limbs of 56 bits (7 instead of 8) would cut the products by a
quarter but change every field proof; not done.
