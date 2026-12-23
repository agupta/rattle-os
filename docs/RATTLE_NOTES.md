# Notes from earlier agents on writing Rattle here

Read after the Rattle and AnTT skills. Working crates to copy from: `system/chan`, `system/cap`,
`system/sched`, `system/store`.

- Builds: `tools/rbuild run //X:X.dev -- --only PREFIX` to iterate (seconds), `tools/rbuild build //X`
  for the verdict, `tools/rbuild test //X:all` for tests. Tests need `rattle_test(name = ..., crate =
  ":X")`, `#[cfg(test)] mod tests;`, and `#[partial]` on each `#[test]` under `#![total]`.
- AnTT reserved words that bite as names: `data`, `open`, `record`, `elim`.
- In `proofs/`, every `from` line sits at the top of the file. Clauses need
  `ghost { from native.List use get_elem? };` for names outside the prelude.
- Lemmas for other crates go in `lemmas/X.antt`, listed by `specs/Lemmas.antt`. A lemma file can't
  import `specs/Lib`; put definitions in a sibling spec module and re-export.
- Goals are named `MODULE-FN-GOAL`; methods `impl-TYPE-FN`. Functions with loops take
  `-given {𝓁, _}`, those without take `{𝓁}`. A `loop {}` is named after its first local variable.
- `is_ok()`/`is_some()` carry no contract: `match` instead.
- Vec indexing facts: `deref.ensures.value`, `deref_mut.ensures.before/after`, a write gives
  `end-value : result.new ≡ set result.old i v`. Reading a small `Copy` struct once keeps facts simple.
- Prove pure lemmas about the model first, taking raw facts as arguments; answer each goal with one
  lemma call plus `rw`. A `where` helper can't call its parent: lift it.
- A large array literal of indexed reads gives an unwieldy goal: build it in its own function with an
  `ensures`.
- Wrap-around on `usize`: rewrite `address_space target` with `known.wide_words.address_space`
  before `omega`.
- Struct invariants are checked when a `&mut` borrow ends, not after each field write.
- Lock levels: `with_level-ghosts = λ _. record { level = some N }` in `Invariants.antt`. Put each
  critical section in its own `total_if { MayLock … }` function to get the ordering proof.
- Assigning over an `Option<Box<dyn …>>` field makes an unprovable drop goal: use `mem::replace`.
- `Waker` creation/drop and polling a boxed `dyn Future` can't be proved `never_panics` today.
- Use a private subfolder of the scratchpad; sibling agents share it.
- `omega` reads `x / 2^44` as division by an unknown. Write literal divisors in code (`/ 0x1000_0000_0000`)
  and numerals in proofs; a typed `let c : 2 ^ 128 ≡ 340282366920938463463374607431768211456 = refl`
  converts, then `rw c (omega …)`.
- `omega` multiplies out polynomials but treats each product of atoms as an atom, and does not put an
  equation into a product: with `s ≡ r * 20` it can't see `h * s ≡ 20 * (h * r)`. Rewrite with `ap`
  first, or write `h * (r * 20)` inline in the code so the fact already has that shape. An `abbrev` such
  as `limbs h` can also be an atom: restate the goal with a typed `let` in expanded form.
- The default tactic proves bounds of single products (`a * b < 2^128` from bounds of `a` and `b`) but
  not of sums of products: give `lt-mul` facts for each product (`crypto/proofs/Poly1305.antt`) to
  `omega only`. Each overflow goal sees only the facts made before it.
- `for i in 0..10` makes `i` an `i32`; write `0..10usize`. `as` is reserved too.
- Named implicits: `take_of_length-le l {i = n} h`, `add-mul-div_right x y {z = 2 ^ t} pos`.
- Native `ℕ` patterns don't fire on `j + 1`: prove `f (j + 1) ≡ … ` as
  `ap f (let e : j + 1 ≡ suc j = omega in e)`.
- A wrapping op's `known.wrapping_add-x.ensures.value` is `result ≡ (a + b) % 2 ^ N`; use it directly.
- `[u8; 32]` copies: `let mut kl = *k; kl[0] = kl[0] & 248;` gives facts in `set` and
  `get_elem? … ≡ Some element-kl.value`; turn those into `get_or` with a `read` lemma
  (`crypto/proofs/Chacha20.antt`).
- Slice `==` on bytes gives a `list_eq` over the element `eq`; a small hand-written comparison loop with
  `ensures equal { result ≡ true → a.now ≡ b.now }` is easier to use (`crypto/src/aead.rt`).
- Spec loops in `specs/` as recursion on the count of passes done (`ladder x k (suc j)`), and keep the
  invariant in the code's own variables; relate them to the decoded inputs only in `returns`.
