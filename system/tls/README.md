# tls: a TLS 1.3 client (RFC 8446) on `//crypto`

This crate is the client side of TLS 1.3 with one cipher suite, `TLS_CHACHA20_POLY1305_SHA256`, and one
key exchange group, X25519. It has the record layer, the key schedule, the handshake messages a client
writes and reads, and a client state machine that turns bytes from the server into bytes for the server
and events. It does no I/O of its own. ChaCha20-Poly1305, HKDF and X25519 come from `//crypto`, and
SHA-256 comes from `//store`.

**Not authenticated unless you supply a real `Verifier`.** This crate checks no certificate and no
signature. It gives the server's certificate chain and its CertificateVerify signature to a `Verifier`
you pass in. With `AcceptAny`, which the demo uses, the connection is encrypted but **not
authenticated**, so anyone on the path can pretend to be the server. `//trust` is a real verifier
(x509 chains with RSA, RSA-PSS CertificateVerify) and proves what a connection using it has
checked; it builds on the verifier clauses and the `auth_ok` invariant described below.

**There is no randomness here.** `Client::new` takes the ClientHello random and the X25519 private
key as arguments. Both must come from a good source of entropy: `/random` on the nucleus (RDRAND,
see `docs/STAGE5.md`); the Linux demo reads `/dev/urandom`.

The crate is `#![total]`, so the build proves that every function ends and never panics for every
input that meets its `requires`. Nothing in it uses `unsafe`, an axiom, `#[unconfined]` or an unproved
goal. `tools/rbuild build //tls/...` checks all of it. The demo binary in `demo/` is the one exception:
its `main` and its I/O helpers are `#[unconfined]`.

## API

```rattle
pub struct Keys { pub key: [u8; 32], pub iv: [u8; 12] }
pub struct RecordState { .. }                 // keys, sequence number, failed flag
impl RecordState {
    pub fn new(keys: Keys) -> RecordState;
    pub fn failed(&self) -> bool;
    pub fn seal_record(&mut self, ty: u8, content: &[u8]) -> Option<Vec<u8>>;   // 0 < ty, content ≤ 2^14
    pub fn open_record(&mut self, rec: &[u8]) -> Option<(u8, Vec<u8>)>;          // whole record, header included
}

// keys
pub fn early_secret() -> [u8; 32];
pub fn handshake_secret(shared: &[u8]) -> [u8; 32];
pub fn master_secret(hs: &[u8]) -> [u8; 32];
pub fn derive(secret: &[u8], label: &[u8], messages: &[u8]) -> [u8; 32];   // Derive-Secret
pub fn traffic_keys(secret: &[u8]) -> Keys;
pub fn verify_data(base_key: &[u8], messages: &[u8]) -> [u8; 32];         // Finished MAC

// messages (bodies, without the 4-byte handshake header unless noted)
pub fn client_hello(random: &[u8; 32], public: &[u8; 32], name: &[u8]) -> Vec<u8>;  // with header
pub fn server_hello(b: &[u8]) -> Option<[u8; 32]>;        // the server's X25519 share
pub fn encrypted_extensions(b: &[u8]) -> bool;
pub fn certificate(b: &[u8]) -> Option<Vec<Vec<u8>>>;     // cert_data of each entry
pub fn certificate_verify(b: &[u8]) -> Option<(usize, Vec<u8>)>;
pub fn signed_content(hash: &[u8]) -> Vec<u8>;            // what CertificateVerify signs
pub fn extensions(b: &[u8]) -> Option<Vec<(usize, Vec<u8>)>>;

// the client
pub trait Verifier {
    ghost chain_ok: { Self → List ℕ → List (List ℕ) → Type 0 } = { λ _ _ _. ⊤ };
    ghost pending: { Self → List (List ℕ) → Type 0 } = { λ _ _. ⊤ };
    ghost signed_by: { Self → List (List ℕ) → ℕ → List ℕ → List ℕ → Type 0 } = { λ _ _ _ _ _. ⊤ };
    ghost same: { Self → Self → Type 0 } = { λ _ _. ⊤ };
    fn certificates(&mut self, name: &[u8], chain: &[Vec<u8>]) -> bool
        ensures accepted { result ≡ true → chain_ok self.new name.now chain.now × pending self.new chain.now }
        ensures unchanged { (a : Self) → same a self.old → same a self.new };
    fn certificate_verify(&mut self, scheme: usize, content: &[u8], signature: &[u8]) -> bool
        ensures signed { result ≡ true → (c : List (List ℕ)) → pending self.old c
                         → signed_by self.new c scheme content.now signature.now }
        ensures kept { (chain_ok self.old n c → chain_ok self.new n c) × (pending self.old c → pending self.new c) }
        ensures unchanged { (a : Self) → same a self.old → same a self.new };
}
pub struct AcceptAny {}                       // accepts everything: NOT authenticated
pub enum Event { Connected, Data(Vec<u8>), PeerClosed, PeerAlert(u8), Failed(u8) }
impl Client {
    pub fn new(random: [u8; 32], private: [u8; 32], name: &[u8]) -> Client;
    pub fn start(&mut self) -> Vec<u8>;                                  // the ClientHello record
    pub fn step<V: Verifier>(&mut self, input: &[u8], v: &mut V) -> (Vec<u8>, Vec<Event>);
    pub fn send(&mut self, data: &[u8]) -> Option<Vec<u8>>;              // None before the handshake is done
    pub fn close(&mut self) -> Vec<u8>;                                  // close_notify
    pub fn is_connected(&self) -> bool;
    pub fn is_closed(&self) -> bool;
    pub fn verified(&self) -> bool;
    pub fn handshake_ok(&self) -> bool;     // = verified; proves specs.HandshakeOk when true
}
```

