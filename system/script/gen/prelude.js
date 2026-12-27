// The prelude: Promise, the drivers of async functions and generators, and their helpers,
// written in the engine's own language. gen/prelude.py turns it into src/prelude.rt, with every
// `@` replaced by the hidden prefix U+E000 `$` (no name a script writes starts with it). The
// engine runs it, once, before the first script that names `Promise` or `queueMicrotask` or uses
// `async`/`await`/generators (`run.rt`, `wants_prelude`).
//
// Bound by the engine before this runs: `@q` (= `queueMicrotask`, the native that adds a job to
// the engine's microtask queue, `specs.queue_task`), `@track(p, reason)` and `@untrack(p)` (wave
// 43: the list of rejections nobody handled, `specs.track`/`untrack`, read by
// `Engine::take_rejections`) and `@qc(f, cut, args…)` (wave 43: a job with a cut handler,
// `specs.queue_cut`).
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
  // HostPromiseRejectionTracker(p, "reject"): `@hd` is [[PromiseIsHandled]].
  if (p.@hd !== true) @track(p, e);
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
  @qc(@adopt, @cutAdopt, p, v, then);
}
function @adopt(p, v, then) {
  const rs = @resolvers(p);
  try { then.call(v, rs[0], rs[1]); } catch (e) { rs[1](e); }
}
function @cutAdopt(p, v, then) { if (p.@s === 0) @reject(p, @cutError()); }

// NewPromiseReactionJob: r is [onFulfilled, onRejected, resolve, reject] (the last two of the
// promise `then` returned); s says how the promise settled, v with what. (Wave 43) The job is
// queued with a cut handler (`@qc`): if a budget cuts its run short, `@cut` replaces it at the
// head of the queue and rejects the reaction's promise instead (the job is not run again).
function @job(r, s, v) { @qc(@react, @cutReact, r, s, v); }
function @react(r, s, v) {
  const h = s === 1 ? r[0] : r[1];
  if (typeof h !== "function") { if (s === 1) r[2](v); else r[3](v); return; }
  let x;
  try { x = h(v); } catch (e) { r[3](e); return; }
  r[2](x);
}
function @cutError() { return new RangeError("Promise job cut short by the engine's budget"); }
function @cutReact(r, s, v) { r[3](@cutError()); }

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
    if (this.@s === 0) this.@r.push(r);
    else {
      // HostPromiseRejectionTracker(this, "handle").
      if (this.@s === 2 && this.@hd !== true) @untrack(this);
      @job(r, this.@s, this.@v);
    }
    this.@hd = true;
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
        rej(new AggregateError(errs, "All promises were rejected"));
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
        @await(s[1], x => go(() => next(0, x)), e => go(() => next(1, e)), rej);
      } else res(s[1]);
    };
    go(body);
  });
}

// Await (ECMAScript 27.7.5.3): v as a promise, and a reaction on it with no promise of its own
// (PerformPromiseThen without a capability, as `then` but without a derived promise); (wave 43)
// a reaction cut short by a budget rejects the async function's promise (rej).
function @await(v, f, g, rej) {
  const p = @P.resolve(v);
  const r = [f, g, @noop, rej];
  if (p.@s === 0) p.@r.push(r);
  else {
    if (p.@s === 2 && p.@hd !== true) @untrack(p);
    @job(r, p.@s, p.@v);
  }
  p.@hd = true;
}
function @noop() {}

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

// AggregateError (wave 49): an Error with `errors`, the values of the iterable given.
class AggregateError extends Error {
  constructor(errors, message, options) {
    super(message, options);
    Object.defineProperty(this, "errors", { value: Array.from(errors), writable: true, configurable: true });
  }
}
Object.defineProperty(AggregateError.prototype, "name", { value: "AggregateError", writable: true, configurable: true });

// Symbols (wave 43) are strings that start with U+E000 (no source text can write one):
// `typeof` gives "symbol" and `Object.keys`, `for … in`, `Object.entries`/`values` and
// `JSON.stringify` skip properties keyed by one. `Symbol(d)` is a new one each call;
// `Symbol.for(k)` the same for the same k; the well-known ones are fixed.
var @symbols = 0;
// (Wave 49) `Symbol()` (no description) leaves out the space before it; `new Symbol()` throws.
function Symbol(d) {
  "use strict";
  if (this !== undefined) throw new TypeError("Symbol is not a constructor");
  @symbols++;
  // (`concat`, not `+`: a symbol does not convert to a string.)
  return "@sym ".concat(@symbols, d === undefined ? "" : " " + d);
}
Symbol.iterator = "@iterator";
Symbol.asyncIterator = "@asyncIterator";
Symbol.hasInstance = "@hasInstance";
Symbol.toPrimitive = "@toPrimitive";
Symbol.toStringTag = "@toStringTag";
Symbol.for = function (k) { return "@for ".concat(k); };
Symbol.keyFor = function (s) {
  if (typeof s !== "symbol") throw new TypeError("not a symbol");
  return s.startsWith("@for ") ? s.slice("@for ".length) : undefined;
};

