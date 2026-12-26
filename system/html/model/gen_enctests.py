#!/usr/bin/env python3
"""Writes ../src/enctests.rt: html's decoders and encoding sniffing (specs/Encoding.antt) against
Python's codecs, on generated and hand-written cases.

- UTF-8: `from_utf8` against bytes.decode("utf-8", "replace") (Python replaces each maximal
  subpart of an ill-formed sequence by one U+FFFD, as the Encoding standard does), `utf8_ok`
  against the strict decoder (which also refuses surrogates, overlong forms and numbers past
  U+10FFFF).
- windows-1252: every byte against Python's cp1252, except the five bytes it leaves undefined
  (0x81, 0x8D, 0x8F, 0x90, 0x9D), which the Encoding standard maps to U+0081 and so on.
- UTF-16LE/BE: against bytes.decode("utf-16-le"/"utf-16-be", "replace").
- Sniffing and the charset extractor: hand-written cases, expected values worked out from the
  HTML standard's rules.
"""
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "src", "enctests.rt")


def lit(b):
    o = []
    for c in b:
        if c == 0x22:
            o.append('\\"')
        elif c == 0x5C:
            o.append("\\\\")
        elif 32 <= c < 127:
            o.append(chr(c))
        else:
            o.append("\\x%02x" % c)
    return 'b"' + "".join(o) + '"'


def u8(s):
    return s.encode("utf-8", "surrogatepass")


def w1252(data):
    out = bytearray()
    for b in data:
        try:
            out += bytes([b]).decode("cp1252").encode()
        except UnicodeDecodeError:
            out += chr(b).encode()
    return bytes(out)


PIECES8 = [b"a", b"<", b"\xc3\xa9", b"\xe2\x82\xac", b"\xf0\x9f\x98\x80", b"\x80", b"\xbf", b"\xc0", b"\xc1",
           b"\xc2", b"\xdf", b"\xe0", b"\xe0\xa0", b"\xe0\x80", b"\xed\xa0\x80", b"\xed\x9f\xbf", b"\xef\xbf\xbd",
           b"\xf0", b"\xf0\x90", b"\xf0\x8f\xbf\xbf", b"\xf4\x8f\xbf\xbf", b"\xf4\x90\x80\x80", b"\xf5", b"\xfe",
           b"\xff", b"\xe2\x82", b"\xf0\x9f\x98", b" ", b"\x00"]


