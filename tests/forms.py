#!/usr/bin/env python3
"""Forms in the browser on the network (wave 17; system/browse/web, nav's form and formview,
html's forms, fetch's POST), on the nucleus, driven over QMP.

The rig of tests/web.py (its server, now with an /echo endpoint for GET and POST, its relay, DNS
and TLS servers), with its own session: open http://www.web.test:8092/form.html (two forms: a GET
with a text field, a hidden field and a submit button; a POST with a textarea, a checkbox and a
button), open the forms panel with `f`, and
- type into the text field and submit it with Enter (no button pressed);
- submit the first form by its button;
- type into the textarea and submit it with Enter: a POST;
- submit the second form by its button: a POST with the empty textarea and the button;
- on an https: page whose form goes to an http: address, try to submit: refused, with a message.
Each submission's answer is the echo page; the script checks the server's requests byte for byte
against the requests nav's spec derives (written out here from the URL Standard's serializer:
`urlencode`), the echo page shown (the log's "got" line), and dumps the screen with the panel open
(build/forms-a.ppm, the first form typed into) and after the POST (build/forms-b.ppm). The dumps
are not compared with a model: the panel is not in session.py's model.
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
TLS_FORM = b"""<html><body><h1>A form over TLS</h1><form action="http://www.web.test:8092/echo" method="post">
<input name="z" value="secret"><input type="submit"></form></body></html>"""


def urlencode(b):
    """The URL Standard's application/x-www-form-urlencoded byte serializer."""
    out = b""
    for c in b:
        if c == 32:
            out += b"+"
        elif c in b"*-._" or 48 <= c <= 57 or 65 <= c <= 90 or 97 <= c <= 122:
            out += bytes([c])
        else:
            out += b"%%%02X" % c
    return out


def data(pairs):
    return b"&".join(urlencode(n) + b"=" + urlencode(v) for n, v in pairs)


def get(path):
    return b"GET %s HTTP/1.1\r\nHost: www.web.test\r\n%s\r\n" % (path, UA)


def post(path, body):
    return (b"POST %s HTTP/1.1\r\nHost: www.web.test\r\n%sContent-Type: application/x-www-form-urlencoded\r\n"
            b"Content-Length: %d\r\n\r\n%s" % (path, UA, len(body), body))


Q1 = data([(b"q", b"old tea & cake"), (b"h", b"x y")])
Q2 = data([(b"q", b"old"), (b"h", b"x y"), (b"go", b"Find")])
B3 = data([(b"msg", b"hi there!")])
B4 = data([(b"msg", b""), (b"b", b"1")])
REQUESTS = [get(b"/form.html"), get(b"/echo?" + Q1), get(b"/form.html"), get(b"/echo?" + Q2),
            get(b"/form.html"), post(b"/echo?drop=1", B3), get(b"/form.html"), post(b"/echo?drop=1", B4)]


def session():
    """("keys", [...]) then the line to wait for; ("dump", name)."""
    load = ["g"] + web.typed(SITE + "/form.html") + ["ret"]
    got_form = "web: got %s/form.html (Forms)" % SITE
    return [
        ("keys", load, got_form),
        ("keys", ["f"], "web: form panel open"),
        ("keys", ["ret", "spc"] + web.typed("tea") + ["spc", "shift-7", "spc"] + web.typed("cakex") + ["backspace"], None),
        ("dump", "a"),
        ("keys", ["ret"], "web: got %s/echo?%s (ECHO GET /echo?%s)" % (SITE, Q1.decode(), Q1.decode())),
        ("keys", load, got_form),
        ("keys", ["f", "n", "ret"], "web: got %s/echo?%s (ECHO GET /echo?%s)" % (SITE, Q2.decode(), Q2.decode())),
        ("keys", load, got_form),
        ("keys", ["f", "n", "n", "ret"] + web.typed("hi") + ["spc"] + web.typed("there") + ["shift-1", "ret"],
         "web: got %s/echo?drop=1 (ECHO POST /echo?drop=1)" % SITE),
        ("dump", "b"),
        ("keys", load, got_form),
        ("keys", ["f", "n", "n", "n", "ret"], "web: got %s/echo?drop=1 (ECHO POST /echo?drop=1)" % SITE),
        ("keys", ["g"] + web.typed("https://rsa.https.test:8443/tform.html") + ["ret"],
         "web: got https://rsa.https.test:8443/tform.html (A form over TLS)"),
        ("keys", ["f", "ret", "x", "ret"], "web: form refused"),
        ("dump", "c"),
        ("keys", ["f"], None),
        ("keys", ["q"], "web: bye"),
    ]


def main():
    log_path = "build/forms.log"
    disk = "build/forms-disk.img"
    web.qemulock.hold()
    ders, chains = web.tlsrig.make_certs()
    web.disk_image(disk, [web.STORE_DOC, web.ANCHOR_TAG + ders["rroot"], web.ANCHOR_TAG + ders["eroot"]])
    for name in "abc":
        if os.path.exists("build/forms-%s.ppm" % name):
            os.remove("build/forms-%s.ppm" % name)
    server = web.Server()
    pages = {"/tform.html": web.tls_page(b"200 OK", b"text/html", TLS_FORM, b"")}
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
    sock = "build/forms.qmp"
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
                web.qmp(sock, "dump", "build/forms-%s.ppm" % step[1])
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
        ("web: submit GET %s/echo?%s\n" % (SITE, Q1.decode()) in text, "the typed GET submission"),
        ("web: submit POST %s/echo?drop=1 body %s\n" % (SITE, B3.decode()) in text, "the typed POST submission"),
        (len(tls.requests) == 1, "the https form page was fetched once, and its form not sent"),
        ("web: form refused" in text, "the https page's form to http: refused"),
        (all(os.path.exists("build/forms-%s.ppm" % n) for n in "abc"), "three screen dumps"),
        ("process 1 (build/web.elf) exited with status 0" in text, "the program exited with status 0"),
    ]
    for good, what in checks:
        print(("  ok: " if good else "FAIL forms: ") + what)
        ok = ok and good
    if server.requests != REQUESTS:
        print("  the server got: %r" % server.requests)
    print("PASS forms" if ok else "FAIL forms (log: %s)" % log_path)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