// The iterator of v (GetIterator): an array's elements read afresh each round, a string's
// characters, or what v[Symbol.iterator]() gives.
function @iter(v) {
  if (v !== null && v !== undefined && typeof v["@iterator"] === "function") {
    const it = v["@iterator"]();
    if (it === null || (typeof it !== "object" && typeof it !== "function")) throw new TypeError("Result of the Symbol.iterator method is not an object");
    return it;
  }
  if (Array.isArray(v) || typeof v === "string") {
    // (Wave 43) A string's characters by code point.
    const xs = typeof v === "string" ? Array.from(v) : v;
    let i = 0;
    return {next: () => i < xs.length ? {value: xs[i++], done: false} : {value: undefined, done: true}};
  }
  throw new TypeError("object is not iterable");
}

// A generator object: the body runs a step at a time, on next(x) / throw(x) / return(x).
function @gen(body) {
  // 0 not started, 1 suspended, 2 running, 3 done
  let state = 0, next = null, deleg = null;
  const step = f => {
    state = 2;
    let s;
    try { s = @run(f); } catch (e) { state = 3; throw e; }
    if (s[0] === 0) { state = 1; next = s[2]; return {value: s[1], done: false}; }
    if (s[0] === 5) {
      let it;
      try { it = @iter(s[1]); } catch (e) { const n = s[2]; return step(() => n(1, e)); }
      deleg = {it, k: s[2]};
      return dstep(0, undefined);
    }
    state = 3;
    return {value: s[1], done: true};
  };
  // `yield* e`: next/throw/return passed on to e's iterator until it is done.
  const dstep = (m, x) => {
    const it = deleg.it, k = deleg.k;
    let r;
    state = 2;
    try {
      if (m === 0) r = it.next(x);
      else if (m === 1) {
        if (typeof it.throw !== "function") {
          if (typeof it.return === "function") it.return();
          throw new TypeError("The iterator does not provide a 'throw' method");
        }
        r = it.throw(x);
      } else {
        if (typeof it.return !== "function") { deleg = null; return step(() => k(2, x)); }
        r = it.return(x);
      }
      if (r === null || typeof r !== "object") throw new TypeError("Iterator result " + r + " is not an object");
    } catch (e) { deleg = null; return step(() => k(1, e)); }
    if (r.done) { deleg = null; return step(() => k(m === 2 ? 2 : 0, r.value)); }
    state = 1;
    return r;
  };
  const resume = (m, x) => {
    if (state === 2) throw new TypeError("Generator is already running");
    if (state === 0) {
      if (m === 0) return step(body);
      state = 3;
    }
    if (state === 3) {
      if (m === 1) throw x;
      return {value: m === 2 ? x : undefined, done: true};
    }
    if (deleg !== null) return dstep(m, x);
    const n = next;
    return step(() => n(m, x));
  };
  const g = new @G();
  g["@resume"] = resume;
  return g;
}
class @G {
  next(x) { return this["@resume"](0, x); }
  throw(x) { return this["@resume"](1, x); }
  return(x) { return this["@resume"](2, x); }
}
@G.prototype["@iterator"] = function () { return this; };

