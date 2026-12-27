#!/usr/bin/env python3
"""Wave 66: persistent connections (fetch::pool::Pool) and the modern fetch, on the nucleus.

Boots build/nucleus.elf with build/keep.elf (system/fetch/keep) as its program, on the rig of
tests/fetch.py (its relay, which answers DNS and remaps the port, and its QEMU line). The server
here, at the guest's 10.0.2.2:8093, speaks HTTP/1.1 with persistent connections: it reads request
after request on each connection, numbers its connections, and logs every request with the number
of the connection it came on. The demo runs these fetches one after another in one pool:

  k1, k2, k3     200 with Content-Length, 200 chunked, 204: one connection for all three
                 (the pool keeps it after each, and the next request goes out on it);
  br, gzip-br    Content-Encoding: br, and `gzip, br`, made with node's zlib (/usr/bin/node);
  hints          103 Early Hints, then the 200 (the interim response is skipped);
  head           HEAD answered with a Content-Length and no body;
  smuggle        a response with another response's bytes right after it: the first is
                 answered, the connection is not kept (a byte after the response);
  after-smuggle  so on a new connection, and its own response (not the smuggled one);
  drop-next      answered, and the server will close that connection at its next request;
  retry          sent on that connection, which the server closes without a byte: the GET
                 is tried again on a fresh connection, once;
  drop-next-2,   the same with a POST: never tried again (it fails, Http(Truncated));
  post
  conflict       Transfer-Encoding with Content-Length: refused (Http(Malformed));
  close          Connection: close: answered, the connection is not kept;
  after-close    a new connection, which the server closes after it has been idle 0.5 s:
  after-idle     the pool has forgotten it, and opens a new one.

The script checks every line the demo prints (status, length, FNV-1a, and the pool's counts of
connections opened, reused and fetches tried again), every request byte for byte with the
connection it came on, and the number of connections.

Wave 68, then: build/tlskeep.elf (system/fetch/tlskeep) on the same rig, with fetch::spool's
SecurePool against two TLS 1.3 servers here (Python's ssl), at the guest's 10.0.2.2:8453 for
keep.https.test (a leaf whose notAfter is 2030-01-01 12:30:00 UTC) and 10.0.2.2:8454 for
age.https.test, both under one RSA root that the demo fetches over plain HTTP (8093/root.der).
The servers read request after request on each session and count handshakes. The demo gives each
fetch a fixed time on 2030-01-01 and runs:

  t1, t2, t3     three requests on one session (one handshake);
  stray          answered, then the server sends a response's bytes on the idle session before
                 any request: the pool drops the session;
  after-stray    so on a new session (a second handshake), and its own response;
  surplus        a second response right after the first in the session: answered, not kept;
  notify         answered, then close_notify on the idle session: dropped;
  closebody      a body that ends with close_notify: answered, never kept;
  later          ten minutes later: the session is reused (its chain checked again);
  expired        at 12:40, after the leaf's notAfter: the idle session is not used, and the new
                 handshake refuses the certificate (TlsFailed(42));
  a1, a2, a3     age.https.test: a3 two hours later, past the hour a session may live: a new one;
  drop-next,     the server closes the session at the next request: the GET is tried again on
  retry          a new session, once.

The script checks every line (status, length, FNV-1a, and the pool's counts of connections opened,
sessions reused, fetches tried again, sessions kept), every request each TLS server decrypted with
the session it came on, and the number of handshakes. The serial log is build/tlskeep.log.

The serial log is build/keep.log. Exit status 0 on a pass.
"""
import ssl
import gzip
import importlib.util
import os
import re
import socket
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)
sys.path.insert(0, "tests")
import qemulock  # noqa: E402

spec = importlib.util.spec_from_file_location("fetchrig", "tests/fetch.py")
fetchrig = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetchrig)

PORT = 8093
TEXT = b"".join(b"line %04d of a page sent with br\n" % i for i in range(400))


