# x509: DER and certificates

A pure crate for the TLS client: a strict DER reader (X.690), a certificate parser (RFC 5280
section 4.1), host name matching (RFC 6125 section 6.4) and certificate chain checking. It does no
I/O, reads no clock (the time is an argument) and does no cryptography: signatures are checked
through a hook that the caller supplies. The crate is `#![total]`: every function ends on every
input and cannot panic. No `unsafe`, axioms or unproved items.

`tools/rbuild build //x509/...` proves everything. `tools/rbuild test //x509:all` runs 16 tests.

## API

```rattle
pub struct Tlv { pub tag: u8, pub at: usize, pub start: usize, pub len: usize }
pub struct RsaKey { pub modulus: Vec<u8>, pub exponent: Vec<u8> }
pub struct Extensions { pub seen_bc: bool, pub seen_ku: bool, pub seen_san: bool, pub is_ca: bool,
                        pub path_len: Option<u8>, pub key_usage: Option<u16>,
                        pub dns_names: Vec<Vec<u8>>, pub unknown_critical: bool }
pub struct Certificate { pub tbs: Vec<u8>, pub serial: Vec<u8>, pub sig_alg: Vec<u8>,
                         pub issuer: Vec<u8>, pub subject: Vec<u8>, pub not_before: u64,
                         pub not_after: u64, pub key_alg: Vec<u8>, pub key: Vec<u8>,
                         pub rsa: Option<RsaKey>, pub signature: Vec<u8>, pub ext: Extensions }
pub enum Reason { Empty, HostMismatch, UnknownCritical, Expired, NameMismatch, NotCa,
                  PathLength, BadSignature, NoAnchor }

pub fn parse_certificate(b: &[u8]) -> Option<Certificate>   // every rule, strictly
pub fn parse_anchor(b: &[u8]) -> Option<Certificate>        // trust anchors: three leniencies (below)
pub fn ec_p256_key(c: &Certificate) -> Option<Vec<u8>>      // point octets if key_alg is exactly P-256
pub fn ec_p384_key(c: &Certificate) -> Option<Vec<u8>>      // point octets if key_alg is exactly P-384
pub fn match_hostname(pattern: &[u8], host: &[u8]) -> bool
pub trait SignatureCheck {
    ghost verifies: { Self → types.Certificate → List ℕ → List ℕ → List ℕ → Bool };
    fn verify(&self, signer: &Certificate, signed: &[u8], alg: &[u8], sig: &[u8]) -> bool;
}
pub fn check_chain<V: SignatureCheck>(chain: &[Certificate], anchors: &[Certificate],
                                      host: &[u8], now: u64, v: &V) -> Result<(), Reason>
pub fn check_path<V: SignatureCheck>(chain: &[Certificate], anchors: &[Certificate],
                                     host: &[u8], now: u64, v: &V) -> Option<usize>   // path building

// the DER reader, module der: elements located by offsets into the buffer
pub fn der::tlv(b: &[u8], at: usize, lim: usize) -> Option<Tlv>
pub fn der::expect(b: &[u8], at: usize, lim: usize, tag: u8) -> Option<Tlv>
pub fn der::contents(b: &[u8], t: Tlv) -> &[u8]      // and der::whole, der::bits, der::magnitude
pub fn der::is_true / int_ok / positive / oid_ok / octets_ok(b: &[u8], t: Tlv) -> bool
pub fn der::time(b: &[u8], t: Tlv) -> Option<u64>
pub fn der::time_lax(b: &[u8], t: Tlv) -> Option<u64>   // GeneralizedTime for any year (anchors)
```

- Times (`not_before`, `not_after`, `now`) are the number YYYYMMDDHHMMSS in UTC, for example
  20261223202245; this orders as time does.
- `tbs` is the whole tbsCertificate element, the bytes the signature covers. `sig_alg`, `issuer`,
  `subject` and `key_alg` are whole DER elements (tag, length and contents), compared as bytes.
  `serial` is the INTEGER's contents; `key` and `signature` the BIT STRING octets after the
  unused-bits octet. `rsa` is set when `key_alg` is rsaEncryption with NULL parameters; the
  modulus and exponent are big-endian without DER's leading zero octet.
- `key_usage` is the first two octets of the KeyUsage named bits, first octet high: named bit n
  is `0x8000 >> n`, so keyCertSign is 0x0400.
