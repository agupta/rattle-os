// Match results are arrays (wave 71); Array.prototype on array-likes; ES2023 array methods.
var m = "a1b22c333".match(/\d+/g);
console.log(Array.isArray(m), m.length, m.pop(), m.join("|"), m.map(function (x) { return x.length; }).join());
var e = /(\d)(\w)/.exec("xx1a2b");
console.log(Array.isArray(e), e.index, e.input, e.length, e[0], e[1], e[2], e.slice(1).join(","), e.groups);
var n = "2024-05-06".match(/(?<y>\d+)-(?<m>\d+)-(?<d>\d+)/);
console.log(n.groups.y, n.groups.m, n.groups.d, n.index, n.length, Array.isArray(n));
console.log("index" in n, "groups" in n, "nope" in n, JSON.stringify(n));
var s = "a,b,,c".split(",");
console.log(Array.isArray(s), s.length, s.reverse().join(""), s.indexOf(""));
var all = [..."a1b2".matchAll(/[a-z](\d)/g)];
console.log(all.length, all[0][1], all[1].index, all.map(function (x) { return x[0]; }).join(), Array.isArray(all[0]));
console.log("x".match(/y/), /y/.exec("x"));
console.log("aaa".match(/a/).concat(["z"]).join());
var mm = "abc".match(/b/); mm.push("q"); console.log(mm.length, mm.indexOf("q"), mm.includes("b"), mm.index);
var first = "k=v".match(/(\w)=(\w)/).slice(1); console.log(first.join(":"));
var [whole, key, val] = "k=v".match(/(\w)=(\w)/); console.log(whole, key, val);
// Named properties on arrays.
var arr = [1, 2]; arr.foo = "bar"; arr.length = 3;
console.log(arr.foo, arr.length, "foo" in arr, arr.join("-"));
// Array.prototype methods on array-likes.
var like = { length: 3, 0: "a", 1: "b", 2: "c" };
console.log(Array.prototype.map.call(like, function (x) { return x + x; }).join());
console.log(Array.prototype.slice.call(like, 1).join(), Array.prototype.join.call(like, "+"));
console.log(Array.prototype.indexOf.call(like, "b"), Array.prototype.includes.call(like, "c"));
console.log(Array.prototype.filter.call("hello", function (ch) { return ch !== "l"; }).join(""));
console.log(Array.prototype.map.call("abc", function (ch) { return ch.toUpperCase(); }).join(""));
console.log([].slice.call({ length: 2, 0: 1, 1: 2 }).length, Array.from({ length: 2, 0: "x" }).join());
var stack = { length: 0 };
Array.prototype.push.call(stack, 10, 20);
console.log(stack.length, stack[0], stack[1]);
console.log(Array.prototype.pop.call(stack), stack.length, stack[1]);
var rev = { length: 3, 0: 1, 1: 2, 2: 3 };
console.log(Array.prototype.reverse.call(rev) === rev, rev[0], rev[2]);
console.log(Array.prototype.reduce.call({ length: 3, 0: 1, 1: 2, 2: 3 }, function (a, b) { return a + b; }));
function args() { return Array.prototype.join.call(arguments, "/"); }
console.log(args(1, 2, 3));
// ES2023 methods added in wave 71.
console.log([1, 2, 3, 4, 5].copyWithin(0, 3).join(), [1, 2, 3, 4, 5].copyWithin(1, 0, 2).join(), [1, 2, 3].copyWithin(-1, 0).join());
console.log([1, 2, 3].reduceRight(function (a, b) { return a + "" + b; }), [[1], [2]].reduceRight(function (a, b) { return a.concat(b); }, []).join());
var orig = [1, 2, 3, 4];
console.log(orig.toSpliced(1, 2, "x").join(), orig.join(), orig.toSpliced(-1).join());
console.log([1, "a", null].toLocaleString());
try { [].reduceRight(function () {}); } catch (err) { console.log(err.name); }
// Other methods, checked as a set.
var a = [5, 1, 4];
console.log(a.at(-1), a.with(0, 9).join(), a.toSorted().join(), a.toReversed().join(), a.join(), a.findLast(function (x) { return x > 1; }), a.findLastIndex(function (x) { return x > 9; }));
console.log([1, [2, [3, [4]]]].flat(2).length, [1, 2].flatMap(function (x) { return [x, x * 2]; }).join(), [1, 2, 3].fill(0, 1).join(), [3, 1, 2].sort().join());
console.log([1, 2].lastIndexOf(2), [1, 2, 3].splice(1, 1).join(), Array.of(7, 8).join());
