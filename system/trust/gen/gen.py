# Writes system/trust/src/vectors.rt: certificates, chains and CertificateVerify signatures for
# trust's tests, made with Python's `cryptography` (43) on the dev machine. Every signature that a
# test expects to be accepted is first checked with `cryptography`'s own verifier.
# Usage: python3 -I gen/gen.py > src/vectors.rt
import datetime, hashlib
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, ec, padding

def name(cn): return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Rattle OS Trust Test"), x509.NameAttribute(NameOID.COMMON_NAME, cn)])
T0 = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
T1 = datetime.datetime(2035, 1, 1, tzinfo=datetime.timezone.utc)

def cert(subj, key, iss, iss_key, serial, ca=False, pathlen=None, sans=None, nb=T0, na=T1, h=hashes.SHA256()):
    b = (x509.CertificateBuilder().subject_name(name(subj)).issuer_name(name(iss)).public_key(key.public_key())
         .serial_number(serial).not_valid_before(nb).not_valid_after(na))
    b = b.add_extension(x509.BasicConstraints(ca=ca, path_length=pathlen), critical=True)
    if ca:
        b = b.add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False, data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
    if sans:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName(s) for s in sans]), critical=False)
    return b.sign(iss_key, h)

def check(c, issuer_key):
    # cryptography's verifier: the RSA PKCS#1 v1.5 or ECDSA signature over the tbsCertificate
    if isinstance(issuer_key, rsa.RSAPrivateKey):
        issuer_key.public_key().verify(c.signature, c.tbs_certificate_bytes, padding.PKCS1v15(), c.signature_hash_algorithm)
    else:
        issuer_key.public_key().verify(c.signature, c.tbs_certificate_bytes, ec.ECDSA(c.signature_hash_algorithm))

def der(c): return c.public_bytes(serialization.Encoding.DER)

rk, ik, lk, ok, xk = (rsa.generate_private_key(65537, 2048) for _ in range(5))
ek = ec.generate_private_key(ec.SECP256R1())
root = cert("Trust Root", rk, "Trust Root", rk, 1, ca=True, pathlen=1)
inter = cert("Trust Intermediate", ik, "Trust Root", rk, 2, ca=True, pathlen=0)
leaf = cert("www.trust.test", lk, "Trust Intermediate", ik, 3, sans=["www.trust.test", "*.app.trust.test"])
expired = cert("old.trust.test", lk, "Trust Intermediate", ik, 4, sans=["old.trust.test"],
               nb=datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc), na=datetime.datetime(2021, 1, 1, tzinfo=datetime.timezone.utc))
eleaf = cert("ec.trust.test", ek, "Trust Intermediate", ik, 5, sans=["ec.trust.test"])
sha384 = cert("sha384.trust.test", lk, "Trust Intermediate", ik, 6, sans=["sha384.trust.test"], h=hashes.SHA384())
# another root with the same name as ours, and an intermediate under it: an unknown root
oroot = cert("Trust Root", ok, "Trust Root", ok, 7, ca=True, pathlen=1)
ointer = cert("Trust Intermediate", xk, "Trust Root", ok, 8, ca=True, pathlen=0)
oleaf = cert("www.trust.test", lk, "Trust Intermediate", xk, 9, sans=["www.trust.test"])
# SHA-512 by the intermediate, and an all-SHA-384 chain (intermediate and leaf)
sha512 = cert("sha512.trust.test", lk, "Trust Intermediate", ik, 10, sans=["sha512.trust.test"], h=hashes.SHA512())
inter384 = cert("Trust Intermediate", ik, "Trust Root", rk, 11, ca=True, pathlen=0, h=hashes.SHA384())
for c, k in [(root, rk), (inter, rk), (leaf, ik), (expired, ik), (eleaf, ik), (sha384, ik), (oroot, ok), (ointer, ok), (oleaf, xk),
             (sha512, ik), (inter384, rk)]:
    check(c, k)

# The root again with serial number 0 (same name and key), signed again: a trust anchor that only
# x509's `parse_anchor` reads. (`cryptography` refuses to issue serial 0, so the TBSCertificate is
# patched and the Certificate assembled here.)
def tlv(tag, body):
    n = len(body)
    ln = bytes([n]) if n < 128 else (bytes([0x81, n]) if n < 256 else bytes([0x82, n >> 8, n & 255]))
    return bytes([tag]) + ln + body
tbs = bytearray(root.tbs_certificate_bytes)
i = tbs.find(b"\x02\x01\x01")
assert i > 0 and i < 20
tbs[i + 2] = 0
alg = bytes.fromhex("300d06092a864886f70d01010b0500")
laxroot = tlv(0x30, bytes(tbs) + alg + tlv(0x03, b"\x00" + rk.sign(bytes(tbs), padding.PKCS1v15(), hashes.SHA256())))
assert x509.load_der_x509_certificate(laxroot).serial_number == 0
# the leaf with its signature's last byte flipped
bad = bytearray(der(leaf)); bad[-1] ^= 1

# ECDSA: an all-P-256 chain (root, intermediate, leaf), and mixed chains
erk, eik, elk, eok, e384 = \
    (ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1()),
     ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP384R1()))
