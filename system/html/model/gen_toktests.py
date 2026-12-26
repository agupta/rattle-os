#!/usr/bin/env python3
"""Writes ../src/toktests.rt: html's tokenizer against cases in the style of html5lib's tokenizer
tests, written here from the HTML standard's rules (no case is copied from html5lib, which is not
on this machine).

Three kinds of cases:
- HAND: an input and the tokens the standard gives, worked out by hand from the tokenizer states
  (and html's choices for the tree builder's part, specs/Token.antt). The script checks each
  against reftok.py (written apart from html's spec) and stops if they differ.
- MORE: inputs whose tokens are reftok.py's.
- Random inputs (fixed seed) from HTML-ish pieces, tokens from reftok.py.

Tokens print as in reftok.show: `S name a=v ...`, `E name`, `T text`, `C data`, `D content`,
joined by `|`. If Python's html.parser is here, `--compare` prints where it differs from reftok
on every case (informative only: html.parser is not the standard's tokenizer).
"""
import os
import random
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reftok  # noqa: E402

OUT = os.path.join(HERE, "..", "src", "toktests.rt")

E = "\u00a9".encode()        # ©
R = "\ufffd".encode()        # U+FFFD

HAND = [
    # data state, text, character references in text
    (b"", b""),
    (b"plain", b"T plain"),
    (b"a&amp;b &lt;&gt; &copy &copy; &#169; &#xA9;", b"T a&b <> " + E + b" " + E + b" " + E + b" " + E),
    (b"x\0y", b"T x\0y"),
    (b"a\r\nb\rc\n\rd", b"T a\nb\nc\n\nd"),
    (b"a\r", b"T a\n"),
    # tag open, end tag open
    (b"a < b", b"T a < b"),
    (b"a <3", b"T a <3"),
    (b"x<", b"T x<"),
    (b"x</", b"T x</"),
    (b"x</>y", b"T xy"),
    (b"</ x>y", b"C  x|T y"),
    (b"</3>", b"C 3"),
    (b"<?xml version='1.0'?>", b"C ?xml version='1.0'?"),
    (b"<?php", b"C ?php"),
    # tag name, attributes
    (b"<P>", b"S p"),
    (b"<DiV ID=X>", b"S div id=X"),
    (b"<a\0b>", b"S a" + R + b"b"),
    (b"<br/>", b"S br"),
    (b"<br />", b"S br"),
    (b"<br/ x>", b"S br x="),
    (b"<a href=x>", b"S a href=x"),
    (b"<a href='x y'>", b"S a href=x y"),
    (b"<a href=\"x'y\">", b"S a href=x'y"),
    (b"<a href = x >", b"S a href=x"),
    (b"<a b c=d e>", b"S a b= c=d e="),
    (b"<a b=1 B=2 b=3 c>", b"S a b=1 c="),
    (b"<a =b>", b"S a =b="),
    (b"<a b==c>", b"S a b==c"),
    (b"<a b='1'c=2>", b"S a b=1 c=2"),
    (b"<a b=>", b"S a b="),
    (b"<a b=x/>", b"S a b=x/"),
    (b"<a b\"c=d>", b"S a b\"c=d"),
    (b"<a b=x\0y>", b"S a b=x" + R + b"y"),
    (b"<a title=&copy=1 alt=&copy;=1 x=&copy>", b"S a title=&copy=1 alt=" + E + b"=1 x=" + E),
    (b"<a href=\"?a=1&lang=en&amp;b\">", b"S a href=?a=1&lang=en&b"),
    (b"</p class=x>", b"E p"),
    (b"</P >", b"E p"),
    # end of input inside a tag: the tag is dropped
    (b"x<div", b"T x"),
    (b"x<div class", b"T x"),
    (b"x<div class=", b"T x"),
    (b"x<div class='a", b"T x"),
    (b"x<div class=a", b"T x"),
    (b"x<div/", b"T x"),
    (b"x</div", b"T x"),
    # comments
    (b"<!-- c -->", b"C  c "),
    (b"<!---->", b"C "),
    (b"<!-->x", b"C |T x"),
    (b"<!--->x", b"C |T x"),
    (b"<!-- a -- b -->", b"C  a -- b "),
    (b"<!-- a --!>x", b"C  a |T x"),
    (b"<!-- a --!x -->", b"C  a --!x "),
    (b"<!--a---->", b"C a--"),
    (b"<!--<!-- x -->", b"C <!-- x "),
    (b"<!--a\0b-->", b"C a" + R + b"b"),
    (b"<!-- unfinished", b"C  unfinished"),
    (b"<!--a-", b"C a"),
    (b"<!--a--", b"C a"),
    (b"<!--", b"C "),
    (b"<!-x>", b"C -x"),
    (b"<!>", b"C "),
    (b"<!", b"C "),
    (b"<![CDATA[x]]>", b"C [CDATA[x]]"),
    (b"<!ELEMENT br EMPTY>", b"C ELEMENT br EMPTY"),
    # DOCTYPE
    (b"<!DOCTYPE html>", b"D DOCTYPE html"),
    (b"<!doctype html>", b"D doctype html"),
    (b"<!DocType html PUBLIC \"-//W3C//DTD>x", b"D DocType html PUBLIC \"-//W3C//DTD|T x"),
    (b"<!DOCTYPE html", b"D DOCTYPE html"),
    (b"<!DOCTYP>", b"C DOCTYP"),
    # RCDATA
    (b"<title>A <b>x</b> &amp;</title>", b"S title|T A <b>x</b> &|E title"),
    (b"<TITLE>a</Title >b", b"S title|T a|E title|T b"),
    (b"<title>a</titlex></title>", b"S title|T a</titlex>|E title"),
    (b"<title></title>", b"S title|E title"),
    (b"<textarea><p>&lt;</textarea>", b"S textarea|T <p><|E textarea"),
    (b"<title>a</ti", b"S title|T a</ti"),
    (b"<title>a</title", b"S title|T a</title"),
    (b"<title>a\0</title>", b"S title|T a" + R + b"|E title"),
    # RAWTEXT
    (b"<style>p{}</style>", b"S style|C p{}|E style"),
    (b"<style></style>", b"S style|C |E style"),
    (b"<style>a</styl>b</style >", b"S style|C a</styl>b|E style"),
    (b"<xmp><b>&amp;</xmp>", b"S xmp|T <b>&amp;|E xmp"),
    (b"<iframe><p>fallback</p></iframe>", b"S iframe|C <p>fallback</p>|E iframe"),
    (b"<noembed>x</noembed>", b"S noembed|C x|E noembed"),
    (b"<noframes>x</noframes>", b"S noframes|C x|E noframes"),
    (b"<style>a", b"S style|C a"),
    (b"<style>a</", b"S style|C a</"),
    # script data
    (b"<script>a<b</script>", b"S script|C a<b|E script"),
    (b"<script></script>", b"S script|C |E script"),
    (b"<script>x</SCRIPT>", b"S script|C x|E script"),
    (b"<script>x</scripty></script>", b"S script|C x</scripty>|E script"),
    (b"<script>a<!--b</script>", b"S script|C a<!--b|E script"),
    (b"<script><!--<script>x</script>y--></script>z", b"S script|C <!--<script>x</script>y-->|E script|T z"),
    (b"<script><!--<script>x</script>--></script>", b"S script|C <!--<script>x</script>-->|E script"),
    (b"<script><!--x--></script>", b"S script|C <!--x-->|E script"),
    (b"<script><!-- </script> --></script>", b"S script|C <!-- |E script|T  -->|E script"),
    (b"<script>unfinished", b"S script"),
    (b"<script>a\0b</script>", b"S script|C a" + R + b"b|E script"),
    # PLAINTEXT
    (b"<plaintext><b>&amp;</plaintext>", b"S plaintext|T <b>&amp;</plaintext>"),
    (b"<plaintext>", b"S plaintext"),
    # noscript is markup
    (b"<noscript><p>x</p></noscript>", b"S noscript|S p|T x|E p|E noscript"),
]

