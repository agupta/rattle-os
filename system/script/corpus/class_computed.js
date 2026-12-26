// Computed method names in classes (wave 43), and a generator method keyed by Symbol.iterator.
const k = "gre" + "et";
class Range {
  constructor(a, b) { this.a = a; this.b = b; }
  *[Symbol.iterator]() { for (let i = this.a; i < this.b; i++) yield i; }
  [k](who) { return "hi " + who; }
  ["x" + 1]() { return 1; }
  static ["make" + "Range"](n) { return new Range(0, n); }
}
const r = new Range(2, 5);
console.log([...r].join(","), r.greet("bob"), r.x1());
console.log([...Range.makeRange(3)].join(","));
let total = 0;
for (const v of r) total += v;
console.log(total);
const tag = Symbol("t");
class T { [tag]() { return "tagged"; } }
console.log(new T()[tag]());
class Sub extends Range { ["sum"]() { let s = 0; for (const v of this) s += v; return s; } }
console.log(new Sub(1, 4).sum(), [...new Sub(0, 2)].join(","));
