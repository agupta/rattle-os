"""Writes src/png_tests.rt: PNG files made by gen/pngmake.py (every colour type, every filter,
palettes and tRNS, IDAT split, ancillary chunks) with the pixels the specification gives, and
broken files. Run from system/png: python3 -I gen/gen_tests.py"""
import os, random, struct, sys, zlib
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pngmake import make, expect, chunk, SIG, CHANNELS, blend

rnd = random.Random(1951)


def lit(bs):
    return 'b"' + ''.join('\\x%02x' % c for c in bs) + '"'


def smooth(w, h, c, seed):
    # gradients with some noise, so that every filter predicts something
    r = random.Random(seed)
    return [(x * 37 + y * 11 * (k + 1) + k * 60 + r.randrange(6)) % 256
            for y in range(h) for x in range(w) for k in range(c)]


cases = []   # (name, png bytes, width, height, expected pixels)


def add(name, w, h, ct, samples, **kw):
    png = make(w, h, ct, samples, **kw)
    cases.append((name, png, w, h, expect(w, h, ct, samples, kw.get('plte'), kw.get('trns'), kw.get('depth', 8))))
    return png


for ct in (0, 2, 4, 6):
    for ft in range(5):
        add('T%d_F%d' % (ct, ft), 9, 6, ct, smooth(9, 6, CHANNELS[ct], ct * 10 + ft), filters=(ft,))
    add('T%d_MIX' % ct, 13, 10, ct, smooth(13, 10, CHANNELS[ct], ct), filters=(0, 1, 2, 3, 4, 4, 3, 1))
pal = bytes(rnd.randrange(256) for _ in range(3 * 20))
idx = [rnd.randrange(20) for _ in range(11 * 7)]
for ft in range(5):
    add('T3_F%d' % ft, 11, 7, 3, idx, filters=(ft,), plte=pal)
add('T3_TRNS', 11, 7, 3, idx, filters=(4, 1), plte=pal, trns=bytes(rnd.randrange(256) for _ in range(12)))
g = smooth(8, 8, 1, 5)
add('T0_TRNS', 8, 8, 0, g, filters=(2,), trns=struct.pack('>H', g[10]))
s2 = smooth(8, 8, 3, 6)
add('T2_TRNS', 8, 8, 2, s2, filters=(3,), trns=struct.pack('>HHH', *s2[3 * 9:3 * 9 + 3]))
add('T2_PLTE', 5, 5, 2, smooth(5, 5, 3, 7), plte=pal)                   # a suggested palette, ignored
add('T6_SPLIT', 16, 12, 6, smooth(16, 12, 4, 8), filters=(4, 2, 1), idat_parts=5, level=9)
add('T2_EXTRA', 6, 4, 2, smooth(6, 4, 3, 9), extra=[(b'tEXt', b'Title\0test'), (b'gAMA', struct.pack('>I', 45455))])
add('ONE', 1, 1, 6, [10, 20, 30, 128])
# 16-bit samples: each colour type that has them, every filter (bpp 2 to 8)
for ct in (0, 2, 4, 6):
    c = CHANNELS[ct]
    s16 = [(v * 257 + rnd.randrange(256)) % 65536 for v in smooth(7, 5, c, 40 + ct)]
    add('D16_T%d' % ct, 7, 5, ct, s16, filters=(0, 1, 2, 3, 4), depth=16)
g16 = [(v * 257) % 65536 for v in smooth(6, 4, 1, 50)]
add('D16_T0_TRNS', 6, 4, 0, g16, depth=16, trns=struct.pack('>H', g16[5]))
c16 = [(v * 257 + 3) % 65536 for v in smooth(6, 4, 3, 51)]
add('D16_T2_TRNS', 6, 4, 2, c16, depth=16, filters=(4,), trns=struct.pack('>HHH', *c16[6:9]))
# 1, 2 and 4 bits: greyscale and indexed, widths that leave a part of the last byte unused
for d in (1, 2, 4):
    gl = [rnd.randrange(1 << d) for _ in range(13 * 5)]
    add('D%d_T0' % d, 13, 5, 0, gl, filters=(0, 1, 2, 3, 4), depth=d)
    pl = bytes(rnd.randrange(256) for _ in range(3 << d))
    il = [rnd.randrange(1 << d) for _ in range(11 * 6)]
    add('D%d_T3' % d, 11, 6, 3, il, filters=(4, 2), depth=d, plte=pl, trns=bytes([0, 128]))
    add('D%d_T0_TRNS' % d, 9, 3, 0, gl[:27], depth=d, trns=struct.pack('>H', gl[4]))
