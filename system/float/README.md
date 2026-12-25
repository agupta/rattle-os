# float: IEEE 754 doubles as functions on their bits

A pure crate: IEEE 754 binary64 ("double") arithmetic done on integers, with no built-in floating
point. A double is its 64 bits (`F64 { bits: u64 }`). Every operation below except `parse` and
`print` is a total function proved equal (`≡`) to a specification in `specs/Ieee.antt`: take the
exact rational result of the operation and round it once, to nearest with ties to even, with
subnormals, overflow to infinity and signed zeros, and spell out the IEEE / ECMAScript special
cases (NaN, infinities, zeros). A NaN result is always the canonical quiet NaN 0x7FF8000000000000.
`parse` and `print` (ECMAScript StringToNumber and Number::toString) are total but only tested.

The crate is `#![total]`: the build proves every function ends and never panics on any input.
No `unsafe`, axioms, `#[unconfined]` or unproved goals. It depends on `//rsa` for `BigUint`
(arbitrary-size naturals whose operations are proved equal to those on ℕ), used only by `parse`
and `print`.

`tools/rbuild build //float/...` checks everything; `tools/rbuild test //float:all` runs the tests.

## API

```rattle
pub struct F64 { pub bits: u64 }
pub const TOP: u64; pub const INF: u64; pub const NAN: u64;    // sign bit, +Infinity, the NaN

pub fn add(a: F64, b: F64) -> F64;  pub fn sub(a: F64, b: F64) -> F64;
pub fn mul(a: F64, b: F64) -> F64;  pub fn div(a: F64, b: F64) -> F64;
pub fn rem(a: F64, b: F64) -> F64;  // ECMAScript % (C fmod): exact, sign of a
pub fn sqrt(a: F64) -> F64;
pub fn neg(a: F64) -> F64;  pub fn abs(a: F64) -> F64;
pub fn lt(a: F64, b: F64) -> bool;  pub fn le(a: F64, b: F64) -> bool;  pub fn eq(a: F64, b: F64) -> bool;
pub fn is_nan(a: F64) -> bool;  pub fn is_finite(a: F64) -> bool;
pub fn trunc(a: F64) -> F64;  pub fn floor(a: F64) -> F64;  pub fn ceil(a: F64) -> F64;
pub fn round(a: F64) -> F64;        // Math.round: nearest, a tie toward +Infinity
pub fn to_int32(a: F64) -> i32;     // ECMAScript ToInt32
pub fn to_uint32(a: F64) -> u32;    // ECMAScript ToUint32
pub fn to_i64(a: F64) -> Option<i64>;  // Some exactly when a is a whole number in i64's range
pub fn from_i64(n: i64) -> F64;  pub fn from_u64(n: u64) -> F64;
pub fn parse(s: &[u8]) -> F64;      // StringToNumber of UTF-8 text
pub fn print(x: F64) -> Vec<u8>;    // Number::toString, ASCII; ≡ specs.print_text x.bits
pub fn fixed(x: F64, f: u64) -> Vec<u8>;  // Number.prototype.toFixed(f), f ≤ 100; tested only

// The elementary functions (src/transc.rt), ECMAScript's Math semantics, special cases exact;
// total, results tested only (within one ulp of node, see "Only tested"):
pub fn pow(x: F64, y: F64) -> F64;  // Number::exponentiate (`**`, Math.pow): 1 ** NaN is NaN
pub fn exp(a: F64) -> F64;  pub fn log(a: F64) -> F64;  pub fn log2(a: F64) -> F64;
pub fn log10(a: F64) -> F64;  pub fn cbrt(a: F64) -> F64;
pub fn sin(a: F64) -> F64;  pub fn cos(a: F64) -> F64;  pub fn tan(a: F64) -> F64;
pub fn atan(a: F64) -> F64;  pub fn atan2(y: F64, x: F64) -> F64;
pub fn hypot(args: &[F64]) -> F64;  // any ±Infinity gives +Infinity, else any NaN gives NaN
```

