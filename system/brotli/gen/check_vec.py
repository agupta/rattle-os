import json, sys, time
sys.path.insert(0, sys.argv[2])
import model
v = json.load(open(sys.argv[1]))
bad = 0
t = time.time()
for i, e in enumerate(v):
    c = bytes.fromhex(e['c']); d = bytes.fromhex(e['d'])
    r = model.decode(c, 1 << 30)
    if r != d:
        bad += 1
        print('MISMATCH', i, e['q'], e['lgwin'], len(d), None if r is None else len(r))
print('done', len(v), 'bad', bad, time.time() - t)
