#!/usr/bin/env python3
"""Real web sites in the graphical browser (wave 69, realweb). Needs the internet; not in all.sh.

  python3 tests/realweb.py URL [URL ...]      one boot of build/gweb.elf per URL
  python3 tests/realweb.py --chrome URL ...   headless Chrome's screenshot of each URL (1024 x 768)
  python3 tests/realweb.py --source URL ...   the page's own response once with curl (a reproduction's source)
  python3 tests/realweb.py --chrome-offline URL ...   Chrome on the saved source, network refused
  python3 tests/realweb.py --pair             side-by-side PNGs (ours | Chrome) of every site done
  python3 tests/realweb.py --ledger           the requests made so far, by host

Each boot: build/nucleus.elf with build/gweb.elf, a disk whose store holds the six DejaVu faces
(the browser's trust anchors are its built-in root store, system/roots), the network card on
QEMU's user network to the outside through a relay in this script (QEMU's dgram netdev and a
hub, as tests/fetch.py), -m 256M, under timeout and the machine-wide QEMU lock. The rig waits for
"gweb: ready", types the URL into the address line, waits for "gweb: got|failed URL", then for
the log to be still (subresources and scripts in) or the site's time budget, dumps the screen,
presses q and waits for "gweb: bye".

The relay changes nothing the guest sends. It lets DNS through to QEMU's resolver (the host's)
and reads the names asked and the addresses answered; it records every TCP connection the guest
opens (time, address, port, the host name DNS gave for the address, the TLS SNI, the request line
of plain HTTP) and it enforces the politeness rule of docs/STAGE5.md (realweb): a connection to a
host is held back (its SYN queued, retransmissions of it dropped) until 5 s after the previous
connection to the same host. Each request is one connection (fetch opens a new one per request
and per redirect), so this spaces requests to a host at least 5 s apart.

Ledger (scratch/ledger.json): each top-level URL may be loaded at most 3 times by our browser and
once by Chrome over the whole wave; the rig refuses more. Every connection is appended there.

Output per site under scratch/SLUG/: serial.log; first.png (the screen once the page's first
layout has been painted), ours.png (when settled or at the budget) and ours2.png (one page down); summary.json (the
log lines that matter, the DNS names asked, every connection); chrome.png; scratch/pair-SLUG.png
(ours | Chrome).
"""
import hashlib, importlib.util, json, os, re, socket, struct, subprocess, sys, threading, time
sys.dont_write_bytecode = True

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


qemulock = module("qemulock", "tests/qemulock.py")

SCRATCH = "/tmp/claude-1000/s/640752285673/scratchpad/realweb"
LEDGER = os.path.join(SCRATCH, "ledger.json")
FONTS = "system/font/data"
FACES = ["DejaVuSans.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans-Bold.ttf", "DejaVuSerif.ttf",
         "DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf"]
GAP = 5.0             # seconds between connections to one host
BUDGET = int(os.environ.get("REALWEB_BUDGET", "300"))   # seconds from Enter to the dump, at most
MAX_LOADS, MAX_CHROME = 3, 1
UA = "rattle-os"


def slug(url):
    return re.sub(r"[^a-z0-9]+", "_", url.lower().split("://", 1)[-1]).strip("_") + ("_s" if url.startswith("https") else "")


# ---- The ledger
_ledger_lock = threading.Lock()


def ledger():
    if os.path.exists(LEDGER):
        return json.load(open(LEDGER))
    return {"loads": {}, "chrome": {}, "connections": []}


def save_ledger(l):
    tmp = LEDGER + ".tmp"
    json.dump(l, open(tmp, "w"), indent=1)
    os.replace(tmp, LEDGER)


def claim(kind, url, most):
    with _ledger_lock:
        l = ledger()
        n = l[kind].get(url, 0)
        if n >= most:
            return False
        l[kind][url] = n + 1
        save_ledger(l)
        return True


def note_connections(url, conns):
    with _ledger_lock:
        l = ledger()
        for c in conns:
            l["connections"].append(dict(c, page=url))
        save_ledger(l)


# ---- The disk: the faces bound by name in the store's root directory
def crc32c(data):
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def put_record(o):
    head = b"\x03" + hashlib.sha256(o).digest() + struct.pack("<Q", len(o))
    return head + struct.pack("<I", crc32c(head)) + o