def node_brotli(data):
    js = ("let c=[];process.stdin.on('data',d=>c.push(d));process.stdin.on('end',()=>"
          "process.stdout.write(require('zlib').brotliCompressSync(Buffer.concat(c))))")
    return subprocess.run(["/usr/bin/node", "-e", js], input=data, capture_output=True, check=True).stdout


BR = node_brotli(TEXT)
GZ_BR = node_brotli(gzip.compress(TEXT, mtime=0))
K1 = bytes((i * 7) % 251 for i in range(300))
K2 = bytes((i * 11 + 3) % 256 for i in range(3000))


def response(status, body, extra=b""):
    return b"HTTP/1.1 %s\r\nContent-Length: %d\r\n%s\r\n" % (status, len(body), extra) + body


def chunked(body, size):
    out = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
    for i in range(0, len(body), size):
        piece = body[i:i + size]
        out += b"%x\r\n" % len(piece) + piece + b"\r\n"
    return out + b"0\r\n\r\n"


class Server:
    """HTTP/1.1 with persistent connections on 127.0.0.1 at a free port, for 10.0.2.2:PORT."""

    def __init__(self):
        self.sock, self.port = qemulock.tcp_listener()
        self.requests = []   # (connection number, request bytes)
        self.conns = 0
        self.extra = {}      # path -> response bytes (wave 68: /root.der)
        self.lock = threading.Lock()
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with self.lock:
                self.conns += 1
                n = self.conns
            threading.Thread(target=self.serve, args=(conn, n), daemon=True).start()

    def read_request(self, conn, data, idle):
        """One request (head and Content-Length body) from conn after the bytes `data`; None at
        the end of the connection (or after `idle` seconds without a byte, if given)."""
        conn.settimeout(idle if idle else 60)
        try:
            while b"\r\n\r\n" not in data:
                more = conn.recv(4096)
                if not more:
                    return None, b""
                data += more
            head, _, rest = data.partition(b"\r\n\r\n")
            m = re.search(rb"\r\ncontent-length: *(\d+)", head, re.I)
            n = int(m.group(1)) if m else 0
            while len(rest) < n:
                more = conn.recv(4096)
                if not more:
                    return None, b""
                rest += more
            return head + b"\r\n\r\n" + rest[:n], rest[n:]
        except socket.timeout:
            return None, b""

    def serve(self, conn, n):
        data = b""
        drop_next = False
        idle = None
        try:
            while True:
                req, data = self.read_request(conn, data, idle)
                if req is None:
                    break
                with self.lock:
                    self.requests.append((n, req))
                if drop_next:
                    break   # close without a byte of a response
                parts = req.split(b" ")
                method, path = parts[0], parts[1].decode()
                out, close = b"", False
                if path == "/k1":
                    out = response(b"200 OK", K1)
                elif path == "/k2":
                    out = chunked(K2, 700)
                elif path == "/k3":
                    out = b"HTTP/1.1 204 No Content\r\n\r\n"
                elif path == "/br":
                    out = response(b"200 OK", BR, b"Content-Encoding: br\r\n")
                elif path == "/gzip-br":
                    out = response(b"200 OK", GZ_BR, b"Content-Encoding: gzip, br\r\n")
                elif path == "/hints":
                    out = (b"HTTP/1.1 103 Early Hints\r\nLink: </s.css>; rel=preload\r\n\r\n"
                           + response(b"200 OK", b"hinted"))
                elif path == "/head" and method == b"HEAD":
                    out = b"HTTP/1.1 200 OK\r\nContent-Length: 1234\r\n\r\n"
                elif path == "/smuggle":
                    out = response(b"200 OK", b"fine") + response(b"200 OK", b"evil")
                elif path == "/after-smuggle":
                    out = response(b"200 OK", b"after")
                elif path == "/drop-next":
                    out = response(b"200 OK", b"drop")
                    drop_next = True
                elif path == "/retry":
                    out = response(b"200 OK", b"retried")
                elif path == "/conflict":
                    out = (b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\nTransfer-Encoding: chunked\r\n\r\n"
                           b"3\r\nabc\r\n0\r\n\r\n")
                    close = True
                elif path == "/close":
                    out = response(b"200 OK", b"closing", b"Connection: close\r\n")
                    close = True
                elif path == "/after-close":
                    out = response(b"200 OK", b"idle soon")
                    idle = 0.5
                elif path == "/after-idle":
                    out = response(b"200 OK", b"fresh")
                elif path in self.extra:
                    out = self.extra[path]
                else:
                    out = response(b"404 Not Found", b"")
                conn.sendall(out)
                if close:
                    break
        except OSError:
            pass
        finally:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            conn.close()

    def close(self):
        self.sock.close()


