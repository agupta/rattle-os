# trust: authenticated TLS

A `tls::Verifier` that checks the server's certificate chain with `//x509` against trust anchors
given as DER certificates, with RSA certificate signatures (`//rsa`'s PKCS #1 v1.5 with SHA-256,
SHA-384 or SHA-512) and ECDSA certificate signatures (`//p256`'s P-256 with SHA-256 or SHA-384),
and the TLS 1.3 CertificateVerify signature under the leaf's key (rsa_pss_rsae_sha256/384/512 for
an RSA leaf, ecdsa_secp256r1_sha256 for a P-256 leaf, ecdsa_secp384r1_sha384 for a P-384
leaf, with `//p384`; ecdsa-with-SHA384 and (since wave 9) ecdsa-with-SHA256 certificate
signatures by P-384 keys too); and
`Connection`, a `tls::Client` kept together with that verifier, whose clauses say that
application data is reported only once the server is authenticated. The crate is pure: no I/O,
and the time is an argument.

The crate is `#![total]`. Nothing in it uses `unsafe`, an axiom, `#[unconfined]` or an unproved
goal. `tools/rbuild build //trust/...` checks all of it; the demo binary in `demo/` is the only
exception (its `main` and I/O helpers are `#[unconfined]`, like `//tls/demo`'s).

## API

```rust
pub const RSA_PSS_RSAE_SHA256: usize = 0x0804;
pub const RSA_PSS_RSAE_SHA384: usize = 0x0805;
pub const RSA_PSS_RSAE_SHA512: usize = 0x0806;
pub const ECDSA_SECP256R1_SHA256: usize = 0x0403;
pub const ECDSA_SECP384R1_SHA384: usize = 0x0503;
pub enum LeafKey { Rsa(RsaKey), Ec(Vec<u8>), Ec384(Vec<u8>) }  // Ec/Ec384: 04 ‖ X ‖ Y on P-256 / P-384
pub struct SigCheck {}                       // x509::SignatureCheck: sha256/384/512WithRSAEncryption, ecdsa-with-SHA256/384 (P-256 and P-384)
pub struct RsaCheck {}                       // x509::SignatureCheck: sha256WithRSAEncryption only
pub fn parse_all(ders: &[Vec<u8>]) -> Option<Vec<Certificate>>;      // x509::parse_certificate each (specs.parse_chain)
pub fn parse_anchors(ders: &[Vec<u8>]) -> Option<Vec<Certificate>>;  // x509::parse_anchor each (specs.parse_all)
pub fn check_server(anchors: &[Certificate], now: u64, name: &[u8], chain: &[Vec<u8>]) -> Option<Vec<Certificate>>;  // path building (x509::check_path)
pub fn cv_check(key: &Option<LeafKey>, scheme: usize, content: &[u8], sig: &[u8]) -> bool;
pub fn cv_ok(key: &Option<RsaKey>, scheme: usize, content: &[u8], sig: &[u8]) -> bool;   // RSA only

pub struct Trust { .. }                      // anchors, now, the leaf key of the last accepted chain
impl Trust {
    pub fn new(anchors: &[Vec<u8>], now: u64) -> Option<Trust>;   // None if an anchor does not parse
}
impl tls::Verifier for Trust { .. }

pub struct Connection { .. }                 // a tls::Client and its Trust
impl Connection {
    pub fn new(trust: Trust, random: [u8; 32], private: [u8; 32], host: &[u8]) -> Connection;
    pub fn start(&mut self) -> Vec<u8>;
    pub fn step(&mut self, input: &[u8]) -> (Vec<u8>, Vec<Event>);
    pub fn authenticated(&self) -> bool;
    pub fn send(&mut self, data: &[u8]) -> Option<Vec<u8>>;
    pub fn close(&mut self) -> Vec<u8>;
    pub fn is_closed(&self) -> bool;
}
// Connection's field `received` (visible to specs) is all the application data `step` reported,
// in order; `fetch`'s `Secure` states its theorem in terms of it. It costs a second copy of the
// response's bytes.

pub mod time { pub fn x509_time(unix: u64) -> u64; }   // seconds since 1970 → YYYYMMDDHHMMSS
```

`now` is x509's time format, the number YYYYMMDDHHMMSS (UTC). On the nucleus,
`clock_gettime(CLOCK_REALTIME)` gives seconds since 1970 from the CMOS RTC (see
`docs/STAGE5.md`), and `time::x509_time` converts them. `random` and `private` must come from a
source of randomness: `/random` on the nucleus, `/dev/urandom` on Linux.

A chain the server sends is checked upward from the leaf and accepted at the first certificate
that a trust anchor issues (path building, wave 9, below); what the server sent above that point
(its root again, or a root cross-signed by another root) is parsed but takes no other part.

**Wave 9 (ecdsa-with-SHA256 by P-384 keys).** `verifies` (hence `ChainOk`, `Authenticated` and
`SigCheck`) also accepts ecdsa-with-SHA256 by a P-384 key, checked with p384's
`verify_der_sha256` (`p384_sha256_by` of `ec384_key`); before, that pair was refused. Nothing
else in the hook changed.

**Wave 9 (path building), what changed in meaning.** `ChainOk anchors now name chain` was
`(cs) × (parse_chain chain ≡ Some cs) × Accepted verifies (strip cs) anchors name now`: the
prefix checked was fixed, the parsed chain without a last self-issued certificate. It is now
`(cs) × (parse_chain chain ≡ Some cs) × PathOk anchors now name cs` with
`PathOk anchors now name cs = (k : ℕ) × (k ≤ length cs) × Accepted verifies (take k cs) anchors name now`:
*some* prefix of the parsed chain is accepted by x509's unchanged `Accepted` (leaf matches the
name; each of the k certificates usable, in time and issued by the next; the k-th issued by an
anchor). `strip cs` is such a prefix (`kept cs ≤ length cs`), so every chain accepted before is
accepted now (lemma `chain-ok-strip`, `proofs/Path.antt`); `Authenticated` keeps its meaning, a
chain of valid signatures (each by the spec of its algorithm) from an anchor's key to the leaf
key with names, validity and CA constraints checked; only which certificates the server sent
around that chain changed. `check_server`'s `accepted` clause is restated the same way (it said
`Accepted verifies (strip cs) …`), and it gained `complete`: if any prefix of the parsed chain is
`Accepted`, the chain is accepted. The code calls x509's new `check_path`, which returns the
*shortest* accepted prefix (its clause `shortest`). The spec functions `kept` and `strip` stay,
for the comparison lemma only; the code function `kept` was removed.

