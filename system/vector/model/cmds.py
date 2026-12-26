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


# ---------------------------------------------------------------- `vector_demo canvas CMDS OUT`
#   C w h | s | r (save, restore) | t x y | z sx sy | R a | T a b c d e f | X a b c d e f | I
#   f color | k color | L x0 y0 x1 y1 | G x y r0 r1 | o off color | P iw ih seed rx ry
#   A alpha | O op | Q smooth
#   b | m x y | l x y | q cx cy x y | c bx by cx cy x y | a x y r a0 a1 ccw
#   e x y rx ry rot a0 a1 ccw | x x y w h | u x y w h r | h
#   F nz | K nz (clip) | B x y w h (fill_rect) | E x y w h (clear_rect)
#   D iw ih seed dx dy dw dh (draw_image) | U iw ih seed dx dy (put_image_data)
#   g x y w h dx dy (get_image_data, then put it back at dx, dy)
#   W width | N cap | J join | Y miter | V off d1 d2 ... (dashes) | S (stroke) | Z x y w h (stroke_rect)
#   p px (font size) | j align | y x y b1 b2 ... (fillText of the bytes) | w x y b1 b2 ... (strokeText)
#   (text needs the FONT argument: `vector_demo canvas CMDS OUT FONT`)
# Numbers may be negative (1/256 px; 16.16 for scales, angles and matrix entries a..d).

import canvas as CV

BIAS = 2 ** 62


def sval(t):
    neg = t.startswith('-')
    v = int(t.lstrip('-') or 0)
    u = BIAS - min(v, BIAS) if neg else BIAS + min(v, BIAS - 1)
    return min(u, 2 * BIAS - 1) - BIAS


def noise_image(iw, ih, seed):
    w, h = min(iw, 64), min(ih, 64)
    pm = V.Pixmap(w, h)
    px = noise(w * h, seed)
    for k in range(min(len(pm.px), len(px))):
        pm.px[k] = px[k]
    return pm


def image_bytes(img):
    out = []
    for v in img.px:
        a = v // 16777216 % 256
        out += [CV.unpm(v // 65536 % 256, a), CV.unpm(v // 256 % 256, a), CV.unpm(v % 256, a), a]
    return out


def run_canvas(text, face=None):
    cv = CV.Canvas(1, 1)
    for line in text.split('\n'):
        if not line:
            continue
        op = line[0]
        w = [sval(t) for t in line[1:].split()]
        sa = lambda i: w[i - 1] if i - 1 < len(w) else 0
        ua = lambda i: max(sa(i), 0)
        if op == 'C': cv = CV.Canvas(ua(1), ua(2))
        elif op == 's': cv.save()
        elif op == 'r': cv.restore()
        elif op == 't': cv.translate(sa(1), sa(2))
        elif op == 'z': cv.scale(sa(1), sa(2))
        elif op == 'R': cv.rotate(sa(1))
        elif op == 'T': cv.transform(*[sa(k) for k in range(1, 7)])
        elif op == 'X': cv.set_transform(*[sa(k) for k in range(1, 7)])
        elif op == 'I': cv.reset_transform()
        elif op == 'f': cv.st.fill = CV.Style(0, ua(1) % 2 ** 32)
        elif op == 'k': cv.st.stroke = CV.Style(0, ua(1) % 2 ** 32)
        elif op == 'L': cv.st.fill = CV.linear(sa(1), sa(2), sa(3), sa(4))
        elif op == 'G': cv.st.fill = CV.radial(sa(1), sa(2), ua(3), ua(4))
        elif op == 'o': cv.st.fill.add_stop(ua(1), ua(2) % 2 ** 32)
        elif op == 'P': cv.st.fill = CV.pattern(noise_image(ua(1), ua(2), ua(3)), ua(4) != 0, ua(5) != 0)
        elif op == 'A': cv.set_alpha(ua(1) % 2 ** 32)
        elif op == 'O': cv.st.op = ua(1) % 2 ** 32
        elif op == 'Q': cv.st.smooth = ua(1) != 0
        elif op == 'b': cv.begin_path()
        elif op == 'm': cv.move_to(sa(1), sa(2))
        elif op == 'l': cv.line_to(sa(1), sa(2))
        elif op == 'q': cv.quadratic_curve_to(sa(1), sa(2), sa(3), sa(4))
        elif op == 'c': cv.bezier_curve_to(*[sa(k) for k in range(1, 7)])
        elif op == 'a': cv.arc(sa(1), sa(2), ua(3), sa(4), sa(5), ua(6) != 0)
        elif op == 'e': cv.ellipse(sa(1), sa(2), ua(3), ua(4), sa(5), sa(6), sa(7), ua(8) != 0)
        elif op == 'x': cv.rect(sa(1), sa(2), sa(3), sa(4))
        elif op == 'u': cv.round_rect(sa(1), sa(2), sa(3), sa(4), ua(5))
        elif op == 'h': cv.close_path()
        elif op == 'F': cv.fill(ua(1) != 0)
        elif op == 'K': cv.clip(ua(1) != 0)
        elif op == 'B': cv.fill_rect(sa(1), sa(2), sa(3), sa(4))
        elif op == 'E': cv.clear_rect(sa(1), sa(2), sa(3), sa(4))
        elif op == 'D': cv.draw_image(noise_image(ua(1), ua(2), ua(3)), sa(4), sa(5), sa(6), sa(7))
        elif op == 'U':
            img = noise_image(ua(1), ua(2), ua(3))
            cv.put_image_data(image_bytes(img), sa(4), sa(5), img.w, img.h)
        elif op == 'W': cv.st.width = min(ua(1), 1 << 24)
        elif op == 'N': cv.st.cap = ua(1) % 2 ** 32
        elif op == 'J': cv.st.join = ua(1) % 2 ** 32
        elif op == 'Y': cv.st.miter = min(ua(1), 1 << 24)
        elif op == 'V': cv.set_dash([max(v, 0) for v in w[1:]], ua(1))
        elif op == 'S': cv.stroke()
        elif op == 'Z': cv.stroke_rect(sa(1), sa(2), sa(3), sa(4))
        elif op == 'p': cv.st.font_px = min(ua(1) % 2 ** 32, 2048)
        elif op == 'j': cv.st.align = ua(1) % 2 ** 32
        elif op in 'yw' and face is not None:
            data = bytes(max(v, 0) % 256 for v in w[2:])
            (cv.fill_text if op == 'y' else cv.stroke_text)(face, data, sa(1), sa(2))
        elif op == 'g':
            ww, hh = min(ua(3), 64), min(ua(4), 64)
            cv.put_image_data(cv.get_image_data(sa(1), sa(2), ww, hh), sa(5), sa(6), ww, hh)
    return cv