def gen():
    r = random.Random(55)
    cases = []  # Rust assertions
    # UTF-8
    fixed8 = [b"", b"plain ascii", u8("caf\u00e9 \u20ac \U0001F600"), b"\xef\xbb\xbfbom", b"\x80", b"\xc3",
              b"\xc3(", b"\xe2\x82(", b"\xe2(\xa1", b"\xf0\x9f\x98(", b"\xf8\x88\x80\x80\x80", b"\xc0\xaf",
              b"\xe0\x80\xaf", b"\xed\xa0\x80", b"\xed\xbf\xbf", b"\xf4\x90\x80\x80", b"\xf0\x80\x80\x80",
              b"\xef\xbf\xbe\xef\xbf\xbf", b"\xf4\x8f\xbf\xbf", b"a\xffb\xfec"]
    rand8 = [b"".join(r.choice(PIECES8) for _ in range(r.randint(1, 10))) for _ in range(160)]
    rand8 += [bytes(r.randrange(256) for _ in range(r.randint(1, 12))) for _ in range(60)]
    for d in fixed8 + rand8:
        want = d.decode("utf-8", "replace").encode()
        try:
            d.decode("utf-8")
            ok = True
        except UnicodeDecodeError:
            ok = False
        cases.append(("utf8", "from_utf8(%s).as_slice() == %s" % (lit(d), lit(want))))
        cases.append(("utf8", "utf8_ok(%s) == %s" % (lit(d), "true" if ok else "false")))
    # windows-1252: every byte
    allb = bytes(range(256))
    cases.append(("w1252", "from_1252(%s).as_slice() == %s" % (lit(allb[:128]), lit(w1252(allb[:128])))))
    cases.append(("w1252", "from_1252(%s).as_slice() == %s" % (lit(allb[128:]), lit(w1252(allb[128:])))))
    cases.append(("w1252", "from_1252(b\"\").as_slice() == b\"\""))
    # UTF-16
    units = ["a", "\u00e9", "\u20ac", "\U0001F600", "\ud800", "\udc00", "\udbff", "\ufffe", "\u0000", "<"]
    fixed16 = ["", "hi", "\U0001F600", "\ud800a", "\udc00", "a\ud800", "\ud800\ud800\udc00"]
    rand16 = ["".join(r.choice(units) for _ in range(r.randint(1, 8))) for _ in range(50)]
    for be in (False, True):
        codec = "utf-16-be" if be else "utf-16-le"
        for s in fixed16 + rand16:
            d = s.encode(codec, "surrogatepass")
            for extra in (b"", b"\x41"):
                dd = d + extra
                want = dd.decode(codec, "replace").encode("utf-8", "surrogatepass")
                cases.append(("utf16", "from_utf16(%s, %s).as_slice() == %s" % ("true" if be else "false", lit(dd), lit(want))))
    # charset_in (meta content / Content-Type)
    cs = [
        (b"text/html; charset=utf-8", b"utf-8"),
        (b"text/html;charset=\"ISO-8859-1\"", b"ISO-8859-1"),
        (b"text/html; CharSet = 'windows-1252' ; x=y", b"windows-1252"),
        (b"text/html; charset=utf-8;q=1", b"utf-8"),
        (b"text/html; charset=utf-8 x", b"utf-8"),
        (b"text/html", None),
        (b"charset", None),
        (b"charset=", None),
        (b"charset=;", None),
        (b"charset=\"utf-8", None),
        (b"charset x charset=koi8-r", b"koi8-r"),
        (b"ccharset=a", b"a"),
        (b"chacharset=b", b"b"),
        (b"charsetcharset=c", b"c"),
        (b"", None),
    ]
    for v, want in cs:
        exp = "None" if want is None else "Some(%s.to_vec())" % lit(want)
        cases.append(("charset", "charset_eq(charset_in(%s), %s)" % (lit(v), exp)))
    # labels
    labels = [(b"utf-8", "Some(0)"), (b" UTF8 ", "Some(0)"), (b"\tUnicode-1-1-UTF-8\n", "Some(0)"),
              (b"latin1", "Some(1)"), (b"ISO-8859-1", "Some(1)"), (b"US-ASCII", "Some(1)"), (b"windows-1252", "Some(1)"),
              (b"utf-16", "Some(2)"), (b"UTF-16LE", "Some(2)"), (b"utf-16be", "Some(3)"),
              (b"shift_jis", "Some(1)"), (b"koi8-r", "Some(1)"), (b"x-user-defined", "Some(1)"),
              (b"utf-7", "None"), (b"bogus", "None"), (b"", "None"), (b"utf- 8", "None")]
    for v, want in labels:
        cases.append(("label", "label_of(%s) == %s" % (lit(v), want)))
    # sniffing: (bytes, content type, (encoding, bom length))
    pad = b"<!-- " + b"x" * 1100 + b" -->"
    sn = [
        (b"plain", b"", (0, 0)),
        (b"\xef\xbb\xbfhi", b"", (0, 3)),
        (b"\xfe\xff\x00h", b"", (3, 2)),
        (b"\xff\xfeh\x00", b"", (2, 2)),
        (b"\xef\xbb\xbfhi", b"text/html; charset=windows-1252", (0, 3)),
        (b"hi", b"text/html; charset=windows-1252", (1, 0)),
        (b"hi", b"text/html; charset=utf-16", (2, 0)),
        (b"hi", b"text/html; charset=bogus", (0, 0)),
        (b"<meta charset=iso-8859-1>", b"", (1, 0)),
        (b"<meta charset=iso-8859-1>", b"text/html; charset=utf-8", (0, 0)),
        (b"<META CHARSET=\"Latin1\">", b"", (1, 0)),
        (b"<meta charset=utf-16>", b"", (0, 0)),
        (b"<meta charset=bogus><meta charset=latin1>", b"", (1, 0)),
        (b"<meta http-equiv=Content-Type content='text/html; charset=windows-1252'>", b"", (1, 0)),
        (b"<meta content='text/html; charset=windows-1252'>", b"", (0, 0)),
        (b"<meta http-equiv=refresh content='text/html; charset=windows-1252'>", b"", (0, 0)),
        (b"<meta charset=utf-8 http-equiv=content-type content='charset=latin1'>", b"", (0, 0)),
        (b"<!-- <meta charset=latin1> --><meta charset=koi8-r>", b"", (1, 0)),
        (pad + b"<meta charset=latin1>", b"", (0, 0)),
        (b"<html><head><title>x</title><meta charset=windows-1252></head>", b"", (1, 0)),
        (b"<meta charset=windows-1252", b"", (0, 0)),
    ]
    for d, ct, (e, k) in sn:
        cases.append(("sniff", "sniff(%s, %s) == (%d, %d)" % (lit(d), lit(ct), e, k)))
    # decode_page end to end
    pages = [
        (b"caf\xc3\xa9", b"", u8("caf\u00e9")),
        (b"caf\xe9", b"text/html; charset=iso-8859-1", u8("caf\u00e9")),
        (b"<meta charset=windows-1252>\x93q\x94 \x80", b"", b"<meta charset=windows-1252>" + u8("\u201cq\u201d \u20ac")),
        (b"\xef\xbb\xbfcaf\xc3\xa9", b"", u8("caf\u00e9")),
        (b"\xff\xfe<\x00p\x00>\x00=\xd8\x00\xde", b"", u8("<p>\U0001F600")),
        (b"\xfe\xff\x00<\x00p\x00>", b"", b"<p>"),
        (b"bad \xff byte", b"", u8("bad \ufffd byte")),
    ]
    for d, ct, want in pages:
        cases.append(("page", "decode_page(%s, %s).as_slice() == %s" % (lit(d), lit(ct), lit(want))))
    return cases


HELPER = """//! Decoders and encoding sniffing (generated by `model/gen_enctests.py`; expected values from
//! Python's codecs, or worked out by hand from the standards' rules).

use crate::*;

#[partial]
fn charset_eq(a: Option<Vec<u8>>, b: Option<Vec<u8>>) -> bool {
    match a {
        None => match b {
            None => true,
            Some(_) => false,
        },
        Some(x) => match b {
            None => false,
            Some(y) => x.as_slice() == y.as_slice(),
        },
    }
}
"""


def main():
    cases = gen()
    out = [HELPER]
    groups = {}
    for g, c in cases:
        groups.setdefault(g, []).append(c)
    for g, cs in groups.items():
        for n, i in enumerate(range(0, len(cs), 12)):
            out += ["#[test]", "#[partial]", "fn %s_%02d() {" % (g, n)]
            for c in cs[i:i + 12]:
                out.append("    assert!(%s);" % c)
            out += ["}", ""]
    open(OUT, "w").write("\n".join(out))
    print(len(cases), "cases")


if __name__ == "__main__":
    main()
