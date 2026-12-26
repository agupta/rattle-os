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
  F nz color alpha cx cy cw ch   fill the path (solid colour 0xAARRGGBB, global alpha, clip rect)
"""
import struct
import vector as V


def run(text):
    pm = V.Pixmap(1, 1)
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
        elif op == 'F':
            es = V.fill_edges(p.pts)
            color, alpha = a(2) % 2 ** 32, a(3) % 2 ** 32
            V.fill(pm, es, a(1) != 0, (a(4), a(5), a(6), a(7)), [],
                   lambda i, j, c, d: V.shade_solid(color, alpha, c, d))
    return pm


def read_raw(path):
    b = open(path, 'rb').read()
    w, h = struct.unpack('<II', b[:8])
    px = list(struct.unpack('<%dI' % (w * h), b[8:8 + 4 * w * h]))
    return w, h, px