What binds the stopping point to an anchor: a certificate the server sends is never itself
taken as an anchor, by its name or otherwise. The anchor is always the certificate given to
`Trust::new`, and the stopping certificate chain[k-1] must satisfy `Anchored`: its issuer name
equals the anchor's subject byte for byte, its signature verifies under *the anchor's own key*
(`verifies` reads the anchor's `rsa`/`key_alg`/`key`), and the anchor itself is usable and within
its validity, a CA, with keyCertSign if it has keyUsage and its own pathLenConstraint met. So a
server certificate carrying an anchor's subject and key (example.com's SSL.com root cross-signed
by Comodo) is effectively accepted because the anchor's key signed the certificate below it, under
the anchor's own constraints; the copy's validity, constraints and issuer are never consulted. A
certificate with an anchor's name and another key (tests `path_building`, interop 29) gives a
signature that fails under the anchor's key, so nothing stops there, and the chain has to reach a
real anchor further up or is refused. Every certificate sent, above the stopping point too, must
still parse strictly (`parse_chain`), as before.

**Wave 7 (SHA-384), what changed in meaning.** These spec names keep their text in every clause
that uses them, and their definitions were extended:
- `verifies` (the hook of `SigCheck` and of `ChainOk`/`check_server`) also accepts
  sha384WithRSAEncryption and sha512WithRSAEncryption by an RSA key (`pkcs1_with`, rsa's
  `rsassa_pkcs1_v15_verify_with`) and ecdsa-with-SHA384 by a P-256 key (`ecdsa384_by`, p256's
  `verify_der_sha384`). The old hook is kept as `verifies_sha256`, for comparison only.
- `cv_by` (the CertificateVerify check, `SignedBy`, `cv_check`) accepts for an RSA key the
  schemes 0x0805 and 0x0806 too, each with RSASSA-PSS over its own hash (`pss_by`); P-256 keys
  are unchanged.
- `parse_all` now names the *anchors'* parsing (`anchors_onto`, x509's `parse_anchor`), since
  that is the name `Trust::new`'s `made`/`refused` and fetch's `Anchored` state the anchors
  with. The server's chain is parsed by `parse_chain` (the old definition, strict
  `parse_certificate`), and `ChainOk`, `Pending`, `SignedBy` and `check_server` say
  `parse_chain`. The function `parse_all` keeps its behaviour (strict), and its clause now says
  `parse_chain`; `parse_anchors` is new.
So `Authenticated` is restated over the new algorithms by the same text, and `Trust::new` accepts
the anchors x509's `parse_anchor` accepts (serial 0, GeneralizedTime before 2050, BER KeyUsage)
while every certificate a server sends is still parsed strictly. `cv_ok` and `RsaCheck` are
unchanged.

## What is proved

Specs: `specs/Trust.antt`. The end-to-end statement is `Authenticated anchors now c`:

- `HandshakeOk c` (from `//tls`): the client is verified and Established/Closed, the server's
  Finished MAC was checked over the stored transcript under the key schedule's server handshake
  traffic secret (`FinishedChecked`), the transcript holds a Certificate message whose body parses
  to `c.chain` (`CertIn`) and right after it a CertificateVerify whose body parses to
  `(c.cv_scheme, c.cv_sig)` (`CvIn`), with `c.cv_content` the RFC 8446 4.4.3 signed content over
  the SHA-256 of the transcript before it, and the CertificateVerify directly before the Finished;
