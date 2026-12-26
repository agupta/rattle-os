#!/usr/bin/env python3
"""A reference HTML tokenizer, written from the HTML standard's tokenization section (13.2.5)
for cross-checking html's (specs/Token.antt, src/lex.rt). It is written apart from the spec, in
another style: it reads by position with lookahead where the standard "consumes" characters, and
its character references use Python's html.entities.html5 table directly.

Tokens, as html gives them (bytes):
    ("S", name, [(name, value), ...])   start tag
    ("E", name)                         end tag
    ("T", text)                         text (character references replaced)
    ("C", data)                         comment, bogus comment, and the content of style, script,
                                        iframe, noembed, noframes (right after the start tag)
    ("D", content)                      DOCTYPE: everything after "<!" up to '>'

html's choices where the standard leaves things to the tree builder (see specs/Token.antt):
title, textarea are RCDATA; style, xmp, iframe, noembed, noframes RAWTEXT; script script data;
plaintext PLAINTEXT; the content becomes one token; a script the input ends in is dropped.
"""
import html.entities

REPL = "\ufffd".encode()
WS = b"\t\n\x0c\r "
RCDATA = (b"title", b"textarea")
RAWTEXT = (b"style", b"xmp", b"iframe", b"noembed", b"noframes")
C1 = {0x80: 0x20AC, 0x82: 0x201A, 0x83: 0x0192, 0x84: 0x201E, 0x85: 0x2026, 0x86: 0x2020,
      0x87: 0x2021, 0x88: 0x02C6, 0x89: 0x2030, 0x8A: 0x0160, 0x8B: 0x2039, 0x8C: 0x0152,
      0x8E: 0x017D, 0x91: 0x2018, 0x92: 0x2019, 0x93: 0x201C, 0x94: 0x201D, 0x95: 0x2022,
      0x96: 0x2013, 0x97: 0x2014, 0x98: 0x02DC, 0x99: 0x2122, 0x9A: 0x0161, 0x9B: 0x203A,
      0x9C: 0x0153, 0x9E: 0x017E, 0x9F: 0x0178}
TABLE = {k.encode(): v.encode() for k, v in html.entities.html5.items()}
MAXNAME = max(len(k) for k in TABLE)


def isalpha(c):
    return 65 <= c <= 90 or 97 <= c <= 122


def isalnum(c):
    return isalpha(c) or 48 <= c <= 57


def low(b):
    return bytes(c + 32 if 65 <= c <= 90 else c for c in b)


def nul(b):
    return b.replace(b"\0", REPL)


# ---- Character references (13.2.5.72 to 13.2.5.80)

def decode(t, attr=False):
    out = bytearray()
    i, n = 0, len(t)
    while i < n:
        if t[i] != 38:
            out.append(t[i])
            i += 1
            continue
        j = i + 1
        if j < n and t[j] == 35:                      # numeric
            k = j + 1
            hexa = k < n and t[k] in b"xX"
            if hexa:
                k += 1
            digits = b"0123456789abcdefABCDEF" if hexa else b"0123456789"
            e = k
            while e < n and t[e] in digits:
                e += 1
            if e == k:                                 # no digits: nothing consumed
                out.append(38)
                i += 1
                continue
            v = int(t[k:e], 16 if hexa else 10)
            if e < n and t[e] == 59:
                e += 1
            if v == 0 or v > 0x10FFFF or 0xD800 <= v <= 0xDFFF:
                v = 0xFFFD
            v = C1.get(v, v)
            out += chr(v).encode("utf-8", "surrogatepass")
            i = e
            continue
        best = None                                    # named: the longest name in the table
        for L in range(min(MAXNAME, n - j), 0, -1):
            if t[j:j + L] in TABLE:
                best = L
                break
        if best is None:
            out.append(38)
            i += 1
            continue
        name = t[j:j + best]
        nxt = t[j + best] if j + best < n else None
        if attr and not name.endswith(b";") and nxt is not None and (nxt == 61 or isalnum(nxt)):
            out += b"&" + name                         # flushed as written
        else:
            out += TABLE[name]
        i = j + best
    return bytes(out)


# ---- The tokenizer

