// The prelude: Promise, the drivers of async functions and generators, and their helpers,
// written in the engine's own language. gen/prelude.py turns it into src/prelude.rt, with every
// `@` replaced by the hidden prefix U+E000 `$` (no name a script writes starts with it). The
// engine runs it, once, before the first script that names `Promise` or `queueMicrotask` or uses
// `async`/`await`/generators (`run.rt`, `wants_prelude`).
//
// Bound by the engine before this runs: `@q` (= `queueMicrotask`, the native that adds a job to
// the engine's microtask queue, `specs.queue_task`).
//
// Promises follow ECMAScript 2024, 27.2: the state `@s` (0 pending, 1 fulfilled, 2 rejected),
// the value or reason `@v`, the reactions `@r` while pending. Each reaction and each adoption of a
// thenable is one job of the queue, so callbacks run in ECMAScript's order.
var queueMicrotask = @q;

// FulfillPromise / RejectPromise: settle p, then queue a job for each reaction, in order.
function @fulfill(p, v) {
  const rs = p.@r;
  p.@s = 1; p.@v = v; p.@r = undefined;
  for (const r of rs) @job(r, 1, v);
}
function @reject(p, e) {
  const rs = p.@r;
  p.@s = 2; p.@v = e; p.@r = undefined;
  for (const r of rs) @job(r, 2, e);
}

// CreateResolvingFunctions: a resolve and a reject function that act only once between them.
function @resolvers(p) {
  let done = false;
  return [v => { if (done) return; done = true; @resolve(p, v); },
          e => { if (done) return; done = true; @reject(p, e); }];
}

// The resolve function's steps: a thenable is adopted by a job that calls its `then`
// (NewPromiseResolveThenableJob); anything else fulfills.
function @resolve(p, v) {
  if (v === p) { @reject(p, new TypeError("Chaining cycle detected for promise #<Promise>")); return; }
  if (v === null || (typeof v !== "object" && typeof v !== "function")) { @fulfill(p, v); return; }
  let then;
  try { then = v.then; } catch (e) { @reject(p, e); return; }
  if (typeof then !== "function") { @fulfill(p, v); return; }
  @q(() => {
    const rs = @resolvers(p);
    try { then.call(v, rs[0], rs[1]); } catch (e) { rs[1](e); }
  });
}

// NewPromiseReactionJob: r is [onFulfilled, onRejected, resolve, reject] (the last two of the
// promise `then` returned); s says how the promise settled, v with what.
function @job(r, s, v) {
  @q(() => {
    const h = s === 1 ? r[0] : r[1];
    if (typeof h !== "function") { if (s === 1) r[2](v); else r[3](v); return; }
    let x;
    try { x = h(v); } catch (e) { r[3](e); return; }
    r[2](x);
  });
}

function @list(xs) { return Array.isArray(xs) ? xs : Array.from(xs); }

class @P {
  constructor(executor) {
    if (typeof executor !== "function") throw new TypeError("Promise resolver is not a function");
    this.@s = 0; this.@v = undefined; this.@r = [];
    const rs = @resolvers(this);
    try { executor(rs[0], rs[1]); } catch (e) { rs[1](e); }
  }
  then(onFulfilled, onRejected) {
    const r = [onFulfilled, onRejected, undefined, undefined];
    const p = new @P((a, b) => { r[2] = a; r[3] = b; });
    if (this.@s === 0) this.@r.push(r); else @job(r, this.@s, this.@v);
    return p;
  }
  catch(onRejected) { return this.then(undefined, onRejected); }
  finally(f) {
    if (typeof f !== "function") return this.then(f, f);
    return this.then(v => @P.resolve(f()).then(() => v), e => @P.resolve(f()).then(() => { throw e; }));
  }
  static resolve(v) {
    if (v instanceof @P) return v;
    return new @P(res => res(v));
  }
  static reject(e) { return new @P((res, rej) => rej(e)); }
  static withResolvers() {
    const o = {promise: undefined, resolve: undefined, reject: undefined};
    o.promise = new @P((res, rej) => { o.resolve = res; o.reject = rej; });
    return o;
  }
  static all(xs) {
    return new @P((res, rej) => {
      const items = @list(xs); const out = []; let left = 1;
      for (let i = 0; i < items.length; i++) {
        out.push(undefined); left++;
        @P.resolve(items[i]).then(v => { out[i] = v; left--; if (left === 0) res(out); }, rej);
      }
      left--; if (left === 0) res(out);
    });
  }
  static allSettled(xs) {
    return new @P((res, rej) => {
      const items = @list(xs); const out = []; let left = 1;
      for (let i = 0; i < items.length; i++) {
        out.push(undefined); left++;
        @P.resolve(items[i]).then(
          v => { out[i] = {status: "fulfilled", value: v}; left--; if (left === 0) res(out); },
          e => { out[i] = {status: "rejected", reason: e}; left--; if (left === 0) res(out); });
      }
      left--; if (left === 0) res(out);
    });
  }
  static race(xs) {
    return new @P((res, rej) => {
      const items = @list(xs);
      for (let i = 0; i < items.length; i++) @P.resolve(items[i]).then(res, rej);
    });
  }
  static any(xs) {
    return new @P((res, rej) => {
      const items = @list(xs); const errs = []; let left = 1;
      const fail = () => {
        const e = new Error("All promises were rejected");
        e.name = "AggregateError"; e.errors = errs; rej(e);
      };
      for (let i = 0; i < items.length; i++) {
        errs.push(undefined); left++;
        @P.resolve(items[i]).then(res, e => { errs[i] = e; left--; if (left === 0) fail(); });
      }
      left--; if (left === 0) fail();
    });
  }
}
var Promise = @P;

