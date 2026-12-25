const o = { b: 1, a: 2, "c d": 3 };
console.log(Object.keys(o).join(","), o["c d"], o.b);
o.e = 5; o.a = 20; console.log(JSON.stringify(o));
console.log("a" in o, "z" in o, o.z);
const nested = { x: { y: { z: "deep" } } };
console.log(nested.x.y.z, nested["x"]["y"].z);
const k = "dyn"; const p = {}; p[k] = 1; p[k + "2"] = 2; console.log(JSON.stringify(p));
const short = 1; const s2 = { short, m(x) { return x + this_free(); } };
function this_free() { return 1; }
console.log(s2.short, s2.m(2));
console.log(JSON.stringify({ a: [1, "two", null, true], b: { c: undefined, d: () => 1 } }));
console.log(JSON.stringify([undefined, function () {}, NaN]), JSON.stringify("q\"uote\n"));
console.log(JSON.stringify(undefined), JSON.stringify(null), JSON.stringify(7));
const counts = {}; for (const ch of "hello") counts[ch] = (counts[ch] || 0) + 1; console.log(JSON.stringify(counts));
console.log(String(o), o + "", typeof o);
const obj = new Object(); obj.v = 1; console.log(JSON.stringify(obj));