For a JavaScript engine: `sub` is `add(a, neg(b))`; `a > b` is `lt(b, a)`; `!=` is `!eq`;
`a == b` on Numbers is `eq` (NaN unequal to itself, +0 equal to -0); `Object.is`-style identity
is bit equality except NaN; Math.min/max are not here.

## The specification (`specs/Ieee.antt`)

It is written to be read against IEEE 754-2019 without the code. A finite double is a sign and a
magnitude `mag b` counted in units of 2^-1074 (the least subnormal): `frac` for a subnormal,
`(2^52 + frac) * 2^(field - 1)` otherwise. `round s p q` is the double nearest to (-1)^s · p/q
units: it finds the spacing of doubles at p/q (`log2 (p/q) - 52`, at least the subnormal
spacing), takes `nearest` (round half to even) of p/q at that spacing, and goes to infinity if the
result reaches 2^1024; a zero result keeps the sign s. Then:

- `add`: NaN if either is NaN or for +Infinity + -Infinity; an infinity gives itself; otherwise
  `sum`: the exact sum or difference of magnitudes, rounded, the sign of an exact zero being +0
  unless both are -0 (6.3). `sub a b = add a (neg b)`.
- `mul`: NaN, infinity × zero is NaN, infinities give the infinity of the xor of signs; otherwise
  `round xsign (mag a * mag b) 2^1074`.
- `div`: NaN; ∞/∞ NaN; ∞/finite ∞; finite/∞ zero; 0/0 NaN; x/0 infinity; otherwise
  `round xsign (mag a * 2^1074) (mag b)`.
- `rem` (ECMAScript Number::remainder): NaN for NaN, an infinite dividend or a zero divisor; the
  dividend if the divisor is infinite; otherwise `mag a mod mag b` units with a's sign (always
  exact, so `round` there is exact).
- `sqrt`: NaN for NaN and anything below zero (-Infinity included); ±0 and +Infinity give
  themselves; otherwise `sqrt_value`: with N = 4 · mag b · 2^1074 and t = `isqrt N`,
  `round false (2t + δ) 4`, δ = 0 if t·t = N else 1. The comment there explains why rounding that
  rational is rounding √x (all rounding boundaries are multiples of half a unit, and (2t+δ)/4 lies
  in the same half-unit interval as √x). `isqrt` is defined by `root` (two bits at a time);
  `proofs/Sqrt.antt` proves `isqrt-spec`: isqrt n · isqrt n ≤ n < (isqrt n + 1)².
- `lt`, `le`, `eq`: false with a NaN; -0 and +0 equal; otherwise by sign and magnitude (`below`,
  `level`).
- `neg`, `abs`: flip / clear the sign bit (NaN included, IEEE 5.5.1).
- `trunc`, `floor`, `ceil`, `round_half_up` (Math.round): NaN gives NaN, infinities themselves;
  otherwise the whole number of ones (2^1074 units) toward zero / -∞ / +∞ / nearest with ties up,
  with the operand's sign (so Math.floor(-0) = -0, Math.ceil(-0.5) = -0, Math.round(-0.4) = -0).
- `to_uint32`: 0 for NaN and infinities, else the whole part toward zero modulo 2^32 (of the
  signed value); `to_int32`: that less 2^32 when at least 2^31.
- `to_i64`: `Some (signed …)` exactly when finite, whole and in [-2^63, 2^63); -0 gives 0.
- `from_int z = round (z < 0) (|z| · 2^1074) 1`, `from_nat`.

## What is proved

Each public function's clause `result.bits ≡ specs.X a.bits …` (or `result ≡ …`). The code
computes with `Algo` mirrors (`specs/Algo.antt`, each step proved by the default tactic), and the
theorem that the mirror is the spec is in `proofs/`:

