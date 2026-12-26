#!/usr/bin/env python3
"""What the browser remembers across boots (wave 36, persist: system/nav's `Persist`, the
profile's file in the store on the disk), on the nucleus, driven over QMP like tests/cookies.py.

The rig of tests/web.py (its server, DNS and relay, its models of the browser and the screen),
with a few pages of its own. Two boots of build/web.elf on one disk image:

1. Open /index.doc, /about.doc (bookmarked with m), /titled.html (an HTML page with a <title>,
   bookmarked), /remember (sets a persistent cookie `keep=yes; Max-Age=86400` and a session
   cookie `sess=1`), then quit: the profile is saved (log `web: profile saved ... (quit)`).
2. Boot again on the same disk: the log says the profile came back (4 visits, 2 bookmarks,
   1 cookie). Open about:history and about:bookmarks (each screen pixel-checked against the
   model: the pages are built here from nav's `history_doc` / `bookmarks_doc` as specified, a
   heading then one link line per visit / bookmark, laid out and drawn by tests/web.py's model).
   Type g and the start of an address: the completion from the history is shown at the right of
   the status line (pixel-checked); Tab takes it and Enter loads it. Open /check: the request
   carries `Cookie: keep=yes` (the persistent cookie, not the session cookie). Quit.

With `--corrupt` (wave 36 step 5) the disk is made here holding a profile file whose bytes are a
valid profile's with one byte changed (the store's record is valid: its hash is the new bytes'):
the browser logs that it does not decode and starts empty (about:history empty, pixel-checked);
quitting with no activity writes nothing (the file is kept); a third boot still finds it
undecodable; then a visit and quit save a new profile over it, and a fourth boot loads it.

The serial logs are build/persist-N.log; the dumps build/persist-*.ppm. Exit status 0 on a pass.
"""
import hashlib, importlib.util, os, struct, subprocess, sys, threading, time
sys.dont_write_bytecode = True

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)
spec = importlib.util.spec_from_file_location("webrig", "tests/web.py")
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)
model = web.model

SITE = web.SITE
UA = b"User-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n"
TITLED = b"<!DOCTYPE html><html><head><title>A titled page</title></head><body><h1>Titled</h1><p>Its title is in its head.</p></body></html>\n"
web.PAGES.update({
    "/titled.html": (b"200 OK", b"text/html", TITLED, b""),
    "/remember": (b"200 OK", b"text/x-doc", b"# Remembered\n\nThis answer set two cookies.\n",
                  b"Set-Cookie: keep=yes; Max-Age=86400; Path=/\r\nSet-Cookie: sess=1; Path=/\r\n"),
    "/check": (b"200 OK", b"text/x-doc", b"# Checked\n", b""),
})


def get(path, cookie=b""):
    return b"GET %s HTTP/1.1\r\nHost: www.web.test\r\n%s%s\r\n" % (path, UA, cookie)


# ---- Models of what nav builds (specs/Persist.antt)
def link_line(url, title):
    label = bytes(32 if c in (10, 13) else c for c in title)
    return b"=> %s %s\n\n" % (url, label) if label else b"=> %s\n\n" % url


def history_page(visits):
    """`history_doc` printed: a heading, then a link line per visit (newest first)."""
    return b"# History\n\n" + b"".join(link_line(u, t) for u, t in visits if b" " not in u and b"\n" not in u)


def bookmarks_page(marks):
    return b"# Bookmarks\n\n" + b"".join(link_line(u, t) for u, t in marks if b" " not in u and b"\n" not in u)


# ---- A profile file, as system/profile writes it (its README, "The file"), and a store log
def le(n, k):
    return n.to_bytes(k, "little")


def enc_str(s):
    return le(len(s), 4) + s


