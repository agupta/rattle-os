"use strict";
// `this` in method calls, plain calls and arrows; methods as values; call, apply, bind.
const counter = {
  n: 0,
  inc() { this.n++; return this; },
  get() { return this.n; },
  later() { return () => this.n * 10; },
};
counter.inc().inc();
console.log(counter.get(), counter.later()());
const g = counter.get;
try { g(); } catch (e) { console.log("plain call:", e.name); }
function who() { return typeof this; }
console.log(who(), who.call(5), who.call("s"), who.call({}), who.call(undefined));
function add(a, b) { return this.base + a + b; }
const o = { base: 100 };
console.log(add.call(o, 1, 2), add.apply(o, [3, 4]), add.apply({ base: 1 }));
const b = add.bind(o, 10);
console.log(b(5), b.call({ base: 0 }, 6), typeof b);
const b2 = b.bind(null, 1);
console.log(b2());
const trim = "  x  ".trim;
console.log(typeof trim, trim.call("  hi  ") + "|");
console.log([1, 2, 3].map.call([4, 5], x => x * 2).join());
console.log(["a", "b"].map((s) => s.toUpperCase()).join(""));
const up = String.prototype === undefined ? null : 1;
console.log(Math.max.apply(null, [3, 9, 2]), Math.min.call(null, 4, 1));
const methods = ["toUpperCase", "toLowerCase"];
for (const m of methods) console.log("MiXeD"[m]());
const obj = { f: function () { return this === obj; } };
console.log(obj.f(), obj["f"](), (0, obj.f) === obj.f);
const arr = [10, 20, 30];
const self = { mul: 3 };
console.log(arr.map(function (x) { return x * this.mul; }, self).join());
let seen = [];
arr.forEach(function (x, i, a) { seen.push(a === arr && i); });
console.log(seen.join());
console.log([3, 1, 2].filter(function (x) { return x > this.min; }, { min: 1 }).join());
console.log((5).toString(), true.toString(), [1, [2, 3]].toString(), (1.5).toFixed(2));
const ts = Object.keys;
console.log(ts({ a: 1, b: 2 }).join());
function outer() { const inner = () => this.v; return inner(); }
console.log(outer.call({ v: "arrow sees outer this" }));
try { (1).foo(); } catch (e) { console.log(e.name); }
try { add.apply(o, 5); } catch (e) { console.log(e.name); }
try { ({}).bind; console.log(typeof ({}).bind); } catch (e) { console.log(e.name); }
console.log(typeof [].push, typeof "".slice, typeof add.call, typeof console.log.bind);
