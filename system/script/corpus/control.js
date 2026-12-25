let out = [];
for (let i = 0; i < 10; i++) { if (i % 2) continue; if (i > 6) break; out.push(i); }
console.log(out.join(","));
let n = 0; while (true) { n++; if (n >= 5) break; } console.log(n);
let m = 10; do { m--; } while (m > 3); console.log(m);
let d = 0; do d++; while (false); console.log(d);
for (const x of [3, 1, 2]) { if (x == 1) continue; console.log(x); }
let s = ""; for (let i = 0, j = 10; i < j; i += 3, j -= 3) s += i + ":" + j + " "; console.log(s);
for (;;) { console.log("once"); break; }
if (0) console.log("no"); else if ("") console.log("no"); else console.log("else");
let k = 0; for (var a = 0; a < 3; a++) for (var b = 0; b < 3; b++) { if (b == 1) break; k++; } console.log(k, a, b);
const r = [1, 2, 3].length > 2 ? "big" : "small"; console.log(r);