def encode_profile(cookies, visits, marks):
    body = b"RPRF\x01" + le(len(cookies), 4)
    for (name, value, domain, path, host_only, secure, http_only, expiry) in cookies:
        body += enc_str(name) + enc_str(value) + enc_str(domain) + enc_str(path)
        body += bytes([host_only, secure, http_only]) + (b"\x00" if expiry is None else b"\x01" + le(expiry, 8))
    body += le(len(visits), 4) + b"".join(enc_str(u) + enc_str(t) + le(tm, 8) for u, t, tm in visits)
    body += le(len(marks), 4) + b"".join(enc_str(u) + enc_str(t) for u, t in marks)
    return body + le(web.crc32c(body), 4)


def put_record(o):
    head = b"\x03" + hashlib.sha256(o).digest() + struct.pack("<Q", len(o))
    return head + struct.pack("<I", web.crc32c(head)) + o


def root_record(h):
    head = b"\x02" + h
    return head + struct.pack("<I", web.crc32c(head))


def directory(entries):
    """names' encoding: RDIR, then per entry (sorted) its length, the name, the hash."""
    return b"RDIR" + b"".join(bytes([len(n)]) + n + h for n, h in sorted(entries))


def corrupt_disk(path, ders):
    good = encode_profile([], [(SITE.encode() + b"/old.doc", b"Old", 1700000000)], [(SITE.encode() + b"/old.doc", b"Old")])
    bad = bytearray(good)
    bad[12] ^= 0x01            # one byte of the body: the CRC-32C no longer matches
    bad = bytes(bad)
    d = directory([(b"browser.profile", hashlib.sha256(bad).digest())])
    log = b"".join(put_record(o) for o in [web.STORE_DOC, web.ANCHOR_TAG + ders["rroot"], web.ANCHOR_TAG + ders["eroot"], bad, d])
    log += root_record(hashlib.sha256(d).digest())
    open(path, "wb").write(log + bytes(1048576 - len(log)))
    return bad


# ---- Booting and driving
class Boot:
    """One boot of build/web.elf on `disk`, with the rig's server (shared across boots)."""

    def __init__(self, server, disk, n):
        self.server, self.disk, self.n = server, disk, n
        self.lines = []

    def run(self, steps):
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
                                         stop, counts, dns, False, {web.PORT: self.server.port}))
        relayer.start()
        sock = "build/persist.qmp"
        cmd = ["timeout", "600", "qemu-system-x86_64", "-cpu", "max", "-smp", "1", "-m", "256M",
               "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none", "-vga", "std",
               "-device", "isa-debug-exit,iobase=0xf4,iosize=4", "-qmp", "unix:%s,server=on,wait=off" % sock,
               "-drive", "file=%s,format=raw,if=none,id=d0" % self.disk,
               "-device", "virtio-blk-pci,drive=d0,disable-modern=on"] + net + [
               "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
               "-kernel", "build/nucleus.elf", "-initrd", "build/web.elf"]
        log = open("build/persist-%d.log" % self.n, "w")
        qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                pass_fds=web.qemulock.pass_fds())
        lines = self.lines

        def read_serial():
            for raw in qemu.stdout:
                line = raw.decode("utf-8", "replace")
                lines.append(line)
                log.write(line)
                log.flush()

        reader = threading.Thread(target=read_serial, daemon=True)
        reader.start()
        ok = web.wait(lines, "web: ready\n", 90)
        try:
            for step in steps:
                if not ok:
                    break
                if step[0] == "dump":
                    time.sleep(1.5)
                    web.qmp(sock, "dump", "build/persist-%s.ppm" % step[1])
                elif step[0] == "keys":
                    web.qmp(sock, "keys", *step[1])
                    if step[2] is not None:
                        ok = web.wait(lines, step[2] + "\n", 120)
                    else:
                        time.sleep(1.5)
                elif step[0] == "wait":
                    ok = web.wait(lines, step[1] + "\n", 120)
            for _ in range(300):
                if not ok or any("process 1 (build/web.elf) exited with status 0" in l for l in lines):
                    break
                time.sleep(0.1)
            else:
                print("FAIL persist: the program did not exit with status 0")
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
            log.close()
        if not ok:
            sys.stdout.writelines(lines[-15:])
        return ok

    def text(self):
        return "".join(self.lines).replace("\r", "")


