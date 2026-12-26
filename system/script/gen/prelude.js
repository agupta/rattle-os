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

// Symbols (wave 43) are strings that start with U+E000 (no source text can write one):
// `typeof` gives "symbol" and `Object.keys`, `for … in`, `Object.entries`/`values` and
// `JSON.stringify` skip properties keyed by one. `Symbol(d)` is a new one each call;
// `Symbol.for(k)` the same for the same k; the well-known ones are fixed.
var @symbols = 0;
function Symbol(d) {
  @symbols++;
  return "@sym " + @symbols + " " + (d === undefined ? "" : "" + d);
}
Symbol.iterator = "@iterator";
Symbol.asyncIterator = "@asyncIterator";
Symbol.hasInstance = "@hasInstance";
Symbol.toPrimitive = "@toPrimitive";
Symbol.toStringTag = "@toStringTag";
Symbol.for = function (k) { return "@for " + k; };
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
    let i = 0;
    return {next: () => i < v.length ? {value: v[i++], done: false} : {value: undefined, done: true}};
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
