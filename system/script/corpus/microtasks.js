// The microtask queue: first in first out, jobs queued by jobs run in the same drain.
const out = [];
queueMicrotask(() => {
  out.push(1);
  queueMicrotask(() => out.push(4));
  Promise.resolve().then(() => out.push(5));
});
queueMicrotask(() => out.push(2));
Promise.resolve().then(() => out.push(3));
out.push(0);
setTimeoutLike();
function setTimeoutLike() {
  // A promise chain that resolves with another promise takes two extra jobs.
  const a = new Promise(r => r(Promise.resolve("inner")));
  a.then(v => out.push("a:" + v));
  Promise.resolve().then(() => out.push("t1")).then(() => out.push("t2")).then(() => out.push("t3"));
}
// Executors run at once; errors in executors reject.
const p = new Promise((res, rej) => { out.push("executor"); throw new RangeError("bad"); });
p.then(() => out.push("never"), e => out.push("rejected " + e.name));
// then with non-functions passes values and reasons on.
Promise.resolve(7).then(null).then(undefined, null).then(v => out.push("passed " + v));
Promise.reject(8).then(v => out.push("no")).catch(e => out.push("caught " + e));
// finally keeps the value, unless it throws.
Promise.resolve(9).finally(() => 10).then(v => out.push("finally kept " + v));
Promise.resolve(9).finally(() => { throw 11; }).catch(e => out.push("finally threw " + e));
// resolve with itself is a TypeError.
const self = new Promise(r => queueMicrotask(() => r(self)));
self.catch(e => out.push(e.name));
// withResolvers
const w = Promise.withResolvers();
w.promise.then(v => out.push("w " + v));
w.resolve("ok");
// A thenable whose then throws after resolving is resolved.
Promise.resolve({ then(r) { r("first"); throw new Error("ignored"); } }).then(v => out.push("thenable " + v));
// typeof, instanceof
out.push(typeof Promise, p instanceof Promise, Promise.resolve(p) === p);
// queueMicrotask needs a function.
try { queueMicrotask(5); } catch (e) { out.push("qm " + e.name); }
Promise.all([]).then(v => out.push("all empty " + v.length));
Promise.race([]).then(() => out.push("race never"));
Promise.resolve().then(() => Promise.resolve().then(() => Promise.resolve().then(() => Promise.resolve()))).then(() => console.log(out.join(" | ")));
