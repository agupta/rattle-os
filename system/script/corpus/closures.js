function counter() {
  let n = 0;
  return { inc: () => ++n, get: function () { return n; } };
}
const c = counter();
c.inc(); c.inc();
console.log(c.get());
const fs = [];
for (let i = 0; i < 3; i++) fs.push(() => i);
console.log(fs.map(f => f()).join());
const gs = [];
for (var j = 0; j < 3; j++) gs.push(() => j);
console.log(gs.map(f => f()).join());
function adder(a) { return function (b) { return a + b; }; }
console.log(adder(3)(4));
const compose = (f, g) => x => f(g(x));
console.log(compose(x => x + 1, x => x * 2)(5));
let shadow = 1;
{ let shadow = 2; console.log(shadow); }
console.log(shadow);
function outer() { var v = 1; if (true) { var v = 2; } return v; }
console.log(outer());
const fact = function f(n) { return n <= 1 ? 1 : n * f(n - 1); };
console.log(fact(10));