MORE = [
    b"<html><head><meta charset=utf-8><title>T</title></head><body><p>Hi</p></body></html>",
    b"<ul><li>a<li>b</ul>",
    b"<a href=\"/x?y=1&z=2\">link</a> &mdash; &hellip;",
    b"<img src=a.png alt='A &amp; B'>",
    b"<input value=\"&quot;q&quot;\" disabled>",
    b"<select><option selected>One<option>Two</select>",
    b"<table><tr><td>1<td>2</table>",
    b"<p>a<br>b<br/>c<br />d</p>",
    b"<!-- comment --><p>after</p>",
    b"<style>a > b { c: d }</style><p>x</p>",
    b"<script>if (a < b && c > d) { x = '</div>'; }</script>",
    b"<script>document.write('<script>x<\\/script>')</script>",
    b"<script>var s = '<!--'; var t = '-->';</script>ok",
    b"<script><!--\nif (1) { }\n//--></script>",
    b"<script><!--<script></script>--></script>after",
    b"<script><!--<script>--></script>after",
    b"<script><!--<scripts>--></script>after",
    b"<script><!--<SCRIPT >--></SCRIPT >x</script>y",
    b"<script><!--<script/></script>--></script>",
    b"<script><!-- -- --></script>",
    b"<script><!---></script>",
    b"<script><!--></script>",
    b"<script><!-x</script>",
    b"<script><</script>",
    b"<script></</script>",
    b"<script></s</script>",
    b"<script>a</script\t>b",
    b"<script>a</script/>b",
    b"<script>a</script x=1>b",
    b"<script>a</scrip>b</script>",
    b"<textarea>a</textarea\n>b",
    b"<textarea>\n\nx</textarea>",
    b"<title>&amp</title>",
    b"<title>&</title>",
    b"<title><!--x--></title>",
    b"<xmp></xmp>",
    b"<xmp>a</xmpx></xmp>",
    b"<iframe src=x></iframe>",
    b"<style>/* </style */</style>",
    b"<style>a</style",
    b"<style>a</style ",
    b"<title>a</title ",
    b"<title>a</title x",
    b"<a b='c' d=\"e\" f=g h>",
    b"<a b='c'd='e'>",
    b"<a b=c'd>",
    b"<a b=c\"d>",
    b"<a b=c<d>",
    b"<a b=c=d>",
    b"<a b=`c`>",
    b"<a <b>",
    b"<a/b/c>",
    b"<a/ b>",
    b"<a b/>",
    b"<a b/ c>",
    b"<a\tb\nc\x0cd\re>",
    b"<a\r\nb=1>",
    b"<A HREF=X ID=Y>",
    b"<a href>",
    b"<a HREF=1 href=2>",
    b"<a b=1 b='2' b=\"3\">",
    b"<a\0>",
    b"<\0>",
    b"</\0>",
    b"<a \0=1>",
    b"<h1>x</h1 >",
    b"<h1>x</H1>",
    b"</h1 a=b c>",
    b"</br/>",
    b"<div><span>x</span></div>",
    b"x &amp y &ampz &amp;z",
    b"&notit; &notin; &not;in",
    b"&#; &#x; &#xz; &#a;",
    b"&#0; &#1; &#9; &#13; &#127; &#128; &#129; &#141; &#159; &#160;",
    b"&#xD7FF; &#xD800; &#xDFFF; &#xE000; &#xFFFE; &#xFFFF; &#x10FFFF; &#x110000;",
    b"&#1234567890123456789;",
    b"&#x0000000041;",
    b"&#65x &#x41g",
    b"&AMP; &amp; &Amp;",
    b"&lt;&LT&lt",
    b"&acute&aacute&Aacute;",
    b"&ThickSpace; &NegativeVeryThinSpace;",
    b"&nbsp;&nbsp&#160;",
    b"<p title='&nbsp=1 &nbsp;=1 &nbspx'>",
    b"<p title=&lt>",
    b"<p title=&lt;>",
    b"<p title=a&gt=b>",
    b"<p title=&#65=1>",
    b"<!---->",
    b"<!----->",
    b"<!------>",
    b"<!-- - -->",
    b"<!-- -- -->",
    b"<!-- --- -->",
    b"<!-- ---->",
    b"<!-- --! -->",
    b"<!-- --!- -->",
    b"<!-- --!-- -->",
    b"<!-- --!-->",
    b"<!-- <! -->",
    b"<!-- <!- -->",
    b"<!-- <!-- -->",
    b"<!-- <!--> -->",
    b"<!-- <<!-- -->",
    b"<!--a<",
    b"<!--a<!",
    b"<!--a<!-",
    b"<!--a<!--",
    b"<!--a--!",
    b"<!--a--!-",
    b"<!-a",
    b"<!-",
    b"<!d",
    b"<!doctyp",
    b"<!doctype",
    b"<!DOCTYPEhtml>",
    b"<!DOCTYPE html SYSTEM 'about:legacy-compat'>",
    b"<!DOCTYPE html PUBLIC \"a>b\">",
    b"<!DOCTYPE\0>",
    b"<?>",
    b"<?",
    b"<? x\0 >",
    b"</ >",
    b"</ ",
    b"</#",
    b"a<b>c</b>d",
    b"<b><i>x</b></i>",
    b"<p>one<p>two",
    b"<br></br>",
    b"<svg><title>x</title><style>y</style></svg>",
    b"<math><mi>x</mi></math>",
    b"<pre>\nx</pre>",
    b"<pre>\r\nx</pre>",
    b"\r\n\r\n",
    b"\r\r",
    b"<a href='x\r\ny'>",
    b"<!--\r\n-->",
    b"<title>\r\n</title>",
    b"<script>\r\n</script>",
    b"<plaintext>\r\n&amp;",
    b"<p>\xc3\xa9\xe2\x80\x94</p>",
    b"<p class=\xc3\xa9>",
    b"<\xc3\xa9>",
    b"<a\xc3\xa9>",
    b"<form action=/x method=post><input name=q><button>Go</button></form>",
    b"<base href=http://x/><link rel=icon href=/f.ico><meta http-equiv=refresh content='5; url=/n'>",
    b"<meta name=viewport content='width=device-width, initial-scale=1'>",
    b"<img srcset='a.png 1x, b.png 2x' sizes='100vw'>",
    b"<picture><source srcset=x.webp><img src=x.png></picture>",
    b"<template><p>x</p></template>",
    b"<object data=x><param name=a></object>",
    b"<applet></applet>",
    b"<!DOCTYPE html><html lang=en><head><meta charset=\"utf-8\"><title>Test &mdash; page</title><style>body{margin:0}</style><script>var x=1<2;</script></head><body><h1 class=\"t\">Hello</h1><p>World &amp; friends.</p><!-- end --></body></html>",
]

