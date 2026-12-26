// The microtask checkpoint after a script that threw (wave 43): its jobs run at once; a job that throws is reported as the job's.
Promise.resolve(1).then(v => console.log("job after the throw", v));
queueMicrotask(() => console.log("microtask after the throw"));
console.log("before the throw");
throw new Error("script 1");
//@script
console.log("script 2 runs");
async function f() { console.log("f starts"); await null; console.log("f resumed"); throw new Error("f"); }
f().catch(e => console.log("caught", e.message));
throw new TypeError("script 2");
//@script
console.log("script 3");
//@script
// A job that throws is reported as the job's, and the next job runs.
queueMicrotask(() => { throw new Error("job throws"); });
queueMicrotask(() => console.log("next job"));
Promise.resolve().then(() => console.log("a reaction after it"));
console.log("script 4");
//@script
console.log("script 5");
