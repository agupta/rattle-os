#!/usr/bin/env python3
"""The fetch demo on the nucleus: URLs fetched by address and by name.

Boots build/nucleus.elf with build/fetch.elf as its program. The virtio-net card
is on a UDP backend (QEMU's `dgram` netdev), and this script relays its frames
to and from a user-network hub in the same QEMU, as `tests/stack.py --lossy`
does. On the way it answers DNS itself: a UDP datagram from the guest to the
resolver 10.0.2.3, port 53, never reaches QEMU's resolver (which would ask the
host's); the script reads the A query and answers it from NAMES below, with
NXDOMAIN for any other name. So no test name depends on the host's resolver.

It also serves HTTP to the guest at 10.0.2.2:8091, from its own sockets so that
it knows every byte it sends. The demo has 8091 compiled in (system/fetch/demo),
but on the host the server listens on a free port chosen at run time: the relay
rewrites the port in the TCP frames between the guest and the hub (PORTS below,
`remap`), so runs from several worktrees at once don't collide. The pages:

  /small     200, Content-Length, about 300 bytes;
  /big       200, a 40000-byte body (more than the guest's receive window);
  /chunked   200, a chunked body of 5000 bytes in pieces;
  /redirect  302 to http://www.fetch.test:8091/small;
  /missing   404 with a short body;
  /gzip      200, Content-Encoding: gzip, 30000 bytes of text gzipped (the guest
             asks with Accept-Encoding: gzip, deflate and prints the decoded body).

The demo fetches http://10.0.2.2:8091/small, http://www.fetch.test:8091/big,
http://www.fetch.test:8091/chunked, http://10.0.2.2:8091/redirect,
http://10.0.2.2:8091/missing, http://nowhere.fetch.test:8091/ and
http://www.fetch.test:8091/gzip, and prints a
line for each: status, body length and FNV-1a hash, or the error. The script
checks each against what it served, that every request arrived exactly as
`wire::write_request` writes it, and that every DNS query was an A query.

With --lossy every 7th frame each way is dropped (DNS answers included, so a
query may have to be asked again).

The serial log is build/fetch.log (build/fetch_lossy.log with --lossy).
Exit status 0 on a pass.
"""
import gzip
import os
import socket
import struct
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qemulock  # noqa: E402  (the machine-wide QEMU lock, free ports)

PORT = 8091  # the port the guest connects to at 10.0.2.2; the server's host port is chosen at run time
HOST_IP = bytes([10, 0, 2, 2])
GUEST_IP = bytes([10, 0, 2, 15])
RESOLVER_IP = bytes([10, 0, 2, 3])
NAMES = {"www.fetch.test": bytes([10, 0, 2, 2])}

