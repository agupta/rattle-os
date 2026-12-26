"use strict";
// ToPrimitive (wave 49): valueOf, toString and Symbol.toPrimitive honoured by the operators,
// template literals, String()/Number() and property keys; Date arithmetic and text; symbols.
function tryIt(label, f) {
  try {
    console.log(label, "ok", f());
  } catch (e) {
    console.log(label, e instanceof TypeError ? "TypeError" : e.name);
  }
}
const money = { valueOf() { return 42; } };
const named = { toString() { return "named"; } };
const both = { valueOf() { return 7; }, toString() { return "seven"; } };
console.log(money + 1, money * 2, money - 2, money > 40, money < 40, money == 42, money === 42);
console.log("x" + money, `${money}`, String(money), Number(money), +money, -money);
console.log(named + "!", `${named}`, String(named), named + 1, Number(named));
console.log(both + 1, `${both}`, String(both), both + "", both * 1);
const prim = {
  [Symbol.toPrimitive](hint) { return hint === "number" ? 10 : hint === "string" ? "str" : "dflt"; },
};
console.log(+prim, `${prim}`, prim + "", prim * 2, String(prim), prim == "dflt", prim < 11);
const keyed = {};
const k = { toString() { return "kk"; } };
keyed[k] = 5;
console.log(Object.keys(keyed).join(), keyed.kk, keyed[k], keyed[{ toString: () => "kk" }]);
let calls = [];
const a = { valueOf() { calls.push("a"); return 1; } };
const b = { valueOf() { calls.push("b"); return 2; } };
console.log(a + b, a < b, calls.join(""));
class Temp {
  constructor(c) { this.c = c; }
  valueOf() { return this.c; }
  toString() { return this.c + "C"; }
}
const t1 = new Temp(20), t2 = new Temp(25);
console.log(t2 - t1, t1 < t2, `${t1}`, t1 + t2, String(t2), t1 + "");
let acc = new Temp(1);
acc += 5;
let inc = new Temp(9);
inc++;
const holder = { t: new Temp(3) };
holder.t--;
console.log(acc, inc, holder.t);
const bad = { valueOf() { return {}; }, toString() { return {}; } };
tryIt("no primitive", () => bad + 1);
tryIt("toPrimitive object", () => +{ [Symbol.toPrimitive]() { return {}; } });
tryIt("throwing valueOf", () => { try { return { valueOf() { throw new RangeError("v"); } } * 2; } catch (e) { return e.name; } });
console.log({} + "", [1, 2] + "", { a: 1 } == "[object Object]", null == { valueOf() { return null; } });

// Dates.
const d1 = new Date(Date.UTC(2020, 0, 2, 3, 4, 5));
const d2 = new Date(Date.UTC(2020, 0, 3, 3, 4, 5));
console.log(d2 - d1, d1 < d2, +d1, d1 * 1, typeof (d1 + 1), Number(d1));
console.log(String(d1));
console.log(`${d2}`);
console.log(d1.toUTCString(), "|", d1.toDateString(), "|", d1.toTimeString());
console.log(JSON.stringify({ when: d1, list: [d2] }), JSON.stringify(d1));
console.log(String(new Date(NaN)), JSON.stringify({ x: new Date(NaN) }));
console.log(JSON.stringify({ a: { toJSON(key) { return "key:" + key; } }, b: [{ toJSON(k) { return k; } }] }));
console.log(d1[Symbol.toPrimitive]("number"), d1[Symbol.toPrimitive]("default") === String(d1));

// Symbols.
const s1 = Symbol("tag"), s2 = Symbol(), s3 = Symbol.for("reg");
console.log(s1.description, s2.description, s3.description, Symbol.iterator.description);
console.log(String(s1), s1.toString(), String(s2), String(s3), Symbol.asyncIterator.toString());
tryIt("symbol concat", () => s1 + "");
tryIt("symbol template", () => `${s1}`);
tryIt("symbol number", () => +s1);
tryIt("symbol arith", () => s1 * 2);
tryIt("new Symbol", () => new Symbol());
console.log(typeof s1, s1 === s1, s1 == s1, Symbol("tag") === s1, Symbol.keyFor(s3));
const o = { [s1]: 1, plain: 2 };
console.log(o[s1], Object.keys(o).join());