eroot = cert("EC Root", erk, "EC Root", erk, 20, ca=True, pathlen=1)
einter = cert("EC Intermediate", eik, "EC Root", erk, 21, ca=True, pathlen=0)
ecleaf = cert("www.ec.test", elk, "EC Intermediate", eik, 22, sans=["www.ec.test"])
# ecdsa-with-SHA384 by the P-256 intermediate
ec384sig = cert("sha384.ec.test", elk, "EC Intermediate", eik, 23, sans=["sha384.ec.test"], h=hashes.SHA384())
# a P-384 leaf key under the P-256 intermediate
p384leaf = cert("p384.ec.test", e384, "EC Intermediate", eik, 24, sans=["p384.ec.test"])
# a P-384 intermediate under the P-256 root, and a leaf it signs with ecdsa-with-SHA256 (refused:
# a P-384 key is accepted only with ecdsa-with-SHA384), and one it signs with ecdsa-with-SHA384
p384inter = cert("EC 384 Intermediate", e384, "EC Root", erk, 25, ca=True, pathlen=0)
p384child = cert("child.ec.test", elk, "EC 384 Intermediate", e384, 26, sans=["child.ec.test"])
p384child384 = cert("child384.ec.test", elk, "EC 384 Intermediate", e384, 31, sans=["child384.ec.test"], h=hashes.SHA384())
# mixed: a P-256 intermediate under the RSA root (RSA signature), an RSA leaf under it (ECDSA signature)
minter = cert("Mixed Intermediate", eik, "Trust Root", rk, 27, ca=True, pathlen=0)
mleaf = cert("mixed.trust.test", lk, "Mixed Intermediate", eik, 28, sans=["mixed.trust.test"])
# an unknown P-256 root with the same name as ours, an intermediate and a leaf under it
eoroot = cert("EC Root", eok, "EC Root", eok, 29, ca=True, pathlen=1)
eointer = cert("EC Intermediate", eik, "EC Root", eok, 30, ca=True, pathlen=0)
for c, k in [(eroot, erk), (einter, erk), (ecleaf, eik), (ec384sig, eik), (p384leaf, eik), (p384inter, erk), (p384child, e384), (p384child384, e384),
             (minter, rk), (mleaf, eik), (eoroot, eok), (eointer, eok)]:
    check(c, k)
ebad = bytearray(der(ecleaf)); ebad[-3] ^= 1     # a byte of s in the ECDSA signature (DER, near the end)

# CertificateVerify (RFC 8446 4.4.3): rsa_pss_rsae_sha256, salt length 32, over the signed
# content for a transcript hash
th = hashlib.sha256(b"a transcript").digest()
content = b"\x20" * 64 + b"TLS 1.3, server CertificateVerify" + b"\x00" + th
pss = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)
cv = lk.sign(content, pss, hashes.SHA256())
lk.public_key().verify(cv, content, pss, hashes.SHA256())
cv_other = ok.sign(content, pss, hashes.SHA256())
cv_pkcs1 = lk.sign(content, padding.PKCS1v15(), hashes.SHA256())
# rsa_pss_rsae_sha384 and rsa_pss_rsae_sha512 (salt the hash's length) by the RSA leaf's key
cv384 = lk.sign(content, padding.PSS(mgf=padding.MGF1(hashes.SHA384()), salt_length=48), hashes.SHA384())
cv512 = lk.sign(content, padding.PSS(mgf=padding.MGF1(hashes.SHA512()), salt_length=64), hashes.SHA512())
# ecdsa_secp256r1_sha256 (DER signature) by the EC leaf's key, by another P-256 key, and by the
# P-384 key with SHA-384
ecv = elk.sign(content, ec.ECDSA(hashes.SHA256()))
elk.public_key().verify(ecv, content, ec.ECDSA(hashes.SHA256()))
ecv_other = eok.sign(content, ec.ECDSA(hashes.SHA256()))
ecv_384 = e384.sign(content, ec.ECDSA(hashes.SHA384()))
# by the key of ELEAF (the P-256 leaf under the RSA intermediate)
ecv_eleaf = ek.sign(content, ec.ECDSA(hashes.SHA256()))
ek.public_key().verify(ecv_eleaf, content, ec.ECDSA(hashes.SHA256()))

def lit(b): return 'b"' + "".join("\\x%02x" % x for x in b) + '"'
out = ["//! Generated by `gen/gen.py` (Python `cryptography` 43). Do not edit by hand.", ""]
for n, b in [("ROOT", der(root)), ("INTER", der(inter)), ("LEAF", der(leaf)), ("EXPIRED", der(expired)), ("ELEAF", der(eleaf)),
             ("SHA384", der(sha384)), ("OROOT", der(oroot)), ("OINTER", der(ointer)), ("OLEAF", der(oleaf)), ("BADSIG", bytes(bad)),
             ("CONTENT", content), ("CV", cv), ("CV_OTHER", cv_other), ("CV_PKCS1", cv_pkcs1),
             ("EROOT", der(eroot)), ("EINTER", der(einter)), ("ECLEAF", der(ecleaf)), ("EC384SIG", der(ec384sig)),
             ("P384LEAF", der(p384leaf)), ("P384INTER", der(p384inter)), ("P384CHILD", der(p384child)),
             ("MINTER", der(minter)), ("MLEAF", der(mleaf)), ("EOROOT", der(eoroot)), ("EOINTER", der(eointer)),
             ("EBADSIG", bytes(ebad)), ("ECV", ecv), ("ECV_OTHER", ecv_other), ("ECV_384", ecv_384), ("ECV_ELEAF", ecv_eleaf),
             ("SHA512", der(sha512)), ("INTER384", der(inter384)), ("LAXROOT", laxroot), ("CV384", cv384), ("CV512", cv512), ("P384CHILD384", der(p384child384))]:
    out.append("pub const %s: &[u8] = %s;" % (n, lit(b)))
print("\n".join(out))
