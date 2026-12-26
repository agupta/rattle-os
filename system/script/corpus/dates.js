// Date (wave 43): time values, UTC fields, ISO text, Date.UTC and Date.parse of ISO forms.
const d = new Date(0);
console.log(d.getTime(), d.toISOString(), d.getUTCDay());
const t = Date.UTC(2020, 1, 29, 13, 45, 30, 123);
const e = new Date(t);
console.log(t, e.toISOString(), e.getUTCFullYear(), e.getUTCMonth(), e.getUTCDate(), e.getUTCHours(),
  e.getUTCMinutes(), e.getUTCSeconds(), e.getUTCMilliseconds(), e.getUTCDay());
console.log(Date.UTC(2021, 12, 1), Date.UTC(2021, -1, 1), Date.UTC(99, 0), Date.UTC(1969, 11, 31, 23, 59, 59, 999));
console.log(new Date(-1).toISOString(), new Date(-62198755200000).toISOString(), new Date(253402300800000).toISOString());
console.log(Date.parse("2020-01-02T03:04:05Z"), Date.parse("2020-01-02"), Date.parse("2020-01"), Date.parse("2020"));
console.log(Date.parse("2020-01-02T03:04:05.5+02:00"), Date.parse("2020-01-02T03:04:05.123456Z"), Date.parse("+010000-01-01T00:00:00Z"));
console.log(Date.parse("nonsense"), Date.parse("2020-13-01"), Date.parse("2020-01-02T25:00Z"));
console.log(new Date("2000-02-29T12:00:00Z").getUTCDay(), new Date(8.64e15).getTime(), new Date(8.64e15 + 1).getTime());
const bad = new Date(NaN);
console.log(bad.getTime(), bad.getUTCFullYear(), bad.toJSON());
try { bad.toISOString(); } catch (x) { console.log(x.name); }
console.log(new Date(d).getTime(), new Date(2020, 0, 15).getUTCDate(), typeof Date.now(), d instanceof Date);
const c = new Date(1000);
c.setTime(5000);
console.log(c.getTime(), c.toJSON());
// structuredClone: deep copies, shared and cyclic references kept.
const src = { a: [1, { b: 2 }], when: new Date(86400000), m: new Map([["k", { v: 1 }]]), s: new Set([1, 2]) };
src.self = src;
src.twice = [src.a, src.a];
const cl = structuredClone(src);
console.log(cl !== src, cl.a !== src.a, cl.a[1].b, cl.self === cl, cl.twice[0] === cl.twice[1], cl.twice[0] === cl.a);
console.log(cl.when.toISOString(), cl.when !== src.when, cl.m.get("k").v, cl.m.get("k") !== src.m.get("k"), cl.s.has(2));
try { structuredClone({ f() {} }); } catch (x) { console.log(x.name); }
console.log(structuredClone(5), structuredClone("s"), structuredClone(null), JSON.stringify(structuredClone([[1], { x: [2] }])));
