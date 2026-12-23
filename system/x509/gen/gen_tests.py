# Writes system/x509/src/vectors.rt: the generated certificates and, for each, the fields that
# OpenSSL's own dump (`openssl x509 -text`, `openssl asn1parse`) reports. Also verifies every
# issuer/subject signature with Python's `cryptography` and records (issuer key bits ++ signature)
# for the test signature hook.
import re, subprocess, sys
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import padding, ec, rsa

names = ["root", "inter", "leaf", "eleaf", "expired", "nonca", "inter2", "deep", "crit", "far", "ecs"]
der = {n: open(n + ".der", "rb").read() for n in names}

def run(*a, inp=None):
    return subprocess.run(a, input=inp, capture_output=True, check=True).stdout.decode()

MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}
def stamp(s):
    m = re.match(r"(\w{3}) +(\d+) (\d\d):(\d\d):(\d\d) (\d{4}) GMT", s.strip())
    mo, d, h, mi, se, y = m.groups()
    return int("%04d%02d%02d%s%s%s" % (int(y), MONTHS[mo], int(d), h, mi, se))

def hexblock(text, start_label, stop_re):
    lines = text.split("\n")
    out = []
    on = False
    for l in lines:
        if on:
            if re.match(stop_re, l.strip()) and not re.match(r"^[0-9a-f:]+$", l.strip()):
                break
            out.append(l.strip())
        elif l.strip().startswith(start_label):
            on = True
            rest = l.strip()[len(start_label):].strip()
            if rest:
                out.append(rest)
    h = "".join(out).replace(":", "")
    return bytes.fromhex(h)

KU = {"Digital Signature": 0x8000, "Non Repudiation": 0x4000, "Key Encipherment": 0x2000, "Data Encipherment": 0x1000,
      "Key Agreement": 0x800, "Certificate Sign": 0x400, "CRL Sign": 0x200, "Encipher Only": 0x100, "Decipher Only": 0x80}

