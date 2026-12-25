for (var i in [5, 6]) console.log("idx", i, typeof i);
function P() { this.own = 1; }
P.prototype.inh = 2;
var keys = []; for (var kk in new P()) keys.push(kk); console.log(keys.join(","));
outer: for (let i = 0; i < 3; i++) {
  for (let j = 0; j < 3; j++) {
    if (j === 1) continue outer;
    if (i === 2) break outer;
    console.log("ij", i, j);
  }
}
blk: { console.log("in"); if (true) break blk; console.log("never"); }
lab: for (const v of [1, 2, 3]) { try { if (v === 2) continue lab; console.log("v", v); } catch (e) { console.log("caught?"); } finally { console.log("fin", v); } }
const obj = {m() { return this.val; }, val: 42, f: null};
console.log(obj.m?.(), obj.nope?.(), obj.f?.(1), (function () { return 7; })?.());
const fn = undefined;
console.log(fn?.(), obj?.m());
let n = null; n ??= 4; let t = 1; t ||= 9; let w = 1; w &&= 3; let bits = 6; bits &= 3; bits |= 8; bits ^= 1; bits <<= 2; bits >>= 1;
console.log(n, t, w, bits);
const del = {a: 1, b: 2}; delete del.a; console.log(JSON.stringify(del), "a" in del, void 0);
const sp = {...{a: 1, b: 2}, b: 3, ...null, c: 4};
console.log(JSON.stringify(sp));
const [, second] = [1, 2]; console.log(second);
const arr2 = [, 1]; console.log(arr2.length);
const counts = {}; for (const ch of "banana") counts[ch] = (counts[ch] || 0) + 1;
for (const k in counts) console.log(k, counts[k]);
search: for (const row of [[1, 2], [3, 4]]) { for (const cell of row) { if (cell === 3) { console.log("found", cell); break search; } } }
let calls = 0; const cfg = {opts: {get: () => ++calls}};
console.log(cfg.opts?.get?.(), cfg.missing?.get?.(), calls);
let s = ""; s ||= "default"; console.log(s);
const del2 = [1, 2, 3]; delete del2[1]; console.log(del2.length, del2[1]);
const merged = {...{x: 1}, ...{y: 2}}; console.log(Object.keys(merged).join());
