import json, sys, random, subprocess, os
sys.path.insert(0, sys.argv[2])
import model
v = json.load(open(sys.argv[1]))
rng = random.Random(int(sys.argv[3]))
N = int(sys.argv[4])
cases = []
for _ in range(N):
    e = rng.choice(v)
    c = bytearray(bytes.fromhex(e['c']))
    k = rng.randrange(4)
    if k == 0 and len(c) > 1:
        c = c[:rng.randrange(len(c))]
    elif k == 1:
        for _ in range(rng.randrange(1, 4)):
            i = rng.randrange(len(c)); c[i] ^= 1 << rng.randrange(8)
    elif k == 2:
        i = rng.randrange(min(len(c), 40)); c[i] ^= 1 << rng.randrange(8)
    else:
        c = bytearray(rng.randrange(256) for _ in range(rng.randrange(1, 60)))
    cases.append(bytes(c))
tmp = sys.argv[5]
json.dump([c.hex() for c in cases], open(tmp + '/in.json', 'w'))
subprocess.run(['node', os.path.join(sys.argv[2], 'noded.js'), tmp + '/in.json', tmp + '/out.json'], check=True)
ref = json.load(open(tmp + '/out.json'))
ok = bad = acc = 0
for c, r in zip(cases, ref):
    m = model.decode(c, 1 << 26)
    mh = None if m is None else m.hex()
    if mh == r:
        ok += 1
        acc += r is not None
    else:
        bad += 1
        if bad < 10: print('DIFF', c.hex()[:120], 'node', None if r is None else len(r)//2, 'model', None if m is None else len(m))
print('ok', ok, 'accepted', acc, 'bad', bad)
