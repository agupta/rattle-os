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

Wave 19 (forms2), first: controls in the page. Open http://www.web.test:8092/inline.html (a text
field "ann", a password, a hidden field, a submit button: html shows them in the page as doc field
blocks), dump it (build/forms-d.ppm); select the text field with n, Enter, erase "ann" and type
"bob", Esc; n to the password, Enter, type "s3cret" (shown as stars, with a caret), dump
(build/forms-e.ppm); Enter submits the form with no button: a POST of the values shown; b goes back
(the values still in the page, dump build/forms-f.ppm; wave 21: n and Enter on the button submit
the page brought back, its forms kept with the history); load the page again, n n n to the
button and Enter: the POST of its own values and the button. After every step the script waits for the frame line its model predicts, and compares
the three dumps pixel by pixel with the model's picture: session.py's browser (its controls typed
into in place) and doc's demo model (check.py: field blocks laid out as `field_shown`), the page
from html's model (model.py: the controls as field blocks), and the submission's data computed
here from the form as written (its controls in order, the values shown in the page).

Wave 21 (forms3): /checks.html has every kind of control: checkboxes, radio buttons, a select, a
textarea, a text field, a password, a hidden field, a button that only shows, a reset button and a
<button> that submits. Each is changed (Space, Enter, typing), dumped (build/forms-g.ppm), and the
button sends exactly the values shown; loaded again, changed, reset (build/forms-h.ppm: the values
as loaded) and sent: the values as loaded.

Wave 31 (inline): /sentence.html has a sentence with two controls in it (a text field and a
select), a label whose checkbox sits beside its text, and a text field too wide for the rest of
its line (it goes to the next line whole). Dumped as loaded (build/forms-i.ppm), then the text
field typed into (the rest of the sentence moves along its line), the select cycled and the
checkbox checked (build/forms-j.ppm); both pixel-checked against the model (doc's check.py lays a
run of joined blocks out as one flow); the button sends the values shown.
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
INLINE = [("user", "t", b"ann"), ("pw", "p", b""), ("t", "h", b"7"), ("go", "s", b"Sign in")]
I1 = data([(b"user", b"bob"), (b"pw", b"s3cret"), (b"t", b"7")])
I1B = data([(b"user", b"bob"), (b"pw", b"s3cret"), (b"t", b"7"), (b"go", b"Sign in")])
I2 = data([(b"user", b"ann"), (b"pw", b""), (b"t", b"7"), (b"go", b"Sign in")])
# Wave 21 (forms3): checkboxes, radio buttons and a select in the page. The form as written: its
# controls in order (name, kind: c checkbox, r radio, o select, t text, p password, h hidden,
# v a button that only shows, x reset, s submit; own value
# (a select's options: text, value); checked (a select's option chosen)).
CHECKS_HTML = b"""<!DOCTYPE html><html><head><title>Order</title></head><body><h1>Order</h1>
<form action="/echo" method="post"><p>Tea: <input type="checkbox" name="tea" checked>
Milk: <input type="checkbox" name="milk" value="yes"></p>
<p>Size: <input type="radio" name="size" value="s" checked> small
<input type="radio" name="size" value="l"> large</p>
<p>Drink: <select name="drink"><option value="t">Tea</option>
<option selected>Coffee</option><option value="w">Water</option></select></p>
<p>Note: <textarea name="note">no
sugar</textarea></p>
<p>Name: <input name="who" value="me"> PIN: <input type="password" name="pin"></p>
<input type="hidden" name="k" value="2"><button type="button">Help</button><button type="reset">Start again</button>
<button name="go" value="Order">Send order</button></form>
</body></html>
"""
CHECKS_FORM = (b"/echo", True, [("tea", "c", b"", True), ("milk", "c", b"yes", False), ("size", "r", b"s", True),
                                ("size", "r", b"l", False),
                                ("drink", "o", [(b"Tea", b"t"), (b"Coffee", b"Coffee"), (b"Water", b"w")], 1),
                                ("note", "t", b"no sugar", False), ("who", "t", b"me", False), ("pin", "p", b"", False),
                                ("k", "h", b"2", False), ("", "v", b"", False), ("", "x", b"", False), ("go", "s", b"Order", False)])
web.PAGES["/checks.html"] = (b"200 OK", b"text/html", CHECKS_HTML, b"")
C1 = data([(b"milk", b"yes"), (b"size", b"l"), (b"drink", b"w"), (b"note", b"no sugar ok"), (b"who", b"us"),
           (b"pin", b"42"), (b"k", b"2"), (b"go", b"Order")])
C2 = data([(b"tea", b"on"), (b"size", b"s"), (b"drink", b"Coffee"), (b"note", b"no sugar"), (b"who", b"me"), (b"pin", b""),
           (b"k", b"2"), (b"go", b"Order")])

