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

From `gfx`:

- `--only PREFIX` that matches no function checks nothing, not even `lemmas/`: use a real prefix.
- A constant array in module `m`: specs name it `types.m-FONT` (`from Rattle.CRATE.types use m-FONT`);
  goals see `m-FONT-value`, imported `from Rattle.CRATE.crate.contracts use m-FONT-value` and applied
  as `m-FONT-value {𝓁}`; it computes to the same list, so a lemma at one fits the other.
- Directions of the slice facts: `deref_mut.ensures.before : result.old ≡ self.old`, `after :
  result.new ≡ self.new`, `deref.ensures.value : result.now ≡ self.now`. After `v[i] = x`:
  `sym after ∙ end-value ∙ ap (λ l. set l i x) before`. Nested `v[r][c] = x` gives the same twice.
- `yes`, `no` and `pos` are constructors in scope: not usable as variable names.
- A spec module must not share its name with a record it defines (`specs.Term` was not found from
  module `Term`; renamed the module `Terminal`).
- Pointwise image contracts: state loops as "every in-range point equals f" (`Agrees`), and prove
  one step lemma (write one index ↦ one point changes). `omega`/`grind` handle `/ 8`, `% 16` by
  literals; `y * w` with `w` a variable needs your own lemmas (induction with `suc-mul`).
- Splitting a `&mut self` method into small helpers, each `ensures { self.new ≡ specs.f self.old }`,
  let the default tactic prove the composite (`TextGrid::put`) with no hand proof.
- An `invariant_of-X` goal is answered by a `record { field = ..; }` literal; `rw` the joined
  variables (`way.self-lines-is`) into the goal first.
- Tests under `#![total]`: helpers that may panic need `#[partial]`; compare with slice `==` rather
  than indexed loops, which need invariants.

From `term`:

- `++` from the prelude is left-associative: `a ++ b ++ c` is `(a ++ b) ++ c`. Write the
  parentheses in a spec whose lemmas take it apart.
- Another crate's type with a `Model` shows no invariant to its users (gfx's `TextGrid` facts are
  invisible in `term`); a `Surface`, which has none, shows `ranges-….self-surface-invariant.fits`.
  Keep what you need again in your own struct's ghost fields.
- A struct with pub fields and ghost invariants from another crate can be built directly
  (`Surface { width, height, pixels }`); the default tactic proved its invariant.
- A ghost invariant may name a field's model (`grid.cols`, `length grid.lines` for a `TextGrid`).
- `openat` flags must pass std's `may_open`: include `O_NOCTTY` (0x100), e.g. `O_RDONLY` is 0x80100.
  Pass the flags as literals in each branch; a flag parameter leaves the check unprovable.
- A spec table and a `const` array of the same values: `rw (← known.i.is) known.element-value.is`
  turns the array fact into one about the spec's list by computation, no lemma needed.
- `Same t u` as an `abbrev` for a product is one component of an outer tuple: `(a, (b, c))`.
- `{x}` in an application is an implicit by position only for names; for an expression write
  `{i = py / 16}`.
- `bool-cases : (b : Bool) → (b ≡ true) ⊎ (b ≡ false)` by two clauses is cheaper than `grind`
  for case splits on long Boolean conditions (`grind` hit its step limit there).
- Answer goals of the same function that need the same branch analysis each in full; the
  `known` record's type has a generated name (`…-known-18`) that can't be imported.
- QEMU tests: a program that exits right after drawing halts the nucleus; run it with
  `tests/hold.c`, which waits for a console line that the FEED sends after the screendump.