def disk_image(path):
    faces = [(n.encode(), open(os.path.join(FONTS, n), "rb").read()) for n in FACES]
    d = b"RDIR" + b"".join(bytes([len(n)]) + n + hashlib.sha256(b).digest() for n, b in sorted(faces))
    rh = b"\x02" + hashlib.sha256(d).digest()
    log = b"".join(put_record(o) for o in [b for _, b in faces] + [d]) + rh + struct.pack("<I", crc32c(rh))
    open(path, "wb").write(log + bytes((8 << 20) - len(log)))


# ---- The relay: records and spaces the guest's connections; changes no byte
def read_name(m, at, depth=0):
    labels = []
    while at < len(m):
        n = m[at]
        if n == 0:
            return ".".join(labels), at + 1
        if n >= 0xC0:
            if depth > 8 or at + 1 >= len(m):
                return None, at + 2
            rest, _ = read_name(m, ((n & 0x3F) << 8) | m[at + 1], depth + 1)
            return ".".join(labels + ([rest] if rest else [])), at + 2
        labels.append(m[at + 1:at + 1 + n].decode("ascii", "replace"))
        at += 1 + n
    return None, at


def sni_of(payload):
    """The server_name of a TLS ClientHello, or None."""
    try:
        if payload[0] != 0x16 or payload[5] != 1:
            return None
        p = 9 + 2 + 32
        p += 1 + payload[p]
        p += 2 + struct.unpack("!H", payload[p:p + 2])[0]
        p += 1 + payload[p]
        end = p + 2 + struct.unpack("!H", payload[p:p + 2])[0]
        p += 2
        while p + 4 <= end:
            t, n = struct.unpack("!HH", payload[p:p + 4])
            if t == 0:
                k = struct.unpack("!H", payload[p + 7:p + 9])[0]
                return payload[p + 9:p + 9 + k].decode("ascii", "replace")
            p += 4 + n
    except (IndexError, struct.error):
        return None
    return None


