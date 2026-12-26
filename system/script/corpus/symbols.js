// Symbols (wave 43): new and unique, typeof "symbol", usable as keys, skipped by keys/JSON.
const a = Symbol("tag"), b = Symbol("tag"), c = Symbol();
console.log(typeof a, typeof c, a === b, a === a, typeof Symbol.iterator);
const o = { x: 1 };
o[a] = "A";
o[b] = "B";
console.log(o[a], o[b], o.x);
console.log(Object.keys(o).join(","), JSON.stringify(o), Object.entries(o).length, Object.values(o).join(","));
const ks = [];
for (const k in o) ks.push(k);
console.log(ks.join(","));
console.log(a in o, Symbol("other") in o);
const f = Symbol.for("app"), g = Symbol.for("app");
console.log(f === g, Symbol.keyFor(f), Symbol.keyFor(a));
const copy = Object.assign({}, o);
console.log(copy[a], copy.x);
const spread = { ...o };
console.log(spread[b]);
// A symbol-keyed iterator.
const it = { [Symbol.iterator]() { let i = 0; return { next: () => ({ done: i >= 3, value: i++ }) }; } };
console.log([...it].join(","));
const m = new Map([[a, 1]]);
console.log(m.get(a), m.has(b));
delete o[a];
console.log(o[a], o[b]);
