# rsa: big numbers and RSA signature verification, proved equal to RFC 8017

This crate has arbitrary-size natural numbers (`BigUint`, 64-bit limbs) and the two RSA signature
checks a TLS or package-signing client needs: RSASSA-PKCS1-v1_5 and RSASSA-PSS, with SHA-256,
SHA-384 or SHA-512.
Each public function's `ensures` says that its result equals a definition in `specs/`. The RSA definitions
are written from RFC 8017, with the RFC's steps quoted beside them, over ℕ and byte lists. SHA-256
comes from `//store`, SHA-384 and SHA-512 from `//crypto`, each proved equal to its FIPS 180-4
spec there.

```rattle
pub struct BigUint { .. }                                    // model: a natural number (ℕ)
impl BigUint {
    pub fn from_be_bytes(bytes: &[u8]) -> BigUint;           // OS2IP
    pub fn to_be_bytes(&self, k: usize) -> Option<Vec<u8>>;  // I2OSP: None if self ≥ 256^k
    pub fn lt(&self, other: &BigUint) -> bool;
    pub fn eq(&self, other: &BigUint) -> bool;
    pub fn add(&self, other: &BigUint) -> BigUint;
    pub fn sub(&self, other: &BigUint) -> BigUint;           // truncated: 0 if other > self
    pub fn mul(&self, other: &BigUint) -> BigUint;
    pub fn mod_mul(&self, other: &BigUint, m: &BigUint) -> Option<BigUint>;  // None if m = 0
    pub fn mod_pow(&self, exp: &BigUint, m: &BigUint) -> Option<BigUint>;    // None if m = 0
}
pub enum Hash { Sha256, Sha384, Sha512 }
pub fn verify_pkcs1_v15(hf: Hash, n: &[u8], e: &[u8], message: &[u8], signature: &[u8]) -> bool;
pub fn verify_pss(hf: Hash, n: &[u8], e: &[u8], message: &[u8], signature: &[u8]) -> bool;  // MGF1-hf, sLen = hLen
pub fn verify_pkcs1_v15_sha256(n: &[u8], e: &[u8], message: &[u8], signature: &[u8]) -> bool;
pub fn verify_pss_sha256(n: &[u8], e: &[u8], message: &[u8], signature: &[u8]) -> bool;
```

`n` and `e` are the public key as big-endian bytes (leading zero bytes allowed). Only public-key
operations are here: no signing, no key generation, no decryption.

The crate is `#![total]`: the build proves that every function ends and never panics, for every
input (including a zero, empty or even modulus, a zero exponent and signatures of any length).
No function uses `unsafe`, an axiom, `#[unconfined]` or an unproved goal.
`tools/rbuild build //rsa/...` checks all of it.

## What is proved

The build proves each clause below for all inputs.

| Function | Clause | Definition |
|---|---|---|
| `BigUint::from_be_bytes` | `result ≡ specs.os2ip bytes.now` | `specs/Octets.antt`: RFC 8017 4.2 |
| `BigUint::to_be_bytes` | `result ≡ specs.i2osp self.now k` | `specs/Octets.antt`: RFC 8017 4.1 (`None` for "integer too large") |
| `lt`, `eq` | `result ≡ ltb self.now other.now`, `result ≡ eqb …` | ℕ |
| `add`, `sub`, `mul` | `result ≡ self.now + other.now` (`-`, `*`) | ℕ (`-` truncated) |
| `mod_mul` | `result ≡ cond (eqb m.now 0) None (Some ((self.now * other.now) % m.now))` | ℕ |
| `mod_pow` | `result ≡ cond (eqb m.now 0) None (Some ((self.now ^ exp.now) % m.now))` | ℕ |
| `verify_pkcs1_v15` | `result ≡ specs.rsassa_pkcs1_v15_verify_with hf (os2ip n) (os2ip e) message signature` | `specs/Rsa.antt`: the same steps with `hash hf`, and the DigestInfo prefix of RFC 8017 9.2 note 1 for SHA-256, SHA-384 or SHA-512 (`digest_info_prefix`) |
| `verify_pss` | `result ≡ specs.rsassa_pss_verify_with hf (os2ip n) (os2ip e) message signature` | `specs/Rsa.antt`: the same steps with `hash hf`, hLen = 32/48/64, MGF1 with `hf`, sLen = hLen (`mgf1_with`, `pss_finish_with`, `emsa_pss_verify_with`) |
| `verify_pkcs1_v15_sha256` | `result ≡ specs.rsassa_pkcs1_v15_verify (os2ip n) (os2ip e) message signature` | `specs/Rsa.antt`: 8.2.2 with EMSA-PKCS1-v1_5-ENCODE (9.2) and RSAVP1 (5.2.2) |
| `verify_pss_sha256` | `result ≡ specs.rsassa_pss_verify (os2ip n) (os2ip e) message signature` | `specs/Rsa.antt`: 8.1.2 with EMSA-PSS-VERIFY (9.1.2), MGF1 (B.2.1), sLen = 32 |

