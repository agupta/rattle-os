// Several scripts of one page (wave 43): GlobalDeclarationInstantiation across scripts.
function f() { return 1; }
var v = "v1";
let l = "l1";
const c = "c1";
class K { m() { return "K1"; } }
console.log(f(), v, l, c, new K().m());
//@script
// A later function declaration replaces the global; a later var keeps its value.
function f() { return 2; }
var v;
console.log(f(), v);
//@script
// Each of these is a SyntaxError and the script runs not at all.
console.log("not printed");
let l = 2;
//@script
var l;
console.log("not printed");
//@script
function c() {}
//@script
let v = 1;
//@script
class K {}
//@script
const f = 0;
//@script
let undefined = 1;
//@script
let NaN;
//@script
// A script that fails declares nothing: g stays undeclared.
let g = 1; let l = 3;
//@script
console.log(l, c, f(), new K().m());
let g = "g2";
console.log(g);
//@script
// Within one script: duplicates are errors too.
let d1 = 1; let d1 = 2;
//@script
var d2; let d2;
//@script
console.log(typeof d1, typeof d2);
// Built-ins may be declared again, by any kind of declaration (they are not script declarations).
let Map = "my Map";
function Promise() { return "my Promise"; }
var Symbol = "my Symbol";
console.log(Map, Promise(), Symbol);
//@script
console.log(Map, Promise(), Symbol);
class Set { has() { return "mine"; } }
console.log(new Set().has());
//@script
// Inside a function: the last declaration of a name wins, over parameters and vars too.
function g1() { function h() { return 1; } function h() { return 2; } return h(); }
function g2(p) { function p() { return "fn"; } return typeof p; }
function g3() { var q = 1; function q() {} return typeof q; }
function g4() { var q; function q() {} return typeof q; }
console.log(g1(), g2(1), g3(), g4());
// Closures of an earlier script see the later declaration.
var seen = function () { return f(); };
//@script
function f() { return 3; }
console.log(seen(), f());
var v = "v3";
console.log(v);
