# crypto: what TLS 1.3 needs, proved equal to the RFCs

This crate has ChaCha20, Poly1305 and their AEAD (RFC 8439), HMAC-SHA256 (RFC 2104), HKDF (RFC 5869),
TLS 1.3's HKDF-Expand-Label and Derive-Secret (RFC 8446 7.1), X25519 (RFC 7748), and SHA-384 and
SHA-512 (FIPS 180-4). Each public
function's `ensures` says that its result equals a definition in `specs/`. Those definitions are written
from the RFC text, with the RFC's pseudocode quoted at the top of each file so the two can be compared
line by line. SHA-256 comes from `//store`, where it is proved equal to `store/specs/Sha256.antt`
(FIPS 180-4).

```rattle
pub fn chacha20_block(key: &[u8; 32], counter: u32, nonce: &[u8; 12]) -> Vec<u8>;
pub fn chacha20_encrypt(key: &[u8; 32], counter: u32, nonce: &[u8; 12], plaintext: &[u8]) -> Vec<u8>;
pub fn poly1305_mac(msg: &[u8], key: &[u8; 32]) -> Vec<u8>;
pub fn seal(key: &[u8; 32], nonce: &[u8; 12], aad: &[u8], plaintext: &[u8]) -> Vec<u8>;   // ciphertext ++ tag
pub fn open(key: &[u8; 32], nonce: &[u8; 12], aad: &[u8], sealed: &[u8]) -> Option<Vec<u8>>;
pub fn hmac_sha256(key: &[u8], text: &[u8]) -> [u8; 32];
pub fn hkdf_extract(salt: &[u8], ikm: &[u8]) -> [u8; 32];
pub fn hkdf_expand(prk: &[u8], info: &[u8], len: usize) -> Vec<u8>;                  // len ≤ 255 * 32
pub fn hkdf_expand_label(secret: &[u8], label: &[u8], context: &[u8], len: usize) -> Vec<u8>;
pub fn derive_secret(secret: &[u8], label: &[u8], messages: &[u8]) -> Vec<u8>;
pub fn x25519(k: &[u8; 32], u: &[u8; 32]) -> Vec<u8>;
pub fn sha384(message: &[u8]) -> [u8; 48];
pub fn sha512(message: &[u8]) -> [u8; 64];
```

The crate is `#![total]`: the build proves that every function, public or not, ends and never panics,
for all inputs that meet its `requires`. No function uses `unsafe`, an axiom, `#[unconfined]` or an
unproved goal. `tools/rbuild build //crypto/...` checks all of it.

## What is proved

The build proves each clause below for all inputs.

| Function | Clause | Definition (in `specs/`) |
|---|---|---|
| `chacha20_block` | `result ≡ specs.chacha20_block key counter nonce` | `Chacha20.antt`: RFC 8439 2.1 to 2.3 (quarter round, 20 rounds as 10 double rounds, adding the input, serializing) |
| `chacha20_encrypt` | `result ≡ specs.chacha20_encrypt key counter nonce plaintext` | `Chacha20.antt`: RFC 8439 2.4, block j XORed with the key stream for counter + j (mod 2^32); a last partial block uses a prefix of its key stream |
| `poly1305_mac` | `result ≡ specs.poly1305_mac msg key` | `Poly1305.antt`: RFC 8439 2.5.1 over ℕ. `clamp` r, accumulate `(acc + block ++ [1]) * r mod (2^130 - 5)` per 16-byte block, add s, take the low 128 bits |
| `seal` | `result ≡ specs.aead_seal key nonce aad plaintext` | `Aead.antt`: RFC 8439 2.6 (one-time key from block 0) and 2.8 (ciphertext from counter 1, MAC over aad, padding, ciphertext, padding, and both lengths) |
| `seal` | `round_trip`: any `r` with `specs.Opens key nonce aad (seal …) r` is `Some plaintext` | so `open(k, n, aad, seal(k, n, aad, pt))` returns `Some(pt)` |
| `open` | `specs.Opens key nonce aad sealed result` | `Aead.antt`: `Some (decryption)` if `sealed` has at least 16 bytes and its last 16 equal `aead_tag` of the rest, else `None` |
| `hmac_sha256` | `result ≡ specs.hmac_sha256 key text` | `Hmac.antt`: RFC 2104 steps (1) to (7), keys longer than 64 bytes hashed first |
| `hkdf_extract` | `result ≡ specs.hkdf_extract salt ikm` | RFC 5869 2.2 |
| `hkdf_expand` | `result ≡ specs.hkdf_expand prk info len` | RFC 5869 2.3: `T(i) = HMAC(PRK, T(i-1) ‖ info ‖ i)`, first L bytes |
| `hkdf_expand_label` | `result ≡ specs.hkdf_expand_label secret label context len` | RFC 8446 7.1, `HkdfLabel` laid out as 3.3 and 3.4 say (uint16 length, then "tls13 " + label and context as vectors with a 1-byte length) |
| `derive_secret` | `result ≡ specs.derive_secret secret label messages` | RFC 8446 7.1, with SHA-256 as the transcript hash |
| `sha512` | `result ≡ specs.sha512 message` | `Sha512.antt`: FIPS 180-4 5.1.2 (padding with a 128-bit length), 5.2.2, 4.1.3 and 4.2.3 (the functions and the 80 constants), 5.3.5 (H^(0)), 6.4.2 (schedule, 80 rounds, compression of 128-byte blocks), the digest H_0 ‖ … ‖ H_7 |
| `sha384` | `result ≡ specs.sha384 message` | `Sha512.antt`: FIPS 180-4 6.5, the same computation from the H^(0) of 5.3.4, digest H_0 ‖ … ‖ H_5 |
| `x25519` | `result ≡ specs.x25519 k u` | `X25519.antt`: RFC 7748 5, decodeScalar25519, decodeUCoordinate, the Montgomery ladder over ℕ modulo p = 2^255 - 19 exactly as the RFC writes it, then `x_2 * z_2^(p-2)` and encodeUCoordinate |

