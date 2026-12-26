"""Decodes the WOFF and WOFF2 files this machine has next to their TrueType originals with the
reference decoder and compares the result with the original (compare.py)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import woff_ref, compare
PAIRS = [('/usr/share/fonts-font-awesome/fonts/fontawesome-webfont.woff', '/usr/share/fonts/truetype/font-awesome/fontawesome-webfont.ttf'),
         ('/usr/share/fonts-font-awesome/fonts/fontawesome-webfont.woff2', '/usr/share/fonts/truetype/font-awesome/fontawesome-webfont.ttf'),
         ('/usr/share/fonts/woff/material-design-icons-iconfont/MaterialIcons-Regular.woff', '/usr/share/fonts/truetype/material-design-icons-iconfont/MaterialIcons-Regular.ttf'),
         ('/usr/share/fonts/woff/material-design-icons-iconfont/MaterialIcons-Regular.woff2', '/usr/share/fonts/truetype/material-design-icons-iconfont/MaterialIcons-Regular.ttf')]
for name in ['Lato-Regular', 'Lato-Bold', 'Lato-Italic', 'Lato-BoldItalic']:
    PAIRS.append(('/usr/share/sphinx_rtd_theme/static/fonts/%s.woff2' % name, '/usr/share/fonts/truetype/lato/%s.ttf' % name))
for w, t in PAIRS:
    d = woff_ref.decode(open(w, 'rb').read())
    if d is None:
        print('REFUSED', w); continue
    diffs = compare.compare(d, open(t, 'rb').read())
    print(os.path.basename(w), len(d), 'differences', len(diffs), diffs[:6])
