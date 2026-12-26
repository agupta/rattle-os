#!/usr/bin/env python3
"""The HTTP client (system/fetch, wave 40) through the browser's scripts (system/nav, dom's fetch
and XMLHttpRequest), on the nucleus, driven over QMP like tests/cookies.py.

The rig of tests/web.py (its relay, DNS answers, disk and QEMU line), with a server of its own at
the guest's 10.0.2.2:8092 that serves /h/page.html and the resources its script asks for. The
script makes its requests one after another (each waits for the answer before the next) and logs
each result with console.log; the browser writes those lines on the serial log as "web: console:
...". The script checks every line, and the server's requests byte for byte, in order.

Requests (item 1): a PUT with a JSON body, its own Content-Type and two other headers; a DELETE
without a body; a PATCH with a text body and no type (text/plain;charset=UTF-8); a POST through
XMLHttpRequest with setRequestHeader; a GET with Accept; fetches that set Cookie, Host or a Sec-
header, refused by the browser (a TypeError, no request).
Responses (item 2): a chunked body; a gzip body; a deflate (zlib) body; chunked and gzip together;
a body cut short of its Content-Length (the server closes: a TypeError, never a short body); a
chunked body cut before its last chunk (the same); a 204.
Redirects (item 3): a chain 302, 301, 307 to a final page; a loop (refused after five hops, the
server sees six requests); a POST answered by a 303 (the GET that follows has no body).
Cache (item 4): a response with max-age is answered again from the cache (no request); one with
no-cache and an ETag is asked for again with If-None-Match, and the server's 304 gives the stored
body; one with only Last-Modified the same with If-Modified-Since; no-store and Vary: Cookie are
fetched each time.
"""
import gzip, importlib.util, os, re, socket, subprocess, sys, threading, time, zlib
sys.dont_write_bytecode = True

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)
spec = importlib.util.spec_from_file_location("webrig", "tests/web.py")
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)

SITE = web.SITE
HOST = b"Host: www.web.test\r\n"
UA = b"User-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n"

PAGE = b"""<!DOCTYPE html><html><head><title>HTTP client</title></head><body>
<p id="p">Running.</p>
<script>
function log(s) { console.log(s); }
function short(t) { return t.length > 40 ? t.length + " " + t.substring(0, 20) + "..." + t.substring(t.length - 10) : t; }
function text(r) { return r.text().then(function (t) { return r.status + " " + short(t); }); }
function fails(e) { return "failed " + e.name; }
var steps = [
  function () { return fetch("/h/echo", { method: "PUT", body: '{"a":1}', headers: { "Content-Type": "application/json", "X-Test": "yes", "Accept": "text/plain" } }).then(text); },
  function () { return fetch("/h/echo", { method: "DELETE" }).then(text); },
  function () { return fetch("/h/echo", { method: "PATCH", body: "x=1" }).then(text); },
  function () { return new Promise(function (res) {
    var x = new XMLHttpRequest();
    x.open("POST", "/h/echo");
    x.setRequestHeader("X-Req", "xhr");
    x.setRequestHeader("Content-Type", "text/csv");
    x.onload = function () { res(x.status + " " + x.responseText); };
    x.onerror = function () { res("xhr failed"); };
    x.send("a,b");
  }); },
  function () { return fetch("/h/echo", { headers: { "Accept": "application/json" } }).then(text); },
  function () { return fetch("/h/echo", { headers: { "Cookie": "a=b" } }).then(text, fails); },
  function () { return fetch("/h/echo", { headers: { "host": "evil.test" } }).then(text, fails); },
  function () { return fetch("/h/echo", { headers: { "Sec-Fetch-Mode": "cors" } }).then(text, fails); },
  function () { return fetch("/h/chunked").then(text); },
  function () { return fetch("/h/gzip").then(text); },
  function () { return fetch("/h/deflate").then(text); },
  function () { return fetch("/h/chunked-gzip").then(text); },
  function () { return fetch("/h/short").then(text, fails); },
  function () { return fetch("/h/chunked-short").then(text, fails); },
  function () { return fetch("/h/empty").then(text); },
  function () { return fetch("/h/r1").then(function (r) { return r.text().then(function (t) { return r.status + " " + t + " at " + r.url; }); }); },
  function () { return fetch("/h/loop").then(text, fails); },
  function () { return fetch("/h/r303", { method: "POST", body: "p=1" }).then(text); },
  function () { return fetch("/h/c-age").then(text); },
  function () { return fetch("/h/c-age").then(text); },
  function () { return fetch("/h/c-etag").then(text); },
  function () { return fetch("/h/c-etag").then(text); },
  function () { return fetch("/h/c-mod").then(text); },
  function () { return fetch("/h/c-mod").then(text); },
  function () { return fetch("/h/c-nostore").then(text); },
  function () { return fetch("/h/c-nostore").then(text); },
  function () { return fetch("/h/c-vary").then(text); },
  function () { return fetch("/h/c-vary").then(text); }
];
function next(i) {
  if (i >= steps.length) { log("h done"); return; }
  steps[i]().then(function (s) { log("h " + i + ": " + s); next(i + 1); }, function (e) { log("h " + i + ": error " + e); next(i + 1); });
}
next(0);
</script></body></html>
"""

