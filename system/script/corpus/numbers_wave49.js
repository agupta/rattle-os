"use strict";
// Wave 49: number formatting and parsing, newer array methods, Object.fromEntries, Array.of,
// globalThis, static blocks, tagged templates and String.raw, numeric separators, labelled
// blocks, catch without a binding.
const t = (name, f) => {
  try { console.log(name, f()); } catch (e) { console.log(name, "throws", e instanceof RangeError ? "RangeError" : e instanceof TypeError ? "TypeError" : String(e)); }
};

const xs = [0, -0, 1, -1, 1.005, 123.456, 0.000123, 123456, 1e21, 1.5e-7, 5e-324, 1.7976931348623157e308, 2.5, 0.5, 9.995, 1 / 3, NaN, Infinity, -Infinity];
for (const x of xs) {
  console.log(String(x), x.toExponential(), x.toExponential(0), x.toExponential(2), x.toExponential(20));
  console.log(" p", x.toPrecision(), x.toPrecision(1), x.toPrecision(3), x.toPrecision(7), x.toPrecision(21));
  console.log(" f", x.toFixed(0), x.toFixed(2), x.toLocaleString === undefined);
}
console.log((25).toPrecision(1), (35).toPrecision(1), (0.00001).toPrecision(1), (0.000001).toPrecision(2), (1e-7).toPrecision(1));
console.log((123.456).toPrecision(2), (99.99).toPrecision(3), (99.99).toPrecision(2), (1e100).toPrecision(5), (-1234.5678).toExponential(3));
t("toPrecision(0)", () => (1).toPrecision(0));
t("toPrecision(101)", () => (1).toPrecision(101));
t("toExponential(-1)", () => (1).toExponential(-1));
t("NaN.toPrecision(0)", () => NaN.toPrecision(0));
t("toExponential('2')", () => (1234).toExponential("2"));

const ps = ["3.14abc", "  -1e3x", "Infinityx", "-Infinity", "abc", ".5", "5.", ".", "1e", "1e+", "0x10", "  \n\t 42  ", "+.5e-2z", "", "1_000"];
console.log(ps.map((s) => parseFloat(s)).join(" "));
console.log(Number.parseFloat === parseFloat, Number.parseInt === parseInt, parseFloat(12.5), parseFloat({ toString() { return "7.25!"; } }));
console.log(["12", " 12 ", "0x1F", "0b101", "0o17", "", "1e3", "12px", "-Infinity", " \n", "1_000", "0x", "-0x10", ".", "5."].map(Number).join(" "));
console.log(1_000_000, 0xff_ff, 0b1010_1010, 0o7_7, 1_0.0_1, 1e1_0, .5_5);

const a = [3, 1, 4, 1, 5, 9, 2, 6];
console.log(a.findLast((x) => x % 2 === 0), a.findLastIndex((x) => x > 4), a.findLast((x) => x > 100), a.findLastIndex((x) => x > 100));
console.log(a.findLast(function (x, i, arr) { return arr === a && i === 2 && this.k; }, { k: true }));
console.log(a.toSorted().join(), a.toSorted((p, q) => q - p).join(), a.join());
console.log(a.toReversed().join(), a.join());
console.log(a.with(0, 7).join(), a.with(-1, 0).join(), a.join());
t("with(8)", () => a.with(8, 1));
t("with(-9)", () => a.with(-9, 1));
t("toSorted(1)", () => a.toSorted(1));
t("findLast(1)", () => a.findLast(1));
console.log(["b", "a", undefined, "c"].toSorted().join("|"), [].toReversed().length);

console.log(JSON.stringify(Object.fromEntries([["a", 1], ["b", [2]], [true, "c"]])));
console.log(JSON.stringify(Object.fromEntries(new Map([["x", 1], ["y", 2]]))));
console.log(JSON.stringify(Object.fromEntries(Object.entries({ p: 1, q: 2 }).map(([k, v]) => [k, v * 10]))));
t("fromEntries([1])", () => Object.fromEntries([1]));
console.log(Array.of(1, 2, 3).join(), Array.of(7).length, Array.of().length, Array.isArray(Array.of("a")));

console.log(typeof globalThis, globalThis.Math === Math, globalThis.JSON === JSON, typeof globalThis.parseInt, globalThis.undefined);

class Counter {
  static {
    this.made = 0;
    Counter.label = "counter";
  }
  static make() { Counter.made++; return new Counter(); }
}
t("static", () => (Counter.make(), Counter.make(), Counter.made + " " + Counter.label));

const tag = (strings, ...values) => strings.join("|") + ":" + values.join(",") + ":" + strings.length;
console.log(tag`a${1}b${2}c`, tag`plain`, tag`${"x"}`);
console.log(String.raw`a\nb${1 + 1}\t${"z"}\u0041`, String.raw`\\`.length, String.raw({ raw: ["x", "y", "z"] }, 1, 2, 3));
function html(s, ...v) { let out = s[0]; for (let i = 0; i < v.length; i++) out += "[" + v[i] + "]" + s[i + 1]; return out; }
console.log(html`<p>${"hi"}</p>${42}`);

let r = "";
blk: {
  r += "a";
  if (r) break blk;
  r += "b";
}
console.log(r);
try { throw new Error("x"); } catch { console.log("caught without binding"); }
