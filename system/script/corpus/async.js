// async functions and await (the parser's continuation transform, src/cps.rt), against node.
const out = [];
const log = (...a) => out.push(a.join(" "));
async function f(x) { log("f start", x); const y = await x; log("f got", y); return y * 2; }
async function g() {
  let total = 0;
  for (let i = 0; i < 3; i++) { total += await f(i); log("loop", i, total); }
  try { await Promise.reject(new Error("bad")); log("never"); }
  catch (e) { log("caught", e.message); }
  finally { log("finally"); }
  let k = 0;
  while (true) { k++; if (k > 2) break; await null; if (k === 1) continue; log("k", k); }
  do { k--; await 0; } while (k > 0);
  log("k end", k);
  const o = { a: await 1, b: [await 2, await 3], [await "c"]: 4 };
  log(JSON.stringify(o));
  log((await 1) + (await 2) * (await 3));
  log(await 0 || await "or", await 1 && await "and", await null ?? "nn", (await true) ? await "yes" : await "no");
  return total;
}
g().then(v => log("g ->", v));
const arrow = async x => (await x) + 1;
const arrow2 = async (a, b) => { const s = await a; return s + await b; };
arrow(1).then(v => log("arrow", v));
arrow2(2, Promise.resolve(3)).then(v => log("arrow2", v));
const obj = { async m(v) { return await v; }, n: async function () { throw new TypeError("thrown"); } };
obj.m("method").then(v => log(v));
obj.n().catch(e => log("rejected", e.name));
class C { constructor() { this.v = 5; } async get() { await null; return this.v; } }
new C().get().then(v => log("class", v));
async function early() { log("early sync"); return 1; }
early().then(v => log("early", v));
log("sync end");
async function nested() {
  for (const x of [1, 2, 3]) {
    try {
      if (x === 2) throw x;
      await x;
      log("of", x);
    } catch (e) {
      log("of caught", e);
      continue;
    } finally {
      log("of fin", x);
    }
    if (x === 3) break;
  }
  try { return await "ret"; } finally { log("ret fin"); }
}
nested().then(v => log("nested", v));
async function thrower() { await null; null.x; }
thrower().catch(e => log("thrower", e.name));
async function sw(v) { switch (await v) { case 1: return "one"; default: return "other"; } }
sw(1).then(v => log("sw", v));
async function rec(n) { return n === 0 ? 0 : 1 + await rec(n - 1); }
rec(20).then(v => log("rec", v));
async function many() { let s = 0; for (let i = 0; i < 100; i++) s += await i; return s; }
many().then(v => log("many", v));
setTimeoutish();
function setTimeoutish() {
  Promise.resolve().then(() => {}).then(() => {}).then(() => {}).then(() => {}).then(() => {}).then(() => {}).then(() => {})
    .then(() => {}).then(() => {}).then(() => {}).then(() => {}).then(() => {}).then(() => {}).then(() => {}).then(() => {});
}
let ticks = 0;
const tick = () => { ticks++; if (ticks < 1000) queueMicrotask(tick); else console.log(out.join("\n")); };
queueMicrotask(tick);