| function | clause | theorem (file) |
|---|---|---|
| `lt`, `eq`, `le`, `neg`, `abs`, `is_nan`, `is_finite` | `result ≡ specs.lt a.bits b.bits` etc. | default tactic |
| rounding step `pack` | `pack s n w st ≡ round s p q` when n = ⌊p·2^2048/(q·2^w)⌋ and st = inexact | `pack-round`, `pack-at` (Pack) |
| `add`, `sub` | `≡ specs.add`, `≡ specs.sub` | `add-ok` (Add) |
| `mul`, `div` | `≡ specs.mul`, `≡ specs.div` | `mul-ok`, `div-ok` (Mul) |
| `rem` | `≡ specs.rem` | `rem-ok`, `rem_fin-ok`, loop `shl_mod` (Conv, Answers) |
| `sqrt` | `≡ specs.sqrt` | `sqrt-ok`, `sqrt_fin-ok`, `isqrt-scale`, `isqrt-exact`, `square-down`, `root-57` (Sqrt) |
| `trunc`, `floor`, `ceil`, `round` | `≡ specs.trunc` / `floor` / `ceil` / `round_half_up` | `trunc-ok`, `floor-ok`, `ceil-ok`, `round-ok` (Conv) |
| `to_uint32`, `to_int32` | `≡ specs.to_uint32`, `≡ specs.to_int32` | `uint32-ok` (Conv) |
| `to_i64` | `≡ specs.to_i64` | `i64-ok` (Conv) |
| `from_i64`, `from_u64` | `≡ specs.from_int n`, `≡ specs.from_nat n` | `from-int-ok`, `from-nat-ok` (Conv) |

Also `round-self` (a finite pattern rounds to itself) and `isqrt-spec`. All of it for every
input.

`print` has the clause `result ≡ specs.print_text x.bits` (`src/show.rt`, `specs/Show.antt`):
`print_text` writes out the algorithm `print` follows (exact integers: the decimal exponent, the
fewest digits whose value rounds back to x, the nearer candidate, ECMAScript's layout), so that a
user of the crate (the script engine) can state what it gets. It is not a first-principles
specification of Number::toString: that `print_text` is Number::toString is tested only (below).
The loops are recursions on a count, each with a clause against its spec (`quot_go`, `est`,
`search`, `strip`, `dec`, `zeros`, `layout`, …); the specs with a literal count (`quot`, `dec19`,
`est6`, `search17`, `strip20`) are `unfoldable` so that callers do not unfold them; hand answers in
`proofs/ShowAnswers.antt`, lemmas in `proofs/Show.antt`, the rule set `show-default_tactic`.
`big n ≡ n`, `bpow b k ≡ b ^ k`, `quot n d bits ≡ specs.quot n d bits` are reusable. `parse` only
that it ends and never panics.

Mutation checks (each made `tools/rbuild build //float` fail; restored after):
`lt` both-negative case (code and `lt_bits`); `pack-round`: ties to odd in `round_bits` and the
code; `add-ok`: the far subtraction without the sticky borrow (Algo and code); `mul-ok`: exponent
bias 974 → 975 (Algo and code); `div-ok`: sticky dropped (Algo and code); `rem-ok`: result
exponent + 1 (Algo and code); `sqrt-ok`: scale `- 31` → `- 30` (Algo and code); the `isqrt` loop
`<=` → `<`; `floor-ok`: floor of negatives toward zero (Algo and code); `uint32-ok`: 2^31 for
2^32 in the negative case; `i64-ok`: range bound 10 → 11 (Algo and code); `from-int-ok`: scale
3122 → 3121; `round-ok`: Math.round ties away from zero for negatives (Algo and code).
Test-only mutations of `parse`/`print`: `parse` with its sticky bit dropped fails the tests; two
survived: `print`'s tie rule between two equally near candidates (even → odd), which I believe
cannot be reached (a double is never exactly halfway between two candidates that are both in its
round-trip interval at the first digit count that has one; a search found no case, not proved),
and an off-by-one in `print`'s first estimate of the decimal exponent, which a correction loop
absorbs (an equivalent mutant).

## Only tested

- `fixed` (toFixed: the integer nearest x * 10^f on big integers, a tie to the larger, digits
  and point): total, results tested only, through the script crate's corpus against node
  (`system/script/corpus/math_more.js`).
- `parse` and `print`. Not proved: their results. Tests (`src/text_tests.rt`, vectors from
  `gen/gen_text.py`): print of 61 directed doubles equals node's `String(x)`; 3000 random doubles:
  print's bytes match node (checksum) and `parse(print(x))` gives x back (NaN gives NaN, -0 gives
  +0 since `print` writes "0"); 87 directed strings (white space of every kind, signs,
  `Infinity`, hex/octal/binary, malformed literals, huge exponents, exact halfway cases, a
  768-digit tie and one just past it, 400-digit inputs) equal node's `Number(s)`; 3000 random
  decimal literals (up to 400 digits, exponents ±350) equal Python's correctly rounded `float(s)`,
  which agrees with node on all of them.
  A larger sweep (run once with other seeds, not checked in): 4 × 5000 random doubles printed and
  read back and 4 × 5000 + 20000 random literals parsed, all equal to the references.
