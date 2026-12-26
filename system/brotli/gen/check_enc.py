"""Checks the random streams of enc.py: node's decoder and the model must both give the output
the writer intended. usage: python3 -I gen/check_enc.py FIRST_SEED COUNT SCRATCH_DIR"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import enc, model

first, n, tmp = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
cases = [enc.stream(s) for s in range(first, first + n)]
json.dump([c.hex() for c, _ in cases], open(os.path.join(tmp, 'enc_in.json'), 'w'))
subprocess.run(['node', os.path.join(HERE, 'noded.js'), os.path.join(tmp, 'enc_in.json'), os.path.join(tmp, 'enc_out.json')], check=True)
ref = json.load(open(os.path.join(tmp, 'enc_out.json')))
bad_node = bad_model = 0
for k, ((c, d), r) in enumerate(zip(cases, ref)):
    if r != d.hex():
        bad_node += 1
        if bad_node < 5: print('node differs, seed', first + k, None if r is None else len(r) // 2, len(d))
    m = model.decode(c, 1 << 26)
    if m != d:
        bad_model += 1
        if bad_model < 5: print('model differs, seed', first + k, None if m is None else len(m), len(d))
print('streams', n, 'bytes', sum(len(c) for c, _ in cases), 'out', sum(len(d) for _, d in cases),
      'node differs', bad_node, 'model differs', bad_model)
