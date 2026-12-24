#!/usr/bin/env python3
"""The https demo on the nucleus: fetch::Secure against TLS servers on the host.

Boots build/nucleus.elf with build/https.elf as its program, on the same network rig as
tests/fetch.py (a dgram netdev relayed by this script to a user-network hub, DNS answered here
from NAMES, never by QEMU's or the host's resolver).

Certificates are made on the spot with openssl in build/https-certs/:
  - an RSA chain: root, intermediate, leaf for rsa.https.test (RSA-2048 keys unless
    HTTPS_RSA_BITS says otherwise, sha256WithRSA);
  - a P-256 chain: root, intermediate, leaf for ec.https.test (ecdsa-with-SHA256);
  - an expired leaf for expired.https.test (valid only during 2020) under the RSA intermediate;
  - a chain under a third root that the guest is not given, leaf for untrusted.https.test.

Servers (Python's ssl, TLS 1.3 only), all reached as 10.0.2.2 by the guest, at these ports (the
demo has them compiled in, system/fetch/https); on the host each listens on a free port chosen at
run time, and the relay rewrites the port in the TCP frames (tests/fetch.py's `remap`):
  8443  RSA chain (leaf + intermediate)      /small, /to-http (302 to http://10.0.2.2:8092/small),
                                              /gzip (Content-Encoding: gzip, 20000 bytes decoded)
  8444  P-256 chain                           /big (40000 bytes), /close (no Content-Length:
                                              the body ends with close_notify)
  8445  the expired leaf
  8446  the untrusted chain
  8092  plain HTTP: /rsa-root.der and /ec-root.der (the guest's trust anchors: a test
        arrangement), /to-https (302 to https://rsa.https.test:8443/small), /small

The demo fetches the two roots, then (each on a fresh stack):
  https://rsa.https.test:8443/small, https://ec.https.test:8444/big,
  https://ec.https.test:8444/close, http://10.0.2.2:8092/to-https,
  https://rsa.https.test:8443/to-http, https://wrong.https.test:8443/small (the RSA server
  under another name), https://expired.https.test:8445/small,
  https://untrusted.https.test:8446/small, http://10.0.2.2:8092/small,
  https://rsa.https.test:8443/gzip
and prints status, body length and FNV-1a hash (or the error) and the time for each.

Checks: each line; the decrypted requests each TLS server received, exactly (none on the
failing ones: the handshake must fail before any request); the plain requests; DNS queries.
It prints the times. HTTPS_RSA_BITS=4096 makes the RSA keys 4096 bits (default 2048). The
serial log is build/https.log. Exit status 0 on a pass.
"""
import gzip
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch as rig  # noqa: E402  (the network rig of tests/fetch.py)
import qemulock  # noqa: E402  (the machine-wide QEMU lock, free ports)

PLAIN_PORT = 8092
NAMES = {n: bytes([10, 0, 2, 2]) for n in
         ("rsa.https.test", "ec.https.test", "wrong.https.test", "expired.https.test", "untrusted.https.test")}
