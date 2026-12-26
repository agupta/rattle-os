"""Reference for specs/Xml.antt, function for function (the XML subset parser).

parse_xml(bytes) -> None or a list of nodes (name, attrs [(name, value)], depth, text), as the
spec's `parse_xml`.
"""

MAXDEPTH = 128
MAXNODES = 65536
CPCAP = 1114112


def is_ws(b): return b in (32, 9, 10, 13)
def is_digit(b): return 48 <= b <= 57
def is_alpha(b): return 97 <= b <= 122 or 65 <= b <= 90
def is_hex(b): return is_digit(b) or 97 <= b <= 102 or 65 <= b <= 70


def hexval(b):
    if is_digit(b): return b - 48
    if 97 <= b <= 102: return b - 87
    if 65 <= b <= 70: return b - 55
    return 0


def name_start(b): return is_alpha(b) or b == 95 or b == 58 or b >= 128
def name_char(b): return name_start(b) or is_digit(b) or b == 45 or b == 46
def starts(p, l): return l[:len(p)] == p
def all_ws(t): return all(is_ws(b) for b in t)


class Xp:
    def __init__(s):
        s.mode = 0; s.nodes = []; s.stack = []; s.rooted = False; s.name = []; s.attrs = []
        s.aname = []; s.aval = []; s.quote = 0; s.text = []; s.buf = []; s.dash = 0; s.ent = []
        s.ev = 0; s.ret = 0; s.sub = False; s.cr = False; s.err = False


def flush_text(s):
    if len(s.text) == 0: return
    if len(s.stack) == 0:
        if all_ws(s.text): s.text = []
        else: s.err = True
        return
    if len(s.nodes) < MAXNODES:
        s.nodes.append(([], [], len(s.stack), s.text)); s.text = []
    else:
        s.err = True


def open_el(s, empty):
    if len(s.stack) == 0 and s.rooted: s.err = True; return
    if len(s.stack) < MAXDEPTH and len(s.nodes) < MAXNODES:
        s.mode = 0
        s.nodes.append((s.name, s.attrs, len(s.stack), []))
        if not empty: s.stack.append(s.name)
        s.rooted = True; s.name = []; s.attrs = []
    else:
        s.err = True


def close_el(s):
    if not s.stack: s.err = True; return
    if s.stack[-1] == s.name:
        s.mode = 0; s.stack.pop(); s.name = []
    else:
        s.err = True


def push_attr(s):
    if any(a[0] == s.aname for a in s.attrs): s.err = True; return
    s.mode = 10; s.attrs.append((s.aname, s.aval)); s.aname = []; s.aval = []


