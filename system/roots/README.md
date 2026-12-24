# roots: the browser's trust anchors

The root certificates the browser (`system/browse/web`) trusts for `https:`, as DER: the roots of
Debian's `ca-certificates` bundle that `trust` can use. Pure data and two functions; no I/O.

```rust
pub fn count() -> usize            // ensures result ≡ types.data-COUNT (99)
pub fn anchors() -> Vec<Vec<u8>>   // a copy of every root, in the bundle's order
pub mod data { pub const COUNT: usize; pub const ROOTS: [&[u8]; COUNT]; }
```

```
tools/rbuild build //roots/...     # the crate and its tests
tools/rbuild test //roots:all      # 2 tests: every root kept parses; every root dropped as unparsable does not
python3 -I system/roots/gen/roots.py /etc/ssl/certs/ca-certificates.crt 20261223000000   # regenerate
```

## Where the roots come from

`src/data.rt` is written by `gen/roots.py` from `/etc/ssl/certs/ca-certificates.crt` and committed:
Rattle has no `include_bytes!` and `rattle_library` takes only the files under `src/`, so the set
cannot be made by the Bazel build itself. It was generated from Debian `ca-certificates`
20250419+deb13u1 (148 certificates; sha256 of the bundle
`8e7bf57af7847b1665190185c5106d6b7d862a141aeff597ba5e5e6d6107f938`, the same file on the dev
machine and on the build host `agni-dev`), at the time 20261223000000. The 99 roots are 123,686
bytes of DER; the 500 KB source file costs nothing noticeable in the build.

## Which roots are kept, and which are dropped

A root is kept if all of these hold; the generator prints every root dropped and why
(`gen/roots.py`, function `check`):

1. **x509's `parse_certificate` accepts it.** `trust::Trust::new` fails if any anchor does not
   parse, so one bad root would refuse every `https:` site. The generator reads the DER with the
   rules of `system/x509/README.md`; the unit tests then check the result with the real parser
   (`kept_roots_parse`: each of the 99 parses and can be an anchor; `dropped_roots_are_refused`:
   each of the 11 dropped for this reason does not parse). Dropped (11):
   - serial number 0, which x509 refuses as not positive (8): Go Daddy Class 2 Certification
     Authority, Go Daddy Root Certificate Authority - G2, Hellenic Academic and Research
     Institutions ECC RootCA 2015, Hellenic Academic and Research Institutions RootCA 2015,
     Security Communication RootCA2, Starfield Class 2 Certification Authority, Starfield Root
     Certificate Authority - G2, Starfield Services Root Certificate Authority - G2 (sites under
     these roots, GoDaddy's and Starfield's, can't be authenticated);
   - a GeneralizedTime before 2050, which x509 refuses (RFC 5280 requires UTCTime then): Certum
     Trusted Network CA 2;
   - a keyUsage BIT STRING that is not in DER form (trailing zero bits): Trustwave Global ECC
     P256 Certification Authority, Trustwave Global ECC P384 Certification Authority.

   (No v1 root is left in this bundle: all 148 are v3.)
2. **Its key is RSA or EC on P-256.** `trust` checks signatures by RSA keys (PKCS#1 v1.5 and PSS
   with SHA-256) and by P-256 keys (ECDSA with SHA-256) only, so a root with any other key can
   never complete a chain. Dropped (36), all EC P-384: AC RAIZ FNMT-RCM SERVIDORES SEGUROS,
   AffirmTrust Premium ECC, Amazon Root CA 4, Atos TrustedRoot Root CA ECC TLS 2021, BJCA Global
   Root CA2, Certainly Root E1, Certum EC-384 CA, CommScope Public Trust ECC Root-01 and -02,
   COMODO ECC Certification Authority, DigiCert Assured ID Root G3, DigiCert Global Root G3,
   DigiCert TLS ECC P384 Root G5, D-TRUST BR Root CA 1 2020, D-TRUST EV Root CA 1 2020, emSign ECC
   Root CA - C3, Entrust Root Certification Authority - EC1, FIRMAPROFESIONAL CA ROOT-A WEB,
   GlobalSign ECC Root CA - R5, GlobalSign Root E46, GTS Root R3, GTS Root R4, HARICA TLS ECC Root
   CA 2021, ISRG Root X2, Microsoft ECC Root Certificate Authority 2017, OISTE WISeKey Global Root
   GC CA, Sectigo Public Server Authentication Root E46, SecureSign Root CA15, Security
   Communication ECC RootCA1, SSL.com EV Root Certification Authority ECC, SSL.com Root
   Certification Authority ECC, SSL.com TLS ECC Root CA 2022, Telekom Security TLS ECC Root 2020,
   TrustAsia Global Root CA G4, USERTrust ECC Certification Authority, vTrus ECC Root CA.
3. **It can be an anchor as `x509::check_chain` requires** (a CA; keyCertSign if keyUsage is
   present; no unknown critical extension) **and is within its validity at the generation
   time.** Dropped (2), both expired: Baltimore CyberTrust Root (until 2025-05-12), Entrust Root
   Certification Authority (until 2026-11-27).

Kept: 99, 96 RSA (63 of 4096 bits, 33 of 2048) and 3 P-256 (Amazon Root CA 3, e-Szigno Root CA
2017, GlobalSign ECC Root CA - R4).

A kept root does not mean its sites load: a chain that uses SHA-384 or SHA-512 anywhere, or an
intermediate with a P-384 key, still fails in `trust` (see the browser's README for real sites).

## What is proved, tested, not established

- Proved: totality (the crate is `#![total]`), `count`'s value.
- Tested: the two unit tests above.
- Not established: that the generator's reading of x509's rules equals the parser for roots it
  keeps is checked by the test (every kept root parses); for roots it drops by rule 1, the test
  checks the parser refuses them too. Rules 2 and 3 are the generator's own and are checked by
  reading it. The bundle itself is trusted as Debian ships it; nothing here checks it.
