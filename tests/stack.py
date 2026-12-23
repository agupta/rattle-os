#!/usr/bin/env python3
"""The stack demo on the nucleus: HTTP/1.0 GETs to a server on the host.

Boots build/nucleus.elf with build/stack.elf as its program and the virtio-net
card on QEMU's user networking, where the guest is 10.0.2.15 and 10.0.2.2:8089
is the host's 127.0.0.1:8089. This script serves HTTP/1.0 there, from its own
raw sockets so that it knows every byte it sends:

  /small  a 200 response of about 300 bytes, then close;
  /big    a 200 response with a 40000-byte body (more than the guest's
          8192-byte receive window), then close;
  /close  nothing: the server closes as soon as it has the request.

The demo prints one line per GET with the byte count, the FNV-1a hash of the
bytes, who closed first and whether the connection ended. The script checks
each against what it sent, and that each request arrived intact.

With --lossy the card is on a UDP backend (QEMU's `dgram` netdev) instead, and
this script relays its frames to and from a user-network hub in the same QEMU,
dropping every 7th frame in each direction, so the stack must retransmit.

The serial log is build/stack.log (build/stack_lossy.log with --lossy).
Exit status 0 on a pass.
"""
import os
import socket
import subprocess
import sys
import threading
import time

PORT = 8089
SMALL_BODY = bytes((i * 7) % 251 for i in range(300 - 38))
BIG_BODY = bytes((i * 13 + 5) % 256 for i in range(40000))


def response(body):
    head = b"HTTP/1.0 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body)
    return head + body


PAGES = {
    "/small": response(SMALL_BODY),
    "/big": response(BIG_BODY),
    "/close": b"",
}


def fnv1a(data):
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


class Server:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", PORT))
        self.sock.listen(8)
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
            conn.sendall(PAGES.get(path, b"HTTP/1.0 404 Not Found\r\n\r\n"))
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self.sock.close()


def relay(card, hub, card_addr, hub_addr, stop, counts):
    """Frames between the card's dgram netdev and the hub's, every 7th dropped each way."""
    card.settimeout(0.05)
    hub.settimeout(0.05)
    n = {"out": 0, "in": 0}
    while not stop.is_set():
        for src, dst, addr, way in ((card, hub, hub_addr, "out"), (hub, card, card_addr, "in")):
            try:
                frame = src.recv(65536)
            except socket.timeout:
                continue
            n[way] += 1
            if n[way] % 7 == 0:
                counts["dropped"] += 1
                continue
            dst.sendto(frame, addr)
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
    name = "stack_lossy" if lossy else "stack"
    log_path = "build/%s.log" % name
    try:
        server = Server()
    except OSError as e:
        print("FAIL %s: can't listen on 127.0.0.1:%d (%s)" % (name, PORT, e))
        return 1
    stop = threading.Event()
    counts = {"dropped": 0}
    relayer = None
    card_net = ["-netdev", "user,id=n0"]
    extra = []
    if lossy:
        card_sock, card_our = free_udp()
        hub_sock, hub_our = free_udp()
        card_qemu, hub_qemu = free_port(), free_port()
        card_net = ["-netdev", "dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
                    "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (card_qemu, card_our)]
        extra = ["-netdev", "user,id=u0", "-netdev", "hubport,id=h0,hubid=1,netdev=u0",
                 "-netdev", "dgram,id=d1,local.type=inet,local.host=127.0.0.1,local.port=%d,"
                 "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (hub_qemu, hub_our),
                 "-netdev", "hubport,id=h1,hubid=1,netdev=d1"]
        relayer = threading.Thread(target=relay, daemon=True,
                                   args=(card_sock, hub_sock, ("127.0.0.1", card_qemu), ("127.0.0.1", hub_qemu), stop, counts))
        relayer.start()
    cmd = ["timeout", "240", "qemu-system-x86_64", "-cpu", "max", "-smp", os.environ.get("SMP", "1"), "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4"] + card_net + extra + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/stack.elf"]
    log = open(log_path, "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    done = threading.Event()
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace")
            lines.append(line)
            log.write(line)
            log.flush()
            if line.startswith("stack: done") or "exited with status" in line:
                done.set()
        done.set()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    ok = True
    try:
        if not done.wait(200):
            print("FAIL %s: no 'stack: done' within 200 s (log: %s)" % (name, log_path))
            sys.stdout.writelines(lines[-15:])
            ok = False
        time.sleep(0.5)
        for path, sent in PAGES.items():
            want_head = "stack: GET %s: " % path
            got = [l for l in lines if l.startswith(want_head)]
            if len(got) != 1:
                print("FAIL %s: %d lines for GET %s" % (name, len(got), path))
                ok = False
                continue
            line = got[0].strip()
            print("  " + line)
            expect = "stack: GET %s: %d bytes, fnv1a %08x, server closed first, ended" % (path, len(sent), fnv1a(sent))
            if not line.startswith(expect + ", "):
                print("FAIL %s: GET %s\n    got  %s\n    want %s, ..." % (name, path, line, expect))
                ok = False
            want_request = ("GET %s HTTP/1.0\r\nHost: 10.0.2.2\r\n\r\n" % path).encode()
            if want_request not in server.requests:
                print("FAIL %s: the server did not get the request for %s intact" % (name, path))
                ok = False
        if len(server.requests) != 3:
            print("FAIL %s: the server got %d requests, expected 3: %r" % (name, len(server.requests), server.requests))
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
        if relayer:
            relayer.join(2)
        reader.join(5)
        server.close()
        log.close()
    if lossy:
        print("  relay: %d frames out, %d in, %d dropped" % (counts.get("out", 0), counts.get("in", 0), counts["dropped"]))
        if counts["dropped"] == 0:
            print("FAIL %s: nothing was dropped" % name)
            ok = False
    print(("PASS %s" % name) if ok else ("FAIL %s (log: %s)" % (name, log_path)))
    return 0 if ok else 1


if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    sys.exit(main("--lossy" in sys.argv[1:]))
