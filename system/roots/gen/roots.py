#!/usr/bin/env python3
"""Writes src/data.rt (the root set) and src/dropped.rt (test vectors) from a CA bundle.

    python3 -I system/roots/gen/roots.py [/etc/ssl/certs/ca-certificates.crt] [YYYYMMDDHHMMSS]

Every certificate of the bundle (PEM) is kept as a trust anchor unless one of these holds, and
the reason is printed for each one dropped:
- x509's `parse_anchor` would refuse it (checked here by a reading of x509's README; the unit
  tests of this crate check that each kept root parses and each root dropped for this reason
  does not). `parse_anchor` is `parse_certificate` with three leniencies for trust anchors:
  serial number 0, GeneralizedTime before 2050, a KeyUsage with trailing zero bits. The roots
  that need one of them are listed in src/dropped.rt as `ANCHOR_ONLY` (the tests check that
  `parse_certificate` refuses each);
- its key is neither RSA (rsaEncryption) nor EC on P-256 or P-384: `trust` checks signatures
  only by such keys, so a root with another key can never complete a chain;
- it can't be an anchor as `x509::check_chain` requires (an unknown critical extension, not a
  CA, keyUsage without keyCertSign) or is outside its validity at the time given (default: now).

Uses Python's `cryptography` only to read the bundle and name things; the decisions are made on
the DER bytes below.
"""
import sys, datetime

# Whole AlgorithmIdentifier elements of subjectPublicKeyInfo.
RSA = bytes.fromhex("300d06092a864886f70d0101010500")                  # rsaEncryption, NULL
EC_P256 = bytes.fromhex("301306072a8648ce3d020106082a8648ce3d030107")  # id-ecPublicKey, prime256v1
EC_P384 = bytes.fromhex("301006072a8648ce3d020106052b81040022")        # id-ecPublicKey, secp384r1


def tlv(b, at, lim):
    if at + 2 > lim:
        raise ValueError("short")
    tag = b[at]
    if tag & 0x1f == 0x1f:
        raise ValueError("high tag")
    n = b[at + 1]
    p = at + 2
    if n < 0x80:
        ln = n
    elif n == 0x80 or n > 0x83:
        raise ValueError("length form")
    else:
        k = n - 0x80
        if p + k > lim:
            raise ValueError("short")
        ln = int.from_bytes(b[p:p + k], "big")
        if b[p] == 0 or (k == 1 and ln < 128):
            raise ValueError("non-minimal length")
        p += k
    if p + ln > lim:
        raise ValueError("overrun")
    return tag, at, p, ln


def children(b, t):
    _, _, s, ln = t
    out, at = [], s
    while at < s + ln:
        c = tlv(b, at, s + ln)
        out.append(c)
        at = c[2] + c[3]
    return out


def whole(b, t):
    return b[t[1]:t[2] + t[3]]


def body(b, t):
    return b[t[2]:t[2] + t[3]]


def need(cond, why):
    if not cond:
        raise ValueError(why)


def time_ok(b, t, lax=False):
    v = body(b, t).decode("ascii", "replace")
    if t[0] == 0x17:
        need(len(v) == 13 and v.endswith("Z") and v[:12].isdigit(), "UTCTime form")
        yy = int(v[:2])
        full = ("19" if yy >= 50 else "20") + v[:12]
    elif t[0] == 0x18:
        need(len(v) == 15 and v.endswith("Z") and v[:14].isdigit(), "GeneralizedTime form")
        need(lax or int(v[:4]) >= 2050, "GeneralizedTime before 2050")
        full = v[:14]
    else:
        raise ValueError("time tag")
    datetime.datetime.strptime(full, "%Y%m%d%H%M%S")
    return int(full)


def int_ok(c):
    return len(c) > 0 and not (len(c) > 1 and ((c[0] == 0 and c[1] < 0x80) or (c[0] == 0xff and c[1] >= 0x80)))


def alg_ok(b, t):
    need(t[0] == 0x30, "AlgorithmIdentifier")
    cs = children(b, t)
    need(1 <= len(cs) <= 2 and cs[0][0] == 0x06, "AlgorithmIdentifier fields")