// ---- Promises the host hands out (`Engine::new_promise`, `Engine::bind_async`) and settles
// (`Engine::settle`): their resolving functions are kept in `@h` until then.
function @hostPromise() {
  let h;
  const p = new @P((a, b) => { h = [a, b]; });
  p.@h = h;
  return p;
}
function @settle(p, ok, v) {
  const h = p === null || typeof p !== "object" ? undefined : p.@h;
  if (h === undefined) return false;
  p.@h = undefined;
  if (ok) h[0](v); else h[1](v);
  return true;
}
// A host function f made asynchronous: a call makes a pending promise, calls f with it before
// the arguments, and returns it (an exception from f rejects it).
function @asyncHost(f) {
  return (...args) => {
    const p = @hostPromise();
    try { f(p, ...args); } catch (e) { @settle(p, false, e); }
    return p;
  };
}

// ---- Async functions and generators (the parser's continuation transform, `src/cps.rt`).
// A body is a region: a function returning a step, an array:
//   [0, v, next]  suspend at `await v` / `yield v`; next(mode, x) goes on (mode 0: with the value
//                 x, 1: throwing x, 2: returning x)
//   [1, v]        return v
//   [2]           the region (a try block, catch block or finally block) ended normally
//   [3, g]        go on with g() (a loop's next round, the code after a statement): a trampoline,
//                 so a loop takes no stack
//   [4, s]        leave the enclosing try region (running its finally block), then do s
// `@run` runs a region to its next suspension or its end.
function @run(f) {
  let s = f();
  while (s[0] === 3) s = s[1]();
  return s;
}

// AsyncFunctionStart / Await: the body runs at once until its first `await`; `await v` goes on
// in a job after v settles (PromiseResolve, then a reaction). The result is a promise of the
// returned value, or rejected with what the body threw.
function @async(body) {
  return new @P((res, rej) => {
    const go = f => {
      let s;
      try { s = @run(f); } catch (e) { rej(e); return; }
      if (s[0] === 0) {
        const next = s[2];
        @P.resolve(s[1]).then(x => go(() => next(0, x)), e => go(() => next(1, e)));
      } else res(s[1]);
    };
    go(body);
  });
}

// `try b catch (e) h finally f` in a region; k goes on after it.
function @try(b, h, f, k) { return @tb(b, h, f, k); }
function @tb(r, h, f, k) {
  let s;
  try { s = @run(r); } catch (e) {
    if (h !== undefined) return @th(() => h(e), f, k);
    return @tf(f, () => { throw e; });
  }
  if (s[0] === 0) { const n = s[2]; return [0, s[1], (m, v) => @tb(() => n(m, v), h, f, k)]; }
  return @tf(f, @after(s, k));
}
function @th(r, f, k) {
  let s;
  try { s = @run(r); } catch (e) { return @tf(f, () => { throw e; }); }
  if (s[0] === 0) { const n = s[2]; return [0, s[1], (m, v) => @th(() => n(m, v), f, k)]; }
  return @tf(f, @after(s, k));
}
// What follows a try or catch block that ended with step s: go on with k after a normal end,
// carry out a step that leaves this region, pass a return on.
function @after(s, k) {
  if (s[0] === 2) return () => [3, k];
  if (s[0] === 4) return () => s[1];
  return () => s;
}
// The finally block (if any), then `then()`, unless the block ends abruptly itself.
function @tf(f, then) {
  if (f === undefined) return then();
  return @fr(f, then);
}
function @fr(r, then) {
  const s = @run(r);
  if (s[0] === 0) { const n = s[2]; return [0, s[1], (m, v) => @fr(() => n(m, v), then)]; }
  if (s[0] === 2) return then();
  if (s[0] === 4) return s[1];
  return s;
}

// The iterator `for … of` uses inside an async function or generator: an array's elements read
// afresh each round, a string's bytes, or the object's own iterator.
function @iter(v) {
  if (Array.isArray(v) || typeof v === "string") {
    let i = 0;
    return {next: () => i < v.length ? {value: v[i++], done: false} : {value: undefined, done: true}};
  }
  if (v !== null && v !== undefined && typeof v.next === "function") return v;
  throw new TypeError("object is not iterable");
}
