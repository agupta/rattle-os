var u; console.log(u, typeof u, u === undefined, void_like());
function void_like() { }
console.log(typeof void_like());
const f = function () {}; console.log(typeof f, typeof (() => 1), typeof parseInt, typeof JSON);
console.log(typeof new Error("x"), typeof new RangeError("y"));
console.log([1, [2, [3, [4]]]].toString(), (5).toString(), true.toString());
