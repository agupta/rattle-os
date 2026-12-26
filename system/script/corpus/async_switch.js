// await inside a switch's clauses (wave 43): fall-through, break, default, continue in a loop.
const tick = (v) => new Promise((r) => queueMicrotask(() => r(v)));
async function kind(x) {
  const out = [];
  switch (x) {
    case 1:
      out.push("one", await tick("a"));
    case 2:
      out.push("two");
      break;
    default:
      out.push("other", await tick(x));
    case 3:
      out.push("three");
  }
  out.push("end");
  return out.join(" ");
}
async function loop() {
  const seen = [];
  for (let i = 0; i < 5; i++) {
    switch (i % 3) {
      case 0:
        await tick();
        if (i === 3) continue;
        seen.push("z" + i);
        break;
      case 1:
        seen.push("o" + (await tick(i)));
        break;
      default:
        seen.push("d" + i);
    }
    seen.push("|");
  }
  return seen.join("");
}
async function ret(x) {
  switch (x) {
    case "a": return await tick("A");
    case "b": { const y = await tick("B"); return y + y; }
  }
  return "none";
}
(async () => {
  console.log(await kind(1));
  console.log(await kind(2));
  console.log(await kind(3));
  console.log(await kind(9));
  console.log(await loop());
  console.log(await ret("a"), await ret("b"), await ret("c"));
})();
