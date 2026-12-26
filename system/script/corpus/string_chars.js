// A string's characters by code point (wave 43): spread, for … of, Array.from, generators.
const s = "héllo 😀!";
console.log([...s].length, [...s].join("|"));
const out = [];
for (const c of s) out.push(c);
console.log(out.length, out[1], out[6]);
console.log(Array.from("a😀b").join(","), [..."日本語"].reverse().join(""));
function* chars(t) { yield* t; }
console.log([...chars("x😀y")].join("-"));
console.log(new Set("aabbc😀😀").size, Math.max(...[..."123"].map(Number)));
async function f() { const r = []; for (const c of "é😀z") { await null; r.push(c); } return r.join("."); }
f().then((v) => console.log(v));