class Relay:
    def __init__(self):
        self.t0 = time.time()
        self.names = {}          # address -> host name (from the DNS answers)
        self.dns = []            # (t, name asked)
        self.conns = []          # dicts: t, ip, port, host, held, sni, request
        self.flows = {}          # (sport, ip, dport) -> index in conns, or "held"
        self.last = {}           # host -> time of its last connection let through
        self.held = []           # (release time, flow, frame)
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.card, card_our = self.udp()
        self.hub, hub_our = self.udp()
        self.card_qemu, self.hub_qemu = self.free_port(), self.free_port()
        self.net = ["-netdev", "dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
                    "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (self.card_qemu, card_our),
                    "-netdev", "user,id=u0", "-netdev", "hubport,id=h0,hubid=1,netdev=u0",
                    "-netdev", "dgram,id=d1,local.type=inet,local.host=127.0.0.1,local.port=%d,"
                    "remote.type=inet,remote.host=127.0.0.1,remote.port=%d" % (self.hub_qemu, hub_our),
                    "-netdev", "hubport,id=h1,hubid=1,netdev=d1"]
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    @staticmethod
    def udp():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        return s, s.getsockname()[1]

    @staticmethod
    def free_port():
        s, p = Relay.udp()
        s.close()
        return p

    def now(self):
        return round(time.time() - self.t0, 2)

    def dns_seen(self, udp, outgoing):
        q = udp[8:]
        if len(q) < 12:
            return
        qd, an = struct.unpack("!HH", q[4:8])
        name, at = read_name(q, 12)
        if outgoing:
            self.dns.append((self.now(), name))
            return
        at += 4
        for _ in range(an):
            _, at = read_name(q, at)
            if at + 10 > len(q):
                return
            t, _, _, n = struct.unpack("!HHIH", q[at:at + 10])
            if t == 1 and n == 4:
                self.names[socket.inet_ntoa(q[at + 10:at + 14])] = name
            at += 10 + n

    def outgoing(self, frame):
        """True to send the frame on now; False if it is held or dropped."""
        if len(frame) < 34 or frame[12:14] != b"\x08\x00":
            return True
        ihl = (frame[14] & 15) * 4
        proto, dst = frame[23], socket.inet_ntoa(frame[30:34])
        seg = frame[14 + ihl:]
        if proto == 17 and len(seg) >= 8 and struct.unpack("!H", seg[2:4])[0] == 53:
            self.dns_seen(seg, True)
            return True
        if proto != 6 or len(seg) < 20 or dst.startswith("10.0.2."):
            return True
        sport, dport = struct.unpack("!HH", seg[:4])
        flags = seg[13]
        key = (sport, dst, dport)
        state = self.flows.get(key)
        if state == "held":
            return False                     # a retransmitted SYN while the first is held
        if state is None and flags & 0x02 and not flags & 0x10:
            host = self.names.get(dst, dst)
            ready = self.last.get(host, -1e9) + GAP
            t = time.time()
            if t < ready:
                self.flows[key] = "held"
                self.held.append((ready, key, frame, host))
                self.last[host] = ready
                return False
            self.open(key, host, held=0.0)
            return True
        if isinstance(state, int):
            data = seg[(seg[12] >> 4) * 4:]
            c = self.conns[state]
            if data and c["sni"] is None and c["request"] is None:
                if dport == 443:
                    c["sni"] = sni_of(data)
                elif dport == 80:
                    c["request"] = data.split(b"\r\n", 1)[0].decode("latin-1")[:200]
        return True

    def open(self, key, host, held):
        self.last[host] = max(self.last.get(host, -1e9), time.time())
        self.flows[key] = len(self.conns)
        self.conns.append({"t": self.now(), "ip": key[1], "port": key[2], "host": host, "held": round(held, 2),
                           "sni": None, "request": None})

    def run(self):
        self.card.settimeout(0.02)
        self.hub.settimeout(0.02)
        while not self.stop.is_set():
            t = time.time()
            for item in [h for h in self.held if h[0] <= t]:
                self.held.remove(item)
                ready, key, frame, host = item
                self.open(key, host, held=t - (ready - GAP))
                self.hub.sendto(frame, ("127.0.0.1", self.hub_qemu))
            for src in (self.card, self.hub):
                try:
                    frame = src.recv(65536)
                except socket.timeout:
                    continue
                if src is self.hub:
                    if len(frame) >= 42 and frame[12:14] == b"\x08\x00" and frame[23] == 17:
                        ihl = (frame[14] & 15) * 4
                        seg = frame[14 + ihl:]
                        if struct.unpack("!H", seg[:2])[0] == 53:
                            self.dns_seen(seg, False)
                    self.card.sendto(frame, ("127.0.0.1", self.card_qemu))
                elif self.outgoing(frame):
                    self.hub.sendto(frame, ("127.0.0.1", self.hub_qemu))

    def close(self):
        self.stop.set()
        self.thread.join(2)
        self.card.close()
        self.hub.close()


# ---- Driving the browser
QCODES = {":": "shift-semicolon", "/": "slash", ".": "dot", "-": "minus", "_": "shift-minus", "?": "shift-slash",
          "=": "equal", "&": "shift-7", "~": "shift-grave_accent"}


def typed(text):
    return [QCODES.get(ch, ("shift-" + ch.lower()) if ch.isupper() else ch) for ch in text]


def qmp(sock, *args):
    subprocess.run([sys.executable, "tests/qmp.py", args[0], sock] + list(args[1:]), check=True,
                   stdout=subprocess.DEVNULL)


def to_png(ppm, png):
    try:
        from PIL import Image
        Image.open(ppm).save(png)
        return True
    except Exception:
        return False