# Wave 31 (inline): controls in the line of text.
NOTE = b"a note that is far too long to fit after its label on the same line, so it moves down to the next line"
SENTENCE_HTML = b"""<!DOCTYPE html><html><head><title>Sentence</title></head><body><h1>One line</h1>
<form action="/echo" method="post">
<p>My name is <input name="who" value="ann"> and I drink <select name="d"><option>tea</option><option>coffee</option></select> in the morning.</p>
<p><label><input type="checkbox" name="ok"> I agree to the terms</label></p>
<p>A long note, written out in full: <input name="note" value="%s"> (that is all).</p>
<input type="submit" name="go" value="Send"></form>
</body></html>
""" % NOTE
SENTENCE_FORM = (b"/echo", True, [("who", "t", b"ann", False), ("d", "o", [(b"tea", b"tea"), (b"coffee", b"coffee")], 0),
                                  ("ok", "c", b"", False), ("note", "t", NOTE, False), ("go", "s", b"Send", False)])
web.PAGES["/sentence.html"] = (b"200 OK", b"text/html", SENTENCE_HTML, b"")
S1 = data([(b"who", b"ann lee"), (b"d", b"coffee"), (b"ok", b"on"), (b"note", NOTE), (b"go", b"Send")])

REQUESTS = [get(b"/inline.html"), post(b"/echo", I1), post(b"/echo", I1B), get(b"/inline.html"), post(b"/echo", I2),
            get(b"/checks.html"), post(b"/echo", C1), get(b"/checks.html"), post(b"/echo", C2),
            get(b"/sentence.html"), post(b"/echo", S1),
            get(b"/form.html"), get(b"/echo?" + Q1), get(b"/form.html"), get(b"/echo?" + Q2),
            get(b"/form.html"), post(b"/echo?drop=1", B3), get(b"/form.html"), post(b"/echo?drop=1", B4)]


FORMS = {b"/inline.html": (web.INLINE_FORM[0], web.INLINE_FORM[1], [c + (False,) for c in web.INLINE_FORM[2]]),
         b"/checks.html": CHECKS_FORM, b"/sentence.html": SENTENCE_FORM}


class Inline(web.Web):
    """The model: tests/web.py's browser, its submissions computed from the page's form as written
    (`FORMS`: one form a page, control number i its control i) and the values and states shown in
    the page (field blocks; wave 21: a checkbox or radio button is checked when its key's letter
    is upper case), and its radio buttons chosen as nav's `form::choose` says."""

    def form(self):
        return next((f for path, f in FORMS.items() if self.page.target.endswith(path)), None)

    def choose(self, j):
        f = self.form()
        if f is None:
            return
        fields = web.model.fields_of(self.page.data)
        key = fields[j][0]
        n = int(key[1:5])
        if key[:1] == b"x" and f[2][n][1] == "x":
            # A reset (nav's reset_one): each block of the form as a freshly loaded page shows it.
            fresh = {int(k[1:5]): (k, v) for k, v in web.model.fields_of(web.answer(self.page.target)[1])}
            for i, (k, v) in enumerate(fields):
                m = int(k[1:5])
                if m < len(f[2]) and m in fresh:
                    self.page.set_field(i, fresh[m][0], fresh[m][1])
            return
        name, kind = f[2][n][0], f[2][n][1]
        if key[:1] == b"o" and kind == "o" and f[2][n][2]:
            opts = f[2][n][2]
            pick = (int(key[5:9]) + 1) % len(opts)
            self.page.set_field(j, b"o%04d%04d" % (n, pick), opts[pick][0])
            return
        if key[:1] not in (b"r", b"R") or kind != "r":
            return
        for i, (k, v) in enumerate(fields):
            m = int(k[1:5])
            if k[:1] in (b"r", b"R") and m == n:
                self.page.set_field(i, b"R" + k[1:], v)
            elif k[:1] in (b"r", b"R") and f[2][m][1] == "r" and f[2][m][0] == name and name:
                self.page.set_field(i, b"r" + k[1:], v)

    def submit(self, j):
        f = self.form()
        if f is None:
            return
        action, post, controls = f
        fields = web.model.fields_of(self.page.data)
        shown = {int(k[1:5]): (k, v) for k, v in fields}
        key = fields[j][0]
        pressed = int(key[1:5]) if key[:1] == b"s" else None
        pairs = []
        for i, (name, kind, own, on) in enumerate(controls):
            if kind in "tp":
                pairs.append((name.encode(), shown[i][1] if i in shown else own))
            elif kind == "h" or (kind == "s" and i == pressed):
                pairs.append((name.encode(), own))
            elif kind in "cr" and (shown[i][0][:1] in (b"C", b"R") if i in shown else on):
                pairs.append((name.encode(), own or b"on"))
            elif kind == "o":
                pick = int(shown[i][0][5:9]) if i in shown else on
                if pick < len(own):
                    pairs.append((name.encode(), own[pick][1]))
        body = web.form_body(pairs)
        url = web.resolve(self.page.target, action)
        self.loads.append((action, url))
        self.history.append(self.page)
        self.page = web.model.Page(url, web.echo_page(b"POST", action, body))
        self.page.secure = False


