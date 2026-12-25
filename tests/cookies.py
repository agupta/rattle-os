#!/usr/bin/env python3
"""Cookies in the browser on the network (wave 18; system/jar, wire's Set-Cookie, fetch's Cookie
header, nav's session jar), on the nucleus, driven over QMP like tests/forms.py.

The rig of tests/web.py (its server, now with /login.html, /login and /secret). The session:
open http://www.web.test:8092/secret by address (no cookie yet: "Please log in"); open
/login.html and submit its form by its button: a POST to /login, answered with a 303 to /secret
and four Set-Cookie headers (sid, a plain cookie; sec, Secure; evil, Domain=other.test; par,
Domain=web.test); the redirect's GET carries the cookies taken from that answer ("Welcome back");
then open /secret again by address: the later page still has them. The script checks the server's
requests byte for byte: the Cookie header is exactly "sid=abc123; par=1" (same path length, so in
creation order), never the Secure cookie over http and never the cookie for another domain.
"""
import importlib.util, os, subprocess, sys, threading, time
sys.dont_write_bytecode = True

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(root)
spec = importlib.util.spec_from_file_location("webrig", "tests/web.py")
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)

SITE = web.SITE
UA = b"User-Agent: rattle-os\r\nAccept-Encoding: gzip, deflate\r\n"
COOKIE = b"Cookie: sid=abc123; par=1\r\n"


def get(path, cookie=b""):
    return b"GET %s HTTP/1.1\r\nHost: www.web.test\r\n%s%s\r\n" % (path, UA, cookie)


def post(path, body, cookie=b""):
    return (b"POST %s HTTP/1.1\r\nHost: www.web.test\r\n%sContent-Type: application/x-www-form-urlencoded\r\n"
            b"Content-Length: %d\r\n%s\r\n%s" % (path, UA, len(body), cookie, body))


REQUESTS = [get(b"/secret"), get(b"/login.html"), post(b"/login", b"user=ann"),
            get(b"/secret", COOKIE), get(b"/secret", COOKIE)]


def session():
    """("keys", [...]) then the line to wait for; ("dump", name)."""
    def load(path):
        return ["g"] + web.typed(SITE + path) + ["ret"]
    welcome = "web: got %s/secret (Welcome back)" % SITE
    return [
        ("keys", load("/secret"), "web: got %s/secret (Please log in)" % SITE),
        ("keys", load("/login.html"), "web: got %s/login.html (Log in)" % SITE),
        ("keys", ["f", "n", "ret"], welcome),
        ("dump", "a"),
        ("keys", load("/secret"), welcome),
        ("keys", ["q"], "web: bye"),
    ]


def main():
    log_path = "build/cookies.log"
    disk = "build/cookies-disk.img"
    web.qemulock.hold()
    ders, chains = web.tlsrig.make_certs()
    web.disk_image(disk, [web.STORE_DOC, web.ANCHOR_TAG + ders["rroot"], web.ANCHOR_TAG + ders["eroot"]])
    if os.path.exists("build/cookies-a.ppm"):
        os.remove("build/cookies-a.ppm")
    server = web.Server()
    pages = {}
    tls = web.tlsrig.TlsServer(8443, *chains["rsa"], pages)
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
                                     stop, counts, dns, False, {8443: tls.host_port, web.PORT: server.port}))
    relayer.start()
    sock = "build/cookies.qmp"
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
        for step in session():
            if not ok:
                break
            if step[0] == "dump":
                time.sleep(1)
                web.qmp(sock, "dump", "build/cookies-%s.ppm" % step[1])
                continue
            web.qmp(sock, "keys", *step[1])
            if step[2] is not None:
                ok = web.wait(lines, step[2] + "\n", 120)
            else:
                time.sleep(2)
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
        tls.close()
        log.close()
    if not ok:
        sys.stdout.writelines(lines[-15:])
    text = "".join(lines).replace("\r", "")
    checks = [
        (server.requests == REQUESTS, "the server's requests, in order: %d" % len(REQUESTS)),
        (not any(b"sec=" in r or b"evil=" in r for r in server.requests), "no Secure cookie over http, no cookie for another domain"),
        ("web: submit POST %s/login body user=ann\n" % SITE in text, "the login form's POST"),
        (len(tls.requests) == 0, "nothing asked of the TLS server"),
        (os.path.exists("build/cookies-a.ppm"), "a screen dump"),
        ("process 1 (build/web.elf) exited with status 0" in text, "the program exited with status 0"),
    ]
    for good, what in checks:
        print(("  ok: " if good else "FAIL cookies: ") + what)
        ok = ok and good
    if server.requests != REQUESTS:
        print("  the server got: %r" % server.requests)
    print("PASS cookies" if ok else "FAIL cookies (log: %s)" % log_path)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