def get(path, method=b"GET"):
    return (b"%s %s HTTP/1.1\r\nHost: 10.0.2.2\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n"
            % (method, path))


POST = (b"POST /post HTTP/1.1\r\nHost: 10.0.2.2\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n"
        b"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: 3\r\n\r\nx=1")

# (name, (status, body) or error, (opened, reused, retried))
EXPECT = [
    ("k1", (200, K1), (1, 0, 0)),
    ("k2", (200, K2), (1, 1, 0)),
    ("k3", (204, b""), (1, 2, 0)),
    ("br", (200, TEXT), (1, 3, 0)),
    ("gzip-br", (200, TEXT), (1, 4, 0)),
    ("hints", (200, b"hinted"), (1, 5, 0)),
    ("head", (200, b""), (1, 6, 0)),
    ("smuggle", (200, b"fine"), (1, 7, 0)),
    ("after-smuggle", (200, b"after"), (2, 7, 0)),
    ("drop-next", (200, b"drop"), (2, 8, 0)),
    ("retry", (200, b"retried"), (3, 9, 1)),
    ("drop-next-2", (200, b"drop"), (3, 10, 1)),
    ("post", "Http(Truncated)", (3, 11, 1)),
    ("conflict", "Http(Malformed)", (4, 11, 1)),
    ("close", (200, b"closing"), (5, 11, 1)),
    ("after-close", (200, b"idle soon"), (6, 11, 1)),
    ("after-idle", (200, b"fresh"), (7, 11, 1)),
]

# (connection number, request), in order.
REQUESTS = [
    (1, get(b"/k1")), (1, get(b"/k2")), (1, get(b"/k3")), (1, get(b"/br")), (1, get(b"/gzip-br")),
    (1, get(b"/hints")), (1, get(b"/head", b"HEAD")), (1, get(b"/smuggle")),
    (2, get(b"/after-smuggle")), (2, get(b"/drop-next")), (2, get(b"/retry")),
    (3, get(b"/retry")), (3, get(b"/drop-next")), (3, POST),
    (4, get(b"/conflict")), (5, get(b"/close")), (6, get(b"/after-close")), (7, get(b"/after-idle")),
]


