import sys, json, subprocess
sys.dont_write_bytecode = True
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model
r = model.Rng(12345)
xs = [model.operand(r) for _ in range(20000)]
xs += [0x3FE0000000000000, 0xBFE0000000000000, 0x3FDFFFFFFFFFFFFF, 0xBFF8000000000000, 0xC004000000000000]
js = r'''
const xs = JSON.parse(require('fs').readFileSync(0,'utf8'));
const b = new BigUint64Array(1), f = new Float64Array(b.buffer);
const out = [];
for (const s of xs) { b[0] = BigInt(s); const x = f[0];
  const g = v => { f[0] = v; return (Number.isNaN(v) ? 0x7FF8000000000000n : b[0]).toString(); };
  out.push([g(Math.round(x)), g(Math.floor(x)), g(Math.ceil(x)), g(Math.trunc(x)), (x|0).toString(), (x>>>0).toString()]); }
console.log(JSON.stringify(out));
'''
res = json.loads(subprocess.run(['/usr/bin/node', '-e', js], input=json.dumps([str(x) for x in xs]), capture_output=True, text=True).stdout)
bad = 0
for x, row in zip(xs, res):
    want = [model.round_js(x), model.floor(x), model.ceil(x), model.trunc(x), model.to_int32(x), model.to_uint32(x)]
    got = [int(v) for v in row]
    if want != got:
        bad += 1
        if bad < 5: print(hex(x), want, got)
print('checked', len(xs), 'bad', bad)