SMALL_BODY = bytes((i * 11 + 3) % 251 for i in range(300))
BIG_BODY = bytes((i * 17 + 1) % 256 for i in range(40000))
CLOSE_BODY = bytes((i * 5 + 2) % 256 for i in range(3000))
GZIP_TEXT = b"".join(b"secure line %05d, gzipped\n" % i for i in range(20000 // 26 + 1))[:20000]
CERTS = "build/https-certs"


def sh(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_certs():
    os.makedirs(CERTS, exist_ok=True)
    ca_ext = "basicConstraints=critical,CA:TRUE,pathlen:%d\nkeyUsage=critical,keyCertSign,cRLSign\n"
    leaf_ext = "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nsubjectAltName=DNS:%s\n"
    serial = [0]

    def ca(name, subj, issuer, ext, key="rsa", extra=()):
        p = os.path.join(CERTS, name)
        newkey = ["-newkey", "rsa:%s" % os.environ.get("HTTPS_RSA_BITS", "2048")] if key == "rsa" else ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256"]
        sh("openssl", "req", "-new", *newkey, "-keyout", p + ".key", "-out", p + ".csr", "-nodes", "-subj", subj)
        with open(p + ".ext", "w") as f:
            f.write(ext)
        serial[0] += 1
        sign = ["-key", p + ".key"] if issuer is None else \
            ["-CA", os.path.join(CERTS, issuer + ".pem"), "-CAkey", os.path.join(CERTS, issuer + ".key")]
        dates = list(extra) or ["-days", "2"]
        sh("openssl", "x509", "-req", "-in", p + ".csr", *sign, "-out", p + ".pem", "-extfile", p + ".ext",
           "-sha256", "-set_serial", str(serial[0]), *dates)

    ca("rroot", "/O=Rattle Https Test/CN=RSA Root", None, ca_ext % 1)
    ca("rinter", "/O=Rattle Https Test/CN=RSA Intermediate", "rroot", ca_ext % 0)
    ca("rleaf", "/O=Rattle Https Test/CN=rsa.https.test", "rinter", leaf_ext % "rsa.https.test")
    ca("eroot", "/O=Rattle Https Test/CN=EC Root", None, ca_ext % 1, key="ec")
    ca("einter", "/O=Rattle Https Test/CN=EC Intermediate", "eroot", ca_ext % 0, key="ec")
    ca("eleaf", "/O=Rattle Https Test/CN=ec.https.test", "einter", leaf_ext % "ec.https.test", key="ec")
    ca("old", "/O=Rattle Https Test/CN=expired.https.test", "rinter", leaf_ext % "expired.https.test",
       extra=("-not_before", "20200101000000Z", "-not_after", "20210101000000Z"))
    ca("oroot", "/O=Rattle Https Test/CN=RSA Root", None, ca_ext % 1)
    ca("ointer", "/O=Rattle Https Test/CN=RSA Intermediate", "oroot", ca_ext % 0)
    ca("oleaf", "/O=Rattle Https Test/CN=untrusted.https.test", "ointer", leaf_ext % "untrusted.https.test")
    ders = {}
    for root in ("rroot", "eroot"):
        p = os.path.join(CERTS, root)
        sh("openssl", "x509", "-in", p + ".pem", "-outform", "der", "-out", p + ".der")
        with open(p + ".der", "rb") as f:
            ders[root] = f.read()
    chains = {}
    for name, leaf, inter in (("rsa", "rleaf", "rinter"), ("ec", "eleaf", "einter"), ("old", "old", "rinter"),
                              ("untrusted", "oleaf", "ointer")):
        path = os.path.join(CERTS, name + "-chain.pem")
        with open(path, "w") as out:
            for part in (leaf, inter):
                with open(os.path.join(CERTS, part + ".pem")) as f:
                    out.write(f.read())
        chains[name] = (path, os.path.join(CERTS, leaf + ".key"))
    return ders, chains


def response(status, body, extra=b"", length=True):
    head = b"HTTP/1.1 " + status + b"\r\n"
    if length:
        head += b"Content-Length: %d\r\n" % len(body)
    return head + extra + b"\r\n" + body


class TlsServer:
    """A TLS 1.3 server for the guest's 10.0.2.2:port, on 127.0.0.1 at a free port (self.host_port);
    records each decrypted request and each handshake failure."""

    def __init__(self, port, chain, key, pages):
        self.port = port
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        self.ctx.load_cert_chain(chain, key)
        self.pages = pages
        self.requests = []
        self.failures = []
        self.sock, self.host_port = qemulock.tcp_listener()
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, raw):
        raw.settimeout(150)
        try:
            conn = self.ctx.wrap_socket(raw, server_side=True)
        except (ssl.SSLError, OSError) as e:
            self.failures.append(str(e))
            raw.close()
            return
        try:
            data = b""
            while b"\r\n\r\n" not in data:
                more = conn.recv(4096)
                if not more:
                    break
                data += more
            self.requests.append(data)
            path = data.split(b" ")[1].decode() if data.count(b" ") >= 2 else ""
            page = self.pages.get(path, (response(b"404 Not Found", b""), False))
            conn.sendall(page[0])
            if page[1]:
                conn = conn.unwrap()  # close_notify ends a body without Content-Length
            else:
                while conn.recv(4096):
                    pass
        except (ssl.SSLError, OSError):
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def close(self):
        self.sock.close()


def main():
    name = "https"
    log_path = "build/https.log"
    qemulock.hold()
    ders, chains = make_certs()
    rig.NAMES = NAMES
    rig.PORT = PLAIN_PORT
    rig.PAGES = {
        "/rsa-root.der": rig.response(b"200 OK", ders["rroot"]),
        "/ec-root.der": rig.response(b"200 OK", ders["eroot"]),
        "/to-https": rig.response(b"302 Found", b"", b"Location: https://rsa.https.test:8443/small\r\n"),
        "/small": rig.response(b"200 OK", SMALL_BODY),
    }
    small = (response(b"200 OK", SMALL_BODY), False)
    servers = {
        8443: TlsServer(8443, *chains["rsa"], {
            "/small": small,
            "/to-http": (response(b"302 Found", b"", b"Location: http://10.0.2.2:8092/small\r\n"), False),
            "/gzip": (response(b"200 OK", gzip.compress(GZIP_TEXT, mtime=0), b"Content-Encoding: gzip\r\n"), False)}),
        8444: TlsServer(8444, *chains["ec"], {
            "/big": (response(b"200 OK", BIG_BODY), False),
            "/close": (response(b"200 OK", CLOSE_BODY, b"Connection: close\r\n", length=False), True)}),
        8445: TlsServer(8445, *chains["old"], {"/small": small}),
        8446: TlsServer(8446, *chains["untrusted"], {"/small": small}),
    }
    plain = rig.Server()
    expect = [
        ("http://10.0.2.2:8092/rsa-root.der", (200, ders["rroot"])),
        ("http://10.0.2.2:8092/ec-root.der", (200, ders["eroot"])),
        ("https://rsa.https.test:8443/small", (200, SMALL_BODY)),
        ("https://ec.https.test:8444/big", (200, BIG_BODY)),
        ("https://ec.https.test:8444/close", (200, CLOSE_BODY)),
        ("http://10.0.2.2:8092/to-https", (200, SMALL_BODY)),
        ("https://rsa.https.test:8443/to-http", (200, SMALL_BODY)),
        ("https://wrong.https.test:8443/small", "TlsFailed(42)"),
        ("https://expired.https.test:8445/small", "TlsFailed(42)"),
        ("https://untrusted.https.test:8446/small", "TlsFailed(42)"),
        ("http://10.0.2.2:8092/small", (200, SMALL_BODY)),
        ("https://rsa.https.test:8443/gzip", (200, GZIP_TEXT)),
    ]
    tls_requests = {
        8443: [b"GET /small HTTP/1.1\r\nHost: rsa.https.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n",
               b"GET /small HTTP/1.1\r\nHost: rsa.https.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n",
               b"GET /to-http HTTP/1.1\r\nHost: rsa.https.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n",
               b"GET /gzip HTTP/1.1\r\nHost: rsa.https.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n"],
        8444: [b"GET /big HTTP/1.1\r\nHost: ec.https.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n",
               b"GET /close HTTP/1.1\r\nHost: ec.https.test\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n"],
        8445: [],
        8446: [],
    }
    plain_requests = [
        b"GET /rsa-root.der HTTP/1.1\r\nHost: 10.0.2.2\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n",
        b"GET /ec-root.der HTTP/1.1\r\nHost: 10.0.2.2\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n",
        b"GET /to-https HTTP/1.1\r\nHost: 10.0.2.2\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n",
        b"GET /small HTTP/1.1\r\nHost: 10.0.2.2\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n",
        b"GET /small HTTP/1.1\r\nHost: 10.0.2.2\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n",
    ]
    stop = threading.Event()
    counts = {"dropped": 0}
    dns = rig.Dns()
    card_sock, card_our = rig.free_udp()
    hub_sock, hub_our = rig.free_udp()
    card_qemu, hub_qemu = rig.free_port(), rig.free_port()
    net = ["-netdev", "dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (card_qemu, card_our),
           "-netdev", "user,id=u0", "-netdev", "hubport,id=h0,hubid=1,netdev=u0",
           "-netdev", "dgram,id=d1,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (hub_qemu, hub_our),
           "-netdev", "hubport,id=h1,hubid=1,netdev=d1"]
    relayer = threading.Thread(target=rig.relay, daemon=True,
                               args=(card_sock, hub_sock, ("127.0.0.1", card_qemu), ("127.0.0.1", hub_qemu),
                                     stop, counts, dns, False,
                                     {**{p: t.host_port for p, t in servers.items()}, PLAIN_PORT: plain.port}))
    relayer.start()
    limit = int(os.environ.get("HTTPS_TIMEOUT", "1500"))
    cmd = ["timeout", str(limit + 20), "qemu-system-x86_64", "-cpu", "max", "-smp", os.environ.get("SMP", "1"),
           "-m", "256M", "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/https.elf"]
    log = open(log_path, "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            pass_fds=qemulock.pass_fds())
    done = threading.Event()
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace")
            lines.append(line)
            log.write(line)
            log.flush()
            if line.startswith("https: done") or "exited with status" in line:
                done.set()
        done.set()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    ok = True
    times = []
    try:
        if not done.wait(limit):
            print("FAIL %s: no 'https: done' within %d s (log: %s)" % (name, limit, log_path))
            sys.stdout.writelines(lines[-15:])
            ok = False
        time.sleep(0.5)
        for url, want in expect:
            head = "https: %s: " % url
            got = [l for l in lines if l.startswith(head)]
            if len(got) != 1:
                print("FAIL %s: %d lines for %s" % (name, len(got), url))
                ok = False
                continue
            line = got[0].strip()
            print("  " + line)
            m = re.search(r", (\d+) ms$", line)
            if m:
                times.append((url, int(m.group(1))))
            if isinstance(want, str):
                expect_text = head + "failed " + want
            else:
                status, body = want
                expect_text = head + "status %d, %d bytes, fnv1a %08x" % (status, len(body), rig.fnv1a(body))
            if not line.startswith(expect_text + ", ") or "a write failed" in line:
                print("FAIL %s: %s\n    got  %s\n    want %s, ..." % (name, url, line, expect_text))
                ok = False
        for port, want in tls_requests.items():
            got = servers[port].requests
            if sorted(got) != sorted(want):
                print("FAIL %s: port %d got requests %r, expected %r" % (name, port, got, want))
                ok = False
        for port in (8445, 8446):
            if not servers[port].failures:
                print("FAIL %s: port %d saw no failed handshake" % (name, port))
                ok = False
        if not servers[8443].failures:
            print("FAIL %s: port 8443 saw no failed handshake (wrong host)" % name)
            ok = False
        if sorted(plain.requests) != sorted(plain_requests):
            print("FAIL %s: plain server got %r" % (name, plain.requests))
            ok = False
        names = sorted(set(q[0] or "?" for q in dns.queries))
        print("  dns: %d queries: %s" % (len(dns.queries), ", ".join(names)))
        if not all(q[3] and q[1] == 1 and q[2] == 1 for q in dns.queries):
            print("FAIL %s: a DNS query was not one A query: %r" % (name, dns.queries))
            ok = False
        if not any("exited with status 0" in l for l in lines):
            print("FAIL %s: the demo did not exit with status 0" % name)
            ok = False
        for port in sorted(servers):
            print("  port %d: %d requests, %d failed handshakes" % (port, len(servers[port].requests),
                                                                   len(servers[port].failures)))
        print("  times (ms): " + ", ".join("%s %d" % (u.split("//")[1], t) for u, t in times))
    finally:
        qemu.terminate()
        try:
            qemu.wait(10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()
        stop.set()
        relayer.join(2)
        reader.join(5)
        plain.close()
        for s in servers.values():
            s.close()
        log.close()
    print(("PASS %s" % name) if ok else ("FAIL %s (log: %s)" % (name, log_path)))
    return 0 if ok else 1


if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    sys.exit(main())
