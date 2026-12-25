// A small inventory report.
const items = [
  { name: "widget", price: 250, qty: 4 },
  { name: "gadget", price: 1299, qty: 1 },
  { name: "doohickey", price: 75, qty: 12 },
];
function money(cents) {
  const whole = (cents - cents % 100) / 100;
  const rest = cents % 100;
  return "$" + whole + "." + (rest < 10 ? "0" + rest : rest);
}
let total = 0;
for (const it of items) {
  const line = it.price * it.qty;
  total += line;
  console.log(it.name.padEndLike ? "" : it.name, it.qty, money(line));
}
console.log("total", money(total));
const byQty = items.slice().filter(i => i.qty > 1).map(i => i.name);
console.log(byQty.join(", "));
// Word frequencies.
const text = "the quick brown fox jumps over the lazy dog the end";
const freq = {};
for (const w of text.split(" ")) freq[w] = freq[w] ? freq[w] + 1 : 1;
const keys = Object.keys(freq);
let best = keys[0];
for (const k of keys) if (freq[k] > freq[best]) best = k;
console.log(best, freq[best], keys.length);
// FizzBuzz.
let fb = [];
for (let i = 1; i <= 15; i++) fb.push(i % 15 === 0 ? "FizzBuzz" : i % 3 === 0 ? "Fizz" : i % 5 === 0 ? "Buzz" : String(i));
console.log(fb.join(" "));
// A stack machine.
function run(code) {
  const stack = [];
  for (const tok of code.split(" ")) {
    if (tok === "+") stack.push(stack.pop() + stack.pop());
    else if (tok === "*") stack.push(stack.pop() * stack.pop());
    else if (tok === "-") { const b = stack.pop(); stack.push(stack.pop() - b); }
    else stack.push(parseInt(tok));
  }
  return stack.pop();
}
console.log(run("2 3 + 4 *"), run("10 4 - 3 -"));
