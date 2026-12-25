#!/usr/bin/env python3
"""Writes src/text_vectors.rt: print and parse cases. Expected print output is node's String(x);
expected parse results are node's Number(s) for the directed strings and Python's float(s) (which
rounds correctly) for the random decimal strings, cross-checked against node.

Run from the crate folder: python3 gen/gen_text.py
"""
import os, sys, json, subprocess, struct
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model

N_TEXT = 3000
SEED = 0x2545F4914F6CDD1D

NODE_PRINT = r'''
const xs = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const b = new BigUint64Array(1), f = new Float64Array(b.buffer);
console.log(JSON.stringify(xs.map(s => { b[0] = BigInt(s); return String(f[0]); })));
'''
NODE_PARSE = r'''
const ss = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const b = new BigUint64Array(1), f = new Float64Array(b.buffer);
console.log(JSON.stringify(ss.map(h => { const v = Number(Buffer.from(h, 'hex').toString('utf8'));
  if (Number.isNaN(v)) return '9221120237041090560'; f[0] = v; return b[0].toString(); })));
'''

def node(js, data):
    out = subprocess.run(['/usr/bin/node', '-e', js], input=json.dumps(data), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)

def node_print(xs):
    return node(NODE_PRINT, [str(x) for x in xs])

def node_parse(ss):
    return [int(v) for v in node(NODE_PARSE, [s.hex() for s in ss])]

def dec_string(r):
    """A random decimal literal, as src/text_tests.rt makes it."""
    k = r.next()
    nd = 1 + (k >> 16) % 400 if (k >> 8) % 8 == 0 else 1 + (k >> 16) % 20
    ds = bytes(48 + r.next() % 10 for _ in range(nd))
    pt = r.next() % (nd + 1)
    s = ds[:pt] + b'.' + ds[pt:] if (k >> 24) % 2 else ds
    ex = r.next() % 701
    if (k >> 32) % 4 != 0:
        s += b'e' + (b'-' + str(350 - ex).encode() if ex < 350 else str(ex - 350).encode())
    if (k >> 40) % 2:
        s = b'-' + s
    return s

PRINT_X = [0, 1 << 63, 1, 2, 0x000FFFFFFFFFFFFF, 0x0010000000000000, 0x7FEFFFFFFFFFFFFF, 0x7FF0000000000000,
           0xFFF0000000000000, 0x7FF8000000000000, 0x3FF0000000000000, 0xBFF8000000000000]
PRINT_V = [0.1, 0.2, 0.3, 1e21, 1e20, 123456789012345680000.0, 1e-6, 1e-7, 1.5e-7, 0.000001234, 100.0, 1.5,
           123.456, 5e-324, 1.7976931348623157e308, 2.2250738585072014e-308, 9007199254740993.0, 4.35, 0.5,
           1e300, 1.2345e-300, 2**53, 2**63, 2**64, 1/3, 2/3, 1e22, 1e23, 5e-7, 4.9406564584124654e-324,
           1e16, 1.2e16, 12345678901234567890.0, 0.1 + 0.2, 100.25, 1e-5, 33.0, 2**-1022 * 3, 2**-1074 * 7]
PRINT_X += [model.bits(v) for v in PRINT_V] + [model.bits(-v) for v in PRINT_V[:10]]