TEXT = b"The quick brown fox jumps over the lazy dog. " * 40   # 1800 bytes


def chunked(body, size, last=True):
    out = b""
    for i in range(0, len(body), size):
        part = body[i:i + size]
        out += b"%x\r\n" % len(part) + part + b"\r\n"
    return out + (b"0\r\n\r\n" if last else b"")


def answer(status, body, extra=b"", ctype=b"text/plain"):
    return b"HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %d\r\n%s\r\n" % (status, ctype, len(body), extra) + body


MODIFIED = b"Thu, 01 Jan 2026 00:00:00 GMT"


def respond(method, path, body, head=b""):
    """The bytes to send for a request, and whether to close at once (a cut body)."""
    if path == "/h/c-age":
        return answer(b"200 OK", b"age", b"Cache-Control: max-age=600\r\n"), False
    if path == "/h/c-etag":
        if b'\r\nIf-None-Match: "v1"\r\n' in head:
            return b'HTTP/1.1 304 Not Modified\r\nETag: "v1"\r\n\r\n', False
        return answer(b"200 OK", b"etag", b'Cache-Control: no-cache\r\nETag: "v1"\r\n'), False
    if path == "/h/c-mod":
        if b"\r\nIf-Modified-Since: " + MODIFIED + b"\r\n" in head:
            return b"HTTP/1.1 304 Not Modified\r\n\r\n", False
        return answer(b"200 OK", b"mod", b"Last-Modified: " + MODIFIED + b"\r\n"), False
    if path == "/h/c-nostore":
        return answer(b"200 OK", b"nostore", b"Cache-Control: no-store, max-age=600\r\n"), False
    if path == "/h/c-vary":
        return answer(b"200 OK", b"vary", b"Cache-Control: max-age=600\r\nVary: Cookie\r\n"), False
    if path == "/h/page.html":
        return answer(b"200 OK", PAGE, ctype=b"text/html"), False
    if path == "/h/echo":
        return answer(b"200 OK", b"%s %d" % (method, len(body))), False
    if path == "/h/chunked":
        return b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n" + chunked(TEXT, 333), False
    if path == "/h/gzip":
        z = gzip.compress(TEXT, mtime=0)
        return answer(b"200 OK", z, b"Content-Encoding: gzip\r\n"), False
    if path == "/h/deflate":
        z = zlib.compress(TEXT)
        return answer(b"200 OK", z, b"Content-Encoding: deflate\r\n"), False
    if path == "/h/chunked-gzip":
        z = gzip.compress(TEXT, mtime=0)
        return (b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Encoding: gzip\r\nTransfer-Encoding: chunked\r\n\r\n"
                + chunked(z, 100)), False
    if path == "/h/short":
        return b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 100\r\n\r\n" + TEXT[:50], True
    if path == "/h/chunked-short":
        return b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n" + chunked(TEXT[:600], 200, False), True
    if path == "/h/empty":
        return b"HTTP/1.1 204 No Content\r\n\r\n", False
    if path == "/h/r1":
        return answer(b"302 Found", b"", b"Location: %s/h/r2\r\n" % SITE.encode()), False
    if path == "/h/r2":
        return answer(b"301 Moved Permanently", b"", b"Location: %s/h/r3\r\n" % SITE.encode()), False
    if path == "/h/r3":
        return answer(b"307 Temporary Redirect", b"", b"Location: %s/h/final\r\n" % SITE.encode()), False
    if path == "/h/final":
        return answer(b"200 OK", b"final"), False
    if path == "/h/loop":
        return answer(b"302 Found", b"", b"Location: %s/h/loop\r\n" % SITE.encode()), False
    if path == "/h/r303":
        return answer(b"303 See Other", b"", b"Location: %s/h/final\r\n" % SITE.encode()), False
    return answer(b"404 Not Found", b"none"), False


