"use strict";
// Default and rest parameters, spread in calls, `new` and array literals.
function greet(name = "world", punct = "!") { return "hello " + name + punct; }
console.log(greet(), greet("you"), greet("you", "?"), greet(undefined, "."), greet(null));
function sum(...xs) { let t = 0; for (const x of xs) t += x; return t; }
console.log(sum(), sum(1), sum(1, 2, 3), sum(...[4, 5, 6]), sum(1, ...[2, 3], 4, ...[]));
function head(first, ...rest) { return first + ":" + rest.length + ":" + rest.join("|"); }
console.log(head(1), head(1, 2, 3), head());
const arr = [1, 2, 3];
const copy = [...arr, 4, ...arr];
console.log(copy.join(), copy.length, [...[]].length, Math.max(...arr), Math.min(...copy));
function Pt(x = 0, y = x * 2) { this.x = x; this.y = y; }
const p = new Pt(...[5]);
console.log(p.x, p.y, new Pt().y);
const counter = { n: 10, add(by = 1) { this.n += by; return this.n; } };
console.log(counter.add(), counter.add(5));
const arrow = (a, b = a + 1, ...more) => [a, b, more.length].join();
console.log(arrow(1), arrow(1, 5), arrow(1, 2, 3, 4));
let calls = 0;
function dflt(v = ++calls) { return v; }
console.log(dflt(), dflt(7), dflt(), calls);
function outer() { const f = (x = this.base) => x; return f(); }
console.log(outer.call({ base: "this in default" }));
try { sum(...5); } catch (e) { console.log(e.name); }
const nested = [[1, 2], [3]];
console.log([].concat(...nested).join());