The proofs rest on these lemmas and internal contracts:

- **ChaCha20** (`proofs/Chacha20.antt`): `chacha20-quarterround-returns` and the loop invariants in
  `proofs/Invariants.antt` (`chacha20_block`: `working ≡ inner_blocks round state`, then
  `out ≡ serialize_sum i state working`; `chacha20_encrypt`: `out ≡ encrypt_blocks j …`).
- **Poly1305** (`proofs/Poly1305.antt`): the code keeps the accumulator in three limbs of 44, 44
  and 42 bits (`specs/Limbs.antt`, not part of the RFC).
  - `mul-limbs` gives the product of two limb triples, with the parts at 2^132 folded down as 4p + 20.
  - `product-bounds` gives the bounds of the nine products.
  - `poly1305-mul_reduce-returns` proves `limbs result % P ≡ (limbs h * limbs r) % P`.
  - `poly1305-finish-returns` proves `result ≡ (limbs h % P + s) % 2^128`.
  - `mod-step` connects each loop pass to `accumulate`.
- **AEAD** (`proofs/Aead.antt`):
  - `encrypt-blocks-is` says that encryption is XOR with `keystream`, the blocks one after another.
  - From that and `xor-twice` follows `encrypt-encrypt`: encrypting twice gives the plaintext back.
  - `length-tag` says that tags are 16 bytes. With it, `aead-seal-returns-clause-round_trip` splits
    `seal`'s output back into its ciphertext and tag.
  - `aead-open-returns` covers both branches of the tag comparison. The comparison is `same_bytes`,
    whose `equal` and `differ` clauses are proved.
- **HMAC/HKDF** (`proofs/Hmac.antt`): `hmac-hmac_sha256-returns`, and `length-hmac` and
  `length-concat`, which prove that `hkdf_expand`'s slice `all[0..len]` is in bounds.
- **SHA-384/512** (`src/sha512.rt`, `proofs/Sha512.antt`): the code mirrors the spec function for
  function, as store's SHA-256 does; the default tactic proves `rotr`, `ch`, `maj`, the four sigma
  functions, `round`, `pad` and both digests. By hand: `sha512-word-returns` (eight byte reads),
  the schedule loop (`next_word64`, `grow64`), the 80-round loop (`rounds64`), `hash_blocks`
  (`blocks64` over the 128-byte slices) and the two entry points. Loop invariants in
  `proofs/Invariants.antt` (`sha512-*`).
- **X25519** (`proofs/X25519.antt`): the code holds elements of GF(p) as five 51-bit limbs
  (`specs/Limbs.antt`: `value5`, `elem f = value5 f % p`, bounds `Tight` < 2^52 and `Loose` < 2^54).
  - The field operations have contracts in terms of the spec's field operations:
    - `fe_add` gives `elem result ≡ fadd (elem f) (elem g)`.
    - `fe_sub` gives the same with `fsub`; it computes f + 4p - g limb by limb.
    - `fe_mul` gives the same with `fmul`. It rests on `mul5`, the 25-product identity with the parts at
      2^255 folded down as p + 19, and on `products`, which bounds the products.
    - `fe_cswap` matches `cswap`.
    - `fe_invert` gives `(elem z)^(p-2) % p`: it squares and multiplies along `inv_prefix`, the bits of
      p - 2, and uses `pow-sq` and `pow-times`.
    - `fe_freeze` gives the canonical value as two 128-bit halves.
  - The loop invariant of `x25519` is `elem x2 ≡ (ladder X1 K j).0` and likewise for z2, x3, z3 and
    swap. `x25519-x25519-loop-j-preserved` takes one RFC ladder step. It reads k_t through
    `bit-high` and `bit-low`, from the scalar's two 128-bit halves.
  - `x25519-x25519-returns` connects the halves to `decode_scalar` and `decode_u` (`halves`,
    `le-append`) and the output bytes to `encode_u` (`le-split`).

