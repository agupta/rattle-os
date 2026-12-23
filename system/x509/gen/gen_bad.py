# Malformed variants of the generated leaf certificate, for the negative tests. Appends to vectors.rt.
import sys

def parse(b, i=0, end=None):
    end = len(b) if end is None else end
    out = []
    while i < end:
        tag = b[i]; l = b[i + 1]; j = i + 2
        if l & 0x80:
            k = l & 0x7f; l = int.from_bytes(b[j:j + k], "big"); j += k
        v = b[j:j + l]
        out.append([tag, parse(v) if tag & 0x20 else v])
        i = j + l
    return out

def enc_len(n):
    if n < 128: return bytes([n])
    s = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(s)]) + s

def enc(node):
    tag, v = node
    body = b"".join(enc(c) for c in v) if isinstance(v, list) else v
    return bytes([tag]) + enc_len(len(body)) + body

leaf = open("leaf.der", "rb").read()
assert enc(parse(leaf)[0]) == leaf
def fresh(): return parse(leaf)[0]
bad = {}
bad["TRAILING"] = leaf + b"\x00"
bad["TRUNCATED"] = leaf[:-1]
assert leaf[:2] == b"\x30\x82"
bad["LONG_LENGTH"] = b"\x30\x83\x00" + leaf[2:]
bad["INDEFINITE"] = b"\x30\x80" + leaf[4:] + b"\x00\x00"
c = fresh(); tbs = c[1][0]
alg = tbs[1][2]; oid = alg[1][0]; oid[1] = oid[1][:-1] + bytes([oid[1][-1] + 1])
bad["ALG_MISMATCH"] = enc(c)
c = fresh(); c[1][0][1] = c[1][0][1][1:]
bad["VERSION1"] = enc(c)
c = fresh(); c[1][0][1][0][1][0][1] = b"\x01"
bad["VERSION2"] = enc(c)
c = fresh(); c[1][0][1][1][1] = b"\xff\x01"
bad["NEGATIVE_SERIAL"] = enc(c)
c = fresh(); c[1][0][1][1][1] = b"\x00\x7f"
bad["NONMINIMAL_SERIAL"] = enc(c)
c = fresh(); c[1][0][1][1][1] = b"\x01" * 21
bad["LONG_SERIAL"] = enc(c)
c = fresh(); c[1][0][1][4][1][0][1] = b"2501010000Z"
bad["SHORT_TIME"] = enc(c)
c = fresh(); c[1][0][1][4][1][0][1] = b"250230000000Z"
bad["BAD_DATE"] = enc(c)
c = fresh(); c[1][0][1].insert(7, [0x81, b"\x00\x01"])
bad["UNIQUE_ID"] = enc(c)
# extensions: [3] { SEQUENCE { ext... } }; ext = SEQUENCE { OID, [BOOLEAN], OCTET STRING }
def exts(c): return c[1][0][1][7][1][0][1]
c = fresh(); e = exts(c); e.append(e[2])
bad["DUPLICATE_EXT"] = enc(c)
c = fresh(); e = exts(c); san = e[2]; san[1].insert(1, [0x01, b"\x00"])
bad["EXPLICIT_FALSE"] = enc(c)
c = fresh(); e = exts(c); bc = e[0]; bc[1][2][1] = enc([0x30, [[0x02, b"\x00"]]])
bad["PATHLEN_NO_CA"] = enc(c)
c = fresh(); e = exts(c); bc = e[0]; bc[1][1][1] = b"\x01"
bad["BOOLEAN_01"] = enc(c)
c = fresh(); c[1][0][1][7][1][0][1] = []
bad["EMPTY_EXTS"] = enc(c)
c = fresh(); e = exts(c); ku = e[1]; ku[1][2][1] = enc([0x03, b"\x05\xa0\x00"])
bad["KU_TRAILING"] = enc(c)
c = fresh(); e = exts(c); ku = e[1]; ku[1][2][1] = enc([0x03, b"\x04\xa0"])
bad["KU_UNUSED"] = enc(c)
c = fresh(); c[1][2][1] = b"\x01" + c[1][2][1][1:]
bad["SIG_UNUSED_BITS"] = enc(c)
c = fresh(); e = exts(c); san = e[2]; san[1][-1][1] = enc([0x30, [[0x82, b""]]])
bad["EMPTY_DNS"] = enc(c)
c = fresh(); e = exts(c); san = e[2]; san[1][-1][1] = enc([0x30, [[0x89, b"x"]]])
bad["BAD_GENERAL_NAME"] = enc(c)
c = fresh(); e = exts(c); san = e[2]; san[1][-1][1] = enc([0x30, []])
bad["EMPTY_SAN"] = enc(c)
# accepted variants
c = fresh(); e = exts(c); san = e[2]; san[1][-1][1] = enc([0x30, [[0x87, b"\x0a\x00\x00\x01"], [0x82, b"www.example.test"], [0x81, b"a@b"]]])
good_san = enc(c)
c = fresh(); e = exts(c); e.append([0x30, [[0x06, b"\x2b\x06\x01\x04\x01\x86\x8d\x1f\x02"], [0x04, b"\x05\x00"]]])
good_unknown = enc(c)
c = fresh(); e = exts(c); ku = e[1]; ku[1][2][1] = enc([0x03, b"\x07\x80\x80"])
good_decipher = enc(c)

def lit(bs): return 'b"' + "".join("\\x%02x" % x for x in bs) + '"'
out = ["", "/// Malformed variants of LEAF (see the test that uses them)."]
out.append("pub const BAD: [&[u8]; %d] = [" % len(bad))
for k, v in bad.items():
    out.append("    %s, // %s" % (lit(v), k))
out.append("];")
out.append("pub const GOOD_SAN: &[u8] = %s;" % lit(good_san))
out.append("pub const GOOD_UNKNOWN: &[u8] = %s;" % lit(good_unknown))
out.append("pub const GOOD_DECIPHER: &[u8] = %s;" % lit(good_decipher))
open(sys.argv[1], "a").write("\n".join(out) + "\n")
print(list(bad))
