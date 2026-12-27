// Minified-style snippets (wave 71): the shapes bundlers and minifiers emit.
var log = function () { console.log.apply(console, arguments); };
// 1 IIFE with !function
!function (e) { log("bang iife", e); }(1);
// 2 void 0 and comma chains
var a1 = void 0, b1 = (a1 = 2, a1 * 3); log(a1, b1);
// 3 ternary chains
function t3(n) { return n < 0 ? "neg" : 0 === n ? "zero" : n < 10 ? "small" : "big"; } log(t3(-1), t3(0), t3(5), t3(50));
// 4 && / || as statements
var c4 = 0; c4 || (c4 = 4); c4 && log("and stmt", c4);
// 5 sequence in return
function f5(o) { return o.x = 1, o.y = 2, o; } log(JSON.stringify(f5({})));
// 6 typeof guards
log(typeof window5 === "undefined" ? "no window5" : "window5");
// 7 UMD-ish wrapper
(function (root, factory) { root.Lib7 = factory(); })(this, function () { return { v: 7 }; }); log(Lib7.v);
// 8 webpack-like module table
(function (mods) { var cache = {}; function req(i) { if (cache[i]) return cache[i].exports; var m = cache[i] = { exports: {} }; mods[i].call(m.exports, m, m.exports, req); return m.exports; } log("wp", req(0)); })([function (m, e, r) { m.exports = r(1).x + 1; }, function (m, e) { e.x = 41; }]);
// 9 for with empty parts and comma update
for (var i9 = 0, s9 = ""; i9 < 3; s9 += i9, i9++); log(s9);
// 10 while with assignment in test
var arr10 = [1, 2, 3], x10, sum10 = 0; while (x10 = arr10.shift()) sum10 += x10; log(sum10);
// 11 implicit globals from minified code
(function () { G11 = "g"; })(); log(G11, window11 = 11, globalThis.window11);
// 12 this in plain call is the global object
var self12 = function () { return this; }(); log(self12 === globalThis);
// 13 arguments.length dispatch
function f13() { return arguments.length > 1 ? arguments[0] + arguments[1] : arguments[0]; } log(f13(1), f13(1, 2));
// 14 Array.prototype.slice.call(arguments)
function f14() { return Array.prototype.slice.call(arguments, 1); } log(f14(1, 2, 3).join("|"));
// 15 object literal with keyword keys
var o15 = { class: 1, function: 2, return: 3, new: 4, typeof: 5 }; log(o15.class + o15.function + o15.return + o15.new + o15.typeof);
// 16 regex after operators
var r16 = "a1b2".replace(/\d/g, ""), m16 = /b/.test(r16) ? 1 : 0; log(r16, m16);
// 17 numeric shorthands
log(.5 + 1e3, 0x10, 1 / 0, -1 / 0, 0 / 0 !== 0 / 0);
// 18 !0 / !1
var t18 = !0, f18 = !1; log(t18, f18);
// 19 bitwise tricks
log(~~3.7, 5.9 | 0, -1 >>> 28, ~"abc".indexOf("d") ? "found" : "missing");
// 20 in operator and delete
var o20 = { k: 1 }; log("k" in o20, delete o20.k, "k" in o20);
// 21 switch fallthrough
function f21(x) { var r = ""; switch (x) { case 1: r += "a"; case 2: r += "b"; break; default: r += "d"; } return r; } log(f21(1), f21(2), f21(3));
// 22 labelled block break
lbl: { log("in block"); break lbl; }
// 23 nested functions hoisting
log(h23()); function h23() { return "hoisted"; }
// 24 var redeclare
var v24 = 1; var v24; log(v24);
// 25 function in comma
var f25 = (0, function () { return this === globalThis; }); log(f25());
// 26 (0, obj.m)() loses this
var o26 = { m: function () { return this === o26; } }; log(o26.m(), (0, o26.m)());
// 27 closures in loops with IIFE
var fs27 = []; for (var i27 = 0; i27 < 3; i27++) fs27.push(function (j) { return function () { return j; }; }(i27)); log(fs27.map(function (f) { return f(); }).join());
// 28 string escapes
log("tab\there", "q\"q", 'a\'b', "\x41\u0042\103");
// 29 call/apply with null this
function f29() { return this === globalThis; } log(f29.call(null), f29.apply(undefined, []));
// 30 Object.defineProperty getters
var o30 = {}; Object.defineProperty(o30, "g", { get: function () { return 30; }, enumerable: !1 }); log(o30.g, Object.keys(o30).length);
// 31 prototype methods
function P31(n) { this.n = n; } P31.prototype.get = function () { return this.n; }; log(new P31(31).get());
// 32 instanceof and constructor
log(new P31(1) instanceof P31, new P31(1).constructor === P31);
// 33 JSON round trip
log(JSON.stringify(JSON.parse('{"a":[1,{"b":null}],"c":"d"}')));
// 34 Array.isArray and concat
log(Array.isArray([]), [1].concat([2], 3).length);
// 35 String methods chain
log(" Ab ".trim().toLowerCase().split("").reverse().join(""));
// 36 Number conversions
log(+"42", +"", +"x", parseInt("08"), parseFloat("3.5e1"), (255).toString(16));
// 37 date-free Math
log(Math.max.apply(null, [1, 5, 3]), Math.min(), Math.round(2.5), Math.round(-2.5));
// 38 exceptions with names
try { null.x; } catch (e) { log(e instanceof TypeError); }
try { undefinedFn38(); } catch (e) { log(e.name, e.message); }
// 39 ASI with leading paren guarded by semicolon
var v39 = 1
;(function () { log("asi paren", v39); })()
// 40 getter in literal plus setter
var o40 = { _v: 1, get v() { return this._v; }, set v(x) { this._v = x * 2; } }; o40.v = 20; log(o40.v);
// 41 for-in over array-like object
var keys41 = []; for (var k41 in { a: 1, b: 2 }) keys41.push(k41); log(keys41.join());
// 42 new without parens
function N42() { this.ok = 1; } log(new N42().ok, (new N42).ok);
