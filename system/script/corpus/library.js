const a = [5, 1, 4, 2, 3];
console.log(a.sort().join(), a.sort((x, y) => y - x).join());
const people = [{n: "a", age: 30}, {n: "b", age: 25}, {n: "c", age: 30}, {n: "d", age: 25}];
console.log(people.sort((p, q) => p.age - q.age).map(p => p.n).join(""));
console.log([10, 9, 1, 100, undefined, 25].sort().join());
console.log(["b", "a", "C", "é", "A"].sort().join());
const r = [1, 2, 3]; console.log(r.reverse() === r, r.join());
const s = [1, 2, 3, 4, 5];
console.log(s.splice(1, 2).join(), s.join());
console.log(s.splice(1, 0, "x", "y").length, s.join());
console.log(s.splice(-2).join(), s.join());
console.log(s.splice(10, 1, "z").join(), s.join());
const q = [1, 2, 3]; console.log(q.shift(), q.join(), q.unshift(7, 8), q.join(), [].shift());
console.log([1, 2, 3, 4].fill(0, 1, 3).join(), [1, 2, 3].fill("a").join(), [1, 2, 3].fill(9, -1).join());
console.log(JSON.stringify([1, [2, [3, [4]]]].flat()), JSON.stringify([1, [2, [3, [4]]]].flat(Infinity)), JSON.stringify([[1], [2]].flat(0)));
console.log(JSON.stringify([1, 2, 3].flatMap(x => [x, x * 2])), JSON.stringify(["a b", "c"].flatMap(w => w.split(" "))));
console.log([1, 2, 1, 2].lastIndexOf(2), [1, 2, 1, 2].lastIndexOf(2, 2), [1, 2].lastIndexOf(3), [1, 2, 1].lastIndexOf(1, -2), [1].lastIndexOf(1, -5));
console.log([1, 2, 3].at(0), [1, 2, 3].at(-1), [1, 2, 3].at(5), [1, 2, 3].at(-4));
for (const [i, v] of ["x", "y"].entries()) console.log(i, v);
console.log([...["x", "y"].keys()].join(), [...["x", "y"].values()].join());
console.log("ab".repeat(3), "x".repeat(0) === "", "abc".padStart(6, "12"), "abc".padEnd(5), "abc".padStart(2), "5".padStart(3, "0"));
console.log("a-b-a".lastIndexOf("a"), "a-b-a".lastIndexOf("a", 3), "abc".lastIndexOf("z"), "abc".lastIndexOf(""), "abc".lastIndexOf("", 1));
console.log("[" + "  hi  ".trimStart() + "]", "[" + "  hi  ".trimEnd() + "]", "[" + "  ".trimStart() + "]");
console.log("abc".at(-1), "abc".at(0), "abc".at(9), "A".codePointAt(0), "abc".codePointAt(9));
console.log("a".localeCompare("b"), "b".localeCompare("a"), "a".localeCompare("a"));
console.log((255).toString(16), (255).toString(2), (-255).toString(36), (0.5).toString(2), (3.75).toString(16), (0.1).toString(3), (1e21).toString(36), (10).toString(10));
try { "a".repeat(-1); } catch (e) { console.log(e.name); }
try { (1).toString(1); } catch (e) { console.log(e.name); }
console.log(JSON.parse('{"a":[1,2,{"b":null}],"c":"\\u0041\\n","d":-1.5e2,"e":true}').c, JSON.stringify(JSON.parse(' [1, "x", {"k": [false]}] ')));
try { JSON.parse("{bad}"); } catch (e) { console.log(e.name); }
console.log(Object.entries({a: 1, b: [2]}).map(([k, v]) => k + "=" + v).join("&"), Object.values({x: 1, y: 2}).join());
console.log(JSON.stringify(Object.assign({}, {a: 1}, {b: 2}, null)), Object.freeze({z: 1}).z);
console.log(Array.from("héllo").length, Array.from([1, 2, 3], x => x * 2).join(), Array.from({length: 3}).length, Array.isArray([]), Array.isArray("a"));
const words = ["banana", "Apple", "cherry"]; words.sort((a, b) => a.toLowerCase() < b.toLowerCase() ? -1 : 1); console.log(words.join());
const big = []; for (let i = 0; i < 1000; i++) big.push((i * 7919) % 1000); big.sort((a, b) => a - b); console.log(big[0], big[999], big.every((v, i) => i === 0 || big[i - 1] <= v));