- That the specs mean IEEE / ECMAScript: arithmetic, conversions, rem and sqrt are checked
  against the hardware via Python (`gen/model.py`, `math.fmod`, `math.sqrt`, `fractions` for the
  whole-number functions; cross-checked against node's Math.round/floor/ceil/trunc, `|0`, `>>>0`
  by `gen/node_check.py`): a 33-operand directed table for each binary operation (all pairs) and
  48 operands for the unary ones, plus FNV checksums of 200000 random pairs per operation.

- The elementary functions (`src/transc.rt`): proved total only (every operation wrapping or
  guarded, every loop a bounded `for`). Each special case of ECMAScript's tables (NaN, ±0,
  ±Infinity, negative bases, `(-1) ** ±Infinity`, `atan2`'s sixteen signed-zero/infinity cases,
  `hypot`'s Infinity-beats-NaN) is handled before any arithmetic. The rest is computed in fixed
  point with 120 fractional bits (log by 2·atanh, exp by its series after k·ln 2, pow as
  exp(y·log|x|), cbrt as exp(log|x|/3), hypot as max · exp(log Σ(xᵢ/max)² / 2), sin/cos/tan after
  Payne–Hanek reduction with 1280 bits of 2/π, atan after 1/x and π/6 reductions), then rounded
  once by `pack`. Tests (`src/transc_tests.rt`, 5549 vectors from `gen/transc_vectors.js` under
  node): every result within one ulp of node's; 252 differ by one ulp (4.5%). `gen/transc_model.py`
  (the same steps in Python) shows where: on hypot, all 93 differences are pairs where node's
  value is not the correctly rounded one and ours is; V8's `pow` is not correctly rounded either
  (`10 ** -5` is 0.000009999999999999999 there, 0.00001 here). Exact cases come out exact
  (`2 ** 10`, `log2(8)`, `log10(1000)`, `cbrt(27)`, `hypot(3, 4)`).

## Not established

- That the elementary functions are correctly rounded, or within one ulp, on all inputs: the
  fixed-point error analysis (about 2^-110 relative) is argued in comments, not proved, and a
  result whose exact value lies within that distance of a rounding boundary may be one ulp off.

- `parse` and `print` have no proved specification: correct rounding of `parse`, the
  shortest-digits and nearest-digits rules of `print`, and `parse(print(x)) ≡ x` are tested only.
  Their implementations use `pack` (proved) on exact `BigUint` quotients, but that is not
  connected by a proof.
- `parse` reads UTF-8; the white space it skips is ECMAScript's WhiteSpace and LineTerminator
  (ASCII tab, LF, VT, FF, CR, space; U+00A0, U+1680, U+2000–U+200A, U+2028, U+2029, U+202F,
  U+205F, U+3000, U+FEFF). Exponents beyond 10^12 in magnitude saturate (they over/underflow
  anyway). Digit counts are tracked up to 2^40.
- Speed: `parse` and `print` use big-number arithmetic for every input (on the order of a
  millisecond each in the test build); there is no fast path.
- Not here: Math.min/max, asin/acos/sinh/cosh/tanh/expm1/log1p, fused multiply-add, other rounding modes, NaN payloads (every
  NaN result is the canonical one), signalling NaNs, exception flags.
