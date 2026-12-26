"""Contact sheet of the corpus: svg_demo's rendering beside headless Chrome's (if present).

    python3 -I model/sheet.py DEMO CORPUS_DIR OUT_DIR FONT BOLDFONT

Each well-formed corpus file (not named bad-*) is drawn by svg_demo at its intrinsic size, and,
if `google-chrome` is installed, by Chrome from a file:// page holding it as an <img> of the
same size (network disabled: every host name resolves to nothing, a dead proxy, no background
networking). Writes OUT_DIR/sheet.png (and the single images), and prints for each file the
mean absolute channel difference between the two (informative only).
"""
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw


def ours(demo, svg, out_ppm, font, bold):
    subprocess.run([demo, 'render', svg, out_ppm, '0', '0', font, bold], check=True)
    return Image.open(out_ppm).convert('RGB')


def chrome(svg, w, h, out_png, prof):
    page = out_png + '.html'
    with open(page, 'w') as f:
        f.write('<!DOCTYPE html><html><body style="margin:0;background:white">'
                '<img src="file://%s" width="%d" height="%d" style="display:block"></body></html>' % (os.path.abspath(svg), w, h))
    cmd = ['google-chrome', '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
           '--disable-background-networking', '--disable-component-update', '--disable-sync', '--no-pings',
           '--disable-default-apps', '--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=127.0.0.1:9',
           '--user-data-dir=' + prof, '--force-device-scale-factor=1', '--virtual-time-budget=3000',
           '--window-size=%d,%d' % (max(w, 200) + 100, max(h, 200) + 200), '--screenshot=' + out_png, 'file://' + page]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    return Image.open(out_png).convert('RGB').crop((0, 0, w, h))


def diff(a, b):
    pa = a.tobytes()
    pb = b.tobytes()
    return sum(abs(x - y) for x, y in zip(pa, pb)) / max(1, len(pa))


def main():
    demo, corpus, outdir, font, bold = sys.argv[1:6]
    os.makedirs(outdir, exist_ok=True)
    have_chrome = shutil.which('google-chrome') is not None
    prof = os.path.join(outdir, 'chrome-profile')
    rows = []
    for name in sorted(os.listdir(corpus)):
        if not name.endswith('.svg') or name.startswith('bad-'):
            continue
        base = name[:-4]
        a = ours(demo, os.path.join(corpus, name), os.path.join(outdir, base + '.ppm'), font, bold)
        a.save(os.path.join(outdir, base + '.svg.png'))
        b = None
        if have_chrome:
            b = chrome(os.path.join(corpus, name), a.width, a.height, os.path.join(outdir, base + '.chrome.png'), prof)
            print('%-28s %dx%d  mean |diff| %.2f' % (name, a.width, a.height, diff(a, b)))
        rows.append((name, a, b))
    pad = 8
    label = 16
    colw = max(r[1].width for r in rows)
    width = pad + (colw + pad) * (2 if have_chrome else 1)
    height = pad + sum(r[1].height + label + pad for r in rows)
    sheet = Image.new('RGB', (width, height), (200, 200, 200))
    d = ImageDraw.Draw(sheet)
    y = pad
    for name, a, b in rows:
        d.text((pad, y), name + ('   (left: svg crate, right: Chrome)' if b else ''), fill=(0, 0, 0))
        sheet.paste(a, (pad, y + label))
        if b:
            sheet.paste(b, (pad + colw + pad, y + label))
        y += a.height + label + pad
    sheet.save(os.path.join(outdir, 'sheet.png'))
    print('sheet:', os.path.join(outdir, 'sheet.png'))


if __name__ == '__main__':
    main()