def fields(n):
    b = der[n]
    t = run("openssl", "x509", "-inform", "der", "-noout", "-text", inp=b)
    f = {}
    m = re.search(r"Serial Number: (\d+) \(0x([0-9a-f]+)\)", t)
    if m:
        h = m.group(2)
        h = ("0" if len(h) % 2 else "") + h
        f["serial"] = bytes.fromhex(h)
    else:
        m = re.search(r"Serial Number:\s*\n\s*([0-9a-f:]+)", t)
        f["serial"] = bytes.fromhex(m.group(1).replace(":", ""))
    f["not_before"] = stamp(re.search(r"Not Before: (.*)", t).group(1))
    f["not_after"] = stamp(re.search(r"Not After : (.*)", t).group(1))
    m = re.search(r"Subject Alternative Name:.*\n\s*(.*)", t)
    f["dns"] = [x.strip()[4:] for x in m.group(1).split(",")] if m else []
    m = re.search(r"Basic Constraints:.*\n\s*(.*)", t)
    f["seen_bc"] = bool(m)
    f["ca"] = bool(m and "CA:TRUE" in m.group(1))
    pm = re.search(r"pathlen:(\d+)", m.group(1)) if m else None
    f["pathlen"] = int(pm.group(1)) if pm else None
    m = re.search(r"Key Usage:.*\n\s*(.*)", t)
    f["ku"] = sum(KU[x.strip()] for x in m.group(1).split(",")) if m else None
    f["unknown_critical"] = bool(re.search(r"\n\s*[0-9.]+: critical", t))
    if "rsaEncryption" in t.split("Subject Public Key Info:")[1].split("X509v3")[0]:
        mod = hexblock(t, "Modulus:", r"^Exponent")
        f["modulus"] = mod.lstrip(b"\x00") if mod[0] == 0 else mod
        e = int(re.search(r"Exponent: (\d+)", t).group(1))
        f["exponent"] = e.to_bytes((e.bit_length() + 7) // 8, "big")
    else:
        f["modulus"] = None
    f["sigvalue"] = hexblock(t.split("Signature Value:")[0] + "Signature Value:" + t.split("Signature Value:")[1], "Signature Value:", r"^$")
    a = run("openssl", "asn1parse", "-inform", "der", inp=b)
    ents = []
    for l in a.split("\n"):
        m = re.match(r"\s*(\d+):d=(\d+)\s+hl=(\d+)\s+l=\s*(\d+)", l)
        if m:
            ents.append(tuple(int(x) for x in m.groups()) + (l,))
    tbs = [e for e in ents if e[1] == 1][0]
    tbs_end = tbs[0] + tbs[2] + tbs[3]
    sigalg = [e for e in ents if e[1] == 1][1]
    sigbits = [e for e in ents if e[1] == 1][2]
    d2 = [e for e in ents if e[1] == 2 and e[0] < tbs_end]
    whole = lambda e: b[e[0]:e[0] + e[2] + e[3]]
    f["tbs"] = whole(tbs)
    f["sig_alg"] = whole(sigalg)
    f["issuer"] = whole(d2[3])
    f["subject"] = whole(d2[5])
    spki = d2[6]
    kalg = [e for e in ents if e[1] == 3 and e[0] == spki[0] + spki[2]][0]
    f["key_alg"] = whole(kalg)
    kbits = [e for e in ents if e[1] == 3 and e[0] == kalg[0] + kalg[2] + kalg[3]][0]
    f["key"] = b[kbits[0] + kbits[2] + 1: kbits[0] + kbits[2] + kbits[3]]
    assert f["sigvalue"] == b[sigbits[0] + sigbits[2] + 1: sigbits[0] + sigbits[2] + sigbits[3]], n
    return f

F = {n: fields(n) for n in names}

# Signatures that `cryptography` verifies: (issuer, subject) pairs.
pairs = [("root", "root"), ("root", "inter"), ("inter", "leaf"), ("inter", "eleaf"), ("inter", "expired"),
         ("leaf", "nonca"), ("inter", "inter2"), ("inter2", "deep"), ("inter", "crit"), ("inter", "far")]
entries = []
for i, s in pairs:
    ic = x509.load_der_x509_certificate(der[i]); sc = x509.load_der_x509_certificate(der[s])
    sc.verify_directly_issued_by(ic)
    entries.append(F[i]["key"] + F[s]["sigvalue"])

def lit(bs):
    return 'b"' + "".join("\\x%02x" % c for c in bs) + '"'

out = ["//! Generated by a script from certificates made with Python's `cryptography` on the dev machine;",
       "//! the expected fields are those OpenSSL's dump reports. Do not edit by hand.", ""]
for n in names:
    out.append("pub const %s: &[u8] = %s;" % (n.upper(), lit(der[n])))
out.append("")
out.append("/// issuer key bits ++ signature, for each signature that `cryptography` verified.")
for k, e in enumerate(entries):
    out.append("pub const SIG%d: &[u8] = %s;" % (k, lit(e)))
out.append("pub const SIG_COUNT: usize = %d;" % len(entries))
out.append("")
for n in names:
    f = F[n]
    out.append("pub const %s_SERIAL: &[u8] = %s;" % (n.upper(), lit(f["serial"])))
    out.append("pub const %s_TBS: &[u8] = %s;" % (n.upper(), lit(f["tbs"])))
    out.append("pub const %s_SIG_ALG: &[u8] = %s;" % (n.upper(), lit(f["sig_alg"])))
    out.append("pub const %s_ISSUER: &[u8] = %s;" % (n.upper(), lit(f["issuer"])))
    out.append("pub const %s_SUBJECT: &[u8] = %s;" % (n.upper(), lit(f["subject"])))
    out.append("pub const %s_KEY_ALG: &[u8] = %s;" % (n.upper(), lit(f["key_alg"])))
    out.append("pub const %s_KEY: &[u8] = %s;" % (n.upper(), lit(f["key"])))
    out.append("pub const %s_SIGNATURE: &[u8] = %s;" % (n.upper(), lit(f["sigvalue"])))
    out.append("pub const %s_NOT_BEFORE: u64 = %d;" % (n.upper(), f["not_before"]))
    out.append("pub const %s_NOT_AFTER: u64 = %d;" % (n.upper(), f["not_after"]))
    out.append("pub const %s_IS_CA: bool = %s;" % (n.upper(), "true" if f["ca"] else "false"))
    out.append("pub const %s_SEEN_BC: bool = %s;" % (n.upper(), "true" if f["seen_bc"] else "false"))
    out.append("pub const %s_PATH_LEN: u16 = %d; // 256 means none" % (n.upper(), 256 if f["pathlen"] is None else f["pathlen"]))
    out.append("pub const %s_KEY_USAGE: u32 = %d; // 65536 means none" % (n.upper(), 65536 if f["ku"] is None else f["ku"]))
    out.append("pub const %s_UNKNOWN_CRITICAL: bool = %s;" % (n.upper(), "true" if f["unknown_critical"] else "false"))
    out.append("pub const %s_DNS_COUNT: usize = %d;" % (n.upper(), len(f["dns"])))
    out.append("pub const %s_DNS0: &[u8] = %s;" % (n.upper(), lit(f["dns"][0].encode() if f["dns"] else b"")))
    out.append("pub const %s_DNS1: &[u8] = %s;" % (n.upper(), lit(f["dns"][1].encode() if len(f["dns"]) > 1 else b"")))
    out.append("pub const %s_IS_RSA: bool = %s;" % (n.upper(), "true" if f["modulus"] else "false"))
    out.append("pub const %s_MODULUS: &[u8] = %s;" % (n.upper(), lit(f["modulus"] or b"")))
    out.append("pub const %s_EXPONENT: &[u8] = %s;" % (n.upper(), lit(f.get("exponent") or b"")))
    out.append("")
open(sys.argv[1], "w").write("\n".join(out))
for n in names:
    print(n, {k: (v if not isinstance(v, bytes) else len(v)) for k, v in F[n].items()})