- `chain` is leaf first; each certificate is issued by the next, the last by one of `anchors`
  (trust anchors given as parsed certificates). `SignatureCheck::verify(signer, signed, alg, sig)`
  says whether `sig` is a valid signature by `signer`'s key over `signed` with the algorithm
  `alg` (the whole AlgorithmIdentifier). The RSA crate is expected to implement it.

## What is proved

Clause names are those in `src/`; specs are in `specs/`, lemmas in `lemmas/` (importable as
`Rattle.x509.specs.Lemmas.*`).

**DER reader** (`src/der.rt`, `specs/Der.antt`, `lemmas/Der.antt`).
- `tlv`, clause `value`: `result ≡ specs.tlv b.now at lim`. The spec reads the identifier octet
  (low-tag-number form only), then the length (`specs.length_at`): short form, or long form with
  1-3 octets in the fewest octets (a 1-octet long form needs a value of at least 128; longer forms
  a first octet other than 0); the indefinite form 0x80, 0xFF and 4 or more length octets give
  `None`; the contents must end by `lim`.
- `tlv` and `expect`, clause `inside`: `result ≡ Some t → specs.Inside at lim t`, that is
  `at ≤ t.at < t.start` and `t.start + t.len ≤ lim`: every element lies inside its parent.
  `contents`, `whole`, `bits` and `magnitude` return views (`&b[..]`) into the input, proved
  equal to `specs.slice b lo hi = drop lo (take hi b)` for those bounds.
- No over-read: lemmas `length_at-take` and `tlv-take`: `tlv (take lim b) at lim ≡ tlv b at lim`,
  so the result depends on no byte at or past the parent's end. In addition every index and
  slice in the crate is proved in bounds by the build, and the crate is total on any bytes.
- `is_true` (BOOLEAN TRUE only: one octet 0xFF), `int_ok` (minimal INTEGER, X.690 8.3.2),
  `positive`, `oid_ok` (OBJECT IDENTIFIER subidentifiers end properly and none starts with 0x80,
  8.19.2), `octets_ok` (BIT STRING with 0 unused bits), `time`: each `result ≡ specs.X …`.
  `time` accepts UTCTime as exactly `YYMMDDHHMMSSZ` (YY ≥ 50 is 19YY) and GeneralizedTime as
  exactly `YYYYMMDDHHMMSSZ` for years from 2050; the date must exist (Gregorian leap years), hours
  0-23, minutes and seconds 0-59.

**Certificates** (`src/cert.rt`, `specs/Cert.antt`). `parse_certificate` ensures
`result ≡ specs.parse_certificate b.now`. The spec has one function per ASN.1 type, with the ASN.1
of RFC 5280 quoted above it: `parse_certificate` (Certificate), `tbs_fields`, `names_and_key` and
`subject_key` (TBSCertificate, in field order), `alg_id` (AlgorithmIdentifier), `version_ok`,
`validity`, `rsa_key` (RSAPublicKey), `extensions`, `ext_list`, `extension`, `basic`
(BasicConstraints), `key_usage` and `ku_bits` (KeyUsage), `alt_name` and `names`
(GeneralNames). Every helper in the code is proved equal to its namesake.

What the spec requires (all strict choices):
- The Certificate is the whole input (no trailing bytes); every SEQUENCE ends exactly after its
  last field; DER lengths and tags as above.
- Version must be v3 (the `[0]` element present and holding INTEGER 2).
- The serial is a positive, minimal INTEGER of at most 20 octets (4.1.2.2).
- The inner `signature` AlgorithmIdentifier must be the same bytes as the outer
  `signatureAlgorithm` (4.1.1.2). An AlgorithmIdentifier is an OID followed by at most one
  parameters element.
- The signatureValue and subjectPublicKey BIT STRINGs must have 0 unused bits.
- issuerUniqueID and subjectUniqueID are refused (any element other than `[3]` after the key).
- Extensions, if present, are a non-empty SEQUENCE; `critical` may only be encoded as TRUE (DER
  forbids encoding the default FALSE); each of basicConstraints, keyUsage and subjectAltName may
  occur once; an unknown extension marked critical sets `ext.unknown_critical`, which
  `check_chain` refuses (`UnknownCritical`).
