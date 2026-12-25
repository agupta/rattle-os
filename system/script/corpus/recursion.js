function ack(m, n) { return m === 0 ? n + 1 : n === 0 ? ack(m - 1, 1) : ack(m - 1, ack(m, n - 1)); }
console.log(ack(2, 3));
function hanoi(n, a, b, c, moves) { if (n === 0) return moves; hanoi(n - 1, a, c, b, moves); moves.push(a + c); return hanoi(n - 1, b, a, c, moves); }
console.log(hanoi(4, "A", "B", "C", []).length);
const memo = {};
function fibm(n) { if (n < 2) return n; if (memo[n] !== undefined) return memo[n]; return memo[n] = fibm(n - 1) + fibm(n - 2); }
console.log(fibm(70));
function depth(n) { return n === 0 ? 0 : 1 + depth(n - 1); }
console.log(depth(200));
const isEven = n => n === 0 ? true : isOdd(n - 1); const isOdd = n => n === 0 ? false : isEven(n - 1);
console.log(isEven(50), isOdd(7));
