"""Cross-checks svg_demo against the Python references.

    python3 -I model/check.py DEMO xml N SEED     random XML-ish documents: tree dumps equal
    python3 -I model/check.py DEMO path N SEED    random path data: segment dumps equal

Inputs are generated from small grammars and then mutated (bytes inserted, deleted, replaced),
so that both well-formed and broken inputs are tried. Prints the count of inputs, of accepted
ones, and of mismatches (each mismatch's input is saved beside the scratch file).
"""
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import xmlref  # noqa: E402

NAMES = [b'svg', b'g', b'rect', b'a', b'b', b'svg:path', b'x-y', b'_q.1', b'\xc3\xa9t']
ANAMES = [b'x', b'y', b'xlink:href', b'fill', b'd', b'style', b'a-b']
TEXTS = [b'hello', b' ', b'\n', b'\r\n', b'\r', b'a&amp;b', b'&lt;&gt;&quot;&apos;', b'&#65;', b'&#x41;',
         b'&#x10FFFF;', b'&#0;', b'&#xD800;', b'&nope;', b'&#;', b'&#x;', b'1 < 2', b']]>', b'\t']


def gen_value(r):
    v = b''
    for _ in range(r.randint(0, 3)):
        v += r.choice([b'1', b' 2 ', b'\t', b'\n', b'&amp;', b'&#33;', b'red', b'a"b', b"a'b", b'<', b'&#x20AC;'])
    return v


def gen_el(r, depth):
    n = r.choice(NAMES)
    out = b'<' + n
    used = set()
    for _ in range(r.randint(0, 3)):
        a = r.choice(ANAMES)
        if a in used and r.random() < 0.8:
            continue
        used.add(a)
        q = r.choice([b'"', b"'"])
        v = gen_value(r).replace(q, b'')
        out += r.choice([b' ', b'\n', b'  ']) + a + r.choice([b'=', b' = ']) + q + v + q
    if depth > 3 or r.random() < 0.3:
        return out + r.choice([b'/>', b' />'])
    out += b'>'
    for _ in range(r.randint(0, 4)):
        k = r.random()
        if k < 0.4:
            out += gen_el(r, depth + 1)
        elif k < 0.7:
            out += r.choice(TEXTS)
        elif k < 0.8:
            out += b'<!--' + r.choice([b' c ', b'-', b'a--b', b'']) + b'-->'
        elif k < 0.9:
            out += b'<![CDATA[' + r.choice([b'x<y', b']', b']]', b'a]b', b'']) + b']]>'
        else:
            out += b'<?pi ' + r.choice([b'x', b'?', b'>']) + b'?>'
    return out + b'</' + n + r.choice([b'>', b' >', b'\n>'])


def gen_doc(r):
    out = b''
    if r.random() < 0.5:
        out += b'<?xml version="1.0" encoding="UTF-8"?>' + r.choice([b'\n', b''])
    if r.random() < 0.3:
        out += b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "x"' + r.choice([b'', b' [ <!ENTITY e "v"> ]']) + b'>'
    if r.random() < 0.2:
        out += b'<!-- top -->'
    out += r.choice([b'', b'\n', b' '])
    out += gen_el(r, 0)
    out += r.choice([b'', b'\n', b'  ', b'<!-- end -->', b'x', b'<a/>'])
    return out


def mutate(r, data):
    data = bytearray(data)
    for _ in range(r.randint(1, 3)):
        k = r.random()
        if not data:
            data.append(r.randrange(256))
        elif k < 0.33:
            del data[r.randrange(len(data))]
        elif k < 0.66:
            data.insert(r.randrange(len(data) + 1), r.choice(b'<>/&;="\'!?-[] ax\r\n#') if r.random() < 0.8 else r.randrange(256))
        else:
            data[r.randrange(len(data))] = r.randrange(256)
    return bytes(data)


def run(demo, mode, data, tmp):
    inp = os.path.join(tmp, 'in')
    out = os.path.join(tmp, 'out')
    with open(inp, 'wb') as f:
        f.write(data)
    subprocess.run([demo, mode, inp, out], check=True)
    with open(out, 'rb') as f:
        return f.read()


def check_xml(demo, n, seed, tmp):
    r = random.Random(seed)
    bad = 0
    ok = 0
    for i in range(n):
        d = gen_doc(r)
        if r.random() < 0.5:
            d = mutate(r, d)
        want = xmlref.dump(xmlref.parse_xml(d))
        got = run(demo, 'xml', d, tmp)
        if want != b'none\n':
            ok += 1
        if got != want:
            bad += 1
            with open(os.path.join(tmp, 'bad%d.xml' % bad), 'wb') as f:
                f.write(d)
    return ok, bad


def main():
    demo, mode, n, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    tmp = tempfile.mkdtemp(prefix='svgcheck', dir=os.environ.get('SCRATCH'))
    if mode == 'xml':
        ok, bad = check_xml(demo, n, seed, tmp)
    else:
        import pathref
        ok, bad = pathref.check(demo, n, seed, tmp, run)
    print('%s: %d inputs, %d accepted, %d mismatches (%s)' % (mode, n, ok, bad, tmp))


if __name__ == '__main__':
    main()
