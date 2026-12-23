# Generates the test certificates for system/x509 (run on the dev machine; cryptography 43).
import datetime, json
from cryptography import x509
from cryptography.x509.oid import NameOID, ObjectIdentifier
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, ec, padding

def name(cn): return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Rattle OS Test"), x509.NameAttribute(NameOID.COMMON_NAME, cn)])
T0 = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
T1 = datetime.datetime(2035, 1, 1, tzinfo=datetime.timezone.utc)
def cert(subj, subj_key, iss, iss_key, serial, ca=None, pathlen=None, ku=None, sans=None, nb=T0, na=T1, extra=None, h=hashes.SHA256()):
    b = (x509.CertificateBuilder().subject_name(name(subj)).issuer_name(name(iss)).public_key(subj_key.public_key())
         .serial_number(serial).not_valid_before(nb).not_valid_after(na))
    if ca is not None:
        b = b.add_extension(x509.BasicConstraints(ca=ca, path_length=pathlen), critical=True)
    if ku == 'ca':
        b = b.add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False, data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
    if ku == 'leaf':
        b = b.add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=True, data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
    if sans:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName(s) for s in sans]), critical=False)
    if extra:
        b = b.add_extension(x509.UnrecognizedExtension(ObjectIdentifier("1.3.6.1.4.1.99999.1"), b"\x05\x00"), critical=True)
    return b.sign(iss_key, h)

rk = rsa.generate_private_key(65537, 2048)
ik = rsa.generate_private_key(65537, 2048)
lk = rsa.generate_private_key(65537, 2048)
ek = ec.generate_private_key(ec.SECP256R1())
i2k = rsa.generate_private_key(65537, 2048)
root = cert("Test Root", rk, "Test Root", rk, 1, ca=True, pathlen=1, ku='ca')
inter = cert("Test Intermediate", ik, "Test Root", rk, 0x1000, ca=True, pathlen=0, ku='ca')
leaf = cert("www.example.test", lk, "Test Intermediate", ik, 0x0123456789abcdef0123, ca=False, ku='leaf', sans=["www.example.test", "*.api.example.test"])
eleaf = cert("ec.example.test", ek, "Test Intermediate", ik, 77, ku='leaf', sans=["ec.example.test"])
expired = cert("old.example.test", lk, "Test Intermediate", ik, 78, sans=["old.example.test"], nb=datetime.datetime(2020,1,1,tzinfo=datetime.timezone.utc), na=datetime.datetime(2021,1,1,tzinfo=datetime.timezone.utc))
# signed by the leaf, which is no CA
nonca = cert("evil.example.test", ek, "www.example.test", lk, 79, sans=["evil.example.test"])
# a second intermediate under `inter` (pathlen 0 forbids it), and a leaf under it
inter2 = cert("Test Intermediate 2", i2k, "Test Intermediate", ik, 0x1001, ca=True, ku='ca')
deep = cert("deep.example.test", ek, "Test Intermediate 2", i2k, 80, sans=["deep.example.test"])
crit = cert("crit.example.test", ek, "Test Intermediate", ik, 81, sans=["crit.example.test"], extra=True)
far = cert("far.example.test", ek, "Test Intermediate", ik, 82, sans=["far.example.test"], na=datetime.datetime(2055,6,30,12,0,0,tzinfo=datetime.timezone.utc))
ecs = cert("ecs.example.test", lk, "EC Issuer", ek, 83, sans=["ecs.example.test"])
certs = dict(ecs=ecs, root=root, inter=inter, leaf=leaf, eleaf=eleaf, expired=expired, nonca=nonca, inter2=inter2, deep=deep, crit=crit, far=far)
for k, c in certs.items():
    open(k + ".der", "wb").write(c.public_bytes(serialization.Encoding.DER))
