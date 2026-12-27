// Grammar corners (wave 71).
// for-in over a comma expression.
var o = { a: 1, b: 2 }, i = {}, r, n = 0;
for (r in i.t = 1, o) n++;
console.log("for-in comma", n, i.t);
for (var k2 in (0, o)) n++;
console.log(n);
// The comma operator in many places.
var a = (1, 2, 3);
for (var x = 0, y = 10; x < y; x++, y--) {}
console.log(a, x, y, [1, 2].map(function (v) { return v, v * 2; }).join());
var f = function () { return 1, 2; };
console.log(f(), (f(), f)() + 1);
if ((n = 5, n > 4)) console.log("comma in if", n);
// ASI corners.
var p = 1
var q = p
++q
console.log(p, q)
function ret() {
  return
  42
}
console.log(ret())
var g = 4 / 2 / 1
console.log(g, (6) / 3, [8][0] / 4)
if (true) {} /fo+/.test("foo") && console.log("regex after a block")
var obj = {} / 2
console.log(obj)
var z = 0
z
++
z
console.log(z)
// Labelled continue, do-while without a semicolon.
outer: for (var i1 = 0; i1 < 3; i1++) { for (var j1 = 0; j1 < 3; j1++) { if (j1 == 1) continue outer; console.log(i1, j1); } }
var k = 0; do k++; while (k < 3) console.log("do", k)
// Keywords as property names, getters and setters.
var kw = { get default() { return 1; }, set new(v) { this.x = v; }, get class() { return 2; }, if: 3, delete: 4 };
kw.new = 5;
console.log(kw.default, kw.x, kw.class, kw.if, kw.delete);
// async as a name.
var async = 3; console.log(async + 1);
function async2(async) { return async; } console.log(async2(4));
// HTML-like comments.
<!-- this line is a comment
console.log("after html comment") <!-- and this
--> so is this
console.log("\u{41}\u{42}", "\u0043");
var \u0061b = 2; console.log(ab, a\u0062);
// Class fields, static fields, private names, static blocks.
class A {
  x = 1;
  y = this.x + 1;
  static s = 2;
  #p = 3;
  static #q = 4;
  arrow = () => this.x;
  getP() { return this.#p; }
  static getQ() { return A.#q; }
  static { A.z = A.s + 3; }
}
var inst = new A();
console.log(inst.x, inst.y, A.s, inst.getP(), A.getQ(), A.z, inst.arrow(), Object.keys(inst).join());
class B extends A {
  w = 9;
  constructor() { super(); this.v = this.w + this.x; }
}
var bi = new B();
console.log(bi.w, bi.v, bi.x, bi.getP());
class C extends A { c = this.y * 10; }
console.log(new C().c);
class D { e; f = 1 }
console.log(new D().e, new D().f, "e" in new D());
// Optional catch binding, logical assignment.
try { throw 1; } catch { console.log("caught"); }
var la = null; la ??= 5; var lb = 0; lb ||= 6; var lc = 1; lc &&= 7; var ld = 2; ld ??= 9;
console.log(la, lb, lc, ld);
var lo = { m: 0 }; lo.m ||= 4; lo["n"] ??= 8; console.log(lo.m, lo.n);
// new with a member expression as the constructor.
class K71 { constructor() { this.k = 7; } }
var ns = { F: function (x) { this.x = x; }, inner: { K: K71 } };
console.log(new ns.F(3).x, new ns.inner.K().k, new ns["F"](4).x, new (ns.inner.K)().k, new ns.F(5).x + 1);
var made = new ns.inner.K;
console.log(made.k, typeof new Date().getTime());
