let x = "global";
function show() { return x; }
function test() { let x = "local"; return show(); }
console.log(test());
const fns = {};
for (const name of ["a", "b"]) fns[name] = () => name;
console.log(fns.a(), fns.b());
let counter = 0;
const inc = () => { counter += 1; return counter; };
inc(); inc(); console.log(counter);
function params(a, b) { return a + "," + b; }
console.log(params(1), params(1, 2, 3));
function mutate(arr) { arr.push(1); arr = []; arr.push(2); return arr.length; }
const arr = []; console.log(mutate(arr), arr.length);
var g1 = 1; { var g1 = 2; } console.log(g1);
try { { let inner = 1; } console.log(inner); } catch (e) { console.log(e.name); }
