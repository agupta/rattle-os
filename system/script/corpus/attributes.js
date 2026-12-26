"use strict";
// Property attributes (wave 49): defineProperty, descriptors, freeze/seal/preventExtensions,
// enumerability of class members, accessors seen by keys/entries/JSON/spread/+=/++.
function tryIt(label, f) {
  try {
    const r = f();
    console.log(label, "ok", r);
  } catch (e) {
    console.log(label, e instanceof TypeError ? "TypeError" : e.name);
  }
}
function show(d) {
  if (d === undefined) return "undefined";
  const parts = [];
  for (const k of Object.keys(d)) {
    const v = d[k];
    parts.push(k + "=" + (typeof v === "function" ? "fn" : String(v)));
  }
  return "{" + parts.join(",") + "}";
}

const o = {};
Object.defineProperty(o, "x", { value: 1 });
console.log(o.x, Object.keys(o).length, JSON.stringify(o), show(Object.getOwnPropertyDescriptor(o, "x")));
tryIt("write x", () => { o.x = 2; return o.x; });
tryIt("delete x", () => delete o.x);
tryIt("redefine x", () => Object.defineProperty(o, "x", { value: 3 }));
tryIt("same x", () => { Object.defineProperty(o, "x", { value: 1 }); return o.x; });
Object.defineProperty(o, "y", { value: 5, writable: true, enumerable: true, configurable: true });
console.log(Object.keys(o).join(), show(Object.getOwnPropertyDescriptor(o, "y")));
Object.defineProperty(o, "y", { enumerable: false });
console.log(Object.keys(o).join("|"), Object.getOwnPropertyNames(o).join());
o.y = 6;
console.log(o.y, JSON.stringify(o));

// Accessors through defineProperty.
let store = 10;
const a = {};
Object.defineProperty(a, "v", { get() { return store; }, set(n) { store = n * 2; }, enumerable: true, configurable: true });
console.log(a.v, show(Object.getOwnPropertyDescriptor(a, "v")));
a.v = 4;
console.log(a.v, store);
a.v += 1;
console.log(a.v);
a.v++;
console.log(a.v, store);
console.log(JSON.stringify(a), Object.entries(a).join(";"), Object.values(a).join());
const copy = { ...a };
console.log(show(Object.getOwnPropertyDescriptor(copy, "v")));
const assigned = Object.assign({}, a);
console.log(assigned.v);
const getterOnly = { get g() { return 7; } };
tryIt("set getter-only", () => { getterOnly.g = 1; });
console.log(Object.keys(getterOnly).join(), JSON.stringify(getterOnly));
let n = 0;
const counter = { get c() { return n; }, set c(x) { n = x; } };
counter.c++;
counter.c += 10;
console.log(n, counter.c);

// freeze, seal, preventExtensions.
const f = Object.freeze({ p: 1, q: { r: 2 } });
console.log(Object.isFrozen(f), Object.isSealed(f), Object.isExtensible(f));
tryIt("frozen write", () => { f.p = 2; });
tryIt("frozen add", () => { f.z = 1; });
tryIt("frozen delete", () => delete f.p);
f.q.r = 3;
console.log(f.p, f.q.r, JSON.stringify(f));
const s = Object.seal({ a: 1 });
s.a = 2;
tryIt("sealed add", () => { s.b = 1; });
tryIt("sealed delete", () => delete s.a);
console.log(s.a, Object.isSealed(s), Object.isFrozen(s), show(Object.getOwnPropertyDescriptor(s, "a")));
const pe = Object.preventExtensions({ k: 1 });
pe.k = 5;
delete pe.k;
tryIt("noext add", () => { pe.j = 1; });
console.log(Object.keys(pe).length, Object.isExtensible(pe), Object.isSealed(pe), Object.isFrozen(pe));
console.log(Object.isFrozen(Object.preventExtensions({})), Object.isFrozen(1), Object.isExtensible("s"));

// Arrays.
const fa = Object.freeze([1, 2, 3]);
tryIt("frozen push", () => fa.push(4));
tryIt("frozen pop", () => fa.pop());
tryIt("frozen index", () => { fa[0] = 9; });
tryIt("frozen length", () => { fa.length = 0; });
console.log(fa.join(), Object.isFrozen(fa), fa.map(x => x * 2).join());
const sa = Object.seal([1, 2]);
sa[0] = 5;
tryIt("sealed push", () => sa.push(3));
tryIt("sealed pop", () => sa.pop());
console.log(sa.join(), Object.isSealed(sa), Object.isFrozen(sa));
const na = Object.preventExtensions([1]);
na[0] = 2;
tryIt("noext push", () => na.push(1));
console.log(na.pop(), na.length, Object.isExtensible(na));
console.log(show(Object.getOwnPropertyDescriptor(fa, "1")), show(Object.getOwnPropertyDescriptor([7], "length")));

// Class members are not enumerable; instances' own fields are.
class P {
  constructor(x) { this.x = x; }
  m() { return this.x; }
  get g() { return this.x + 1; }
  static s() { return "s"; }
}
class Q extends P {
  n() { return 2; }
}
const q = new Q(3);
const seen = [];
for (const k in q) seen.push(k);
console.log(seen.join(), Object.keys(P.prototype).length, Object.getOwnPropertyNames(Q.prototype).join());
console.log(q.m(), q.g, P.s(), JSON.stringify(q), show(Object.getOwnPropertyDescriptor(P.prototype, "m")));
console.log(Object.keys(P).length, P.prototype.constructor === P, Q.prototype.constructor === Q);
const lit = { constructor: 1, z: 2 };
const seen2 = [];
for (const k in lit) seen2.push(k);
console.log(seen2.join());
function F() {}
console.log(Object.keys(F).length, show(Object.getOwnPropertyDescriptor(F, "prototype")));
F.extra = 1;
console.log(Object.keys(F).join());

// defineProperties, getOwnPropertyDescriptors, inherited read-only.
const dp = Object.defineProperties({}, { a: { value: 1, enumerable: true }, b: { get() { return 2; } } });
console.log(dp.a, dp.b, Object.keys(dp).join());
const ds = Object.getOwnPropertyDescriptors({ u: 1, get w() { return 0; } });
console.log(Object.keys(ds).join(), show(ds.u), show(ds.w));
const base = Object.defineProperty({}, "ro", { value: 1 });
const child = Object.create(base);
tryIt("inherited ro", () => { child.ro = 2; });
console.log(child.ro, Object.keys(child).length);
tryIt("bad descriptor", () => Object.defineProperty({}, "x", { get() {}, value: 1 }));
tryIt("non-object", () => Object.defineProperty(1, "x", {}));
const re = /a/g;
console.log(Object.keys(re).length, re.lastIndex, re.source);
const nonEnumRest = Object.defineProperty({ a: 1 }, "h", { value: 2 });
const { ...rest } = nonEnumRest;
console.log(Object.keys(rest).join(), JSON.stringify(Object.assign({}, nonEnumRest)));