def inline_steps():
    """Wave 19: ("keys", [...]), ("esc",), ("dump", name); each with the model's frame after it."""
    return [
        ("keys", ["g"] + web.typed(SITE + "/inline.html") + ["ret"]),
        ("dump", "d"),
        ("keys", ["n", "ret", "backspace", "backspace", "backspace"] + web.typed("bob")),
        ("esc",),
        ("keys", ["n", "ret"] + web.typed("s3cret")),
        ("dump", "e"),
        ("keys", ["ret"]),
        ("keys", ["b"]),
        ("dump", "f"),
        # Wave 21: the page brought back with b submits again (its forms came back with it):
        # the values it shows, by the button.
        ("keys", ["n", "ret"]),
        ("keys", ["g"] + web.typed(SITE + "/inline.html") + ["ret"]),
        ("keys", ["n", "n", "n", "ret"]),
        # Wave 21: tea checked, size s chosen, Coffee and the note's text as loaded; clear tea with
        # Space, check milk with Enter, choose size l with Space (s cleared), Enter on the select
        # (Water), type " ok" after the note's text (its two lines shown as one), Esc; the name
        # "me" becomes "us", the PIN "42"; dump; Enter on the Help button (nothing), then submit
        # by the button: every control of the page, the server gets exactly the values shown.
        ("keys", ["g"] + web.typed(SITE + "/checks.html") + ["ret"]),
        ("keys", ["n", "spc", "n", "ret", "n", "n", "spc", "n", "ret", "n", "ret", "spc", "o", "k"]),
        ("esc",),
        ("keys", ["n", "ret", "backspace", "backspace", "u", "s"]),
        ("esc",),
        ("keys", ["n", "ret", "4", "2"]),
        ("esc",),
        ("dump", "g"),
        ("keys", ["n", "ret", "n", "n", "ret"]),
        # Load again; clear tea, Water, then the reset button (a <button type=reset>): the values
        # as loaded again; submitted by the button (a <button>, showing its own text): tea on,
        # size s, Coffee, the note's text.
        ("keys", ["g"] + web.typed(SITE + "/checks.html") + ["ret"]),
        ("keys", ["n", "spc", "n", "n", "n", "n", "ret", "n", "n", "ret", "z"]),
        ("esc",),
        ("keys", ["n", "n", "n", "ret"]),
        ("dump", "h"),
        ("keys", ["n", "ret"]),
        # Wave 31: the sentence as loaded; " lee" typed after "ann" (the select and the rest of the
        # sentence move along the line), coffee chosen, the label's checkbox checked; then the
        # button (past the long note) sends the values shown.
        ("keys", ["g"] + web.typed(SITE + "/sentence.html") + ["ret"]),
        ("dump", "i"),
        ("keys", ["n", "ret", "spc", "l", "e", "e"]),
        ("esc",),
        ("keys", ["n", "ret", "n", "spc"]),
        ("dump", "j"),
        ("keys", ["n", "n", "ret"]),
    ]


def run_inline():
    b, keys = Inline(), 0
    for step in inline_steps():
        if step[0] == "keys":
            for k in step[1]:
                keys += 1
                b.key(web.key_byte(k))
        elif step[0] == "esc":
            b.key(27)
        yield step, b.frame(keys, 0), b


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
    for name in "abcdefghij":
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
        for step, frame, _ in run_inline():
            if not ok:
                break
            if step[0] == "dump":
                time.sleep(1)
                web.qmp(sock, "dump", "build/forms-%s.ppm" % step[1])
                continue
            web.qmp(sock, *(["keys"] + step[1] if step[0] == "keys" else ["keys", "esc"]))
            if step[0] == "esc":
                time.sleep(2)
            ok = web.wait(lines, frame + "\n", 120)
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
    model_ok = True
    for step, _, b in run_inline():
        if step[0] == "dump":
            path = "build/forms-%s.ppm" % step[1]
            if not os.path.exists(path) or not web.model.compare(path, b.picture()):
                model_ok = False
    checks = [
        (model_ok, "the inline dumps d, e, f, g, h, i, j match the model, pixel for pixel"),
        ("web: submit POST %s/echo body %s\n" % (SITE, S1.decode()) in text, "controls in a sentence: the values shown"),
        ("web: submit POST %s/echo body %s\n" % (SITE, C1.decode()) in text, "checkboxes, radios, a select, a textarea: the states and text shown"),
        ("web: submit POST %s/echo body %s\n" % (SITE, C2.decode()) in text, "after a reset: the values as loaded (checked, selected, text)"),
        ("web: submit POST %s/echo body %s\n" % (SITE, I1.decode()) in text, "Enter in the password: the values shown"),
        ("web: submit POST %s/echo body %s\n" % (SITE, I2.decode()) in text, "the button: its own values and the button"),
        (server.requests == REQUESTS, "the server's requests, in order: %d" % len(REQUESTS)),
        ("web: submit GET %s/echo?%s\n" % (SITE, Q1.decode()) in text, "the typed GET submission"),
        ("web: submit POST %s/echo?drop=1 body %s\n" % (SITE, B3.decode()) in text, "the typed POST submission"),
        (len(tls.requests) == 1, "the https form page was fetched once, and its form not sent"),
        ("web: form refused" in text, "the https page's form to http: refused"),
        (all(os.path.exists("build/forms-%s.ppm" % n) for n in "abcdefghij"), "ten screen dumps"),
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