add('T0_STORED', 30, 3, 0, smooth(30, 3, 1, 10), level=0)
# Adam7 (8.2): every colour type, depths 1 to 16, tRNS, sizes with empty passes (below 5 × 5) and
# sizes that are not multiples of 8
for ct in (0, 2, 3, 4, 6):
    for (w, h) in ((1, 1), (3, 2), (5, 7), (13, 11), (17, 9)):
        if ct == 3:
            add('I%d_%dX%d' % (ct, w, h), w, h, 3, [rnd.randrange(20) for _ in range(w * h)], filters=(0, 1, 2, 3, 4),
                plte=pal, interlace=1)
        else:
            add('I%d_%dX%d' % (ct, w, h), w, h, ct, smooth(w, h, CHANNELS[ct], 60 + ct * 7 + w), filters=(4, 1, 0, 2, 3),
                interlace=1)
for d in (1, 2, 4):
    add('I_D%d_T0' % d, 11, 10, 0, [rnd.randrange(1 << d) for _ in range(110)], filters=(1, 4), depth=d, interlace=1)
    add('I_D%d_T3' % d, 10, 9, 3, [rnd.randrange(1 << d) for _ in range(90)], filters=(2, 3), depth=d,
        plte=bytes(rnd.randrange(256) for _ in range(3 << d)), trns=bytes([7, 200]), interlace=1)
add('I_D16_T6', 9, 9, 6, [(v * 257 + 5) % 65536 for v in smooth(9, 9, 4, 70)], filters=(0, 1, 2, 3, 4), depth=16, interlace=1)
add('I_D16_T2', 6, 7, 2, [(v * 251) % 65536 for v in smooth(6, 7, 3, 71)], filters=(4,), depth=16, interlace=1)
gi = smooth(12, 12, 1, 72)
add('I_T0_TRNS', 12, 12, 0, gi, filters=(2,), trns=struct.pack('>H', gi[30]), interlace=1)
add('I_T3_TRNS', 9, 8, 3, [rnd.randrange(20) for _ in range(72)], filters=(4,), plte=pal,
    trns=bytes(rnd.randrange(256) for _ in range(12)), interlace=1)
add('I_T6_SPLIT', 33, 20, 6, smooth(33, 20, 4, 73), filters=(4, 2, 1), idat_parts=4, level=9, interlace=1)

good = make(4, 4, 2, smooth(4, 4, 3, 11), filters=(1,))
bad = []


def fix_crc(b, at):
    # recompute the CRC of the chunk starting at byte `at`
    n = struct.unpack('>I', b[at:at + 4])[0]
    b[at + 8 + n:at + 12 + n] = struct.pack('>I', zlib.crc32(bytes(b[at + 4:at + 8 + n])))
    return b


b = bytearray(good); b[0] = 0; bad.append(('signature', bytes(b)))
b = bytearray(good); b[20] ^= 1; bad.append(('IHDR CRC', bytes(b)))
b = bytearray(good); b[-6] ^= 1; bad.append(('IEND type', bytes(b)))
bad.append(('no IEND', good[:-12]))
bad.append(('cut', good[:40]))
for name, off, v in [('depth 4 in RGB', 24, 4), ('depth 3', 24, 3), ('colour type 5', 25, 5), ('compression', 26, 1),
                     ('filter method', 27, 1), ('interlace 2', 28, 2), ('width 0', 16 + 3, 0),
                     ('interlace 1, data not interlaced', 28, 1)]:
    b = bytearray(good); b[off] = v; bad.append((name, bytes(fix_crc(b, 8))))
b = bytearray(good); b[16:20] = struct.pack('>I', 16385); bad.append(('width 16385', bytes(fix_crc(b, 8))))
bad.append(('no IDAT', SIG + chunk(b'IHDR', good[16:29]) + chunk(b'IEND', b'')))
bad.append(('bad filter', make(4, 4, 2, smooth(4, 4, 3, 11), filters=(1,))[:0] or
            (lambda raw: SIG + chunk(b'IHDR', good[16:29]) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))(
                bytes([5] + [0] * 12) + bytes([0] * 13 * 3))))