def boot(url):
    out = os.path.join(SCRATCH, slug(url))
    os.makedirs(out, exist_ok=True)
    if not claim("loads", url, MAX_LOADS):
        print("realweb: %s has been loaded %d times already; not again" % (url, MAX_LOADS))
        return None
    disk = os.path.join(out, "disk.img")
    disk_image(disk)
    relay = Relay()
    sock = os.path.join(out, "qmp.sock")
    if os.path.exists(sock):
        os.remove(sock)
    cmd = ["timeout", str(BUDGET + 240), "qemu-system-x86_64", "-cpu", "max", "-smp", "1", "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none", "-vga", "std",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4", "-qmp", "unix:%s,server=on,wait=off" % sock,
           "-drive", "file=%s,format=raw,if=none,id=d0" % disk, "-device", "virtio-blk-pci,drive=d0,disable-modern=on"] + relay.net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/gweb.elf"]
    log = open(os.path.join(out, "serial.log"), "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            pass_fds=qemulock.pass_fds())
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace").replace("\r", "")
            lines.append((time.time(), line))
            log.write(line)
            log.flush()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()

    def wait(rx, seconds, since=0):
        rx = re.compile(rx)
        end = time.time() + seconds
        while time.time() < end:
            for t, l in lines[since:]:
                if rx.search(l):
                    return l
            if qemu.poll() is not None:
                return None
            time.sleep(0.1)
        return None

    res = {"url": url, "ready": False, "outcome": None, "settled": False}
    try:
        if wait(r"^gweb: ready", 180) is None:
            return finish(res, relay, lines, out, url)
        res["ready"] = True
        qmp(sock, "move", "504", "374")      # the pointer to the status line's right end
        mark = len(lines)
        t_enter = time.time()
        qmp(sock, "keys", *(["g"] + typed(url) + ["ret"]))
        got = wait(r"^gweb: (got|failed) ", BUDGET, mark)
        res["outcome"] = got.strip() if got else "no answer within %d s" % BUDGET
        # settle, within the budget: the log still for a while once nothing is pending. Pending: a
        # subresource fetch logged without its got/failed, or the last frame line still "loading".
        # After "images done" (the last phase) 5 s of stillness is enough; else 20 s (a long
        # layout or script run on the guest logs nothing).
        n, still = len(lines), 0.0
        first = os.path.join(out, "first.ppm")     # the screen at the first layout of the page
        if os.path.exists(first):
            os.remove(first)
        while time.time() - t_enter < BUDGET and qemu.poll() is None:
            time.sleep(0.5)
            # the first frame line after the first layout: the page painted (a dump 2 s after the
            # "laid out" line alone can still show the old page: painting a big page takes long)
            text = [l for _, l in lines[mark:]]
            laid = [k for k, l in enumerate(text) if l.startswith("gweb: laid out ")]
            if not os.path.exists(first) and laid and any(l.startswith("gweb: shown ") for l in text[laid[0]:]):
                time.sleep(1)
                qmp(sock, "dump", first)
                time.sleep(1)
                to_png(first, os.path.join(out, "first.png"))
            if len(lines) == n and not relay.held:
                still += 0.5
            else:
                n, still = len(lines), 0.0
                continue
            text = [l for _, l in lines[mark:]]
            pending = set()
            for l in text:
                m = re.match(r"^gweb: (sheet|import|script|request|image) (fetch|got|failed) (\S+)", l)
                if m:
                    (pending.add if m.group(2) == "fetch" else pending.discard)((m.group(1), m.group(3)))
            frames = [l for l in text if l.startswith("gweb: shown ")]
            loading = bool(frames) and frames[-1].rstrip().endswith("loading")
            done = got is not None and (got.startswith("gweb: failed") or any(l.startswith("gweb: images done") for l in text))
            if not pending and not loading and still >= (5.0 if done else 20.0):
                res["settled"] = True
                break
        res["seconds"] = round(time.time() - t_enter, 1)
        ppm = os.path.join(out, "ours.ppm")
        for f in ("ours.ppm", "ours.png", "ours2.ppm", "ours2.png"):
            if os.path.exists(os.path.join(out, f)):
                os.remove(os.path.join(out, f))
        if qemu.poll() is None:
            qmp(sock, "dump", ppm)
            time.sleep(1)
            to_png(ppm, os.path.join(out, "ours.png"))
            # a second screen: one page down
            qmp(sock, "keys", "spc")
            time.sleep(4)
            ppm2 = os.path.join(out, "ours2.ppm")
            qmp(sock, "dump", ppm2)
            time.sleep(1)
            to_png(ppm2, os.path.join(out, "ours2.png"))
            mark = len(lines)
            qmp(sock, "keys", "q")
            res["bye"] = wait(r"^gweb: bye", 120, mark) is not None
            time.sleep(1)
    finally:
        qemu.terminate()
        try:
            qemu.wait(10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()
        reader.join(5)
        log.close()
        if os.path.exists(disk):
            os.remove(disk)
    return finish(res, relay, lines, out, url)


KEEP = re.compile(r"^(gweb: (fetch|got|failed|took|title|laid out|sheet|import|script|request|image|images done|console|time|trust|"
                  r"refresh|stopped|\d+ trust)|process |panic|.*(fault|out of memory|killed))")


def finish(res, relay, lines, out, url):
    relay.close()
    res["dns"] = relay.dns
    res["connections"] = relay.conns
    res["lines"] = [l.rstrip("\n")[:400] for _, l in lines if KEEP.search(l)][:400]
    json.dump(res, open(os.path.join(out, "summary.json"), "w"), indent=1)
    note_connections(url, relay.conns)
    print("realweb: %s: %s; %d connections; %s s%s" % (url, res["outcome"], len(relay.conns), res.get("seconds"),
                                                       "" if res.get("settled") else " (not settled)"))
    for c in relay.conns:
        print("   %7.2f %-28s %s:%d held %.1f %s" % (c["t"], c["host"], c["ip"], c["port"], c["held"], c["sni"] or c["request"] or ""))
    return res


# ---- Chrome, through a proxy that spaces its requests to a host 5 s apart
class SpacingProxy:
    """An HTTP proxy on 127.0.0.1 for Chrome (run with --disable-http2 --disable-quic, so one
    request is one write burst on a connection). A plain-HTTP request is forwarded once 5 s have
    passed since the last request to its host; a CONNECT tunnel's client-to-server bytes are
    forwarded in bursts, and a burst that starts after 0.5 s of silence on its tunnel (a new
    request, or the ClientHello) waits for the same 5 s gap. Every request and tunnel is recorded."""

    def __init__(self):
        self.t0 = time.time()
        self.last, self.lock, self.log = {}, threading.Lock(), []
        self.sock, self.port = qemulock.tcp_listener(0)
        self.sock.listen(64)
        import ssl
        key, crt = os.path.join(SCRATCH, "proxy.key"), os.path.join(SCRATCH, "proxy.crt")
        if not os.path.exists(crt):
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", crt,
                            "-days", "30", "-subj", "/CN=realweb proxy"], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.server_ctx.load_cert_chain(crt, key)
        self.server_ctx.set_alpn_protocols(["http/1.1"])
        self.stop = threading.Event()
        threading.Thread(target=self.accept, daemon=True).start()

    def gate(self, host):
        with self.lock:
            t = time.time()
            at = max(t, self.last.get(host, -1e9) + GAP)
            self.last[host] = at
        if at > t:
            time.sleep(at - t)

    def accept(self):
        self.sock.settimeout(0.5)
        while not self.stop.is_set():
            try:
                c, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def serve(self, c):
        try:
            head = b""
            while b"\r\n\r\n" not in head:
                more = c.recv(65536)
                if not more:
                    return
                head += more
            line = head.split(b"\r\n", 1)[0].decode("latin-1")
            method, target = line.split(" ")[:2]
            if method == "CONNECT":
                # Chrome's TLS ends here (a throwaway certificate; Chrome runs with
                # --ignore-certificate-errors, http/1.1 only); each request it sends inside is
                # forwarded on its own verified TLS connection to the real host, spaced.
                host, port = target.rsplit(":", 1)
                if self.denied(host):
                    c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                    self.log.append({"t": round(time.time() - self.t0, 2), "host": host, "kind": "refused"})
                    return
                c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                c = self.server_ctx.wrap_socket(c, server_side=True)
                head = b""
                while b"\r\n\r\n" not in head:
                    more = c.recv(65536)
                    if not more:
                        return
                    head += more
                line = head.split(b"\r\n", 1)[0].decode("latin-1")
                method, path = line.split(" ")[:2]
                self.forward(c, head, method, host, int(port), path, True)
            else:
                from urllib.parse import urlsplit
                u = urlsplit(target)
                if self.denied(u.hostname):
                    c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                    self.log.append({"t": round(time.time() - self.t0, 2), "host": u.hostname, "kind": "refused"})
                    return
                path = (u.path or "/") + ("?" + u.query if u.query else "")
                self.forward(c, head, method, u.hostname, u.port or 80, path, False)
        except (OSError, ValueError):
            pass
        finally:
            c.close()

    DENY = ("google.com", "gstatic.com", "googleapis.com", "gvt1.com", "gvt2.com", "googleusercontent.com",
            "doubleclick.net", "google-analytics.com", "googletagmanager.com")

    def denied(self, host):
        """Chrome's own services (time, accounts, updates) and the commonest trackers: not page content we
        need, so not sent."""
        return host is None or any(host == d or host.endswith("." + d) for d in self.DENY)

    def forward(self, c, head, method, host, port, path, tls):
        self.log.append({"t": round(time.time() - self.t0, 2), "host": host, "port": port, "kind": method,
                         "request": method + " " + path[:150]})
        if method != "GET":
            c.sendall(b"HTTP/1.1 405 Not Allowed\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return
        self.gate(host)
        self.log.append({"t": round(time.time() - self.t0, 2), "host": host, "port": port, "kind": "sent",
                         "request": path[:150]})
        hdrs = [h for h in head.split(b"\r\n\r\n", 1)[0].split(b"\r\n")[1:]
                if not h.lower().startswith((b"proxy-", b"connection:", b"keep-alive:", b"cookie:"))]
        req = ("GET %s HTTP/1.1\r\n" % path).encode() + b"\r\n".join(hdrs) + b"\r\nConnection: close\r\n\r\n"
        s = socket.create_connection((host, port), 20)
        if tls:
            import ssl
            s = ssl.create_default_context().wrap_socket(s, server_hostname=host)
        s.sendall(req)
        while True:
            d = s.recv(65536)
            if not d:
                break
            c.sendall(d)
        s.close()

    def close(self):
        self.stop.set()
        self.sock.close()


def chrome(url):
    out = os.path.join(SCRATCH, slug(url))
    os.makedirs(out, exist_ok=True)
    if not claim("chrome", url, MAX_CHROME):
        print("realweb: Chrome has loaded %s already; not again" % url)
        return
    prof = os.path.join(SCRATCH, "chrome-profile-" + slug(url))
    png = os.path.join(out, "chrome.png")
    proxy = SpacingProxy()
    cmd = ["timeout", "300", "google-chrome", "--headless=new", "--disable-gpu", "--no-first-run",
           "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
           "--disable-sync", "--disable-component-update", "--metrics-recording-only", "--mute-audio",
           "--disable-http2", "--disable-quic", "--ignore-certificate-errors", "--disable-features=OptimizationHints,MediaRouter,Translate,AutofillServerCommunication",
           "--proxy-server=http://127.0.0.1:%d" % proxy.port, "--proxy-bypass-list=<-loopback>",
           "--user-data-dir=" + prof, "--user-agent=" + UA, "--window-size=1024,768", "--hide-scrollbars",
           "--virtual-time-budget=20000", "--screenshot=" + png, url]
    t = time.time()
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    proxy.close()
    json.dump(proxy.log, open(os.path.join(out, "chrome-net.json"), "w"), indent=1)
    with _ledger_lock:
        l = ledger()
        l.setdefault("chrome_requests", []).extend(dict(e, page=url) for e in proxy.log)
        save_ledger(l)
    hosts = {}
    for e in proxy.log:
        if e["kind"] == "sent":
            hosts[e["host"]] = hosts.get(e["host"], 0) + 1
    print("realweb: chrome %s: exit %d, %s, %.0f s; requests by host %s" % (
        url, r.returncode, "png" if os.path.exists(png) else "no png", time.time() - t, hosts))
    subprocess.run(["rm", "-rf", prof])


def chrome_offline(url):
    """Chrome's rendering of the page's saved source (--source), with every network request
    refused (a proxy address nothing listens on): for a page whose one Chrome load failed. Its
    subresources are missing, so it shows the HTML and inline styles only."""
    out = os.path.join(SCRATCH, slug(url))
    src = os.path.join(out, "source.html")
    if not os.path.exists(src):
        print("realweb: no saved source for %s (--source first)" % url)
        return
    page = os.path.join(out, "offline.html")
    open(page, "wb").write(open(src, "rb").read())
    dead, port = qemulock.closed_port()
    prof = os.path.join(SCRATCH, "chrome-profile-offline")
    png = os.path.join(out, "chrome-offline.png")
    r = subprocess.run(["timeout", "60", "google-chrome", "--headless=new", "--disable-gpu", "--no-first-run",
                        "--disable-background-networking", "--disable-component-update", "--disable-sync",
                        "--proxy-server=http://127.0.0.1:%d" % port, "--proxy-bypass-list=<-loopback>",
                        "--user-data-dir=" + prof, "--window-size=1024,768", "--hide-scrollbars",
                        "--virtual-time-budget=5000", "--screenshot=" + png, "file://" + page],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    dead.close()
    subprocess.run(["rm", "-rf", prof])
    print("realweb: chrome offline %s: exit %d, %s" % (url, r.returncode, "png" if os.path.exists(png) else "no png"))


def pair():
    from PIL import Image, ImageDraw
    for d in sorted(os.listdir(SCRATCH)):
        p = os.path.join(SCRATCH, d)
        ours, ch = os.path.join(p, "ours.png"), os.path.join(p, "chrome.png")
        if not os.path.isdir(p) or not os.path.exists(ours):
            continue
        offline = not os.path.exists(ch) and os.path.exists(os.path.join(p, "chrome-offline.png"))
        if offline:
            ch = os.path.join(p, "chrome-offline.png")
        a = Image.open(ours).convert("RGB")
        b = Image.open(ch).convert("RGB") if os.path.exists(ch) else Image.new("RGB", (1024, 768), (128, 128, 128))
        img = Image.new("RGB", (a.width + 16 + b.width, max(a.height, b.height) + 24), (40, 40, 40))
        img.paste(a, (0, 24))
        img.paste(b, (a.width + 16, 24))
        dr = ImageDraw.Draw(img)
        dr.text((8, 6), "rattle-os gweb", fill=(255, 255, 255))
        dr.text((a.width + 24, 6), "headless Chrome" + (" (offline: the saved HTML, no subresources)" if offline else
                                                         "" if os.path.exists(ch) else " (none)"), fill=(255, 255, 255))
        img.save(os.path.join(SCRATCH, "pair-%s.png" % d))
        print(os.path.join(SCRATCH, "pair-%s.png" % d))


def fetch_source(url):
    """The page's own response, once, with curl (User-Agent: rattle-os, nothing else added): the source
    the local reproductions are cut from. It counts as one of the page's 3 loads."""
    out = os.path.join(SCRATCH, slug(url))
    os.makedirs(out, exist_ok=True)
    if not claim("loads", url, MAX_LOADS):
        print("realweb: %s has been loaded %d times already; not again" % (url, MAX_LOADS))
        return
    r = subprocess.run(["timeout", "60", "curl", "-sS", "-A", UA, "--compressed", "-D", os.path.join(out, "source.head"),
                        "-o", os.path.join(out, "source.html"), "-w", "%{http_code} %{size_download}", url],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    host = re.sub(r"^[a-z]+://([^/:]+).*$", r"\1", url)
    with _ledger_lock:
        l = ledger()
        l["connections"].append({"t": 0, "host": host, "port": 443 if url.startswith("https") else 80, "page": url,
                                 "held": 0, "sni": None, "request": "curl GET (source)"})
        save_ledger(l)
    print("realweb: source %s: %s" % (url, r.stdout.decode().strip()))


def show_ledger():
    l = ledger()
    by, byc = {}, {}
    for c in l["connections"]:
        by[c["host"]] = by.get(c["host"], 0) + 1
    pages = {}
    for e in l.get("chrome_requests", []):
        pages.setdefault(e["page"], []).append(e)
    for page, es in pages.items():
        kind = "sent" if any(e["kind"] == "sent" for e in es) else "GET"
        for e in es:
            if e["kind"] == kind:
                byc[e["host"]] = byc.get(e["host"], 0) + 1
    print("requests by host (ours + curl | Chrome):")
    for h in sorted(set(by) | set(byc), key=lambda h: -(by.get(h, 0) + byc.get(h, 0))):
        print("%4d %4d %s" % (by.get(h, 0), byc.get(h, 0), h))
    print("loads:", json.dumps(l["loads"], indent=1))
    print("chrome:", json.dumps(l["chrome"], indent=1))


def main():
    os.makedirs(SCRATCH, exist_ok=True)
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    if args[0] == "--ledger":
        show_ledger()
        return 0
    if args[0] == "--pair":
        pair()
        return 0
    if args[0] == "--source":
        for u in args[1:]:
            fetch_source(u)
            time.sleep(GAP)
        return 0
    if args[0] == "--chrome-offline":
        for u in args[1:]:
            chrome_offline(u)
        return 0
    if args[0] == "--chrome":
        for u in args[1:]:
            chrome(u)
        return 0
    for f in ("build/nucleus.elf", "build/gweb.elf"):
        if not os.path.exists(f):
            print("realweb: %s is missing (make build/nucleus.elf build/gweb.elf)" % f)
            return 1
    qemulock.hold()
    for u in args:
        boot(u)
    return 0


if __name__ == "__main__":
    sys.exit(main())
