// Rejections nobody handled (wave 43): reported when the microtask queue empties after a script.
Promise.reject(new Error("one"));
const p = Promise.reject(new TypeError("two"));
new Promise((res, rej) => rej("a string"));
Promise.reject(new Error("handled")).catch(e => console.log("caught", e.message));
const q = Promise.reject(new Error("handled later in a job"));
Promise.resolve().then(() => q.catch(e => console.log("caught", e.message)));
console.log("end of script 1");
//@script
// p was reported; handling it now prints, but it is not reported again.
p.catch(e => console.log("late", e.message));
//@script
// A rejection inside a chain: only the last promise of the chain is unhandled.
Promise.resolve(1).then(v => { throw new RangeError("in then " + v); }).then(v => console.log("no"));
// An async function that throws, with nobody awaiting it.
async function bad() { await null; throw new Error("async"); }
bad();
// Awaited and caught: not reported.
async function good() { try { await bad(); } catch (e) { console.log("good caught", e.message); } }
good();
//@script
// Promise.all rejects once; the inputs are handled by all().
Promise.all([Promise.reject(new Error("all")), Promise.reject(new Error("second"))]);
// finally passes the rejection on.
Promise.reject(new Error("fin")).finally(() => console.log("finally ran"));
// A thenable that rejects, adopted.
Promise.resolve({ then(res, rej) { rej(new Error("thenable")); } });
// Rejected with an object that is not an error, and with undefined.
Promise.reject({ x: 1 });
Promise.reject(undefined);
//@script
console.log("nothing more");