// (Wave 49) An async generator object: requests (next/throw/return) queue up, each answered by
// a promise, one at a time (AsyncGeneratorEnqueue / AsyncGeneratorDrainQueue). The body's
// `await e` is a suspension whose operand is wrapped (`@aw`); `yield v` awaits v, then answers
// the request at the head of the queue with {value, done: false}; the body's end answers with
// done: true; a throw rejects.
class @AW { constructor(v) { this.v = v; } }
function @aw(v) { return new @AW(v); }
function @agen(body) {
  // 0 not started, 1 suspended at a yield, 2 running, 3 done
  let state = 0, next = null, busy = false;
  const q = [];
  const settle = (k, v) => {
    busy = false;
    const r = q.shift();
    if (k === 0) r.res(v); else r.rej(v);
    drain();
  };
  const fail = e => settle(1, e);
  const run = f => {
    state = 2;
    let s;
    try { s = @run(f); } catch (e) { state = 3; settle(1, e); return; }
    if (s[0] === 0) {
      const n = s[2];
      if (s[1] instanceof @AW) {
        @await(s[1].v, x => run(() => n(0, x)), e => run(() => n(1, e)), fail);
        return;
      }
      @await(s[1], x => { state = 1; next = n; settle(0, {value: x, done: false}); }, e => run(() => n(1, e)), fail);
      return;
    }
    if (s[0] === 5) { state = 3; settle(1, new TypeError("yield* is not supported in an async generator")); return; }
    state = 3;
    @await(s[1], x => settle(0, {value: x, done: true}), fail, fail);
  };
  const drain = () => {
    if (busy || q.length === 0) return;
    const r = q[0];
    busy = true;
    if (state === 0) {
      if (r.m === 0) { run(body); return; }
      state = 3;
    }
    if (state === 3) {
      if (r.m === 0) settle(0, {value: undefined, done: true});
      else if (r.m === 1) settle(1, r.x);
      else @await(r.x, x => settle(0, {value: x, done: true}), fail, fail);
      return;
    }
    const n = next;
    run(() => n(r.m, r.x));
  };
  const g = new @AG();
  g["@resume"] = (m, x) => new @P((res, rej) => { q.push({m, x, res, rej}); drain(); });
  return g;
}
class @AG {
  next(x) { return this["@resume"](0, x); }
  throw(x) { return this["@resume"](1, x); }
  return(x) { return this["@resume"](2, x); }
}
@AG.prototype["@asyncIterator"] = function () { return this; };

// (Wave 49) The iterator of `for await (x of v)` (GetIterator(v, async)): v[Symbol.asyncIterator]()
// or, failing that, v's iterator with each result's value awaited (CreateAsyncFromSyncIterator).
function @aiter(v) {
  if (v !== null && v !== undefined && typeof v["@asyncIterator"] === "function") {
    const it = v["@asyncIterator"]();
    if (it === null || (typeof it !== "object" && typeof it !== "function")) throw new TypeError("Result of the Symbol.asyncIterator method is not an object");
    return it;
  }
  const it = @iter(v);
  return {
    next: x => {
      const r = it.next(x);
      return @P.resolve(r.value).then(value => ({value, done: r.done}));
    },
    return: x => {
      if (typeof it.return !== "function") return @P.resolve({value: x, done: true});
      return @P.resolve(it.return(x));
    },
  };
}

// ---- Map, Set, WeakMap, WeakSet: entries kept in insertion order in arrays (lookups take
// linear time), keys compared by SameValueZero.
function @idx(ks, k) {
  for (let i = 0; i < ks.length; i++) {
    const x = ks[i];
    if (x === k || (x !== x && k !== k)) return i;
  }
  return -1;
}
// An iterator over a collection's entries as they are when it is read (kind 0 keys, 1 values,
// 2 [key, value]).
function @each(c, kind) {
  let i = 0;
  const it = {
    next: () => {
      const ks = c["@k"];
      if (i >= ks.length) return {value: undefined, done: true};
      const k = ks[i], v = c["@v"][i];
      i++;
      return {value: kind === 0 ? k : kind === 1 ? v : [k, v], done: false};
    }
  };
  it["@iterator"] = () => it;
  return it;
}
function @fill(c, it, add) {
  if (it !== undefined && it !== null) for (const e of it) add(e);
}
class @Map {
  constructor(it) { this["@k"] = []; this["@v"] = []; @fill(this, it, e => this.set(e[0], e[1])); }
  get size() { return this["@k"].length; }
  get(k) { const i = @idx(this["@k"], k); return i < 0 ? undefined : this["@v"][i]; }
  set(k, v) {
    const i = @idx(this["@k"], k);
    if (i < 0) { this["@k"].push(k === 0 ? 0 : k); this["@v"].push(v); } else this["@v"][i] = v;
    return this;
  }
  has(k) { return @idx(this["@k"], k) >= 0; }
  delete(k) {
    const i = @idx(this["@k"], k);
    if (i < 0) return false;
    this["@k"].splice(i, 1);
    this["@v"].splice(i, 1);
    return true;
  }
  clear() { this["@k"].splice(0); this["@v"].splice(0); }
  forEach(f, t) { const ks = this["@k"], vs = this["@v"]; for (let i = 0; i < ks.length; i++) f.call(t, vs[i], ks[i], this); }
  keys() { return @each(this, 0); }
  values() { return @each(this, 1); }
  entries() { return @each(this, 2); }
}
@Map.prototype["@iterator"] = @Map.prototype.entries;
var Map = @Map;
class @Set {
  constructor(it) { this["@k"] = []; this["@v"] = this["@k"]; @fill(this, it, e => this.add(e)); }
  get size() { return this["@k"].length; }
  add(k) { if (@idx(this["@k"], k) < 0) this["@k"].push(k === 0 ? 0 : k); return this; }
  has(k) { return @idx(this["@k"], k) >= 0; }
  delete(k) { const i = @idx(this["@k"], k); if (i < 0) return false; this["@k"].splice(i, 1); return true; }
  clear() { this["@k"].splice(0); }
  forEach(f, t) { const ks = this["@k"]; for (let i = 0; i < ks.length; i++) f.call(t, ks[i], ks[i], this); }
  values() { return @each(this, 1); }
  keys() { return @each(this, 1); }
  entries() { return @each(this, 2); }
}
@Set.prototype["@iterator"] = @Set.prototype.values;
var Set = @Set;
// Weak collections hold their keys strongly (there is no collector): only the key check differs.
function @objkey(k) {
  if (k === null || (typeof k !== "object" && typeof k !== "function")) throw new TypeError("Invalid value used as weak key");
  return k;
}
class WeakMap {
  constructor(it) { this["@m"] = new @Map(); @fill(this, it, e => this.set(e[0], e[1])); }
  get(k) { return this["@m"].get(k); }
  set(k, v) { this["@m"].set(@objkey(k), v); return this; }
  has(k) { return this["@m"].has(k); }
  delete(k) { return this["@m"].delete(k); }
}
class WeakSet {
  constructor(it) { this["@m"] = new @Set(); @fill(this, it, e => this.add(e)); }
  add(k) { this["@m"].add(@objkey(k)); return this; }
  has(k) { return this["@m"].has(k); }
  delete(k) { return this["@m"].delete(k); }
}

