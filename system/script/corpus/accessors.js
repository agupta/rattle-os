"use strict";
const o = { _v: 2, get v() { return this._v * 10; }, set v(x) { this._v = x; }, get only() { return "ro"; } };
console.log(o.v); o.v = 5; console.log(o.v, o._v); try { o.only = 9; } catch (e) { console.log(e instanceof TypeError); } console.log(o.only);
class Rect {
  constructor(w, h) { this.w = w; this.h = h; }
  get area() { return this.w * this.h; }
  set width(x) { this.w = x; }
  static get kind() { return "rect"; }
}
const r = new Rect(2, 3);
console.log(r.area, Rect.kind); r.width = 10; console.log(r.area, r["area"]);
class Sq extends Rect { constructor(s) { super(s, s); } }
console.log(new Sq(4).area);
const get = 1, set = 2; const x = { get, set, get: 3 }; console.log(x.get, x.set);