class Tok:
    def __init__(self, data):
        # Input stream preprocessing: CR LF and CR become LF.
        self.d = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        self.n = len(self.d)
        self.toks = []
        self.text = bytearray()

    def flush(self):
        if self.text:
            self.toks.append(("T", decode(bytes(self.text))))
            self.text = bytearray()

    def at(self, i):
        return self.d[i] if i < self.n else None

    def run(self):
        i = 0
        while i < self.n:
            c = self.d[i]
            if c != 60:
                self.text.append(c)
                i += 1
                continue
            i = self.markup(i)
        self.flush()
        return self.toks

    def markup(self, i):
        """At '<': returns the position after what it read."""
        c = self.at(i + 1)
        if c is None:
            self.text += b"<"
            return i + 1
        if c == 33:
            return self.declaration(i + 2)
        if c == 47:
            c2 = self.at(i + 2)
            if c2 is None:
                self.text += b"</"
                return i + 2
            if isalpha(c2):
                return self.tag(i + 2, True)
            if c2 == 62:
                return i + 3
            return self.bogus(i + 2, b"")
        if isalpha(c):
            return self.tag(i + 1, False)
        if c == 63:
            return self.bogus(i + 1, b"")
        self.text += b"<"
        return i + 1

    def bogus(self, i, data):
        e = self.d.find(b">", i)
        end = self.n if e < 0 else e
        self.flush()
        self.toks.append(("C", data + nul(self.d[i:end])))
        return self.n if e < 0 else e + 1

    def declaration(self, i):
        if self.d.startswith(b"--", i):
            return self.comment(i + 2)
        if low(self.d[i:i + 7]) == b"doctype":
            e = self.d.find(b">", i)
            end = self.n if e < 0 else e
            self.flush()
            self.toks.append(("D", nul(self.d[i:end])))
            return self.n if e < 0 else e + 1
        return self.bogus(i, b"")

    def comment(self, i):
        """After "<!--": the comment states, by lookahead."""
        d, n = self.d, self.n
        self.flush()
        # comment start: "<!-->" and "<!--->" are empty comments
        if d.startswith(b">", i):
            self.toks.append(("C", b""))
            return i + 1
        if d.startswith(b"->", i):
            self.toks.append(("C", b""))
            return i + 2
        data = bytearray()
        j = i
        while True:
            if j >= n:
                # EOF: a trailing "-" or "--" is not data (comment end dash / comment end)
                self.toks.append(("C", bytes(data)))
                return n
            if d.startswith(b"-->", j):
                self.toks.append(("C", bytes(data)))
                return j + 3
            if d.startswith(b"--!>", j):
                self.toks.append(("C", bytes(data)))
                return j + 4
            if d.startswith(b"--!", j):
                if j + 3 >= n:
                    self.toks.append(("C", bytes(data)))
                    return n
                data += b"--!"
                j += 3
                continue
            if d.startswith(b"--", j) and j + 2 >= n:
                self.toks.append(("C", bytes(data)))
                return n
            if d.startswith(b"-", j) and j + 1 >= n:
                self.toks.append(("C", bytes(data)))
                return n
            data += nul(d[j:j + 1])
            j += 1

    def tag(self, i, end):
        """At the first letter of a tag name. A tag the input ends in is dropped."""
        d, n = self.d, self.n
        j = i
        name = bytearray()
        attrs = []
        names = set()

        def eof():
            self.flush()
            return n

        while j < n and d[j] not in WS and d[j] not in b"/>":
            name += nul(low(d[j:j + 1]))
            j += 1
        while True:
            # before attribute name
            while j < n and d[j] in WS:
                j += 1
            if j >= n:
                return eof()
            if d[j] == 47:                 # self-closing start tag
                if j + 1 >= n:
                    return eof()
                if d[j + 1] == 62:
                    j += 2
                    break
                j += 1
                continue
            if d[j] == 62:
                j += 1
                break
            # attribute name (its first byte may be '=')
            an = bytearray(nul(low(d[j:j + 1])))
            j += 1
            while j < n and d[j] not in WS and d[j] not in b"/>=":
                an += nul(low(d[j:j + 1]))
                j += 1
            while j < n and d[j] in WS:    # after attribute name
                j += 1
            val = b""
            if j < n and d[j] == 61:      # before attribute value
                j += 1
                while j < n and d[j] in WS:
                    j += 1
                if j >= n:
                    return eof()
                q = d[j]
                if q in b"\"'":
                    e = d.find(bytes([q]), j + 1)
                    if e < 0:
                        return eof()
                    val = d[j + 1:e]
                    j = e + 1
                elif q == 62:
                    val = b""
                else:
                    e = j
                    while e < n and d[e] not in WS and d[e] != 62:
                        e += 1
                    val = d[j:e]
                    j = e
            if bytes(an) not in names:
                names.add(bytes(an))
                attrs.append((bytes(an), decode(nul(val), True)))
            if j >= n:
                return eof()
        self.flush()
        name = bytes(name)
        if end:
            self.toks.append(("E", name))
            return j
        self.toks.append(("S", name, attrs))
        if name in RCDATA or name in RAWTEXT:
            return self.raw(j, name)
        if name == b"script":
            return self.script(j)
        if name == b"plaintext":
            body = nul(d[j:])
            if body:
                self.toks.append(("T", body))
            return n
        return j

    def appropriate(self, j, name):
        """Whether an appropriate end tag for `name` starts at j ("</" there)."""
        d = self.d
        k = j + 2 + len(name)
        if low(d[j + 2:k]) != name or not d.startswith(b"</", j):
            return False
        return k < self.n and (d[k] in WS or d[k] in b"/>")

    def content_tok(self, name, body):
        if name in RCDATA:
            if body:
                self.toks.append(("T", decode(body)))
        elif name == b"xmp":
            if body:
                self.toks.append(("T", body))
        else:
            self.toks.append(("C", body))

    def raw(self, j, name):
        """RCDATA or RAWTEXT content up to the first appropriate end tag (or the end)."""
        d, n = self.d, self.n
        e = d.find(b"</", j)
        while e >= 0 and not self.appropriate(e, name):
            e = d.find(b"</", e + 1)
        if e < 0:
            self.content_tok(name, nul(d[j:]))
            return n
        self.content_tok(name, nul(d[j:e]))
        return self.tag(e + 2, True)

    def script(self, j):
        """Script data and its escaped states, read as the standard's states over positions."""
        d, n = self.d, self.n
        st = "data"
        i = j
        buf = b""
        while i < n:
            c = d[i]
            if st == "data":
                if d.startswith(b"<!--", i):
                    st, i = "escaped_dash_dash", i + 4
                    continue
                if c == 60 and self.appropriate(i, b"script"):
                    break
                i += 1
            elif st in ("escaped", "escaped_dash", "escaped_dash_dash"):
                if c == 45:
                    st = "escaped_dash" if st == "escaped" else "escaped_dash_dash"
                    i += 1
                elif c == 62 and st == "escaped_dash_dash":
                    st, i = "data", i + 1
                elif c == 60:
                    if self.appropriate(i, b"script"):
                        break
                    k = i + 1
                    while k < n and isalpha(d[k]):
                        k += 1
                    word = low(d[i + 1:k])
                    if word and k < n and (d[k] in WS or d[k] in b"/>"):
                        st = "double" if word == b"script" else "escaped"
                        i = k + 1
                    else:
                        st, i = "escaped", (k if word else i + 1)
                else:
                    st, i = "escaped", i + 1
            else:   # double escaped, double escaped dash, double escaped dash dash
                if c == 45:
                    st = "double_dash" if st == "double" else "double_dash_dash"
                    i += 1
                elif c == 62 and st == "double_dash_dash":
                    st, i = "data", i + 1
                elif c == 60 and d.startswith(b"</", i):
                    k = i + 2
                    while k < n and isalpha(d[k]):
                        k += 1
                    word = low(d[i + 2:k])
                    if word and k < n and (d[k] in WS or d[k] in b"/>"):
                        st = "escaped" if word == b"script" else "double"
                        i = k + 1
                    else:
                        st, i = "double", (k if word else i + 2)
                else:
                    st, i = "double", i + 1
        if i >= n:
            return n                              # a script the input ends in is dropped
        self.toks.append(("C", nul(d[j:i])))
        return self.tag(i + 2, True)


def tokenize(data):
    return Tok(data).run()


def show(toks):
    """The tokens as one line of text, as html's tests print them."""
    out = []
    for t in toks:
        if t[0] == "S":
            out.append(b"S " + t[1] + b"".join(b" " + k + b"=" + v for k, v in t[2]))
        else:
            out.append(t[0].encode() + b" " + t[1])
    return b"|".join(out)


if __name__ == "__main__":
    import sys
    print(show(tokenize(sys.stdin.buffer.read())).decode("utf-8", "replace"))
