// Number to text in every place a number becomes text.
const xs = [0, -0, 1.5, -2.25, 1e21, 1e-7, 123456.789, 0.1 + 0.2, 1 / 3, NaN, Infinity, -Infinity, 5e-324];
console.log(xs.join(" "));
console.log(String(xs), `${xs[2]} and ${xs[4]}`, "" + xs[5], xs[3].toString(), (255).toString());
console.log(JSON.stringify(xs), JSON.stringify({ a: 0.5, b: -0, c: NaN, d: [1e21, 1e-7] }));
console.log(Object.keys({ 1.5: "a", 1e21: "b", 0.1: "c", 1e-7: "e" }).join());
const o = {}; o[1.5] = "x"; o[1 / 3] = "y"; o[1e21] = "w";
console.log(Object.keys(o).join("|"));
o[-0] = "z";
console.log(o["1.5"], o[0], o["1e+21"]);
const a = [10, 20, 30];
console.log(a[1.0], a[1.5], a[-0], a["1"], a[0.5 + 0.5], a.length / 2, "abc"[1.0], "abc"[0.5]);
console.log([1.5, 2.5].map(x => x * 2).join(), [0.1, 0.2].concat([0.30000000000000004]).join(), [3, 1.5, 2].indexOf(1.5));
console.log([NaN].includes(NaN), [NaN].indexOf(NaN), [-0].includes(0), [0].indexOf(-0));
console.log("abcdef".slice(1.5, 3.9), "abcdef".substring(-1.5, 2.5), "abcdef".charAt(2.9), "abcdef".indexOf("c", 1.5), "abc".slice(-Infinity, Infinity));
console.log(1e21 + "", 1e20 + "", 0.000001 + "", 1.0000000000000002 + "", 4.35 * 100 + "", 1.1 + 2.2 + "");
console.log(100 + "", 1e2 + "", 12e-1 + "", -1e-10 + "", 2e-7 * 5 + "", 0.1 * 3 + "", 9.007199254740993e15 + "");