`step` accepts input in pieces of any size. A record can arrive in several reads, a read can hold
several records, and a handshake message can be split across records or share a record with other
messages. The client drops change_cipher_spec during the handshake and ignores NewSessionTicket. Any
other unexpected message, a record that fails to authenticate, a bad Finished, or a verifier that says
no ends the connection: the client sends an alert, encrypted once it has keys, and returns
`Event::Failed(alert)`. After that, every call does nothing.

## What is proved

The build proves every clause below for all inputs. The definitions are in `specs/`, written from the
RFC with the RFC text quoted next to them.

### Record layer (`src/record.rt`, `specs/Record.antt`)

| Function | Clause | Meaning |
|---|---|---|
| `nonce` | `result ≡ specs.record_nonce iv seq` | 5.3: the 64-bit sequence number, big-endian and left-padded to 12 bytes, XORed with the IV |
| `seal_record` | `spec` | `result ≡ seal_out self.old ty content` and `self.new ≡ seal_next self.old`. 5.2: `TLSInnerPlaintext = content ‖ type` (no padding is added), header `23, 3, 3, len`, AEAD over the header as additional data |
| `seal_record` | `seq_advances` | on `Some r`: `r ≡ protect keys (record_nonce iv seq) ty content`, the sequence number goes up by exactly one, and the keys stay the same |
| `seal_record` | `round_trip` | `specs.open_out self.old r ≡ Some (ty, content)`: opening what was sealed, under the same state, gives back the type and content |
| `seal_record`, `open_record` | `fails_sticky` | once `failed` is set, the result is `None` and the state never changes again |
| `seal_record`, `open_record` | `none_fails` | a `None` result sets `failed`, so one failure is fatal |
| `open_record` | `spec` | `result ≡ open_out self.old rec`, `self.new ≡ open_next self.old rec`. 5.1/5.2: the framing checks (type 23, legacy version, 22 ≤ length ≤ 2^14 + 256 + 5), AEAD open with the header as additional data, then the padding is stripped (the last nonzero byte is the type, and all zeros is an error) |
| `open_record` | `seq_advances` | on `Some`, the sequence number goes up by exactly one, the keys stay the same, and `failed` stays false |

