function check(f) { try { f(); return "ok"; } catch (e) { return e.name; } }
console.log(check(() => undefined.x), check(() => null[0]), check(() => { const a = 1; a = 2; }));
console.log(check(() => nope), check(() => ({}).f()), check(() => new RangeError("r")));
console.log(check(() => { throw new Error("e"); }), check(() => { let z = z; }));
const e1 = new Error("one"); const e2 = Error("two");
console.log(e1.message, e2.message, e2.name);
function thrower(n) { if (n === 0) throw new Error("bottom"); return thrower(n - 1); }
try { thrower(30); } catch (e) { console.log("caught", e.message); }
let order = [];
function nested() { try { try { throw "a"; } catch (x) { order.push("c1"); throw "b"; } finally { order.push("f1"); } } catch (y) { order.push("c2:" + y); } finally { order.push("f2"); } }
nested(); console.log(order.join(" "));
