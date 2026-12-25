const [a, b = 5, ...rest] = [1, undefined, 3, 4];
console.log(a, b, rest.join("+"));
const {x, y: why = 2, z: {deep} = {deep: "d"}, ...others} = {x: 1, q: 7, r: 8};
console.log(x, why, deep, JSON.stringify(others));
let p = 1, q = 2;
[p, q] = [q, p];
console.log(p, q);
var o = {};
({u: o.first, v: o.second} = {u: "U", v: "V"});
console.log(o.first, o.second);
function f({name, age = 30}, [h, ...t]) { return name + age + h + t.length; }
console.log(f({name: "n"}, [9, 8, 7]));
const g = ({k}) => k * 2;
console.log(g({k: 21}));
for (const [k, v] of Object.entries({one: 1, two: 2})) console.log(k, v);
for (const k in {a: 1, b: 2}) console.log("key", k);
const {a: {b: [c1, c2]}} = {a: {b: [10, 20]}}; console.log(c1 + c2);
let m, nn; ({m, n: nn = "dflt"} = {m: "M"}); console.log(m, nn);
const swap = ([x, y]) => [y, x]; console.log(swap([1, 2]).join());
const users = [{name: "a", tags: ["x", "y"]}, {name: "b", tags: []}];
for (const {name, tags: [first = "none"]} of users) console.log(name, first);
function opts({width = 100, height = 50} = {}) { return width * height; }
console.log(opts(), opts({width: 2}));
const {length} = "hello"; console.log(length);
var [v1, v2] = "xy"; console.log(v1, v2);
const [[p1], {q1}] = [[1], {q1: 2}]; console.log(p1, q1);