def load(path):
    return ["g"] + web.typed(path) + ["ret"]


class Model:
    """tests/web.py's browser model, fed the same keys; m does nothing to the screen, Tab takes
    the completion; the about: pages answered as nav builds them from the profile given."""

    def __init__(self, visits, marks):
        web.ABOUT_PAGES[b"history"] = history_page(visits)
        web.ABOUT_PAGES[b"bookmarks"] = bookmarks_page(marks)
        self.b = web.Web()
        self.visits = visits    # the history the completion reads (newest first)
        self.pictures = {}

    def completion(self):
        b = self.b
        if not b.editing or not b.address:
            return None
        return next((u for u, _ in self.visits if u.startswith(b.address) and len(u) > len(b.address)), None)

    def keys(self, ks):
        for k in ks:
            if k == "tab":
                c = self.completion()
                if c is not None:
                    self.b.address = c[:120]
            elif k == "m" and not self.b.editing and self.b.page.typing() is None:
                continue    # the bookmark key: the screen does not change
            else:
                self.b.key(web.key_byte(k))

    def picture(self):
        s = self.b.picture()
        c = self.completion()
        if c is not None:
            text = (b"Tab: " + c)[:60]
            width = 8 * len(text) + 16
            s.fill_rect(model.W - width, model.H - 24, width, 24, web.LOAD_BG)
            s.text(model.W - width + 8, model.H - 20, text, web.BAR_TEXT, web.LOAD_BG)
        return s


def drive(boot, m, steps):
    """Runs the steps on the guest and on the model; the model's pictures for the dumps."""
    want = {}
    for step in steps:
        if step[0] == "keys":
            m.keys(step[1])
        elif step[0] == "dump":
            want[step[1]] = m.picture()
    ok = boot.run(steps)
    for name, pic in want.items():
        path = "build/persist-%s.ppm" % name
        if not os.path.exists(path):
            print("FAIL persist: no dump %s" % path)
            ok = False
        elif not model.compare(path, pic):
            ok = False
    return ok


def check(results):
    ok = True
    for good, what in results:
        print(("  ok: " if good else "FAIL persist: ") + what)
        ok = ok and good
    return ok


def main_two_boots(server, disk):
    s = SITE.encode()
    visits1 = [(s + b"/remember", b"Remembered"), (s + b"/titled.html", b"A titled page"),
               (s + b"/about.doc", b"About"), (s + b"/index.doc", b"A test site")]
    marks = [(s + b"/about.doc", b"About"), (s + b"/titled.html", b"A titled page")]
    steps1 = [
        ("keys", load(SITE + "/index.doc"), "web: got %s/index.doc (A test site)" % SITE),
        ("keys", load(SITE + "/about.doc"), "web: got %s/about.doc (About)" % SITE),
        ("keys", ["m"], "web: bookmark added %s/about.doc" % SITE),
        ("keys", load(SITE + "/titled.html"), "web: got %s/titled.html (A titled page)" % SITE),
        ("keys", ["m"], "web: bookmark added %s/titled.html" % SITE),
        ("keys", load(SITE + "/remember"), "web: got %s/remember (Remembered)" % SITE),
        ("keys", ["q"], "web: bye"),
    ]
    b1 = Boot(server, disk, 1)
    ok = drive(b1, Model([], []), steps1)
    t1 = b1.text()
    ok = check([
        ("web: no profile on the disk; starting empty\n" in t1, "boot 1: no profile at first"),
        ("web: profile saved " in t1 and "bookmarks (quit)\n" in t1, "boot 1: the profile saved at quit"),
        ("4 visits, 2 bookmarks (quit)" in t1, "boot 1: 4 visits, 2 bookmarks saved"),
    ]) and ok
    steps2 = [
        ("wait", "web: profile: 4 visits, 2 bookmarks, 1 cookies"),
        ("keys", load("about:history"), "web: page about:history (History)"),
        ("dump", "history"),
        ("keys", load("about:bookmarks"), "web: page about:bookmarks (Bookmarks)"),
        ("dump", "bookmarks"),
        ("keys", ["g"] + web.typed(SITE + "/ti"), None),
        ("dump", "complete"),
        ("keys", ["tab"], None),
        ("dump", "completed"),
        ("keys", ["ret"], "web: got %s/titled.html (A titled page)" % SITE),
        ("keys", load(SITE + "/check"), "web: got %s/check (Checked)" % SITE),
        ("keys", ["q"], "web: bye"),
    ]
    b2 = Boot(server, disk, 2)
    ok = drive(b2, Model(visits1, marks), steps2) and ok
    t2 = b2.text()
    want_requests = [get(b"/index.doc"), get(b"/about.doc"), get(b"/titled.html"), get(b"/remember"),
                     get(b"/titled.html", b"Cookie: keep=yes\r\n"), get(b"/check", b"Cookie: keep=yes\r\n")]
    ok = check([
        ("web: profile: 4 visits, 2 bookmarks, 1 cookies\n" in t2, "boot 2: the profile came back"),
        (server.requests == want_requests, "the server's requests: the persistent cookie (only) sent after the reboot"),
        ("6 visits, 2 bookmarks (quit)" in t2, "boot 2: the profile saved again with the new visits"),
    ]) and ok
    if server.requests != want_requests:
        print("  the server got: %r" % server.requests)
    return ok