- basicConstraints: cA, if encoded, is TRUE; pathLenConstraint without cA is refused; a
  pathLenConstraint above 127 is refused (one octet).
- keyUsage: a named bit list in DER form (trailing zero bits removed, so the last octet's lowest
  set bit sits at the unused count) with at least one bit set.
- subjectAltName: a non-empty GeneralNames; dNSName entries (`[2]`) are kept and must not be
  empty; the other eight choices are skipped by tag; any other tag is refused.
- An rsaEncryption key must decode as RSAPublicKey with two positive INTEGERs and nothing after.

**Trust anchors** (`parse_anchor`, `specs.parse_anchor b = parse_cert true b`; `parse_certificate`
is `parse_cert false b`, the same spec as before by computation). Every spec function on the
path from `parse_cert` to the three rules takes the flag `lax`, and it changes exactly three
things, each in one spec function:
- `serial_ok`: strict is positive and at most 20 octets; lax also accepts zero (still a minimal,
  non-negative INTEGER of at most 20 octets). RFC 5280 4.1.2.2: "Certificate users SHOULD be
  prepared to gracefully handle such certificates."
- `cert_time` (`der::time_lax`): lax accepts GeneralizedTime for any year (strict only from 2050;
  UTCTime and the date checks are the same).
- `ku_bits`: lax accepts a KeyUsage named bit list in BER form, with trailing zero bits (X.690
  11.2.2 is a DER rule): unused count at most 7 and the unused bits zero; the value is the first
  two octets as written; no bit set is not refused. Strict (`ku_bits_der`) is as before.
Only `trust::Trust::new` calls `parse_anchor` (for the anchors it is given); every certificate a
server sends goes through `parse_certificate`, so leaves and intermediates keep every strict
rule. RFC 5280 6.1.1 (d): the anchor's name, key and parameters are inputs to path validation;
they are not themselves validated by it.

**EC keys** (`src/keys.rt`, `specs/Keys.antt`): `ec_p256_key`/`ec_p384_key` equal
`specs.ec_p256_key`/`specs.ec_p384_key`: the key octets when `key_alg` is exactly
id-ecPublicKey with namedCurve prime256v1 or secp384r1 (RFC 5480 2.1.1), else `None`. The point
itself is checked by the verifier (`p256`, `p384`).

**Host names** (`src/host.rt`, `specs/Host.antt`). `match_hostname` ensures
`result ≡ specs.match_hostname pattern.now host.now`. Both are lower-cased (ASCII). The host must
be non-empty and contain no `*`. A pattern without `*` matches the same bytes. A pattern
`*.rest` matches when `rest` contains a dot and no `*`, the host's first label is non-empty, and
what follows the host's first dot equals `rest`: one whole leftmost label, never `*.com`.
Partial-label wildcards (`f*.example.com`) and `*` elsewhere match nothing.

**Chains** (`src/chain.rt`, `specs/Chain.antt`, `lemmas/Chain.antt`). `check_chain`:
- clause `value`: `result ≡ specs.check (V-SignatureCheck.verifies v.now) chain.now anchors.now
  host.now now`: the procedure, including which `Reason` a rejection gives (checked in order: empty
  chain, host, then for each certificate from the leaf: unknown critical extension, validity, then
  the link to the next: names, CA, path length, signature; the last must be issued by an anchor).
- clauses `accepted` and `complete`: `result ≡ Ok tt ↔ specs.Accepted …`, from lemma
  `check-accepts`. `Accepted V chain anchors host now` is written to be read: the chain is
  `c ∷ rest` (never empty: `Accepted V [] … = ⊥`), `HostMatches c host` (some dNSName of the leaf
  matches), and `Linked V anchors now 0 (c ∷ rest)`: each certificate is `Usable` (no unknown
  critical extension) and `InTime` (`not_before ≤ now ≤ not_after`), each is issued by the next
  (`Issues`), and the last is `Anchored`: some anchor at an index of `anchors`, itself usable and
  in time, issues it. `Issues V k c i` is: `i.subject ≡ c.issuer`; `i.ext.is_ca ≡ true`; if `i`
  has keyUsage, keyCertSign is set; if `i` has a pathLenConstraint `p`, `k ≤ p` where `k` is the
  number of certificates between `c` and the leaf (`c` is chain[k]); and
  `V i c.tbs c.sig_alg c.signature ≡ true`.
