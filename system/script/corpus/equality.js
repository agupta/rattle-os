console.log(1 == "1", 1 === "1", 0 == "", null == undefined, null === undefined);
console.log(null == 0, undefined == 0, NaN == NaN, NaN === NaN, NaN != NaN);
console.log(true == 1, false == "0", "" == 0, [1] == 1, [] == "", [1, 2] == "1,2");
const a = {}; const b = a; console.log(a == b, a === b, {} == {}, a != {});
console.log("abc" === "abc", "a" + "bc" === "abc", 2 !== 2, "2" != 2);
console.log(1 < 2, 2 <= 2, 3 > 4, "a" >= "a", null < 1, undefined < 1, NaN <= NaN);
console.log(!0, !1, !"", !"x", !null, !{}, ![], !!NaN);
console.log(0 || "default", 1 && "and", null ?? "nullish", 0 ?? "zero", "" || 0 || null);
let calls = 0; function t() { calls++; return true; }
false && t(); true || t(); null ?? t(); console.log(calls);
console.log((1, 2, 3), typeof null, typeof undefined, typeof NaN, typeof [], typeof Math.max);
