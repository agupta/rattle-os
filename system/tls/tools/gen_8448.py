"""Writes Rattle constants from the RFC 8448 text (section 3, "Simple 1-RTT Handshake").

Usage: python3 -I gen_8448.py rfc8448.txt
Each value is found by the label that precedes it in the trace, from a given line on, and read
until the octet count that the trace states."""
import re
import sys

lines = open(sys.argv[1]).read().split("\n")

def grab(label, after, field):
    i = after
    while label not in lines[i]:
        i += 1
    while field not in lines[i]:
        i += 1
    m = re.search(r"\((\d+) octets\):(.*)", lines[i])
    n = int(m.group(1))
    out = re.findall(r"\b[0-9a-f]{2}\b", m.group(2))
    j = i + 1
    while len(out) < n:
        if re.fullmatch(r"\s+([0-9a-f]{2}\s*)+", lines[j]):
            out += re.findall(r"[0-9a-f]{2}", lines[j])
        j += 1
    assert len(out) == n, (label, field)
    return bytes(int(x, 16) for x in out)

def const(name, b):
    body = ", ".join("0x%02x" % x for x in b)
    print("pub const %s: [u8; %d] = [%s];" % (name, len(b), body))

start = next(k for k, l in enumerate(lines) if l.startswith("3.  Simple 1-RTT Handshake"))
const("CLIENT_PRIVATE", grab("{client}  create an ephemeral x25519", start, "private key"))
const("CLIENT_PUBLIC", grab("{client}  create an ephemeral x25519", start, "public key"))
const("CLIENT_HELLO", grab("{client}  construct a ClientHello", start, "ClientHello ("))
const("EARLY", grab('{server}  extract secret "early"', start, "secret ("))
const("SERVER_HELLO", grab("{server}  construct a ServerHello", start, "ServerHello ("))
const("SHARED", grab('{server}  extract secret "handshake"', start, "IKM ("))
const("HANDSHAKE", grab('{server}  extract secret "handshake"', start, "secret ("))
const("C_HS", grab('{server}  derive secret "tls13 c hs traffic"', start, "expanded ("))
const("S_HS", grab('{server}  derive secret "tls13 s hs traffic"', start, "expanded ("))
const("MASTER", grab('{server}  extract secret "master"', start, "secret ("))
const("S_HS_IV", grab("{server}  derive write traffic keys for handshake data", start, "iv expanded ("))
const("ENCRYPTED_EXTENSIONS", grab("{server}  construct an EncryptedExtensions", start, "EncryptedExtensions ("))
const("CERTIFICATE", grab("{server}  construct a Certificate handshake", start, "Certificate ("))
const("CERTIFICATE_VERIFY", grab("{server}  construct a CertificateVerify", start, "CertificateVerify ("))
const("S_FINISHED_KEY", grab('{server}  calculate finished "tls13 finished"', start, "expanded ("))
const("S_VERIFY_DATA", grab('{server}  calculate finished "tls13 finished"', start, "finished ("))
const("SERVER_FINISHED", grab("{server}  construct a Finished", start, "Finished ("))
const("C_AP", grab('{server}  derive secret "tls13 c ap traffic"', start, "expanded ("))
const("S_AP", grab('{server}  derive secret "tls13 s ap traffic"', start, "expanded ("))
const("S_AP_IV", grab("{server}  derive write traffic keys for application data", start, "iv expanded ("))
const("C_HS_IV", grab("{server}  derive read traffic keys for handshake data", start, "iv expanded ("))
const("C_VERIFY_DATA", grab('{client}  calculate finished "tls13 finished":', start, "finished ("))
const("CLIENT_FINISHED", grab("{client}  construct a Finished", start, "Finished ("))
const("C_AP_IV", grab("{client}  derive write traffic keys for application data", start, "iv expanded ("))
