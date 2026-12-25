"""Writes src/gif_tests.rt: GIF files made by gen/gifmake.py and by Pillow, with the pixels the
specification gives (gifmake.expect), each checked here against the spec's Python model
(gen/model.py) and against Pillow's decoder; and broken files, which the model must refuse.
Run from system/gif: python3 -I gen/gen_tests.py"""
import io, os, random, struct, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gifmake import make, expect, lzw, subblocks
import model
from PIL import Image

rnd = random.Random(1987)
LIM = 1 << 20


def lit(bs):
    return 'b"' + ''.join('\\x%02x' % c for c in bs) + '"'


def pal(n, seed):
    r = random.Random(seed)
    return bytes(r.randrange(256) for _ in range(3 * n))


def noisy(w, h, n, seed, runs=False):
    r = random.Random(seed)
    if runs:   # long runs, so that LZW strings grow long
        return [((x // 7) + (y // 5)) % n for y in range(h) for x in range(w)]
    return [r.randrange(n) for _ in range(w * h)]


def pil_pixels(b):
    im = Image.open(io.BytesIO(b))
    im.seek(0)
    return [a << 24 | r << 16 | g << 8 | bl if a else 0 for (r, g, bl, a) in im.convert('RGBA').getdata()]


cases = []    # (name, gif, w, h, pixels)
pil_same = pil_diff = 0
notes = []


def add(name, **kw):
    global pil_same, pil_diff
    b = make(**kw)
    px = expect(**kw)
    got = model.decode(LIM, b)
    assert got == (kw['sw'], kw['sh'], px), name
    if pil_pixels(b) == px:
        pil_same += 1
    else:
        pil_diff += 1; notes.append(name)
    cases.append((name, b, kw['sw'], kw['sh'], px))


P4, P16, P256 = pal(4, 1), pal(16, 2), pal(256, 3)
add('SMALL', sw=3, sh=2, fw=3, fh=2, idx=[0, 1, 2, 3, 2, 1], gpal=P4)
add('ONE', sw=1, sh=1, fw=1, fh=1, idx=[1], gpal=P4, version=b'87a')
add('MONO', sw=9, sh=5, fw=9, fh=5, idx=noisy(9, 5, 2, 4), gpal=pal(2, 5))
for m in range(2, 9):
    n = min(1 << m, 256)
    add('M%d' % m, sw=17, sh=13, fw=17, fh=13, idx=noisy(17, 13, n, 10 + m), gpal=pal(n, 20 + m), m=m)
add('M8_SMALLPAL', sw=6, sh=6, fw=6, fh=6, idx=noisy(6, 6, 5, 30), gpal=pal(5, 31), m=8)
add('LOCAL', sw=8, sh=8, fw=8, fh=8, idx=noisy(8, 8, 16, 32), gpal=P4, lpal=P16)
add('LOCAL_ONLY', sw=7, sh=4, fw=7, fh=4, idx=noisy(7, 4, 16, 33), lpal=P16)
add('PLACED', sw=20, sh=15, fw=9, fh=6, left=5, top=7, idx=noisy(9, 6, 16, 34), gpal=P16)
add('CLIPPED', sw=10, sh=10, fw=8, fh=8, left=6, top=4, idx=noisy(8, 8, 4, 35), gpal=P4)
add('TRANS', sw=12, sh=9, fw=12, fh=9, idx=noisy(12, 9, 16, 36), gpal=P16, trans=3)
add('TRANS_PLACED', sw=12, sh=9, fw=5, fh=4, left=2, top=3, idx=noisy(5, 4, 4, 37), gpal=P4, trans=0)
for h in (1, 2, 3, 4, 5, 8, 9, 13, 17):
    add('INTER_H%d' % h, sw=6, sh=h, fw=6, fh=h, idx=noisy(6, h, 16, 40 + h), gpal=P16, interlace=True)
add('INTER_PLACED', sw=30, sh=30, fw=11, fh=19, left=9, top=4, idx=noisy(11, 19, 16, 50), lpal=P16, interlace=True,
    trans=5)
add('SUB7', sw=16, sh=16, fw=16, fh=16, idx=noisy(16, 16, 16, 51), gpal=P16, sub=7)
add('NO_CLEAR_FIRST', sw=10, sh=10, fw=10, fh=10, idx=noisy(10, 10, 4, 52), gpal=P4, clear_first=False)
add('EXTS', sw=5, sh=5, fw=5, fh=5, idx=noisy(5, 5, 4, 53), gpal=P4,
    extra=b'\x21\xfe' + subblocks(b'a comment', 4) + b'\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00')
add('MORE_FRAMES', sw=4, sh=4, fw=4, fh=4, idx=noisy(4, 4, 4, 54), gpal=P4,
    more=b'\x2c\x00\x00\x00\x00\x04\x00\x04\x00\x00\x02' + subblocks(lzw([3] * 16, 2)))
# long strings and a full table: with a clear when full, and without (deferred clear)
add('RUNS', sw=120, sh=90, fw=120, fh=90, idx=noisy(120, 90, 256, 55, runs=True), gpal=P256, m=8)
add('FULL_CLEAR', sw=128, sh=128, fw=128, fh=128, idx=noisy(128, 128, 256, 56), gpal=P256)
add('FULL_DEFERRED', sw=128, sh=128, fw=128, fh=128, idx=noisy(128, 128, 256, 57), gpal=P256, clear_full=False)
add('FULL_DEFERRED_4', sw=200, sh=100, fw=200, fh=100, idx=noisy(200, 100, 4, 58), gpal=P4, clear_full=False)

# Pillow's own encoder
def add_pil(name, im, **save):
    global pil_same, pil_diff
    f = io.BytesIO()
    im.save(f, 'GIF', **save)
    b = f.getvalue()
    px = pil_pixels(b)
    got = model.decode(LIM, b)
    assert got == (im.width, im.height, px), name
    pil_same += 1
    cases.append((name, b, im.width, im.height, px))

im = Image.new('P', (23, 17))
im.putpalette(list(P256))
im.putdata(noisy(23, 17, 200, 60))
add_pil('PIL_P', im)
add_pil('PIL_P_INTER', im, interlace=True)
add_pil('PIL_P_TRANS', im, transparency=7)
im2 = Image.new('RGB', (31, 9))
im2.putdata([(x * 8, y * 28, (x * y) % 256) for y in range(9) for x in range(31)])
add_pil('PIL_RGB', im2)
im3 = Image.new('L', (13, 13))
im3.putdata([(x * 19 + y * 7) % 256 for y in range(13) for x in range(13)])
add_pil('PIL_L', im3)
im4 = Image.new('1', (19, 7))
im4.putdata([255 * ((x + y) % 3 == 0) for y in range(7) for x in range(19)])
add_pil('PIL_1', im4)

# broken files: the model must refuse every one
good = make(sw=4, sh=4, fw=4, fh=4, idx=noisy(4, 4, 4, 70), gpal=P4)
bad = []
def B(name, b):
    assert model.decode(LIM, b) is None, name
    bad.append((name, b))
gb = bytearray(good)
B('signature', b'GIF88a' + good[6:])
B('signature 2', b'GIF89b' + good[6:])
B('cut header', good[:12])
B('cut table', good[:20])
B('width 0', good[:6] + b'\0\0' + good[8:])
B('height 0', good[:8] + b'\0\0' + good[10:])
B('width 16385', good[:6] + struct.pack('<H', 16385) + good[8:])
q = 13 + 12
B('trailer first', good[:q] + b'\x3b')
B('unknown block', good[:q] + b'\x2a' + good[q:])
B('frame width 0', good[:q + 5] + b'\0\0' + good[q + 7:])
B('code size 1', good[:q + 10] + b'\x01' + good[q + 11:])
B('code size 9', good[:q + 10] + b'\x09' + good[q + 11:])
B('no terminator', good[:-3])
B('cut data', good[:q + 14])
B('GCE size 5', good[:q] + b'\x21\xf9\x05\x01\x00\x00\x00\x00\x00' + good[q:])
B('extension cut', good[:q] + b'\x21\xfe\x09abc')
def frame(idx, data, fw=4, fh=4, pal=P4):
    return make(sw=fw, sh=fh, fw=fw, fh=fh, idx=[0] * (fw * fh), gpal=pal)[:13 + len(pal)] + \
        b'\x2c' + struct.pack('<HHHHB', 0, 0, fw, fh, 0) + b'\x02' + subblocks(data) + b'\x3b'
def pack(codes, m=2):
    """Codes at the sizes a decoder reads them (every code after the first since a clear makes an
    entry while the table has room)."""
    acc = n = 0; out = bytearray()
    size, nxt, more = m + 1, (1 << m) + 2, False
    for c in codes:
        acc |= c << n; n += size
        while n >= 8: out.append(acc & 255); acc >>= 8; n -= 8
        if c == 1 << m:
            size, nxt, more = m + 1, (1 << m) + 2, False
        elif c != (1 << m) + 1:
            if more and nxt < 4096:
                nxt += 1
                if nxt == 1 << size and size < 12: size += 1
            more = True
    if n: out.append(acc)
    return bytes(out)
B('too few pixels', frame(None, pack([4] + [1] * 15 + [5])))
B('too many pixels', frame(None, pack([4] + [1] * 17 + [5])))
B('no end code', frame(None, pack([4] + [1] * 16)))
B('code past table', frame(None, pack([4, 1, 7] + [1] * 14 + [5])))
B('first code not a root', frame(None, pack([4, 6] + [1] * 15 + [5])))
B('code after clear not a root', frame(None, pack([4, 1, 1, 4, 7] + [1] * 13 + [5])))
assert model.decode(LIM, frame(None, pack([4] + [1] * 16 + [5]))) is not None   # the same, well formed
B('index past palette', make(sw=4, sh=4, fw=4, fh=4, idx=[0] * 15 + [3], gpal=pal(2, 71), m=2))
B('no colour table', make(sw=4, sh=4, fw=4, fh=4, idx=[0] * 16))

out = []
w = out.append
w('//! Generated by gen/gen_tests.py. Do not edit.')
w('')
w('use crate::decode;')
w('''
#[partial]
fn same(gif: &[u8], w: usize, h: usize, px: &[u32]) -> bool {
    match decode(gif, 1 << 20) {
        None => false,
        Some(img) => img.width == w && img.height == h && img.pixels.as_slice() == px,
    }
}

fn none(gif: &[u8], lim: usize) -> bool {
    match decode(gif, lim) {
        None => true,
        Some(_) => false,
    }
}
''')
for name, b, wd, ht, px in cases:
    w('const G_%s: &[u8] = %s;' % (name, lit(b)))
    w('const X_%s: [u32; %d] = [%s];' % (name, len(px), ', '.join('0x%08x' % v for v in px)))
w('')
w('#[test]')
w('#[partial]')
w('fn images() {')
for name, b, wd, ht, px in cases:
    w('    assert!(same(G_%s, %d, %d, &X_%s));' % (name, wd, ht, name))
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
w('    // the pixel limit, on the screen (20 x 15) and on the frame (9 x 6)')
w('    assert!(none(G_PLACED, %d));' % (20 * 15 - 1))
w('    assert!(!none(G_PLACED, %d));' % (20 * 15))
w('    assert!(none(G_CLIPPED, %d));' % (8 * 8 - 1))
w('}')
open('src/gif_tests.rt', 'w').write('\n'.join(out) + '\n')
print('cases', len(cases), 'bad', len(bad), 'pillow same', pil_same, 'differs', pil_diff, notes)
