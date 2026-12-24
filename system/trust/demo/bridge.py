"""Joins the trust demo's standard input and output to a TCP connection, and can rewrite the
server's encrypted handshake (system/tls/demo/bridge.py, plus the modes below).

Usage: python3 -I bridge.py PORT DEMO [MODE] -- DEMO-ARGS...
Bytes from the server go to the demo's standard input; bytes the demo writes go to the server.
Every record from the server is logged to standard error. MODE:
  trickle           pass the server's bytes on 7 at a time;
  resign:KEY:KEYLOG replace the server's CertificateVerify signature by a signature with the
                    private key in KEY (PEM) over the right content (rsa_pss_rsae_sha256 for
                    an RSA key, ecdsa_secp256r1_sha256 for a P-256 key), and
                    recompute the server's Finished so that it matches the new transcript. The
                    records are decrypted and encrypted again with the server handshake traffic
                    secret that `openssl s_server -keylogfile KEYLOG` wrote;
  badfin:KEYLOG     flip a byte of the server Finished's verify_data, encrypted again so that
                    the record still authenticates.
Exits with the demo's exit status."""
import hashlib, hmac, select, socket, subprocess, sys, time
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDFExpand

port = int(sys.argv[1])
demo = sys.argv[2]
rest = sys.argv[3:]
mode = ""
if rest and rest[0] != "--":
    mode = rest[0]
    rest = rest[1:]
args = rest[1:] if rest and rest[0] == "--" else rest
trickle = mode == "trickle"
rewrite = mode.startswith("resign:") or mode.startswith("badfin:")

def log(s):
    sys.stderr.write("bridge: " + s + "\n")

def expand_label(secret, label, context, n):
    full = b"tls13 " + label
    info = n.to_bytes(2, "big") + bytes([len(full)]) + full + bytes([len(context)]) + context
    return HKDFExpand(hashes.SHA256(), n, info).derive(secret)

def handshake_secret(keylog):
    for line in open(keylog):
        f = line.split()
        if len(f) == 3 and f[0] == "SERVER_HANDSHAKE_TRAFFIC_SECRET":
            return bytes.fromhex(f[2])
    raise SystemExit("bridge: no SERVER_HANDSHAKE_TRAFFIC_SECRET in " + keylog)

def nonce(iv, seq):
    return bytes(a ^ b for a, b in zip(iv, (b"\0" * 4) + seq.to_bytes(8, "big")))

def records(b):
    out = []
    while len(b) >= 5 and len(b) >= 5 + (b[3] << 8 | b[4]):
        n = 5 + (b[3] << 8 | b[4])
        out.append(b[:n])
        b = b[n:]
    return out, b

