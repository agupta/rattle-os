# trust: authenticated TLS

A `tls::Verifier` that checks the server's certificate chain with `//x509` against trust anchors
given as DER certificates, with RSA certificate signatures (`//rsa`'s PKCS #1 v1.5 / SHA-256), and
the TLS 1.3 CertificateVerify signature (rsa_pss_rsae_sha256) under the leaf's key; and
`Connection`, a `tls::Client` kept together with that verifier, whose clauses say that
application data is reported only once the server is authenticated. The crate is pure: no I/O,
and the time is an argument.

The crate is `#![total]`. Nothing in it uses `unsafe`, an axiom, `#[unconfined]` or an unproved
goal. `tools/rbuild build //trust/...` checks all of it; the demo binary in `demo/` is the only
exception (its `main` and I/O helpers are `#[unconfined]`, like `//tls/demo`'s).

## API

```rust
pub const RSA_PSS_RSAE_SHA256: usize = 0x0804;
pub struct RsaCheck {}                       // x509::SignatureCheck: sha256WithRSAEncryption only
pub fn parse_all(ders: &[Vec<u8>]) -> Option<Vec<Certificate>>;
pub fn check_server(anchors: &[Certificate], now: u64, name: &[u8], chain: &[Vec<u8>]) -> Option<Vec<Certificate>>;
pub fn cv_ok(key: &Option<RsaKey>, scheme: usize, content: &[u8], sig: &[u8]) -> bool;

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

pub mod time { pub fn x509_time(unix: u64) -> u64; }   // seconds since 1970 → YYYYMMDDHHMMSS
```

`now` is x509's time format, the number YYYYMMDDHHMMSS (UTC). On the nucleus,
`clock_gettime(CLOCK_REALTIME)` gives seconds since 1970 from the CMOS RTC (see
`docs/STAGE5.md`), and `time::x509_time` converts them. `random` and `private` must come from a
source of randomness: `/random` on the nucleus, `/dev/urandom` on Linux.

A chain the server sends may end with its root; a last self-issued certificate is dropped before
checking (`kept`), since x509's `check_chain` refuses a chain that contains its anchor and a root
sent by the server is never trusted for being sent.

## What is proved

Specs: `specs/Trust.antt`. The end-to-end statement is `Authenticated anchors now c`:

- `HandshakeOk c` (from `//tls`): the client is verified and Established/Closed, the server's
  Finished MAC was checked over the stored transcript under the key schedule's server handshake
  traffic secret (`FinishedChecked`), the transcript holds a Certificate message whose body parses
  to `c.chain` (`CertIn`) and right after it a CertificateVerify whose body parses to
  `(c.cv_scheme, c.cv_sig)` (`CvIn`), with `c.cv_content` the RFC 8446 4.4.3 signed content over
  the SHA-256 of the transcript before it, and the CertificateVerify directly before the Finished;
- `ChainOk anchors now c.name c.chain`: every DER certificate of the chain parses (x509's
  `parse_certificate`), and the parsed chain, without a last self-issued certificate, satisfies
  x509's `Accepted` for the client's server name at `now` with the hook `verifies`
  (sha256WithRSAEncryption with NULL parameters, checked with `rsassa_pkcs1_v15_verify` under the
  issuer's RSA key; every other algorithm refused). `Accepted` is: the leaf has a dNSName matching
  the name, every certificate is usable (no unknown critical extension) and within its validity
  period, each is issued by the next (names byte-equal, CA, keyCertSign if keyUsage, pathLen,
  signature), and the last by one of the anchors (itself usable and in time);
- `SignedBy c.chain c.cv_scheme c.cv_content c.cv_sig`: the scheme is 0x0804 and
  `rsassa_pss_verify` (SHA-256, MGF1-SHA-256, 32-byte salt) holds under the RSA key of the parsed
  chain's first certificate.

Clauses:

| Function | Clause | Meaning |
|---|---|---|
| `Connection::step` | `data_authenticated` | if the returned events contain `Data`, `specs.Authenticated self.trust.anchors self.trust.now self.client` |
| `Connection::step` | `same` | the anchors and the time are unchanged |
| `Connection::authenticated` | | `result ≡ true → specs.Authenticated …` |
| `Connection::new` | `made` | the verifier is the one given, the client's name is `host`, not verified |
| `Connection::start`, `send`, `close` | `same` | the verifier is unchanged |
| `Connection` | invariant `facts` | `tls`'s `VFacts` for `ChainOk`/`Pending`/`SignedBy`: what the client recorded as accepted was accepted by this verifier |
| `Trust::new` | `made`, `refused` | the anchors are `parse_all` of the DER given, the time is `now`; `None` exactly when an anchor does not parse |
| `impl Verifier for Trust` | `accepted`, `signed`, `kept`, `unchanged` (the trait's clauses) | with `chain_ok = ChainOk anchors now`, `pending = Pending leaf` (the stored key is the parsed chain's leaf key), `signed_by = SignedBy`, `same` = equal anchors and time |
| `check_server` | `accepted` | `Some cs` → `parse_all chain ≡ Some cs` and `Accepted verifies (strip cs) anchors name now` |
| `RsaCheck::verify` | (`SignatureCheck`) | `result ≡ verifies signer signed alg sig` |
| `parse_all`, `kept`, `leaf_rsa`, `cv_ok`, `pkcs1_by` | | equal their specs; `kept` also `within` (≤ length) |

`Authenticated` is proved through `tls`'s generic clauses (`facts`, `stays`, `checked` on
`handshake_ok`, and the `auth_ok` invariant; see `system/tls/README.md`): the theorem rests on
`tls` passing to the verifier exactly the chain and signed content it records, and on the
verifier's clauses. The loop invariant for `parse_all` is in `proofs/Invariants.antt`; the
ruleset in `proofs/Lib.antt` (`with_elements`, `append-nil`, `append_assoc`) proves the rest.

The statement is not vacuous: the interop tests below reach `authenticated() == true` and
application data against OpenSSL.

### Mutation checks

Each change below was made, `tools/rbuild build` run, and the build failed on the goal shown;
then the code was restored.

| Change | Fails |
|---|---|
| `RsaCheck::verify` without the algorithm check | `impl-SignatureCheck-for-RsaCheck-verify` |
| `check_server` checks the whole chain instead of `strip cs` | `check_server` `accepted` |
| `cv_ok` accepts any scheme | `cv_ok` |
| `certificates` does not store the leaf key | `impl-Verifier-for-Trust-certificates` (`accepted`) |
| `certificates` stores the key of a different certificate | `impl-Verifier-for-Trust-certificates` |
| `Trust`'s ghost `chain_ok` defined as `⊤` | `Connection::step` (`facts` and `data_authenticated`) |
| tls: chain recorded even when the verifier says no | tls `on_message` `facts` |
| tls: CertificateVerify accepted even when the verifier says no | tls `on_message` `facts` |
| tls: CertificateVerify content over the message, not the transcript | tls `on_message` (`auth_ok`) |
| tls: WaitCertificate goes straight to WaitFinished | tls `on_message` (`auth_ok`) |
| tls: `cert_at` off by one | tls `on_message` (`auth_ok`) |

## Only tested

`src/tests.rt`, run by `tools/rbuild test //trust:all` (4 tests), on chains made by
`gen/gen.py` (Python `cryptography`; it also checks every signature it makes) into
`src/vectors.rt`:

- `times`: `x509_time` at 1970, 2000-02-29 (both ends), 1972-03-01, 2001, 2009, 2025/2027, 2038,
  2100 (not a leap year), the last second of 9999 and saturation after it. `x509_time` is not
  proved against a calendar.
- `anchors`: `Trust::new` with one, two and no anchors; truncated and garbage anchors refused.
- `chains`: a good chain (exact name and a wildcard), the root sent along, wrong hosts, validity
  bounds at both ends, an expired leaf, an unknown root with the same names (with and without its
  root sent), cross-signed mixes, a flipped signature, sha384WithRSAEncryption refused, an ECDSA
  leaf under RSA CAs (chain accepted), a missing intermediate, only the root, empty, garbage,
  wrong order, no anchors.
- `certificate_verify`: no key before a chain; the right PSS signature; another key's, a PKCS #1
  v1.5 signature, schemes 0x0401/0x0805/0x0809, other content and a flipped byte refused; an ECDSA
  leaf gives no key; a refused chain keeps the previous key.

**Interop** (`demo/interop.sh`): `//trust/demo` (a Linux program: anchor DER file, host, message;
time from `CLOCK_REALTIME`; randomness from `/dev/urandom`) bridged by `demo/bridge.py` to
`openssl s_server -tls1_3 -ciphersuites TLS_CHACHA20_POLY1305_SHA256 -groups X25519 -rev` with RSA
certificates the script makes on the spot (root, intermediate, leaves). The client trusts only the
root. All nine cases pass (OpenSSL 3.5):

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
9. the Finished's verify_data flipped (record re-encrypted): decrypt_error, no connection.

`openssl s_server` refuses a key that does not match its certificate, hence the rewriting bridge.
Usage: `tools/rbuild fetch //trust/demo:demo DEMO; system/trust/demo/interop.sh DEMO WORKDIR [PORT]`.

## Not established

Authentication, as proved, rests on these, none of which is proved here:

- **The trust anchors given.** `Authenticated` is relative to the anchors passed to `Trust::new`;
  anyone holding an anchor's key can impersonate any name. No anchor set is shipped.
- **The clock value given.** Validity is checked against `now` as passed. Nothing checks that it
  is the real time; on the nucleus it is the CMOS RTC read at boot (assumed UTC) plus ticks, and
  `x509_time` is only tested.
- **RSA only.** Certificate signatures must be sha256WithRSAEncryption, and the CertificateVerify
  rsa_pss_rsae_sha256 by an RSA leaf. No ECDSA (an ECDSA-signed chain or an EC leaf is refused,
  so most public web servers today fail), no RSA-PSS certificate signatures, no SHA-384/512.
- **No revocation.** No CRLs, OCSP or stapling; a revoked certificate is accepted.
- **The primitives' specs, not their security.** `rsassa_pkcs1_v15_verify`, `rsassa_pss_verify`,
  SHA-256 and HMAC are proved to be implemented as their specs (in `//rsa`, `//store`, `//crypto`)
  (how far those specs are checked against RFC 8017 and FIPS 180-4 is in those crates' READMEs). There
  is no cryptographic claim: nothing here says that a valid signature can only be made with the
  private key, that the key exchange is secret, or that the connection is secure in any
  computational sense.
- **The transcript.** `HandshakeOk` ties the Finished check, the Certificate and the
  CertificateVerify to the client's stored `transcript`, and the handshake keys to `shared` and
  that transcript. As in `//tls`, it is not proved that the stored transcript is the ClientHello
  sent followed by the decrypted messages received (the code builds it that way), nor that
  `shared` is X25519 of the client's key and the server's share, nor that the application traffic
  keys used for the reported `Data` come from the same key schedule (a property of the code, not
  a clause). So the proof says: what the client recorded as the handshake was authenticated; that
  the recorded handshake is the one on the wire and protects the data is tested, not proved.
- **x509's leniencies** (see `system/x509/README.md`): names compared byte for byte, no name
  constraints, policies or extended key usage (a non-critical EKU is ignored, so a certificate
  for clientAuth only is accepted; a critical one makes the certificate unusable), no IP-address names, pathLen counting every certificate.
- **The leaf key's usage.** keyUsage digitalSignature on the leaf is not required for the
  CertificateVerify.
- **Constant time.** Nothing is constant-time.
- `x509_time` (only tested), the demo binary and the bridge are outside the proof.