// Date (wave 43): a time value, milliseconds since 1970-01-01 UTC (NaN: invalid). The clock is
// the host's: `Engine::set_time(ms)` binds `@now` (0 until it is set). The local time zone is
// UTC, so the local getters are the UTC ones. (Wave 49) `+d`, `d - e`, `d + ""`, `${d}` and
// `String(d)` go through `@@toPrimitive` (the hint "number" gives the time value, the others the
// text `toString` gives).
function @clock() { return typeof @now === "number" ? @now : 0; }
function @clip(t) { return isFinite(t) && Math.abs(t) <= 8.64e15 ? Math.trunc(t) + 0 : NaN; }
function @fromCivil(y, m, d) {
  y -= m <= 2 ? 1 : 0;
  const era = Math.floor(y / 400);
  const yoe = y - era * 400;
  const doy = Math.floor((153 * ((m + 9) % 12) + 2) / 5) + d - 1;
  return era * 146097 + yoe * 365 + Math.floor(yoe / 4) - Math.floor(yoe / 100) + doy - 719468;
}
function @civil(t) {
  let z = Math.floor(t / 86400000) + 719468;
  const era = Math.floor(z / 146097);
  const doe = z - era * 146097;
  const yoe = Math.floor((doe - Math.floor(doe / 1460) + Math.floor(doe / 36524) - Math.floor(doe / 146096)) / 365);
  const doy = doe - (365 * yoe + Math.floor(yoe / 4) - Math.floor(yoe / 100));
  const mp = Math.floor((5 * doy + 2) / 153);
  const m = mp < 10 ? mp + 3 : mp - 9;
  return [yoe + era * 400 + (m <= 2 ? 1 : 0), m - 1, doy - Math.floor((153 * mp + 2) / 5) + 1];
}
function @utc(y, mo, d, h, mi, s, ms) {
  const n = [y, mo, d, h, mi, s, ms].map(Number);
  for (const x of n) if (!isFinite(x)) return NaN;
  let [yy, mm, dd, hh, mn, ss, mss] = n.map(Math.trunc);
  if (yy >= 0 && yy <= 99) yy += 1900;
  const ym = yy + Math.floor(mm / 12);
  const days = @fromCivil(ym, ((mm % 12) + 12) % 12 + 1, 1) + dd - 1;
  return days * 86400000 + hh * 3600000 + mn * 60000 + ss * 1000 + mss;
}
function @pad(n, w) { let s = "" + n; while (s.length < w) s = "0" + s; return s; }
function @part(d, i) {
  const t = d["@t"];
  if (t !== t) return NaN;
  const ms = ((t % 86400000) + 86400000) % 86400000;
  if (i < 3) return @civil(t)[i];
  if (i === 3) return Math.floor(ms / 3600000);
  if (i === 4) return Math.floor(ms / 60000) % 60;
  if (i === 5) return Math.floor(ms / 1000) % 60;
  if (i === 6) return ms % 1000;
  return ((Math.floor(t / 86400000) + 4) % 7 + 7) % 7;
}
class @Date {
  constructor(...a) {
    if (a.length === 0) this["@t"] = @clock();
    else if (a.length === 1) {
      const v = a[0];
      this["@t"] = v instanceof @Date ? v["@t"] : typeof v === "string" ? @Date.parse(v) : @clip(Number(v));
    } else this["@t"] = @clip(@utc(a[0], a[1], a.length > 2 ? a[2] : 1, a[3] || 0, a[4] || 0, a[5] || 0, a[6] || 0));
  }
  getTime() { return this["@t"]; }
  valueOf() { return this["@t"]; }
  setTime(t) { this["@t"] = @clip(Number(t)); return this["@t"]; }
  getUTCFullYear() { return @part(this, 0); }
  getUTCMonth() { return @part(this, 1); }
  getUTCDate() { return @part(this, 2); }
  getUTCHours() { return @part(this, 3); }
  getUTCMinutes() { return @part(this, 4); }
  getUTCSeconds() { return @part(this, 5); }
  getUTCMilliseconds() { return @part(this, 6); }
  getUTCDay() { return @part(this, 7); }
  getFullYear() { return @part(this, 0); }
  getMonth() { return @part(this, 1); }
  getDate() { return @part(this, 2); }
  getHours() { return @part(this, 3); }
  getMinutes() { return @part(this, 4); }
  getSeconds() { return @part(this, 5); }
  getMilliseconds() { return @part(this, 6); }
  getDay() { return @part(this, 7); }
  getTimezoneOffset() { return this["@t"] === this["@t"] ? 0 : NaN; }
  toISOString() {
    const t = this["@t"];
    if (t !== t) throw new RangeError("Invalid time value");
    const y = @part(this, 0);
    const ys = y >= 0 && y <= 9999 ? @pad(y, 4) : (y < 0 ? "-" : "+") + @pad(Math.abs(y), 6);
    return ys + "-" + @pad(@part(this, 1) + 1, 2) + "-" + @pad(@part(this, 2), 2) + "T" + @pad(@part(this, 3), 2) + ":" +
      @pad(@part(this, 4), 2) + ":" + @pad(@part(this, 5), 2) + "." + @pad(@part(this, 6), 3) + "Z";
  }
  toJSON() { return this["@t"] === this["@t"] ? this.toISOString() : null; }
  ["@toPrimitive"](hint) {
    if (hint !== "default" && hint !== "string" && hint !== "number") throw new TypeError("Invalid hint: " + hint);
    return hint === "number" ? this["@t"] : this.toString();
  }
  toString() { return this["@t"] === this["@t"] ? this.toDateString() + " " + this.toTimeString() : "Invalid Date"; }
  toDateString() {
    if (this["@t"] !== this["@t"]) return "Invalid Date";
    return @days[@part(this, 7)] + " " + @months[@part(this, 1)] + " " + @pad(@part(this, 2), 2) + " " + @year(this);
  }
  toTimeString() {
    if (this["@t"] !== this["@t"]) return "Invalid Date";
    return @hms(this) + " GMT+0000 (Coordinated Universal Time)";
  }
  toUTCString() {
    if (this["@t"] !== this["@t"]) return "Invalid Date";
    return @days[@part(this, 7)] + ", " + @pad(@part(this, 2), 2) + " " + @months[@part(this, 1)] + " " + @year(this) + " " + @hms(this) + " GMT";
  }
  toLocaleString() { return this.toString(); }
}
var @days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
var @months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function @year(d) { const y = @part(d, 0); return y < 0 ? "-" + @pad(-y, 6) : @pad(y, 4); }
function @hms(d) { return @pad(@part(d, 3), 2) + ":" + @pad(@part(d, 4), 2) + ":" + @pad(@part(d, 5), 2); }
@Date.now = () => @clock();
@Date.UTC = (y, m, d, h, mi, s, ms) => @clip(@utc(y, m === undefined ? 0 : m, d === undefined ? 1 : d, h || 0, mi || 0, s || 0, ms || 0));
// Date.parse: the ISO forms of ECMAScript's Date Time String Format (date-only forms are UTC,
// date-times without an offset local, which is UTC here); anything else is NaN.
@Date.parse = (s) => {
  const m = /^([+-]\d{6}|\d{4})(?:-(\d\d)(?:-(\d\d))?)?(?:T(\d\d):(\d\d)(?::(\d\d)(?:\.(\d+))?)?(Z|[+-]\d\d:\d\d)?)?$/.exec("" + s);
  if (m === null || m[1] === "-000000") return NaN;
  const mo = m[2] === undefined ? 1 : +m[2], d = m[3] === undefined ? 1 : +m[3];
  const h = m[4] === undefined ? 0 : +m[4], mi = m[5] === undefined ? 0 : +m[5], sec = m[6] === undefined ? 0 : +m[6];
  const ms = m[7] === undefined ? 0 : +(m[7] + "00").slice(0, 3);
  if (mo < 1 || mo > 12 || d < 1 || d > 31 || h > 24 || mi > 59 || sec > 59 || (h === 24 && (mi > 0 || sec > 0 || ms > 0))) return NaN;
  let t = @fromCivil(+m[1], mo, d) * 86400000 + h * 3600000 + mi * 60000 + sec * 1000 + ms;
  if (m[8] !== undefined && m[8] !== "Z") {
    const off = +m[8].slice(1, 3) * 60 + +m[8].slice(4, 6);
    t -= (m[8][0] === "+" ? 1 : -1) * off * 60000;
  }
  return @clip(t);
};
var Date = @Date;