What the specs say, in short (`specs/Rsa.antt` quotes the RFC beside each line):

- `octet_length n` (k) is the number of base-256 digits of n, `bit_length n` (modBits) the number of
  binary digits.
- `rsavp1 n e s` is `Some (s^e mod n)` if `s < n`, else `None` ("signature representative out of range").
- PKCS#1 v1.5: false unless `length S ≡ k`; then RSAVP1, I2OSP(m, k), and the encoded message is compared
  in full, byte for byte, with `0x00 0x01 FF…FF 0x00 ‖ DigestInfo(SHA-256) ‖ H` built from the message
  (the 19-byte DER prefix of RFC 8017 9.2 note 1, with the NULL parameters). No parsing of the
  signature's DigestInfo, so no BER leniency.
- PSS: false unless `length S ≡ k`; then RSAVP1, `I2OSP(m, emLen)` with `emLen = ⌈(modBits - 1)/8⌉`
  (which can be k - 1), then every step of EMSA-PSS-VERIFY: emLen ≥ 66, trailer 0xbc, the top
  `8emLen - emBits` bits of maskedDB zero, `DB = maskedDB ⊕ MGF1(H, emLen - 33)` with those bits cleared,
  `emLen - 66` zero bytes then 0x01, salt = last 32 bytes of DB, `H ≡ SHA-256(0^8 ‖ SHA-256(M) ‖ salt)`.

The proofs rest on these lemmas and internal contracts:

- **Limbs** (`src/big.rt`, `proofs/Big.antt`): the code works on little-endian `Vec<u64>`, with
  `specs.val` (`val [] = 0`, `val (x ∷ xs) = x + 2^64 · val xs`). `add_c`, `sub_b` (exact difference or
  a borrow meaning `a < b`), `trim`, schoolbook `mul`, `rem` and `mod_pow` each have a contract in terms of
  `val`. Lemmas: `val-snoc`, `val-take-suc`, `val-set`, `carry-step`, `sub-inv-step`, `mul-inner-step`.
- **Reduction**: `shift_in` computes `(r · 2^64 + u) mod n` by shifting u's bits in one at a time
  (double, add the bit, subtract n once if it fits). `shift-step`, `bits-step` and `hi-room` carry the
  invariant `hi · 2^64 + w ≡ u · 2^s`; `rem` folds `shift_in` over the limbs from the top
  (`mulk-mod`).
- **mod_pow**: left-to-right square and multiply over the bits of the exponent, with the same bit trick;
  `sq-step`, `mulb-step`, `pow-mod`, `pow-mul`.
- **Bytes**: `big-from_be_bytes` (`os2ip-snoc`), `big-to_be_bytes` (`val-div`, `byte-of`), `fits`
  (`result ≡ ltb (val a) (256^k)`), `octet_len` (`octets-exact`), `bit_len` (`bits-exact`, `top-bits`),
  `same_bytes` (`same-step`, `same-len`), `xor_bytes` (`xor-take-suc`) in `proofs/Bytes.antt`.
- **Hash** (`src/hash.rt`): `hash`, `hlen` and `digest_info_prefix` equal `specs.hash`, `specs.hlen`
  and `specs.digest_info_prefix` (default tactic).
- **PKCS#1** (`proofs/Pkcs1.antt`): `pkcs1-verify_pkcs1_v15-returns` follows the code's three
  nested `match`es through `after_length`. The SHA-256 entry point calls the generic one;
  `pkcs1-sha256` proves `rsassa_pkcs1_v15_verify n e M S ≡ rsassa_pkcs1_v15_verify_with Sha256 n e M S`
  by computation, so its old clause (and the old spec, unchanged) still holds.
- **PSS** (`proofs/Pss.antt`): `pss-shape` unfolds EMSA-PSS-VERIFY into its early checks and
  `after_mask`; `limit-is` turns the code's `1 << (8 - z)` into `2^(8 - z)`; `mgf1-length`, `i2osp-length`
  and `length-xor` discharge the length preconditions; the MGF1 loop's invariant is
  `t ≡ mgf1_T_with hf seed c` (`proofs/Invariants.antt`); `length-hash`, `hlen-range`, `ceil-le` give
  the lengths for any of the three hashes; `pss-sha256` (by computation) ties the SHA-256 entry
  point to the old spec `rsassa_pss_verify`.