PIECES = [b"<", b">", b"/", b"!", b"-", b"--", b"?", b"=", b"'", b"\"", b" ", b"\n", b"\r", b"\0", b"&",
          b"&amp", b"&amp;", b"&#", b"&#x4", b"1", b";", b"a", b"B", b"p", b"script", b"style", b"title",
          b"textarea", b"xmp", b"<!--", b"-->", b"</", b"<p", b"<script>", b"</script>", b"<title>",
          b"</title>", b"<style>", b"</style>", b"x=y", b"DOCTYPE", b"\xc3\xa9", b"&copy", b"&not", b"in"]


def rand_cases(n, seed=55):
    r = random.Random(seed)
    out = []
    for _ in range(n):
        k = r.randint(1, 14)
        out.append(b"".join(r.choice(PIECES) for _ in range(k)))
    return out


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


def cases():
    bad = 0
    for inp, want in HAND:
        got = reftok.show(reftok.tokenize(inp))
        if got != want:
            print("HAND case differs from reftok:", inp, "\n  hand:  ", want, "\n  reftok:", got)
            bad += 1
    if bad:
        sys.exit(1)
    all_cases = [(i, w) for i, w in HAND]
    all_cases += [(i, reftok.show(reftok.tokenize(i))) for i in MORE]
    all_cases += [(i, reftok.show(reftok.tokenize(i))) for i in rand_cases(120)]
    return all_cases


