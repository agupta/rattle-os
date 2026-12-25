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

### Wave 18 (tlsproof): what the TLS layer guarantees

`docs/STAGE5.md` asks for five steps. Before them, this is what was proved (the sections above):
the record functions equal the RFC 8446 section 5 spec (`seal_record`, `open_record`, `nonce`), the
key-schedule functions equal section 7.1, the parsers and writers equal their specs, and the client
kept two invariants: `ClientOk` (in the phases between ServerHello and the server's Finished the
server handshake traffic secret `s_hs` is `server_hs_secret shared (take hello_len transcript)`;
once `verified`, the stored transcript ends with a server Finished whose verify_data is the 4.4.4
MAC under `s_hs` over the bytes before it) and `AuthOk` (where the Certificate and CertificateVerify
messages the verifier accepted sit in the stored transcript). What was **not** stated:

- anything about the bytes `start`, `step`, `send` and `close` return (`send` only had "returns
  records only if verified"); in particular nothing said application data leaves only encrypted;
- which keys the record directions use (`read`/`write` were unconstrained; only `s_hs` was pinned),
  the client handshake secret, the application secrets, or that `shared` is X25519 of the private
  key and the server's share;
- that the stored `transcript` is the ClientHello sent followed by the messages received;
- that `Established` implies `verified` (only the converse direction was in `ClientOk`).

The brief's wording assumes a connection that "installs keys" and has a "write" operation; here the
client is a pure state machine whose `step`/`send`/`close`/`start` return the bytes to write, and the
write direction is the pair (`protected`, `write: RecordState`). The theorems below are stated
against that structure.

#### Step 1: the record layer (`specs/Wire.antt`, `proofs/Wire.antt`, `proofs/ClientWire.antt`)

What a call writes is described as a **trace** of record-layer actions on the write direction
(`Act`): `seal_act ty c` (one record sealed by `specs.seal_out`/`seal_next`, i.e. RFC 8446 5.2
`AEAD-Encrypt(key, nonce(seq), header, c ‖ ty)` under the current sequence number, which then goes up
by one, and written), `burn ty c` (sealed the same way but not written), `install k` (new keys,
`specs.fresh k`: sequence number 0, protected from then on), `clear b` (bytes in the clear).
`emit p w acts` is the bytes a trace writes, `end_w`/`end_p` the final state, and `Legal p acts`
says that every `clear` comes before keys are installed and every seal after, with a content type
`> 0` and at most 2^14 bytes of content.

| Function | Clause | Meaning |
|---|---|---|
| `start`, `step`, `close` | `wire` | `WireStep self.old.protected self.old.write [] self.new.protected self.new.write out`: there is a legal trace from the write direction before the call to the one after, and the returned bytes are exactly the bytes it emits |
| `send` | `wire` | the same for `opt_bytes result` (nothing when `None`; then the trace is the data's records sealed and dropped) |
| `send` | `sealed` | on `Some r`: keys were installed, `r ≡ emit true self.old.write (data_acts data)` and `self.new.write ≡ end_w self.old.write (data_acts data)`, where `data_acts data` is one `seal_act 23 c` per 2^14-byte fragment `c` of `data`, in order (`chunks`; lemma `concat-chunks`: the fragments put back together are `data`), and that trace is legal |
| `fail`, `on_server_hello`, `on_finished`, `on_message`, `on_handshake_bytes`, `on_record`, `on_content` | `wire` | `WireFrom`: the same relation in a form that composes by application (any trace that led to the state before is extended to one that leads to the state after) |
| `on_alert` | `keep` | the write direction is unchanged |

A third ghost field `wire_ok : specs.WireOk phase verified protected` says: in phase `Start` no
keys are installed, in the phases between ServerHello and the server's Finished they are, and in
`Established` they are and `verified` is true.

So, after keys are installed (`protected`), every byte any call returns is inside a record
`protect keys (record_nonce iv seq) ty content` with `seq` the write direction's current sequence
number, which goes up by one per record (`seal_next`); a record the client drops still uses up its
number; and a sequence number is never used twice under one installed key, because sealing only
ever moves forward (`seal_next`, and `nonce-injective` with `LAST_SEQ` from the record layer), and the
direction changes only by a seal or an `install`. Application data handed to `send` goes on the
wire only as the records of `data_acts data`: `step`, `close` and `start` take no application data,
and no trace contains a `clear` once keys are installed.

What this step does not say: which keys are installed (that is step 3); that two installed keys
differ (the client handshake and application keys come from HKDF with different labels; that they
differ is an assumption on HKDF, not proved); anything about secrecy, which is the AEAD's job.

#### Step 2: the transcript (`specs/Transcript.antt`, `proofs/Transcript.antt`)

The code keeps the transcript as bytes (`transcript`). It hashes it when it checks a
CertificateVerify (`signed_content (sha256 transcript)`, the transcript before that message), and
the key schedule and the Finished check take prefixes of it (`derive`, `verify_data` hash the bytes
they are given, as their specs say). The existing
invariants `ClientOk`/`AuthOk` already say those checks are over the stored bytes; what was missing
is that the stored bytes are the handshake messages sent and received, in order. The brief's "ghost
transcript" is therefore the `transcript` field itself, and the theorems say what it holds:

| Function | Clause | Meaning |
|---|---|---|
| `start` | `hello` | either nothing is written, or the phase becomes `WaitServerHello`, `transcript ≡ sent_hello random private name` (the ClientHello `client_hello random (x25519 private base_point) name`) and the bytes returned are exactly that ClientHello in one plaintext record |
| `take_message` | `whole`, `more` | a message taken is a prefix of the buffer, at least 4 bytes, and the buffer keeps exactly the rest; `More` leaves the buffer alone |
| `on_message`, `on_server_hello`, `on_finished` | `appended` | `Appended`: the transcript after is the transcript before followed by this message, or it is unchanged and the phase is one in which no more messages are added (`live_phase` false: failed or done) |
| same | `frozen`, `hsbuf` | once no more messages are added the transcript stays and so does that; the handshake buffer is not touched |
| `fail` | `closes` | transcript and buffer unchanged, phase not live |
| `on_handshake_bytes` | `consumed` | `Consumed`: the new transcript is the old one followed by a prefix of the buffered bytes, and while the handshake goes on nothing was skipped: `transcript ++ hsbuf` is unchanged |

A fourth ghost field `hs_ok : TranscriptOk ...` gives the structure: in `WaitServerHello` the
transcript is exactly the ClientHello sent; from ServerHello on it starts with that ClientHello,
then a ServerHello (type 2) ending at `hello_len` from which `shared_of private` (the X25519 of the
private key and the server's key share) gives `shared`; from `WaitCertificate` on, an
EncryptedExtensions message (type 8, accepted by the parser) follows at `hello_len`; once a
Certificate was accepted (`auth ≥ 1`) it starts at `cert_at`, right after EncryptedExtensions.
With `AuthOk` (Certificate at `cert_at`, CertificateVerify after it) and `ClientOk` (Finished at
the end), the hash fed to each check is the hash of exactly ClientHello ‖ ServerHello ‖
EncryptedExtensions [‖ Certificate [‖ CertificateVerify]] as sent and received.

What this step does not say: the record-level receive path (`step` splitting records, decrypting
them and appending handshake content to `hsbuf`) has no trace theorem: that the bytes in `hsbuf`
are the decrypted handshake records in the order received is not proved (the `open_record` spec
says each one is the AEAD decryption under the current read sequence number). Nor that the
transcript is minimal in any sense beyond the clauses above.

#### Step 3: the key schedule (`specs/Schedule.antt`, `proofs/Schedule.antt`)

A fifth ghost field `keys_ok : specs.KeysOk phase verified transcript hello_len shared hs c_hs
read write` says which keys each record direction uses, in terms of `specs/Keys.antt` (the 7.1
diagram, `traffic_keys` = 7.3):

- in the phases between ServerHello and the server's Finished (`HsDirs`): `hs ≡ handshake_secret
  shared`, `c_hs ≡ client_hs_secret shared (take hello_len transcript)`, the write direction's
  keys are `traffic_keys (client_hs_secret shared (take hello_len transcript))` and the read
  direction's are `traffic_keys (server_hs_secret shared (take hello_len transcript))`;
- once `verified` (`ApDirs`): the write direction's keys are `traffic_keys (client_ap_secret shared
  transcript)` and the read direction's `traffic_keys (server_ap_secret shared transcript)`.

The prefixes are the RFC's: `take hello_len transcript` is ClientHello...ServerHello (by `hs_ok`'s
`ShIn`, which also says `shared` is X25519 of the private key and the ServerHello's share), and a
verified client's `transcript` is ClientHello...server Finished (by `state_ok`'s
`FinishedChecked`, which says it ends with the server's Finished). The client's own Finished is not
in it, as 7.1 says. Since the only write-direction actions that change keys are the `install k` of
step 1's trace, and `seal_record`/`open_record` keep the keys (new clause `keys` on both), this pins
every `install`: the one in `on_server_hello` installs `traffic_keys` of
client_handshake_traffic_secret, the one in `on_finished` that of client_application_traffic_secret_0.

| Function | Clause | Meaning |
|---|---|---|
| `send` | `app_sealed` | on `Some r`: `specs.AppSealed self.old.shared self.old.transcript self.old.write data r`, i.e. the write direction's keys are `traffic_keys (client_ap_secret shared transcript)` and `r ≡ emit true self.old.write (data_acts data)`: record i of `r` is `protect K (record_nonce K.iv (seq + i)) 23 fragment_i` with K those keys. This is step 1 and step 3 in one statement |
| `seal_record`, `open_record` | `keys` | the keys are unchanged |

Lemmas: `ko-unkeyed`, `ko-sh`, `ko-ext`, `ko-fin`, `ko-close`, `ko-keys` (the last two in the
default ruleset, which is how `fail`, `close`, `on_alert`, `on_record`, `on_content` and `send`
keep the invariant with no hand proof).

What this step assumes and does not say: it is about which keys are *derived*, not about whether
they are secret. That the derived keys are pseudorandom and pairwise distinct (client vs server,
handshake vs application) is the security of HKDF/HMAC-SHA-256 with distinct labels, assumed and
not proved; equally the security of X25519 (the secrecy of `shared`). Nor does it say the 32-byte
arrays `hs`/`c_hs` are erased afterwards (they are not). The read direction's keys are pinned, but
which records were opened under them is not traced (see "the receive direction" below).

#### Step 4: Established means authenticated, over which transcript (`specs/Schedule.antt` `EstablishedOk`)

`specs.EstablishedOk c` lists what a connected client has done, with `t` its transcript, `ch` =
`sent_hello random private name` (the ClientHello it sent), `h` = `hello_len`:

| bytes of `t` | are | from |
|---|---|---|
| `0 .. length ch` | `ch` | `ShIn` |
| `length ch .. h` | a ServerHello (type 2) whose key share gives `shared` = X25519(private, share) | `ShIn` |
| `h .. cert_at` | an EncryptedExtensions (type 8) the parser accepts | `EeIn` |
| `cert_at .. cv_at` | a Certificate (type 11) whose body parses to `chain`, the chain the verifier accepted for `name` | `CertIn` (in `HandshakeOk`) |
| `cv_at .. cv_end` | a CertificateVerify (type 15) parsing to `(cv_scheme, cv_sig)`; `cv_content` = `signed_content (sha256 (take cv_at t))` | `CvIn` |
| `cv_end = fin_start ..` end | `[20, 0, 0, 32] ++ verify_data s_hs (take fin_start t)`, `s_hs = server_hs_secret shared (take h t)` | `FinishedChecked` |

and both directions are keyed with the application traffic keys of `shared` and the whole `t`
(`ApDirs`). So "the transcript" of every check is exactly: CertificateVerify over ClientHello ‖
ServerHello ‖ EncryptedExtensions ‖ Certificate; server Finished over that ‖ CertificateVerify;
application secrets over that ‖ Finished.

| Function | Clause | Meaning |
|---|---|---|
| `is_connected` | `value` | `result ≡ est_phase self.phase` |
| `is_connected` | `established` | `result ≡ true → specs.EstablishedOk self`: **a client in phase Established is `EstablishedOk`** |
| `handshake_ok` | `connected` | `result ≡ true → specs.EstablishedOk self` (verified, so also after a close) |
| `step` | `established` | `(est_phase self.new.phase ≡ true → self.new.verified ≡ true) × (self.new.verified ≡ true → specs.EstablishedOk self.new)` |

Lemmas (`proofs/Client.antt`): `established-ok` (the five invariants and `verified` give
`EstablishedOk`; it holds of every `Client` value, since a struct invariant is part of the type),
`established-is-ok`, `est-ok-pair`.

**The join with the verifier lives in `//trust`**, because `trust`'s `Trust` is the verifier whose
ghost members say what was checked, and one crate's `proofs/` cannot be used from another. There,
`specs.Secure anchors now c = Authenticated anchors now c × EstablishedOk c`, where `Authenticated`
(wave 9) adds `ChainOk anchors now c.name c.chain` (the x509 path accepted for the name asked,
under the anchors at time `now`) and `SignedBy c.chain c.cv_scheme c.cv_content c.cv_sig` (the
signature verified under the leaf's key, by that key's algorithm, over `cv_content`). New clauses:
`Connection::is_connected` (new function; `value`, and `established`: `result ≡ true →
specs.Secure …`), `Connection::authenticated` `secure`, `Connection::step` `secure`
(`self.new.client.verified ≡ true → specs.Secure …`). The name is the host given to
`Connection::new` (`made`), kept by `step` (`name`).

What step 4 assumes and does not say: what the verifier's checks mean is `trust`'s and `x509`'s
business (their READMEs: no revocation, the anchors given are trusted, the time given is right,
RSA/ECDSA verification proved against their specs only). It says nothing about the server holding
the leaf's private key, which is the unforgeability of the signature scheme, assumed.

#### Wave 28 (tlsrecv): the receive direction (`specs/Read.antt`, `proofs/Read.antt`, `proofs/ClientRead.antt`)

A ghost **read trace** (`RAct`, one action per record `step` took from the input, plus the
actions that take none): `plain rec` (handled in the clear), `opened rec` (opened under the read
keys), `bad rec` (did not open, or its content was refused: the connection ends), `refused rec`
(refused without being opened: the connection ends), `dropped rec` (a change_cipher_spec record
during the handshake), `rekey k` (the read direction keyed with `k`, sequence number 0), `halt`
(the connection ended without a record). The trace starts from the read state `fresh k0` that
`new` makes, in epoch 0 (clear), live.

`RLegal e l r acts` says which traces can happen: only while live (`l`); plain records only in
epoch 0, of type 21 or 22 and at least 5 bytes; opened and bad records only from epoch 1 (after
ServerHello); an opened record's content type is 21 or 22, or 23 only in epoch 2 (after the
server's Finished was checked); change_cipher_spec only before epoch 2; rekeys only before epoch
2 (epoch 1: server handshake keys, epoch 2: server application keys). After an alert (plain, or
opened of type 21), a refused or a bad record, or a halt, the trace is no longer live and no
record follows. Each `opened`/`bad` record moves the read state by `open_next` (`specs/Record.antt`),
so record i of an epoch was opened under `record_nonce iv i` of the current keys.

**The statement** (`Received c B D`, clauses `recv` on `new`, `start`, `step`, `send`, `close`):
there are `k0` and a trace `acts` with

- `RLegal 0 true (fresh k0) acts`, and the client's epoch (from `protected`/`verified`), whether it
  is live (not Closed) and its read state `c.read` are where the trace ends;
- **records**: `B`, all the bytes `step` was ever given, is `recs acts ++ c.inbuf`: the records of
  the trace, in order, then the unread rest;
- **handshake stream** (`HsRead`): with `ch` the ClientHello sent and `s = hs_stream acts` the
  concatenation of the contents of the handshake-type records (plain, or opened with inner type
  22), the transcript is a prefix of `ch ++ s`, and during the handshake `transcript ++ hsbuf` is
  exactly `ch ++ s` (before `start` all three are empty). The transcript is cut at message
  boundaries by step 2's `consumed`; with step 4's `EstablishedOk`, the whole transcript, the
  server's Finished at `fin_start` included, is a prefix of `ch ++ s`: the Finished that was
  checked arrived in that stream;
- **application data**: `D`, everything handed up as `Data` (trust's `received`), is exactly
  `app_stream acts`, the concatenation of the contents of the records opened with inner type 23,
  in order. Such a record is opened only in epoch 2, so never before the server's Finished was
  checked; nothing comes from a record that failed to open (`bad` contributes nothing and ends the
  trace), from a refused record, or from anything after an alert (close_notify or fatal) or after
  the client ended the connection;
- **keys** (`AppUnder`): every application-data record of the trace was opened under the current
  read keys `c.read.keys`, which once `verified` are `traffic_keys (server_ap_secret shared
  transcript)` (`EstablishedOk`'s `ApDirs`, clause `established` on `step`);
- **sequence numbers** (`Counted`): every opened or bad record was opened at the read sequence
  number that counts the records opened before it under the same keys (0 after each rekey): none
  skipped, none repeated.

`step`'s `recv`: from `Received self.old b d`, `Received self.new (b ++ input) (d ++ app_data
events)`. `new` gives `Received result [] []`; `start`, `send` and `close` keep it. `trust` lifts it:
`Connection`'s `new` gives `Received result.client [] result.received`, and `step` (and `start`,
`send`, `close`) keep `Received c.client b c.received` with `b` grown by the input; so a
`Connection`'s `received`, which fetch decodes, is the application-data stream of the records the
server sent, opened under the server's application traffic keys.

The proof goes through per-function clauses: `take_record` `whole` (a whole record is a prefix of
the buffer), `on_record` `recv` (one record handled: a `Hist` with the record pending becomes one
without), `on_content` `content` (`ContentStep`: the content used, or the connection stopped),
`fail`/`on_alert` `stops` (`Stopped`), the handshake helpers `reads` (`HsQuiet`: no record taken,
only rekeys and a halt) and `step`'s loop invariant. `AppUnder` and `Counted` follow from
`RLegal` alone (`legal-under`, `legal-counted`).

**What "opened under keys K" implies and what not.** It means `open_record` computed
`open_out`: the AEAD (ChaCha20-Poly1305, specs/Aead) accepted the tag of the record under K with
nonce `record_nonce K.iv seq`, and the content is the decryption. That the record was therefore
made by the holder of K (the server, given the handshake) is AEAD integrity (INT-CTXT), assumed,
not proved. It does not say the server meant those bytes for this connection beyond what the keys
bind (the transcript), nor anything about record boundaries the server chose.

**Not covered.** KeyUpdate: there is none; a KeyUpdate message ends the connection (it is not
an accepted message after the handshake), so the trace never rekeys in epoch 2. NewSessionTicket
and other post-handshake handshake messages are in `hs_stream` (the second conjunct of `HsRead`
still holds), but they change nothing.

### What a padlock means here

The browser (`system/browse`) draws `secure` in the title bar. The chain of proved statements from
that mark down to the bytes:

1. **browse** shows `secure` exactly when `nav`'s `secure` mark of the page shown is true (browse
   README, "The secure mark").
2. **nav** (`specs/Session.antt` `ShowsResponse`): a page is marked secure only if it came from a
   fetch whose transport is TLS, and then `SecureDone c r` holds for the response `r` shown
   (`HttpsSecure`: an `https:` page is always marked secure).
3. **fetch** (`specs/Secure.antt` `SecureDone`, clause `done` of `Secure::step`): there is a
   `trust::Connection` `c` on which `Authenticated c.trust.anchors c.trust.now c.client` holds,
   with `c.client.name` the URL's host, the anchors and time those given, and the response decoded
   from exactly the application bytes `c` received (`received`); the request was written only
   after authentication (`request`, which rests on `trust`'s `send` `authenticated`).
4. **trust**: `Authenticated` = `tls`'s `HandshakeOk` × `ChainOk` (x509 path accepted for the
   host) × `SignedBy` (CertificateVerify verified under the leaf key). `Secure` (step 4) adds
   `EstablishedOk` for the same client.
5. **tls**, for that client value (which, being a `Client`, satisfies the five invariants;
   `established-ok`, and stated as clauses on `is_connected`, `handshake_ok`, `step` and trust's
   `Secure` clauses): **step 4** the transcript is exactly ClientHello sent ‖ ServerHello ‖
   EncryptedExtensions ‖ Certificate ‖ CertificateVerify ‖ server Finished, the Finished MAC was
   checked over the transcript before it; **step 2** those are the messages sent and received, in
   order (`hello`, `appended`, `consumed`); **step 3** `shared` is X25519(private, server share),
   and both directions are keyed with the 7.1/7.3 application traffic keys of `shared` and that
   transcript; **step 1** every byte written after ServerHello is inside an AEAD record under the
   write direction's current keys and sequence number, which never repeats under one key, and
   application data leaves only as `send`'s records (`app_sealed`: under the keys of
   client_application_traffic_secret_0); **receive** (wave 28, `Received`, lifted to trust's
   `Connection`): the bytes in `received` are exactly the contents of the application-data records
   the server sent, in order, each opened (AEAD tag checked) under the server application traffic
   keys of `shared` and that transcript at the sequence number counting the records before it,
   none from a record that failed to open, before the Finished, or after an alert; the Finished
   that was checked arrived in the decrypted handshake stream.

fetch and nav state item 3 with `Authenticated`, not `Secure`: the link from their statement to
items 4–5 for the same client is `established-ok` applied to that client's own invariants (true of
every `Client` value), not a clause restated in fetch or nav (those crates were not changed).

**Assumptions left** (none of these is proved anywhere in the tree):

- **Primitive security.** ChaCha20-Poly1305 is a secure AEAD, HKDF/HMAC-SHA-256 a PRF, SHA-256
  collision-resistant, X25519 a secure key exchange (CDH), RSA-PSS/PKCS#1 v1.5 and ECDSA P-256/P-384
  unforgeable. What is proved is only that the code computes these functions as their specs say.
- **Distinctness of derived keys.** That the client/server, handshake/application traffic keys
  differ (so a nonce is never reused across keys) follows from HKDF with distinct labels only as a
  cryptographic assumption.
- **Not constant time.** Nothing is constant time: X25519, the AEAD tag and Finished comparisons,
  RSA and ECDSA (see `//crypto`, `//rsa`, `//p256`, `//p384`).
- **No revocation** (no OCSP, CRL, or CT), and the anchors given (`system/roots` plus the store's)
  are trusted as they are; the time is the clock's (CLOCK_REALTIME as given to `fetch`).
- **DNS.** The host name is checked against the certificate, but name resolution is not
  authenticated: a wrong address only leads to a failed check, never to a padlock for the wrong
  name, but it can deny service.
- **The unverified nucleus and the randomness.** The nucleus (`nucleus/`) and its drivers are not
  proved; the ClientHello random and the X25519 private key come from `/random` (RDRAND), assumed
  unpredictable; a weak private key breaks secrecy, not authentication.
- **The unproved main-loop glue.** `browse/web`'s main loop (and `fetch/https`'s) reads `/random`
  and the clock, moves bytes between the network stack and the session and draws the screen; it is
  proved total but has no functional theorem that, for instance, the entropy passed is what
  `/random` returned or that the bytes the session returned are the ones transmitted.
- **AEAD integrity.** That a record that opens under the server's keys was sent by the server
  (receive direction) is the AEAD's integrity, assumed; what is proved is that the tag was checked.
- **fetch and nav do not restate the receive direction.** `trust`'s `Connection` carries
  `Received` as clauses; fetch's `received` is the same field, but fetch does not state it.
- **Not implemented**: see "Not established" (no HelloRetryRequest, PSK, 0-RTT, KeyUpdate, client
  certificates).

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
| tlsproof step 1: `send` seals application data with content type 22 | `send` `sealed`/`wire` (hand proof: type 23 expected) |
| step 1: `send` writes the plaintext fragment instead of the record | `send` loop invariant (`SendInv`) |
| step 1: `send` puts the saved write state back after sealing (sequence number reuse) | `send` loop invariant |
| step 1: `close` writes a clear close_notify while protected | `close` `wire` |
| step 1: `fail` writes a clear alert when protected (condition flipped) | `fail` `wire` |
| step 1: `on_finished` writes the client Finished in the clear | `on_finished` `wire` |
| step 2: EncryptedExtensions not appended to the transcript | `on_message` `appended` (and the `hs_ok` invariant) |
| step 2: ServerHello put before the ClientHello in the transcript | `on_server_hello` `appended` |
| step 2: only the body of the Certificate message appended | `on_message` `appended` |
| step 2: ClientHello record sent with version 3,3 in the header | `start` `hello` |
| step 2: `take_message` drops one byte after each message | `take_message` `whole` |
| WaitCertificate: the chain recorded even when `certificates` says no | `on_message` `facts` |
| WaitCertificateVerify: accepted even when `certificate_verify` says no | `on_message` `facts` |
| CertificateVerify content over the message instead of the transcript | `on_message` (the `auth_ok` part of the invariant) |
| after the Certificate, go straight to WaitFinished | `on_message` invariant (`auth_ok`) |
| `cert_at` one past the message start | `on_message` invariant (`auth_ok`) |
| step 3: `on_finished` keys the write direction with the client *handshake* secret (`traffic_keys(&self.c_hs)`) | `on_finished` invariant (`keys_ok`, `ko-fin`'s write-keys argument) |
| step 3: client_application_traffic_secret_0 derived over the transcript without the server Finished | `on_finished` invariant (`keys_ok`) |
| step 3: `on_server_hello` keys the write direction with the *server* handshake secret | `on_server_hello` invariant (`keys_ok`) |
| step 3: the read direction keyed with the client application secret | `on_finished` invariant (`keys_ok`, read part) |
| step 3: client_handshake_traffic_secret derived over the ClientHello only (no ServerHello) | `on_server_hello` invariant (`keys_ok`) |
| step 3: master secret extracted from `shared` instead of the handshake secret | `on_finished` invariant (`keys_ok`, both directions) |
| step 3: `send` re-keys the write direction with the handshake keys before sealing | `send` loop invariant (the write keys part, `loop-at-init`) |
| step 4: server Finished comparison skipped (`if false && …`) | `on_finished` (the hand proof loses `same_bytes`; `state_ok`'s `FinishedChecked` cannot be built) |
| step 4: `on_finished` reaches Established without setting `verified` | `on_finished` invariant (`state_ok`, `auth_ok`, `wire_ok`, `keys_ok`) |
| step 4: `is_connected` also true in WaitFinished | `is_connected` `value` and `established` |
| step 4 (trust): `Connection::is_connected` returns `true` | `Connection::is_connected` `established` |
| tlsrecv: a record that fails to open is reported as `Data` before the alert | `on_record` `recv` (and `progress`) |
| tlsrecv: decrypted handshake bytes also reported as `Data` | `on_content` `content` (and `progress`) |
| tlsrecv: application data reported before `verified` instead of failing | `on_content` `content` |
| tlsrecv: `open_record` called twice (a sequence number skipped) | `on_record` `recv` |
| tlsrecv: close_notify does not close (records read after it) | `on_alert` `stops` |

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
- **The transcript is what was really exchanged.** Steps 2 and 4 and wave 28 state it for what
  was received and decrypted; that the server sent it rests on AEAD integrity (assumed).
- **The interop negative tests here corrupt records**, so the AEAD rejects them. A Finished that
  decrypts but has the wrong verify_data is tested in `//trust`'s interop (case 9, records
  re-encrypted with s_server's key log): the client sends decrypt_error.
- **Constant time.** Nothing is constant-time, including the Finished comparison and X25519 (see `//crypto`).
- **Not implemented:** HelloRetryRequest (it is refused), PSK and resumption (tickets are ignored),
  0-RTT, KeyUpdate (it ends the connection), client certificates, other cipher suites and groups, and
  record padding on send. Handshake messages over 64 KiB are refused.
- The all-zero X25519 shared secret is refused at runtime. This is a check, not a proved clause.
