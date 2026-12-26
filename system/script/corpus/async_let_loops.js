// A binding per iteration for `for (let …)` in async functions and generators (wave 43).
const tick = (v) => new Promise((r) => queueMicrotask(() => r(v)));
async function closures() {
  const fs = [];
  for (let i = 0; i < 3; i++) {
    await tick();
    fs.push(() => i);
  }
  return fs.map((f) => f()).join(",");
}
async function two() {
  const fs = [];
  for (let i = 0, j = 10; i < 3; i++, j--) {
    fs.push(() => i + ":" + j);
    await tick();
  }
  return fs.map((f) => f()).join(" ");
}
async function cont() {
  const fs = [];
  for (let i = 0; i < 6; i++) {
    if (i % 2) continue;
    await tick();
    if (i > 3) break;
    fs.push(() => i);
  }
  return fs.map((f) => f()).join(",");
}
async function mutate() {
  const fs = [];
  for (let i = 0; i < 6; i++) {
    fs.push(() => i);
    await tick();
    i++;
  }
  return fs.map((f) => f()).join(",");
}
function* gen() {
  const fs = [];
  for (let i = 0; i < 3; i++) {
    yield i;
    fs.push(() => i * 10);
  }
  yield fs.map((f) => f()).join(",");
}
(async () => {
  console.log(await closures());
  console.log(await two());
  console.log(await cont());
  console.log(await mutate());
  console.log([...gen()].join(" "));
})();
