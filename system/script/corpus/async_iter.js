"use strict";
// Wave 49: async generators, `for await`, `await` in a switch's case tests, destructuring of
// strings and other iterables with a rest element.
const log = [];
const out = (...xs) => console.log(...xs);

async function* count(n) {
  for (let i = 0; i < n; i++) {
    await null;
    yield i;
  }
  return "end";
}
async function* mixed() {
  const x = yield 1;
  log.push("got " + x);
  try {
    yield Promise.resolve(2);
    yield 3;
  } finally {
    log.push("cleanup");
  }
}
const sleep = (v) => Promise.resolve(v).then((x) => x);
class Box {
  constructor(xs) { this.xs = xs; }
  async *[Symbol.asyncIterator]() { for (const x of this.xs) yield await sleep(x * 10); }
}
const obj = { async *items() { yield "a"; yield "b"; } };

async function main() {
  // (Names that functions declared in an async function use are declared before its first
  // `await`: README, departures.)
  let order = [];
  async function k(v) { order.push(v); return v; }
  async function which(x) {
    switch (x) {
      case await k("a"): order.push("A");
      case await k("b"): order.push("B"); break;
      case await k("c"): order.push("C");
    }
    return order.join("");
  }
  const g = count(3);
  out(typeof g.next, typeof g.throw, typeof g.return);
  const p = g.next();
  out(p instanceof Promise);
  out(JSON.stringify(await p), JSON.stringify(await g.next()), JSON.stringify(await g.next()));
  out(JSON.stringify(await g.next()), JSON.stringify(await g.next()));

  // Queued requests are answered in order.
  const q = count(2);
  const rs = await Promise.all([q.next(), q.next(), q.next(), q.next()]);
  out(rs.map((r) => r.value + "/" + r.done).join(" "));

  const m = mixed();
  out((await m.next("ignored")).value, (await m.next("x")).value, log.join());
  out(JSON.stringify(await m.return(9)), log.join());
  out(JSON.stringify(await m.next()));

  const t = mixed();
  await t.next();
  try { await t.throw(new Error("thrown in")); } catch (e) { out("caught", e.message); }
  out(JSON.stringify(await t.next()));

  let sum = 0;
  for await (const v of count(4)) sum += v;
  out("sum", sum);
  for await (const v of [sleep(1), 2, Promise.resolve(3)]) out("v", v);
  for await (const x of new Box([3, 1, 2])) out("box", x);
  for await (const s of obj.items()) out("item", s);
  let last;
  for await (last of count(2)) {}
  out("last", last);
  for await (const [a, b] of [[1, 2], [3, 4]]) out("pair", a + b);
  outer: for await (const i of count(5)) {
    for (const j of [0, 1]) {
      if (i === 1) continue outer;
      if (i === 3) break outer;
      out("ij", i, j);
    }
  }

  async function* fails() { yield 1; throw new TypeError("bad"); }
  try { for await (const v of fails()) out("f", v); } catch (e) { out(e instanceof TypeError, e.message); }

  // `await` in case tests.
  async function pick(x) {
    switch (x) {
      case await sleep(1): return "one";
      case await sleep(2): return "two";
      default: return "other";
    }
  }
  out(await pick(1), await pick(2), await pick(3));
  out(await which("a"));
  order = [];
  out(await which("c"));
  order = [];
  out(await which("z"));

  async function* agen2() { const v = await sleep(5); yield v + 1; return v; }
  const it = agen2();
  out(JSON.stringify(await it.next()), JSON.stringify(await it.next()));
  out(typeof it[Symbol.asyncIterator], it[Symbol.asyncIterator]() === it);
}

// Destructuring of strings and iterables.
const [c1, c2, ...cr] = "hello";
out(c1, c2, cr.length, cr.join(""));
const [x, ...ys] = new Set([1, 2, 3]);
out(x, ys.join());
function* gen() { yield 1; yield 2; yield 3; }
const [p1, , p3] = gen();
out(p1, p3);
let m1, m2;
[m1, ...m2] = "ab";
out(m1, m2.length, m2[0]);
function f([h, ...t]) { return h + t.length; }
out(f("xyz"));
const [[k1, v1], ...rest] = new Map([["a", 1], ["b", 2]]);
out(k1, v1, rest.length, rest[0].join());
const [e1 = "d", e2 = "e"] = "x";
out(e1, e2);
try { const [z] = 5; out(z); } catch (e) { out(e instanceof TypeError); }
try { const [z] = {}; out(z); } catch (e) { out(e instanceof TypeError); }
const { length } = [..."abc"];
out(length);

main().then(() => out("done"), (e) => out("failed", String(e), e.stack));
