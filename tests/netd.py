#!/usr/bin/env python3
"""netd on the nucleus, driven with raw Ethernet frames from the host.

Boots build/nucleus.elf with build/netd.elf as its program and the virtio-net
card on a UDP backend (QEMU's `dgram` netdev): each datagram the script sends
to QEMU's port is one frame received by the card, and each frame the card sends
arrives as one datagram on the script's port. Sends six frames, of which only
the first two (an ARP request for 10.0.2.15 and an ICMP echo request to it)
must be answered, and checks the answers byte for byte against replies built
here, independently of the Rattle code.

The nucleus passes no arguments to a program (argv is just the module string),
so netd runs for ever and this script stops QEMU itself once it has waited for
replies. Exit status 0 on a pass. The serial log is build/netd.log.
"""
import os
import socket
import struct
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qemulock  # noqa: E402  (the machine-wide QEMU lock)

MAC = bytes.fromhex("525400123456")      # given to the card on QEMU's command line
IP = bytes([10, 0, 2, 15])
PEER_MAC = bytes.fromhex("020000aabbcc")
PEER_IP = bytes([10, 0, 2, 2])
BROADCAST = b"\xff" * 6
LOG = "build/netd.log"


def checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    s = sum(struct.unpack("!%dH" % (len(data) // 2), data))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def eth(dst, src, ethertype, payload):
    return dst + src + struct.pack("!H", ethertype) + payload


def pad(frame):
    """As a real sender does: Ethernet's 60-byte minimum (without FCS)."""
    return frame + b"\0" * max(0, 60 - len(frame))


def arp(op, sha, spa, tha, tpa):
    return struct.pack("!HHBBH", 1, 0x0800, 6, 4, op) + sha + spa + tha + tpa


def ipv4(src, dst, proto, payload, ident=0, ttl=64):
    header = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), ident, 0, ttl, proto, 0, src, dst)
    header = header[:10] + struct.pack("!H", checksum(header)) + header[12:]
    return header + payload


def icmp_echo(kind, ident, seq, data, good=True):
    msg = struct.pack("!BBHHH", kind, 0, 0, ident, seq) + data
    c = checksum(msg)
    if not good:
        c ^= 0x5A5A
    return msg[:2] + struct.pack("!H", c) + msg[4:]


def udp(sport, dport, data):
    return struct.pack("!HHHH", sport, dport, 8 + len(data), 0) + data


PAYLOAD = bytes(range(48)) + b"rattle netd ping"
IDENT, SEQ = 0x1234, 7

# The six frames, and the reply each must get (None: none).
cases = [
    ("ARP request for 10.0.2.15",
     pad(eth(BROADCAST, PEER_MAC, 0x0806, arp(1, PEER_MAC, PEER_IP, b"\0" * 6, IP))),
     eth(PEER_MAC, MAC, 0x0806, arp(2, MAC, IP, PEER_MAC, PEER_IP))),
    ("ICMP echo request to 10.0.2.15",
     eth(MAC, PEER_MAC, 0x0800, ipv4(PEER_IP, IP, 1, icmp_echo(8, IDENT, SEQ, PAYLOAD), ident=0x4321)),
     eth(PEER_MAC, MAC, 0x0800, ipv4(IP, PEER_IP, 1, icmp_echo(0, IDENT, SEQ, PAYLOAD), ident=0, ttl=64))),
    ("echo request in a frame to another MAC",
     eth(bytes.fromhex("525400999999"), PEER_MAC, 0x0800, ipv4(PEER_IP, IP, 1, icmp_echo(8, IDENT, SEQ + 1, PAYLOAD))),
     None),
    ("ARP request for 10.0.2.99",
     pad(eth(BROADCAST, PEER_MAC, 0x0806, arp(1, PEER_MAC, PEER_IP, b"\0" * 6, bytes([10, 0, 2, 99])))),
     None),
    ("echo request with a bad ICMP checksum",
     eth(MAC, PEER_MAC, 0x0800, ipv4(PEER_IP, IP, 1, icmp_echo(8, IDENT, SEQ + 2, PAYLOAD, good=False))),
     None),
    ("UDP datagram to 10.0.2.15 port 7",
     pad(eth(MAC, PEER_MAC, 0x0800, ipv4(PEER_IP, IP, 17, udp(40000, 7, b"hello")))),
     None),
]


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def main():
    qemulock.hold()
    ours = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    ours.bind(("127.0.0.1", 0))
    our_port = ours.getsockname()[1]
    qemu_port = free_port()
    netdev = ("dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
              "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (qemu_port, our_port))
    cmd = ["timeout", "120", "qemu-system-x86_64", "-cpu", "max", "-smp", "1", "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4",
           "-netdev", netdev,
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/netd.elf"]
    log = open(LOG, "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            pass_fds=qemulock.pass_fds())
    ready = threading.Event()
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace")
            lines.append(line)
            log.write(line)
            log.flush()
            if line.startswith("netd: answering for 10.0.2.15 at "):
                ready.set()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    ok = True
    try:
        if not ready.wait(90):
            print("FAIL netd: no ready line on the console (log: %s)" % LOG)
            sys.stdout.writelines(lines[-15:])
            return 1
        announced = [l for l in lines if l.startswith("netd: answering")][0].split()[-1]
        if announced != "52:54:00:12:34:56":
            print("FAIL netd: announced MAC %s" % announced)
            ok = False

        ours.settimeout(0.2)
        received = []   # (index of the last frame sent before it, frame, seconds since that send)
        sent, sent_at = -1, time.time()

        def drain(seconds):
            end = time.time() + seconds
            while time.time() < end:
                try:
                    data, _ = ours.recvfrom(4096)
                    received.append((sent, data, time.time() - sent_at))
                except socket.timeout:
                    pass

        for i, (_, frame, _) in enumerate(cases):
            ours.sendto(frame, ("127.0.0.1", qemu_port))
            sent, sent_at = i, time.time()
            drain(1.5)
        drain(3.0)

        for i, (what, frame, want) in enumerate(cases):
            got = [d for (j, d, _) in received if j == i]
            print("  sent  %-40s %s" % (what, frame.hex()))
            for (j, d, t) in received:
                if j == i:
                    print("  reply %-40s %s" % ("(%d bytes, %.0f ms)" % (len(d), t * 1000), d.hex()))
            if want is None:
                if got:
                    print("FAIL netd: %s got %d replies, expected none" % (what, len(got)))
                    ok = False
            elif len(got) != 1:
                print("FAIL netd: %s got %d replies, expected 1" % (what, len(got)))
                ok = False
            elif got[0] != want:
                print("FAIL netd: %s: reply differs\n    got  %s\n    want %s" % (what, got[0].hex(), want.hex()))
                ok = False
        stray = [d for (j, d, _) in received if j < 0]
        if stray:
            print("FAIL netd: %d frames before any was sent" % len(stray))
            ok = False
        if any("netd: a read or write on /net failed" in l for l in lines):
            print("FAIL netd: a call on /net failed")
            ok = False
    finally:
        qemu.terminate()
        try:
            qemu.wait(10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()
        reader.join(5)
        log.close()
    print("PASS netd" if ok else "FAIL netd (log: %s)" % LOG)
    return 0 if ok else 1


if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    sys.exit(main())
