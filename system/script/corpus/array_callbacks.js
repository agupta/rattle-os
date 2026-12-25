"use strict";
// find, findIndex, some, every, reduce: order, early stop, this, mutation during the walk.
const xs = [3, 8, 1, 9, 4];
console.log(xs.find((x) => x > 5), xs.findIndex((x) => x > 5), xs.find((x) => x > 50), xs.findIndex((x) => x > 50));
console.log(xs.some((x) => x === 1), xs.some((x) => x < 0), xs.every((x) => x > 0), xs.every((x) => x > 3));
console.log([].some((x) => true), [].every((x) => false), [].find((x) => true), [].findIndex((x) => true));
const seen = [];
xs.some((x, i, a) => { seen.push(i + ":" + x + ":" + a.length); return x === 1; });
console.log(seen.join(" "));
const seen2 = [];
xs.every((x, i) => { seen2.push(i); return x !== 9; });
console.log(seen2.join());
console.log(xs.reduce((a, x) => a + x), xs.reduce((a, x) => a + x, 100), [5].reduce((a, x) => a * x));
console.log([].reduce((a, x) => a + x, "init"), ["a", "b", "c"].reduce((acc, s, i) => acc + s + i, ""));
console.log(xs.reduce((m, x) => (x > m ? x : m), -Infinity), [[1, 2], [3], []].reduce((a, b) => a.concat(b), []).join());
const idx = [];
[10, 20, 30].reduce((a, x, i, arr) => { idx.push(i + "/" + arr.length); return a; }, 0);
console.log(idx.join());
try { [].reduce((a, b) => a + b); } catch (e) { console.log(e.name); }
const ctx = { limit: 4 };
console.log(xs.find(function (x) { return x > this.limit; }, ctx), xs.filter(function (x) { return x < this.limit; }, ctx).join());
const grow = [1, 2, 3];
console.log(grow.find((x, i, a) => { if (i === 0) a.push(99); return x === 99; }), grow.length);
const shrink = [1, 2, 3, 4];
console.log(shrink.findIndex((x, i, a) => { if (i === 0) a.pop(); return x === undefined; }));
const words = ["apple", "bob", "kayak", "zed"];
console.log(words.find((w) => w[0] === w[w.length - 1] && w.length > 3), words.some((w) => w.includes("z")));
const total = [{ n: 1 }, { n: 2 }, { n: 3 }].reduce((s, o) => s + o.n, 0);
console.log(total, typeof xs.find, typeof xs.reduce);
