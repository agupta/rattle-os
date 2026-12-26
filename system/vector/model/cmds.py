"""The demo's command language (`vector_demo run CMDS OUT`), run through the Python model.

One command per line: a letter, then decimal numbers (all biased as the specs say).
  C w h                      new w × h pixmap (transparent black); path emptied, matrix identity
  M a b c d e f              set the matrix
  P                          empty the path
  m x y | l x y              moveTo, lineTo
  q cx cy x y                quadraticCurveTo
  c bx by cx cy x y          bezierCurveTo
  z                          closePath
  r x y w h                  rect (w, h biased by Z)
  o x y w h r                roundRect with one radius (r unbiased)
  a cx cy r a0 a1 ccw        arc (angles 16.16 radians biased by K)
  e cx cy rx ry rot a0 a1 ccw  ellipse
  S kind color alpha op x0 y0 x1 y1 r0 r1 rx ry smooth   set the shade's fields (Shade in src/lib.rt)
  N a b c d e f              set the shade's matrix (device to paint space)
  X | T off color            clear the stops | add a stop
  I iw ih seed               the pattern image: iw × ih (cut to 255 each for the pixels) from `noise`
  F nz cx cy cw ch           fill the path with the shade, inside the clip rect
"""
import struct
import vector as V


def noise(n, seed):
    out = []
    v = seed % 2147483648
    for _ in range(min(n, 65536)):
        v = (v * 1103515245 + 12345) % 2147483648
        a = v // 65536 % 256
        out.append(a * 16777216 + (v % (a + 1)) * 65536 + (v // 7 % (a + 1)) * 256 + v // 131 % (a + 1))
    return out


def run(text):
    pm = V.Pixmap(1, 1)
    sh = V.Shade(color=0xff000000)
    m = V.IDENTITY
    p = V.Path()
    for line in text.split('\n'):
        if not line:
            continue
        op = line[0]
        w = [int(t) for t in line[1:].split()]
        a = lambda i: w[i - 1] if i - 1 < len(w) else 0
        if op == 'C':
            pm = V.Pixmap(a(1), a(2))
        elif op == 'M':
            m = tuple(w[:6])
        elif op == 'P':
            p = V.Path()
        elif op == 'm':
            p.move_to(m, a(1), a(2))
        elif op == 'l':
            p.line_to(m, a(1), a(2))
        elif op == 'q':
            p.quad_to(m, a(1), a(2), a(3), a(4))
        elif op == 'c':
            p.cubic_to(m, a(1), a(2), a(3), a(4), a(5), a(6))
        elif op == 'z':
            p.close()
        elif op == 'r':
            p.rect(m, a(1), a(2), a(3), a(4))
        elif op == 'o':
            p.round_rect(m, a(1), a(2), a(3), a(4), a(5))
        elif op == 'a':
            p.arc(m, a(1), a(2), a(3), a(4), a(5), a(6) != 0)
        elif op == 'e':
            p.ellipse(m, a(1), a(2), a(3), a(4), a(5), a(6), a(7), a(8) != 0)
        elif op == 'S':
            sh.kind, sh.color, sh.alpha, sh.op = [a(k) % 2 ** 32 for k in (1, 2, 3, 4)]
            sh.x0, sh.y0, sh.x1, sh.y1, sh.r0, sh.r1 = [a(k) for k in range(5, 11)]
            sh.rx, sh.ry, sh.smooth = a(11) != 0, a(12) != 0, a(13) != 0
        elif op == 'N':
            sh.inv = tuple(w[:6])
        elif op == 'X':
            sh.stops = []
        elif op == 'T':
            sh.stops.append((a(1), a(2) % 2 ** 32))
        elif op == 'I':
            sh.iw, sh.ih = a(1) % 65536, a(2) % 65536
            sh.img = noise(a(1) % 256 * (a(2) % 256), a(3))
        elif op == 'F':
            es = V.fill_edges(p.pts)
            V.fill(pm, es, a(1) != 0, (a(2), a(3), a(4), a(5)), [], lambda i, j, c, d: V.shade(sh, i, j, c, d))
    return pm


def read_raw(path):
    b = open(path, 'rb').read()
    w, h = struct.unpack('<II', b[:8])
    px = list(struct.unpack('<%dI' % (w * h), b[8:8 + 4 * w * h]))
    return w, h, px
