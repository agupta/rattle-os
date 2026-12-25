console.log(typeof later, later(2));
function later(x) { return x * 10; }
console.log(v);
var v = 5;
console.log(v);
try { console.log(t); } catch (e) { console.log(e.name); }
let t = 1;
const q = 1;
try { q = 2; } catch (e) { console.log(e.name); }
function f() { return g(); function g() { return "inner"; } }
console.log(f());
{ function blockFn() { return "block"; } console.log(blockFn()); }
console.log(typeof undeclared);