def utf8(c):
    if c < 128: return [c]
    if c < 2048: return [192 + c // 64, 128 + c % 64]
    if c < 65536: return [224 + c // 4096, 128 + c // 64 % 64, 128 + c % 64]
    return [240 + c // 262144, 128 + c // 4096 % 64, 128 + c // 64 % 64, 128 + c % 64]


def is_char(c):
    return c in (9, 10, 13) or 32 <= c <= 55295 or 57344 <= c <= 65533 or 65536 <= c <= 1114111


NAMED = {b'lt': 60, b'gt': 62, b'amp': 38, b'quot': 34, b'apos': 39}


def named(n): return NAMED.get(bytes(n), 0)


def put_ref(s, bs):
    if s.ret == 9: s.mode = 9; s.aval = s.aval + bs
    else: s.mode = 0; s.text = s.text + bs


def put_cp(s):
    if is_char(s.ev): put_ref(s, utf8(s.ev))
    else: s.err = True


def start_ref(s, r):
    s.mode = 17; s.ret = r; s.ent = []; s.ev = 0


W_COMMENT = list(b'--'); W_CDATA = list(b'[CDATA['); W_DOCTYPE = list(b'DOCTYPE')


def step_mode(s, b):
    m = s.mode
    if m == 0:
        if b == 60: flush_text(s); s.mode = 1
        elif b == 38: start_ref(s, 0)
        else: s.text = s.text + [b]
    elif m == 1:
        if b == 47: s.mode = 3; s.name = []
        elif b == 33: s.mode = 12; s.buf = []
        elif b == 63: s.mode = 16; s.dash = 0
        elif name_start(b): s.mode = 2; s.name = [b]; s.attrs = []
        else: s.err = True
    elif m == 2:
        if name_char(b): s.name = s.name + [b]
        elif is_ws(b): s.mode = 5
        elif b == 62: open_el(s, False)
        elif b == 47: s.mode = 11
        else: s.err = True
    elif m == 3:
        ok = name_start(b) if len(s.name) == 0 else name_char(b)
        if ok: s.name = s.name + [b]
        elif b == 62: close_el(s)
        elif is_ws(b) and len(s.name) > 0: s.mode = 4
        else: s.err = True
    elif m == 4:
        if is_ws(b): pass
        elif b == 62: close_el(s)
        else: s.err = True
    elif m == 5:
        if is_ws(b): pass
        elif b == 62: open_el(s, False)
        elif b == 47: s.mode = 11
        elif name_start(b): s.mode = 6; s.aname = [b]; s.aval = []
        else: s.err = True
    elif m == 6:
        if name_char(b): s.aname = s.aname + [b]
        elif is_ws(b): s.mode = 7
        elif b == 61: s.mode = 8
        else: s.err = True
    elif m == 7:
        if is_ws(b): pass
        elif b == 61: s.mode = 8
        else: s.err = True
    elif m == 8:
        if is_ws(b): pass
        elif b in (34, 39): s.mode = 9; s.quote = b; s.aval = []
        else: s.err = True
    elif m == 9:
        if b == s.quote: push_attr(s)
        elif b == 38: start_ref(s, 9)
        elif b == 60: s.err = True
        elif is_ws(b): s.aval = s.aval + [32]
        else: s.aval = s.aval + [b]
    elif m == 10:
        if is_ws(b): s.mode = 5
        elif b == 62: open_el(s, False)
        elif b == 47: s.mode = 11
        else: s.err = True
    elif m == 11:
        if b == 62: open_el(s, True)
        else: s.err = True
    elif m == 12:
        w = s.buf + [b]; s.buf = []
        if w == W_COMMENT: s.mode = 13; s.dash = 0
        elif w == W_CDATA: s.mode = 14; s.dash = 0
        elif w == W_DOCTYPE: s.mode = 15; s.sub = False
        elif starts(w, W_COMMENT) or starts(w, W_CDATA) or starts(w, W_DOCTYPE): s.buf = w
        else: s.err = True
    elif m == 13:
        if b == 45: s.dash = min(s.dash + 1, 2)
        elif b == 62 and s.dash == 2: s.mode = 0; s.dash = 0
        else: s.dash = 0
    elif m == 14:
        if b == 93:
            if s.dash == 2: s.text = s.text + [93]
            else: s.dash = min(s.dash + 1, 2)
        elif b == 62 and s.dash == 2: s.mode = 0; s.dash = 0
        else: s.text = s.text + [93] * s.dash + [b]; s.dash = 0
    elif m == 15:
        if b == 91: s.sub = True
        elif b == 93: s.sub = False
        elif b == 62 and not s.sub: s.mode = 0
    elif m == 16:
        if b == 63: s.dash = 1
        elif b == 62 and s.dash == 1: s.mode = 0; s.dash = 0
        else: s.dash = 0
    elif m == 17:
        if b == 35: s.mode = 19
        elif name_start(b): s.mode = 18; s.ent = [b]
        else: s.err = True
    elif m == 18:
        if b == 59:
            v = named(s.ent)
            if v == 0: s.err = True
            else: put_ref(s, [v])
        elif name_char(b) and len(s.ent) < 8: s.ent = s.ent + [b]
        else: s.err = True
    elif m == 19:
        if b == 120: s.mode = 21
        elif is_digit(b): s.mode = 20; s.ev = b - 48
        else: s.err = True
    elif m == 20:
        if is_digit(b): s.ev = min(s.ev * 10 + (b - 48), CPCAP)
        elif b == 59: put_cp(s)
        else: s.err = True
    elif m == 21:
        if is_hex(b): s.mode = 22; s.ev = hexval(b)
        else: s.err = True
    elif m == 22:
        if is_hex(b): s.ev = min(s.ev * 16 + hexval(b), CPCAP)
        elif b == 59: put_cp(s)
        else: s.err = True
    else:
        s.err = True


def step1(s, b):
    if s.err: return
    step_mode(s, b)


def step(s, b):
    if b == 13: step1(s, 10); s.cr = True
    elif b == 10 and s.cr: s.cr = False
    else: step1(s, b); s.cr = False


def parse_xml(data):
    s = Xp()
    for b in data:
        step(s, b)
    if not s.err and s.mode == 0 and not s.stack and s.rooted and all_ws(s.text):
        return s.nodes
    return None


def dump(nodes):
    """The canonical text form the demo's `xml` command prints."""
    if nodes is None:
        return b'none\n'
    out = []
    for (n, attrs, d, t) in nodes:
        if n:
            line = b'E %d %s' % (d, bytes(n))
            for (an, av) in attrs:
                line += b' %s=%s' % (bytes(an), bytes(av).hex().encode())
            out.append(line)
        else:
            out.append(b'T %d %s' % (d, bytes(t).hex().encode()))
    return b'\n'.join(out) + b'\n'
