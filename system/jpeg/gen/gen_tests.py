"""Writes src/jpeg_tests.rt: JPEG files written by the host's Pillow (several qualities, 4:4:4,
4:2:2 and 4:2:0 subsampling, greyscale, restart markers, EXIF and comment segments, odd sizes;
baseline and progressive),
with the pixels the specification gives (gen/jpegspec.py, a transliteration of specs/) and the
pixels Pillow decodes; files changed by hand (Adobe RGB, fill bytes); and broken files (cut short,
bytes changed, progressive), whose expected result is again what the spec gives (None or
pixels). It prints the largest per-channel difference from Pillow's decoding over the good files.
Run from system/jpeg: python3 -I gen/gen_tests.py"""
import io, os, random, struct, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jpegspec
import progenc
from PIL import Image

rnd = random.Random(1992)
LIM = 1 << 20


def lit(bs):
    return 'b"' + ''.join('\\x%02x' % c for c in bs) + '"'


def picture(w, h, seed, noise=12):
    """Smooth colour gradients with a little noise (chroma that changes slowly, as in
    photographs, so that Pillow's 'fancy' chroma upsampling and replication stay close)."""
    r = random.Random(seed)
    im = Image.new('RGB', (w, h))
    im.putdata([(x * 200 // w + y * 30 // h + r.randrange(noise),
                 y * 180 // h + 40 + r.randrange(noise),
                 230 - x * 120 // w + y * 10 // h + r.randrange(noise)) for y in range(h) for x in range(w)])
    return im


def save(im, **kw):
    buf = io.BytesIO()
    im.save(buf, 'JPEG', **kw)
    return buf.getvalue()


def pillow(b):
    im = Image.open(io.BytesIO(b))
    im.load()
    rgb = im.convert('RGB')
    w, h = rgb.size
    return [0xff000000 | (p[0] << 16) | (p[1] << 8) | p[2] for p in rgb.getdata()]


def diff(a, b):
    return max(max(abs((x >> s & 255) - (y >> s & 255)) for s in (0, 8, 16)) for x, y in zip(a, b))


good = []   # (name, bytes, w, h, spec pixels, Pillow pixels, tolerance)
SUB = {0: '444', 1: '422', 2: '420'}


def add(name, b, tol):
    r = jpegspec.decode(LIM, b)
    assert r is not None, name
    # a file is baseline or progressive, never both
    assert (jpegspec.baseline(LIM, b) is None) != (jpegspec.progressive(LIM, b) is None), name
    w, h, px = r
    pil = pillow(b)
    d = diff(px, pil)
    assert d <= tol, (name, d)
    good.append((name, b, w, h, px, pil, tol, d))


for q in (10, 50, 75, 95):
    add('GREY_Q%d' % q, save(picture(19, 13, q).convert('L'), quality=q), 0)
add('GREY_1X1', save(picture(1, 1, 3).convert('L'), quality=80), 0)
add('GREY_8X8', save(picture(8, 8, 4).convert('L'), quality=80), 0)
for ss in (0, 1, 2):
    for q in (30, 75, 95):
        add('RGB_%s_Q%d' % (SUB[ss], q), save(picture(21, 11, ss * 7 + q), quality=q, subsampling=ss),
            0 if ss == 0 else 16)
add('RGB_420_1X1', save(picture(1, 1, 5), quality=90, subsampling=2), 16)
add('RGB_420_17X9', save(picture(17, 9, 6), quality=85, subsampling=2), 16)
add('RGB_422_9X17', save(picture(9, 17, 7), quality=85, subsampling=1), 16)
add('RST_GREY', save(picture(24, 17, 8).convert('L'), quality=70, restart_marker_blocks=1), 0)
add('RST_444', save(picture(19, 13, 9), quality=70, subsampling=0, restart_marker_rows=1), 0)
add('RST_420', save(picture(40, 24, 10), quality=70, subsampling=2, restart_marker_blocks=3), 16)
exif = b'Exif\x00\x00MM\x00\x2a\x00\x00\x00\x08\x00\x00\x00\x00\x00\x00'
add('EXIF_COM', save(picture(13, 9, 11), quality=80, subsampling=2, exif=exif, comment='a comment'), 16)

# An Adobe file with transform 0 (the components are R, G, B as stored): Pillow's 4:4:4 file
# without its JFIF APP0, with an APP14 "Adobe" segment saying so.
base = save(picture(12, 10, 12), quality=90, subsampling=0)
assert base[2:4] == b'\xff\xe0'
app0 = 2 + struct.unpack('>H', base[4:6])[0]
adobe = b'\xff\xee' + struct.pack('>H', 14) + b'Adobe' + bytes([0, 100, 0, 0, 0, 0, 0])
add('ADOBE_RGB', base[:2] + adobe + base[2 + app0:], 0)
# Fill bytes (B.1.1.2) before markers.
add('FILL', base[:2] + b'\xff\xff' + base[2:], 0)

# Progressive files (SOF2; the IJG library's scan script: DC first and refinement scans of all three
# components interleaved, AC first scans with successive approximation, AC refinement scans).
P = dict(progressive=True)
for q in (50, 95):
    add('P_GREY_Q%d' % q, save(picture(19, 13, 20 + q).convert('L'), quality=q, **P), 0)
add('P_GREY_1X1', save(picture(1, 1, 21).convert('L'), quality=80, **P), 0)
for ss in (0, 1, 2):
    add('P_RGB_%s_Q75' % SUB[ss], save(picture(21, 11, 22 + ss), quality=75, subsampling=ss, **P), 0 if ss == 0 else 16)
add('P_RGB_420_1X1', save(picture(1, 1, 25), quality=90, subsampling=2, **P), 16)
add('P_RGB_420_17X9', save(picture(17, 9, 26), quality=85, subsampling=2, **P), 16)
add('P_RGB_422_9X17', save(picture(9, 17, 27), quality=85, subsampling=1, **P), 16)
add('P_RST_GREY', save(picture(24, 17, 28).convert('L'), quality=70, restart_marker_blocks=1, **P), 0)
add('P_RST_444', save(picture(19, 13, 29), quality=70, subsampling=0, restart_marker_rows=1, **P), 0)
add('P_RST_420', save(picture(40, 24, 30), quality=70, subsampling=2, restart_marker_blocks=3, **P), 16)
# noisier, so that the AC scans have long EOB runs and the refinement scans ZRLs and correction bits
add('P_NOISY_444', save(picture(40, 32, 31, 90), quality=92, subsampling=0, **P), 0)
add('P_OPT_420', save(picture(33, 20, 32, 30), quality=90, subsampling=2, optimize=True, **P), 16)

# Progressive files with scan scripts Pillow does not write (gen/progenc.py rewrites a Pillow
# baseline file's coefficients): Pillow decodes each exactly as the baseline file it came from.
DC1 = [([c], 0, 0, 0, 0, 0) for c in range(3)]                 # a DC scan for each component
AC1 = [([c], 1, 63, 0, 0, 0) for c in range(3)]
SA = [([0], 0, 0, 0, 2, 2), ([1], 0, 0, 0, 2, 0), ([2], 0, 0, 0, 2, 1),     # DRI changed between scans
      ([0], 1, 2, 0, 3, 0), ([0], 3, 9, 0, 3, 3), ([0], 10, 63, 0, 3, 0), ([1], 1, 63, 0, 2, 1),
      ([2], 1, 63, 0, 2, 0), ([0], 0, 0, 2, 1, 0), ([1], 0, 0, 2, 1, 4), ([2], 0, 0, 2, 1, 0),
      ([0], 0, 0, 1, 0, 1), ([1], 0, 0, 1, 0, 0), ([2], 0, 0, 1, 0, 0), ([0], 1, 2, 3, 2, 0),
      ([0], 3, 63, 3, 2, 2), ([0], 1, 63, 2, 1, 0), ([0], 1, 63, 1, 0, 5), ([1], 1, 63, 2, 1, 0),
      ([1], 1, 63, 1, 0, 0), ([2], 1, 63, 2, 1, 3), ([2], 1, 63, 1, 0, 0)]
SB = ([([0, 1, 2], 0, 0, 0, 3, 1), ([0, 1, 2], 0, 0, 3, 2, 0), ([0, 1, 2], 0, 0, 2, 1, 2), ([0, 1, 2], 0, 0, 1, 0, 0)]
      + [([c], k, k, 0, 1, 0) for c in range(3) for k in range(1, 64)] + [([c], 1, 63, 1, 0, c) for c in range(3)])
SG = [([0], 0, 0, 0, 4, 0), ([0], 0, 0, 4, 3, 1), ([0], 0, 0, 3, 2, 0), ([0], 0, 0, 2, 1, 0), ([0], 0, 0, 1, 0, 0),
      ([0], 1, 5, 0, 5, 0), ([0], 6, 63, 0, 4, 2), ([0], 1, 5, 5, 4, 0), ([0], 1, 5, 4, 3, 0), ([0], 1, 5, 3, 2, 1),
      ([0], 6, 63, 4, 3, 0), ([0], 6, 63, 3, 2, 0), ([0], 1, 63, 2, 1, 0), ([0], 1, 63, 1, 0, 0)]


def add_script(name, base, script, tol):
    p = progenc.progressive(base, script)
    assert pillow(p) == pillow(base), name
    add(name, p, tol)


add_script('S_DC1_444', save(picture(21, 11, 40, 40), quality=90, subsampling=0), DC1 + AC1, 0)
add_script('S_DC1_420', save(picture(33, 20, 41, 40), quality=90, subsampling=2), DC1 + AC1, 16)
add_script('S_SA_422', save(picture(40, 24, 42, 30), quality=95, subsampling=1), SA, 16)
add_script('S_SA_420', save(picture(17, 9, 43, 12), quality=95, subsampling=2), SA, 16)
add_script('S_SB_444', save(picture(19, 13, 44, 60), quality=85, subsampling=0), SB, 0)
add_script('S_SG_GREY', save(picture(27, 19, 45, 90).convert('L'), quality=97), SG, 0)

bad = []    # (name, bytes, the spec's result)


def add_bad(name, b):
    bad.append((name, b, jpegspec.decode(LIM, b)))


src = [g[1] for g in good if g[0] in ('RGB_420_Q75', 'RST_420', 'GREY_Q50')]
for i, b in enumerate(src):
    for cut in (2, 20, len(b) // 3, len(b) // 2, len(b) - 3, len(b) - 1):
        add_bad('CUT%d_%d' % (i, cut), b[:cut])
    for k in range(6):
        c = bytearray(b)
        at = rnd.randrange(2, len(c))
        c[at] = rnd.randrange(256)
        add_bad('BYTE%d_%d_%d' % (i, at, c[at]), bytes(c))
for i, b in enumerate(g[1] for g in good if g[0] in ('P_RGB_420_Q75', 'P_RST_420', 'S_SA_420')):
    for cut in (20, len(b) // 3, len(b) // 2, len(b) - 3, len(b) - 1):
        add_bad('PCUT%d_%d' % (i, cut), b[:cut])
    for k in range(8):
        c = bytearray(b)
        at = rnd.randrange(2, len(c))
        c[at] = rnd.randrange(256)
        add_bad('PBYTE%d_%d_%d' % (i, at, c[at]), bytes(c))
add_bad('EMPTY', b'')
add_bad('PROGRESSIVE', save(picture(16, 8, 13), quality=75, progressive=True))
add_bad('CMYK', save(picture(8, 8, 14).convert('CMYK'), quality=75))

out = []
w = out.append
w('//! Generated by gen/gen_tests.py. Do not edit.')
w('')
w('use crate::{decode, decode_baseline, decode_progressive, to_surface};')
w('')
w('''#[partial]
fn same(jpg: &[u8], w: usize, h: usize, px: &[u32]) -> bool {
    match decode(jpg, 1 << 20) {
        None => false,
        Some(img) => img.width == w && img.height == h && img.pixels.as_slice() == px,
    }
}

fn none(jpg: &[u8], lim: usize) -> bool {
    match decode(jpg, lim) {
        None => true,
        Some(_) => false,
    }
}

fn channel_near(a: u32, b: u32, tol: u32) -> bool {
    (if a > b { a - b } else { b - a }) <= tol
}

/// Every pixel within `tol` of the reference in each channel.
#[partial]
fn near(jpg: &[u8], px: &[u32], tol: u32) -> bool {
    let img = match decode(jpg, 1 << 20) {
        None => return false,
        Some(img) => img,
    };
    if img.pixels.len() != px.len() {
        return false;
    }
    let mut i = 0;
    while i < px.len() {
        let a = img.pixels[i];
        let b = px[i];
        if !(channel_near(a >> 16 & 255, b >> 16 & 255, tol) && channel_near(a >> 8 & 255, b >> 8 & 255, tol)
            && channel_near(a & 255, b & 255, tol) && a >> 24 == 255)
        {
            return false;
        }
        i += 1;
    }
    true
}
''')
for name, b, wd, ht, px, pil, tol, d in good:
    w('const J_%s: &[u8] = %s;' % (name, lit(b)))
    w('const X_%s: [u32; %d] = [%s];' % (name, len(px), ', '.join('0x%08x' % v for v in px)))
    if pil != px:
        w('const Q_%s: [u32; %d] = [%s];' % (name, len(pil), ', '.join('0x%08x' % v for v in pil)))
w('')
w('/// The pixels the spec gives (gen/jpegspec.py), exactly.')
w('#[test]')
w('#[partial]')
w('fn as_the_spec() {')
for name, b, wd, ht, px, pil, tol, d in good:
    w('    assert!(same(J_%s, %d, %d, &X_%s));' % (name, wd, ht, name))
w('}')
w('')
w('/// Within the stated tolerance of what Pillow decodes (0 without chroma subsampling; with it,')
w('/// Pillow\'s "fancy" upsampling differs from replication).')
w('#[test]')
w('#[partial]')
w('fn near_pillow() {')
for name, b, wd, ht, px, pil, tol, d in good:
    w('    assert!(near(J_%s, &%s_%s, %d)); // measured: %d' % (name, 'Q' if pil != px else 'X', name, tol, d))
w('}')
w('')
for k, (name, b, r) in enumerate(bad):
    w('const B%d: &[u8] = %s; // %s' % (k, lit(b), name))
    if r is not None:
        w('const BX%d: [u32; %d] = [%s];' % (k, len(r[2]), ', '.join('0x%08x' % v for v in r[2])))
w('')
w('/// Broken files: refused, or decoded as the spec says (no panic either way).')
w('#[test]')
w('#[partial]')
w('fn broken() {')
for k, (name, b, r) in enumerate(bad):
    if r is None:
        w('    assert!(none(B%d, 1 << 20));' % k)
    else:
        w('    assert!(same(B%d, %d, %d, &BX%d));' % (k, r[0], r[1], k))
w('    // the pixel limit')
w('    assert!(none(J_GREY_Q50, %d));' % (19 * 13 - 1))
w('    assert!(!none(J_GREY_Q50, %d));' % (19 * 13))
w('}')
w('')
w('/// A baseline file is not progressive, and a progressive one not baseline.')
w('#[test]')
w('#[partial]')
w('fn kinds() {')
w('    assert!(match decode_progressive(J_RGB_420_Q75, 1 << 20) { None => true, Some(_) => false });')
w('    assert!(match decode_baseline(J_P_RGB_420_Q75, 1 << 20) { None => true, Some(_) => false });')
w('    assert!(match decode_baseline(J_RGB_420_Q75, 1 << 20) { None => false, Some(_) => true });')
w('    assert!(match decode_progressive(J_P_RGB_420_Q75, 1 << 20) { None => false, Some(_) => true });')
w('}')
w('')
w('#[test]')
w('#[partial]')
w('fn surface() {')
w('    let img = match decode(J_RGB_444_Q95, 1 << 20) {')
w('        Some(i) => i,')
w('        None => panic!(),')
w('    };')
w('    let s = match to_surface(&img) {')
w('        Some(s) => s,')
w('        None => panic!(),')
w('    };')
w('    assert!(s.width == 21 && s.height == 11 && s.pixels.len() == 231);')
w('    assert!(s.pixels[0] == X_RGB_444_Q95[0] % 0x1000000 && s.pixels[230] == X_RGB_444_Q95[230] % 0x1000000);')
w('}')
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'jpeg_tests.rt'), 'w').write('\n'.join(out) + '\n')

print('good files: %d, broken files: %d (%d refused, %d decoded)'
      % (len(good), len(bad), sum(1 for b in bad if b[2] is None), sum(1 for b in bad if b[2] is not None)))
for name, b, wd, ht, px, pil, tol, d in good:
    print('  %-14s %2dx%-2d %5d bytes  max |spec - Pillow| per channel: %d' % (name, wd, ht, len(b), d))
print('largest difference from Pillow: without subsampling %d, with subsampling %d'
      % (max(g[7] for g in good if g[6] == 0), max(g[7] for g in good if g[6] != 0)))
