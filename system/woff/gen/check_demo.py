"""Checks woff_demo (the crate) on the six DejaVu faces of system/font/data, converted by
woff_write.py to WOFF 1.0 and to WOFF 2.0 (three variants), and on the WOFF/WOFF2 files this
machine has next to their TrueType originals:
  - the demo's sfnt equals the reference decoder's (woff_ref.py) byte for byte;
  - `woff_demo glyphs` (font::parse, then every glyph's outline and advance, and the metrics)
    gives the same dump for the decoded font as for the original TrueType file.
usage: check_demo.py WOFF_DEMO WORKDIR"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import woff_ref, woff_write

demo, work = sys.argv[1], sys.argv[2]
os.makedirs(work, exist_ok=True)
DATA = os.path.join(HERE, '..', '..', 'font', 'data')


def run(args, data):
    p = subprocess.run([demo] + args, input=data, capture_output=True)
    return p.returncode, p.stdout


def check(name, w, ttf, glyphs=True):
    rc, out = run([], w)
    ref = woff_ref.decode(w)
    ok = rc == 0 and ref is not None and out == ref
    line = '%-34s %8d -> %8d  same as reference: %s' % (name, len(w), len(out), ok)
    if glyphs and ttf is not None:
        r1, d1 = run(['glyphs'], w)
        r2, d2 = run(['glyphs'], ttf)
        same = r1 == 0 and r2 == 0 and d1 == d2
        ng = int.from_bytes(d2[:4], 'big') if r2 == 0 else -1
        line += '  glyphs (%d) and metrics equal through font: %s' % (ng, same)
        ok = ok and same
    print(line, flush=True)
    return ok


bad = 0
for f in sorted(os.listdir(DATA)):
    if not f.endswith('.ttf'):
        continue
    ttf = open(os.path.join(DATA, f), 'rb').read()
    base = f[:-4]
    variants = [('.woff', woff_write.woff1(ttf)),
                ('.woff2', woff_write.woff2(ttf)),
                ('-plainhmtx.woff2', woff_write.woff2(ttf, transform_hmtx=False)),
                ('-locaafterglyf.woff2', woff_write.woff2(ttf, loca_after_glyf=True))]
    for suffix, w in variants:
        open(os.path.join(work, base + suffix), 'wb').write(w)
        bad += not check(base + suffix, w, ttf)

PAIRS = [('/usr/share/fonts-font-awesome/fonts/fontawesome-webfont.woff', '/usr/share/fonts/truetype/font-awesome/fontawesome-webfont.ttf', True),
         ('/usr/share/fonts-font-awesome/fonts/fontawesome-webfont.woff2', '/usr/share/fonts/truetype/font-awesome/fontawesome-webfont.ttf', True),
         ('/usr/share/fonts/woff/material-design-icons-iconfont/MaterialIcons-Regular.woff', '/usr/share/fonts/truetype/material-design-icons-iconfont/MaterialIcons-Regular.ttf', True),
         # a different build from the .ttf (instructions stripped): only decoded and compared with the reference
         ('/usr/share/fonts/woff/material-design-icons-iconfont/MaterialIcons-Regular.woff2', None, False)]
for name in ['Lato-Regular', 'Lato-Bold', 'Lato-Italic', 'Lato-BoldItalic']:
    PAIRS.append(('/usr/share/sphinx_rtd_theme/static/fonts/%s.woff2' % name, '/usr/share/fonts/truetype/lato/%s.ttf' % name, True))
for w, t, g in PAIRS:
    if not os.path.exists(w):
        print('missing', w); continue
    bad += not check(os.path.basename(w), open(w, 'rb').read(), open(t, 'rb').read() if t else None, g)
print('failures', bad)
