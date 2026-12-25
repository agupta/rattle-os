"use strict";
// `new` with closures, F.prototype, instanceof, function properties.
function Point(x, y) {
  this.x = x;
  this.y = y;
}
Point.prototype.norm1 = function () { return Math.abs(this.x) + Math.abs(this.y); };
Point.prototype.toString = function () { return "(" + this.x + ", " + this.y + ")"; };
const p = new Point(3, -4);
console.log(p.x, p.y, p.norm1(), p.toString(), p instanceof Point, p instanceof Object);
console.log(Object.getPrototypeOf(p) === Point.prototype, Point.prototype.constructor === Point);
console.log(p.hasOwnProperty("x"), p.hasOwnProperty("norm1"), "norm1" in p, Object.keys(p).join());
function Counter() { this.n = 0; }
Counter.prototype.inc = function () { this.n++; return this; };
const c = new Counter();
c.inc().inc().inc();
console.log(c.n, c instanceof Counter, c instanceof Point, ({}) instanceof Counter);
function Made() { return { made: true }; }
console.log(new Made().made, new Made() instanceof Made);
function Prim() { this.v = 1; return 5; }
console.log(new Prim().v);
function Plain() {}
const q = new Plain;
console.log(typeof q, q instanceof Plain, Object.keys(q).length);
function Shape(name) { this.name = name; }
Shape.prototype.area = function () { return 0; };
Shape.prototype.label = function () { return this.name + ":" + this.area(); };
function Square(s) { Shape.call(this, "square"); this.s = s; }
Square.prototype = Object.create(Shape.prototype);
Square.prototype.constructor = Square;
Square.prototype.area = function () { return this.s * this.s; };
const sq = new Square(3);
console.log(sq.label(), sq instanceof Square, sq instanceof Shape, new Shape("blob").label());
Point.origin = function () { return new Point(0, 0); };
Point.count = 2;
console.log(Point.origin().toString(), Point.count, typeof Point.prototype);
console.log([1, 2] instanceof Array, [1] instanceof Object, "s" instanceof Object, null instanceof Object);
try { null.x; } catch (e) { console.log(e instanceof TypeError, e instanceof Error, e instanceof RangeError); }
try { p instanceof p; } catch (e) { console.log(e.name); }
const arrow = () => 1;
try { new arrow(); } catch (e) { console.log(e.name); }
try { const notF = 3; new notF(); } catch (e) { console.log(e.name); }
const e1 = new Error("boom");
console.log(e1.message, e1 instanceof Error);