HELPER = """//! The tokenizer against cases in html5lib's style (generated by `model/gen_toktests.py`; the
//! expected tokens are worked out by hand from the HTML standard, or are `model/reftok.py`'s).

use crate::*;
use crate::bytes::push_all;

#[partial]
fn show(toks: &[Token]) -> Vec<u8> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < toks.len() {
        if i > 0 {
            out.push(124);
        }
        match &toks[i] {
            Token::Start(n, attrs) => {
                push_all(&mut out, b"S ");
                push_all(&mut out, n.as_slice());
                let mut k = 0;
                while k < attrs.len() {
                    out.push(32);
                    push_all(&mut out, attrs[k].name.as_slice());
                    out.push(61);
                    push_all(&mut out, attrs[k].value.as_slice());
                    k += 1;
                }
            }
            Token::End(n) => {
                push_all(&mut out, b"E ");
                push_all(&mut out, n.as_slice());
            }
            Token::Text(t) => {
                push_all(&mut out, b"T ");
                push_all(&mut out, t.as_slice());
            }
            Token::Comment(t) => {
                push_all(&mut out, b"C ");
                push_all(&mut out, t.as_slice());
            }
            Token::Doctype(t) => {
                push_all(&mut out, b"D ");
                push_all(&mut out, t.as_slice());
            }
        }
        i += 1;
    }
    out
}

#[partial]
fn check(input: &[u8], want: &[u8]) -> bool {
    show(tokenize(input).as_slice()).as_slice() == want
}
"""


