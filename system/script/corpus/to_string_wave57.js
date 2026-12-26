// Wave 57: ToString through a class's own or inherited toString/valueOf at every place a
// string is wanted.
class C { toString() { return "C!"; } }
class D extends C {}
class V { valueOf() { return 7; } toString() { return "V"; } }
const c = new C();
console.log(String(c), `${c}`, "" + c, String(new D()), `${new V()}`, new V() + 1);
const m = {};
m[c] = 1;
console.log(Object.keys(m).join(), c in m, new D() in m);
console.log([c, new D(), null, 2].join("-"), String([c, 1]), [c] + "", `${[c]}`, [c].toString());
console.log([1, 2].join(c), [c, c].join(new V()));
console.log("x".concat(c, new D()), "aC!b".indexOf(c), "aC!b".split(c).length, "q".padStart(4, c));
console.log("abc".charAt({ valueOf() { return 1; } }), "C!C!".lastIndexOf(c), "C!".startsWith(c));
console.log([c] == "C!", [new V()] + "", String([[c]]).length > 0);
