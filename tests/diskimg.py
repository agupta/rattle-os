"""Checks build/disk.img from the host after tests/disk.c ran (argv[1]: 1 or 2)."""
import sys
img = open("build/disk.img", "rb").read()
pat = lambda o: (o * 131 + (o >> 9) * 7 + 0x5A) & 0xFF
want = [(1000, 3000), (4095, 70000), (511, 2), (131071, 1), (200001, 131075)]
want += [(1048576 + i * 262144 + 3, 150000) for i in range(2)]
assert len(img) == 2097152 + 1536, len(img)
for off, n in want:
    for o in range(off, off + n):
        assert img[o] == pat(o), ("pattern", o)
assert img[500000:501000] == bytes(1000)
assert img[400000:400008] == b"cursorab"
assert img[-4:] == b"ENDS"
assert img[1599997:1600007] == b"BOOT1-MARK"
if sys.argv[1] == "2":
    assert img[1699995:1700005] == b"BOOT2-MARK"
print("disk image ok after boot", sys.argv[1])