def main():
    all_cases = cases()
    if "--compare" in sys.argv:
        compare(all_cases)
        return
    out = [HELPER]
    chunk = 8
    for n, i in enumerate(range(0, len(all_cases), chunk)):
        out += ["#[test]", "#[partial]", "fn tokens_%03d() {" % n]
        for inp, want in all_cases[i:i + chunk]:
            out.append("    assert!(check(%s, %s));" % (lit(inp), lit(want)))
        out += ["}", ""]
    open(OUT, "w").write("\n".join(out))
    print(len(all_cases), "cases")


def compare(all_cases):
    """Informative: where html.parser's events differ from reftok's tokens."""
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.t = []

        def handle_starttag(self, tag, attrs):
            self.t.append(("S", tag.encode(), [(k.encode(), (v or "").encode()) for k, v in attrs]))

        def handle_startendtag(self, tag, attrs):
            self.handle_starttag(tag, attrs)

        def handle_endtag(self, tag):
            self.t.append(("E", tag.encode()))

        def handle_data(self, d):
            if self.t and self.t[-1][0] == "T":
                self.t[-1] = ("T", self.t[-1][1] + d.encode())
            else:
                self.t.append(("T", d.encode()))

        def handle_comment(self, d):
            self.t.append(("C", d.encode()))

        def handle_decl(self, d):
            self.t.append(("D", d.encode()))

        def handle_pi(self, d):
            self.t.append(("C", d.encode()))

        def unknown_decl(self, d):
            self.t.append(("C", d.encode()))

    differ = 0
    for inp, want in all_cases:
        p = P()
        try:
            p.feed(inp.decode("utf-8", "surrogateescape"))
            p.close()
            got = reftok.show(p.t)
        except Exception as e:  # html.parser raises on some inputs
            got = ("error: %s" % e).encode()
        if got != want:
            differ += 1
            print(repr(inp), "\n  reftok:      ", want, "\n  html.parser: ", got)
    print(differ, "of", len(all_cases), "cases differ from html.parser")


if __name__ == "__main__":
    main()
