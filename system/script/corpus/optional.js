"use strict";
// Optional chaining and nullish coalescing.
const o = { a: { b: { c: 3 } }, list: [10, 20], f() { return this.a.b.c; }, n: null };
let u;
console.log(o?.a?.b?.c, o.a?.b.c, o.x?.b.c, u?.a.b.c, o.n?.length, o.list?.[1], u?.[0]);
console.log(o?.f(), o.g?.name, typeof u?.x, o.a?.["b"]?.c);
let calls = 0;
function k() { calls++; return "b"; }
console.log(u?.[k()], calls, o.a?.[k()].c, calls);
console.log(u?.a ?? "fallback", o.n ?? 0, (o.list?.length ?? -1) + 1);
const users = [{ name: "a", addr: { city: "x" } }, { name: "b" }, null];
console.log(users.map((p) => p?.addr?.city ?? "unknown").join());
console.log("s"?.length, (5)?.toFixed(1), [1, 2]?.length);
try { o.x?.y.z; console.log("short circuit"); } catch (e) { console.log("no"); }
try { (o.x?.y).z; } catch (e) { console.log(e.name); }
const cond = true ? .5 : 1;
console.log(cond);