// structuredClone (wave 43): a deep copy of plain objects, arrays, Dates, Maps, Sets and
// primitives, keeping shared and cyclic references; a function (or a symbol) throws a
// DataCloneError (node: a DOMException; here an Error so named).
function structuredClone(v) {
  const seen = new @Map();
  const fail = (what) => { const e = new Error(what + " could not be cloned."); e.name = "DataCloneError"; throw e; };
  const go = (x) => {
    if (typeof x === "function") fail("function");
    if (typeof x === "symbol") fail("Symbol()");
    if (x === null || typeof x !== "object") return x;
    if (seen.has(x)) return seen.get(x);
    if (x instanceof @Date) { const d = new @Date(x.getTime()); seen.set(x, d); return d; }
    if (x instanceof @Map) { const m = new @Map(); seen.set(x, m); x.forEach((val, k) => m.set(go(k), go(val))); return m; }
    if (x instanceof @Set) { const s = new @Set(); seen.set(x, s); x.forEach((k) => s.add(go(k))); return s; }
    if (Array.isArray(x)) { const a = []; seen.set(x, a); for (let i = 0; i < x.length; i++) a.push(go(x[i])); return a; }
    const o = {};
    seen.set(x, o);
    for (const k of Object.keys(x)) o[k] = go(x[k]);
    return o;
  };
  return go(v);
}
// ---- (Wave 71) Reflect, Proxy (a partial one), WeakRef and FinalizationRegistry (strong),
// Intl (fixed en-US formats), JSON's replacer/indent/reviver, and eval / Function refused.
function @robj(o, f) {
  if (o === null || (typeof o !== "object" && typeof o !== "function")) throw new TypeError("Reflect." + f + " called on non-object");
  return o;
}
var Reflect = {
  apply: (f, t, a) => { if (typeof f !== "function") throw new TypeError("Function.prototype.apply was called on " + f + ", which is not a function"); return f.apply(t, a); },
  construct: (F, a) => { if (typeof F !== "function") throw new TypeError(F + " is not a constructor"); return new F(...a); },
  defineProperty: (o, k, d) => { @robj(o, "defineProperty"); try { Object.defineProperty(o, k, d); return true; } catch (e) { return false; } },
  deleteProperty: (o, k) => { @robj(o, "deleteProperty"); try { return delete o[k]; } catch (e) { return false; } },
  get: (o, k) => @robj(o, "get")[k],
  getOwnPropertyDescriptor: (o, k) => Object.getOwnPropertyDescriptor(@robj(o, "getOwnPropertyDescriptor"), k),
  getPrototypeOf: (o) => Object.getPrototypeOf(@robj(o, "getPrototypeOf")),
  has: (o, k) => k in @robj(o, "has"),
  isExtensible: (o) => Object.isExtensible(@robj(o, "isExtensible")),
  ownKeys: (o) => Object.getOwnPropertyNames(@robj(o, "ownKeys")),
  preventExtensions: (o) => { Object.preventExtensions(@robj(o, "preventExtensions")); return true; },
  set: (o, k, v) => { @robj(o, "set"); try { o[k] = v; return true; } catch (e) { return false; } },
  setPrototypeOf: (o, p) => { @robj(o, "setPrototypeOf"); try { Object.setPrototypeOf(o, p); return true; } catch (e) { return false; } },
};
// A Proxy of a function calls the `apply` trap; of an object, it is a new object with an accessor
// for each own property the target has when the proxy is made, which calls the `get` and `set`
// traps. Not trapped: properties added later, `has`, `deleteProperty`, `ownKeys`, `construct`.
class Proxy {
  constructor(target, handler) {
    if (target === null || (typeof target !== "object" && typeof target !== "function") || handler === null || typeof handler !== "object") {
      throw new TypeError("Cannot create proxy with a non-object as target or handler");
    }
    if (typeof target === "function") {
      return function (...a) { return typeof handler.apply === "function" ? handler.apply(target, this, a) : target.apply(this, a); };
    }
    const p = Array.isArray(target) ? [] : Object.create(Object.getPrototypeOf(target));
    for (const k of Object.getOwnPropertyNames(target)) {
      if (Array.isArray(target) && k === "length") continue;
      Object.defineProperty(p, k, {
        get: () => typeof handler.get === "function" ? handler.get(target, k, p) : target[k],
        set: (v) => { if (typeof handler.set === "function") handler.set(target, k, v, p); else target[k] = v; },
        enumerable: true, configurable: true,
      });
    }
    return p;
  }
}
class WeakRef {
  constructor(t) { this["@t"] = @objkey(t); }
  deref() { return this["@t"]; }
}
class FinalizationRegistry {
  constructor(f) { if (typeof f !== "function") throw new TypeError("FinalizationRegistry: cleanup must be callable"); }
  register(t) { @objkey(t); }
  unregister(t) { return false; }
}
class EvalError extends Error {}
Object.defineProperty(EvalError.prototype, "name", { value: "EvalError", writable: true, configurable: true });
function @noeval() { throw new EvalError("Code generation from strings is not supported"); }
function eval(s) {
  if (typeof s !== "string") return s;
  const t = s.trim();
  if (t === "this" || t === "this;") return globalThis;
  return @noeval();
}
function Function(...a) {
  const body = a.length === 0 ? "" : String(a[a.length - 1]).trim();
  if (body === "") return function () {};
  if (/^return\s*\(?\s*this\s*\)?\s*;?$/.test(body)) return function () { return globalThis; };
  return @noeval();
}
// ---- Intl: en-US only, fixed formats (dates in UTC, the engine's only time zone).
function @group(s) {
  let out = "";
  for (let i = 0; i < s.length; i++) { if (i > 0 && (s.length - i) % 3 === 0) out += ","; out += s[i]; }
  return out;
}
function @fmtnum(x, min, max, grouping) {
  x = Number(x);
  if (x !== x) return "NaN";
  if (x === Infinity) return "\u221E";
  if (x === -Infinity) return "-\u221E";
  const neg = x < 0 || (x === 0 && 1 / x < 0);
  const s = Math.abs(x).toFixed(max);
  const dot = s.indexOf(".");
  let i = dot < 0 ? s : s.slice(0, dot);
  let f = dot < 0 ? "" : s.slice(dot + 1);
  while (f.length > min && f[f.length - 1] === "0") f = f.slice(0, -1);
  return (neg ? "-" : "") + (grouping ? @group(i) : i) + (f.length > 0 ? "." + f : "");
}
class @NumberFormat {
  constructor(locale, o) {
    o = o === undefined ? {} : o;
    const style = o.style === undefined ? "decimal" : o.style;
    const dmin = style === "currency" ? 2 : 0, dmax = style === "currency" ? 2 : style === "percent" ? 0 : 3;
    this["@o"] = { locale: "en-US", numberingSystem: "latn", style: style, currency: o.currency, useGrouping: o.useGrouping !== false,
      minimumFractionDigits: o.minimumFractionDigits === undefined ? Math.min(dmin, o.maximumFractionDigits === undefined ? dmin : o.maximumFractionDigits) : o.minimumFractionDigits,
      maximumFractionDigits: o.maximumFractionDigits === undefined ? Math.max(dmax, o.minimumFractionDigits === undefined ? 0 : o.minimumFractionDigits) : o.maximumFractionDigits };
  }
  format(x) {
    const o = this["@o"];
    if (o.style === "percent") return @fmtnum(Number(x) * 100, o.minimumFractionDigits, o.maximumFractionDigits, o.useGrouping) + "%";
    const t = @fmtnum(x, o.minimumFractionDigits, o.maximumFractionDigits, o.useGrouping);
    if (o.style === "currency") {
      const sym = o.currency === undefined || o.currency.toUpperCase() === "USD" ? "$" : o.currency.toUpperCase() + "\u00A0";
      return t[0] === "-" ? "-" + sym + t.slice(1) : sym + t;
    }
    return t;
  }
  resolvedOptions() { return Object.assign({}, this["@o"]); }
}
function @hm(d, secs) {
  const h = d.getUTCHours(), h12 = h % 12 === 0 ? 12 : h % 12;
  return h12 + ":" + @pad(d.getUTCMinutes(), 2) + (secs ? ":" + @pad(d.getUTCSeconds(), 2) : "") + (h < 12 ? " AM" : " PM");
}
class @DateTimeFormat {
  constructor(locale, o) {
    o = o === undefined ? {} : o;
    const t = o.hour !== undefined || o.minute !== undefined || o.timeStyle !== undefined;
    const d = o.year !== undefined || o.month !== undefined || o.day !== undefined || o.dateStyle !== undefined || !t;
    this["@o"] = { locale: "en-US", calendar: "gregory", numberingSystem: "latn", timeZone: "UTC", date: d, time: t, secs: o.second !== undefined || o.timeStyle === "medium" };
  }
  format(x) {
    const v = x === undefined ? new @Date() : new @Date(x);
    if (v.getTime() !== v.getTime()) throw new RangeError("Invalid time value");
    const o = this["@o"];
    const ds = (v.getUTCMonth() + 1) + "/" + v.getUTCDate() + "/" + v.getUTCFullYear();
    return o.date && o.time ? ds + ", " + @hm(v, o.secs) : o.time ? @hm(v, o.secs) : ds;
  }
  resolvedOptions() { return { locale: "en-US", calendar: "gregory", numberingSystem: "latn", timeZone: "UTC" }; }
}
class @Collator {
  compare(a, b) { return String(a).localeCompare(String(b)); }
  resolvedOptions() { return { locale: "en-US", usage: "sort", sensitivity: "variant" }; }
}
class @PluralRules {
  select(n) { return Number(n) === 1 ? "one" : "other"; }
}
var Intl = { NumberFormat: @NumberFormat, DateTimeFormat: @DateTimeFormat, Collator: @Collator, PluralRules: @PluralRules,
  getCanonicalLocales: (l) => ["en-US"] };