- `check_path` (path building, wave 9: a chain as servers send it, with their root again or a
  root cross-signed by another root above the certificate an anchor issues). Spec
  `specs.check_path`/`specs.climb`: the leaf must match the host; then from the leaf upward, each
  certificate must pass `cert_check`, and the walk stops with `Some (k + 1)` at the first chain[k]
  that an anchor issues (`anchored`, the same test as `check_chain`'s last step: the anchor's own
  subject, key, usability, validity, CA, keyCertSign, pathLen); otherwise chain[k + 1] must pass
  `link_check` for chain[k] and the walk goes on; the end of the chain or any failed check gives
  `None`. Nothing above the stopping point is read. Clauses: `value` (`result ≡ specs.check_path
  …`); `accepted`: `result ≡ Some m → m ≤ length chain × Accepted V (take m chain) anchors host now`
  (lemma `check_path-to`, from `climb-to`); `shortest`: `m ≤ length chain → Accepted V (take m
  chain) … → result ≡ Some m2` with `m2 ≤ m` (lemma `check_path-from`, from `climb-from`), so it
  misses no accepted prefix and returns the shortest. A certificate in the chain is never taken
  for an anchor: the anchor is the given certificate, and the certificate below the stopping point
  must be signed by the anchor's own key. Step lemmas `climb-err`, `climb-stop`, `climb-link-err`,
  `climb-next`, `climb-last`; loop invariant `chain-path` in `proofs/Invariants.antt`, answers in
  `proofs/Path.antt`. Each signature is checked once (a single walk, not one `check_chain` per
  prefix).
- Implication lemmas, for `Accepted V l A host now` (chain[m] is `get_elem? l m`):
  `accepted-nonempty` (`0 < length l`), `accepted-host`, `accepted-each` (every certificate usable
  and in time), `accepted-issues` and its parts `accepted-names`, `accepted-ca`, `accepted-path`,
  `accepted-signed` (chain[m + 1] issues chain[m]), `accepted-anchor` (the last, chain[m] with
  `suc m ≡ length l`, is `Anchored`), `accepted-needs-anchor` (with no anchors nothing is
  accepted) and `accepted-not-empty`. So an accepted chain can't be empty and can't skip the
  anchor.

## What is only tested

`src/tests.rt`, with data in `src/vectors.rt` (written by the scripts in `gen/`):
- Certificates made on the dev machine with Python's `cryptography` 43: an RSA root (CA,
  pathLen 1), an RSA intermediate (CA, pathLen 0), an RSA leaf with two dNSNames (one a
  wildcard), an ECDSA (P-256) leaf, an expired leaf, a certificate issued by the leaf (not a CA),
  a second intermediate under the first and a leaf under it (path length), a leaf with an
  unknown critical extension, one valid until 2055 (GeneralizedTime) and one signed with ECDSA.
  For all 11, every parsed field (serial, tbs, algorithms, names, times, key, RSA modulus and
  exponent, signature, basicConstraints, keyUsage, dNSNames, unknown critical) equals what
  `openssl x509 -text` and `openssl asn1parse` report.
- 24 malformed variants of the leaf, all refused (trailing byte, truncation, non-minimal and
  indefinite lengths, inner/outer algorithm mismatch, v1, v2, negative / non-minimal / 21-octet
  serial, time without seconds, 30 February, issuerUniqueID, duplicate extension, encoded
  critical FALSE, pathLen without cA, BOOLEAN 0x01, empty extension list, bad keyUsage padding,
  signature with unused bits, empty dNSName, unknown GeneralName tag, empty GeneralNames), and 3
  accepted variants (other GeneralName kinds, an unknown non-critical extension, decipherOnly).
- Chains, with a test hook that accepts exactly the (issuer key, signature) pairs that
  `cryptography` verified: good RSA and ECDSA leaves; validity at both ends and one second
  outside; expired; wrong host; non-CA issuer; path length exceeded; unknown critical extension;
  chain out of order; no anchor; the wrong anchor; no anchors; an empty chain; a hook that
  verifies nothing (`BadSignature`) and one missing the root's signature (`NoAnchor`).