SMALL_BODY = bytes((i * 7) % 251 for i in range(262))
BIG_BODY = bytes((i * 13 + 5) % 256 for i in range(40000))
CHUNKED_BODY = bytes((i * 3 + 1) % 256 for i in range(5000))
MISSING_BODY = b"not found here\n"
GZIP_TEXT = b"".join(b"line %05d of a page served gzipped\n" % i for i in range(30000 // 34 + 1))[:30000]


def response(status, body, extra=b""):
    head = b"HTTP/1.1 %s\r\nContent-Length: %d\r\n%s\r\n" % (status, len(body), extra)
    return head + body


def chunked(body, size):
    out = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
    for i in range(0, len(body), size):
        piece = body[i:i + size]
        out += b"%x\r\n" % len(piece) + piece + b"\r\n"
    return out + b"0\r\n\r\n"


PAGES = {
    "/small": response(b"200 OK", SMALL_BODY),
    "/big": response(b"200 OK", BIG_BODY),
    "/chunked": chunked(CHUNKED_BODY, 700),
    "/redirect": response(b"302 Found", b"", b"Location: http://www.fetch.test:8091/small\r\n"),
    "/missing": response(b"404 Not Found", MISSING_BODY),
    "/gzip": response(b"200 OK", gzip.compress(GZIP_TEXT, mtime=0), b"Content-Encoding: gzip\r\n"),
}

# Each URL the demo fetches, and what it should print: (status, body) or the error's name.
EXPECT = [
    ("http://10.0.2.2:8091/small", (200, SMALL_BODY)),
    ("http://www.fetch.test:8091/big", (200, BIG_BODY)),
    ("http://www.fetch.test:8091/chunked", (200, CHUNKED_BODY)),
    ("http://10.0.2.2:8091/redirect", (200, SMALL_BODY)),
    ("http://10.0.2.2:8091/missing", (404, MISSING_BODY)),
    ("http://nowhere.fetch.test:8091/", "NoAddress"),
    ("http://www.fetch.test:8091/gzip", (200, GZIP_TEXT)),
]

# The requests the server must receive, each exactly once: wire::write_request's bytes.
REQUESTS = [
    b"GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n\r\n" % (p, h)
    for p, h in [(b"/small", b"10.0.2.2"), (b"/big", b"www.fetch.test"), (b"/chunked", b"www.fetch.test"),
                 (b"/redirect", b"10.0.2.2"), (b"/small", b"www.fetch.test"), (b"/missing", b"10.0.2.2"),
                 (b"/gzip", b"www.fetch.test")]
]


def fnv1a(data):
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


class Server:
    """HTTP on 127.0.0.1 at a free port (self.port), for the guest's 10.0.2.2:PORT."""

    def __init__(self):
        self.sock, self.port = qemulock.tcp_listener()
        self.requests = []
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        conn.settimeout(30)
        data = b""
        try:
            while b"\r\n\r\n" not in data:
                more = conn.recv(4096)
                if not more:
                    break
                data += more
            self.requests.append(data)
            path = data.split(b" ")[1].decode() if data.count(b" ") >= 2 else ""
            conn.sendall(PAGES.get(path, response(b"404 Not Found", b"")))
            # Wait for the client to close its side (it does once the response is complete).
            while conn.recv(4096):
                pass
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self.sock.close()


def checksum(data):
    if len(data) % 2:
        data += b"\0"
    s = sum(struct.unpack("!%dH" % (len(data) // 2), data))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return (~s) & 0xFFFF


def read_name(m, at):
    labels = []
    while at < len(m) and m[at] != 0:
        n = m[at]
        if n >= 64:
            return None, at
        labels.append(m[at + 1:at + 1 + n].decode("ascii", "replace"))
        at += 1 + n
    return ".".join(labels), at + 1


class Dns:
    """Answers the guest's A queries to 10.0.2.3:53 from NAMES."""

    def __init__(self):
        self.queries = []  # (name, qtype, qclass, well formed)

    def answer(self, frame):
        """The reply frame for a frame that is a DNS query to the resolver, or None if it is not one."""
        if len(frame) < 14 + 20 + 8 or frame[12:14] != b"\x08\x00":
            return None
        ip = frame[14:]
        ihl = (ip[0] & 15) * 4
        if ip[9] != 17 or ip[16:20] != RESOLVER_IP:
            return None
        udp = ip[ihl:]
        sport, dport = struct.unpack("!HH", udp[:4])
        if dport != 53:
            return None
        q = udp[8:]
        qid, flags, qd, an, ns, ar = struct.unpack("!HHHHHH", q[:12])
        name, end = read_name(q, 12)
        qtype, qclass = struct.unpack("!HH", q[end:end + 4]) if end + 4 <= len(q) else (0, 0)
        ok = flags == 0x0100 and qd == 1 and an == 0 and ns == 0 and ar == 0 and end + 4 == len(q)
        self.queries.append((name, qtype, qclass, ok))
        question = q[12:end + 4]
        addr = NAMES.get(name) if qtype == 1 and qclass == 1 else None
        if addr is None:
            body = struct.pack("!HHHHHH", qid, 0x8183, 1, 0, 0, 0) + question
        else:
            body = (struct.pack("!HHHHHH", qid, 0x8180, 1, 1, 0, 0) + question
                    + struct.pack("!HHHIH", 0xC00C, 1, 1, 60, 4) + addr)
        src_ip, dst_ip = RESOLVER_IP, ip[12:16]
        ulen = 8 + len(body)
        pseudo = src_ip + dst_ip + struct.pack("!BBH", 0, 17, ulen)
        uh = struct.pack("!HHHH", 53, sport, ulen, 0)
        usum = checksum(pseudo + uh + body) or 0xFFFF
        uh = struct.pack("!HHHH", 53, sport, ulen, usum)
        ih = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + ulen, 0, 0, 64, 17, 0, src_ip, dst_ip)
        ih = ih[:10] + struct.pack("!H", checksum(ih)) + ih[12:]
        return frame[6:12] + frame[0:6] + b"\x08\x00" + ih + uh + body


def _csum_swap(csum, old, new):
    """A ones'-complement checksum with one 16-bit word changed from old to new (RFC 1624, eqn. 3)."""
    s = (~csum & 0xFFFF) + (~old & 0xFFFF) + new
    s = (s & 0xFFFF) + (s >> 16)
    s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def remap(frame, ports, out):
    """The frame with the host side of a TCP port swapped: ports maps a port the guest uses at
    10.0.2.2 to the host port the rig listens on. For a frame from the guest (out), the destination
    port of a segment to 10.0.2.2; for one to the guest, the source port of a segment from 10.0.2.2,
    mapped back. Any other frame is returned as it is."""
    if not ports or len(frame) < 14 + 20 or frame[12:14] != b"\x08\x00":
        return frame
    ihl = (frame[14] & 15) * 4
    t = 14 + ihl
    if frame[23] != 6 or struct.unpack("!H", frame[20:22])[0] & 0x1FFF or len(frame) < t + 20:
        return frame
    if out:
        if frame[30:34] != HOST_IP:
            return frame
        at, table = t + 2, ports
    else:
        if frame[26:30] != HOST_IP:
            return frame
        at, table = t, {h: g for g, h in ports.items()}
    old = struct.unpack("!H", frame[at:at + 2])[0]
    new = table.get(old)
    if new is None or new == old:
        return frame
    csum = _csum_swap(struct.unpack("!H", frame[t + 16:t + 18])[0], old, new)
    return frame[:at] + struct.pack("!H", new) + frame[at + 2:t + 16] + struct.pack("!H", csum) + frame[t + 18:]


def relay(card, hub, card_addr, hub_addr, stop, counts, dns, lossy, ports=None):
    """Frames between the card's dgram netdev and the hub's; DNS answered here; TCP ports to and from
    10.0.2.2 remapped by ports (see remap); with lossy, every 7th frame each way dropped."""
    card.settimeout(0.05)
    hub.settimeout(0.05)
    n = {"out": 0, "in": 0}

    def to_card(frame):
        n["in"] += 1
        if lossy and n["in"] % 7 == 0:
            counts["dropped"] += 1
            return
        card.sendto(remap(frame, ports, False), card_addr)

    while not stop.is_set():
        for src, way in ((card, "out"), (hub, "in")):
            try:
                frame = src.recv(65536)
            except socket.timeout:
                continue
            if way == "in":
                to_card(frame)
                continue
            n["out"] += 1
            if lossy and n["out"] % 7 == 0:
                counts["dropped"] += 1
                continue
            reply = dns.answer(frame)
            if reply is not None:
                to_card(reply)
                continue
            hub.sendto(remap(frame, ports, True), hub_addr)
    counts.update(n)


def free_udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    return s, s.getsockname()[1]


def free_port():
    s, port = free_udp()
    s.close()
    return port


def main(lossy):
    name = "fetch_lossy" if lossy else "fetch"
    log_path = "build/%s.log" % name
    qemulock.hold()
    try:
        server = Server()
    except OSError as e:
        print("FAIL %s: can't listen (%s)" % (name, e))
        return 1
    stop = threading.Event()
    counts = {"dropped": 0}
    dns = Dns()
    card_sock, card_our = free_udp()
    hub_sock, hub_our = free_udp()
    card_qemu, hub_qemu = free_port(), free_port()
    net = ["-netdev", "dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (card_qemu, card_our),
           "-netdev", "user,id=u0", "-netdev", "hubport,id=h0,hubid=1,netdev=u0",
           "-netdev", "dgram,id=d1,local.type=inet,local.host=127.0.0.1,local.port=%d,"
           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (hub_qemu, hub_our),
           "-netdev", "hubport,id=h1,hubid=1,netdev=d1"]
    relayer = threading.Thread(target=relay, daemon=True,
                               args=(card_sock, hub_sock, ("127.0.0.1", card_qemu), ("127.0.0.1", hub_qemu),
                                     stop, counts, dns, lossy, {PORT: server.port}))
    relayer.start()
    cmd = ["timeout", "260", "qemu-system-x86_64", "-cpu", "max", "-smp", os.environ.get("SMP", "1"), "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/fetch.elf"]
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
            if line.startswith("fetch: done") or "exited with status" in line:
                done.set()
        done.set()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    ok = True
    try:
        if not done.wait(240):
            print("FAIL %s: no 'fetch: done' within 240 s (log: %s)" % (name, log_path))
            sys.stdout.writelines(lines[-15:])
            ok = False
        time.sleep(0.5)
        for url, want in EXPECT:
            head = "fetch: %s: " % url
            got = [l for l in lines if l.startswith(head)]
            if len(got) != 1:
                print("FAIL %s: %d lines for %s" % (name, len(got), url))
                ok = False
                continue
            line = got[0].strip()
            print("  " + line)
            if isinstance(want, str):
                expect = head + "failed " + want
            else:
                status, body = want
                expect = head + "status %d, %d bytes, fnv1a %08x" % (status, len(body), fnv1a(body))
            if not line.startswith(expect + ", ") or "a write failed" in line:
                print("FAIL %s: %s\n    got  %s\n    want %s, ..." % (name, url, line, expect))
                ok = False
        for r in REQUESTS:
            if server.requests.count(r) != 1:
                print("FAIL %s: request %r arrived %d times" % (name, r, server.requests.count(r)))
                ok = False
        if len(server.requests) != len(REQUESTS):
            print("FAIL %s: the server got %d requests, expected %d: %r"
                  % (name, len(server.requests), len(REQUESTS), server.requests))
            ok = False
        names = [q[0] for q in dns.queries]
        print("  dns: %d queries: %s" % (len(names), ", ".join(sorted(set(n or "?" for n in names)))))
        if not all(q[3] and q[1] == 1 and q[2] == 1 for q in dns.queries):
            print("FAIL %s: a DNS query was not one A query: %r" % (name, dns.queries))
            ok = False
        if set(names) != {"www.fetch.test", "nowhere.fetch.test"}:
            print("FAIL %s: queries for %r" % (name, sorted(set(names))))
            ok = False
        if not any("exited with status 0" in l for l in lines):
            print("FAIL %s: the demo did not exit with status 0" % name)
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
    print("  relay: %d frames out, %d in, %d dropped" % (counts.get("out", 0), counts.get("in", 0), counts["dropped"]))
    if lossy and counts["dropped"] == 0:
        print("FAIL %s: nothing was dropped" % name)
        ok = False
    print(("PASS %s" % name) if ok else ("FAIL %s (log: %s)" % (name, log_path)))
    return 0 if ok else 1


if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    sys.exit(main("--lossy" in sys.argv[1:]))