def check(der, now, lax=True):
    """Returns (kind, reason): kind is None if kept, else 'parse', 'key' or 'anchor'. `lax`:
    read as x509's `parse_anchor` (else as `parse_certificate`)."""
    b = der
    try:
        top = tlv(b, 0, len(b))
        need(top[0] == 0x30 and top[2] + top[3] == len(b), "trailing bytes")
        tbs, alg, sig = children(b, top)
        need(tbs[0] == 0x30, "tbs")
        alg_ok(b, alg)
        need(sig[0] == 0x03 and sig[3] >= 1 and b[sig[2]] == 0, "signature bits")
        f = children(b, tbs)
        need(f[0][0] == 0xa0, "not v3 (no version)")
        v = children(b, f[0])
        need(len(v) == 1 and v[0][0] == 0x02 and body(b, v[0]) == b"\x02", "not v3")
        serial = f[1]
        need(serial[0] == 0x02, "serial")
        sc = body(b, serial)
        need(int_ok(sc) and sc[0] < 0x80 and (lax or sc != b"\x00"), "serial not positive and minimal")
        need(len(sc) <= 20, "serial over 20 octets")
        alg_ok(b, f[2])
        need(whole(b, f[2]) == whole(b, alg), "inner and outer algorithms differ")
        need(f[3][0] == 0x30, "issuer")
        val = children(b, f[4])
        need(len(val) == 2, "validity")
        nb, na = time_ok(b, val[0], lax), time_ok(b, val[1], lax)
        need(f[5][0] == 0x30, "subject")
        spki = children(b, f[6])
        need(len(spki) == 2 and spki[1][0] == 0x03 and b[spki[1][2]] == 0, "key bits")
        alg_ok(b, spki[0])
        rest = f[7:]
        need(len(rest) <= 1 and all(r[0] == 0xa3 for r in rest), "unique IDs or extra fields")
        is_ca, ku, unknown_critical = False, None, False
        if rest:
            exts = children(b, rest[0])
            need(len(exts) == 1 and exts[0][0] == 0x30, "extensions wrapper")
            el = children(b, exts[0])
            need(len(el) > 0, "empty extensions")
            seen = set()
            for e in el:
                ec = children(b, e)
                need(ec[0][0] == 0x06, "extension id")
                oid = body(b, ec[0])
                crit = False
                i = 1
                if ec[i][0] == 0x01:
                    need(body(b, ec[i]) == b"\xff", "critical not TRUE")
                    crit, i = True, i + 1
                need(ec[i][0] == 0x04 and i + 1 == len(ec), "extension value")
                val = body(b, ec[i])
                if oid in (b"\x55\x1d\x13", b"\x55\x1d\x0f", b"\x55\x1d\x11"):
                    need(oid not in seen, "duplicate extension")
                    seen.add(oid)
                if oid == b"\x55\x1d\x13":  # basicConstraints
                    s = tlv(val, 0, len(val))
                    need(s[0] == 0x30 and s[2] + s[3] == len(val), "basicConstraints")
                    bc = children(val, s)
                    j = 0
                    if j < len(bc) and bc[j][0] == 0x01:
                        need(body(val, bc[j]) == b"\xff", "cA not TRUE")
                        is_ca, j = True, j + 1
                    if j < len(bc):
                        need(bc[j][0] == 0x02 and is_ca, "pathLen without cA")
                        p = body(val, bc[j])
                        need(int_ok(p) and p[0] < 0x80 and len(p) == 1, "pathLen")
                        j += 1
                    need(j == len(bc), "basicConstraints fields")
                elif oid == b"\x55\x1d\x0f":  # keyUsage
                    s = tlv(val, 0, len(val))
                    need(s[0] == 0x03 and s[2] + s[3] == len(val) and s[3] >= 2, "keyUsage")
                    c = body(val, s)
                    need(len(c) <= 3, "keyUsage length")
                    unused, last = c[0], c[-1]
                    if lax:
                        need(unused < 8 and last % (1 << unused) == 0, "keyUsage unused bits")
                    else:
                        need(unused < 8 and last != 0 and (last >> unused) & 1 == 1, "keyUsage not DER")
                        need(len(c) == 2 or (unused == 7 and last == 0x80), "keyUsage not DER")
                    ku = (c[1] << 8) | (c[2] if len(c) > 2 else 0)
                elif oid == b"\x55\x1d\x11":  # subjectAltName
                    s = tlv(val, 0, len(val))
                    need(s[0] == 0x30 and s[2] + s[3] == len(val) and s[3] > 0, "subjectAltName")
                    for g in children(val, s):
                        need(g[0] in (0xa0, 0x81, 0x82, 0xa3, 0xa4, 0xa5, 0x86, 0x87, 0x88), "GeneralName tag")
                        need(g[0] != 0x82 or g[3] > 0, "empty dNSName")
                elif crit:
                    unknown_critical = True
        key_alg = whole(b, spki[0])
    except (ValueError, IndexError) as e:
        return "parse", str(e)
    if key_alg not in (RSA, EC_P256, EC_P384):
        return "key", "key is not RSA, EC P-256 or EC P-384"
    if unknown_critical:
        return "anchor", "unknown critical extension"
    if not is_ca:
        return "anchor", "not a CA"
    if ku is not None and not ku & 0x0400:
        return "anchor", "keyUsage without keyCertSign"
    if not nb <= now <= na:
        return "anchor", "outside its validity at %d (%d to %d)" % (now, nb, na)
    return None, ""


