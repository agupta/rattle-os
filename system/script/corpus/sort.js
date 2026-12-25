function qsort(xs) {
  if (xs.length <= 1) return xs;
  const p = xs[0];
  const rest = xs.slice(1);
  return qsort(rest.filter(x => x < p)).concat([p], qsort(rest.filter(x => x >= p)));
}
console.log(qsort([5, 3, 8, 1, 9, 2, 7]).join(" "));
function bubble(a) {
  const b = a.slice();
  for (let i = 0; i < b.length; i++)
    for (let j = 0; j + 1 < b.length - i; j++)
      if (b[j] > b[j + 1]) { const t = b[j]; b[j] = b[j + 1]; b[j + 1] = t; }
  return b;
}
console.log(bubble([4, 2, 5, 1, 3]).join(","), bubble(["pear", "apple", "fig"]).join(","));
function primes(n) { const out = []; for (let i = 2; out.length < n; i++) { let ok = true; for (const p of out) { if (p * p > i) break; if (i % p === 0) { ok = false; break; } } if (ok) out.push(i); } return out; }
console.log(primes(15).join());
function gcd(a, b) { while (b) { const t = b; b = a % b; a = t; } return a; }
console.log(gcd(1071, 462), gcd(17, 5));