class Server:
    """HTTP/1.1 at the guest's 10.0.2.2:8092, on 127.0.0.1 at a free port; logs every request
    (head and body) in order."""

    def __init__(self):
        self.sock, self.port = web.qemulock.tcp_listener()
        self.requests = []
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        conn.settimeout(60)
        data = b""
        try:
            while b"\r\n\r\n" not in data:
                more = conn.recv(4096)
                if not more:
                    break
                data += more
            head, _, rest = data.partition(b"\r\n\r\n")
            m = re.search(rb"\r\ncontent-length: *(\d+)", head, re.I)
            while m and len(rest) < int(m.group(1)):
                more = conn.recv(4096)
                if not more:
                    break
                rest += more
                data += more
            self.requests.append(data)
            parts = data.split(b" ")
            method = parts[0] if parts else b""
            path = parts[1].decode() if len(parts) >= 2 else ""
            out, cut = respond(method, path, rest, head + b"\r\n")
            conn.sendall(out)
            if cut:
                conn.shutdown(socket.SHUT_RDWR)
                return
            while conn.recv(4096):
                pass
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self.sock.close()


def get(path, extra=b""):
    return b"GET %s HTTP/1.1\r\n%s%s%s\r\n" % (path, HOST, UA, extra)


def with_body(method, path, ctype, body, extra=b""):
    return (b"%s %s HTTP/1.1\r\n%s%sContent-Type: %s\r\nContent-Length: %d\r\n%s\r\n%s"
            % (method, path, HOST, UA, ctype, len(body), extra, body))


REQUESTS = [
    get(b"/h/page.html"),
    with_body(b"PUT", b"/h/echo", b"application/json", b'{"a":1}', b"X-Test: yes\r\nAccept: text/plain\r\n"),
    b"DELETE /h/echo HTTP/1.1\r\n" + HOST + UA + b"\r\n",
    with_body(b"PATCH", b"/h/echo", b"text/plain;charset=UTF-8", b"x=1"),
    with_body(b"POST", b"/h/echo", b"text/csv", b"a,b", b"X-Req: xhr\r\n"),
    get(b"/h/echo", b"Accept: application/json\r\n"),
    get(b"/h/chunked"), get(b"/h/gzip"), get(b"/h/deflate"), get(b"/h/chunked-gzip"),
    get(b"/h/short"), get(b"/h/chunked-short"), get(b"/h/empty"),
    get(b"/h/r1"), get(b"/h/r2"), get(b"/h/r3"), get(b"/h/final"),
] + [get(b"/h/loop")] * 6 + [
    with_body(b"POST", b"/h/r303", b"text/plain;charset=UTF-8", b"p=1"), get(b"/h/final"),
    get(b"/h/c-age"),
    get(b"/h/c-etag"), get(b"/h/c-etag", b'If-None-Match: "v1"\r\n'),
    get(b"/h/c-mod"), get(b"/h/c-mod", b"If-Modified-Since: " + MODIFIED + b"\r\n"),
    get(b"/h/c-nostore"), get(b"/h/c-nostore"), get(b"/h/c-vary"), get(b"/h/c-vary"),
]

T = "%d %s...%s" % (len(TEXT), TEXT[:20].decode(), TEXT[-10:].decode())
CONSOLE = [
    "h 0: 200 PUT 7",
    "h 1: 200 DELETE 0",
    "h 2: 200 PATCH 3",
    "h 3: 200 POST 3",
    "h 4: 200 GET 0",
    "h 5: failed TypeError",
    "h 6: failed TypeError",
    "h 7: failed TypeError",
    "h 8: 200 " + T,
    "h 9: 200 " + T,
    "h 10: 200 " + T,
    "h 11: 200 " + T,
    "h 12: failed TypeError",
    "h 13: failed TypeError",
    "h 14: 204 ",
    "h 15: 200 final at %s/h/final" % SITE,
    "h 16: failed TypeError",
    "h 17: 200 final",
    "h 18: 200 age",
    "h 19: 200 age",
    "h 20: 200 etag",
    "h 21: 200 etag",
    "h 22: 200 mod",
    "h 23: 200 mod",
    "h 24: 200 nostore",
    "h 25: 200 nostore",
    "h 26: 200 vary",
    "h 27: 200 vary",
    "h done",
]