def rewrite_flight(recs, client_hello):
    """recs: the server's records up to and including the one with its Finished."""
    s_hs = handshake_secret(mode.split(":")[-1])
    key, iv = expand_label(s_hs, b"key", b"", 32), expand_label(s_hs, b"iv", b"", 12)
    aead = ChaCha20Poly1305(key)
    transcript = client_hello
    plain = []          # (header, content, type) per encrypted record, None for plaintext ones
    seq = 0
    for r in recs:
        if r[0] == 23:
            inner = aead.decrypt(nonce(iv, seq), r[5:], r[:5])
            seq += 1
            k = len(inner) - 1
            while inner[k] == 0:
                k -= 1
            plain.append([r[:5], bytearray(inner[:k]), inner[k], len(inner) - k - 1])
        else:
            plain.append(None)
            if r[0] == 22:
                transcript += r[5:]
    # the handshake messages, one per record in OpenSSL's flight
    for p in plain:
        if p is None:
            continue
        content, ty = p[1], p[2]
        assert ty == 22 and len(content) == 4 + (content[1] << 16 | content[2] << 8 | content[3]), "one message per record"
        if content[0] == 15 and mode.startswith("resign:"):
            signer = serialization.load_pem_private_key(open(mode.split(":")[1], "rb").read(), None)
            signed = b"\x20" * 64 + b"TLS 1.3, server CertificateVerify\x00" + hashlib.sha256(transcript).digest()
            if isinstance(signer, ec.EllipticCurvePrivateKey) and signer.curve.name == "secp384r1":
                sig = signer.sign(signed, ec.ECDSA(hashes.SHA384()))
                scheme = 0x0503
            elif isinstance(signer, ec.EllipticCurvePrivateKey):
                sig = signer.sign(signed, ec.ECDSA(hashes.SHA256()))
                scheme = 0x0403
            else:
                # with the scheme the server chose, if it is one of the rsa_pss_rsae ones
                scheme = content[4] << 8 | content[5]
                h = {0x0805: hashes.SHA384(), 0x0806: hashes.SHA512()}.get(scheme, hashes.SHA256())
                scheme = {0x0805: 0x0805, 0x0806: 0x0806}.get(scheme, 0x0804)
                sig = signer.sign(signed, padding.PSS(mgf=padding.MGF1(h), salt_length=h.digest_size), h)
            body = scheme.to_bytes(2, "big") + len(sig).to_bytes(2, "big") + sig
            content[4:] = body
            content[1:4] = len(body).to_bytes(3, "big")    # an ECDSA signature's length varies
            log("CertificateVerify signed again with " + mode.split(":")[1])
        if content[0] == 20:
            if mode.startswith("resign:"):
                fk = expand_label(s_hs, b"finished", b"", 32)
                content[4:] = hmac.new(fk, hashlib.sha256(transcript).digest(), hashlib.sha256).digest()
                log("Finished computed again over the new transcript")
            else:
                content[-1] ^= 1
                log("flipped the last byte of the Finished verify_data")
        transcript += bytes(content)
    out = []
    seq = 0
    for r, p in zip(recs, plain):
        if p is None:
            out.append(r)
            continue
        inner = bytes(p[1]) + bytes([p[2]]) + b"\0" * p[3]
        header = p[0][:3] + (len(inner) + 16).to_bytes(2, "big")
        out.append(header + aead.encrypt(nonce(iv, seq), inner, header))
        seq += 1
    return out

sock = socket.create_connection(("127.0.0.1", port))
proc = subprocess.Popen([demo] + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
pending = b""
count = 0
client_hello = None
held = []           # server records held back until the Finished (rewrite modes)
done_rewrite = not rewrite
out_fd = proc.stdout.fileno()
open_sock = True
while True:
    if proc.poll() is not None:
        break
    ready, _, _ = select.select([out_fd] + ([sock] if open_sock else []), [], [], 5)
    if not ready:
        if proc.poll() is not None:
            break
        continue
    if out_fd in ready:
        data = proc.stdout.read1(65536)
        if data:
            if client_hello is None:
                client_hello = data[5:]    # the first record: the ClientHello, in the clear
            sock.sendall(data)
        elif proc.poll() is not None:
            break
    if open_sock and sock in ready:
        data = sock.recv(65536)
        if not data:
            open_sock = False
            proc.stdin.close()
            continue
        pending += data
        recs, pending = records(pending)
        data = b""
        for r in recs:
            log("server record %d (type %d, %d bytes)" % (count, r[0], len(r)))
            count += 1
            if done_rewrite:
                data += r
                continue
            held.append(r)
            if sum(1 for h in held if h[0] == 23) == 4:   # EncryptedExtensions .. Finished
                data += b"".join(rewrite_flight(held, client_hello))
                done_rewrite = True
        try:
            if trickle:
                for k in range(0, len(data), 7):
                    proc.stdin.write(data[k:k + 7])
                    proc.stdin.flush()
                    time.sleep(0.001)
            else:
                proc.stdin.write(data)
                proc.stdin.flush()
        except BrokenPipeError:
            pass
status = proc.wait()
sock.close()
sys.exit(status)
