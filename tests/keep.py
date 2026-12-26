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

The serial log is build/keep.log. Exit status 0 on a pass.
"""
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


def main():
    log_path = "build/keep.log"
    qemulock.hold()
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
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
