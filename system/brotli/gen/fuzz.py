"""Fuzzes brotli_demo (the crate's decoder on Linux) against node's decoder and the model.

usage: python3 -I gen/fuzz.py DEMO SEED COUNT SCRATCH_DIR
Cases: valid streams of enc.py (all the format's parts), those streams mutated (bit flips,
truncation, inserted or deleted bytes), streams of the reference encoder mutated, and random
bytes. For each: the demo must exit 0 or 1 (no crash), agree with node (same bytes, or both
refuse), and agree with the model. Prints the counts."""
import json, os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import enc, model

demo, seed, n, tmp = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
r = random.Random(seed)
ref_streams = []
for e in json.load(open(os.path.join(tmp, 'vec.json'))):
    ref_streams.append(bytes.fromhex(e['c']))


def mutate(c):
    c = bytearray(c)
    k = r.randrange(5)
    if k == 0 and len(c) > 1:
        c = c[:r.randrange(len(c))]
    elif k == 1 and c:
        for _ in range(r.randrange(1, 4)):
            i = r.randrange(len(c)); c[i] ^= 1 << r.randrange(8)
    elif k == 2 and c:
        i = r.randrange(min(len(c), 48)); c[i] ^= 1 << r.randrange(8)
    elif k == 3:
        i = r.randrange(len(c) + 1); c[i:i] = bytes([r.randrange(256)])
    elif c:
        i = r.randrange(len(c)); del c[i]
    return bytes(c)


cases = []
for i in range(n):
    kind = i % 4
    if kind == 0:
        c, d = enc.stream(seed * 1000003 + i)
        cases.append(('valid', c, d))
    elif kind == 1:
        c, d = enc.stream(seed * 1000003 + i)
        cases.append(('mutated', mutate(c), None))
    elif kind == 2:
        cases.append(('mutated-ref', mutate(r.choice(ref_streams)), None))
    else:
        cases.append(('random', bytes(r.randrange(256) for _ in range(r.randrange(0, 80))), None))
json.dump([c.hex() for _, c, _ in cases], open(os.path.join(tmp, 'fz_in.json'), 'w'))
subprocess.run(['node', os.path.join(HERE, 'noded.js'), os.path.join(tmp, 'fz_in.json'), os.path.join(tmp, 'fz_out.json')], check=True)
ref = json.load(open(os.path.join(tmp, 'fz_out.json')))
stats = {}
bad = 0
for (kind, c, d), rn in zip(cases, ref):
    p = subprocess.run([demo], input=c, capture_output=True)
    s = stats.setdefault(kind, {'cases': 0, 'accepted': 0, 'refused': 0, 'out_bytes': 0})
    s['cases'] += 1
    nodeout = None if rn is None else bytes.fromhex(rn)
    m = model.decode(c, 64 << 20)
    ok = p.returncode in (0, 1)
    got = p.stdout if p.returncode == 0 else None
    ok = ok and got == nodeout and got == m and (d is None or got == d)
    if p.returncode == 0:
        s['accepted'] += 1
        s['out_bytes'] += len(p.stdout)
    else:
        s['refused'] += 1
    if not ok:
        bad += 1
        if bad < 10:
            print('MISMATCH', kind, c.hex()[:100], 'status', p.returncode, 'demo', None if got is None else len(got),
                  'node', None if nodeout is None else len(nodeout), 'model', None if m is None else len(m))
print(json.dumps(stats))
print('cases', n, 'mismatches or crashes', bad)
