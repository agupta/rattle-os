const out = [];
const log = (...a) => out.push(a.join(" "));
function* count(n) { for (let i = 0; i < n; i++) yield i; return "done"; }
const it = count(3);
log(JSON.stringify(it.next()), JSON.stringify(it.next()), JSON.stringify(it.next()), JSON.stringify(it.next()), JSON.stringify(it.next()));
for (const x of count(4)) log("of", x);
log([...count(5)].join(","));
function* echo() { let x = yield "first"; while (true) { x = yield "got " + x; if (x === "stop") return "stopped"; } }
const e = echo();
log(e.next("ignored").value, e.next("a").value, e.next("b").value, JSON.stringify(e.next("stop")));
function* tf() { try { yield 1; yield 2; } catch (err) { log("gen caught", err); yield 3; } finally { log("gen finally"); } }
const t = tf();
log(t.next().value, t.throw("boom").value, JSON.stringify(t.next()));
const t2 = tf();
t2.next();
log(JSON.stringify(t2.return(42)), JSON.stringify(t2.next()));
function* inner() { const r = yield "i1"; log("inner got", r); yield "i2"; return "inner ret"; }
function* outer() { yield "o1"; const v = yield* inner(); log("delegate", v); yield* [10, 20]; yield* "ab"; }
const o = outer();
const vals = [];
let r = o.next();
while (!r.done) { vals.push(r.value); r = o.next("sent"); }
log(vals.join(","));
const iterable = { [Symbol.iterator]() { let i = 0; return { next: () => ({ value: i * i, done: i++ >= 4 }) }; } };
log([...iterable].join(","));
for (const v of iterable) log("sq", v);
class Range { constructor(a, b) { this.a = a; this.b = b; } } Range.prototype[Symbol.iterator] = function* () { for (let i = this.a; i < this.b; i++) yield i; };
log([...new Range(3, 7)].join(" "));
const objgen = { *g() { yield* [1, 2]; } };
log([...objgen.g()].join("+"));
function* fib() { let [a, b] = [0, 1]; while (true) { yield a; [a, b] = [b, a + b]; } }
const fs = [];
for (const f of fib()) { if (f > 100) break; fs.push(f); }
log(fs.join(" "));
log(typeof it.next, it[Symbol.iterator]() === it);
try { const g = count(1); g.next(); g.throw(new Error("x")); } catch (err) { log("rethrown", err.message); }
function* noyield() { log("body runs on first next"); }
const ny = noyield();
log("created");
ny.next();
console.log(out.join("\n"));
const m = new Map([[1, "a"], ["1", "b"]]);
m.set(NaN, "nan").set(0, "zero").set(1, "A");
const mo = [];
for (const [k, v] of m) mo.push(typeof k + ":" + String(k) + "=" + v);
console.log(mo.join(" "), m.size, m.get(NaN), m.get(-0), m.has("1"), m.delete("1"), m.has("1"), m.size);
console.log([...m.keys()].join(","), [...m.values()].join(","), JSON.stringify([...m.entries()]));
const s = new Set([3, 1, 3, 2, 1]);
s.add(4).add(1);
console.log([...s].join(" "), s.size, s.has(2), s.delete(2), [...s].join(" "));
const seen = [];
s.forEach((v, k, set) => seen.push(v + "/" + k + "/" + (set === s)));
m.forEach((v, k) => seen.push(k + "->" + v));
console.log(seen.join(" "));
const wm = new WeakMap();
const key = {};
wm.set(key, 42);
console.log(wm.get(key), wm.has({}), wm.has(key));
try { wm.set(1, 2); } catch (e) { console.log(e.name); }
console.log(new Set("hello").size, Array.isArray([...new Set([1, 2])]));