def boot(elf, log_path, ports, done_line, limit):
    """Boots the nucleus with program `elf` on the rig (the relay remapping `ports`), until a line
    starting with `done_line` or the program's exit; returns (lines, ok, cleanup)."""
    stop = threading.Event()
    counts = {"dropped": 0}
    dns = fetchrig.Dns()
    card_sock, card_our = fetchrig.free_udp()
    hub_sock, hub_our = fetchrig.free_udp()
    card_qemu, hub_qemu = fetchrig.free_port(), fetchrig.free_port()
    net = ["-netdev", "dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (card_qemu, card_our),
           "-netdev", "user,id=u0", "-netdev", "hubport,id=h0,hubid=1,netdev=u0",
           "-netdev", "dgram,id=d1,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (hub_qemu, hub_our),
           "-netdev", "hubport,id=h1,hubid=1,netdev=d1"]
    relayer = threading.Thread(target=fetchrig.relay, daemon=True,
                               args=(card_sock, hub_sock, ("127.0.0.1", card_qemu), ("127.0.0.1", hub_qemu),
                                     stop, counts, dns, False, ports))
    relayer.start()
    cmd = ["timeout", str(limit + 20), "qemu-system-x86_64", "-cpu", "max", "-smp", "1", "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", elf]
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
            if line.startswith(done_line) or "exited with status" in line:
                done.set()
        done.set()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    ok = done.wait(limit)
    time.sleep(0.5)

    def cleanup():
        qemu.terminate()
        try:
            qemu.wait(10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()
        stop.set()
        relayer.join(2)
        reader.join(5)
        log.close()
    return lines, ok, cleanup


# ---- Wave 68: TLS sessions kept (build/tlskeep.elf)

TLS_KEEP, TLS_AGE = 8453, 8454
CERTS = "build/tlskeep-certs"
T1 = bytes((i * 13 + 1) % 251 for i in range(500))
T2 = bytes((i * 3 + 7) % 256 for i in range(5000))
CLOSE_BODY = bytes((i * 5 + 2) % 256 for i in range(2000))


def sh(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_certs():
    """An RSA root and intermediate (valid 2029 to 2031) and two leaves under them: keep.https.test,
    valid until 2030-01-01 12:30:00 UTC, and age.https.test, valid until 2031."""
    os.makedirs(CERTS, exist_ok=True)
    ca_ext = "basicConstraints=critical,CA:TRUE,pathlen:%d\nkeyUsage=critical,keyCertSign,cRLSign\n"
    leaf_ext = "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nsubjectAltName=DNS:%s\n"
    serial = [0]

    def cert(name, subj, issuer, ext, until):
        p = os.path.join(CERTS, name)
        sh("openssl", "req", "-new", "-newkey", "rsa:2048", "-keyout", p + ".key", "-out", p + ".csr", "-nodes",
           "-subj", subj)
        with open(p + ".ext", "w") as f:
            f.write(ext)
        serial[0] += 1
        sign = ["-key", p + ".key"] if issuer is None else \
            ["-CA", os.path.join(CERTS, issuer + ".pem"), "-CAkey", os.path.join(CERTS, issuer + ".key")]
        sh("openssl", "x509", "-req", "-in", p + ".csr", *sign, "-out", p + ".pem", "-extfile", p + ".ext",
           "-sha256", "-set_serial", str(serial[0]), "-not_before", "20290101000000Z", "-not_after", until)

    cert("root", "/O=Rattle Keep Test/CN=Keep Root", None, ca_ext % 1, "20310101000000Z")
    cert("inter", "/O=Rattle Keep Test/CN=Keep Intermediate", "root", ca_ext % 0, "20310101000000Z")
    cert("keep", "/O=Rattle Keep Test/CN=keep.https.test", "inter", leaf_ext % "keep.https.test", "20300101123000Z")
    cert("age", "/O=Rattle Keep Test/CN=age.https.test", "inter", leaf_ext % "age.https.test", "20310101000000Z")
    sh("openssl", "x509", "-in", os.path.join(CERTS, "root.pem"), "-outform", "der", "-out",
       os.path.join(CERTS, "root.der"))
    with open(os.path.join(CERTS, "root.der"), "rb") as f:
        der = f.read()
    chains = {}
    for name in ("keep", "age"):
        path = os.path.join(CERTS, name + "-chain.pem")
        with open(path, "w") as out:
            for part in (name, "inter"):
                with open(os.path.join(CERTS, part + ".pem")) as f:
                    out.write(f.read())
        chains[name] = (path, os.path.join(CERTS, name + ".key"))
    return der, chains


class TlsKeep:
    """A TLS 1.3 server with persistent sessions for the guest's 10.0.2.2:port, on 127.0.0.1 at a
    free port: counts handshakes (sessions), records each decrypted request with its session."""

    def __init__(self, chain, key):
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        self.ctx.load_cert_chain(chain, key)
        self.sock, self.port = qemulock.tcp_listener()
        self.lock = threading.Lock()
        self.attempts = 0     # TCP connections, each a handshake attempt
        self.sessions = 0     # handshakes completed
        self.failures = []
        self.requests = []    # (session number, request bytes)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                raw, _ = self.sock.accept()
            except OSError:
                return
            with self.lock:
                self.attempts += 1
            threading.Thread(target=self.serve, args=(raw,), daemon=True).start()

    def read_request(self, conn, data):
        while b"\r\n\r\n" not in data:
            more = conn.recv(4096)
            if not more:
                return None, b""
            data += more
        head, _, rest = data.partition(b"\r\n\r\n")
        return head + b"\r\n\r\n", rest

    def serve(self, raw):
        raw.settimeout(150)
        try:
            conn = self.ctx.wrap_socket(raw, server_side=True)
        except (ssl.SSLError, OSError) as e:
            with self.lock:
                self.failures.append(str(e))
            raw.close()
            return
        with self.lock:
            self.sessions += 1
            n = self.sessions
        data = b""
        drop_next = False
        try:
            while True:
                req, data = self.read_request(conn, data)
                if req is None:
                    break
                with self.lock:
                    self.requests.append((n, req))
                if drop_next:
                    break   # close without close_notify and without a byte of a response
                path = req.split(b" ")[1].decode()
                if path == "/t1":
                    conn.sendall(response(b"200 OK", T1))
                elif path == "/t2":
                    conn.sendall(chunked(T2, 1000))
                elif path == "/t3":
                    conn.sendall(b"HTTP/1.1 204 No Content\r\n\r\n")
                elif path == "/stray":
                    conn.sendall(response(b"200 OK", b"stray"))
                    time.sleep(0.3)
                    conn.sendall(response(b"200 OK", b"not asked for"))
                elif path == "/surplus":
                    conn.sendall(response(b"200 OK", b"fine") + response(b"200 OK", b"evil"))
                elif path == "/notify":
                    conn.sendall(response(b"200 OK", b"notify"))
                    time.sleep(0.3)
                    conn = conn.unwrap()
                    break
                elif path == "/closebody":
                    conn.sendall(b"HTTP/1.1 200 OK\r\n\r\n" + CLOSE_BODY)
                    conn = conn.unwrap()
                    break
                elif path == "/drop-next":
                    conn.sendall(response(b"200 OK", b"drop"))
                    drop_next = True
                else:
                    conn.sendall(response(b"200 OK", path[1:].encode()))
        except (ssl.SSLError, OSError):
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def close(self):
        self.sock.close()


def tls_get(path, host):
    return (b"GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate, br\r\n\r\n"
            % (path, host))


# (name, (status, body) or error, (opened, reused, retried, kept))
TLS_EXPECT = [
    ("t1", (200, T1), (1, 0, 0, 1)),
    ("t2", (200, T2), (1, 1, 0, 2)),
    ("t3", (204, b""), (1, 2, 0, 3)),
    ("stray", (200, b"stray"), (1, 3, 0, 4)),
    ("after-stray", (200, b"after-stray"), (2, 3, 0, 5)),
    ("surplus", (200, b"fine"), (2, 4, 0, 5)),
    ("after-surplus", (200, b"after-surplus"), (3, 4, 0, 6)),
    ("notify", (200, b"notify"), (3, 5, 0, 7)),
    ("after-notify", (200, b"after-notify"), (4, 5, 0, 8)),
    ("closebody", (200, CLOSE_BODY), (4, 6, 0, 8)),
    ("after-closebody", (200, b"after-closebody"), (5, 6, 0, 9)),
    ("later", (200, b"later"), (5, 7, 0, 10)),
    ("expired", "TlsFailed(42)", (6, 7, 0, 10)),
    ("a1", (200, b"a1"), (7, 7, 0, 11)),
    ("a2", (200, b"a2"), (7, 8, 0, 12)),
    ("a3", (200, b"a3"), (8, 8, 0, 13)),
    ("drop-next", (200, b"drop"), (8, 9, 0, 14)),
    ("retry", (200, b"retry"), (9, 10, 1, 15)),
]

K = b"keep.https.test"
A = b"age.https.test"
# Per server: (session number, request), in order; the number of handshake attempts.
TLS_REQUESTS = {
    TLS_KEEP: ([(1, tls_get(b"/t1", K)), (1, tls_get(b"/t2", K)), (1, tls_get(b"/t3", K)), (1, tls_get(b"/stray", K)),
                (2, tls_get(b"/after-stray", K)), (2, tls_get(b"/surplus", K)),
                (3, tls_get(b"/after-surplus", K)), (3, tls_get(b"/notify", K)),
                (4, tls_get(b"/after-notify", K)), (4, tls_get(b"/closebody", K)),
                (5, tls_get(b"/after-closebody", K)), (5, tls_get(b"/later", K))], 6),
    TLS_AGE: ([(1, tls_get(b"/a1", A)), (1, tls_get(b"/a2", A)),
               (2, tls_get(b"/a3", A)), (2, tls_get(b"/drop-next", A)), (2, tls_get(b"/retry", A)),
               (3, tls_get(b"/retry", A))], 3),
}


def tls_phase():
    der, chains = make_certs()
    fetchrig.NAMES = {"keep.https.test": bytes([10, 0, 2, 2]), "age.https.test": bytes([10, 0, 2, 2])}
    plain = Server()
    plain.extra["/root.der"] = response(b"200 OK", der)
    servers = {TLS_KEEP: TlsKeep(*chains["keep"]), TLS_AGE: TlsKeep(*chains["age"])}
    ports = {PORT: plain.port, TLS_KEEP: servers[TLS_KEEP].port, TLS_AGE: servers[TLS_AGE].port}
    lines, finished, cleanup = boot("build/tlskeep.elf", "build/tlskeep.log", ports, "tlskeep: done", 900)
    ok = True
    try:
        if not finished:
            print("FAIL tlskeep: no 'tlskeep: done' within 900 s (log: build/tlskeep.log)")
            sys.stdout.writelines(lines[-15:])
            ok = False
        expect = [("root", (200, der), (0, 0, 0, 0))] + TLS_EXPECT
        for name, want, pool in expect:
            head = "tlskeep: %s: " % name
            got = [l for l in lines if l.startswith(head)]
            if len(got) != 1:
                print("FAIL tlskeep: %d lines for %s" % (len(got), name))
                ok = False
                continue
            line = got[0].strip()
            print("  " + line)
            if isinstance(want, str):
                exp = head + "failed " + want
            else:
                status, body = want
                exp = head + "status %d, %d bytes, fnv1a %08x" % (status, len(body), fetchrig.fnv1a(body))
            exp += "; opened %d, reused %d, retried %d, kept %d" % pool
            if line != exp:
                print("FAIL tlskeep: %s\n    got  %s\n    want %s" % (name, line, exp))
                ok = False
        for port, (want, attempts) in TLS_REQUESTS.items():
            srv = servers[port]
            with srv.lock:
                got = list(srv.requests)
                tries, sessions, failures = srv.attempts, srv.sessions, list(srv.failures)
            if got != want:
                print("FAIL tlskeep: the requests to %d differ" % port)
                for i in range(max(len(got), len(want))):
                    a = got[i] if i < len(got) else None
                    b = want[i] if i < len(want) else None
                    if a != b:
                        print("  request %d: got %r, want %r" % (i, a, b))
                ok = False
            else:
                print("  ok: %d: %d requests on %d sessions (%d handshakes attempted), each as expected"
                      % (port, len(want), sessions, tries))
            if tries != attempts:
                print("FAIL tlskeep: %d: %d handshakes attempted, expected %d (failures %r)" % (port, tries, attempts, failures))
                ok = False
        if not any("exited with status 0" in l for l in lines):
            print("FAIL tlskeep: the demo did not exit with status 0")
            ok = False
    finally:
        cleanup()
        plain.close()
        for srv in servers.values():
            srv.close()
    print("PASS tlskeep" if ok else "FAIL tlskeep (log: build/tlskeep.log)")
    return ok


def main():
    qemulock.hold()
    ok = plain_phase()
    if os.environ.get("KEEP_TLS", "1") != "0":
        ok = tls_phase() and ok
    return 0 if ok else 1


def plain_phase():
    log_path = "build/keep.log"
    server = Server()
    stop = threading.Event()
    counts = {"dropped": 0}
    dns = fetchrig.Dns()
    card_sock, card_our = fetchrig.free_udp()
    hub_sock, hub_our = fetchrig.free_udp()
    card_qemu, hub_qemu = fetchrig.free_port(), fetchrig.free_port()
    net = ["-netdev", "dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (card_qemu, card_our),
           "-netdev", "user,id=u0", "-netdev", "hubport,id=h0,hubid=1,netdev=u0",
           "-netdev", "dgram,id=d1,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (hub_qemu, hub_our),
           "-netdev", "hubport,id=h1,hubid=1,netdev=d1"]
    relayer = threading.Thread(target=fetchrig.relay, daemon=True,
                               args=(card_sock, hub_sock, ("127.0.0.1", card_qemu), ("127.0.0.1", hub_qemu),
                                     stop, counts, dns, False, {PORT: server.port}))
    relayer.start()
    cmd = ["timeout", "260", "qemu-system-x86_64", "-cpu", "max", "-smp", "1", "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/keep.elf"]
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
            if line.startswith("keep: done") or "exited with status" in line:
                done.set()
        done.set()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    ok = True
    try:
        if not done.wait(240):
            print("FAIL keep: no 'keep: done' within 240 s (log: %s)" % log_path)
            sys.stdout.writelines(lines[-15:])
            ok = False
        time.sleep(0.5)
        for name, want, pool in EXPECT:
            head = "keep: %s: " % name
            got = [l for l in lines if l.startswith(head)]
            if len(got) != 1:
                print("FAIL keep: %d lines for %s" % (len(got), name))
                ok = False
                continue
            line = got[0].strip()
            print("  " + line)
            if isinstance(want, str):
                expect = head + "failed " + want
            else:
                status, body = want
                expect = head + "status %d, %d bytes, fnv1a %08x" % (status, len(body), fetchrig.fnv1a(body))
            expect += "; opened %d, reused %d, retried %d" % pool
            if line != expect:
                print("FAIL keep: %s\n    got  %s\n    want %s" % (name, line, expect))
                ok = False
        with server.lock:
            got_requests = list(server.requests)
            conns = server.conns
        if got_requests != REQUESTS:
            print("FAIL keep: the requests differ")
            for i in range(max(len(got_requests), len(REQUESTS))):
                a = got_requests[i] if i < len(got_requests) else None
                b = REQUESTS[i] if i < len(REQUESTS) else None
                if a != b:
                    print("  request %d: got %r, want %r" % (i, a, b))
            ok = False
        else:
            print("  ok: %d requests on %d connections, each as expected" % (len(REQUESTS), conns))
        if conns != 7:
            print("FAIL keep: %d connections, expected 7" % conns)
            ok = False
        if not any("exited with status 0" in l for l in lines):
            print("FAIL keep: the demo did not exit with status 0")
            ok = False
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
        server.close()
        log.close()
    print("PASS keep" if ok else "FAIL keep (log: %s)" % log_path)
    return ok


if __name__ == "__main__":
    sys.exit(main())