def main_corrupt(server, disk, ders):
    s = SITE.encode()
    corrupt_disk(disk, ders)
    before = open(disk, "rb").read()
    steps = [
        ("wait", "web: profile: 0 visits, 0 bookmarks, 0 cookies"),
        ("keys", load("about:history"), "web: page about:history (History)"),
        ("dump", "corrupt"),
        ("keys", ["q"], "web: bye"),
    ]
    b1 = Boot(server, disk, 3)
    ok = drive(b1, Model([], []), steps)
    t1 = b1.text()
    unchanged = open(disk, "rb").read() == before
    b2 = Boot(server, disk, 4)
    steps2 = [
        ("wait", "web: profile: 0 visits, 0 bookmarks, 0 cookies"),
        ("keys", load(SITE + "/index.doc"), "web: got %s/index.doc (A test site)" % SITE),
        ("keys", ["q"], "web: bye"),
    ]
    ok = drive(b2, Model([], []), steps2) and ok
    t2 = b2.text()
    b3 = Boot(server, disk, 5)
    ok = b3.run([("wait", "web: profile: 1 visits, 0 bookmarks, 0 cookies"), ("keys", ["q"], "web: bye")]) and ok
    t3 = b3.text()
    msg = "web: the profile on the disk does not decode; starting empty (the file is kept)\n"
    return check([
        (msg in t1, "corrupt: logged, started empty"),
        ("web: profile saved" not in t1, "corrupt: nothing written with no activity"),
        (unchanged, "corrupt: the disk is byte for byte as it was (the bad file kept)"),
        (msg in t2, "corrupt: still undecodable at the next boot"),
        # the save is the quit's, or the timer's if the machine is slow enough for it to fire first
        ("web: profile saved" in t2 and ("1 visits, 0 bookmarks (quit)" in t2 or "1 visits, 0 bookmarks (timer)" in t2),
         "corrupt: a visit, then a save over it"),
        ("web: profile: 1 visits, 0 bookmarks, 0 cookies\n" in t3, "corrupt: the new profile loads"),
    ]) and ok


def main():
    web.qemulock.hold()
    ders, chains = web.tlsrig.make_certs()
    server = web.Server()
    try:
        if "--corrupt" in sys.argv:
            ok = main_corrupt(server, "build/persist-corrupt.img", ders)
            name = "persist --corrupt"
        else:
            disk = "build/persist-disk.img"
            web.disk_image(disk, [web.STORE_DOC, web.ANCHOR_TAG + ders["rroot"], web.ANCHOR_TAG + ders["eroot"]])
            ok = main_two_boots(server, disk)
            name = "persist"
    finally:
        server.close()
    print(("PASS " if ok else "FAIL ") + name)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
