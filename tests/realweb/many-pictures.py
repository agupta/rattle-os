#!/usr/bin/env python3
"""realweb (wave 69), the pattern of www.debian.org's home page: more decoded pixels than
nav's MAX_KEPT_PIXELS (8,388,608) across one page's pictures. debian.org's photos and
screenshots (1024 x 751, 933 x 576, 1024 x 575, 1282 x 777 and three of 1024 x 576: about 4.7
Mpx) and nine SVG icons, each drawn at its intrinsic size (not measured here); every picture
was fetched ("gweb: image got") but the early ones, the logo included, are drawn as grey
squares.

Cause (system/nav/src/gpage.rt, Session::keep_picture): when the next picture would take the
kept total over MAX_KEPT_PIXELS, `self.rpics = Vec::new()` drops *every* picture kept so far,
not just enough of the oldest ones, so the page shows only the pictures fetched after the last
reset. (Diagnosed from the code and the log; neither this page nor debian.org's sizes were run
through QEMU here, so this is the likely cause, not a confirmed one.)

  python3 tests/realweb/many-pictures.py DIR     # writes DIR/index.html and nine 1024 x 1024 PNGs
  cd DIR && python3 -m http.server 8000          # then in gweb (make run INIT=build/gweb.elf
                                                 # SCREEN=gtk): g http://10.0.2.2:8000/ Enter

Expected (Chrome): nine coloured squares. rattle-os: nine fetched, the first eight grey.
"""
import os, struct, sys, zlib


def png(path, rgb, side=1024):
    row = b"\x00" + bytes(rgb) * side
    raw = zlib.compress(row * side, 9)
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "many-pictures"
    os.makedirs(out, exist_ok=True)
    colours = [(200, 40, 40), (40, 160, 40), (40, 40, 200), (200, 160, 0), (160, 0, 160), (0, 160, 160),
               (120, 120, 120), (240, 120, 0), (0, 0, 0)]
    imgs = []
    for k, c in enumerate(colours):
        png(os.path.join(out, "p%d.png" % k), c)
        imgs.append('<img src="p%d.png" width="200" height="200" alt="%d">' % (k, k))
    open(os.path.join(out, "index.html"), "w").write(
        "<!doctype html><html><head><title>Nine pictures</title></head><body><h1>Nine pictures of 1024 x 1024</h1><p>"
        + " ".join(imgs) + "</p></body></html>")
    print("wrote %s/index.html and 9 pictures (%d pixels in all)" % (out, 9 * 1024 * 1024))


if __name__ == "__main__":
    main()