def rust_bytes(b):
    return 'b"' + "".join("\\x%02x" % c for c in b) + '"'


def main():
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    path = sys.argv[1] if len(sys.argv) > 1 else "/etc/ssl/certs/ca-certificates.crt"
    now = int(sys.argv[2]) if len(sys.argv) > 2 else int(datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S"))
    certs = x509.load_pem_x509_certificates(open(path, "rb").read())
    kept, dropped, anchor_only = [], [], []
    for c in certs:
        der = c.public_bytes(Encoding.DER)
        kind, why = check(der, now)
        name = c.subject.rfc4514_string()
        if kind is None:
            kept.append((name, der))
            k2, why2 = check(der, now, lax=False)
            if k2 == "parse":
                anchor_only.append((name, der, why2))
                print("kept, as an anchor only: %s: %s" % (name, why2))
        else:
            dropped.append((kind, name, der, why))
            print("dropped (%s): %s: %s" % (kind, name, why))
    print("kept %d of %d (%d bytes), %d of them anchors only" % (len(kept), len(certs), sum(len(d) for _, d in kept), len(anchor_only)))
    here = __file__.rsplit("/", 2)[0]
    with open(here + "/src/data.rt", "w") as out:
        out.write("//! Generated by gen/roots.py from %s at %d: %d of %d certificates kept.\n"
                  "//! Do not edit; run the generator again.\n\n" % (path, now, len(kept), len(certs)))
        out.write("pub const COUNT: usize = %d;\n\n" % len(kept))
        out.write("pub const ROOTS: [&[u8]; %d] = [\n" % len(kept))
        for name, der in kept:
            out.write("    // %s\n    %s,\n" % (name.replace("\n", " "), rust_bytes(der)))
        out.write("];\n")
    with open(here + "/src/dropped.rt", "w") as out:
        out.write("//! Generated by gen/roots.py: the certificates of the bundle that were dropped because\n"
                  "//! x509's `parse_anchor` refuses them, and the roots kept that x509's strict\n"
                  "//! `parse_certificate` refuses (the unit tests check both).\n\n")
        ps = [d for d in dropped if d[0] == "parse"]
        out.write("pub const REFUSED: [&[u8]; %d] = [\n" % len(ps))
        for _, name, der, why in ps:
            out.write("    // %s: %s\n    %s,\n" % (name, why, rust_bytes(der)))
        out.write("];\n\n")
        out.write("pub const ANCHOR_ONLY: [&[u8]; %d] = [\n" % len(anchor_only))
        for name, der, why in anchor_only:
            out.write("    // %s: %s\n    %s,\n" % (name, why, rust_bytes(der)))
        out.write("];\n")


if __name__ == "__main__":
    main()