The lemma `nonce-injective` (`proofs/Record.antt`) says that for any IV, two sequence numbers below
2^64 with the same nonce are equal. Together with `seq_advances`, `fails_sticky`, and the record
failing at `LAST_SEQ` = 2^64 - 1, this means one key never seals two records under the same nonce.

### Key schedule (`src/keys.rt`, `specs/Keys.antt`)

Each function's result equals the spec, which is built from `//crypto`'s `hkdf_extract`,
`derive_secret`, `hkdf_expand_label` and `hmac_sha256` exactly as 7.1 draws it: `early_secret`
(HKDF-Extract(0, 0)), `handshake_secret`, `master_secret`, `derive` (`Derive-Secret`), `traffic_keys`
(7.3: key = HKDF-Expand-Label(secret, "key", "", 32), iv = HKDF-Expand-Label(secret, "iv", "", 12)),
`verify_data` (4.4.4: HMAC(finished_key, Transcript-Hash), where finished_key = HKDF-Expand-Label(base,
"finished", "", 32)). The spec also defines `client/server_hs_secret` and `client/server_ap_secret`
from the shared secret and transcript.

### Messages (`src/messages.rt`, `specs/Messages.antt`)

Each writer and parser equals a spec function:

- `client_hello` equals `specs.client_hello`: legacy_version 0x0303, the random, an empty session id,
  one cipher suite 0x1303, null compression, and the extensions supported_versions (TLS 1.3 only),
  supported_groups (x25519), signature_algorithms (9 schemes), key_share (one x25519 share), and
  server_name if the name is not empty.
- `server_hello` equals `specs.server_hello`. It requires legacy_version 0x0303, rejects the
  HelloRetryRequest random, requires an empty session id echo, cipher suite 0x1303, null compression,
  and exactly the extensions supported_versions (0x0304) and key_share (x25519, 32 bytes) in either
  order, with nothing left over. The result is the server's key share.
- `extensions`, `encrypted_extensions`, `cert_entries`, `certificate`, `certificate_verify` and
  `signed_content` (4.4.3: 64 spaces, the context string, a zero byte, the hash) each equal their spec.

**No over-read.** Every index and slice in these functions is proved in bounds, since that is what
`#![total]` means. Each parser gets the exact body, and its spec requires every length field to end
inside that body, and in most places to end exactly where the body does. So a parser cannot read past
the message, and trailing bytes are rejected where the RFC structure ends.

### The client (`src/client.rt`, `specs/Client.antt`)

`Client` has a ghost field `state_ok : specs.ClientOk phase verified transcript hello_len fin_start
shared s_hs`. Every function that builds or changes a `Client` has to prove it. It says:

- In the phases between ServerHello and the server's Finished, `verified` is false, and the server
  handshake traffic secret in use is `server_hs_secret shared (take hello_len transcript)`. That is the
  key schedule's value for the stored shared secret and the transcript up to and including ServerHello.
- Once `verified` is true, the phase is `Established` or `Closed`, and `FinishedChecked` holds: the
  transcript is the first `fin_start` bytes followed by exactly `[20, 0, 0, 32] ++ verify_data s_hs
  (take fin_start transcript)`. That is a server Finished whose verify_data is the 4.4.4 MAC, under
  that same server handshake traffic secret, over everything before it.

Clauses on the public functions:

