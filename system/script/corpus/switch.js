"use strict";
// switch: strict matching, fallthrough, default anywhere, break, scoping.
function kind(x) {
  switch (typeof x) {
    case "number":
      if (x < 0) return "negative";
      return "number";
    case "string":
      return "string";
    case "boolean":
    case "undefined":
      return "simple";
    default:
      return "other";
  }
}
console.log(kind(1), kind(-1), kind("s"), kind(true), kind(undefined), kind(null), kind([]));
function fall(n) {
  const out = [];
  switch (n) {
    case 1: out.push("one");
    case 2: out.push("two"); break;
    default: out.push("default");
    case 3: out.push("three");
  }
  return out.join(",");
}
console.log(fall(1), "|", fall(2), "|", fall(3), "|", fall(4), "|", fall("1"));
let log = [];
function t(v) { log.push(v); return v; }
switch (2) { case t(1): log.push("a"); break; case t(2): log.push("b"); break; case t(3): log.push("c"); }
console.log(log.join());
for (let i = 0; i < 4; i++) {
  switch (i) {
    case 1: continue;
    case 2: break;
    default: console.log("i =", i);
  }
  console.log("after", i);
}
switch (5) { }
switch (0) { default: console.log("only default"); }
function scoped(x) {
  switch (x) {
    case 0: { let y = "zero"; return y; }
    case 1: let z = "one"; return z;
    default: return "many";
  }
}
console.log(scoped(0), scoped(1), scoped(2));
const nan = NaN;
switch (nan) { case NaN: console.log("NaN matched"); break; default: console.log("NaN never matches"); }
switch (-0) { case 0: console.log("-0 matches 0"); }
