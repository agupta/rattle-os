# roots: the browser's trust anchors

The root certificates the browser (`system/browse/web`) trusts for `https:`, as DER: the roots of
Debian's `ca-certificates` bundle that `trust` can use. Pure data and two functions; no I/O.

```rust
pub fn count() -> usize            // ensures result ≡ types.data-COUNT (146)
pub fn anchors() -> Vec<Vec<u8>>   // a copy of every root, in the bundle's order
pub mod data { pub const COUNT: usize; pub const ROOTS: [&[u8]; COUNT]; }
```

```
tools/rbuild build //roots/...     # the crate and its tests
tools/rbuild test //roots:all      # 3 tests: every root kept parses as an anchor; every root dropped as unparsable does not;
                                   # the anchors-only roots are refused by parse_certificate, every other kept root accepted
python3 -I system/roots/gen/roots.py /etc/ssl/certs/ca-certificates.crt 20261223000000   # regenerate
```

## Where the roots come from

`src/data.rt` is written by `gen/roots.py` from `/etc/ssl/certs/ca-certificates.crt` and committed:
Rattle has no `include_bytes!` and `rattle_library` takes only the files under `src/`, so the set
cannot be made by the Bazel build itself. It was generated from Debian `ca-certificates`
20250419+deb13u1 (148 certificates; sha256 of the bundle
`8e7bf57af7847b1665190185c5106d6b7d862a141aeff597ba5e5e6d6107f938`, the same file on the dev
machine and on the build host `agni-dev`), at the time 20261223000000. The 146 roots are 155,855
bytes of DER; the 500 KB source file costs nothing noticeable in the build.

## Which roots are kept, and which are dropped

A root is kept if all of these hold; the generator prints every root dropped and why
(`gen/roots.py`, function `check`):

1. **x509's `parse_anchor` accepts it** (as `trust::Trust::new` reads anchors since wave 7).
   `Trust::new` fails if any anchor does not parse, so one bad root would refuse every `https:`
   site. The generator reads the DER with the rules of `system/x509/README.md`; the unit tests
   then check the result with the real parser (`kept_roots_parse`: each of the 146 parses with
   `parse_anchor` and can be an anchor; `dropped_roots_are_refused`: each root dropped for this
   reason does not parse; there are none left). Eleven kept roots are refused by the strict
   `parse_certificate` and need one of `parse_anchor`'s three leniencies; they are listed in
   `src/dropped.rt` as `ANCHOR_ONLY`, and `anchor_only_roots_need_parse_anchor` checks that
   `parse_certificate` refuses exactly these among the kept roots:
   - serial number 0 (7): Go Daddy Class 2 Certification Authority, Go Daddy Root Certificate
     Authority - G2, Hellenic Academic and Research Institutions RootCA 2015, Security
     Communication RootCA2, Starfield Class 2 Certification Authority, Starfield Root Certificate
     Authority - G2, Starfield Services Root Certificate Authority - G2;
   - a GeneralizedTime before 2050: Certum Trusted Network CA 2;
   - serial number 0 with a P-384 key: Hellenic Academic and Research Institutions ECC RootCA 2015;
   - a keyUsage BIT STRING with trailing zero bits: Trustwave Global ECC P256 and P384
     Certification Authority.
   (Before wave 7 these 11 were dropped.) **The browser reads the roots again with `x509::parse_certificate`**
   (`system/browse/web/src/main.rt`, `anchors`, which drops what does not parse), so until that
   call is changed to `x509::parse_anchor` the browser uses 135 of these 146.

   (No v1 root is left in this bundle: all 148 are v3.)
2. **Its key is RSA, EC on P-256 or EC on P-384.** `trust` checks signatures by RSA keys, P-256
   keys and (with `//p384`, ecdsa-with-SHA384 only) P-384 keys. No root of this bundle has another
   key, so none is dropped by this rule now (38 P-384 roots were dropped by it before P-384 was
   wired in).
3. **It can be an anchor as `x509::check_chain` requires** (a CA; keyCertSign if keyUsage is
   present; no unknown critical extension) **and is within its validity at the generation
   time.** Dropped (2), both expired: Baltimore CyberTrust Root (until 2025-05-12), Entrust Root
   Certification Authority (until 2026-11-27).

Kept: 146 of 148 (99 before wave 7): every root of the bundle but the two expired ones.

## What is proved, tested, not established

- Proved: totality (the crate is `#![total]`), `count`'s value.
- Tested: the three unit tests above.
- Not established: that the generator's reading of x509's rules equals the parser for roots it
  keeps is checked by the test (every kept root parses); for roots it drops by rule 1, the test
  checks the parser refuses them too. Rules 2 and 3 are the generator's own and are checked by
  reading it. The bundle itself is trusted as Debian ships it; nothing here checks it.
