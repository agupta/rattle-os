#!/usr/bin/env python3
"""Writes src/anchor_tests.rt: tests of `parse_anchor` (the trust-anchor leniencies) and of the EC
key readers, on roots from Debian's CA bundle that `parse_certificate` refuses for form only, and
on P-256 and P-384 roots. Expected field values come from Python `cryptography` 43.

    python3 -I system/x509/gen/gen_anchors.py [/etc/ssl/certs/ca-certificates.crt] > system/x509/src/anchor_tests.rt
"""
import re, sys, base64
from cryptography import x509
from cryptography.hazmat.primitives import serialization

bundle = sys.argv[1] if len(sys.argv) > 1 else "/etc/ssl/certs/ca-certificates.crt"
pems = re.findall(r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", open(bundle).read(), re.S)
by_cn = {}
for p in pems:
    d = base64.b64decode("".join(p.split()))
    c = x509.load_der_x509_certificate(d)
    cn = c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
    ou = c.subject.get_attributes_for_oid(x509.NameOID.ORGANIZATIONAL_UNIT_NAME)
    name = cn[0].value if cn else ou[0].value
    by_cn[name] = (d, c)

def lit(b): return 'b"' + "".join("\\x%02x" % x for x in b) + '"'
def t(dt): return int(dt.strftime("%Y%m%d%H%M%S"))
def ku(c):
    try:
        k = c.extensions.get_extension_for_class(x509.KeyUsage).value
    except x509.ExtensionNotFound:
        return None
    bits = [k.digital_signature, k.content_commitment, k.key_encipherment, k.data_encipherment, k.key_agreement,
            k.key_cert_sign, k.crl_sign, k.key_agreement and k.encipher_only, k.key_agreement and k.decipher_only]
    return sum(0x8000 >> i for i, b in enumerate(bits) if b)

out = ["//! Written by `gen/gen_anchors.py` (do not edit by hand): `parse_anchor` and the EC key readers",
       "//! on roots of Debian's CA bundle. Expected fields are Python `cryptography`'s.", "",
       "use crate::{ec_p256_key, ec_p384_key, parse_anchor, parse_certificate};", ""]
cases = [("serial_zero", "Go Daddy Class 2 Certification Authority", "serial number 0"),
         ("serial_zero_ecc", "Hellenic Academic and Research Institutions ECC RootCA 2015", "serial number 0"),
         ("generalized_2011", "Certum Trusted Network CA 2", "GeneralizedTime before 2050"),
         ("ku_ber_p256", "Trustwave Global ECC P256 Certification Authority", "a KeyUsage with a trailing zero octet"),
         ("ku_ber_p384", "Trustwave Global ECC P384 Certification Authority", "a KeyUsage with a trailing zero octet")]
for fn, cn, why in cases:
    d, c = by_cn[cn]
    serial = c.serial_number.to_bytes(max(1, (c.serial_number.bit_length() + 8) // 8), "big")
    k = ku(c)
    kus = "None" if k is None else "Some(%d)" % k
    out += ["/// %s (%s): refused by `parse_certificate`, accepted by `parse_anchor`." % (cn, why),
            "#[test]", "#[partial]", "fn anchor_%s() {" % fn,
            "    let d: &[u8] = %s;" % lit(d),
            "    match parse_certificate(d) { Some(_) => assert!(false), None => {} }",
            "    match parse_anchor(d) {",
            "        None => assert!(false),",
            "        Some(c) => {",
            "            assert!(c.serial.as_slice() == %s);" % lit(serial),
            "            assert!(c.not_before == %d && c.not_after == %d);" % (t(c.not_valid_before_utc), t(c.not_valid_after_utc)),
            "            assert!(c.ext.is_ca);",
            "            match (c.ext.key_usage, %s) { (None, None) => {} (Some(a), Some(b)) => assert!(a == b), _ => assert!(false) }" % kus,
            "        }", "    }", "}", ""]
# negative: leniency is only for these forms
d0, _ = by_cn["Go Daddy Class 2 Certification Authority"]
i = d0.find(b"\x02\x01\x00")
neg = d0[:i] + b"\x02\x01\x80" + d0[i + 3:]
dg, cg = by_cn["Certum Trusted Network CA 2"]
j = dg.find(b"\x18\x0f")
bad_month = bytearray(dg); bad_month[j + 2 + 4] = ord("1"); bad_month[j + 2 + 5] = ord("3")
out += ["/// The leniencies are only those: a negative serial and a GeneralizedTime with month 13 are refused.",
        "#[test]", "#[partial]", "fn anchor_still_strict() {",
        "    match parse_anchor(%s) { Some(_) => assert!(false), None => {} }" % lit(neg),
        "    match parse_anchor(%s) { Some(_) => assert!(false), None => {} }" % lit(bytes(bad_month)), "}", ""]
# EC keys
for fn, cn, curve in [("p384", "ISRG Root X2", 384), ("p256", "Amazon Root CA 3", 256)]:
    d, c = by_cn[cn]
    pt = c.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    a, b = ("ec_p384_key", "ec_p256_key") if curve == 384 else ("ec_p256_key", "ec_p384_key")
    out += ["/// %s: a P-%d key." % (cn, curve), "#[test]", "#[partial]", "fn key_%s() {" % fn,
            "    let d: &[u8] = %s;" % lit(d), "    match parse_certificate(d) {", "        None => assert!(false),",
            "        Some(c) => {",
            "            match %s(&c) { Some(k) => assert!(k.as_slice() == %s), None => assert!(false) }" % (a, lit(pt)),
            "            match %s(&c) { Some(_) => assert!(false), None => {} }" % b,
            "            match parse_anchor(d) { Some(c2) => assert!(c2.tbs.as_slice() == c.tbs.as_slice() && c2.serial.as_slice() == c.serial.as_slice()), None => assert!(false) }",
            "        }", "    }", "}", ""]
print("\n".join(out).rstrip())