PARSE_S = [b'', b'   ', b'0', b'-0', b'+0', b'-0.0e10', b'1', b'-1', b'+1.5', b'.5', b'5.', b'.', b'e5', b'.e5', b'1e',
           b'1e+', b'1e-', b'1e5', b'1E5', b'1e+5', b'1e-5', b'Infinity', b'-Infinity', b'+Infinity', b'infinity',
           b'INFINITY', b'Infinityx', b'NaN', b'0x1F', b'0X1f', b'0o17', b'0O17', b'0b101', b'0B101', b'-0x10',
           b'+0x10', b'0x', b'0xg', b'0b2', b'0o8', b'00x1', b'0.0x1', b'1_000', b'1 2', b' 12 ', b'\t\n\v\f\r12\r\n',
           b'\xc2\xa012\xc2\xa0', b'\xef\xbb\xbf5', b'\xe2\x80\xa85\xe2\x80\xa9', b'\xe3\x80\x807', b'\xe2\x80\x8a7',
           b'\xe2\x80\x8b7', b'\xe1\x9a\x807', b'\xe2\x81\x9f7\xe2\x80\xaf', b'\xc2\xa1', b'1e400', b'-1e400',
           b'1e-400', b'-1e-400', b'2.4703282292062327e-324', b'2.4703282292062328e-324', b'4.9406564584124654e-324',
           b'1.7976931348623157e308', b'1.7976931348623158e308', b'1.7976931348623159e308', b'9007199254740993',
           b'9007199254740993.0000000001', b'9007199254740995', b'0.1', b'0.30000000000000004', b'123456789012345678901234567890',
           b'1e99999999999999999999', b'1e-99999999999999999999', b'0e99999999', b'00000000000000000001.5',
           b'0.' + b'0' * 400 + b'1e400', b'1' + b'0' * 400 + b'e-400', b'0x' + b'f' * 300, b'0x' + b'f' * 13,
           b'0x1fffffffffffff', b'0x20000000000001', b'0x20000000000003', b'0b' + b'1' * 54, b'0o' + b'7' * 30,
           b'2.225073858507201136057409796709131975934819546351645648023426109724822222021076945516529523908135087914149158913039621106870086438694594645527657207407820621743379988141063267329253552286881372149012981122451451889849057222307285255133155755015914397476397983411801999323962548289017107081850690630666655994938275772572015763062690663332647565300009245888316433037779791869612049497390377829704905051080609940730262937128958950003583799967207254304360284078895771796150945516748243471030702609144621572289880258182545180325707018860872113128079512233426288368622321503775666622503982534335974568884423900265498198385487948292206894721689831099698365846814022854243330660339850886445804001034933970427567186443383770486037861622771738545623065874679014086723327636718751234567890123456789012345678901e-308',
           b'2.4703282292062327208828439643411068618252990130716238221279284125033775363510437593264991818081799618989828234772285886546332835517796989819938739800539093906315035659515570226392290858392449105184435931802849936536152500319370457678249219365623669863658480757001585769269903706311928279558551332927834338409351978015531246597263579574622766465272827220056374006485499977096599470454020828166226237857393450736339007967761930577506740176324673600968951340535537458516661134223766678604162159680461914467291840300530057530849048765391711386591646239524912623653881879636239373280423891018672348497668235089863388587925628302755995657524455507255189313690836254779186948667994968324049705821028513185451396213837722826145437693412532098591327667236328125e-324',
           b'2.4703282292062327208828439643411068618252990130716238221279284125033775363510437593264991818081799618989828234772285886546332835517796989819938739800539093906315035659515570226392290858392449105184435931802849936536152500319370457678249219365623669863658480757001585769269903706311928279558551332927834338409351978015531246597263579574622766465272827220056374006485499977096599470454020828166226237857393450736339007967761930577506740176324673600968951340535537458516661134223766678604162159680461914467291840300530057530849048765391711386591646239524912623653881879636239373280423891018672348497668235089863388587925628302755995657524455507255189313690836254779186948667994968324049705821028513185451396213837722826145437693412532098591327667236328125000000000000000000001e-324']

def u8table(name, data):
    out = ['pub(crate) const %s: [u8; %d] = [' % (name, len(data))]
    for i in range(0, len(data), 24):
        out.append('    ' + ' '.join('%d,' % x for x in data[i:i + 24]))
    out.append('];')
    return '\n'.join(out)

def u64table(name, xs):
    out = ['pub(crate) const %s: [u64; %d] = [' % (name, len(xs))]
    for i in range(0, len(xs), 4):
        out.append('    ' + ' '.join('0x%016X,' % x for x in xs[i:i + 4]))
    out.append('];')
    return '\n'.join(out)

def main():
    parts = ['//! Generated by gen/gen_text.py from node and Python; do not edit.', '']
    printed = [s.encode() for s in node_print(PRINT_X)]
    parts.append(u64table('PRINT_X', PRINT_X))
    parts.append(u64table('PRINT_LEN', [len(s) for s in printed]))
    parts.append(u8table('PRINT_BYTES', b''.join(printed)))
    # random print, from node
    r = model.Rng(SEED)
    xs = [model.operand(r) for _ in range(N_TEXT)]
    h = 0xCBF29CE484222325
    for s in node_print(xs):
        for c in s.encode():
            h = model.fnv(h, c)
        h = model.fnv(h, 256)
    parts.append('pub(crate) const PRINT_SUM: u64 = 0x%016X;' % h)
    # directed parse, from node
    want = node_parse(PARSE_S)
    parts.append(u64table('PARSE_LEN', [len(s) for s in PARSE_S]))
    parts.append(u8table('PARSE_BYTES', b''.join(PARSE_S)))
    parts.append(u64table('PARSE_WANT', want))
    # random parse, from Python, checked against node
    r = model.Rng(SEED)
    ss = [dec_string(r) for _ in range(N_TEXT)]
    py = [model.bits(float(s)) for s in ss]
    nd = node_parse(ss)
    assert py == nd, 'python and node disagree'
    h = 0xCBF29CE484222325
    for v in py:
        h = model.fnv(h, v)
    parts.append('pub(crate) const PARSE_SUM: u64 = 0x%016X;' % h)
    parts.append('pub(crate) const N_TEXT: u64 = %d;' % N_TEXT)
    parts.append('pub(crate) const TEXT_SEED: u64 = 0x%016X;' % SEED)
    open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'text_vectors.rt'), 'w').write('\n'.join(parts) + '\n')

main()