Mutation checks: each of these changes made `tools/rbuild build //rsa` fail, and was restored:
`mul` pushing `carry / 2`; `shift_in` with its subtract branches swapped; `rem` halving each limb;
`mod_pow` multiplying on 0 bits; `to_be_bytes` with a wrong byte shift; `octet_len` off by one;
`bit_len` off by eight; the DigestInfo NULL byte changed; the PKCS#1 length check off by one;
PKCS#1 verify accepting short signatures; PSS reading the trailer from the wrong byte; the PSS top-bit
check with `>` for `>=`; the separator read one byte late; a 31-byte salt; a wrong MGF1 counter byte; the
top bits of DB left uncleared; emBits = modBits. After the generalisation over the hash: the
SHA-384 DigestInfo length octet 0x41 changed to 0x42 (`hash-digest_info_prefix`); `hash` computing
SHA-512 for SHA-384 (`hash-hash`); the salt read as the last 32 octets for every hash (fails in
`pss_finish`); MGF1's length limit fixed at 2^32 · 32 (`pss-mgf1`).

## What is only tested

`src/tests.rt` is written by `tests/gen.py` (`python3 -I tests/gen.py > src/tests.rt`), and
`src/hash_tests.rt` by `tests/gen_hash.py`. Their 121 tests (61 + 60) run with
`tools/rbuild test //rsa:all`. Keys and valid signatures come from Python's `cryptography` package
(OpenSSL) on this machine, and each valid one is checked there with `cryptography`'s verifier first.

- BigUint: a 4096-bit `mod_pow` with e = 65537 (about 0.2 s; the whole suite runs in about 3 s),
  and each `BigUint` method against Python integers.
- PKCS#1 v1.5 for 2048, 3072 and 4096-bit keys: valid, one bit flipped, another message; the empty and
  a 1000-byte message; a modulus with a leading zero byte; signatures one byte short or long; s = n;
  a wrong exponent; DigestInfo without NULL; trailing garbage; a padding byte 0xfe; block type 02;
  a short PS left-padded; e = 3 with a valid signature and a Bleichenbacher cube-root forgery
  (garbage after the hash); empty, zero, even and 61-byte moduli; an empty exponent; a PSS signature.
- PSS for 2048, 3072 and 4096-bit keys: valid, flipped, another message; empty and long messages;
  short and long signatures; leading zero in n; salts of 20 and 0 bytes; MGF1-SHA1; a PKCS#1 signature;
  an encoding written in `gen.py` from 9.1.1 (also accepted by `cryptography`); trailer 0xbd; a nonzero
  PS byte; separator 0x02; 2049 and 2050-bit keys (emLen = k - 1, and z = 7); a bit above emBits set;
  m = n - 1 too large for emLen; empty, zero, even and too-small moduli.

- SHA-384 and SHA-512 (`hash_tests.rt`), for 2048 and 3072-bit keys: PKCS #1 v1.5 and PSS valid,
  flipped, another message, the other padding's signature; the generic entry points at SHA-256
  likewise; a SHA-256 signature checked as SHA-384/512 and SHA-384 against SHA-512 (refused);
  PSS with a 32-byte salt or MGF1-SHA-256 under SHA-384/512 (refused); a 2049-bit key
  (emLen = k - 1) with SHA-384/512 PSS (valid).

## What is not established

- Constant time: nothing here is constant time. Only public data should go in. Verification
  with public keys does not need constant time.
- Speed beyond the tests: schoolbook multiplication and bit-at-a-time reduction. A 4096-bit
  verification takes about 0.2 s, and the cost grows with the square of the size times the exponent's bit length.
  There is no size limit. A huge modulus or exponent only takes longer.
- SHA-256's 2^61 - 1 byte input limit (RFC 8017 9.1.2 step 1, 9.2 step 1) is not checked; `//store`'s
  `sha256` has no such limit.
- That the RSA specs match RFC 8017 is checked by review and by the tests, not by a proof.
- PSS salt lengths other than hLen, MGF1 with a hash other than the message hash, SHA-1 and
  SHA-224 are not supported (TLS 1.3's rsa_pss_rsae_* schemes need exactly sLen = hLen).
- `BigUint` has `lt` and `eq` rather than a three-way `compare`.
