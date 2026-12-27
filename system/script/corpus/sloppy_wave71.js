// Sloppy mode and the global object (wave 71).
// Assignment to an undeclared name creates a global (MediaWiki's RLCONF = {...}).
RLCONF = { a: 1 };
console.log(RLCONF.a, typeof RLCONF, globalThis.RLCONF === RLCONF);
(RLQ = globalThis.RLQ || []).push("q");
console.log(RLQ.length, RLQ[0]);
// Properties of the global object are global names, and var/function declarations are its properties.
globalThis.fromProp = 7;
console.log(fromProp, "fromProp" in globalThis);
var declared = 3;
function declaredFn() { return "fn"; }
console.log(globalThis.declared, globalThis.declaredFn());
let lexical = 4;
console.log(lexical, globalThis.lexical);
globalThis.declared = 30;
console.log(declared);
// `this` at the top level and in a plain sloppy call is the global object.
console.log(this === globalThis);
function plain() { return this; }
console.log(plain() === globalThis);
console.log(plain.call(null) === globalThis, plain.call(undefined) === globalThis);
var o = { m: plain };
console.log(o.m() === o);
// Strict functions keep undefined.
function strictFn() { "use strict"; return this; }
console.log(strictFn() === undefined, typeof strictFn());
function strictAssign() { "use strict"; try { undeclaredStrict = 1; } catch (e) { return e.name + ": " + e.message; } return "no throw"; }
console.log(strictAssign());
console.log(typeof undeclaredStrict);
(function () { "use strict"; var inner = function () { return this; }; console.log(inner() === undefined); })();
class K { m() { return (function () { return this; })(); } }
console.log(new K().m() === undefined);
// Undeclared names in a function body become globals too.
function makesGlobal() { madeInside = "inside"; }
makesGlobal();
console.log(madeInside);
// ReferenceError messages carry the name.
try { neverDeclared; } catch (e) { console.log(e.name + ": " + e.message); }
try { neverDeclared.y = 1; } catch (e) { console.log(e.message); }
try { neverCalled(); } catch (e) { console.log(e.message); }
console.log(typeof neverDeclared);
// arguments
function args() { return arguments.length + ":" + arguments[0] + ":" + Array.prototype.slice.call(arguments, 1).join(","); }
console.log(args(1, 2, 3), args());
function argsArrow() { return (() => arguments[1])(); }
console.log(argsArrow("a", "b"));
function sum() { var t = 0; for (var i = 0; i < arguments.length; i++) t += arguments[i]; return t; }
console.log(sum(1, 2, 3, 4));
// Duplicate parameter names: the last wins.
function dup(a, a) { return a; }
console.log(dup(1, 2));
// Legacy octal literals and escapes.
console.log(010, 0777, 08, 019, 0o17, "\101\102", "\0", "\8".length);
// delete of a name
var kept = 1;
console.log(delete kept, typeof kept);