- `paths`: `check_path` with the same hook: the good chain (2), the root sent along (2, where
  `check_chain` refuses it for the root's pathLen), an expired certificate above the stopping
  point (2); the leaf alone, out of order, wrong host, empty, a non-CA issuer, pathLen exceeded,
  an unknown critical extension, an expired leaf, a hook that verifies nothing and one missing
  the root's signature (all `None`).
- DER lengths, primitives and times; host names (19 cases).
- `src/anchor_tests.rt` (written by `gen/gen_anchors.py` from Debian's bundle): five roots refused
  by `parse_certificate` for form only (two with serial 0, Certum Trusted Network CA 2 with
  GeneralizedTime 2011, both Trustwave Global ECC roots with a BER KeyUsage) are accepted by
  `parse_anchor` with serial, validity and keyUsage as `cryptography` reads them; a negative
  serial and a GeneralizedTime with month 13 are still refused; `ec_p384_key`/`ec_p256_key` on
  ISRG Root X2 and Amazon Root CA 3 give the X9.62 point and refuse the other curve.
- Mutation checks (wave 9): `check_path`'s stop test reading chain[k + 1] (`chain-path`, value);
  `climb` checking the link below the stop at pathLen index k + 1 in spec, code and step lemmas
  (`climb-to`, `climb-from`).
- Mutation checks: `serial_ok`'s lax branch accepting negative serials (`cert-serial_ok`);
  `parse_certificate` calling `parse_cert(true, …)` (`cert-parse_certificate`); a wrong
  secp384r1 OID octet (`keys-ec_p384_key`); `time_lax` reading the century from the wrong offset
  (`der-time_lax`).

## What is not established, leniencies and unsupported features

- The specs are checked against X.690, RFC 5280 and RFC 6125 by reading and by the tests above,
  not by proof. The signature hook's correctness is the caller's (and the RSA crate's) concern.
- The fuel in `specs.names` and `specs.ext_list` (the number of bytes) never runs out, since every
  element takes at least two bytes; this is not proved, only argued.
- Leniencies (things accepted that a stricter reader might refuse):
  - Names (issuer, subject) are checked only to be a SEQUENCE; the RDNs inside are not parsed or
    validated, and names are compared byte for byte (no RFC 5280 7.1 normalisation, so a chain
    whose names differ only in string type or case is refused rather than accepted).
  - AlgorithmIdentifier parameters are not checked beyond being one element; OIDs other than the
    rsaEncryption key algorithm are not interpreted. A key whose algorithm is not exactly
    rsaEncryption-with-NULL is accepted with `rsa = None` and its raw bits in `key`.
  - Unknown non-critical extensions are ignored, and their duplicates are not detected (only
    the three understood extensions are checked for duplicates).
  - dNSName contents are not checked to be IA5String or preferred name syntax (only non-empty);
    a malformed one simply matches no valid host.
  - The validity period is not checked for `not_before ≤ not_after`.
  - The leaf's keyUsage and extendedKeyUsage are not checked (no TLS-server purpose check).
- Stricter than RFC 5280 requires:
  - Only v3 certificates; v1/v2 (including old v1 roots) are refused.
  - Element lengths of 16 MiB or more (4+ length octets) and high tag numbers are refused.
  - pathLenConstraint above 127 is refused.
  - Path length counts every certificate between the issuer and the leaf, self-issued ones
    too (RFC 5280 6.1.4 (l) skips self-issued certificates). So a chain that includes the root
    itself is counted against the root's own pathLenConstraint; send chains without the root.
  - Trust anchors are certificates (read by `parse_anchor`, with the three leniencies above), and are themselves required to be usable, within validity,
    CAs with keyCertSign (if keyUsage is present) and within their pathLenConstraint.
  - Wildcards: only a whole leftmost label, at least two labels after it; host names are
    compared literally (a trailing dot is not removed).
- Unsupported: name constraints, certificate policies and policy constraints/mappings (a critical
  one makes the certificate unusable through `unknown_critical`), extended key usage, CRLs and
  OCSP (no revocation checking), authority/subject key identifiers (chains are taken in the
  order sent; `check_path` stops early but does not reorder or search other certificates), IP address and other non-DNS subjectAltNames for matching, the subject
  common name as a host name, internationalised names, and decoding of non-RSA keys (EC keys
  and others are exposed only as `key_alg` and the raw `key` bits). Performance and memory: the
  parser copies each field it returns.
