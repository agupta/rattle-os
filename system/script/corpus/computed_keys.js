"use strict";
// Computed and shorthand keys in object literals.
const k = "dyn";
let i = 0;
const o = { [k]: 1, [k + "2"]: 2, [1 + 2]: "three", [`t${i}`]: i, k, [k + "m"]() { return this[k] + 10; } };
console.log(o.dyn, o.dyn2, o[3], o.t0, o.k, o.dynm(), Object.keys(o).length);
const order = [];
const p = { [(order.push("k1"), "a")]: (order.push("v1"), 1), [(order.push("k2"), "b")]: (order.push("v2"), 2) };
console.log(order.join(), p.a, p.b);
const dup = { x: 1, ["x"]: 2 };
console.log(dup.x, Object.keys(dup).length);
const names = ["a", "b", "c"];
const built = names.map((n, j) => ({ [n]: j }));
console.log(built.map((e) => Object.keys(e)[0] + "=" + e[Object.keys(e)[0]]).join());
console.log(JSON.stringify({ [null]: 1, [true]: 2, [undefined]: 3 }));
