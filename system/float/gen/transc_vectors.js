// Test vectors for the float crate's elementary functions: inputs and node's results, as bits.
const buf = new DataView(new ArrayBuffer(8));
const bits = x => { buf.setFloat64(0, x); return buf.getBigUint64(0); };
const fromBits = b => { buf.setBigUint64(0, b); return buf.getFloat64(0); };
let s = 0x9E3779B97F4A7C15n;
const M = (1n << 64n) - 1n;
function next() { s ^= s >> 12n; s ^= (s << 25n) & M; s ^= s >> 27n; return (s * 0x2545F4914F6CDD1Dn) & M; }
function rnd(lo, hi) { return lo + Number(next() >> 11n) / 2 ** 53 * (hi - lo); }
const specials = [0, -0, Infinity, -Infinity, NaN, 1, -1, 2, 0.5, -0.5, 3, -3, 10, 1e-310, 5e-324, 1.7976931348623157e308, 1e300, 1e-300, Math.PI, Math.PI / 2, -Math.PI, 1e22, 0.1, 100, 1000, 8, 27, -27, 0.75, 1.5, 2.5, -2.5, 9007199254740993, 1 + 2 ** -52, 1 - 2 ** -53];
function inputs1(lo, hi, n) {
  const xs = specials.slice();
  for (let i = 0; i < n; i++) xs.push(rnd(lo, hi));
  for (let i = 0; i < n / 4; i++) xs.push(fromBits(next()));
  return xs;
}
const out = [];
const one = (name, f, xs) => { for (const x of xs) out.push(`(${name}, 0x${bits(x).toString(16)}, 0, 0x${bits(f(x)).toString(16)})`); };
const two = (name, f, xs, ys) => { for (const x of xs) for (const y of ys) out.push(`(${name}, 0x${bits(x).toString(16)}, 0x${bits(y).toString(16)}, 0x${bits(f(x, y)).toString(16)})`); };
one(1, Math.exp, inputs1(-750, 750, 200));
one(2, Math.log, inputs1(0, 1e6, 200));
one(3, Math.log2, inputs1(0, 1e6, 200));
one(4, Math.log10, inputs1(0, 1e6, 200));
one(5, Math.sin, inputs1(-1e4, 1e4, 200));
one(6, Math.cos, inputs1(-1e4, 1e4, 200));
one(7, Math.tan, inputs1(-10, 10, 200));
one(8, Math.atan, inputs1(-50, 50, 200));
one(9, Math.cbrt, inputs1(-1e6, 1e6, 200));
const py = specials.slice(0, 24).concat([0.5, 2, 3, -2, 1/3, 100, -100, 1e-5, 2 ** 31, 0.1]);
two(10, Math.pow, specials.concat(inputs1(-20, 20, 10).slice(specials.length)), py);
two(11, Math.atan2, specials.slice(0, 16).concat(inputs1(-5, 5, 8).slice(specials.length)), specials.slice(0, 16).concat(inputs1(-5, 5, 8).slice(specials.length)));
two(12, (a, b) => Math.hypot(a, b), specials.slice(0, 16).concat(inputs1(-1e3, 1e3, 8).slice(specials.length)), specials.slice(0, 16).concat(inputs1(-1e3, 1e3, 8).slice(specials.length)));
console.log(`//! Vectors for src/transc.rt: (function, x, y, node's result), as bits. Made by\n//! gen/transc_vectors.js under node (Math.exp …): 1 exp, 2 log, 3 log2, 4 log10, 5 sin, 6 cos,\n//! 7 tan, 8 atan, 9 cbrt, 10 pow, 11 atan2, 12 hypot.\n\npub const TRANSC: [(u64, u64, u64, u64); ${out.length}] = [\n    ${out.join(",\n    ")},\n];`);