def main():
    log_path = "build/http.log"
    disk = "build/http-disk.img"
    web.qemulock.hold()
    ders, chains = web.tlsrig.make_certs()
    web.disk_image(disk, [web.STORE_DOC, web.ANCHOR_TAG + ders["rroot"], web.ANCHOR_TAG + ders["eroot"]])
    server = Server()
    stop = threading.Event()
    counts = {"dropped": 0}
    dns = web.fetchrig.Dns()
    card_sock, card_our = web.fetchrig.free_udp()
    hub_sock, hub_our = web.fetchrig.free_udp()
    card_qemu, hub_qemu = web.fetchrig.free_port(), web.fetchrig.free_port()
    net = ["-netdev", "dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (card_qemu, card_our),
           "-netdev", "user,id=u0", "-netdev", "hubport,id=h0,hubid=1,netdev=u0",
           "-netdev", "dgram,id=d1,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (hub_qemu, hub_our),
           "-netdev", "hubport,id=h1,hubid=1,netdev=d1"]
    relayer = threading.Thread(target=web.fetchrig.relay, daemon=True,
                               args=(card_sock, hub_sock, ("127.0.0.1", card_qemu), ("127.0.0.1", hub_qemu),
                                     stop, counts, dns, False, {web.PORT: server.port}))
    relayer.start()
    sock = "build/http.qmp"
    cmd = ["timeout", "600", "qemu-system-x86_64", "-cpu", "max", "-smp", "1", "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none", "-vga", "std",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4", "-qmp", "unix:%s,server=on,wait=off" % sock,
           "-drive", "file=%s,format=raw,if=none,id=d0" % disk, "-device", "virtio-blk-pci,drive=d0,disable-modern=on"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/web.elf"]
    log = open(log_path, "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            pass_fds=web.qemulock.pass_fds())
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace")
            lines.append(line)
            log.write(line)
            log.flush()

    threading.Thread(target=read_serial, daemon=True).start()
    ok = web.wait(lines, "web: ready\n", 90)
    try:
        if ok:
            web.qmp(sock, "keys", *(["g"] + web.typed(SITE + "/h/page.html") + ["ret"]))
            ok = web.wait(lines, "web: console: h done\n", 300)
        if ok:
            web.qmp(sock, "keys", "q")
            web.wait(lines, "web: bye\n", 30)
        time.sleep(1)
    finally:
        qemu.terminate()
        try:
            qemu.wait(10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()
        stop.set()
        relayer.join(2)
        server.close()
        log.close()
    if not ok:
        sys.stdout.writelines(lines[-15:])
    text = "".join(lines).replace("\r", "")
    got = [l[len("web: console: "):] for l in text.split("\n") if l.startswith("web: console: h ")]
    checks = [
        (got == CONSOLE, "the script's %d lines" % len(CONSOLE)),
        (server.requests == REQUESTS, "the server's requests, in order: %d" % len(REQUESTS)),
        ("process 1 (build/web.elf) exited with status 0" in text, "the program exited with status 0"),
    ]
    for good, what in checks:
        print(("  ok: " if good else "FAIL http: ") + what)
        ok = ok and good
    if got != CONSOLE:
        for i in range(max(len(got), len(CONSOLE))):
            a = got[i] if i < len(got) else None
            b = CONSOLE[i] if i < len(CONSOLE) else None
            if a != b:
                print("  line %d: got %r, want %r" % (i, (a or "")[:120], (b or "")[:120]))
    if server.requests != REQUESTS:
        for i in range(max(len(server.requests), len(REQUESTS))):
            a = server.requests[i] if i < len(server.requests) else None
            b = REQUESTS[i] if i < len(REQUESTS) else None
            if a != b:
                print("  request %d: got %r, want %r" % (i, a, b))
    print("PASS http" if ok else "FAIL http (log: %s)" % log_path)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
