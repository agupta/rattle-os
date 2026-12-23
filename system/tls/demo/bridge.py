"""Joins the demo's standard input and output to a TCP connection.

Usage: python3 -I bridge.py PORT DEMO [CORRUPT] -- DEMO-ARGS...
Bytes from the server go to the demo's standard input; bytes the demo writes go to the server.
Every record from the server is logged to standard error. CORRUPT = "record:N" flips the last byte of the N-th record (from 0) that the server sends, so
that record no longer authenticates; "trickle" passes the server's bytes on 7 at a time. Exits with the demo's exit status."""
import select
import socket
import subprocess
import sys
import time

port = int(sys.argv[1])
demo = sys.argv[2]
rest = sys.argv[3:]
corrupt = None
trickle = False
if rest and rest[0] == "trickle":
    trickle = True
    rest = rest[1:]
elif rest and rest[0] != "--":
    corrupt = int(rest[0].split(":")[1])
    rest = rest[1:]
args = rest[1:] if rest and rest[0] == "--" else rest

sock = socket.create_connection(("127.0.0.1", port))
proc = subprocess.Popen([demo] + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
pending = b""   # server bytes not yet split into records (only when corrupting)
count = 0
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
        data = proc.stdout.read1(65536) if hasattr(proc.stdout, "read1") else proc.stdout.read(1)
        if data:
            sock.sendall(data)
        elif proc.poll() is not None:
            break
    if open_sock and sock in ready:
        data = sock.recv(65536)
        if not data:
            open_sock = False
            proc.stdin.close()
            continue
        if True:
            pending += data
            data = b""
            while len(pending) >= 5 and len(pending) >= 5 + (pending[3] << 8 | pending[4]):
                n = 5 + (pending[3] << 8 | pending[4])
                rec = bytearray(pending[:n])
                pending = pending[n:]
                if count == corrupt:
                    rec[-1] ^= 1
                    sys.stderr.write("bridge: flipped the last byte of server record %d (type %d, %d bytes)\n" % (count, rec[0], n))
                else:
                    sys.stderr.write("bridge: server record %d (type %d, %d bytes)\n" % (count, rec[0], n))
                count += 1
                data += bytes(rec)
        try:
            if trickle:
                # 7 bytes at a time, so that records and handshake messages arrive in pieces.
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