@Date.prototype.toLocaleDateString = function () { return new @DateTimeFormat().format(this); };
@Date.prototype.toLocaleTimeString = function () { return new @DateTimeFormat("en-US", { hour: "numeric", second: "numeric" }).format(this); };
@Date.prototype.toLocaleString = function () { return new @DateTimeFormat("en-US", { year: "numeric", hour: "numeric", second: "numeric" }).format(this); };
// ---- JSON.stringify's replacer and indent, JSON.parse's reviver (the engine's JSON does the
// rest: called directly when they are not given).
var @jsonS = JSON.stringify, @jsonP = JSON.parse;
function @jsonWalk(h, k, rev) {
  const v = h[k];
  if (v !== null && typeof v === "object") {
    for (const j of Array.isArray(v) ? v.map((x, i) => String(i)) : Object.keys(v)) {
      const n = @jsonWalk(v, j, rev);
      if (n === undefined) delete v[j]; else v[j] = n;
    }
  }
  return rev.call(h, k, v);
}
function @jsonStr(h, k, rep, keep, gap, ind) {
  let v = h[k];
  if (v !== null && (typeof v === "object" || typeof v === "function") && typeof v.toJSON === "function") v = v.toJSON(k);
  if (rep !== undefined) v = rep.call(h, k, v);
  if (v === null || typeof v !== "object") return @jsonS(v);
  const inner = ind + gap;
  const sep = gap === "" ? "," : ",\n" + inner;
  const open = gap === "" ? "" : "\n" + inner;
  const close = gap === "" ? "" : "\n" + ind;
  if (Array.isArray(v)) {
    if (v.length === 0) return "[]";
    const parts = [];
    for (let i = 0; i < v.length; i++) { const s = @jsonStr(v, String(i), rep, keep, gap, inner); parts.push(s === undefined ? "null" : s); }
    return "[" + open + parts.join(sep) + close + "]";
  }
  const parts = [];
  for (const j of keep === undefined ? Object.keys(v) : keep) {
    if (keep !== undefined && !Object.prototype.hasOwnProperty.call(v, j)) continue;
    const s = @jsonStr(v, j, rep, keep, gap, inner);
    if (s !== undefined) parts.push(@jsonS(j) + (gap === "" ? ":" : ": ") + s);
  }
  if (parts.length === 0) return "{}";
  return "{" + open + parts.join(sep) + close + "}";
}
var JSON = {
  parse: (s, rev) => {
    const v = @jsonP(s);
    return typeof rev === "function" ? @jsonWalk({ "": v }, "", rev) : v;
  },
  stringify: (v, rep, sp) => {
    const f = typeof rep === "function" ? rep : undefined;
    const keep = Array.isArray(rep) ? rep.filter((x) => typeof x === "string" || typeof x === "number").map(String) : undefined;
    let gap = typeof sp === "number" ? " ".repeat(Math.max(0, Math.min(10, Math.trunc(sp)))) : typeof sp === "string" ? sp.slice(0, 10) : "";
    if (f === undefined && keep === undefined && gap === "") return @jsonS(v);
    return @jsonStr({ "": v }, "", f, keep, gap, "");
  },
};
