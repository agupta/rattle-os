"use strict";
// Errors (wave 49): prototypes of the error kinds, instanceof by prototype, stack, cause,
// AggregateError, Error.captureStackTrace, subclasses of Error.
const e = new Error("boom");
console.log(typeof e.stack, e.stack.split("\n")[0], Object.keys(e).length, JSON.stringify(e));
console.log(e instanceof Error, e instanceof TypeError, new TypeError("t") instanceof Error, String(e), e.toString(), `${e}`);
console.log(e.name, e.message, Object.getPrototypeOf(e) === Error.prototype, e.hasOwnProperty("name"), e.hasOwnProperty("message"));
console.log(Error.prototype.name, TypeError.prototype.name, Object.getPrototypeOf(TypeError.prototype) === Error.prototype);
console.log(String(new Error()), String(new RangeError("r")), new SyntaxError("s").name, new ReferenceError("q") instanceof ReferenceError);

class MyErr extends Error {
  constructor(m, code) { super(m); this.name = "MyErr"; this.code = code; }
}
const m = new MyErr("mine", 7);
console.log(m instanceof MyErr, m instanceof Error, m instanceof TypeError, m.message, m.name, String(m), m.code);
console.log(Object.keys(m).join(), JSON.stringify(m));
class Plain extends Error {}
const p = new Plain("plain");
console.log(p instanceof Plain, p instanceof Error, p.name, p.message, String(p));
class Deep extends MyErr { constructor() { super("deep", 1); } }
console.log(new Deep() instanceof Error, new Deep() instanceof MyErr, String(new Deep()));

const c = new Error("outer", { cause: e });
console.log(c.cause === e, "cause" in c, Object.keys(c).length, new Error("x", {}).hasOwnProperty("cause"));
console.log(new Error("y", { cause: undefined }).hasOwnProperty("cause"));

try { null.x; } catch (x) {
  console.log(x instanceof TypeError, x instanceof Error, x.constructor === TypeError, Object.getPrototypeOf(x) === TypeError.prototype);
  console.log(x.name, typeof x.message, typeof x.stack, Object.keys(x).length);
}
try { undefinedName; } catch (x) { console.log(x instanceof ReferenceError, x.name); }
try { [].reduce((a, b) => a); } catch (x) { console.log(x instanceof TypeError); }
console.log(typeof Error.captureStackTrace, Error.captureStackTrace({}), typeof Error.captureStackTrace(e));

const a = new AggregateError([e, m], "many");
console.log(a.name, a.message, a.errors.length, a instanceof AggregateError, a instanceof Error, String(a), Object.keys(a).length);
Promise.any([Promise.reject(1), Promise.reject(2)]).catch((err) => {
  console.log(err instanceof AggregateError, err.name, err.errors.join(), err.message);
});
const r = new RangeError("r");
console.log(r.name, r instanceof RangeError, r instanceof Error);
const o = { name: "Error", message: "fake" };
console.log(o instanceof Error);
