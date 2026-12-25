#!/usr/bin/env python3
"""Two desktop browser windows share one profile (wave 36, system/desktop's network thread lends
its one jar and one profile to the session it steps: `nav::Session::share_with`), and the main
thread, which owns the disk, saves it as `browser.profile` in the root directory; on the nucleus,
driven over QMP, twice on one disk. Checked by the serial log and the server's requests (no
screen model: tests/desktop.py checks the desktop's pixels).

The disk starts with a root directory binding `browser.profile` to an empty profile (the desktop
saves the profile only where that file is: it does not add a file to the user's store itself).

First boot: Alt-Tab to the first browser, which opens /remember (a persistent cookie
`keep=yes; Max-Age=86400` and a session cookie) and bookmarks it with m; F2 opens a second browser,
which opens about:history: n and Enter follow its first link, the first window's visit (so the
second window sees the first's history); then /check, whose request carries both cookies the first
window got (one jar); q closes the second window, and the profile is saved (log
`desktop: profile saved`). Second boot: the profile has the three visits, the bookmark and the
persistent cookie; the first browser opens about:bookmarks and follows its link, sending
`Cookie: keep=yes` (the session cookie is gone).

Logs: build/deskpersist1.log, build/deskpersist2.log. Exit status 0 on a pass.
"""
import hashlib, importlib.util, os, re, sys, threading, time
sys.dont_write_bytecode = True

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


persist = module("persistrig", "tests/persist.py")   # its pages (/remember, /check) and file encoders
web = persist.web
fetchrig = web.fetchrig
SITE = web.SITE
UA = b"User-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n"


def typed(text):
    names = {" ": "spc", '"': "shift-apostrophe", ":": "shift-semicolon", "/": "slash", ".": "dot", "-": "minus"}
    return [names.get(c, c) for c in text]


def qmp(sock, *args):
    import subprocess
    subprocess.run([sys.executable, "tests/qmp.py", args[0], sock] + list(args[1:]), check=True,
                   stdout=subprocess.DEVNULL)


def wait(lines, text, seconds=90):
    for _ in range(seconds * 10):
        if any(text in l.replace("\r", "") for l in lines):
            return True
        time.sleep(0.1)
    print("FAIL deskpersist: %r never appeared" % text.strip())
    return False


def make_disk(path):
    empty = persist.encode_profile([], [], [])
    d = persist.directory([(b"browser.profile", hashlib.sha256(empty).digest())])
    log = persist.put_record(empty) + persist.put_record(d) + persist.root_record(hashlib.sha256(d).digest())
    open(path, "wb").write(log + bytes((1 << 20) - len(log)))


def boot(name, disk, steps, net):
    import subprocess
    sock = "build/%s.qmp" % name
    cmd = ["timeout", "600", "qemu-system-x86_64", "-cpu", "max", "-m", "256M",
           "-display", "none", "-serial", "stdio", "-no-reboot", "-nic", "none", "-vga", "std",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4", "-qmp", "unix:%s,server=on,wait=off" % sock,
           "-drive", "file=%s,format=raw,if=none,id=d0" % disk, "-device", "virtio-blk-pci,drive=d0,disable-modern=on"] + net + [
           "-device", "virtio-net-pci,netdev=n0,disable-modern=on,romfile=,mac=52:54:00:12:34:56",
           "-kernel", "build/nucleus.elf", "-initrd", "build/desktop.elf"]
    log = open("build/%s.log" % name, "w")
    qemu = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            pass_fds=web.qemulock.pass_fds())
    lines = []

    def read_serial():
        for raw in qemu.stdout:
            line = raw.decode("utf-8", "replace")
            lines.append(line)
            log.write(line)
            log.flush()

    reader = threading.Thread(target=read_serial, daemon=True)
    reader.start()
    ok = wait(lines, "desktop: ready\n") and wait(lines, "desktop: web 1: open about:home\n")
    try:
        time.sleep(2)
        for keys, want in steps:
            if not ok:
                break
            for k in keys:
                qmp(sock, "keys", k)
                time.sleep(0.05)
            for w in want:
                ok = ok and wait(lines, w)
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
    if not ok:
        sys.stdout.writelines(lines[-15:])
    return ok, "".join(lines).replace("\r", "")


def get(path, cookie=b""):
    return b"GET %s HTTP/1.1\r\nHost: www.web.test\r\n%s%s\r\n" % (path, UA, cookie)


def main():
    web.qemulock.hold()
    disk = "build/deskpersist-disk.img"
    make_disk(disk)
    server = web.Server()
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
                                     stop, counts, dns, False, {web.PORT: server.port}))
    relayer.start()
    rem, chk = SITE + "/remember", SITE + "/check"
    first = [
        ([], ["desktop: web: profile: 0 visits, 0 bookmarks, 0 cookies\n"]),
        (["alt-tab", "g"] + typed(rem) + ["ret"], ["desktop: web 1: got %s (Remembered)" % rem]),
        (["m"], ["desktop: web 1: bookmark added %s\n" % rem]),
        (["f2"], ["desktop: web 2: open about:home\n"]),
        (["g"] + typed("about:history") + ["ret"], ["desktop: web 2: page about:history (History)"]),
        (["n", "ret"], ["desktop: web 2: fetch %s\n" % rem, "desktop: web 2: got %s (Remembered)" % rem]),
        (["g"] + typed(chk) + ["ret"], ["desktop: web 2: got %s (Checked)" % chk]),
        (["q"], ["desktop: profile saved ", "desktop: saved browser.profile, root "]),
    ]
    second = [
        ([], ["desktop: web: profile: 3 visits, 1 bookmarks, 1 cookies\n"]),
        (["alt-tab", "g"] + typed("about:bookmarks") + ["ret"], ["desktop: web 1: page about:bookmarks (Bookmarks)"]),
        (["n", "ret"], ["desktop: web 1: fetch %s\n" % rem, "desktop: web 1: got %s (Remembered)" % rem]),
    ]
    try:
        ok1, t1 = boot("deskpersist1", disk, first, net)
        ok2, t2 = boot("deskpersist2", disk, second, net) if ok1 else (False, "")
    finally:
        stop.set()
        relayer.join(2)
        server.close()
    want = [get(b"/remember"), get(b"/remember", b"Cookie: keep=yes; sess=1\r\n"),
            get(b"/check", b"Cookie: keep=yes; sess=1\r\n"), get(b"/remember", b"Cookie: keep=yes\r\n")]
    checks = [
        (ok1, "first boot: two windows, one history and one jar, saved when one closed"),
        (ok2, "second boot: the profile loaded, its bookmark followed"),
        (server.requests == want, "the server's requests: the second window sent the first window's cookies; "
                                  "after the reboot only the persistent one"),
    ]
    if server.requests != want:
        print("  the server got: %r" % server.requests)
    ok = True
    for good, what in checks:
        print(("  ok: " if good else "FAIL deskpersist: ") + what)
        ok = ok and good
    print("PASS deskpersist" if ok else "FAIL deskpersist")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