- `ChainOk anchors now c.name c.chain`: every DER certificate of the chain parses (x509's
  `parse_certificate`), and some prefix of the parsed chain (`PathOk`: the first k certificates
  for some k ≤ its length) satisfies x509's `Accepted` for the client's server name at `now` with
  the hook `verifies` (originally RSA and P-256 with SHA-256; see the wave 7 and wave 9 notes for
  the algorithms added since), which takes
  two algorithms, each checked by its own spec under a key of its own kind:
  sha256WithRSAEncryption with NULL parameters, checked with `rsassa_pkcs1_v15_verify` under the
  issuer's RSA key (`pkcs1_by`), and ecdsa-with-SHA256 with absent parameters, checked with
  p256's `verify_der` under the issuer's P-256 key (`ecdsa_by` of `ec_key`: the key algorithm
  must be exactly id-ecPublicKey with namedCurve prime256v1). An algorithm with a key of the other
  kind is refused (`pkcs1_by None` and `ecdsa_by None` are false), and so is every other
  algorithm (RSA-PSS, SHA-384/512, other curves). `Accepted` is: the leaf has a dNSName matching
  the name, every certificate is usable (no unknown critical extension) and within its validity
  period, each is issued by the next (names byte-equal, CA, keyCertSign if keyUsage, pathLen,
  signature), and the last by one of the anchors (itself usable and in time);
- `SignedBy c.chain c.cv_scheme c.cv_content c.cv_sig`: `cv_by (leaf_key cs) scheme content sig`
  for the parsed chain `cs`. `leaf_key` is the first certificate's RSA key, or else its P-256
  key; `cv_by` is, for an RSA key, scheme 0x0804 and `rsassa_pss_verify` (SHA-256, MGF1-SHA-256,
  32-byte salt), and for a P-256 key, scheme 0x0403 and p256's `verify_der` (ECDSA with SHA-256,
  the signature a strict-DER Ecdsa-Sig-Value); no key gives false. A scheme of the other kind is
  refused.

Clauses:

| Function | Clause | Meaning |
|---|---|---|
| `Connection::step` | `data_authenticated` | if the returned events contain `Data`, `specs.Authenticated self.trust.anchors self.trust.now self.client` |
| `Connection::step` | `same` | the anchors and the time are unchanged |
| `Connection::step` | `authenticated` | once the client is `verified`, `Authenticated` holds, and `verified` is never reset |
| `Connection::step` | `received`, `name` | `received` (a field: all the application data reported so far) grows by exactly `specs.app_data` of the returned events, in order; the server name is unchanged |
| `Connection::authenticated` | | `result ≡ true → specs.Authenticated …` |
| `Connection::authenticated` | `secure` | (wave 18, tlsproof) `result ≡ true → specs.Secure …`: `Authenticated` × `tls`'s `EstablishedOk` (the transcript is exactly ClientHello sent ‖ ServerHello ‖ EncryptedExtensions ‖ Certificate ‖ CertificateVerify ‖ Finished, and both directions use the RFC 8446 7.1/7.3 application traffic keys of the X25519 shared secret and that transcript) |
| `Connection::is_connected` | `value`, `established` | (new, tlsproof) `result ≡ est_phase client.phase`; `result ≡ true → specs.Secure …`: reaching Established means `Secure` |
| `Connection::step` | `secure` | (tlsproof) once the client is `verified`, `specs.Secure` holds |
| `Connection::new` | `made`, `empty` | the verifier is the one given, the client's name is `host`, not verified; `received` is empty |
| `Connection::start`, `send`, `close` | `same`, `kept` | the verifier is unchanged; the name and `received` are kept; `send` and `close` keep `Authenticated` |
| `Connection::new`, `start`, `step`, `send`, `close` | `recv` | (wave 28, tlsrecv) `tls`'s `specs.Received client b received`: made by `new` with `b = []`, kept by `start`, `send`, `close`, and by `step` with `b` grown by the input: `received` is exactly the contents of the application-data records in the bytes `b` received, in order, each opened (tag checked) under the client's read keys (once verified the server application traffic keys, `Secure`) at the sequence number counting the records before it; none from a record that failed to open, before the Finished, or after an alert (see `//tls`'s README, wave 28) |
| `Connection::send` | `authenticated` | records come out only if `Authenticated` held before the call |
| `Connection` | invariant `facts` | `tls`'s `VFacts` for `ChainOk`/`Pending`/`SignedBy`: what the client recorded as accepted was accepted by this verifier |
| `Trust::new` | `made`, `refused` | the anchors are `parse_all` (x509's `parse_anchor` of each) of the DER given, the time is `now`; `None` exactly when an anchor does not parse |
| `impl Verifier for Trust` | `accepted`, `signed`, `kept`, `unchanged` (the trait's clauses) | with `chain_ok = ChainOk anchors now`, `pending = Pending leaf` (the stored key is the parsed chain's `leaf_key`), `signed_by = SignedBy`, `same` = equal anchors and time |
| `check_server` | `accepted` | `Some cs` → `parse_chain chain ≡ Some cs` and `PathOk anchors now name cs`: `Accepted verifies (take k cs) anchors name now` for some `k ≤ length cs` |
| `check_server` | `complete` | `parse_chain chain ≡ Some cs`, `k ≤ length cs` and `Accepted verifies (take k cs) …` → `Some cs` |
| `SigCheck::verify` | (`SignatureCheck`) | `result ≡ verifies signer signed alg sig` |
| `RsaCheck::verify` | (`SignatureCheck`) | `result ≡ rsa_verifies signer signed alg sig` (sha256WithRSAEncryption only) |
| `parse_all`, `parse_anchors`, `leaf_key`, `cv_check`, `cv_ok`, `pss_by`, `pkcs1_by`, `pkcs1_with`, `ecdsa_by`, `ecdsa384_by`, `p384_by`, `p384_sha256_by` | | equal their specs |

`Authenticated` is proved through `tls`'s generic clauses (`facts`, `stays`, `checked` on
`handshake_ok`, and the `auth_ok` invariant; see `system/tls/README.md`): the theorem rests on
`tls` passing to the verifier exactly the chain and signed content it records, and on the
verifier's clauses. The loop invariant for `parse_all` is in `proofs/Invariants.antt`; the
ruleset in `proofs/Lib.antt` (`with_elements`, `append-nil`, `append_assoc`) proves the rest,
except `check_server`'s `accepted` and `Trust::certificates`' `accepted` (by hand in
`proofs/Server.antt`, from x509's `check_path` clauses).

The statement is not vacuous: the interop tests below reach `authenticated() == true` and
application data against OpenSSL.

### Mutation checks

Each change below was made, `tools/rbuild build` run, and the build failed on the goal shown;
then the code was restored.

| Change | Fails |
|---|---|
| `RsaCheck::verify` without the algorithm check | `impl-SignatureCheck-for-RsaCheck-verify` |
| `ecdsa_by` without the P-256 key-algorithm check | `ecdsa_by` |
| `SigCheck::verify` checks an ecdsa-with-SHA256 signature with the RSA key | `impl-SignatureCheck-for-SigCheck-verify` |
| `cv_check` accepts any scheme for a P-256 key | `cv_check` |
| `leaf_key` copies the P-256 key of the last certificate instead of the first | `leaf_key` |
| `Trust`'s ghost `signed_by` defined as `⊤` | `Connection::step` (`facts`) |
| `check_server` checks the whole chain instead of `strip cs` (before wave 9) | `check_server` `accepted` |
| `check_server` asks `check_path` for the host `localhost` instead of `name` (wave 9) | `check_server` `accepted` and `complete` |
| `p384_sha256_by` checks with p384's `verify_der` (SHA-384) (wave 9) | `p384_sha256_by` |
| x509 `check_path`: the stop test reads chain[k + 1] instead of chain[k] | x509 `chain-path` (`value`) |
| x509 `climb` (spec, code and step lemmas together): the link below the stop checked at pathLen index k + 1 | x509 `climb-to`, `climb-from` (the lemmas behind `accepted` and `shortest`) |
| `cv_ok` accepts any scheme | `cv_ok` |
| `certificates` does not store the leaf key | `impl-Verifier-for-Trust-certificates` (`accepted`) |
| `certificates` stores the key of a different certificate | `impl-Verifier-for-Trust-certificates` |
| `Trust`'s ghost `chain_ok` defined as `⊤` | `Connection::step` (`facts` and `data_authenticated`) |
| `SigCheck::verify` checks sha384WithRSAEncryption with SHA-512 | `impl-SignatureCheck-for-SigCheck-verify` |
| `pss_by` verifies 0x0805 with SHA-512 | `pss_by` |
| `parse_anchors` uses `parse_certificate` | `parse_anchors` |
| `ecdsa384_by` checks with `verify_der` (SHA-256) | `ecdsa384_by` |
| `p384_by` checks the P-256 key algorithm instead of P-384 | `p384_by` |
| `cv_check` accepts 0x0403 for a P-384 key | `cv_check` |
| tls: chain recorded even when the verifier says no | tls `on_message` `facts` |
| tls: CertificateVerify accepted even when the verifier says no | tls `on_message` `facts` |
| tls: CertificateVerify content over the message, not the transcript | tls `on_message` (`auth_ok`) |
| tls: WaitCertificate goes straight to WaitFinished | tls `on_message` (`auth_ok`) |
| tls: `cert_at` off by one | tls `on_message` (`auth_ok`) |

## Only tested

`src/tests.rt`, run by `tools/rbuild test //trust:all` (7 tests), on chains made by
`gen/gen.py` and `gen/gen_paths.py` (into `src/paths.rt`) (Python `cryptography`; it also checks every signature it makes) into
`src/vectors.rt`:

- `times`: `x509_time` at 1970, 2000-02-29 (both ends), 1972-03-01, 2001, 2009, 2025/2027, 2038,
  2100 (not a leap year), the last second of 9999 and saturation after it. `x509_time` is not
  proved against a calendar.
- `anchors`: `Trust::new` with one, two and no anchors; truncated and garbage anchors refused;
  the root re-signed with serial number 0 (`LAXROOT`) accepted as an anchor and refused by
  `parse_all`, the ordinary chain accepted under it, and refused when it is sent along (the
  chain is parsed strictly).
- `chains`: a good chain (exact name and a wildcard), the root sent along, wrong hosts, validity
  bounds at both ends, an expired leaf, an unknown root with the same names (with and without its
  root sent), cross-signed mixes, a flipped signature, sha384WithRSAEncryption and sha512WithRSAEncryption
  leaves and an all-SHA-384 intermediate accepted (and refused for the wrong name or root), a P-256
  leaf under RSA CAs (chain accepted), a missing intermediate, only the root, empty, garbage,
  wrong order, no anchors.
- `path_building` (`src/paths.rt`): the ordinary chain with and without its root; the anchor
  cross-signed by an outside root sent above the intermediate (accepted at the intermediate;
  refused before wave 9), with the outside root after it, with an expired cross-signature or the
  anchor twice above (ignored); with the outside root as the only anchor, the same chain accepted
  through the cross-signature, and refused when that one is expired or missing; a leaf issued by
  the anchor directly with the cross-signed anchor after it; the anchor's own constraints decide:
  the anchor re-issued with pathLen 0 refuses the chain even though the cross-signed copy (no
  pathLen) or the root is sent, an anchor out of its validity refuses it though the copy is in
  time, and a second anchor (the outside root) is a path of its own; a fake root with the
  anchor's name and another key, and a chain under it, refused whether the fake, the anchor or
  its cross-signature is sent above (and accepted under the fake as anchor); real and fake
  certificates mixed; wrong host, missing intermediate, wrong order, the cross-signed copy as a
  leaf; an unparsable certificate above the stopping point refuses (everything is still parsed
  strictly); a P-384 root cross-signed with sha384WithRSAEncryption above a P-256 intermediate
  signed ecdsa-with-SHA384 (example.com's shape), under the P-384 root and under the outside root.
- `certificate_verify`: no key before a chain; the right PSS signature; another key's, a PKCS #1
  v1.5 signature, schemes 0x0401/0x0805/0x0809, other content and a flipped byte refused;
  rsa_pss_rsae_sha384 and _sha512 signatures accepted each under its own scheme only, refused
  for other content, a flipped byte and scheme 0x0601; for a
  P-256 leaf under RSA CAs its ECDSA signature accepted and RSA ones refused; for an RSA leaf the
  ECDSA scheme refused; a refused chain keeps the previous key.
- `ecdsa_chains`: an all-P-256 chain (root, intermediate, leaf) with and without the root sent,
  wrong host, not yet valid, the RSA root as anchor, missing intermediate, an unknown P-256 root
  with the same name (and the right intermediate key under it), a flipped ECDSA signature byte,
  ecdsa-with-SHA384 by the P-256 intermediate accepted (and refused under the other
  intermediate), a P-384 leaf key (chain accepted), a P-384 intermediate (its ecdsa-with-SHA256
  and ecdsa-with-SHA384 signatures accepted since wave 9; the SHA-256 one refused before, with a
  flipped signature byte, and under the other root), mixed chains (a P-256 intermediate under the RSA root signing an RSA leaf,
  accepted; under the wrong anchor, refused; an RSA leaf whose names chain to it but signed by
  another key, refused).
- `ecdsa_certificate_verify`: no key before a chain; the right ECDSA signature; another key's,
  other content, a flipped byte, and the right signature under schemes 0x0804/0x0503/0x0807/0x0401
  refused; a P-384 leaf: 0x0503 by its key accepted, other content, a flipped byte, a P-256 signature and
  0x0403/0x0805 refused; the mixed chain's RSA leaf takes
  PSS and refuses ECDSA.

**Interop** (`demo/interop.sh`): `//trust/demo` (a Linux program: anchor DER file, host, message;
time from `CLOCK_REALTIME`; randomness from `/dev/urandom`) bridged by `demo/bridge.py` to
`openssl s_server -tls1_3 -ciphersuites TLS_CHACHA20_POLY1305_SHA256 -groups X25519 -rev` with RSA
certificates the script makes on the spot (root, intermediate, leaves). The client trusts only the
root. All 31 cases pass (OpenSSL 3.5):

1. good chain: authenticated, a line sent, the reversed line received, close;
2. the same with the server's bytes 7 at a time;
3. the server sends its root too;
4. wrong host (`evil.test`): bad_certificate (42), no connection;
5. an expired leaf (valid only in 2020): bad_certificate;
6. an unknown root with the same names: bad_certificate;
7. a CertificateVerify from a different key: the bridge decrypts the server's flight with the
   handshake secret from s_server's `-keylogfile`, replaces the signature with a valid
   rsa_pss_rsae_sha256 signature by another RSA key over the right content, recomputes the
   Finished to match, and encrypts again: decrypt_error (51), no connection;
8. control for 7: the same rewriting signed with the leaf's own key is accepted (authenticated;
   the server then refuses our Finished, since its transcript differs);
9. the Finished's verify_data flipped (record re-encrypted): decrypt_error, no connection;
10. a P-256 chain (root, intermediate, leaf made with `openssl req -newkey ec`): authenticated
    (the server signs its CertificateVerify with ecdsa_secp256r1_sha256), data both ways;
11. an RSA leaf signed with ECDSA by a P-256 intermediate under the RSA root: authenticated;
12. a P-256 leaf signed with RSA by an RSA intermediate under the P-256 root: authenticated;
13. P-256 chain, wrong host: bad_certificate;
14. a second P-256 root with the same name: bad_certificate;
15. a P-384 leaf key under the P-256 intermediate, CertificateVerify ecdsa_secp384r1_sha384:
    authenticated (refused before P-384 was wired in);
16. the CertificateVerify signed again (ECDSA) by another P-256 key, the Finished recomputed:
    decrypt_error, no connection;
17. control for 16, signed again with the leaf's own key: authenticated;
18. an RSA leaf's CertificateVerify replaced by an ecdsa_secp256r1_sha256 signature by a P-256
    key (scheme and key kind do not match): decrypt_error, no connection;
19. an RSA chain all signed with sha384WithRSAEncryption, the server forced to
    rsa_pss_rsae_sha384 (`-sigalgs`): authenticated, data both ways;
20. the same with SHA-512 and rsa_pss_rsae_sha512: authenticated;
21. a P-256 chain signed with ecdsa-with-SHA384: authenticated;
22. the SHA-384 chain's CertificateVerify signed again (rsa_pss_rsae_sha384) by another RSA key,
    the Finished recomputed: decrypt_error, no connection;
23. the root again with serial number 0 (`openssl x509 -set_serial 0`) as the only anchor, the
    ordinary chain: authenticated;
24. an all-P-384 chain signed ecdsa-with-SHA384: authenticated;
25. its CertificateVerify signed again by another P-384 key: decrypt_error, no connection;
26. (path building) leaf + intermediate + the root's name and key certified by an outside root
    (`xroot`), anchor the root: authenticated (refused before wave 9);
27. the same chain with the outside root as the anchor: authenticated through `xroot`;
28. leaf + intermediate + `xroot` + the outside root, anchor the root: authenticated;
29. the fake chain of case 6 (second root with the same name) with `xroot` sent above it:
    bad_certificate;
30. the anchor re-issued (same name and key) with pathlen 0, chain leaf + intermediate + `xroot`:
    bad_certificate (the anchor's own constraint);
31. a P-256 leaf signed ecdsa-with-SHA256 by the P-384 intermediate of case 24: authenticated
    (refused before wave 9).

`openssl s_server` refuses a key that does not match its certificate, hence the rewriting bridge.
Usage: `tools/rbuild fetch //trust/demo:demo DEMO; system/trust/demo/interop.sh DEMO WORKDIR [PORT]`.

## Real https sites after wave 7 (by hand, 2026-12-24)

`build/web.elf` (this branch) under QEMU TCG (`-m 256M`, QEMU user networking and its DNS, an
empty store disk), `https://SITE/` typed into the address line, the browser's serial log read
after each (`web: got`/`failed`, `web: took`). The chains were read on the host with
`openssl s_client` restricted to TLS 1.3, ChaCha20-Poly1305 and X25519. Compare the table in
`system/browse/README.md` (before wave 7).

Two runs: after SHA-384/512 (before P-384 was wired in), and after P-384 (this branch's head;
the browser then had 135 of the 146 roots, see `system/roots/README.md`).

| Site | Before P-384 | After P-384 | Chain, and why |
|---|---|---|---|
| www.debian.org | loaded, secure, 2.8 s | loaded, secure, 3.2 s | RSA, Let's Encrypt, ISRG Root X1; SHA-256 |
| www.gnu.org | no answer in time (60 s) | no answer in time (60 s) | the host could not reach it either at the time (curl over TLS 1.3 timed out after 30 s); not a TLS failure |
| www.python.org | loaded, secure, 0.8 s | loaded, secure, 0.9 s | RSA, GlobalSign; SHA-256 |
| www.google.com | loaded, secure, 3.4 s | loaded, secure, 3.5 s | P-256 leaf, RSA CAs |
| www.rust-lang.org | redirected to rust-lang.org, loaded, secure, 3.7 s | the same, 4.3 s | RSA, Let's Encrypt |
| www.mozilla.org | loaded, secure, 2.4 s | loaded, secure, 2.6 s | RSA, Let's Encrypt |
| www.kernel.org | **loaded, secure (new)**, 2.1 s | loaded, secure, 2.4 s | GlobalSign Atlas R46 DV TLS CA and Root R46 signed sha384WithRSAEncryption |
| github.com | Certificate not accepted | **loaded, secure (new)**, 23.3 s | Sectigo DV E36 signed ecdsa-with-SHA384 by the P-384 root Sectigo E46 |
| www.wikipedia.org | Certificate not accepted | **secure (new)**, but the page is the server's 403, 31.3 s | leaf signed by Let's Encrypt YE1 (P-384), YE1 by Root YE (P-384), cross-signed by ISRG Root X2 (P-384). The 403 is the server's: the request has no User-Agent |
| example.com | Certificate not accepted | Certificate not accepted, 21.3 s | the server sends SSL.com TLS ECC Root CA 2022 cross-signed by Comodo's AAA Certificate Services, which is not in the bundle. The self-signed SSL.com TLS ECC Root CA 2022 is now an anchor, but `trust` drops only a last *self-issued* certificate and x509's `check_chain` needs the last certificate's issuer to be an anchor: there is no path building that stops at an anchor found inside the chain |
| www.cloudflare.com | Certificate not accepted | TLS connection failed, 21.2 s | GTS WE1 signed ecdsa-with-SHA384 by GTS Root R4 (P-384), sent cross-signed by GlobalSign Root CA (an anchor). The handshake was cut off rather than refused; most likely the server timed out while the browser spent about 20 s on P-384 verification under TCG (not confirmed) |

So SHA-384/512 RSA chains (kernel.org) and P-384 chains (github.com, wikipedia.org) now verify.
P-384 verification is slow under TCG: about 20 s per P-384 signature (field arithmetic on 8
limbs with inverses as powers, not constant-time, unoptimised), during which the screen does not
answer. What is left: path building to an anchor inside the sent chain (example.com), and speed
(cloudflare.com, probably). Both done in wave 9: see the next section.

## Real https sites after wave 9 (by hand, 2026-12-24)

`build/web.elf` rebuilt at this branch's head (path building, ecdsa-with-SHA256 by P-384 keys,
the faster P-384), the same 11 sites, `https://SITE/` typed into the address line under QEMU TCG
(`-m 256M`, QEMU user networking and its DNS, an empty store disk), driven over QMP.

**No HTTP request was sent to any site.** The browser's requests carry `User-Agent: rattle-os`
(system/fetch, not changed here), so the guest's frames went through a relay that, on port 443,
dropped the client's first TLS record of type 23 and everything the client sent after it on that
connection. In TLS 1.3 that record is the client's encrypted Finished (or an encrypted alert), and
the client sends it only after checking the server's chain and CertificateVerify; the servers saw
a ClientHello (with the site's name) and nothing else. The relay logged the length of that first
encrypted record: 53 is a Finished (4-byte header, 32 bytes of HMAC-SHA-256, the type byte, the
16-byte tag), 19 would be an alert. So the verdict is read twice: the browser's log ("Certificate
not accepted" for a refused chain) and the record the client tried to send. After a Finished, the
browser then waits for an answer that cannot come: "No answer in time" (60 s) or "TLS connection
failed" (the server gave up waiting for the Finished), so the times below are not load times.

| Site | After wave 7 | Wave 9: the browser's verdict on the chain | Chain, and why |
|---|---|---|---|
| www.debian.org | loaded, secure | **accepted** (Finished; then TLS connection failed, 10.4 s) | RSA: leaf, Let's Encrypt YR1, Root YR, issued by ISRG Root X1 |
| www.gnu.org | no answer in time | no handshake (no answer in time, 60.3 s) | the host could not complete a TLS handshake with it either (`openssl s_client`, 25 s): not a certificate failure |
| www.python.org | loaded, secure | **accepted** (Finished; then no answer in time) | RSA, GlobalSign Atlas R3 DV TLS CA 2025 Q4, GlobalSign Root R3 |
| www.google.com | loaded, secure | **accepted** (Finished; then TLS connection failed, 10.2 s) | P-256 leaf, WR2, GTS Root R1 cross-signed by GlobalSign Root CA |
| www.rust-lang.org | loaded, secure | **accepted** (Finished; then no answer in time) | the leaf is for rust-lang.org and www.rust-lang.org; Let's Encrypt YR2, Root YR |
| www.mozilla.org | loaded, secure | **accepted** (Finished; then no answer in time) | RSA, Let's Encrypt YR1, Root YR |
| www.kernel.org | loaded, secure | **accepted** (Finished; then no answer in time) | GlobalSign Atlas R46 DV TLS CA 2026 Q3, Root R46 (sha384WithRSAEncryption), cross-signed by Root R3 |
| github.com | loaded, secure, 23.3 s | **accepted** (Finished; 69.5 s in all, so about 9.5 s to the Finished) | Sectigo DV E36 (ecdsa-with-SHA384 by Sectigo Root E46, P-384) |
| www.wikipedia.org | secure (the server's 403), 31.3 s | **accepted** (Finished; 78.3 s in all, so about 18 s to the Finished) | Let's Encrypt YE1, Root YE (P-384), ISRG Root X2 (P-384) |
| example.com | Certificate not accepted | **accepted (new)** (Finished; then TLS connection failed, 15.0 s) | now leaf, Cloudflare TLS Issuing ECC CA 3, SSL.com TLS Transit ECC CA R2, and SSL.com TLS ECC Root CA 2022 cross-signed by Comodo AAA (not an anchor). Path building stops at Transit R2, which the anchor SSL.com TLS ECC Root CA 2022 issued (a P-384 signature under the anchor's own key); the cross-signed copy is never consulted |
| www.cloudflare.com | TLS connection failed (handshake cut off) | **accepted (new)** (Finished; then TLS connection failed, 14.7 s) | WE6 (ecdsa-with-SHA384 by GTS Root R4, P-384); GTS Root R4 is an anchor, so the walk stops at WE6, and GTS Root R4 cross-signed by GlobalSign is not consulted. The handshake now finishes before the server gives up |

So every reachable site's chain is accepted, including the two that failed after wave 7: example.com
by path building, and cloudflare.com because P-384 verification is now fast enough (about 5.5 s
per signature under TCG instead of about 9.5, measured in `system/p384/README.md`), and it stops at
the first anchor. Whether each page then loads and renders was not checked, because no request
was sent.

## Not established

Authentication, as proved, rests on these, none of which is proved here:

- **The trust anchors given.** `Authenticated` is relative to the anchors passed to `Trust::new`;
  anyone holding an anchor's key can impersonate any name. No anchor set is shipped.
- **The clock value given.** Validity is checked against `now` as passed. Nothing checks that it
  is the real time; on the nucleus it is the CMOS RTC read at boot (assumed UTC) plus ticks, and
  `x509_time` is only tested.
- **These algorithms only.** Certificate signatures: sha256/384/512WithRSAEncryption by an RSA
  key, ecdsa-with-SHA256 or ecdsa-with-SHA384 by a P-256 or P-384 key. CertificateVerify:
  rsa_pss_rsae_sha256/384/512 by an RSA leaf, ecdsa_secp256r1_sha256 by a P-256 leaf,
  ecdsa_secp384r1_sha384 by a P-384 leaf. No Ed25519, no RSA-PSS certificate signatures, no
  P-521, no SHA-1.
- **No revocation.** No CRLs, OCSP or stapling; a revoked certificate is accepted.
- **The primitives' specs, not their security.** `rsassa_pkcs1_v15_verify`, `rsassa_pss_verify`,
  ECDSA `verify_der`, SHA-256 and HMAC are proved to be implemented as their specs (in `//rsa`,
  `//p256`, `//store`, `//crypto`) (how far those specs are checked against RFC 8017, FIPS 186-5
  and FIPS 180-4 is in those crates' READMEs; p256's spec rests on unproved facts such as p and n
  being prime and the binary method being repeated addition, see its README). There
  is no cryptographic claim: nothing here says that a valid signature can only be made with the
  private key, that the key exchange is secret, or that the connection is secure in any
  computational sense.
- **The transcript.** `HandshakeOk` ties the Finished check, the Certificate and the
  CertificateVerify to the client's stored `transcript`, and the handshake keys to `shared` and
  that transcript. `//tls`'s waves 18 and 28 (lifted here as `Secure` and the `recv` clauses)
  add that the transcript is the ClientHello sent followed by the decrypted handshake stream
  received, that `shared` is X25519 of the client's key and the server's share, and that the
  reported `Data` was opened under the application traffic keys of that schedule. That a record
  opening under those keys was sent by the server is AEAD integrity, assumed.
- **x509's leniencies** (see `system/x509/README.md`): names compared byte for byte, no name
  constraints, policies or extended key usage (a non-critical EKU is ignored, so a certificate
  for clientAuth only is accepted; a critical one makes the certificate unusable), no IP-address names, pathLen counting every certificate.
- **Path building is a walk up the chain as sent.** The certificates are taken in the order the
  server sent them, from the leaf, and the walk stops at the first one an anchor issued; nothing
  reorders them, skips an unrelated one, chooses among several issuers, or fetches a missing
  intermediate (AIA). A chain that needs any of these is refused. Every sent certificate, above
  the stopping point too, must still parse strictly, so an unparsable extra certificate refuses
  the chain (stricter than browsers). At each certificate every anchor is tried: the walk stops
  there if any anchor, under its own subject, key and constraints, issued it.
- **The leaf key's usage.** keyUsage digitalSignature on the leaf is not required for the
  CertificateVerify.
- **Constant time.** Nothing is constant-time.
- `x509_time` (only tested), the demo binary and the bridge are outside the proof.