## What is only tested

`src/tests.rt` and `src/sha512_tests.rt` run 124 tests, `tools/rbuild test //crypto:all`. They are generated by a Python script
that checks every expected value against the Python `cryptography` package (or `hmac`/`hashlib`)
before writing it:

- **ChaCha20:**
  - Vectors: RFC 8439 2.3.2, 2.4.2, A.1 #1 to #5, and A.2 #1 to #3.
  - Random inputs of 0, 1, 63, 64, 65 and 200 bytes. Each encryption is also decrypted.
- **Poly1305:**
  - Vectors: RFC 8439 2.5.2 and A.3 #1 to #11.
  - Random messages of 0, 1, 15, 16, 17, 33, 64 and 100 bytes, plus all-0xff messages and keys.
- **AEAD:**
  - Vectors: RFC 8439 2.8.2 and A.5. Each test seals, opens, and checks that a copy with one flipped bit
    is rejected.
  - Six random cases.
  - An input shorter than a tag.
- **HMAC-SHA256:** RFC 4231 test cases 1 to 7 (case 5 compares the first 128 bits, as the RFC does),
  and four random key and text lengths: 0, 64, 65 and 200 bytes.
- **HKDF:**
  - Vectors: RFC 5869 A.1 to A.3.
  - Random cases with L = 1, 32, 33 and 8160.
  - RFC 8448's early secret and its `Derive-Secret(., "derived", "")`.
  - Four HKDF-Expand-Label cases ("key", "iv", "finished", "c hs traffic").
- **SHA-384 and SHA-512** (`src/sha512_tests.rt`, written by `gen/sha512.py`): the NIST examples of
  FIPS 180-2 Appendices C and D ("abc", the 896-bit message, one million 'a') and the empty message,
  with the published digests (also checked against `hashlib`), and 16 message lengths around the
  block and padding boundaries (1 to 1000 bytes: 111, 112, 127, 128, 129, 239, 240, …) checked
  against `hashlib`; 40 tests. Mutation checks: a wrong rotation in Σ0, a wrong zero-byte count in
  the padding, a wrong word of SHA-384's H^(0), and a wrong K_79 each made the build fail.
- **X25519:**
  - Vectors: RFC 7748 5.2 (both vectors) and 6.1 (both public keys and the shared secret, from each
    side).
  - The iterated vector after 1 and after 1,000 iterations. The test run takes under a second. The
    1,000,000-iteration vector is not run.
  - Six random cases, two of them with u not reduced mod p (2^255 - 1 and p + 3).

The tests check properties that the proofs do not state, among them:

- that the specs themselves match other implementations;
- the 1000-iteration behaviour, as a check on the specs.

## What is not established

- **No security property.** Nothing here is proved or claimed about confidentiality, integrity,
  unforgeability or key secrecy.
- **No constant-time behaviour.** The code does not try to be constant-time:
  - the tag comparison in `open` returns at the first byte that differs;
  - `fe_cswap` branches on the swap bit;
  - `fe_invert` branches on the (public) exponent bits.

  Timing leaks are therefore expected.
- **The specs are hand transcriptions of the RFCs.** Their only check is the tests above. Some ways
  in which they are written differently from the RFC text:
  - `cswap` is defined by what it returns, not by the RFC's masking formula.
  - "mod p" is applied to u at the start (`x_1 = u % p`), which RFC 7748 allows: "implementations of
    X25519 ... MUST mask the most significant bit ... and process them as if reduced mod p".
  - `hkdf_extract` takes the salt as given. A caller with no salt passes 32 zero bytes, or an empty
    string, which gives the same result.
- **Parts of the RFCs not covered:**
  - X448;
  - the ChaCha20 64-bit-nonce variant;
  - RFC 7748's check for an all-zero shared secret, which is left to the caller.
- **Input limits:**
  - SHA-384/512 are defined by FIPS 180-4 only below 2^128 bits; no byte string here comes near
    that, and the spec's length field is exactly the length.
  - `hkdf_expand` requires L ≤ 8160.
  - `hkdf_expand_label` requires a label of at most 249 bytes and a context of at most 255.
  - `chacha20_encrypt` lets the block counter wrap mod 2^32, as the spec does. RFC 8439 leaves longer
    messages undefined.