bad.append(('short data', SIG + chunk(b'IHDR', good[16:29]) + chunk(b'IDAT', zlib.compress(bytes(13 * 3))) + chunk(b'IEND', b'')))
bad.append(('long data', SIG + chunk(b'IHDR', good[16:29]) + chunk(b'IDAT', zlib.compress(bytes(13 * 4 + 1))) + chunk(b'IEND', b'')))
bad.append(('critical unknown', SIG + chunk(b'IHDR', good[16:29]) + chunk(b'ABCD', b'x') + good[33:]))
bad.append(('no PLTE', make(3, 3, 3, [0] * 9).replace(b'', b'')))  # replaced below
bad[-1] = ('no PLTE', make(3, 3, 3, [0] * 9))
bad.append(('index past palette', make(3, 3, 3, [0, 1, 2, 3, 0, 0, 0, 0, 0], plte=bytes(9))))
bad.append(('PLTE in grey', make(3, 3, 0, [0] * 9, plte=bytes(9))))
bad.append(('tRNS in RGBA', make(3, 3, 6, [0] * 36, trns=bytes(6))))
bad.append(('tRNS too long', make(3, 3, 3, [0] * 9, plte=bytes(9), trns=bytes(4))))
p = make(6, 6, 2, smooth(6, 6, 3, 12), idat_parts=3)
# IDAT, then tEXt, then IDAT: the IDAT chunks must follow one another
i1 = p.index(b'IDAT') - 4
n1 = struct.unpack('>I', p[i1:i1 + 4])[0]
split = p[:i1 + 12 + n1] + chunk(b'tEXt', b'a\0b') + p[i1 + 12 + n1:]
bad.append(('IDAT split by tEXt', split))
q = bytearray(good); i = q.index(b'IDAT') - 4; q[i + 9] ^= 1; bad.append(('IDAT CRC', bytes(q)))
# interlaced files with the wrong amount of data: a pass short, a byte too many, an empty pass
# given its filter byte; a bad filter type in the last pass; a palette index out of range in pass 7
ii = smooth(6, 5, 3, 74)
from pngmake import adam7_data, raw_data, ADAM7
ihdr_i = struct.pack('>IIBBBBB', 6, 5, 8, 2, 0, 0, 1)
araw = adam7_data(6, 5, 2, ii, (1,))
def iwrap(raw, ihdr=ihdr_i):
    return SIG + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')
bad.append(('interlaced, short', iwrap(araw[:-1])))
bad.append(('interlaced, long', iwrap(araw + b'\0')))
ihdr_s = struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 1)
bad.append(('interlaced 1x1, empty pass with a filter byte', iwrap(bytes([0, 1, 2, 3, 0]), ihdr_s)))
b = bytearray(araw); b[len(b) - (1 + 6 * 3) * 2] = 5; bad.append(('interlaced, bad filter in pass 7', iwrap(bytes(b))))
ihdr_p = struct.pack('>IIBBBBB', 4, 4, 8, 3, 0, 0, 1)
pr = adam7_data(4, 4, 3, [0] * 15 + [3], (0,))
bad.append(('interlaced, index past palette', SIG + chunk(b'IHDR', ihdr_p) + chunk(b'PLTE', bytes(9))
            + chunk(b'IDAT', zlib.compress(pr)) + chunk(b'IEND', b'')))

out = []
w = out.append
w('//! Generated by gen/gen_tests.py. Do not edit.')
w('')
w('use crate::{decode, to_surface};')
w('')
w('''#[partial]
fn same(png: &[u8], w: usize, h: usize, px: &[u32]) -> bool {
    match decode(png, 1 << 20) {
        None => false,
        Some(img) => img.width == w && img.height == h && img.pixels.as_slice() == px,
    }
}

fn none(png: &[u8], lim: usize) -> bool {
    match decode(png, lim) {
        None => true,
        Some(_) => false,
    }
}
''')
for name, png, wd, ht, px in cases:
    w('const P_%s: &[u8] = %s;' % (name, lit(png)))
    w('const X_%s: [u32; %d] = [%s];' % (name, len(px), ', '.join('0x%08x' % v for v in px)))
w('')
w('#[test]')
w('#[partial]')
w('fn images() {')
for name, png, wd, ht, px in cases:
    w('    assert!(same(P_%s, %d, %d, &X_%s));' % (name, wd, ht, name))
w('}')
w('')
w('const BAD: [&[u8]; %d] = [' % len(bad))
for name, b in bad:
    w('    %s, // %s' % (lit(b), name))
w('];')
w('')
w('#[test]')
w('#[partial]')
w('fn refuses() {')
w('    for b in BAD {')
w('        assert!(none(b, 1 << 20));')
w('    }')
w('    // the pixel limit')
w('    assert!(none(P_T6_SPLIT, %d));' % (16 * 12 - 1))
w('    assert!(!none(P_T6_SPLIT, %d));' % (16 * 12))
w('}')
w('')
name, png, wd, ht, px = [c for c in cases if c[0] == 'T3_TRNS'][0]
bg = 0x204060
w('#[test]')
w('#[partial]')
w('fn blends() {')
w('    let img = match decode(P_T3_TRNS, 1 << 20) {')
w('        Some(i) => i,')
w('        None => panic!(),')
w('    };')
w('    let s = match to_surface(&img, 0x204060) {')
w('        Some(s) => s,')
w('        None => panic!(),')
w('    };')
w('    let want: [u32; %d] = [%s];' % (len(px), ', '.join('0x%06x' % blend(v, bg) for v in px)))
w('    assert!(s.width == %d && s.height == %d && s.pixels.as_slice() == &want);' % (wd, ht))
w('}')
open('src/png_tests.rt', 'w').write('\n'.join(out) + '\n')
print('cases', len(cases), 'bad', len(bad))
