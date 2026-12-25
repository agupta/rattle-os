console.log([3, 1, 2].sort(() => 0).join(), [3, 1, 2].sort((a, b) => NaN).join());
try { [2, 1].sort((a, b) => { throw new Error("cmp"); }); } catch (e) { console.log(e.message); }
try { [2, 1].sort(5); } catch (e) { console.log(e.name); }
const x = [1, 2, 3]; console.log(x.splice().length, x.join(), x.splice(undefined, 1).join(), x.join());
console.log([1, 2, 3].splice(1, -5).length, [1, 2, 3].splice(-1, Infinity).join());
console.log("ab".padEnd(7, "xyz"), "".padStart(3, "-"), "abc".padStart(10, ""), "x".padStart(3.9, "ab"));
for (const n of [0, -0, 1/3, 2/3, 123.456, 1e-7, 1e300, 9007199254740994, -0.0625, 4294967296.5]) console.log(n.toString(2).slice(0, 80), n.toString(7), n.toString(36), n.toString(16));
console.log((NaN).toString(2), (-Infinity).toString(16), (255).toString(undefined), (255).toString("16"));
console.log(["10", "9", "1"].sort().join(), [true, false].sort().join(), [[2, 1], [1, 2]].sort().join("|"), [null, undefined, "m", "o"].sort().join());
console.log([5, 3].concat([1]).sort((a, b) => a - b).reverse().join());
console.log("abcabc".lastIndexOf("c", -5), "abcabc".lastIndexOf("abc", 100), "x".repeat(2.7), "ab".at(-3), "  \t x \n".trim().length);
const arr = [4, 2]; arr.sort().push(1); console.log(arr.join());
console.log([0, 1].flat().length, JSON.stringify([[], [[]]].flat()), [1, [2]].flatMap(v => v).join());
console.log(Math.PI, Math.E, Math.LN2, Math.LN10, Math.LOG2E, Math.LOG10E, Math.SQRT2, Math.SQRT1_2);
console.log(Number.MAX_SAFE_INTEGER, Number.MIN_SAFE_INTEGER, Number.EPSILON, Number.MAX_VALUE, Number.MIN_VALUE, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY);
console.log(Object.keys({b: 1, a: 2}).join(), Object.keys([7, 8]).join(), Object.keys("hi").join(), Object.keys(5).length);