| Function | Clause | Meaning |
|---|---|---|
| `step` | `monotone` | `verified` is never reset |
| `step` | `data_after_finished` | if the returned events contain `Data`, the client is `verified` (so, by the invariant, the server's Finished was checked against the transcript) |
| `send` | `monotone`, `sent_after_finished` | `send` returns records only if the client was already `verified` |
| `close` | `monotone` | `verified` is not reset |
| `step`, `on_record`, `on_content`, `on_message`, `on_handshake_bytes` | `name` | the server name is unchanged (for `trust` and `fetch`, whose theorems name the host) |
| `verified` | `result ≡ self.verified` | |

A second ghost field, `auth_ok : specs.AuthOk phase verified transcript hello_len fin_start auth
chain cert_at cv_at cv_end cv_scheme cv_content cv_sig`, records the server's authentication
messages. `auth` is 0 before the Certificate, 1 after it, 2 after the CertificateVerify, and:

- `auth ≥ 1` → `CertIn`: the transcript has a Certificate message (type 11) at `cert_at`, after
  ServerHello, ending at `cv_at`, whose body parses (`certificate`) to `chain`;
- `auth ≥ 2` → `CvIn`: a CertificateVerify message (type 15) from `cv_at` to `cv_end` whose body
  parses (`certificate_verify`) to `(cv_scheme, cv_sig)`, and `cv_content` is
  `signed_content (sha256 (take cv_at transcript))`, the 4.4.3 content over the transcript before it;
- in WaitCertificateVerify `cv_at` is the transcript's end, in WaitFinished `cv_end` is, and once
  verified `cv_end ≡ fin_start`: the CertificateVerify comes right before the checked Finished, and
  the phase order makes it impossible to reach Established without `auth ≡ 2`.

What the verifier said is tied to the client by clauses on `step` (and every helper under it),
generic in the verifier `V`:

| Clause | Meaning |
|---|---|
| `facts` | `specs.VFacts chain_ok pending signed_by v self` is kept: if `auth ≥ 1` the verifier's `chain_ok` holds for `(name, chain)` and `pending` for `chain`; if `auth ≥ 2` its `signed_by` holds for `(chain, cv_scheme, cv_content, cv_sig)` |
| `stays` | the verifier's `same` relation is kept across the call (a verifier uses it to say its configuration, e.g. its trust anchors and time, does not change) |
| `same_auth` | (on `start`, `send`, `close` and the helpers that do not touch them) the authentication fields are unchanged |
| `new` `fresh` | a new client has `auth ≡ 0`, `name ≡` the name given, `verified ≡ false` |
| `handshake_ok` `checked` | `result ≡ true → specs.HandshakeOk self`: verified, Established/Closed, `FinishedChecked`, `auth ≡ 2`, `cv_end ≡ fin_start`, `CertIn` and `CvIn` |

Lemmas for these in `proofs/Client.antt`: `cert-in-ext`, `cv-in-ext`, `slice-new`, `get-new`,
`auth-to-wcert`, `auth-to-wcv`, `auth-to-wf`, `auth-to-est`, `handshake-ok`, `first-is`, `body-is`.

Private helpers carry `progress` clauses (`specs.Progress`: verified never resets, and no `Data`
event is ever added unless verified). The supporting lemmas in `proofs/Client.antt` are
`has-data-snoc`, `extend-ok` (a message appended between ServerHello and Finished keeps the
invariant), `finish-ok` (a checked Finished establishes `FinishedChecked`), and `step-ok`. The loop
invariants for `step` and `on_handshake_bytes` are in `proofs/Invariants.antt`.

### Mutation checks

For each check below, the code was broken on purpose and `tools/rbuild run //tls:tls.dev -- --only …`
was run. Each time the build failed on the clause shown, and then the code was restored.

| Change | Fails |
|---|---|
| seal with the nonce of seq + 1 | `seal_record` `spec` |
| seal without the inner content type byte | `seal_record` `spec` |
| open: an AEAD failure does not set `failed` | `open_record` `none_fails` |
| open: the sequence number is not advanced | `open_record` `seq_advances` |
| traffic IV derived with the label "key" | `traffic_keys` |
| ServerHello parser accepts any cipher suite | `server_hello` |
| ClientHello offers 0x1301 | `client_hello` |
| server handshake secret derived with "c hs traffic" | `on_server_hello` invariant |
| server Finished checked against the client's secret | `on_finished` invariant |
| server Finished check removed | `on_finished` invariant (the hand proof loses the `same_bytes` fact it needs) |
| `Data` reported without checking `verified` | `on_content` `progress` |
| application data accepted in `WaitFinished` | `on_content` `progress` |
| `send` without checking `verified` | `send` `sent_after_finished` |
| `nonce-injective` without the last byte's equation | the lemma |
| WaitCertificate: the chain recorded even when `certificates` says no | `on_message` `facts` |
| WaitCertificateVerify: accepted even when `certificate_verify` says no | `on_message` `facts` |
| CertificateVerify content over the message instead of the transcript | `on_message` (the `auth_ok` part of the invariant) |
| after the Certificate, go straight to WaitFinished | `on_message` invariant (`auth_ok`) |
| `cert_at` one past the message start | `on_message` invariant (`auth_ok`) |

## Only tested

`src/tests.rt`, run by `tools/rbuild test //tls:all`:

- Record layer against records that Python `cryptography` made (`tools/gen_record_tests.py`):
  sealing gives the same bytes, opening works on reference and padded records, a wrong sequence number
  or a flipped byte is fatal, and 16384-byte records round trip.
- RFC 8448 section 3 ("Simple 1-RTT Handshake") for every value that does not depend on AES-GCM:
  the X25519 shared secret, early, handshake and master secrets, all four traffic secrets, the
  handshake and application IVs, both finished keys and verify_data, and the server's
  EncryptedExtensions, Certificate and CertificateVerify parsed from the trace. The trace's
  ServerHello is correctly refused, since it picks TLS_AES_128_GCM_SHA256, and is accepted once its
  suite is changed to 0x1303.
- ClientHello bytes against an independent Python encoder (`tools/gen_hello.py`).

**Interop** (`demo/interop.sh`): the demo binary (`//tls/demo`, a Linux program that runs the client
over standard input and output, takes its randomness from `/dev/urandom`, and uses `AcceptAny`) is
bridged by `demo/bridge.py` to `openssl s_server -tls1_3 -ciphersuites TLS_CHACHA20_POLY1305_SHA256
-groups X25519 -rev`, which uses a throwaway self-signed Ed25519 certificate. OpenSSL 3.5 was used
both on the local machine and on the build host. All four cases pass:

1. a full handshake, then a line sent and the reversed line received, then close_notify;
2. the same with the server's bytes passed on 7 at a time, so records and messages arrive split;
3. the record that carries the server's Finished corrupted: the client sends bad_record_mac (20)
   and never reports a connection;
4. the server's application data record corrupted: the client sends bad_record_mac.

Usage: `tools/rbuild fetch //tls/demo:demo DEMO; system/tls/demo/interop.sh DEMO WORKDIR [PORT]`.

## Not established

- **Authentication.** Certificates and signatures are not checked here (see the top of this file).
  What is proved is only that the client records exactly what it gave the verifier and what the
  verifier accepted (`auth_ok`, `facts`); `//trust` supplies the checks.
- **The transcript is what was really exchanged.** The invariant ties the keys and the Finished check
  to the stored `transcript`. The code appends each handshake message to it as it is accepted, but no
  clause states that the stored transcript is the concatenation of the ClientHello sent and the
  messages received. The invariant also does not link `shared` to `x25519(private, server share)`.
  The code computes it that way, and the interop and RFC 8448 tests exercise it.
- **The interop negative tests here corrupt records**, so the AEAD rejects them. A Finished that
  decrypts but has the wrong verify_data is tested in `//trust`'s interop (case 9, records
  re-encrypted with s_server's key log): the client sends decrypt_error.
- **Constant time.** Nothing is constant-time, including the Finished comparison and X25519 (see `//crypto`).
- **Not implemented:** HelloRetryRequest (it is refused), PSK and resumption (tickets are ignored),
  0-RTT, KeyUpdate (it ends the connection), client certificates, other cipher suites and groups, and
  record padding on send. Handshake messages over 64 KiB are refused.
- The all-zero X25519 shared secret is refused at runtime. This is a check, not a proved clause.
