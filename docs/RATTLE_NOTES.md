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
- I/O clauses: `#[unconfined]` can't call a function with `io` clauses, and a function with them
  can't call an unconfined one; closures can't have them. Confine the whole chain from `main` with
  `always io { ⊤ }`, and give threads a session with plain clauses (`io::stdin_session()`), its ghost
  set in `Invariants.antt` (`allows = λ _ _. Unit {𝓁}`).
- `Own` holds only when the last call went through no `File`: for a disk with I/O claims, use raw
  `linux::pwrite64`/`fsync` on the descriptor. std's byte counts ignore `pwrite64`; model the file
  yourself (fold over the call list).
- Only one `ensures io` per function, and named `ensures` can't mention `io`: join claims with `×`.
  A helper's `ensures io` arrives as `known.F.ensures.io`; plain ones as `known.F.ensures.value`.
- Describe a function's calls as a spec (`Ran` in `system/image/specs/Io.antt`): a `⊎` of cases,
  each `(new calls as std shapes) × (results)`. Branchy bodies give one goal per `return`: write
  explicit `return`s in every arm, and answer goals with `inr (inr (inl (…)))` tuples; name each
  message's bytes with a helper (`(bytes, inr (e, left, w))`) as `_` won't be inferred.
- `is_named "pwrite64" "pwrite64"` and similar compute by `refl`.
- A binder can't be named `no`/`yes` (constructors); `take_of_length-le l {i = n} (omega)` needs `i`.
- Mutation check: a copy of the original file in the scratchpad, apply with a script, `rbuild build`,
  `git checkout` the file. Run them one at a time.
## From the tcp crate (`system/tcp`)

- Constructor names can't be variables: `pos`, `yes`, `no`, `open` all bite. Rename to `at`, `on`/`off`.
- A case split on a field without rewriting the whole goal:
  `elim t.state as (λ x. t.state ≡ x → G) [ | C ↦ λ e. along … (rw e refl) proof | _ ↦ … ] refl`,
  where `along r q (e : r ≡ q) (it : P q) : P r` is a `subst`. Wildcard arms work. For a Bool,
  `elim (bool-cases b) [ | inl a ↦ … (rw a refl) … | inr a ↦ … ]` (`bool-cases` is in
  `Rattle.net.specs.Lemmas.Shapes`).
- `rw (a, b, c) refl` proves `big-spec-term ≡ branch` when `a b c` are the Bool tests on the path. If
  `rw` reports "no occurrence", the first equation is being rewritten too early: split it into two
  steps (`e0 : step … ≡ sync_seg … = rw (st, pm) refl`, then `e0 ∙ rw (…) refl`).
- To change one `cond b X Y` inside a record in a goal, `subst (λ b. P (record t { f = cond b X Y })) (sym e) it`
  is more reliable than `rw`.
- `omega` reads only number facts. Turn Bool tests into them first: `let p : 0 < n = grind (a)`.
  It sees through `abbrev`s, and through `%` and `/` by literals, and `min`.
- native.List: `length-drop n l : length (drop n l) ≡ length l - n`, `drop-drop`,
  `drop-append_of_le n a b (n ≤ length a)`, and `drop_of_length-le l (length l ≤ n) : drop n l ≡ []`
  (n is implicit).
- A pure state machine proves well as: spec transition function in `specs/`, the code mirrors it
  function for function (`ensures { specs.Did (specs.f …) … }`), invariants as `abbrev`s in a
  `Props.antt`, and one lemma per spec function in `lemmas/`. The code's `step` carries clauses of
  the form `(x : …) → Inv old → Inv new`, answered from `known.transition.ensures.value`,
  `known.end-<arg>` and `known.ranges` (an enum argument's payload ranges are
  `known.ranges.ARG-variants.Ctor fields eq`, nested pairs).
- Mutations that change spec and code together are what test a theorem; a code-only change just
  breaks the `spec` clause. Expect proof scripts that mention the changed term to fail for shape
  reasons: patch them to the new shape and confirm the failure that remains is a false statement.
- State-class lemmas over a 12-constructor enum are fastest generated by a script (one line per
  constructor, `refl` or `absurd (true-false false z refl)`).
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
## From the doc crate (`system/doc`)

- Types named in specs (`Rattle.<crate>.types.X`) must be declared at the crate root: a type in
  module `m` is `types.m-X`. Put shared enums/structs in `lib.rt`.
- Native `ℕ` `eqb (length (35 ∷ …)) 0` does not compute by `refl`; order spec `cond`s so that tests
  that compute (`starts` on a literal prefix) come before ones that don't, or rewrite with facts.
- To get a `value` fact for a function with a second clause about the result (round trip,
  normality), split it: `pub fn f` calls a private `f_text` whose only clause is `value`, and answer
  the other clause from `known.f_text.ensures.value`.
- Lists: `simp (lemma, append_assoc, append-nil)` normalises most `++` goals; `foldl-append` is in
  `std.List`. A Bool case split: `let c : (X ≡ true) ⊎ (X ≡ false) = grind in elim c [ | inl a ↦ …
  | inr b ↦ … ]`, then `rw a refl` to fire the `cond`. A variable can't be named `yes`/`no`/`ap`
  (constructors and functions).
- Pixel specs over a loop of rows: state the invariant as "rows below r are drawn, the rest old",
  `drawn v r old px py = cond (ltb (py / 16) r) (band …) (old px py)`, and prove one-row steps with
  a three-way `omega` split (`py / 16 < r`, `= r`, `> r`); `grind (lt)` settles the `ltb`/`leb` facts.
- `rw e at h` rewrites a hypothesis; `rw e h` rewrites the goal (and fails if `e`'s left side isn't
  there).
- From a `Vec` element read: `rw known.deref.ensures.value at known.element-value.is` gives
  `get_elem? l i ≡ Some x`; `cc (e, get_elem?-eq-get_or l d (at_bound l i e))` turns it into
  `get_or l i d ≡ x`.
- Mutation runs that end in `git checkout -- DIR` also throw away uncommitted work: commit first.
## From the wire crate (`system/wire`)

- A parser that is a byte-at-a-time machine gets cut independence for free: spec `step`, let the
  code's `feed` ensure `self.new ≡ foldl step self.old bytes.now` (a `for &b in bytes` loop with
  invariant `foldl step now.self.old now.b-iterator ≡ foldl step now.args.self.old now.bytes.now`),
  and the theorem is `foldl-append`. Give each helper method a contract `self.new ≡ specs.helper self.old …`
  with the same `if` structure as the spec's `cond`s: the default tactic then proves them all.
- A property kept by every branch of a nested `cond` over records (a bound on two fields, say) is
  proved by `(grind (facts…), grind (facts…))`, one `grind` for each component; a `cond-both` lemma
  with `_` for the condition can't be used, because `_` can't be inferred through `cond`.
- `rw` and the default tactic can blow up (over 10M steps) on a spec that recurses on a large
  numeral fuel (`read_name m 255 …`). Make the fuel `unfoldable pub FUEL` with a `FUEL-is : FUEL ≡ 255`
  lemma, and use the lemma only where a goal needs the number.
- To compute over a concrete prefix (`parse_url (http_scheme ++ x) ≡ after_scheme false x`), a typed
  `let e : … = refl` often works where `rw` does not.
- The `needs` import block of a proof file can be generated: collect every `NAME-goal {𝓁}` used and
  write `from Rattle.CRATE.crate.needs use …` (a dozen lines of Python).
- `picks` for `&s[a..]` is `between`, which is `drop`; rewrite with `drop-take` when it meets a `take`.
- A call with two `requires` clauses takes `record { unnamed-1 = …; unnamed-2 = … }` (or the clause
  names) as its requires goal.
- A `where` helper can't call the function it belongs to: pass the induction hypotheses in as
  arguments (`λ`s if they are needed at several values).
- `pos`, `yes`, `no` are constructors in scope: don't name variables after them.
- `→ Type` is a parse error at the end of a signature; write `→ Type 0`.
- Test enum results with a `match` into a number (`HttpError::Malformed => 1`); comparing a `u16`
  result minus a constant needs a range proof the tests don't have.
- A clause can't use another clause of the same function. To derive one clause from others (stack's
  `in_order` from `slots`), move the body into a helper with the base clauses and call it.
- A `Vec` field's range facts are an opaque `vec-Vec-facts`. To get per-element facts
  (`EachItem … = (i x) → get_elem? l i ≡ Some x → P x`), pass `&v[..]` to a no-op function whose
  clause states them: a slice argument's `ranges.X-items-…` are `EachItem`s.
- `rw e at h` rewrites a fact. `rw e t` rewrites the goal; if the goal mentions a record field
  that `e`'s left side also matches (`used`), rewrite with a narrow `ap (λ y. record s { f = y })`.
- `i + 1` is not `suc i` by computation. State list lemmas with `i + 1`, or bridge them with
  `let s : i + 1 ≡ suc i = omega in ap … s`.
- Spawned threads can't call functions with `io` clauses, or "any IO" ones (`thread::sleep`,
  `Read for File`). For I/O in a thread, use a session: `File::open` in main, then
  `std::fs::logged::Logged::read` in the thread, with
  `requires { specs.AnyCall File-ghosts.allows }` on the thread function and on the closure, and
  `File-ghosts = record { allows = λ _ _. Unit {𝓁} }` in main's `Invariants.antt` record (which
  then needs every loop of main, e.g. `loop-i = λ _. ⊤`). For a timer, `thread::park_timeout` has
  no `io` clause but may wake early: check `Instant` in a function that has one.
- Even tests must prove their `requires` and their overflows: guard lengths (`if p.len() > 1480
  { return … }`) and use `wrapping_add` for counters.
- QEMU can drop frames for a lossy test: put the card on a `dgram` netdev, join `-netdev user`
  and a second `dgram` on a hub (`-netdev hubport,hubid=1,netdev=…`), and relay between the two
  UDP ports in Python (`tests/stack.py --lossy`). `guestfwd` can't help: tcp targets connect once
  at startup, and `cmd:` can't use 10.0.2.2.

From `image` on the display:

- A thread (a closure) can make no raw system call. To read a second blocking descriptor in a thread,
  open it as a `std::fs::File` in confined code (`File::open` needs `requires io { … MayOpen
  File-ghosts.allows … }`) and read it with `Logged::read`; `File-ghosts` is a generic of every
  function on the way, given once at the top (`run = record { File-ghosts = record { allows = λ _ _.
  Unit {𝓁} } }`), and every function that passes the file on needs `requires any { specs.AnyCall
  File-ghosts.allows }`. Merge two inputs with `chan::channel` (`Sender::clone`, `send(&self)`).
- A function with `ensures io` and plain `ensures` clauses has a goal record `Both` with fields
  `plain` (a record of the named plain clauses) and `io`; with no plain clause, `plain = tt`. Its
  callers see `known.f.ensures.plain.NAME` and `known.f.ensures.io`; requires as
  `known.requires.plain.NAME`.
- An implicit argument fed only through an `abbrev` that computes (`Said v text` is `Echoes v (crlf
  text)`) can't be inferred; state the lemma on what it computes to (`Echoes v bytes`).
- `(a, b, c) ≡ (x, y, z)` in a lemma's type can't infer its type; take three equalities.
- Don't run a mutation script that ends in `git checkout -- FILE` on a file with uncommitted work:
  commit first.
- An inductive family in `specs/` (`data Serves … where`) is a clean way to state "a loop's calls so
  far are a sequence of these pieces"; each loop answer is then one constructor application.
- (tls) `take (length l) l ≡ l` (`take-all`) in the default ruleset makes every `&b[i..b.len()]`
  slice-to-end goal automatic; `picks {start; end} slice r` is `r.now ≡ drop start (take end slice)`.
- (tls) `rw` says "no occurrence" when the term sits inside an `abbrev`: prove a helper over an
  arbitrary `o` with `o ≡ X → …` and apply it to the term, or use `ap`/`subst`.
- (tls) Implicit arguments of abbrev'd functions (`hkdf_expand_label {s}{l}{c}{len}`) are often not
  inferred inside lemma applications: pass them by name. `unfolding replicate` is needed for
  `replicate 32 0` against a literal list.
- (tls) A struct invariant (`ghost state_ok: { … }`) on a struct that `&mut self` methods change:
  the entry invariant is `known.ranges.self-invariant.state_ok`; after a call on `self` it is
  `way.ranges-returned-self.self-invariant`. Its type `Client-invariant-as-written` can't be imported,
  so state lemmas over the fields and wrap the result in `record { state_ok = … }`. Build the new
  field values in locals and assign them with no `self` method call in between: each `&mut self`
  call and each `self.field.method()` makes its own invariant goal. Copy a `Copy` field out
  (`let mut r = self.read; r.open(..); self.read = r;`) rather than calling a `&mut` method on it,
  and move long `match` arms into their own methods so a joined `self` comes from one call.
- (tls) Loops over `&mut self` keep the struct invariant only if the loop invariant states it:
  `loop-fuel = λ now. ClientOk now.self.old.phase …` (a `&mut` argument's current value is
  `now.X.old`; a local's is `now.X`).
- (tls) A "nothing bad was emitted" clause over an event list: define `has_data` by recursion with
  your own `or_data` (matching on its first argument), prove `has_data (e ++ [x]) ≡ or_data (is_data
  x) (has_data e)` and put it in the ruleset. Pushing a non-data event then needs no hand proof.
- (tls) `data` and `pos` are reserved and can't be binder names. To list a goal's facts, `known.zzz`
  works on records; for a joined `match`, use `elim known.match-X.branch [ inl way ↦ way.zzz | … ]`.
  A `?` hole prints the needed type, not the facts.
## From the browse crate (`system/browse`)

- A spec module must not share its name with a record it defines (`specs/Browser.antt` defining
  `Browser` made `specs.Browser` unnameable): name the module after its subject (`State.antt`).
- `rw e` rewrites every occurrence of `e`'s left side, both sides of the goal included; to rewrite
  one place, use `ap f e ∙ s` (e.g. `ap (scan_prev ls) e ∙ s`). Case split on a `cond` without
  `rw`: `ap (λ z. cond z X Y) e`.
- A struct invariant of another crate's type (e.g. `doc::View`'s) is not visible to users of the
  type: restate what you need as `ensures` on a reader of that crate (an addition).
- An empty-bodied method gets no `invariant_of-self` fact: read a field (`let _top =
  self.view.top();`) and the invariants of `self` appear in `known`.
- For clauses about `self.new` that follow from the invariants (in-range, chosen, …) on a `&mut`
  method whose main clause is a spec equation: `pub fn step` calls a private `facts(&self)` (its
  clauses are the invariants) before and after a private `apply` (its only clause is `value`); the
  tactic then closes the other clauses itself.
- A `for` loop over a slice inside a bigger function makes that function need a loop invariant;
  move it into a helper `push_all(out: &mut Vec<u8>, bytes: &[u8]) ensures { out.new ≡ out.old ++
  bytes.now }` with `loop-b = λ now. now.out.old ++ now.b-iterator ≡ now.args.out.old ++
  now.bytes.now`.
- `Surface::new(w, h, c)` with constant sides still has a `None` branch; close it with its `none`
  clause: `elim (known.new.ensures.none way.in-None.is) [ | inl a ↦ absurd (omega (a)) | inr a ↦
  absurd (omega (a)) ]`. A fresh surface's pixel: `get_or-replicate` (native.List).
- Proving pixel equalities over composed layers: give each layer its own drawing function with
  `size` and `pixels` clauses against its layer spec, then the composition is `auto`.
- QEMU sessions with several steps: drive them from one Python script that holds a model of the
  program, sends each step (`tests/qmp.py keys/move/click`) and then waits for the log line the
  model predicts (exact, ending in `\n`); the same script's `check` mode compares the dumps.
  `tests/run.sh` takes `TIMEOUT=` for sessions longer than 120 s.
## From the x509 crate (`system/x509`)

- A parser over offsets proves almost by itself: locate elements as a `Copy` struct
  `Tlv { tag, at, start, len }` returned by one reader with `ensures inside { result ≡ Some t →
  at ≤ t.at × t.at < t.start × t.start + t.len ≤ lim }`, and write every spec function as nested
  `elim (expect b at lim tag) [ | None ↦ None | Some t ↦ … ]` mirroring the code's
  `match … { None => return None, Some(t) => t }`. With helpers split per ASN.1 type, the default
  tactic (`auto, with_elements`) proved all of `parse_certificate`, including fuel loops
  (`names`, `ext_list`) whose invariant is `spec whole ≡ spec fuel pos acc`, with no hand proofs.
- Write spec slices as `drop lo (take hi b)` (std's `between`): the `picks` fact of `&b[lo..hi]`
  then matches with no lemma. `&h[i..]` gives `result.now ≡ drop i h` directly
  (`known.index.ensures.value`).
- Functional state through a loop: pass a `Drop` struct by value, `fn f(.., st: S) -> Option<S>`
  with `let mut st = st; st.x = ..; Some(st)`; specs use `record st { x = .. }`. Reassigning a
  moved loop variable (`cur = match f(cur) { .. }`) is fine; the invariant names `now.args.st`.
- A trait hook with a spec: `ghost verifies: { Self → types.T → List ℕ → Bool };` and
  `ensures { result ≡ verifies self.now … }`. Generic callers write `(V-Trait.verifies v.now)` in
  clauses; invariants are `abbrev pub f {𝓁} : (g : _) → f-given {𝓁, _} g` with
  `g.V-Trait.verifies now.v.now`; answers take `generics known` and use
  `generics.V-Trait.verifies known.args.v.now`. A test impl can define the member through a
  spec function of `self`'s fields (`λ self s m. specs.member self.entries (s.key ++ m)`).
- `Result<(), E>` is `Result ⊤ E` with `Ok tt` in clauses; the code's `Ok(())` shows as
  `Ok { }`, which is the same value.
- A decision procedure and a readable predicate: state the predicate recursively over the same
  list shape as the procedure (`[]`, `c ∷ []`, `c ∷ (d ∷ rest)`), prove `proc ≡ Ok tt ↔ Pred` by
  induction with `bool-cases`/`opt-cases` helpers, and derive indexed corollaries
  (`get_elem? l m ≡ Some x → …`) by a second induction. `absurd (grind_qf only (e))` refutes
  `Err r ≡ Ok tt`, `None ≡ Some x` and `false ≡ true`; `cc (e)` gives `x ≡ y` from `Some x ≡ Some y`.
- Large `b"\x.."` test constants (200 KB of certificates) cost nothing noticeable in the build.
- Test failures print no message: `ssh agni-dev cat …/testlogs/X/X_test/test.log` names the test.
## From the rsa crate (`system/rsa`)

- `omega` treats a product of atoms as one atom and multiplies constants out, but it can't
  substitute an equation inside a product. Push the equation in with `ap (λ z. z * P) e` first.
  Write big powers such as 2^64 out as numerals (`18446744073709551616`) in lemma statements.
- A `struct` with `impl Model` (`ghost Value = { ℕ }`) whose methods just call proved helpers
  usually needs no proofs at all: the default tactic does every method's `returns` goal.
- A call's `requires` is a goal at the call, not a fact afterwards. A later goal that needs the same
  fact (`length a ≡ length b` for an `xor` result) has to derive it again. Keep a small lemma for it
  (`mgf1-length`, `i2osp-length`).
- `Option` results show up as `in-None.is` / `in-Some.field-0` / `in-Some.is` in each branch of
  `match-X.branch`. `rw (← e, way.in-Some.is) refl` turns a spec's `elim (f …) [None ↦ … | Some m ↦ …]` into
  the branch. Name the part of the spec after a check with an `abbrev pub` helper
  (`after_length`, `after_mask`) and prove one `shape` lemma by `unfolding` the spec. The branch proofs
  then don't unfold anything.
- Functions in the test module can't have loop invariants in `proofs/Invariants.antt`, because
  the library build has no test module and the name doesn't resolve. Write test helpers without loops that
  need invariants (`for &c in s` with no invariant is fine). Give a `#[partial]` test a value it
  needs for a `requires` by calling a proved predicate (`positive(&n)` then `if`).
- `1u32 << (8 - z)` comes out as `(1 * 2 ^ (8 - z)) % 2 ^ 32`. With `z ≤ 8`, `omega` drops the mod once
  it knows `2 ^ (8 - z) ≤ 256` (`two-pow-le-two-pow`).
- A test generator should check every "valid" vector with an independent verifier before writing it.
  For negative cases built by hand, check that the forged encoding is below n. Otherwise
  `pow(em, d, n)` reduces it, and the test checks garbage, not the property its name says.
- Mutating `!= 0xbc` to `!= 0xbd` changes the generated goal names (`…-em-ne188`), so the build fails
  for the wrong reason. Pick mutations that keep the names, such as reading the wrong index.
- (p256) Field elements as 5 × 52-bit limbs in `u128` with a `mac(acc, x, y)` helper whose contract
  bounds `acc + x*y`: the default tactic then proves every overflow goal of a schoolbook/Montgomery
  product, and the final equation goes through one `omega only (…)` over the per-step facts.
- (p256) To avoid primality proofs, define inverses in the spec as `a^(p-2) % p` and compute them the
  same way; affine formulas then match the spec with no field-theory lemma, and the default tactic
  proves `double`/`chord`/`point_add` (every exceptional case) from the field clauses.
- (p256) A byte loop with `for` leaves iterator facts opaque to overflow goals; an index `while` loop
  with invariant `acc ≡ be_num (take i b)` and `acc < 2^(8*i)` works. Slices `&b[s..e]` come back as
  `picks`, i.e. `drop s (take e b)`: use `drop-take`, `take_of_length-le`, `length-take_of_le`.
- (p256) For an `Option`-returning parser, state the result as a relation `IntIs : Option impl →
  Option spec → Type` defined by cases (⊤/⊥ off the diagonal), plus `*-none`, `*-some` and inversion
  lemmas `*-some-inv` returning a Σ; callers then `subst` the `match` fact into the callee's
  `ensures`. Prove the spec's shape once (`rw (a, b, c) refl` over the `&&` conditions).
- (p256) `rw e refl` needs a determined goal: inside `subst … (sym (f ∙ rw z refl))` bind it first
  with `let fin : T = rw z refl in`. `omega` reads only (in)equalities between numbers, so pass
  `ap length body ∙ lb`, not a list equation.

## From fetch (a protocol machine over the stack)

- **Write the machine as a record update and prove properties about the whole `react f ev`.**
  Keep outputs in the state (`todo`, `status`) and put a `prepare` step first that clears them.
  Then every code method is `self.new ≡ specs.NAME self.old …`, and the default tactic
  `(auto, with_elements, append-nil, append_assoc)` proves all of them. A property lemma about the
  whole machine goes through with one `grind_qf` per event constructor. Use `steps 12800000` (the
  maximum) where needed. If even that is too few, split out helper lemmas on the sub-functions:
  `begin-url`, `redirect-url` (with `bool-cases` on the hop test), `conclude-url`.
- **State a property without existentials in a sum when you can.** `ConnectFrom` says where a
  `Connect` address comes from by event: on a datagram, the answer matched; otherwise, the literal.
  A `⊎` of "from DNS" and "literal" made grind look for witnesses.
- **Mutation-check that the property clauses don't use the machine's own helpers.** A clause
  `request f ≡ Some r` with `request` from the machine passed a mutation that changed `request` in
  spec and code alike. Name the intended expression directly (`write_request [71, 69, 84] f.host
  f.path []`).
- **`known.X.ensures.value` versus `known.value`.** In a method with several calls, the step that
  links the result to the spec is the `ensures` of the call that produced it (here
  `replace-status`), composed with `act`/`prepare`'s `ensures.value` through `ap`.
- **`Vec::into_iter` loops.** `for i in ins` gives `known.next.ensures.value` as a Lifted
  `YieldsFirst`. Rewrite it with `in-Some.is` and take `.lower` to get `old ≡ x ∷ new`. The
  invariant `done ++ now.i-iterator ≡ now.args.ins` then closes with `append_assoc`.
- **QEMU DNS without the host's resolver.** Put the card on a `dgram` netdev relayed by the test
  script to a user-network hub, as `tests/stack.py --lossy` does. Have the script answer UDP to
  10.0.2.3:53 itself, sending the reply frame straight back to the card (see `tests/fetch.py`).

## From `trust` (authenticated TLS)

- **Trait ghost members with defaults** let a generic crate state facts about an implementation it
  cannot see: `ghost chain_ok: { Self → List ℕ → … → Type 0 } = { λ _ _ _. ⊤ };` in the trait,
  clauses on the trait's methods in terms of it, and an impl that overrides it
  (`ghost chain_ok = { λ self n c. … }`). Impls that don't care (e.g. `AcceptAny`) keep the `⊤`
  default and prove nothing new. In a generic function the member is written
  `V-Verifier.chain_ok`, and in loop invariants `g.V-Verifier.chain_ok`.
- **Saying "the configuration did not change" through a generic call**: add a two-place ghost
  `same: { Self → Self → Type 0 }` and a clause `unchanged { (a : Self) → same a self.old → same a
  self.new }` on every `&mut self` method; the generic caller carries `stays { (a : V) →
  V-Verifier.same a v.old → V-Verifier.same a v.new }`, and the user instantiates `a` with the old
  value (`same` reflexive) to get, e.g., unchanged anchors.
- A struct field's ghost invariant from another crate is visible through the field (here
  `trust::Connection` could use `tls::Client`'s invariants without calling a reader).
- To find the names of the facts a hand-written answer may use, temporarily delete the answer: the
  build prints the goal with every fact in reach.
- `ghost { from Rattle.x509.types use Certificate as Cert };` makes a foreign type nameable in
  clauses; abbreviations with an implicit binder are declared `abbrev pub F : {V : Type 0} → …`
  (not `F {V : Type 0}`).
- A multi-line clause body must start on the line below `{`.
- Interop negative tests that need a validly encrypted but wrong handshake message: run
  `openssl s_server -keylogfile`, and have the bridge decrypt the server's flight with
  `SERVER_HANDSHAKE_TRAFFIC_SECRET`, rewrite, recompute the Finished, and encrypt again
  (`system/trust/demo/bridge.py`).
- Opening a file given on the command line needs `is_string` of the path: copy `terminated` and
  the `string-push` lemma from `system/image` (also in `system/trust/demo`).
## From webbrowse (nav and the network browser)

- **Byte-level URL code proves with `foldl` machines.** Write each scan (dot-segment removal,
  preformatting, hex decoding) as a spec `foldl step init bytes` over a small record, and write
  the code as a `for &c in bytes` loop with the same record. The invariant is
  `state ≡ foldl step init done`. The default tactic proves both the loop and the function. Only
  index scans written as `while` (`find`, `cut`) needed proofs by hand, with a `X_from-step`
  lemma and `span-step` from `wire`.
- **Byte strings in specs: generate them.** Spec literals are lists of ℕ. A few lines of Python
  that print `abbrev pub word : List ℕ` with a comment of the text saved a lot of typos.
- **A struct and an enum variant may not share a name.** `Progress::Loading` against `struct
  Loading` failed in the specs (both become `Loading`). Rename one.
- **Re-export what your specs call from another crate's specs.** `specs.is_alpha` in a contract
  resolves through this crate's `specs/Lib.antt`. Add
  `pub from Rattle.wire.specs.Bytes use is_alpha, …` there.
- **`pub mod X` lines go first in `proofs/Lib.antt`, before any `from` line.**
- **Branch facts.** In a hand proof of an `if`, `elim known.if-X.branch [ inl way ↦ … | inr way ↦ … ]`
  gives the test's value. Write `way.k-is, way.k.is` in the `rw` list when the loop variable was
  bound in the branch.
- **"The response is shown under the address fetched" is a lemma over the fetch machine, not
  the session.** On the step that returns `Done`, `react f ev` keeps `f.url`: a redirect begins a
  new request and never returns `Done` on the same step. Prove it per event with
  `grind (conclude-done) steps 12800000`. Take "a connection was held" from `machine-answer`'s
  `elim (conn f) [None ↦ ⊥ | …]` with a small `held-of` lemma. `grind_qf` refuses lemmas that have
  variables; use `grind` for those.
- **Esc is not in `term::Keymap`.** A program that needs it reads the raw scancode (0x01) before
  the keymap.
- **QEMU tests of a GUI program on the network**: import `tests/fetch.py` (set its `NAMES`) for
  the relay and DNS, and `system/browse/demo/session.py` for the doc layout model and
  `compare()`. Set `sys.dont_write_bytecode` first, or `__pycache__` lands in `system/`. A page
  that never answers (the server just holds the socket) tests "loading" and Esc deterministically.
## From html (a document builder over tokens)

- **Prove a builder's properties as one invariant over `foldl`, with the tokens read so far.**
  `LinksOk base done s` mentions `done`; the step lemma goes from `done` to `done ++ [t]`, and
  the fold lemma closes with `append_assoc d [ t ] ts` and `append-nil`. Make every part of the
  invariant monotone in `done` (`href-left`, `ok-mono`), so the cases that ignore the token are
  one `ok-mono` call.
- **Text preservation as a "view" of the state.** To prove `doc_words result ≡ hwords visible`,
  map the builder state to a state of the word machine (`view s`: words of the finished blocks,
  then the open block's lines and words, and the word being read). Every step then has to show
  `view (step s) ≡ feed (view s) bytes_added`, and a block boundary is `cut`. Pair it with the
  earlier `Good s` invariant from the normal-form proof, which the word lemmas need.
- **`rw` over a long `cond` chain on names: rewrite the last test first.** When the branch is
  `is_break n ≡ true`, `rw (ea, eb, …, ek)` fails because rewriting `same n n_a ≡ false` first
  makes `is_break n` compute into its `||` chain, and then `is_break n` no longer occurs. List
  `ek` first: `rw (ek, ea, eb, …)`. For the `same n n_x ≡ true` branches, first turn the test
  into `n ≡ n_x` (`same-eq` from `starts` and lengths), then `rw` with that path: every test on
  the literal then computes.
- **`rw e k` with `e : x ≡ false` and an invariant `false ≡ true → …` part.** The goal holds
  `false ≡ true → …` where `k` holds `s.in_a ≡ true → …`: rebuild that part with
  `λ bad. absurd (grind_qf only (e, bad))` instead of passing `k` whole.
- **A mutation of the spec and the code together also tests a property clause**, since the
  value clause still holds. Break the property, not the shape. For example, a link target from
  `h ++ "x"` keeps `Target` (normal form) and breaks only `links`.
## From webhtml (HTML in nav's render)

- **A corollary of a clause on the same function, as a clause.** A clause can't cite another
  clause of its own function, but a caller sees its callee's: `fetch_step`'s new `html` clause is
  answered from `step_load`'s `done` fact by a lemma `ShowsDone l … → ShowsHtml l …`, after
  `elim known.match-replace.branch` and a `subst` of `self.old.load` (from `replace.ensures.value`
  and `in-Some.is` / `in-None.is`). No change to `step_load` was needed.
- **Composing another crate's round trip.** `parse (print d) ≡ d` (doc's `parse-print`) needs
  `Normal d`, which `html` proves of every `to_document` (`document-normal`). Prepending a
  heading: `banner ++ print d ≡ print (Heading t ∷ d)` was `simp (append_assoc) refl`, and
  `OneLine (dec5 n)` came from a `one-drop` lemma plus `eqb (48 + x) 10 ≡ false` by `grind`.
- **A case split that a spec `cond` hides.** `elim (bool-cases (success s)) [ inl t ↦ rw t … |
  inr f ↦ rw f … ]` (`Rattle.net.specs.Lemmas.Shapes`) works on goals whose `abbrev`s compute
  to that `cond`; `rw (t, nd, h) pd` fired three `cond`s of `render` and `status_doc` at once.
- **Sniffing a prefix after white space** as a `for` byte machine that keeps at most N bytes
  (`opening_step`) proved with the usual `foldl` invariant and no hand proof; compare with
  `eq_ci (take n h) word` after `leb n (length h)` (the code's `&h[..n]` matches `take`).
## From tcp2 (timers, several segments per event, a reassembly queue)

- **Wrap a proved machine instead of changing it.** `conn_step` is the old `step`, then
  `enqueue`/`drain`/`fast_rtx`/`push_all`/`arm`. The old theorems stay as they were; one lemma per
  wrapper says which fields it leaves alone (`arm-recv`, `arm-send`, `push-all-shape`,
  `drain-only` "only nxt changes"), and the connection-level lemma chains them. Name the stages
  with abbrevs (`R c ev`, `Q`, `Dr`, `Pa`, `Ms`) so the lemma statements and the goal glue stay
  short.
- **Goal glue in a generated file.** With ten clauses over the same method, keep one shared
  `let` block (each call's result tied to the spec stage by `ap … ∙ …`) and generate
  `proofs/Step.antt` from a script; only the last line per clause differs. Calls of the same
  function are numbered in source order (`deref`, `deref-2`, …): inserting a call renumbers the
  later ones.
- **Facts about every element of a `Vec<Struct>` field** are not in `known.ranges` for a field
  of an argument struct (only `X-facts`). Put the needed ranges into the invariant instead
  (`ConnRecvInv` carries `HeaderOk` for queued segments), so nothing has to be read off the
  vector.
- **`subst` with an explicit family** when the term to rewrite occurs in several places or under
  binders; `rw` on the left of `∙` needs the exact type.
- **Small mutations change the shape of a spec `cond`**, and then fail at `rw` steps rather than
  at the semantic point. Prefer mutations that keep the shape (change a value, not a guard) to
  see a theorem fail for the right reason.
- **Timing tests in ticks.** Run both connections in the unit test with an explicit channel
  that loses chosen segments, count `Tick`s until delivery, and assert an exact count; that
  pins down the RTO and fast-retransmit behaviour without QEMU. Probe the count first with
  several `assert!(t <= n)` tests.
- **QEMU traces.** A copy of the test script whose relay records (time, direction, TCP header)
  of every frame shows whose timer a lossy run waits on (here: slirp's 1.4 s RTO and 5.8 s
  SYN-ACK retransmit).

## From `fetch`'s `Secure` (https)

- **A theorem over a composed step: relations per part, lemmas per case.** Give each helper a
  contract that is one relation in the specs (`Op s ev t res`, `OpFail`, `OneRel s e t res`,
  `KeptC`): the default tactic proves those from the callees' clauses. Then prove what each
  relation keeps as plain lemmas (`op-ok : BoundAhead s A → Ready s ev A A' → Op s ev t res →
  LoopOk t A' res`), and answer the code's few remaining goals with one lemma call per branch.
- **Data consumed in pieces:** carry a ghost `ahead` in the invariant (`received ≡ D ++ ahead`,
  parser fed D) instead of tracking the iterator: each event moves its bytes from `ahead` to D.
- **A loop body that needs "the rest of the list" in its contract:** don't pass the rest. State
  the body's effect as a relation without it, put `now.e-iterator` in the loop invariant
  (`LoopOk now.c.old (app_data now.e-iterator) now.acc`), and combine in the preserved goal with
  `(rw known.in-Some.is at known.next.ensures.value).lower : iterator ≡ x ∷ rest`.
- **An `Option<Struct>` field with `&mut` methods:** `let taken = mem::replace(&mut c.session,
  None); match taken { Some(conn) => { let mut conn = conn; conn.step(..); c.session =
  Some(conn); } … }`. The goal then shows `end-c : c.new ≡ { …; session = … }` and
  `replace-X.ensures.value : result ≡ place.old` (the second clause is `.unnamed-2`). Reading
  works with `match &c.session { Some(conn) => conn.authenticated(), None => false }`.
- Goals of functions in module `m` are named `m-FN`; `--only m` checks the whole module.
- In a tuple of lambdas, `((λ l. (a, b)), …)`: the λ's body runs to the closing parenthesis, so
  a product whose first component is a λ needs its own parentheses around the λ.
- A `struct` declared at the crate root with private fields can be read by the test module (a
  child of the root): unit tests can assert on internal state (`s.core.fetch.phase`).
- `known.X.ensures.Y` for a clause with a product body is a tuple: `.0`, `.1` work on it.
- QEMU with a fresh `Stack` per connection: space the seeds (`seed + 64 n`), since the first port
  is `49152 + seed % 16000` and a redirect takes the next one; reusing a 4-tuple that slirp still
  holds hangs the connect.
- TLS interop on the host without `s_server`: Python's `ssl` (`SSLContext(PROTOCOL_TLS_SERVER)`,
  `minimum_version = TLSv1_3`) records the decrypted requests, and `conn.unwrap()` sends
  close_notify (`tests/https.py`).
- No `include_bytes!`, and `rattle_library` globs only `src/**`: data such as a CA bundle must be
  generated into a committed `.rt` file (`system/roots/gen/roots.py` writes `[&[u8]; N]` of byte
  string literals; 500 KB of `\xNN` literals checked without trouble).
- A private field of another crate's struct can still be named in your specs
  (`l.fetch.core.fetch`), and that crate's struct invariant arrives as
  `known.ranges.<arg>-invariant.bound` in a function taking `&Secure`: a function with an
  empty-ish body (`let _ = f.is_tls();`) whose `ensures` is a lemma about the invariant is a way
  to get the invariant into a proof in the caller's crate.
- When an exported spec cannot give a fact on every path (here: an https page is on TLS), a
  runtime guard plus a proved lemma that the guard is dead on the paths the old clauses cover
  keeps both the strong clause and the old ones.
- Mutation output: grep the build log for `clause-NAME` to see which theorem failed; a mutation in
  a callee often fails at the callee's own clause (`start`'s `started`), not the caller's.

## From tcp3 (congestion window, RTT estimator, resets, ARP expiry, port unreachable)

- **`rw` blows up (over 100000 nodes) when the term to rewrite also sits inside big stuck
  terms** (here `fired t tick` inside every `congest` condition). Prove a small lemma over a
  variable instead (`rto-fired : (t u) (tk) → fired t tk ≡ true → new_rto t tk u ≡ backoff
  t.rto`) and apply it to the big term.
- **A pre-stage that is a record update** (`congest t .. = record t { cwnd = ..; ssthresh = .. }`)
  keeps every invariant that does not mention the updated fields by conversion: projections of
  a record update compute, so `SendInv`, `TcbOk`, `RecvInv` of `congest t ..` need no proof. A
  function that pattern-matches on the event (`queued (congest t ..) ev` vs `queued t ev`) does
  get stuck: prove it equal by cases on `ev` (all `refl`).
- **An "either a progress measure grew or the property holds" relation**
  (`WinStep t buf n r = (unsent t buf + n ≤ unsent r.0 r.1) ⊎ WinOk r.0`) proved per spec
  function with a few combinators (`win-cond`, `win-along`, `win-stay`) keeps a whole-machine
  theorem to one small lemma per function.
- **Pure helper functions with an extra semantic clause are often proved by the default
  tactic alone** (`reset_for`'s `quiet`: the machine's step on the segment is `stay`): try the
  build before writing lemmas, then confirm with a mutation that the clause is not vacuous.
- **Adding work to a function whose other clauses are auto-proved:** wrap it in a new function
  with the same clauses (`on_tcp` around `on_segment`, `on_tick` around `on_timer`) and call
  that, so the old proofs and fact names stay; only the new function's frames clause needs a
  `sent-trans`. To rewrite a mid-state field back to the final one in a fact, use
  `rw (← known.f.ensures.cache) at fact`.
- **A loop over a vector whose result is a spec function of the input** (`age`): keep the loop in
  its own function with only `result ≡ spec input` (invariant `now.cache.old ++ age
  now.e-iterator ≡ age now.args.cache.old`), and put the derived clause (`Fresh`) on a wrapper
  that calls it; the loop's end state is otherwise hard to name.
- **Slices in specs:** `&f[14..42]` after `if f.len() < 42 { return None }` matches
  `take 28 (drop 14 f)` automatically; computed bounds (`min (len, 42)`) do not.
- **Probing a value in a test without printing:** generate tests asserting each bit (or a few
  bounds) of the value and read the ok/FAILED pattern from the test log.

## From `desk` (windows on one screen)

- **A pixel theorem for a stack of layers:** state the screen as "the topmost layer that covers
  the point decides it" (`top_index`, a highest-index search by suc recursion), state the drawing
  as `layers f ws k` (index recursion: layer k over `layers … (k - 1)`), prove one layer's drawing
  is `cond (covers w px py) (own_px w px py) old` (`win-own`), then `layers ≡ top_of` by induction.
  The loop invariant over `draw_windows` is just `Agrees … (layers f ws i)`.
- **A damage theorem by index:** compare old and new lists index by index; the loop invariant is
  "outside the rectangles so far, the windows at every j < i draw the same over anything"
  (`QuietUpTo`), and `layers-congr` turns that into equal screens; `layers-beyond` (via
  `get_elem?-eq-none`) lets both lists be drawn to the longer length.
- **Copies:** `slice.to_vec()` has the contract `result ≡ slice.now`, and a struct of another crate
  with ghost fields (`gfx::Surface { width, height, pixels: s.pixels.as_slice().to_vec() }`) can
  be built from copies of a value's fields: the tactic proves the ghost fields. A `Vec<Window>`
  copy is a loop with the invariant `ws ≡ take i windows` and `take_next`.
- **Join names:** an `if` whose branches return is not joined; for branches that both fall
  through the join is `known.if-NAME.branch` (named after the test, e.g. `if-len`), not
  `after-if-…`. To list the fields a goal's `known` has at a point, write `known.zzz`: the error
  lists them.
- **Proof names follow the code:** renaming a constant in a test (`< MIN_W` to `< 50`) renames
  `known.if-width-lt60`; for a mutation check that should fail on the theorem, change a callee's
  code and spec together (e.g. `clamp_y` to the identity) so the names stay.
- **Two `impl` blocks of one type:** the second's goals are `MODULE-impl-TYPE-2-FN`.
- `as` is reserved in AnTT, including as a binder name (`(as bs : List Window)` fails).
- `#[cfg(test)] mod tests;` helpers that are `#[partial]` and return a `Surface` carry no size
  facts; assert the sizes (`assert!(src.width == dst.width …)`) before calling a function that
  requires them.
- QEMU drags over QMP: `tests/qmp.py press` / `release` hold and release the left button; `move`
  between them sends packets with the button bit set, which `MouseDecoder::left()` reports.

## The desktop (wave 7): one program from several crates

- **A binary crate as a library:** a crate with a `main` sets the program's allocator, so a program
  that depends on another binary's root fails its verdict with ``error: `image` and `desktop` both
  define `global::extern-Held` ``. `//imagelib:image` builds `image`'s sources as a library crate of
  the same name from a genrule copy of `src/main.rt` with `fn main` cut out (awk from its line to the
  next `}` in column 0); the other sources are copied beside it so the root's `mod` lines find them,
  and the specs and proofs are `image`'s own filegroups. `crate_features` only reach `.rs` files, so
  `#[cfg(feature = …)]` is no way out for `.rt`.
- **Values that can't be dropped:** a struct holding a `chan::Sender` or a linear value (such as
  `image::host::Shell`) can't derive `Drop`; leave the derive off and destructure it at the end with
  every field named (`let Web { tabs: _, …, out, … } = self; out.close();`). `..` is not needed.
- **Threads make no system calls:** a spawned closure can't call a function with an `io` clause
  (the clock, `/random`, writes). A worker thread gets the time and random values in messages from
  the main thread and sends back what to write (frames, pictures, log lines); state its pure steps
  with ordinary `ensures` (e.g. `Emitted` / `StackRan` with `[]` as the frames before) and prove the
  writes on the main thread (`send_frames`).
- **Never block both ways:** if the main thread sends to a worker that also sends to it, use
  `try_send` from the main thread with a queue of its own, retried after each batch.
- **Indexing after `&mut self` calls:** a method call that takes `&mut self` loses what was known of
  `self.tabs.len()`; check `if i >= self.tabs.len() { return; }` again after it, give lookups an
  `ensures { (i : ℕ) → result ≡ Some i → i < length self.now.tabs }`, or pass disjoint fields to a
  free function (`prepare_tab(&mut self.tabs[i], &mut self.entropy, now)`).
- **Table updates by entry:** to step one entry of a `Vec` of structs by value, write a function on
  `&mut Entry` (`mem::replace` the field out, step, put it back) with `ensures (e.new.id ≡ e.old.id)
  × …`, and call it on `&mut entries[i]`; the caller then knows `entries.new ≡ set entries.old i e'`
  and `OnlyAt`-style clauses follow from `at_set_same`, `at_set_other` and `length-set`.
- `stack::Output` is not `Clone`: with several sessions on one stack, decide whose each output is
  (the desktop runs one fetch at a time) rather than copying it to every session.
## From `sha384` (SHA-384/512, generic RSA hashes, anchor leniencies)

- **Generalising a proved function without breaking its theorem:** add a parameter (a `Hash`
  enum, a `lax: bool`) to the spec functions on the path, give the old spec name its old meaning
  as an instance (`parse_certificate b = parse_cert false b`, `verify_pss_sha256 = verify_pss
  Sha256`), and keep the old public function as a one-line wrapper with its old `ensures`. A
  closed instance usually reduces by computation, so the wrapper's proof is the default tactic
  or `refl` after `unfolding`; enum-indexed arithmetic such as `hlen Sha256 * 2 + 2` computes too.
- **Threading a flag through a spec chain:** a `Bool` first argument on every spec function
  between the entry point and the rule it changes, and `cond lax (rule_lax …) (rule …)` in exactly
  one function per relaxed rule, keeps the relaxations reviewable; the default tactic proves the
  code functions that branch on the flag the same way. The loop invariant then mentions the flag
  (`ext_list now.lax …`): loop variables are under `now.` by their Rattle names.
- A spec function must be declared above its first use in the file (no forward references
  outside `mutual`); the error says so plainly.
- **A spec name another crate relies on:** if a dependent crate (here fetch) states a theorem
  with a spec name of yours (`parse_all`), you can change that name's definition without touching
  the dependent as long as its proofs use it opaquely; move the old meaning to a new name
  (`parse_chain`) and update every clause of yours that meant the old one. Check with
  `tools/rbuild build //DEPENDENT/...` before committing.
- **Mutations that fail at the theorem:** change a literal or a callee argument in the code
  (an OID byte, `Hash::Sha384` to `Hash::Sha512`, `parse_anchor` to `parse_certificate`); the
  build then fails at the function's own goal. Changing a carried offset (`take` from the end)
  can fail earlier, in a callee's `requires`, which proves less about the theorem.
- **A 0-length const array** (`pub const REFUSED: [&[u8]; 0] = [];`) is accepted, and a `for` over
  it type-checks in tests.

## From p384 (`system/p384`)

- Tuples of 15 components come out as `LongTuple (ℕ × (ℕ × …))` in goals and don't match a spec's
  flat `ℕ × … × ℕ`; 8 components still work. Nest instead: `(Fe, (u128, …7))` in code is
  `Fe × (ℕ × …)` in the spec, read as `t.0.3`, `t.1.6`.
- Scaling p256's field code from 5 to 8 limbs needed no new proof ideas: `columns` (64 `mac`s)
  is still proved by the default tactic, and one `omega only` over the 64 per-step facts of the
  reduction closes `h R ≡ T + Q m` in seconds. Splitting `mont_mul` into `columns`, `redc` (whose
  `ensures` is `h R ≡ t mod m`, `h < 2m` and seven limb bounds) and `sub_if_ge` means the big
  equation is proved once, not once per goal. The inner `mac` facts are named `mac`, `mac-2`, …
  in source order across the function; the outer one of `let uK = mac(…)` is `mac-uK`.
- The default tactic proved P-256's `sub` (Montgomery `el` of a modular subtraction) but not
  P-384's: `sub-el`/`fix-sub` in `system/p384/proofs/Field.antt` prove
  `((A + (M - B)) % M) Ri % M ≡ (A Ri % M + M - B Ri % M) % M` by a two-case `omega` split.
- A helper `bit384(lo, mid, hi, t)` with `ensures result ≡ ((lo + mid 2^128 + hi 2^256) / 2^t) % 2`
  serves both `pow` and `scalar_mul`; its three return goals use p256's `bit-high`/`bit-low` twice
  after rewriting with `lo + mid X + hi X² ≡ lo + (mid + hi X) X` (`three-parts`, by `omega`).
- Which goals the default tactic proves can change once a module answers some of a function's
  goals by hand: after writing proofs for two `parse_key` goals, a third (that p256 also answered
  by hand) showed up as unproved. Copy the full set of hand proofs from the crate you follow.
- Someone else may commit to your branch while you work, and leave other crates modified in the
  tree: `git add` only your own paths, and never `git checkout` a directory.
- For a mutation that renames a branch fact (`if len > 49` gives `if-len-gt49`), rename the name
  in the proof too, so the build fails on the semantics and not on a missing field.

## Notes from wave 8 (desk close button, resize, maximize; desktop)

- **Keep a big picture function opaque:** when a per-pixel spec grows (a window's pixel gained a
  close button and a grip), make the composed function `unfoldable pub` rather than `abbrev`: goals
  that only pass it along (`layers`, damage `changed`) stay small, and the lemmas that need its body
  say `unfolding win_px`. A draw function's `pixels` clause can then be answered by hand as
  `draw_buttons pixels ∙ ap (λ v. deco_px f w px py v) draw_base pixels`.
- **A nested `elim` in a lemma statement needs its type:** `elim o [ … ]` inside `Every P (…).0` is
  rejected ("`elim` needs its type here"); write `elim o as (λ _. T) [ … ]`, or better split the
  spec into a two-line `abbrev` by cases (`toggle_win ws i a w None = …; … (Some r) = …`) and prove
  the lemma by the same cases.
- **Sums that can't overflow:** `fit_w(x, px + gx)` makes the caller prove `px + gx` in range; pass
  the parts and add them in `u128` inside (`(px as u128) + (gx as u128)`), clamp, cast back: the
  goals close automatically and the spec keeps plain `ℕ` sums.
- **Appending a slice to a `Vec`:** a `for &b in bytes { v.push(b) }` loop has invariant `⊤` and
  proves nothing; `v.extend_from_slice(bytes)` gives `v.new ≡ v.old ++ bytes.now`, and
  `v[k..].to_vec()` gives `drop k v` (a bounded transcript: `cond (ltb (2 * M) (length l)) (drop
  (length l - M) l) l`).
- **Rewriting by a branch fact:** when a branch knows `fb ≡ fa` and the goal is about `fb`,
  `rw known.if-X.is (lemma fa …)` can fail on direction; `subst (λ g. Goal fa g …) known.if-X.is
  (lemma …)` states the motive and works.
- **Shell pitfall when backgrounding a QEMU test:** a script with `cat > file` and no heredoc reads
  stdin and hangs forever; write files with a heredoc or the Write tool, and give QEMU
  `stdin=subprocess.DEVNULL`.
- **Double clicks without wall time:** keep the last title-bar press as `Option { id, age }`, age it
  on a `Tick` input from the caller's clock and forget it after two; a press on the same window's
  bar while it is remembered is the double click. The model in a QMP test resets it at every step
  (steps are seconds apart), and `tests/qmp.py dclick` sends the two clicks 50 ms apart.

## Wave 8: names and edit (tips)

- **`elim` on an expression does not generalize it:** `elim (lookup s.0 k) [ None ↦ ?a | … ]` leaves
  goals that still mention `lookup s.0 k`. Write a helper lemma over a variable `(o : Option …)` with
  one clause per constructor (`put_new-root None s k t = refl`) and apply it to the expression.
  `bool-cases b : (b ≡ true) ⊎ (b ≡ false)` then `rw` with the branch's equation is the same trick
  for `cond`.
- **A type without a printable literal:** `(a, b)` in a lemma's statement needs a known type; take
  the pair as one argument (`(b : List ℕ × ℕ)`) and use `b.0`, `b.1`.
- **`rw` on a hypothesis:** `rw e at h` rewrites the type of `h`; use it when the goal is not yet
  determined (e.g. an argument of `agrees-ext` given as `_`) or when the equation's left side is in
  the hypothesis, not the goal.
- **`n + 1` vs `suc n`:** a lemma whose clauses match on `suc` doesn't fire on `j + 1`; state
  `let one : j + 1 ≡ suc j = omega in` and put it first in the `rw` list.
- **Tests in a `#![total]` crate** need `#[partial]` on each `#[test]` (their `assert!`s may abort).
- **Nested structs in a model:** a field whose type has a `Model` (`buffer: Buffer`) appears in the
  outer model's lambda and ghost invariants as that model (`buffer.0`, `buffer.1`); the inner
  struct's own invariant is not visible outside, so export what callers need as an `ensures`
  (`Buffer::cursor` ensures `ok { specs.cursor_ok text result ≡ true }`).
- **Keep an invariant across a `&mut self` method:** a private helper method on `&mut self` would
  need the struct's invariant at entry; code that breaks it for a moment (edit the buffer, then
  move the view) belongs inline in the one public method, or in free functions on fields.
- **Pixel loops:** `Rattle.gfx.specs.Lemmas.Grid`'s `render-step` is generic in the cell function,
  so any cell grid drawn with `draw_glyph` reuses it: copy gfx's `drawn` and `loop-r`/`loop-c`
  invariants with your own `cellf` (see `system/edit/proofs/Draw.antt`); `agrees-ext` closes a row.
- **Contracts with `io`:** `io.old`/`io.new` can be named only inside an `ensures io { … }` clause;
  to state something else about the calls (the disk they lead to), add it to that clause with `×`.
  Other clauses go in the proof's `plain` record (`record { plain = record { state = … }; io = … }`).
- **A store check that pins the state:** after a command whose contract says the store is `s` or
  `next_state s c`, reading the store back (`get(hash) == Some(text)`, `root() == Some(h)`) pins it to
  `next_state s c` in both cases, since `put` of a held object and `set_root` to the current root
  change nothing. That's how `system/edit/demo`'s `save` proves which store a successful save left.
## From pki (wave 9: path building, P-384 with SHA-256, P-384 speed)

- **A walk that may stop early:** write the spec as a recursive `climb … k (c ∷ rest)` that returns
  `Option ℕ` (where it stopped), prove step lemmas for each branch (`climb-stop`, `climb-next`, …),
  and give the code's `while` loop the invariant `check_path … ≡ climb … k (drop k chain)`. The
  meaning (`Some m` → the first m certificates are accepted; any accepted prefix → `Some m2` with
  m2 ≤ it) is two induction lemmas over `climb` (`climb-to`, `climb-from`), kept apart from the
  loop proof.
- **`[] {A = T}` is refused in a `where` helper;** a top-level lemma with
  `(let e : List T = [] in e)` states an empty list of a given type.
- **When a restated clause stops closing by the default tactic,** give the nested Σ a name
  (`abbrev PathOk … = (k) × (k ≤ length cs) × Accepted …`) and write the goal by hand: `elim` on
  the `match-…branch` and rewrite with `known.end-self`. The tactic often found the old flat
  clause but not the new existential.
- **Addition chains are cheap to prove:** a helper `sqmul(a, k, b)` with the plain clause
  `el result ≡ (el a ^ (2 ^ k) % P * el b) % P` closes by the default tactic; the chain itself is
  one hand proof that threads `u ≡ X ^ E % P` through a lemma
  `(X^E1 % P)^(2^k) (X^E2 % P) ≡ X^(E1 2^k + E2) mod P` with each exponent checked by `refl`
  (closed 384-bit numerals compute). Each call gets its own fact name (`known.sqmul-x30`,
  `known.sqmul` for the returned one).
- `mod-pow-mod` in core's Unsigned lemmas is not `pub`; copy its five-line proof. `native.Nat` has
  `pow-succ'`, `pow-add`, `pow-zero` but no `pow-one`/`pow-mul` for ℕ; derive them.
- **Renaming a call renames its facts:** changing `mul(f, acc, acc)` to `sqr(f, acc)` turns
  `known.mul-acc` into `known.sqr-acc`, and the other `mul` in the same loop, which had been
  `known.mul-acc-then-bit384-eq1`, becomes plain `known.mul-acc`. Don't blanket-replace across
  proofs.
- **Timing a crate:** a `rattle_binary` with an unconfined `main` around `std::time::Instant`
  measures on Linux; copy it to `build/NAME.elf` and run `tests/run.sh NAME 0 'marker' build/NAME.elf`
  to time it on the nucleus under TCG. `o3` is per binary (`rattle_binary(o3 = True)`), not per
  library. `perf` doesn't work on this VPS (`perf_event_paranoid` is 3).
## Notes from wave 9 (relayout: pages at a window's width; terminal scrollback)

- **Making a constant a parameter without weakening:** keep the old constructor and spec function
  as the special case (`new = new_at 126 44`, `fresh t b = fresh_at view_columns view_rows t b`),
  restate a clause with the general function of the struct's own fields (`fresh_in self.old`), and
  add a struct invariant tying the parts together (`sized: page.columns ≡ columns`). A lemma such as
  `fit-same` (fitting a page to the size it has is the identity) then shows the old statements are
  the general ones at the old size.
- **A lazily refitted history:** when only the page shown is relaid on a resize, a page coming back
  from the history must be fitted on the way (`back` shows `fit columns rows p`); a lemma that went
  through `back` (`follow-then-back`) needs the premise that the page shown already has the
  browser's size, which the struct invariant gives for every reachable state.
- **Module names clash with predicates:** a spec module named `Blocks` next to a `Blocks`
  predicate imported by the same `Lib.antt` is rejected; pick another module name (`Place`).
- **Wrapping a verified type instead of changing it:** to add state that changes on some of a
  type's internal events (lines scrolled off a `Screen`), a second type that drives it one public
  step at a time (`Screen::feed_byte`) and reads what it needs through public readers
  (`TextGrid::line`, `Screen::size` exposing invariant bounds as a clause) leaves every existing
  proof of the first type untouched. State the pair as a fold: `(grid, lines) ≡ foldl record_step
  (grid0, lines0) bytes`; the loop invariant is that fold's equation and the tactic proves it.
- **Overflow in `r0 + 1 >= rows`:** a cursor read through a reader has no bound in the caller; write
  `r0 >= rows - 1` with `0 < rows` known (from a reader's `bounds` clause) and the goal vanishes,
  while `grind` still matches it to the spec's `not (ltb (row + 1) rows)`.
- **Copying a `Vec<u8>` with a usable clause:** `as_slice().to_vec()` gives `to_vec_gives`
  (`AreClones`), which is awkward; `let mut v = Vec::new(); v.extend_from_bytes(s)` gives
  `v ≡ s.now` directly.
- **`[x] ++ l` and associativity:** `transcript (h ++ [x]) t` prints as `h ++ x ∷ [] ++ …` and is
  `(h ++ [x]) ++ …`, not `h ++ ([x] ++ …)`; state the chain in a `let` with the exact shape and use
  `append_assoc` explicitly rather than hoping `rw` finds it.
- **A slice argument in a loop:** in loop invariants an argument `lines: &[T]` is
  `now.args.lines.now`, but in a loop *measure* references stand for their value: write
  `length now.args.lines`.
- **QMP keys for the model:** `pgup` / `pgdn` send 0xE0 0x49 / 0xE0 0x51; `term::Keymap` gives
  nothing for extended codes, so the caller can test the second byte itself. Log a line on such an
  action: a step that changes only the picture leaves the frame line as it was, and the test would
  not wait.
- **Split a loop body into small functions with exact clauses** (wave 10): a `while` whose body
  pushes a separator, a marker, a name and a number produced goals the tactic could not close with
  the invariant `out ≡ pieces f k`; moving the body into `piece(f, k)` (`ensures result ≡ specs.piece
  f.now k`, defined so that `pieces f (suc k) = pieces f k ++ piece f k`) let the tactic prove the
  loop, and left one small proof (`piece-at`): read the element with `rw known.deref.ensures.value
  at known.element-value.is`, then `get_elem?-eq-get_or l d (at_bound l i g)` turns `get_elem? … ≡
  Some v` into `get_or l i d ≡ v`. Define such specs by index recursion with `get_or`, not by
  `take`/`map`.
- **`#[total]` without a contract makes every bounds goal yours:** a `#[total]` parser with
  `split_at` and `text[n - 1]` left goals (`split_at-requires`, `in_bounds`) "that proofs/ doesn't
  answer" that the same code without `#[total]` proves by default; and a `#[total]` function may not
  call a non-total one. Drop `#[total]` from helpers that need no termination claim.
- **A loop invariant for a helper with a `while`:** `abbrev pub NAME {𝓁} : NAME-given {𝓁, _}` with
  `loop-i = λ now. now.i ≤ length now.args.bytes.now` in `proofs/Invariants.antt`, `NAME-given`
  imported from `Rattle.CRATE.crate.given`.
- **QMP chords:** `tests/qmp.py keys SOCK ctrl-s` presses ctrl then s and releases both; the
  keyboard thread must track Ctrl itself (0x1d / 0x9d) and suppress the typed byte while it is
  down. `delete`, `up`, `down` are E0-prefixed (0x53, 0x48, 0x50).
- **Reusing another demo's Python model at another size:** a model module whose picture reads
  module globals (`W`, `H`, `ROWS`, `COLS`) can be loaded with `importlib` and those globals set
  once (`edm.W, edm.H, … = 640, 448, …`) when every window of that kind has the same size.
- **Fuel loops proved by the tactic (flate, png):** write each loop of the spec as a step function
  `A → Option (Bool × A)` (`Some (true, a)` done, `Some (false, a)` go on, `None` error) run by one
  generic combinator `run step f a` (`run step 0 a = None; run step (suc f) a = continue (run step f)
  (step a)`), and put three lemmas `run-stop`, `run-done`, `run-next` (each with premise `¬ (f ≡ 0)`)
  in the crate's `default_tactic` ruleset. The code loop `loop { if f == 0 { return None } match
  step(..cur) { None => return None, Some((true, n)) => return Some(n), Some((false, n)) => cur = n }
  f -= 1 }` with invariant `spec ≡ run step now.f now.cur` is then proved with no answer files.
  Pass the state by value as a struct (`St { pos, out }`) and destructure it to update a field.
  Deeply nested spec loops written with `cond` inside a `suc` clause were not unfolded by the
  tactic; the step-function shape was.
- **Too long a constant:** a constant with more than `MAX_PROVED_SCALARS` (65536) scalars is
  refused, even in `#[cfg(test)]` code ("no proof can be generated yet for so long a string"). Split
  long test vectors into constants of 60000 bytes and join them at run time with
  `extend_from_bytes`.
- **Byte strings in generated tests:** Rattle's `b"..."` does not take a line continuation followed
  by leading spaces the way Rust does; a generator that wraps long strings must escape a space or
  tab at the start of a continued line (`\x20`) or the test fails without a message.
- **A clause carried through `Option` results:** a property like an output limit is proved
  through every step by the same shaped clause, `ensures limited { (s : _) → result ≡ Some s →
  length st.out ≤ lim → length s.out ≤ lim }`, plus the same implication in loop invariants; the
  tactic proved all of them. Where it did not (a call whose argument is another call's `Option`
  result), make the callee's clause a function of the bound, `(m : ℕ) → ((t : _) → s ≡ Some t →
  length t.out ≤ m) → (d : _) → result ≡ Some d → length d ≤ m`, and answer the caller's goal with
  one application.
- **Mutation check for a derived property:** a mutation of the code alone fails on the `value`
  clause and says nothing about a property like the limit; mutate the code *and* the spec the
  same way and check that the build then fails on that property's clause alone.
- **Requires with several clauses:** answering a `…-requires` goal of a call with two
  requirements wants `record { unnamed-1 = …; unnamed-2 = … }`, not a tuple.
- **`get_elem?` facts to `get_or`:** `known.element-b.is : get_elem? l i ≡ Some v`; a lemma
  `elem-get : get_elem? l i ≡ Some x → get_or l i 0 ≡ x` (by `cc` with `get_elem?-eq-get_or` and
  `at_bound`) turns it into the form specs use; flate exports it as
  `Rattle.flate.specs.Lemmas.Huffman.elem-get`.
- **Chaining a per-call invariant through several commands (`Every` / `Carries`):** to say "every
  intermediate disk satisfies P", define `Every f P d calls` by recursion on the calls (P of `d`,
  then `Every f P (disk_step f d c) rest`) and pack `Carries f P d before after d' = (calls) ×
  (before ++ calls ≡ after) × (disk_after f d calls ≡ d') × Every f P d calls`. Then
  `carries-join` (append), `carries-map` (weaken P) and one lemma per call shape (`pwrites-every`)
  compose like `Moves` does. When a case loses the fact that the last disk is the good one, prove
  `Carries` for a stronger Q first and `carries-map` it down.
- **A clause can't name a `Vec`'s `to_vec`:** when an `ensures io` must name the bytes a callee
  was given, copy them with a one-line `fn copy(bytes: &[u8]) -> Vec<u8> ensures { result ≡
  bytes.now }`; `to_vec`'s result is not tied to its input in a clause the tactic sees.
- **Weakening a call list from screen `v'` to screen `v`:** when a callee may give the screen up
  (`Within v v'`: `v' ≡ v` or `v' ≡ None`), map each segment predicate case by case: with
  `v' ≡ None` the screen case `OnScreen None c` is `⊥`, so `segment-map` with `absurd` turns it into
  any other. Write the `Ran` map by matching all 8 nested `inr` cases; give `prints-within` its text
  explicitly (`response s c`, `cond ok good bad`): `_` is not inferred through the case split.
- **`rw … at h` needs `h`'s type known:** `rw (…) at (f _ _ … x)` fails with "the hypothesis's type
  is not yet determined"; rewrite the callee's fact first, then pass it to the lemma with a type
  annotation on the `let`.
- **A third case in a spec used by older answers:** turning `A ⊎ B` into `A ⊎ (B ⊎ C)` breaks every
  answer `inr x`; they become `inr (inl x)`. Grep the proofs for the spec's name first.

## Wave 11 (text: UTF-8, character font, edit by character)

- **Large const tables in specs:** `types.MOD-NAME` only exists for a const array of at most
  10000 integer entries. A 16-row glyph table of 706 glyphs (11296 bytes) is too large as
  `[u8; N]`; pack each glyph into one `u128` (`[u128; 706]`) and read a row with
  `v / 2 ^ (8 * (15 - row)) % 256` in the spec and `(v >> (8 * (15 - row))) % 256` in code. Proofs
  use `MOD-NAME-value {𝓁}` from `Rattle.CRATE.crate.contracts`.
- **A spec module must not share its name with a type or record** of the crate (`Utf8.antt` next to
  `struct Utf8` clashes): name it for what it holds (`Decode.antt`).
- **Byte machines over literal bytes:** to prove `foldl step s [0xE2, b1, b2] ≡ …` for symbolic
  `b1`, `b2` in a range, collect the comparison facts as booleans (`leb 128 b1 ≡ true`,
  `ltb b1 192 ≡ true`, `eqb b1 … ≡ false`) and write `rw (facts) refl`: the `cond`s fire one by one.
- **An invariant through a `cond` chain:** a lemma `cond-good : (b : Bool) → P x → P y → P (cond b x y)`
  (dependent on nothing else) keeps per-case proofs small; split with `bool-cases` only where the
  branches' facts are needed.
- **`Vec` results that are sliced:** after `let v = f(...)` (a `Vec`), `v.split_at(k)` goes
  through `deref`: the known record has `known.deref.result.now` and `known.deref.ensures.value`
  (`deref.result.now ≡ f-v.result`); lengths from `v.len()` are about `f-v.result`, so hand
  `ap length known.deref.ensures.value` to `omega`.
- **Counting loops and overflow:** a `for` loop that counts (`n += 1`) needs `n ≤ …` to rule out
  overflow; a `while j < len` loop with invariant `n ≤ j` is easier than bounding through the
  iterator.
- **`rbuild run` runs remotely:** an output path given to a program run with `tools/rbuild run` is on
  the build host; write to `/tmp/...` there and `scp` it back.

## From gz (wave 12: content codings in fetch)

- **A new case split inside a big machine: hide it behind an `unfoldable` field value.** Making
  `done` decode (an `Option` result) blew up `grind_qf` in a dozen machine lemmas. Writing `done f r
  = record (shut f) { phase = OVER; status = done_status f.params.cap r }` with `done_status`
  `unfoldable pub` kept every field projection computing, so all the lemmas that don't look at the
  status went through unchanged; the few that do get one lemma each (`done-finished`,
  `done-answer`, with `unfolding done_status`).
- **An `unfoldable` spec used by a code function:** put `NAME-is : NAME x ≡ body` (proved with
  `unfolding NAME` and `refl`) in the crate's `default_tactic` ruleset (`proofs/Lib.antt`); the
  code's goal is then proved by the tactic with no answer file.
- **Show a callee's bound in your spec without checking it in your code.** `within lim (gzip lim
  b)` (`Some d` only if `length d ≤ lim`) in the spec, plain `flate::gzip(b, lim)` in the code: the
  tactic proves code = spec from flate's `limited` clause, and spec lemmas get the bound by cases
  on `within`, with no lemma about flate's spec. Useful whenever a crate's property exists only
  as a code clause.
- **Restating a clause whose old form is false:** give the new relation a name with a function by
  cases on the parser's result (`Decoded (Ok q) r cap = DecodedFrom q r cap`, `Decoded (Err _) _ _ =
  ⊥`) rather than a Σ, so a `subst (λ x. Decoded x r cap) e a` moves it between `finish (feed …)`
  and `parse_http …`, and add the lemma that recovers the old statement in the old case
  (`decoded-identity`). Another crate that named the old type inside a `λ` (nav's `held-of` call)
  breaks: grep dependents for the lemma's name first.
- **`rw (a, c) at d` rewrites too much** when the test's function is also inside the other branch
  (`complete` inside `finish`). Prove a shape lemma `after_feed f ≡ conclude f` by `rw (a, c) refl`
  (both sides change alike) and move the fact with `ap (λ g. g.status) (sym shape) ∙ d`.
- Test helpers in `tests.rt` can be shared with a second (generated) test module: mark them
  `pub(crate)` and `use crate::tests::{…}`.

## From jpeg (wave 12: baseline JPEG, Huffman by Annex C, integer IDCT)

- **Checked reads make bounds disappear:** `at(b, i)` (`i < len ? b[i] : 0`, ensures `≡ get_or b i
  0`) and `at2(b, a, c)` (the sum `a + c` taken in `u128`) let a decoder read headers at any offset
  with no requirement on the offset; the spec reads with `get_or … 0` likewise. A `bit(d, p)` that
  gives 0 past the end did the same for the entropy decoder (no `e ≤ 8 · length d` premise to carry).
- **Signed fixed point is free:** `i32`/`i64` arithmetic appears as ℤ (`+ℤ`, `*ℤ`, `>>` as
  `floor_div x (2^n)`); with a spec `Bound m x = (neg_ℤ (pos m) ≤ℤ x) × (x ≤ℤ pos m)` on inputs and
  outputs of each small function (a butterfly, a descale), the default tactic proved every
  overflow and equality of the IDCT and the colour conversion. Mutation checks on constants can
  produce *equivalent* mutants (91881 → 91880 gives the same `>> 16` on the whole input range,
  and the build rightly passes): mutate by more.
- **Bounded products without hand proofs:** `fn mul16(a, c) requires { a ≤ 65536 } requires
  { c ≤ 65536 } ensures value { result ≡ a * c } ensures small { result ≤ 2^32 }` (and a `div`
  with `ensures small { result ≤ a }`) proved by the tactic; calling them turns every later
  overflow goal of sums of products into a linear one. Likewise a 3-way `if c == 0 { x[0] } else
  if c == 1 { x[1] } else { x[2] }` helper gives facts about `get_or x c 0` for a variable `c < 3`
  from facts about entries 0, 1, 2 (a ghost invariant over literal indices).
- **Ghost invariants on a decoder's geometry struct** (`Frame`: sampling factors 1 or 2, MCU
  counts ≤ 2048, blocks per MCU ≤ 12) were proved at the struct literal by the tactic once the
  values came from helpers with bound clauses (`prod`, `mcu_count` by cases `m == 1`/else, `max3`
  with an implication clause), and then bound every index in every function taking `&Frame`.
- **Destructuring a struct with a `get_elem?` read inside a long function** gives one
  `element-…` fact per read joined over `if` branches; a function with many such reads in
  branches (`frame_of`) failed on `returns` until each read was moved into a helper with an
  `ensures { result ≡ get_or … }`.
- **Annex C as the spec, puff as the code:** specify the Huffman decoder by HUFFSIZE/HUFFCODE
  (C.1, C.2) and "the first index whose size and code match", and prove once (`find-all`, by
  induction over the lengths, with `size-at`/`code-at` from `get_or-append(_right)` and the
  `sizes_upto`/`codes_upto` growth lemmas) that the search finds exactly `first_code l + j`,
  `j < BITS[l]`; the decoder's loop invariant is then flate's (`decode-hit`/`decode-miss`).
- **Never `git checkout FILE` to undo a mutation** while other edits to that file are uncommitted:
  it wipes them. Commit first, and undo the mutation with the reverse `sed`.
- **A mutation that renames the code's facts fails for the wrong reason:** flipping `!=` to `==`
  renames `known.if-not-eq…` fields, so the build fails on a missing field, not on the clause.
  Mutate a value instead (an offset `at` → `at + 1`), which keeps every field name.
- **`data` is a reserved word** in AnTT (not usable as a binder); `where` and `no` likewise bite.
- **Abstract state with no ghost field:** when a struct can't hold the abstract value (an index of
  objects on a disk), quantify it in the contract: `(d s) → Holds d self.now s → ReadsOk … → …`,
  and split `ReadsOk` over consecutive call lists with a `reads-ok-split` lemma that takes the
  first list's `Reads` (so the disk does not move between them).
- **A loop's invariant over a ∀-disk fact:** put the whole implication in the invariant
  (`ScanInv … = (e ≤ size) × Reads … × ((d) → ReadsOk … before now → … → P d x e)`); each turn
  splits `ReadsOk` into the part before the turn and the turn's reads.
- **`rw (sym same)` on a tuple equation** fails with an undetermined implicit; derive each
  component's equation (`cc only (is)`) and `rw` with the three.
## Wave 12 (`rich`: inline spans in doc, links as spans in browse)

- **Keep the code's branches in the spec's `cond` order:** a byte machine (`specs/Inline.antt`'s
  `ink_step`) whose code is an `if`/`else if` chain in exactly the spec's order is proved by the
  default tactic with no answers at all, method by method (`put`, `begin`, `end_link`, `step`).
- **Several values in one number:** a cell is `cp + 2^21 · mark` in a `u128`; the code reads
  `c % 2097152` and `c / 2097152 / 8`, the spec `cell_cp`, `cell_link`. A `mark` method with a
  second clause `ensures bound { result < 2 ^ 70 }` lets the caller's multiplication be shown not to
  overflow without unfolding the mark.
- **Turning a spec value into a `usize`:** `(link - 1) as usize` needs `link ≤ 2^64` in the spec as
  well (`link_of c = cond (0 < l && l ≤ 2^64) (Some (l - 1)) None`); add the bound to the spec rather
  than trying to prove it from elsewhere.
- **Threading a counter through a layout:** when every block needs the count of what came before
  (link numbers across a document), write the spec as `layout_from ls d` with `ls` threaded, and
  the old name as `layout_from []`; the code's loop invariant is `now.out ++ layout_from now.links
  now.rest ≡ layout now.d`, and every theorem gets a `_from` form proved by induction on `d`.
- **A second `impl` block's names:** its goals and invariants are `MOD-impl-TYPE-2-FN` (gfx's
  `chars-impl-Surface-2-draw_styled`), not `MOD-impl-TYPE-FN`.
- **Run-time guards instead of lemmas:** proving that every link number a cell carries is below
  `length links` would need a lemma through the whole inline machine; `browse` checks
  `k < links.len()` where it selects or follows a link, and the spec has the same `cond`. The
  invariant (`SelOk`) then holds for free.
- **Check a pixel theorem's meaning with a model:** the doc demo's picture is compared, every
  pixel, with `system/doc/demo/check.py`, which models the inline machine, the styled glyphs and
  the underline from the README alone. Run the demo on Linux (`tools/rbuild fetch
  //doc/demo:demo FILE` then `FILE out.ppm`) before any QEMU test: it is seconds, not minutes.
- **Simulating a record-state machine over an encoding** (html's `esc-ink`: doc's `ink_step` over
  escaped bytes): prove one step as a Σ, `(j : Ink) × (foldl ink_step i (esc (b ∷ r)) ≡ foldl
  ink_step j (esc r)) × … × Calm j`, giving the next state by name (`put i b`, or
  `record (put (record i { mode = 1 }) b) { mode = 0 }` after a `\`); `rw` with the state's
  hypotheses (`i.mode ≡ 0`) and the byte's `eqb … ≡ false` facts (each by `grind` from `special
  b ≡ false`) makes the `cond` chain compute, then `refl`. The induction moves the claim back
  along the step's equation with `subst (λ x. P x) (sym e)`, not `rw`, since the goal's `foldl`
  may already be partly computed.
- **Tuple projections are flat:** a value of `(j : A) × B × C × D` built as `(j, b, c, d)` is
  read as `.0 .1 .2 .3`, even when `D` is itself a pair (`Calm j`): `.3.0` is its first part.
- **Proving a translator against another machine via an automaton** (html wave 13: marked words
  rendered as doc mark-up): define a small automaton over your own items (a record `MS` with a
  state number, plus the data the target machine collects), prove a one-item simulation
  `Rel L m i → Rel L (astep m x) (foldl ink_step i (rnd x))` once, and lift it with induction.
  The builder then only has to keep "the automaton accepts the current block and is in state
  `cond flag 1 0`", which is cheap to re-establish per step, and every theorem about what the
  other machine shows follows from `inline-render`.
- **Projections of a `cond` do not compute:** `(cond c (record s {…}) (record s {…})).blocks`
  stays stuck even when both branches have `s.blocks`. Case on `c` (`bool-cases`) and `rw` with
  the case in every proof that looks at a field, or keep such `cond`s out of specs that many
  invariants inspect. A Python generator for the repeated case split (one per style) saved
  writing it five times.
- **A field-irrelevant record update converts:** a proof of `P s` is accepted for
  `P (record s { wb = on })` when the abbrev `P` never projects `wb`; but not when `P` is an
  abstract family variable, so a generic eliminator over "updates P ignores" does not work.
- **Shadowing `ap`:** a variable named `ap` in a lemma (an "a-paragraph" fact) silently shadows
  std's `ap`; the error is "applied to an argument but has type …". Do not name variables `ap`.
- **A variable named `d` in a generated case split** clashes with an outer `d` (the tokens read
  so far): pick binder names that no caller uses (`cd`).
## Wave 13 (`lazy2`: the shell on the lazy store)

- **Restating a loop's contracts for "every state the index describes":** wrap the old clause,
  unchanged, in `ForAll f j before after (λ s d'. (s') × OLD … s … s' × (stopped ⊎ Holds d' j' s'))`
  (`specs/Loop.antt`). Two lemmas do most of the work: `join2` (two calls' `ForAll`s, the second
  for the journal the first left, give one for both, threading `Holds` through `disk_after`) and
  `split2` (`ReadsIn` over `a ++ b` splits). Every old goal answer then becomes "open the `ForAll`s,
  apply the old lemma, close": keep the old generic lemmas and re-answer only the goals.
- **`elim (f x) [ … ]`:** an application under `elim` needs parentheses; `elim f x [` parses as
  something else and fails with an unrelated error.
- **A λ inside a `let` needs a type** (`let g : (d : List ℕ) → … = λ d ok. …`); without one,
  inline the λ as an argument. The same for `let x = elim …`: annotate it.
- **A constructor's name can't be a variable** (`zero`, `suc`): a `let` or λ binding it fails;
  use `z`.
- **Implicit text or screen arguments** (`{t}`, `_` for a `Within`'s screen) often can't be
  inferred through a `ForAll`: make the lemma's arguments explicit and pass them.
- **`omega` knows `%` by a literal:** `k ≡ at % 65536 → k ≤ at` and `(at - k) + k ≡ at` are
  `omega (known.k.is)`; no mod lemma needed.
- **Put a length outside the device assumption:** if a callee's clause gives `length r ≡ len` only
  under `ReadsOk …`, the caller can't meet a `requires` on that length (`record_want`'s `≤ 9`);
  state it unconditionally, `(r) → result ≡ Some r → (length r.0 ≡ len) × ((d) → ReadsOk … → …)`.
- **A window of bytes read before** is a loop variable with invariant `(d) → ReadsOk f d before now →
  w ≡ read d base (length w)`: a slice is `take len (drop k w)`, and `drop-take`, `take-take`,
  `drop-drop` (native.List) turn it into `read d (base + k) len` (`proofs/Window.antt`'s
  `window-slice`). The initial goal (`[]`) is proved by the default tactic.
- **Nucleus disk cost:** under QEMU each disk request costs about 5 ms whatever its size up to the
  64 KiB aligned window; a scan of small reads is slow (two reads a record: 30 s for 3000 records),
  a large buffer that `read_exact` refills by `resize` is slower still (50 s for 1 MiB windows);
  one aligned 64 KiB read at a time is best (13.7 s).

## Wave 13 part 4 (`htmlblocks`: block elements in html)

- **Extend a proved state machine with a second component instead of new fields.** The block
  context went into a separate struct beside the builder (`(Builder, Ctx)`, specs over
  `Builder × Ctx`), not into `Builder`. The old step functions (`on_start`, `flush`, …) and all
  their lemmas stayed untouched; the new dispatcher is `(on_start p.0 n attrs, after_old n
  p.1)`, whose projections compute. New fields would have needed `ensures keeps` clauses on every
  method, since `(cond c (record s {…}) …).f` does not compute.
- **One invariant, primitive step lemmas, then compositions.** `Inv base d p v` = links/normal/
  spans (`AllOk`) × words (`TextOk` against the visible text) × same context. Prove it once per
  primitive (new block, text, bold, cell, raw bytes) and each element is a one-line composition;
  the default tactic proved all the code (`new_start`, `Ctx::li` with `pop`/`push`) with no
  answers.
- **A cond on a field that both machines share:** prove the lemma by clauses on a `Bool`
  argument (`cell-at b`), then `subst (λ b. Inv … (cond b …)) e` to move it to the real field.
  `rw (e, e')` there left `cond true …` terms that took over 200000 steps to compare.
- **`rw e` on a goal also rewrites the result type of a lemma you pass**: give such a lemma's
  result through `rw e at x` (`span-move` with `s.pre` in its type).
- **Write the implicit `_` state arguments of a composed lemma yourself** (`inv-block base d
  (say (block p) rule) (vtext (vblock v) rule) …`): records with many fields are not inferred.

## Wave 14 (pageimg) tips

- **Give the loop invariant and let `auto` do the rest.** With the invariant in
  `proofs/Invariants.antt` and a couple of rewrite lemmas added to the crate's default ruleset
  (`proofs/Lib.antt`, e.g. doc's `layout-pics-nil`, browse's `fig-pic-past`), most new goals of
  `layout_pics`, `draw_pics` and nav's `image_*` were proved without a manual proof.
- **Call names in knowns are numbered by call order** (`as_slice-in-Done-2`). Adding a call to a
  function with a manual proof renames the knowns after it and breaks the proof; put the new calls in
  a helper with a `kept` ensures clause (nav's `note_title`) and bridge with that clause instead.
- **`↔` is a pair**: `.0` forward, `.1` backward (there is no `.2`).
- **Several `requires` clauses are not a tuple**: to take `.0`/`.1` of the precondition, write it
  as one clause `requires p { (a) × (b) }`.
- **Guard the spec where the code guards**: a spec function used in a pixel formula (browse's
  `fig_k`, `fig_on`) needs the same bound checks as the code (k ≤ 1100, block_start ≤ i), or the
  overflow and offset goals can't be closed.
- **A struct field with a ghost bound** (browse's `Pic` with `small`: sides ≤ 16384) is the easy
  way to make the arithmetic on an image's size fit in usize goals.

## Wave 15: puthash (a log read from its headers)

- **Restate an existential as a data family with the witness as an index.** `Scanned`'s "the index
  came from the headers" is `Walk d e x ok` (`image/specs/Lazy.antt`), an inductive family whose
  last index `ok : Bool` is ghost (what every object on the way would hash to). The loop invariant
  carries `(ok) × Walk d e x ok × (ok ≡ true → ...)`: a step just builds `walk_put`/`walk_root` and
  updates `ok` with `&&`, and no step has to decide anything about objects it didn't read.
- **Split a parser into its header and the rest once, at spec level** (`store`'s `parse-head : parse
  b ≡ after_head (head (take 45 b) (length b)) b`). Every header-only reader then rewrites with this
  one lemma and its corollaries (`head-put`, `head-bad`, `head-none`) instead of opening `parse`.
- **Pin field offsets with one fact about the hash.** `length-sha256` (unfold `sha256`, refl) is the
  only place the theory looks inside `sha256`; everything else (`parse-put-at` and the like) stays
  true for any 32-byte hash.
- **`omega` can't see through an equality of a data value** (`head ... ≡ Some (PutHead h n)`):
  `subst` `head_len` through it first to get a plain arithmetic hypothesis.
- **`data` is a reserved word** in AnTT: name a variable `dat`.
- **A rollback needs its own contract.** `Index::truncate`'s `self.new ≡ (take k self.old.0,
  self.old.1)` plus a lemma that `take (length x0) (add x ...)` gives back `x` (`index-undo`) is all
  a "drop the last entry" step needs.
- **Mutation checks are cheap with a script**: apply a list of (file, old, new) edits, run `tools/rbuild
  build //crate`, print the `-->` locations of the errors, `git checkout --` the files.
## Stage 5 (progjpeg: progressive JPEG) tips

- **Generalising a spec that another crate names.** nav's spec imports `jpeg.specs.Jpeg.decode`,
  so changing `jpeg::decode`'s clause would have broken nav. Instead: `git mv` the old spec file
  to a sibling (`specs/Baseline.antt`, `decode` renamed `baseline`), and redefine the old name in
  the old module (`decode lim b = either_of (baseline lim b) (progressive lim b)`). The clause
  text, and every crate that names it, stay unchanged. Keep the old contract on the old code
  under a new name (`decode_baseline`), and add an `ensures baseline { specs.baseline … ≢ None →
  result ≡ specs.baseline … }` clause to the new function.
- **A glob `pub from X use *` works only for modules below the file's own.** A sibling module's
  names have to be listed by name, or re-exported from the parent `Lib.antt`.
- **A glob that clashes** (two modules exporting `or_else`) fails only where both are imported:
  rename one (`either_of`).
- **A writing helper that does nothing out of range** (`put`, the mirror of `set`) saves every
  index-bound proof. To prove it, add native.List's `set_of_length-le` to the ruleset.
- **ℤ products in i64**: a lemma `Bound m v → p ≤ n → Bound (m * n) (v *ℤ pos p)` (jpeg's
  `bound-scale`, proved by `positive_part-mul`/`negative_part-mul` and `mul-le-mul`) in the
  ruleset, and a helper fn (`scale`) whose `requires` states the bounds, turn every overflow goal
  on `v as i64 * p as i64` into a linear one.
- **Walk lemmas by fuel with a `where` helper on the step's result.** `on : (o : Option …) →
  step w ≡ o → continue (run step f) o ≡ Some v → (IH for every u) → goal`, with the IH passed as
  `λ u. lemma … f u v` (the λ fixes the quantifier order); `on None` is absurd and `on (Some r)`
  is `grind_qf (step-lemma, ih r.1, h)`.
- **A λ inside `grind_qf (…)` needs a type**: bind it first, `let k : A → B = λ x. … in
  grind_qf (…, k)`.
- **A goal the tactic leaves only for want of a lemma about the specs** (decode's `sequential`
  clause): answer it in proofs/ by eliminating `known.match-….branch` and `cc` with each branch's
  `is` and the callee's `ensures value`. It is simpler than putting the lemma in the ruleset,
  where `grind` did not apply it to the goal.
- **Mutation checks as a script**: a list of (file, exact text, mutated text), each applied,
  `tools/rbuild run //crate:crate.dev -- --only MODULE`, then restored from the copy in memory
  (never `git checkout` with other uncommitted edits). With `--only`, the 14 checks took about
  as long as one full build.

## Wave 16: deskstore (the desktop's shell on the lazy journal)

- **Reuse a function's contract by giving it a display that makes no call.** Rather than a copy of
  `handle_line` with no screen (as `handle_line_shown` was), `Display` became an enum with a
  `Window(Vec<u8>)` case that only collects bytes, and `fb_of (Some (Window _)) ≡ None`. Every clause
  already stated with `fb_of display` then holds with `v ≡ None`, and the copies and their proofs
  could be deleted. `mem::replace(display, None)` then a `match` on the taken value is the pattern
  that type-checks for updating an enum behind `&mut Option<_>`.
- **A restatement that adds a clause about the store after** (the in-memory shell's `state` / disk
  clauses) can be one abbrev with a `P : State → State → Type 0` argument (`LazyRanThen`,
  `LazyAfter` in `image/specs/Loop.antt`); the lemma that proves it from the base form takes `P` and
  a function from `Ran …` to `P s s'` (`lazy-ran-then`), so each caller only supplies that function.
- **A crate's `proofs/` are not visible to another crate.** `from Rattle.image.crate.proofs...` fails
  in `//desktop`. If a dependent crate needs a composition lemma, put the composed function in the
  crate that has the lemma (`files::save_current`) so the dependent's contract is proved by the
  default tactic from the callee's identical clause.
- **The fields a `known` has**: write `known.zzz` as the proof; the error lists "the fields that can
  be named here" (`--only NAME` keeps it fast). A `&mut` argument's value after the call is
  `args.x.new` at the end, `known.borrow-CALL.new` right after the call.
- **`--only` filters goals, not files**: an error in any proof module still shows, so `--only` is a
  quick check of all the proof files too.
## Wave 16 (pix2: Adam7 PNG, GIF) tips

- **Extend a decoder by a dispatching spec, and keep the old one by name.** png's old `decode` spec
  became `plain` (word for word), and `decode lim b = cond (eqb (get_or b 28 0) 1) (interlaced
  lim b) (plain lim b)`. The old statement is then a one-line clause (`eqb (byte b 28) 1 ≡ false
  → result ≡ specs.plain lim b`) that the default tactic proves, and nav's clause, which names
  `png.specs.decode`, covers the new files with no change.
- **Reuse proved functions on a sub-image.** Each Adam7 pass is unfiltered and unpacked by the
  existing `unfilter` and `pixels` on a slice `&raw[off..off + len]`; the only new facts were the
  slice bound (a monotonicity lemma on the recursive offset spec, `pass_off-le`, by induction on
  the second argument with an `omega` case split) and the length `ph * (rb + 1)`; three short
  manual answers, everything else by the tactic.
- **By-cases helpers need equality tests.** A code `if p <= 1 { .. } else if p == 2 ..` against a
  spec of `cond (eqb p 1) ..` chains left the `≤` branch unproved; `if p == 0 .. else if p == 1 ..`
  proves. If the last `else` stands for one value only, add `requires { p < 7 }`.
- **A read helper makes a loop prove itself.** A copy loop with the "byte d back" read written
  inline (two `if`s and an index) left `loop-i-preserved` open; moving the read into `fn back(out,
  d) -> u8 ensures { result ≡ get_or out.now (length out.now - d) 0 }` closed it with no proof.
- **LZW without a ∀-invariant over the table.** Keep each entry as (start, length) of its string in
  the output and output a code by flate's `copy` (overlapping, so the KwKwK code is the same
  copy): table reads go through a checked `entry(t, i)` (`get_or t i 0`) and the spec reads with
  `get_or` too, so nothing about the table's contents has to be carried. Bounds that matter for
  memory (`length starts ≤ next ≤ 4096`, `length out ≤ n`) go in the step's `kept` clause and
  the loop invariant. Add flate's `copy-length` to the ruleset for the length after a copy.
- **Field names past the truncation.** `w3.zzz` lists a record's fields, but a long record is cut
  at about 3 KB; the names follow the call order with `-2`, `-3` (`starts-else-starts-2`,
  `match-decode-then-starts-2`, `in-Some-decode-2`, `to_surface-in-Some-2`): guess, and the next
  error shows the next level.
- **Clause names outside your spec**: a clause sees only `specs.X` of its own crate; for another
  crate's spec function write `ghost { from Rattle.png.specs.Png use piece, argb };` and use the
  bare name (re-exporting from the spec module does not make `specs.piece` work).
- **Equivalent mutants**: `z.out.len() != n` → `< n` passed the build, rightly: the output never
  exceeds n (a proved invariant). Mutate to a non-equivalent value (`+ 1 < n`) instead.

## Forms (wave 17)

- **`open` is a reserved word in AnTT**; a record field called `open` fails to parse with an
  unhelpful message. Glob imports (`from X use *`) clash silently on short names such as
  `close`, `kind_of`, `on_start`: prefix a new spec's names.
- **An invariant that is projected (`h.0`) must be `abbrev`**, not a plain definition, or the
  projection does not reduce.
- **`rw` cannot rewrite inside a hypothesis's list index**; `subst (λ l. …)` with an explicit
  motive does. `subst (λ r. _)` cannot infer the hole: write the motive out.
- **Big `grind_qf` machine lemmas hit their step limit when a definition gains a branch**: make
  the definition `unfoldable pub` and add a `*-is` lemma to the crate's `default_tactic` ruleset
  (fetch's `request-is`, `may-follow-is`, `refusal-is`), so code proofs still see inside it.
- **After a `&mut self` call, a vector field's length is unknown again**: re-check `i <
  self.tabs.len()` after each such call (even `self.log(...)`) before indexing.
- **Drawing proved local by construction**: draw onto a `Surface::new` of the rectangle's size and
  `blit` it; `blit`'s clause gives "every pixel outside the rectangle is unchanged" with no loop
  invariant on the caller's side (`FormView::draw`). The painting helper needs only a
  width/height-preserving clause (one loop invariant).

## Cookies (wave 18)

- **A new field on a machine record breaks every `record f {…}` lemma on the path it changes**.
  Here `conclude_with` updates `jar`, and the cases of `conclude-with-answer` and
  `conclude-with-url` had to be called on `record f { jar = … }`. Those records have the same
  `status`, `params` and `url`, so the rest went through unchanged.
- **`×` tuples project flat**: in `A × B × C × D`, h.2 is C, not `h.1.1.0`.
- **Restating a theorem whose bytes change**: keep the old body as `X_plain` and prove
  `premise → X ≡ X_plain`. Fetch's `sent-no-cookies` takes the premise
  `sent_cookie_value f ≡ []` and is just `rw c refl`. After the rewrite, `cond (eqb (length [])
  0) [] […]` and `l ++ []` both compute away, so do not add `append-nil` to the `rw` list (it
  fails with "no occurrence").
- **A crate's specs must re-export another crate's function before code clauses can name it as
  `specs.f`**: add `pub from Rattle.jar.specs.Cookies use cookie_header` to `specs/Lib.antt`.
- **Copy a `Vec` of structs with a loop**: `out.push(copy_x(x))`, invariant
  `now.out ++ now.x-iterator ≡ now.l.now`. The default tactic closes it.
- **A consuming builder** (`fn with_cookies(self, …) -> Secure` with `let mut s = self; s.f.x = …;
  s`) proves `result.core.fetch ≡ record self.core.fetch { … }` with no hand proof. Callers can
  chain it onto a constructor without changing the constructor's clause.
## TLS proofs (wave 18, tlsproof)

- **Commit before any mutation script that restores with `git checkout`**: it also wipes your
  own uncommitted edits to that file (a run here lost a set of new clauses that way).
- **A relation that has to compose across calls: state it as an implication.** `WireStep p w o p'
  w' o'` (Σ over a trace) was not found by the tactic when chaining `fail`, `on_message`, ... in a
  loop; `WireFrom` ("every trace that led to the state before extends to one leading to the
  state after") composes by application (`wf-trans`), and loop answers become `let w = wf-trans
  ... inv.N call.ensures.wire in grind`.
- **Adding a field to a loop invariant shifts every `inv.N` after it**; add new parts at the end.
- **Adding a ghost field to a struct** makes every hand-written invariant record (`record {
  state_ok = ..; .. }`) miss the field, and every function that builds the struct gets an
  `invariant_of-*` goal; write a small `ts-*` lemma per phase change and give the record field
  `rw (ext, ..) (ts-x ...)` where `ext` is the "new transcript ≡ old ++ msg" fact.
- **`rw e t` fails when the term to rewrite sits in the type of `t`, not the goal**: use
  `subst (λ x. P x) e t` with the motive written out.
- **Proofs modules must not import each other in a cycle**: a lemma that `proofs/Client.antt`
  also has, needed in a module that Client imports, has to be copied (or moved to the lower one).
- **Hand answer for a `match` with many arms**: `elim known.match-phase.branch [ inl way ↦ ..
  | inr (inl way) ↦ .. ]`; when `grind` gives up on one arm, split the nested `if` in that arm the
  same way and `rw (w.end-self, w.end-out)` into a reflexivity lemma.
- **`requires` on a private helper is free when the only caller has already checked the fact**
  (`on_server_hello` got `get_or msg.now 0 0 ≡ 2`, which `on_message` tests before calling).
- **(tlsproof2) A new ghost field over a field that `&mut` record methods change** (`keys_ok`
  over `read.keys`/`write.keys`): give the record methods a one-line clause (`ensures keys {
  self.new.keys ≡ self.old.keys }`) and put two small lemmas in the ruleset (`ko-keys`: keys
  equal → invariant kept; `ko-close`: an unkeyed new phase keeps it). Then every goal for `fail`,
  `close`, `on_alert`, `on_record`, `on_content` and `send`'s exit was found by the default tactic;
  only the phase-changing methods' hand-written `record { … }` needed a `keys_ok = …` line.
- **A loop whose invariant restates the struct invariant (`step`'s `loop-fuel`) gets slower for
  `grind` with every part added**: after adding an eleventh part, the old one-word `grind` answer
  hit its split limit. Answer the tuple part by part, `(grind, …, grind, grind (k))`, with the new
  part's fact named (`way.ranges-returned-self.self-invariant.keys_ok` after the call in the loop).
- **`send`'s loop changes only `self.write`; a struct invariant over `write.keys` needs the loop
  invariant to carry `now.self.old.write.keys ≡ now.args.self.old.write.keys`** (the other fields
  are framed automatically).
- **Every return of a loop is its own goal for a returns-clause** (`returns-in-Closed-…`,
  `-in-More-`, `-in-Bad-`, and the end): the loop invariant is `known.loop-fuel.invariant` (the
  current self is `known.loop-fuel.self`), after a call it is `known.ranges-returned-self.self-invariant`
  (a record with the ghost field names), and a return after `self.inbuf` changed has `end-self`
  equal to `record known.loop-fuel.self { inbuf = … }`, which a lemma over any `c : Client` takes
  directly. State such a clause as a lemma over `(c : Client)` and the five invariants as
  arguments; each goal is then one line.
- **A spec name may clash with a constructor** (`Connected` is `Event::Connected` in `tls`):
  pick another (`EstablishedOk`).
- **A cross-crate clause built from another crate's clause can be free**: `trust`'s new
  `Connection::step` `secure`, `authenticated`'s `secure` and `is_connected` were proved by
  `trust`'s default tactic from `tls`'s new `step`/`handshake_ok`/`is_connected` clauses, with no
  proof file change.

## Controls in the page (wave 19, forms2)

- **`rw e` with `e : b.page.selected ≡ Some k` rewrites `b` itself**: the goal shows
  `record b { page = record b.page { selected = Some k } }` afterwards. State the helper lemma for
  that record (`let b2 = record b { … } in … follow_at-size b2 …`). If `rw` then complains that
  the left side is gone, name the definition to unfold: `rw (e, follow) …`, not `rw (e, e) …`.
- **An `elim` on an `Option` inside a spec function's body is hard for the tactic and for
  `rw`**: write the branch as its own function by pattern (`follow_at b k None = …`,
  `follow_at b k (Some j) = …`), or as `cond (opt_some o) … (… opt_val o …)`. Lemmas then take
  `o` as an argument and need no equation. An `elim … as (λ o. …)` written inside a `rw (…)`
  argument fails ("`elim` needs its type here"): give it a typed `let` or a helper lemma.
- **One new branch in a transition function can stop the tactic proving a frame fact** (here
  "a step keeps the columns") that it used to find alone. Prove it as a lemma
  (`step-size`: one `bool-cases` per `cond`) and give the clause by hand: `ap (λ s. s.columns) n ∙
  k.0`, with `n` from `known.end-self ∙ ap (λ r. r.0) known.apply-out.ensures.value`.
- **Indexing a `Vec` of pairs**: the proof shape of `browser-impl-Page-field_of-returns`:
  `rw way.deref.ensures.value at way.element-value.is` gives `get_elem? v j ≡ Some x`,
  `found-get_or` turns it into `get_or`, the `inr` side is `get_or-eq_default`. A pair result is
  built with two `ap (λ z. (z, …))` steps.
- **Avoid `s + i` overflow goals by counting from the other end**: nav's `form_at` returns the
  place `r` in the form instead of the form's first number, and `shown_of` matches
  `key_num k + r ≡ n + i`; with `key_num` bounded by a clause (`small { result < 300000 }`) the
  default tactic proves the additions.
- **A wrapper function gives a second clause cheaply**: `field_submission` calls
  `field_submission_in` (value clause only) and its `shown` clause is a hand proof from
  `known.field_submission_in.ensures.value` and the lemma.
- **Spec-only mutations are enough to check a lemma**: change the spec function (not the code) and
  look for the lemma's error in the build output; the code's own clause fails too, but later.
- **Reading a model builder's count beside a fold**: carrying the forms reader's count in the
  builder's fold state (`(Builder × Ctx) × (Bool × ℕ)`) and an invariant `FormOk` (the count is
  `length (ctl_list (foldl fstep fs0 d))`) let html prove "the field's number is its control's"
  with no second pass over the tokens.
## CSS (wave 20, css)

- **Code that mirrors its spec one function to one function proves itself**: in `css` (a byte
  machine of ~15 fields, a selector machine, value parsers, matching, the cascade, a printer)
  nearly every goal went to the default tactic once each `fn f` had `ensures { result ≡ specs.f
  … }` (or `self.new ≡ specs.f self.old b`) with the same branches in the same order. The only
  hand work was loop invariants of the form `foldl step now.acc now.x-iterator ≡ foldl step init
  now.list.now`, and a few index lemmas in the ruleset (`drop_next`, `take_next`,
  `set_of_length-le`, `take_of_length-le`, `drop_of_length-le`).
- **`com` is a reserved word in AnTT**: a struct field named `com` breaks the generated specs.
  So is a constructor name used as a variable: `inl` (from the prelude import) cannot name a
  `bool` argument in a spec.
- **`use Lib.specs.Words` brings no names, and a glob import of a sibling module is refused**:
  list the names (a generated import line works), or put `pub from M use *` in `specs/Lib.antt`.
  Two spec modules that both define a name (`hex6`, `value`, `add_rule`) clash as globs in the
  generated files even if neither is used: keep spec names unique across the crate's modules.
- **`replicate 11 x` does not normalise for the default tactic**; spell the list out
  (`x ∷ x ∷ … ∷ []`) when the code pushes 11 times.
- **A recursive function needs a `-size` measure** in `proofs/Invariants.antt` (`abbrev pub
  M-f-size : M-f-size-type; M-f-size args… = k`), like a loop's measure.
- **A lemma about a fold over a list of records is easiest by index, not membership**: state
  "element i" as `i < length l` and `get_or l i x0` (no `Option` to invert), recurse on the list
  and the index together, and pass the step's monotonicity and length invariance as arguments
  (`proofs/Cascade.antt` `fold-has`). `grind_qf` with `get_or-set_same`, `get_or-set-ne` and
  `set_of_length-le` at their arguments proved the step lemmas over `set` in one line each.
- **Helpers that return a borrowed slice from an `Option`** (`Option<&[u8]>`) do not match the
  spec's `Option (List ℕ)` (the reference wrapper shows up); return an owned copy instead.
## From the script crate (`system/script`, wave 20)

- **A heap bound as a struct invariant**: `St<H>` carries `ghost fits: { specs.Fits strs cells
  used limit }` (what it holds ≤ what was charged ≤ the limit). Only the functions that write
  the fields had goals; loops elsewhere that change the state only through calls needed nothing
  for it. A take/put pattern (`mem::replace` of a cell, then put it back) keeps it if `take`
  requires `c < length cells` and `put` requires `specs.put_size st c cell ≤ st.used`, with
  `cells_size-set : c < length cs → cells_size (set cs c x) ≡ (cells_size cs - cell_size
  (get_or cs c (CObj []))) + cell_size x` and `cell_size-lt` in the ruleset. Fix the default of
  `get_or` in such a lemma: a variable that appears only on a rule's right side never matches.
- **A clause on every function that takes the state**, added by a script: `ensures spent {
  specs.Spent st.old st.new }` (`steps` never rises, `limit` stays), with `Spent now.args.st.old
  now.st.old` in each loop's invariant. The default tactic proved all ~90 functions.
- **Mutually recursive evaluator**: give every function in the cycle the same depth argument and
  sizes `K * d + rank`: the two that test `d == 0` and pass `d - 1` have rank 0, a helper called
  with the same `d` has a rank above every function it calls with that `d` (K larger than the
  largest rank).
- Two loops on the same variable name in one function share one `loop-i` given; for-loops over
  slices with the same pattern variable get names like `loop-a-then-k-eq32` that want measures.
  Rename the variables instead.
- `extend_from_slice`'s `Appends` clause becomes `++` with `equal_appends` (from
  `Rattle.core.specs.Lemmas.Traits.Clone`), or with the ruleset `with_exact_clones`.
- `i128` arithmetic against a spec in `ℤ`: `/ℤ` rounds toward zero and `%ℤ` takes the dividend's
  sign (ECMAScript's `%`); a spec with `eqb_ℤ`, `leb_ℤ`, `ltb_ℤ` and `magnitude` (from
  `RattleIntegers.Integer`) was proved by the default tactic. `<ℤ` is a type, not a `Bool`.
- A struct must not share its name with a variant of an enum of the crate (`Prop` and
  `Node::Prop`): the generated names clash.
- A trait's ghost member for an impl is `impl-Trait-for-Type-member` in `specs/Impls.antt`.
- In a clause, quantify with a binder: `(v : types.Value) → … → result ≡ …` (`∀` is not a term).
- To measure machine stack per unit of a depth budget: fetch the Linux binary (`tools/rbuild
  fetch`), and run it under `ulimit -s N` for decreasing N until it crashes instead of reporting
  the budget.
- **(forms3) A loop over a list with an index beside it (`put_in`) wants an index-based spec**:
  `put_go blocks fs j` (take `get_or fs j`, then `j + 1`) gives the invariant `now.out ++ put_go
  now.b-iterator now.fs.now now.j ≡ put_go now.blocks.now now.fs.now 0`; a `drop`-based spec
  (`put_go blocks (drop j fs)`) did not go through. The preserved goal still needed a hand proof:
  `rw known.in-Some.is at known.next.ensures.value.lower` turns the iterator step into `x ∷ rest`.
- **`map` with a lambda in a code clause is not in scope** (`ensures { result ≡ map (specs.f …)
  … }` fails): write the mapped spec as its own recursive function (`pick_all`) and give the loop
  the invariant `now.out ++ pick_all … now.kv-iterator ≡ pick_all … now.fs.now`.
- **Byte-list equality as a test**: `same_name a b = starts a b && starts b a` reuses `starts`
  (proved by the tactic); `eqb (length a) (length b) && starts a b` left an unproved goal.
- **A pure copy loop (`for kv in fs { out.push((copy(..), copy(..))) }`) needs the obvious
  invariant `now.out ++ now.kv-iterator ≡ now.fs.now`** in `proofs/Invariants.antt`; the tactic
  does not guess it.
- **`Some a ≡ Some b → a ≡ b` for a pair type**: `ap (λ o. elim o as (λ _. A) [ | None ↦ a | Some
  x ↦ x ]) e`, one helper per type (`some-inj2`); `rw fa at fq` turns `form_at … ≡ Some q2` into
  `Some q ≡ Some q2` first.
- **(forms3) `open` is a reserved word in AnTT**: a struct field named `open` breaks its spec;
  html's content state uses `inopt`.
- **Glob imports clash on spec names from other crates**: html's `flush` (Doc) and `merge` (Url)
  were taken; name the spec `cflush`, `merge_toks` (the code function may keep its own name,
  `merge`), and know that a `known.` field takes the `let` binding's name (`known.merge-m`).
- **Sigma projections of a `(h) × A × B` value are `.1`, `.2`**, not `.1.0`.
- **A pre-pass over tokens keeps the old theorems**: html's `merge_toks` (select/textarea/button
  content folded into synthetic attributes) is put in front of the old readers, which are kept
  under `…0` names (`forms0`, `build_doc`, `FieldFrom0`); the public names become `old ∘
  merge_toks`, and the lemmas about the old readers apply to `merge_toks toks` unchanged. Only
  the facts about hrefs/srcs surviving the pass (`Merge.antt`) are new.
- **State a contract clause independently of the helper it checks**: nav's `ShownSub` first said
  a select's pick is `pick_from …`, the very helper the code calls; mutating `pick_from` then
  broke nothing. Restated through `key_pick` (the digits of the key) the mutation fails.
- **perl `\b` sees `-` as a word boundary**: renaming `merge` to `merge_toks` with `s/\bmerge\b/`
  also renamed the lemma `stop-merge`. Match on `[^-\w]` around the name.
- **A goal the tactic proved can stop being proved when a record grows**: nav's
  `take_image` `shown` clause failed after `Session` gained a field (nothing else changed);
  a short hand proof (`elim` on the two `match` branches, `ap (λ x. x.browser) known.end-self`)
  fixed it. Bundling the new fields into one sub-struct did not help.
- **To bound a nested index by a found place**: nav's `form-at-ctl` (field i of the form
  `form_at fms n` finds is control `n - r + i` of `controls fms`) by recursion on `fms` with
  `nth-front`/`nth-back` over `++`; equalities of arithmetic like `n - r + i ≡ m` by `omega`
  given `r ≤ n` (`form-at-le`).

## Proving an evaluator against a big-step spec (`system/script`, wave 22 scriptsem)

- **A spec that leaves things open**: `Sem H A = Option (St H × A)` with `None` for UNSPECIFIED,
  and theorems `Agrees (st.new, result) spec` (`Agrees _ None = ⊤`, `Agrees x (Some y) = x ≡ y`).
  Sequencing is `then m k` (on `Done`) or `with_ok m k` (on `Result A Done`); one lemma per
  combinator in the default ruleset, `Agrees (s, DNormal v) m → Agrees R (k s v) → Agrees R
  (then m k)`, and the tactic proves whole evaluator functions.
- **Depth levels as a record**: `Lv H` = { ans, prog, d, expr, stmt }, `ev ans p d = mk_lv ans p d
  (evals ans p d)` with `evals` recursive on `d` and `mk_lv` not. If `ev` itself pattern-matches
  on `d`, `(ev … d).d` is stuck and nothing about it is provable.
- **Write every match arm as an explicit `return`**: a `match` whose arms join into one value
  (`let r = match … ; … r`) gives the tactic one goal with a disjunction it does not split; the
  same for `if c { a } else { b }` feeding a later call. Small helper functions with an `ensures`
  (`is_string`, `not_halt`, `body_done`, `slice_bounds`) do better than inline matches to `bool`.
- **A loop invariant for a spec with unspecified parts**: `Follows whole rest = (whole ≡ None) ⊎
  (whole ≡ rest)`, i.e. `Follows (spec of the whole call) (spec from the current state)`. Lemmas
  `follows-then : Agrees (s, DNormal v) m → Follows W (then m k) → Follows W (k s v)` and the like
  in the ruleset make the steps automatic.
- **Loops with fuel**: split the loop into a round function returning `Option Done` (or `Result
  next Done`) and the loop; the spec `go f = round_then (round st) (λ st1. go (f - 1) st1)`
  recursing on `zero`/`suc f`. The tactic does not unfold `go fuel` for a variable `fuel`: state
  the invariant as `round_then (round …) (λ st1. next fuel st1)` with a separate `next zero =
  halt; next (suc f) = go f`, and give the lemmas `go-eq : go f st ≡ round_then (round st) (next
  f)` (refl by cases) and `next-pos : ¬ (f ≡ 0) → next f st ≡ go (f - 1) st`. A hand proof of
  the `preserved` goal: `follows-round`, then `rw (next-pos …) at`, `rw (← fuel.is) at`, then
  `rw (go-eq <all arguments given>) at` (with `_`s it rewrote the wrong occurrence).
- An `elim` on a variable inside a lambda cannot recurse (`NotStructural`); write clauses.
- Definitions are seen only below them in a file (or in a `mutual` block): order spec helpers
  bottom-up, or pass the recursive call as a continuation (`var_one st sc name more`).
- `rw e t` needs the right endpoint of `e` in the goal; to rewrite inside a hypothesis's type use
  `subst (λ q. P q) e t` with the family written out.
- An owned `Vec<T>` parameter is named plainly in a clause (`args`), a slice `&[T]` as
  `args.now`; in a loop invariant a parameter `args` (clashing with the record of arguments) is
  `now.args-2`.
- The `for &x in s` loops' invariants over `now.x-iterator` (the rest of the list) are the easiest
  to prove against a spec recursive on the list; replace `while i < len { … a[i] … }` with them
  where the index is not needed.
- (float) **Number theory by "mirror, then theorem"**: let each code function ensure `result ≡
  specs.X_algo …` (an `Algo.antt` mirror of the computation, proved by the default tactic), and
  prove `X_algo ≡ X` as a plain AnTT theorem; answer the public function's goal by hand,
  `known.X_bits.ensures.value ∙ X-ok …`. Putting such a theorem into `default_tactic` slowed
  `grind` enough to break unrelated automatic goals.
- (float) `x << d` on `u128` comes back as `x * 2 ^ d % 2^128` and its goals are hard; a helper
  `pow2(d)` with `ensures { result ≡ 2 ^ d }` and `x * pow2(d)` gives plain products.
- (float) `grind` proves ring identities at variables (`(2r+1)*(2r+1) ≡ 4*(r*r) + 4*r + 1`,
  `(n*D)*(n*D) ≡ (n*n)*(D*D)`); `omega` does not. State them as small lemmas, then hand them
  to `omega`.
- (float) A pattern-matching spec (`root zero n = 0; root (suc k) n = …`) computes in other
  modules only as `unfoldable pub` plus `unfolding root` under the lemma's signature;
  `root-suc : root (suc k) n ≡ … = refl` then rewrites a step. `pow-suc` is about `n ^ suc m`:
  for `2 ^ (j + 1)` go through `ap (λ x. 2 ^ x) (j + 1 ≡ suc j)`.
- (float) An implicit argument is given by name: `mod-lt x {m = d} pd`, `sq-le {a = t} {b = u}`;
  `{t}` alone is read as a universe level.
- (float) `rsa::BigUint` is a usable verified bignum from another crate (`add`, `sub`, `mul`,
  `lt`, `eq`, `mod_mul`, `mod_pow`, each `≡` the ℕ operation); the only constructor is
  `from_be_bytes`, so build small values from a 16-byte vector.
- (float) For a `#![total]` function that needs no contract, simple guards (`if x < CAP { x += 1
  }`, clamping before a cast) make every overflow goal local, and while loops then need only
  `λ now. ⊤` invariants and a measure; `for &c in slice` loops needed no given at all.
- (float) Each test function seems to get about 120 s in `rattle_test` whatever the target's
  `size`; split a long random sweep across several test functions.
- **(styled) A pass that only adds tokens keeps every old theorem through one generic fold lemma**:
  html's style pass emits each token followed by synthetic `<b>`/`</b>`… toggles. `fold-pass`
  (`foldl f a (sy_pass sh s toks) ≡ foldl f a toks` whenever `foldl f a (sy_marks st) ≡ a`)
  instantiated at `vstep` and `fstep` gives the visible text and controls unchanged; `HrefIn`/`SrcIn`
  need only a split over `++` and "no toggle is an `<a href>`/`<img src>`". `rw e` on `cond b x y`
  after `elim (bcs b)` (`bcs : (b : Bool) → (b ≡ true) ⊎ (b ≡ false)`) settles each toggle.
- **A fuel-recursive spec needs a rewrite lemma for the tactic**: `f (suc k) …` matches but the
  code's `fuel - 1` does not; a lemma `fuel ≠ 0 → f fuel … ≡ (body with f (fuel - 1))` (proved by
  cases, `omega` for `suc k - 1 ≡ k` under `ap`), added to `default_tactic`, closed both
  recursive functions.
- **Two specs that need each other's names go in a third module**: `to_document` (Doc) now uses
  `styled` (Style, which imports Doc's tag names); the page-level definitions moved to
  `specs/Page.antt` with the same text, and the importers (nav) changed only their `from … use`.
- **A `let` of a method result twice gets a numbered `known.` name**: two `as_slice()` calls in
  one function are `known.as_slice` and `known.as_slice-2`; rewrite with the later one first.
- **Parenthesise `++` chains in a spec that lemmas take apart**: `a ++ [ t ] ++ b ++ c` in a spec
  did not unfold to the same term a lemma wrote with the same text in a `let`; writing
  `a ++ ([ t ] ++ (b ++ c))` in both made `foldl-append`/`hsplit` steps line up.
- **A scratch change to a `&mut` state that is undone keeps `s.new ≡ s.old`**: html's `vstyle`
  prepends an element to `s.path` (to call `css::computed` on the longer path) and then
  `remove(0)`s it; the tactic proves the state unchanged, so no copy of the path is needed.

## Doubles in the script engine (`system/script`, `system/float`, wave 24 scriptnum)

- A value constructor holding the raw bits (`Value::VNum(u64)`, the bits of a `float::F64`)
  keeps every number spec a function on ℕ and lets float's `ensures { result.bits ≡ specs.add
  a.bits b.bits }` meet the caller's spec directly; a record field would bring record-eta goals.
- Another crate's spec functions are imported by name (`from Rattle.float.specs.Ieee use add,
  sub, …`) without `pub`: they stay out of the crate's own glob re-export, so they cannot clash
  with its names (two globs that bring the same name are an error at every use).
- `abbrev pub` unfolds transitively. A spec that ends in a long algorithm (float's `print_text`)
  makes every goal that mentions it unprovable in practice; wrap it once as `unfoldable pub
  num_text b = print_text b`, give the code wrapper `ensures { result ≡ specs.num_text b }`, and
  answer its `returns` goal with `unfolding num_text` and `known.print.ensures.value`.
- The same for recursive specs called at a literal count (`dec 19 n`, `search 17 …`): the
  literal makes the tactic unfold all 19 levels. Wrap them (`unfoldable pub dec19 n = dec 19 n`)
  and answer by hand.
- Loops as recursions on a count with a `-size` measure in `proofs/Invariants.antt` (`λ … k. k`)
  need no loop invariant; the tactic proves `result ≡ spec …` when the spec recurses the same
  way.
- A module-scoped ruleset `pub ruleset show-default_tactic = (auto, …)` applies to the functions
  of `src/show.rt` only (the longest prefix wins), so lemmas that slow `grind` elsewhere stay out
  of other modules' goals.
- A search loop `while j < len { if hit(j) { return Some(j) } j += 1 }` against a spec recursive
  on a count `len - j` needs a one-line step lemma (`val_search-step`: `len - j ≡ suc (len - (j
  + 1))` by `omega`, then `rw`) in the default tactic, like `skip_space-step`.
- A spec dispatch `cond … (cond … (cond … None))` with the first `cond` not parenthesized closes
  with one `)` fewer than it has `cond`s; a wrong count is reported as "read as a continuation
  of the declaration above".
- Two mutually recursive functions through a third (`native` → `random` → `invoke` → `native`)
  need sizes; calling the host directly (`host_call`) instead of `invoke` removed the cycle.
- `1u64 << s` with `requires { s ≤ 32 }` proves `result ≡ 2 ^ s` and a bound by the default
  tactic; a recursive `2 * two_pow(s - 1)` needs an overflow lemma.
- **(styled2) "X does not change the result" as a lock-step simulation**: doc's theorem that
  colours change no line runs the inline machine on the text and on its colour-erased copy
  together: `ink_step (uc i) (dc_byte i b) ≡ uc (ink_step i b)` where `uc` erases the paint
  fields of the state and `dc_byte` (defined from the state, not from the text) maps a colour
  command's letter to `x`. Every later stage (words, wrapping, dressing) then only needs a
  commutation lemma with a length-preserving map (`uncells`), each a short fold induction.
- **Order matters in `rw (a, b, c) t`**: rewrites apply left to right, so a fact that only appears
  after another rewrite has exposed it (`eqb s.mode 3` before the `cond` under `dc_byte` computes)
  must come later in the list. `rw` rewrites the goal, never the term: to specialise a lemma
  under a boolean fact use `subst (λ z. … cond z … ) g lemma`.
- **`elim b [ … ]` does not refine the goal's `b`**; for a lemma over every constructor where the
  goal names `b`, write clauses (`f (Heading t) = …`) instead.
- **Two calls of a recursive function on different constructors of the same shape are not
  convertible** with an abstract list argument (`dress w (Heading t) …` vs `dress w (Heading t')
  …`): prove a `dress-same` lemma by induction over the list from the equalities of what it
  reads (`style_of`, `first_prefix`, `next_prefix`, `target`), each `refl` per constructor.
- **Wrapped `_` in an `ap (λ z. _ ∷ z)` cannot be inferred for a record**; name the head with a
  typed `let L : Line = record { … } in`.
- **(styled2) Data for a consumer that only sees tag names can ride in the name**: html's builder
  `style s n on` gets only the tag name, so the style pass's paint tag is a 10-byte name (`P`, 7
  bytes of paint, 2 of block attributes); `pname-decode` (`omega` on the base-256 digits of a
  literal list, read by `get_or`) proves the builder gets the numbers back exactly. An upper-case
  first byte keeps page tags (lower-cased by the tokenizer) from forging it.
- **Indexing a slice in code against `get_elem?` in the spec**: two small lemmas in the default
  ruleset (`get_elem? fs i ≡ Some f → g (get_elem? fs i) ≡ …` and `length fs ≤ i → … ≡ default`,
  the latter from `get_elem?-eq-none`) let the tactic prove `if i < len { fs[i].x } else { d }`
  with no hand proof.
- **A cascade rule can replace a path search**: "links keep doc's colour unless the page sets one"
  became `a{color:transparent}` in the built-in sheet (transparent maps to "no colour"), instead
  of finding the innermost `a` and its parent's colour in the open elements.
- **A new kind of mark through an automaton proof**: when a converter's output is checked by
  simulating the reader (`Rel`, `Step`), a new mark that the reader treats as a no-op needs only
  a `Keeps` relation (the fields `Rel` reads are unchanged), proved once per command
  (`cmd-keeps`: read `\{`, the body accumulates while no byte is `}` or a space, `}` applies a
  command that changes none of them) and chained with `keeps-app`.

## dom (wave 26)

- Loop invariants (`abbrev pub NAME {𝓁} : NAME-given {𝓁, _}`) must all sit in
  `proofs/Invariants.antt` (`mod invariants`). In any other module they count as answers to the
  function's goals, and that is an error. Hand answers to single goals
  (`NAME-loop-fuel-preserved known = …`) go in other proofs modules.
- In a loop record, an owned local `Vec` is `now.v`, a slice parameter is `now.k.now` in an
  invariant but `length now.k` in a measure, `&self` is `now.self.now`, `&mut self` is
  `now.self.old`, a `&mut` parameter's current value is `now.out.old` and its starting value is
  `now.args.out.old`. In a `for` loop, `now.x-iterator` is what is left and
  `now.x-iterator-initial` is the whole. Parameter names that shadow the record's own (`args`,
  `strs`) come as `now.args.args.now` and `now.args.strs.now`.
- Branches inside a loop that contain a loop of their own get their own invariant fields, such
  as `loop-j-then-tag-eq61` or `loop-j-else-q-eq39`. The "missing field(s)" error lists them.
- To find the names and types of the `known.…` fields of a hand answer, write a wrong
  `let z : 0 ≡ 1 = known.foo in`. The given/needs record names can be listed by grepping
  `"name":"…"` in `bazel-bin/<crate>/<crate>.dev.state/theorem.cache/*.oantt`.
- An `impl Trait for X` with a ghost member owes `<module>-impl-Trait-for-X-<member>`, exported
  from `specs/Impls.antt`. That is a plain file with `pub from … use …`, not declared as
  `mod Impls` in `specs/Lib.antt`.
- A whole-state ensures (`ensures whole { (self.new, result) ≡ specs.f self.old … }`) beside the
  per-field ensures lets callers compose operations as one function on the record. The tactic
  proves it from the field ensures when `f` is a `record d { … }` update.
- Constants a spec module imports from `Rattle.<crate>.types` must be `pub const` in `lib.rt`,
  not in a submodule. `pub use sub::X` does not make them visible to specs.
- Changing a field of a generic engine's host (`e.st.host.x = …`) from outside the crate breaks
  the engine's `St` invariant goal. An engine method `swap_host(h) -> H` with a `Spent` ensures
  avoids that: swap the host out, change it, swap it back.
- In specs, `%` is the remainder (there is no `mod`), and `||` / `&&` are left-associative.
### Wave 27 (styled3)

- **A slice cursor instead of an index**: a loop that consumes a list front to back while also
  walking another list (`lsheets`: each `<link>` takes the next text) proves with no hand proof
  when the code keeps `let mut rest: &[T] = xs;` and does `rest = &rest[1..]` after reading
  `rest[0]`, and the spec's state holds `rest` itself (`drop 1`, `x ∷ _`). The same loop with an
  index `k` and `drop k xs` in the invariant left a `preserved` goal the tactic could not close.
- **Keep a new optional input off every old theorem**: give the spec a list parameter whose empty
  value gives the old definition (`sy_lsheets [] toks ≡ sy_page_sheets toks`, by an induction
  that keeps the step's other components equal), and prove the generic lemmas (`link-pass`,
  `stop-pass`, ...) once for any sheets list: every old clause then holds of the new entry point
  by a one-line copy.
- **One fetch slot, two kinds of fetch**: sending a new kind of request (sheets) through an
  existing slot (`image`) with a tag (`sheet_at`) kept every jar theorem (`JarShared`, `Merged`,
  `HeldBy`) word for word; a separate slot would have changed `JarShared`'s statement.
- **`Option` in a field the tactic must split on**: `mem::replace(&mut self.sheet_at, None)` at
  the start of a step and putting it back on the path that keeps going made the clauses about
  "a sheet was under way" provable by the tactic alone.
- **rbuild syncs the worktree at each call**: a mutation check run while a `make` is building
  in the background gets into that build (it failed on the mutant). Run mutations only when
  nothing else is building.

## tlsrecv (wave 28)

- `++` is left-associative: `a ++ b ++ c` is `(a ++ b) ++ c`. `append_assoc a b c` turns it into
  `a ++ (b ++ c)`.
- `×` tuples are flat, but an abbrev applied inside a `×` is one component: in
  `(k : K) × (xs : L) × Trace …` the whole `Trace …` is `h.2`; take `let t = h.2 in t.0 …`.
- `rw (e1, e2) t` rewrites the expected type, then checks `t`; to rewrite a fact instead, bind it
  with a type: `let x : T = rw (e1, e2) fact in …`. An untyped `let x = rw … in` or `rw … h in`
  as the head of an application is an error.
- `_` for a `Client` (or any struct) argument often fails with "can't infer the `.f` component of
  `_`" when the value is a record literal from the code. Pass the client explicitly, or state the
  lemma with `d ≡ record c { phase = …; write = w }` and pass `known.end-self` for it: the code's
  record literal is convertible with the `record c { … }` update.
- A ghost trace for a receive path: one action per input record plus "quiet" actions (rekey,
  halt) that take none; per-function clauses stating how the client moves along the trace
  (`Stopped`, `HsQuiet`, `ContentStep`) let `step`'s loop invariant be one implication
  `Received args.self.old b d → Hist now.self.old now.events (b ++ input) d []`. Facts that follow
  from the legality of the trace alone (keys, sequence numbers) are proved once by induction over
  the trace and added at the returns, not carried through every function.
### Wave 29 (pagescript)

- **A tree walk with a spec**: write the spec as a stack machine with fuel (`sf_go ds ks fuel
  stack`) whose step is exactly the code's loop body, and state the loop invariant as
  `out.old ++ sf_go … fuel st ≡ args.out.old ++ spec …`. The `preserved` goal then needs a single
  unfolding lemma (`sf-go-step`), with the "stack is not empty" test (`eqb (length (y ∷ ys)) 0`)
  rewritten to `false` by `grind` and pushed through `ap (λ b. cond b [] …)`; `rw` with `refl`
  did not reduce it.
- **A clause about an engine's budget through a function that builds it**: `start`'s new
  `budget` clause (steps ≤ limit, limit ≡ heap) plus the `Spent` clauses of each call after it
  give the caller's budget clause; the loop that runs the page's scripts needs the bound as its
  invariant (`steps ≤ limits.script.steps × limit ≡ heap`).
- **Statements over a struct with a new field**: adding `script: Option<Scripted>` to nav's
  `Session` broke no existing tactic proof (the record updates name the fields they change).
- **A float's bits are not milliseconds**: dom's timer `delay` is the IEEE bit pattern (it only
  orders timers); a browser needs its integer part (`nav::scripts::delay_ms`).
- **Node writes UTF-8**: a node reference that reads its input as Latin-1 writes non-ASCII bytes
  back double-encoded; decode its output as UTF-8 and encode as Latin-1 to get the bytes.
### Wave 32 (regex)

- **A backtracking matcher as a list of results**: give each node the list of every end state in
  priority order (`ms : Node → St → List St`, `cmap` for sequencing) instead of ECMAScript's
  continuation-passing Matcher; they agree (Matcher(m)(x, c) is the first success of c over
  `ms m x`), and the engine's invariant becomes one exact list equality, "results of the current
  items ++ results of every saved frame ≡ results of the whole run". Push and pop then need only
  `runk-snoc`/`pend-snoc` (what pushing onto a Vec means for the list), `cmap-assoc`,
  `cmap-append` and `append_assoc`, all in the default tactic.
- **Unbounded repetition in a spec needs fuel**: `rep` with fuel `min + (len - pos) + 1` (each
  iteration lowers `min` or advances the position, since empty iterations are refused). The code
  carries the fuel in its item (`u128`, so `+ 1` cannot overflow) and a separate lemma
  (`rep-pos`) unfolds one step for `f ≠ 0`; then `cond-t`/`cond-f` with the branch facts pick the
  arm. `rw (a, b) at r` on the unfolded `cond` did not reduce it.
- **A tree spec over a flat program**: store nodes in a `Vec` with children before parents,
  decode with fuel (`decode (suc i) i`), check well-formedness at runtime once (`check_wf`
  ensures `WF ns rs`) and keep it as a ghost field of the compiled value; `tree-at` then turns
  `node_at ns i ≡ FSeq a b` into `tree i ≡ NSeq (tree a) (tree b)`.
- **Vec::pop in a proof**: `pop`'s `last`/`rest` clauses give `old ≡ new ++ [x]` through
  `with_last` from `Rattle.core.specs.Lemmas.Unsafe.Elements`
  (`with_last l (length l - 1) omega (sym found)`); its `some` clause plus a two-line `pop-none`
  gives `old ≡ []`.
- **Mutual recursion with a nested machine** (lookahead runs the whole machine again on the same
  budget): sizes `4S+3 / 4S+2 / 4S+1 / 4S` for run_machine → step → run_node → look with `S` the
  budget, and `look` passes `steps - 1`.
- **Explicit `return` in every match arm** of a function with several `ensures` clauses gave the
  tactic one small goal per arm (`returns-in-FGroup-clause-go`); a match used as the tail
  expression produced goals it could not split.
- **No `decide` for ℕ equality in proofs**: to split "j = i or j > i", restate the lemma over an
  offset (`i + d`, pattern match on `d`) or write a three-line `eq-or-lt` by recursion; Bool
  tests like `ltb (length w) start ≡ false` come from `grind only (facts)`, not `omega`.
- **Node as the reference for regexps**: run every case with `lastIndex` and the `d` flag
  (`m.indices`) to get every group's span in UTF-16 units; adding `g` unless `y` is given makes
  `lastIndex` count. 1707 cases agreed with the proved engine on the first run.

## scriptobj (wave 30)

- **Wildcard fallthrough clauses block the tactic**: a spec like
  `param_one p st (Node.Spread x) more = …; param_one _ st n more = …` that a loop invariant
  must unfold for an arbitrary node did not reduce (`loop-x-preserved` stayed open). Splitting
  the per-element step into its own function with its own clause
  (`bind_param … ensures sem { specs.param_bind … ≡ (result, st.new) }`) and keeping the loop
  spec a plain `bool_then (param_bind …) (λ st1. param_go …)` made it go through. Put the
  spec on the left of `≡` when the code's value is a tuple the tactic must match.
- **Index arithmetic in a loop invariant**: `drop i args` with `i.saturating_add(1)` did not
  prove; carrying the remaining list itself (`rest = rest_args(rest)`) did. For a counted walk,
  `(i + n ≡ len)` plus `i += 1; n -= 1` proves the bound.
- **A fit check in the spec beats a list lemma**: `startsWith` needs "the needle does not fit,
  so it does not occur". Stating `occurs_in b n i = cond (leb (i + length n) (length b))
  (occurs_at b n i) false` (equally faithful) let the code call the existing `matches_at`
  with its precondition, with no induction lemma.
- **Measures take references bare**: in `loop-j-measure`, write `length now.needle`, not
  `length now.needle.now` (the error says so).
- **An owned `Vec` argument is not a reference**: in a clause write `args`, not `args.now`.
- **Callee size below caller**: a helper called from `array_call` (size `8d+2`) that calls
  `call_back` (size `8d`) must sit at `8d+1`; if it would need a further helper, inline the
  loop instead.
- **Mutual cycles in the heap**: a prototype chain walk proves its end by construction if links
  may only point to older cells (`p < c`); the code checks it at each step and the spec says the
  same, so no fuel argument about acyclicity is needed (fuel is still `length cells + 1`).
- **Testing with node**: `tools/rbuild fetch //script/demo:demo OUT` then
  `diff <(node - < f.js) <(OUT < f.js)` before writing the corpus; `--test_output=errors`
  shows a failing corpus case's text.
- **Several mutation checks in one build**: put each mutation in a different function and
  check that every one of them is named in its own `error:` line; that is one build, not one per
  mutant.
- **Index-style readers for a binary format** (`system/profile`): write each reader as
  `rd_x : List ℕ → ℕ → Option (X × ℕ)` (data, position) chained with a `bind`, not as functions
  of the rest of the list. The code then reads by index with no slicing in its invariants, and
  the round trip is one lemma per reader of the form "`At d i (enc x) r → rd_x d i ≡ Some (x, i +
  length (enc x))`" with `At d i s r = (drop i d ≡ s ++ r) × (i ≤ length d)`; `at-split` moves
  `At` past a prefix, and `bind-some` lets the readers chain with `∙`. The other direction
  (what a successful read gives) uses a three-line `bind-inv` that returns the intermediate
  value with its two equations.
- **`decode` well-formedness from the readers**: prove "every value a reader can return fits"
  (`rd-cookie-fits`), lift it over the list reader with an accumulator invariant, and let the
  final runtime `valid` check give the properties the readers cannot (order, distinct keys).
  Such facts about byte lists need `Bytes b` (every element < 256); the code's slice gives it
  from `known.ranges.b-items` with a short `bytes-of` lemma over `get_elem?`.
- **CRC injectivity proof**: CRC-32C of `a ++ x ∷ c` and `a ++ y ∷ c` differ for `x ≠ y`, by
  injectivity of one bit step (`crc_bit`: low bit decides the xor, the top bit recovers it),
  of eight steps, of the byte step (`xor-lt` keeps everything < 2^32) and of the fold over the
  suffix (`fold-inj`). About 130 lines in `system/profile/lemmas/Crc.antt`; reusable for any
  crate that uses `store::crc32c`.
- **A lemma with a hand answer instead of a ruleset entry**: adding a store lemma
  (`put_record-length`) to the default ruleset broke an unrelated `push_cookie` goal the tactic
  had closed before. Wrap the call in a small private function with its own `len` clause and
  answer that one goal with `rw known.put_record.ensures.value (lemma ...)`.
- **Vec contracts suffice for list operations**: `insert(0, x)` then `truncate(n)` proves
  `take n (x ∷ v)`; `remove(i)` gives `take i v ++ drop (i + 1) v`; `split_off` gives a `drop`.
  Specs written with exactly those shapes (`without`, `insert_at`) needed no further lemmas for
  the code-equals-spec goals.
### Wave 31 (inline)

- **A new kind of output with the old theorems**: when a change only adds items that a proved
  automaton already accepts and that show nothing (html's join item, a "big" mark), prove the new
  output's words, links and normal form *equal to the old output's* (`jblock-words`,
  `jblockof-links`), not from scratch: the old lemmas then finish the proof, and the existing
  builder invariants (`Inv`, `UOk`, `MOk`) need no change, since the new items never enter the
  builder's state, only `made`'s output.
- **A field the invariant never reads**: after adding `jp`, `jn` to a builder record, an invariant
  of `record s { jn = x }` typechecks from one of `s` by conversion:
  `let i2 : Inv base d (record p.0 { jn = x }, p.1) v = i in`.
- **Grouping a list into runs** (`runs_go cur p rest`, the current run and the previous element)
  is structural and easy to reason about: `flat (runs d) ≡ d` by one induction with `cur`
  generalised, and "no joins" gives singletons by another (`runs-go-singles`). A loop in the code
  over indices `start < i` matches it with the invariant `out ++ pics_runs … (runs_go (drop start
  (take i d)) (get_or d (i - 1) dflt) (drop i d)) ≡ spec d`; the step lemmas are `take_next`,
  `drop_next`, `drop-append_of_le` and `get_elem?-eq-get_or`.
- `omega` treats `length (take i d)` as an unknown: hand it `length-take i d`. To replace `n` in
  `drop n (take i d)` use `subst (λ n. …) e`, since `rw` cannot find an implicit argument there.
- A by-value parameter in an `ensures` is the value itself: `ensures { result ≡ specs.jt jp jn u }`
  (`u.old` is an error: "`.old` projects from a record").
- A nested `elim` inside a case arm must start on the arm's line (`| inr e ↦ elim (…) [`), with its
  own arms indented further; a line at column 1 inside an open `[` is a parse error.
- A fact about a concrete big constant in an automaton step (`astep m jitem ≡ m` when `m.q < 2`):
  get the boolean facts by `grind (q)` and close with `rw (e4, e01) refl`; the constant computes.
- **(dom2) A stateful builder gets a spec by mirroring it function for function**: write the
  spec over a record of the builder's fields (`build-Builder`, module-prefixed type name), one
  spec function per method, and give each method `ensures whole { (self.new, result) ≡ spec
  self.old ... }`; the default tactic then closes nearly every goal. Fuel-recursive specs need a
  one-line step lemma (`0 < f → s f ≡ body (f - 1)`) added to the ruleset in proofs/Lib.antt.
- **(dom2) AnTT reserved words bite as field names**: `open` (rename the Rust field), `pos` (a
  constructor: do not use it as a spec variable), and loop records have no `from`/`root`
  shortcuts for arguments (use `now.args.x`). An `impl` block's goals are named
  `MODULE-impl-TYPE-N-FN` for the N-th block of that type in the file (`query-impl-Dom-2-...`).
- **(dom2) Rebuild a Vec of structs instead of writing a field in a loop**: take the vector with
  `core::mem::replace(&mut self.v, Vec::new())`, loop `for x in old` by value, push a new
  struct literal (field changed or not), assign back. The invariant `now.out ++ go now.x-iterator
  ≡ go now.args.self.old.v` proves it with no lemma (note `now.args.self.old`: inside the loop
  `self.old` is the already-emptied value).
- **(dom2) Two spec modules glob-exported from specs/Lib.antt must not share a name** (the
  build fails with "comes by two globs"); rename one (`cl_go` vs `clr_go`).
- **(dom2) A host that cannot read script objects can still read options objects**: define a
  tiny script function in a prelude (`engine.run_more`) and `engine.call` it from the embedder
  when the value is an object; `run_more` keeps the `Spent` budget clauses.

### Wave 36 (persist)

- `tools/rbuild run //X:X.dev -- --only NAME` prints its verdict and errors on **stderr**: a script
  that checks a mutation must read both streams (`2>&1`), or every mutation "passes".
- A `const` of the crate is not in scope in an `ensures`: write the literal (`completions now p 8`)
  and say in the doc comment that it is the constant.
- `from M use *` of two spec modules that both define a name (`decode`, `has_url`) gives a clash:
  give the nav spec a wrapper with a new name (`loaded_from`, `has_mark`, `a_visit`) rather than
  qualifying everywhere.
- A clause about a page built in a loop (`links (parse (print doc)) ≡ urls`) does not come from the
  loop facts directly: build the document in its own function whose clause is `result ≡
  specs.the_doc p` (its loop invariant `out ++ f rest ≡ f all` in proofs/Invariants.antt), then
  prove the page's clause from lemmas about `the_doc` (`print` round-trips a `Normal` document;
  `links` of `Heading ∷ map Link` is the targets) with `grind (lemmas)`.
- `rw` cannot rewrite a subterm that only appears after unfolding an abbrev (`saved_profile b []
  [] jar` inside `saved_bytes`): prove the equality with `ap` chains (`ap encode (ap … e)`) instead.
- After any call that takes `&mut self` (a helper that swaps fields, logs, etc.) an index `i` proved
  `< self.tabs.len()` before is not known after: check `if i >= self.tabs.len() { return; }`
  again, or the build asks for an `in_bounds` answer.
- `mem::swap` of two fields of a record with an invariant-free type proves `traded` clauses
  (`self.new.jar ≡ jar.old × jar.new ≡ self.old.jar`) with the default tactic; the clauses of
  methods called after it (`share_load`'s `kept` and `held`) chain without help.

## scriptlib (wave 34)

- **A loop needs a record even when the error is only a goal dump**: "`f` has goals that
  proofs/ doesn't answer" listing trivial `spent` goals means the tactic never ran, because
  `f`'s `-given` record is missing; write `record { }` first and the next error lists the
  exact field names (`loop-k`, `loop-k-then-a-eq116`, …).
- **`for` over a local `Vec` needs a measure, over a slice parameter it does not**:
  `for &x in v.as_slice()` asked for `loop-x-measure` (and `λ now. 0` is not smaller); turn it
  into an index `while` or move it into a helper taking `&[T]`.
- **Invariants say `now.b.now` for reference parameters, measures say `now.b`**; a parameter
  named `args` appears as `now.args-2` (the record already has `args`).
- **Writing `st.steps` directly before a loop broke the `St` invariant goal**: charge through a
  small helper with `ensures spent` (`spend`, `take_steps`) instead.
- **`float::to_i64` is `None` for a non-integer**: take `floor` first when a digit is wanted
  (`toString(radix)` printed wrong digits until then).
- **Spec restatements with `cond (…) None`**: leaving new behaviour UNSPECIFIED in an existing
  spec (`string_call`, `array_call`, `native_method`, the member read via `got`) keeps every
  old clause proved; the hand proofs of the touched `ev_expr` clauses only needed the new
  helper's `sem` rewritten by the old helper's equation (`rw known.key_get-r.ensures.sem at
  known.read_got.ensures.sem`) and `rw known.d.is` on each piece before `agrees-then`.
- **Hidden names print**: names with U+E000 lex back as identifiers, so desugared programs
  print and re-parse; hidden `var`s a desugaring adds to a function's list must be printed as
  declarations (once: skip those a `var` statement already declares) or the reprinted program
  hits a ReferenceError.
- **A temporary debug switch in the demo** (print the parsed program when the input starts
  with `//P`) located printer round-trip failures in minutes; the corpus test only says
  "panicked". Restore the demo afterwards.
### Wave 38 (netscript)

- An existential clause about a step (`(c : Core) × (r : HttpResponse) × … × (ts' ≡ set ts i
  r.body)`) is hard to prove inline in a large `match`: move the branch into a small helper whose
  `requires` carries the facts the caller has (`transport ≡ Tls → SecureDone f.core r`) and whose
  clause is the existential itself (nav `take_got`). The default tactic then finds the witnesses,
  and the caller only chains the helper's clause.
- Spec indexing with `get_elem?` gives goals the tactics cannot close: state list lookups with
  `get_or xs k default` (and a named default record such as `no_el`) instead.
- A new file in proofs/ must also be listed as `pub mod X` in proofs/Lib.antt, or the build says
  the module is unknown.
- Spec declarations are checked in order: an abbrev used by an earlier one (`method_rel3` in
  `method_rel2`) fails as unknown; move the definition up.
- A loop invariant that says "every entry is blank" (`(j : ℕ) → get_or now.texts j [] ≡ []`) needs
  a hand lemma that pushing a blank keeps it (`get_or (xs ++ [[]]) j []`); grind does not split on
  `j < length xs` by itself.
- A function with several loops that mutate `self` needs an invariant for each `self` loop, which
  costs much. Split the loop bodies into free functions with no `ensures` (`net_round`) and keep
  the one loop in the method small, with an invariant that states only the clause fields
  (`secure`, `marks`).
- A `requires` added to a helper (`image ≡ None` on `req_status`) is often the cheapest way to prove
  a `held` clause in the caller: the caller has just taken the field, so the default tactic shows
  the precondition at once.
- Unit tests are proved too: an index into a vector the test built (`scripts[0]`) needs an
  `assert!(scripts.len() == 1)` before it, or the build asks for `in_bounds`.

## From the script and float crates (wave 39, scriptasync)

- **A recursive transform without fuel proofs**: move the arena out of the parser into a plain
  struct (`cps::Arena { nodes, lists, atoms, vars, next }`, `mem::replace` out and back), and
  give every function of the transform a depth argument that it tests and decrements; each
  then needs only a `-size` entry `λ _ … d. d`. No `ensures` at all: the whole module (1500
  lines) verified on the first try once the loops were `for &x in slice` and `i =
  i.saturating_add(1)` (a `let mut i = 0` needs the type `usize` spelled out, or `saturating_add`
  is "no method on `_`").
- **`-size` arities count two hidden binders** for generic functions (`<H: Host>`): `call_back`
  with six parameters has `λ _ _ _ _ _ _ _ d` (seven underscores). The error says "expected ℕ,
  found Value" at the body when the count is off.
- **Leave a new evaluator branch UNSPECIFIED with `cond (new_case …) None (old)`** in the
  spec: an existing loop invariant `Follows whole rest` stays provable through the new branch
  (whole becomes `None`), so `for_of` and `list_one` gained the iterator protocol with no new
  proof. A helper called from a cycle function with the same depth must have a smaller size:
  the new helpers test `d == 0` and pass `d - 1`, so `8 * d` is below every caller's `8 * d + r`.
- **Total arithmetic without range proofs** (float's `transc.rt`): write `wrapping_*` for every
  `+ - *` whose range is only argued, divide through a `dv(a, b)` that returns 0 for b = 0, shift
  through `sh(x, s)` that tests the amount, and loop with `for _i in 0..40u32`. Casts are
  range-checked: `(p % 64) as u32` on an `i64` failed (p % 64 may be negative) until the bound
  came from plain `+` after guards (`if j0 <= -64 || j0 >= 1280 { return 0 } let p = j0 + 64;`).
  `wrapping_neg() as u32` after `s > -128` was accepted.
- **A Python model of fixed-point code** (`float/gen/transc_model.py`, the same steps on exact
  integers masked to 128 bits) found the algorithmic bugs in seconds against node's vectors;
  the Rattle build takes minutes per try.
- **Code changed while `tools/rbuild` runs is not seen** (it rsyncs at the start), but a second
  `rbuild` started meanwhile rsyncs the half-edited tree into the running build: run one at a
  time and edit freely in between.
- **A JS prelude run by the proved evaluator** is a cheap way to add library behaviour (Promise,
  Map, async drivers): load it only when the program names one of its globals, so every old
  program keeps its exact steps and heap. A class method named by a string (`"@k"() {}`) is not
  supported by this parser: assign `C.prototype["@k"] = function () {…}` after the class.
- **(css2) `rw e t` computes the goal before it looks for `e`'s left side**: if `e : step s c ≡
  X`, `rw o at e` unfolds `step s c` too and fails or explodes ("more than 200000 steps"). Prove
  the small rewrite on the abbrev instead (`q : bnext s c ≡ record ... = rw o refl`) and chain
  `e ∙ q`. Likewise `rw (h : eqb c 10 ≡ false)` also rewrites inside `is_ws c` (which contains
  `eqb c 10`); use `ap (λ b. ... cond b ...) h` to rewrite one occurrence.
- **(css2) `x || true` does not compute when `x` is stuck**: `||`/`&&` reduce on their first
  argument. Give the tactic the fact for the first one (`ltb 0 (length s.stack) ≡ true`).
- **(css2) Record eta is definitional**: `record s { f = s.f }` is `s`, so "the state is back to
  what it was" can be proved as `s ≡ record s { mode = 0; stack = []; ... }` from the field
  equations by `ap (λ m. record s { mode = m }) hm ∙ ...` (see css `proofs/Skip.antt`, `norm-eq`).
- **(css2) Tuples project flatly**: in `a × b × c × d`, `p.2` is `c` and `p.3` is `d` (not
  `p.2.1`). `cond` needs its type when it is under a projection: `cond {A = T} b x y`.
- **(css2) A long `ensures` chain of appends that grind_qf will not close**: split the code into a
  helper whose `ensures` is a named spec piece (`sy_rest`, `sy_ext2`) and define the big spec
  through it; the abbrev unfolds definitionally, so lemmas over the old shape still check.
- **(css2) A predicate used in a `pub` lemma's signature must be `abbrev pub`** (a plain
  definition is private and opaque: tuples are then "not a × type" and grind sees nothing).
- **(css2) Loop measures name references without `.now`**: `length now.r - now.i`, not
  `length now.r.now - now.i`.
- **(css2) Spec names are global across a crate's spec modules** (glob export): `no_ws` in Sheet
  clashed with Match's; check with grep before adding a helper name.
### Wave 40 (http2)

- A spec name that is also in another spec module of the crate (`fresh` in both Machine and
  Cache) breaks `specs/Lib.antt`'s globs ("comes by two globs"): rename one (`entry_fresh`).
- A type used by the code (`Entry`, `Lookup`, `Cache`) must be declared in `src/lib.rt`, not in a
  submodule, for specs to name it as `Rattle.<crate>.types.X`.
- Property clauses about a loop's early return (`ensures hit { result ≡ Hit r → … }` on a method
  that returns from inside a `for`) need an invariant strong enough for each property. It is far
  cheaper to keep only the `value` clause (`result ≡ specs.f …`) on the method and prove the
  property as a lemma over the spec (`lookup-hit`), by recursion on the list.
- An invariant over a whole spec parser (`len_ok`, one `cond` per phase, as a `Bool`) went
  through with one helper lemma per spec function and `bool-cases` splits on the phase only
  where `step` dispatches; grind_qf closed each case given the helpers' results as hints.
- `lengths` from native.List is a ruleset, not a lemma: pass `length-append xs ys` as a hint.
- Adding fields to a struct that specs build as record literals (`record (fresh u p) { … }`,
  redirect records in lemmas) breaks every such literal: grep the lemmas of the crate and of its
  users (nav's `lemmas/Done.antt`) for the record and add the fields.
- A small `unfoldable` spec with its `-is` lemma in `default_tactic` (`next_verb`) keeps grind
  under its step limit where the same `cond` inline in a record update did not.

## From the dom crate (wave 41, domasync)

- **A later script's top-level `function f` does not replace an existing global `f`** in the
  engine (`run_more`: `<script>function f(){return 1}</script><script>function f(){return
  2}</script>` then `f()` gives 1; node gives 2). That is how the wave 38/39 merge broke: dom's
  prelude declared `function Promise`, which lost to the engine's `var Promise` (its prelude runs
  first, because dom's prelude names `Promise`), while dom's `Promise.prototype.then = …` and
  `Promise.resolve = …` assignments did take effect, on the engine's prototype: engine
  constructor plus dom `then` (reading `__s`, not the hidden `$s`) lost every reaction. To replace
  a global from a later script, assign it (`fetch = function …`); to stub one in a test page, the
  same.
- **Rejecting a host promise with a chosen value**: `Engine::settle(p, Reply::RThrow(m))` only
  makes an `Error` of message m. Settle with `Reply::RVal(q)` where q is a promise the page made
  rejected (`Promise.reject(new TypeError(…))`): p adopts it, two jobs later.
- **A loop in a function with `ensures spent` that calls engine entries** (`run_jobs` in a
  `while`) needs the loop invariant `Spent now.args.e.old.st now.e.old.st` in
  proofs/Invariants.antt and a measure (`now.fuel`); the build prints the record to fill.
- **node as a browser-like reference for promise order**: `vm.createContext(g, { microtaskMode:
  'afterEvaluate' })` gives the context its own microtask queue, drained after each
  `runInContext`; `vm.runInContext('', ctx)` after a callback called from outside (a listener, a
  timer) is the microtask checkpoint. `queueMicrotask` is node's, not the context's: define it in
  the context (`Promise.resolve().then(f)`).
- **Measuring steps and heap**: a temporary demo mode that prints `e.st.steps`, `e.st.used` and
  `e.pending_jobs()` around a `run_script` told the cost of a loop iteration (about 6 steps) in
  one build, which sized the budget-cut tests; restore the demo afterwards.

## From the boxes crate (wave 44)

- **A layout engine as a fold makes code ≡ spec free**: write the spec as `step i st item` over a
  flat item list (`Open(style)`/`Close`/`Text`/`Image`) with a `run` fold, and the code as a
  while loop calling a `step` that mirrors the spec function for function (`&mut St` updates for
  `record st { … }`). With `pub ruleset default_tactic = (auto, with_elements, append-nil,
  append_assoc, drop_next, take_next, set_of_length-le, take-length, take_of_length-le)` in
  proofs/Lib.antt every code ≡ spec goal of boxes (about 60 functions, `Vec::pop`, slot writes,
  loops over pieces) was proved by the tactic; only loop invariants were written by hand.
- **To prove a theorem clause of a pub function, split it**: `pub fn layout(…) ensures { result ≡
  specs.layout … } ensures placed { … } { layout_go(…) }`; the clause proof gets
  `known.layout_go.ensures.value` and is a one-line `subst` of a lemma about the spec.
- **Saturate instead of bounding**: every coordinate is `sat x = min x (2^32 - 1)` and stored
  sizes are `sadd a b - a`, so `a + (sadd a b - a) ≡ sadd a b` holds exactly; omega sees through
  nested `min`/`sat`/`sadd` abbrevs, and geometric facts survive saturation because min is
  monotone. No overflow side conditions reach the theorems.
- **omega does not read `eqb`/`leb`/`ltb ≡ true/false`**; `grind only e` does (`eqb-true`,
  `leb-true`, `ltb-false` in boxes' lemmas/Line.antt). To take a `cond c a b` apart, `elim
  (bool-cases c)` and `ap (λ z. cond z a b) e`; to prove a property P of every branch of nested
  `cond`s and `elim o [None ↦ n | Some x ↦ F x]` at once, use generic `cond-prop`/`elim-prop`
  (lemmas/Cover.antt) and give every argument explicitly: `_` there is not inferred.
- **Indexing in `.n` follows written `×` only**: in `A × B × LOk st` with `LOk` an abbrev for a
  product, `h.2` is the whole `LOk st` (`h.2.1` its second part); a `(o : ℕ) × (P × Q)` is
  `c.0`, `c.1.0`, `c.1.1`. A function's two `requires` clauses are `known.requires.unnamed-1`
  and `known.requires.unnamed-2`.
- **`take`/`drop` on a cons reduce by `refl`** (`drop (suc k) (p ∷ rest) ≡ drop k rest`), but
  not on `[]` with a variable count: prove `take-nil`/`drop-nil` by cases on the count. A
  type ascription `([] : List A)` does not parse; pass the list and an equation `l ≡ []`.
- **A `while read` loop that runs `tools/rbuild` stops after one line**: ssh reads the loop's
  stdin. Give the build `< /dev/null` (mutation scripts).
- **gfx's `glyph_pixel` is not exported**; `gfx::FONT` is, and `FONT[g * 16 + gy]` with `g ≤ 95`,
  `gy < 16` needs no proof (the array's length is in its type).
- **(csskin) A state that needs a value only known later (a parent's final child count) can
  run twice**: a first fold over the same input with no sheets records the counts by element
  number, the second starts from them (`html` `sy_init`, `sy0k`). The invariant about the second
  run (`KinOk`) is then a plain fold induction; that both runs build the same tree is a separate
  claim (tested there, not proved).
- **(csskin) `length` of a cons does not reduce inside `eqb (length (f ∷ fs)) 0`** under the
  tactic: write a helper that pattern-matches the list (`sy_tsb e ts [] = …; sy_tsb e ts (f ∷ _) =
  …`) instead of testing the length.
- **(csskin) A record literal under `≡` needs its type**: `◌≡◌ {A = Kin} (get_or ks 0 kin0)
  (record { before = …; count = … })`; a `let` with an explicit type helps where `_` cannot be
  inferred (`let s1 : Sty = …`).
- **(csskin) `set` on a list (`native.List`) in an `ensures`**: import it in the code's `ghost {}`
  and add `set_of_length-le` to the crate's ruleset; then `fin.new ≡ set fin.old id k` from an
  index check and `v[id] = k` proves by default.
- **(csskin) Adding a field to a struct that the old functions build**: put a mode flag in the
  struct (`Lx.pv`), define the step as `cond s.pv (new s) (old s)` with the old body renamed, and
  set the flag `false` in the old initial states: every old spec and lemma keeps its meaning by
  definition, and the new entry points set it `true`.
- **(csskin) `&mut` argument in a loop invariant**: its current value is `now.ws.old`, its value
  at entry `now.args.ws.old`; a by-value `Vec` argument read in the loop is `now.args.ws`.
- **(csskin) Edits while a long `rbuild test` runs can land in it** (or not): when you start a
  new item during a run, either wait or rerun afterwards before you commit.
- **(csskin) A `refl` that needs `[] ++ x ≡ x` under a function of `[]`**: `sy_ws w [] ++ [s]`
  does not compute away the `[] ++` when the spec is `f w xs ++ [s]`, and `rw` cannot find a
  computed-away subterm. Fold the trailing element into the recursive spec instead
  (`sy_wsa w [] s = [s]`, `sy_wsa w (x ∷ r) s = … ∷ sy_wsa w r s`); the nil case is then `refl`.
  State such lemmas over an abstract value (`x : Sheet`) so checking them computes no sheet.
- **(csskin) `&v[..n]` with `n ≤ len` ensuring `take n v.now`**: add `take_of_length-le` to the
  ruleset (as `set_of_length-le`); `drop` is proved by default.
- **(csskin) `rw` under a tuple's projections**: when the goal shows `(f p).0` and `(f p).1`
  separately, `rw (e)` with `e : f p ≡ q` fails; use
  `ap (λ (p : A × B). (…, p.0, p.1)) e` instead.

## From the font crate (wave 45)

- **Loops over a count against a spec recursion `f_go … i (suc k)`**: state the invariant as
  `f_go … 0 n ≡ f_go … i (n - i)` (or `out ++ f_go … i (n - i) ≡ f_go … 0 n` when the loop builds
  a list) and add two lemmas per spec function to `default_tactic`: `X-step : i < n → f_go … i
  (n - i) ≡ f_go … i (suc (n - (i + 1)))` and `X-end : n ≤ i → f_go … i (n - i) ≡ base`, each one
  line `ap (f_go … i) (sub-suc n i lt)` from two ℕ lemmas. With those the tactic proved every
  parser, cmap, kerning, name-table and rasteriser loop of font; only invariants were written.
- **Bounded recursion in the spec, literal fuel in the code**: make the fuel an `unfoldable pub
  MAXDEPTH : ℕ` with a lemma `MAXDEPTH-is : MAXDEPTH ≡ 8`, and give the code a tiny function
  `fn maxdepth() -> u64 ensures { result ≡ specs.MAXDEPTH } { 8 }` whose goal is answered by
  `sym MAXDEPTH-is`. Otherwise the tactic unfolds the literal into `suc (suc …)` everywhere.
- **A recursive Rattle function needs a size**: `abbrev pub glyf-gp-size {𝓁} :
  glyf-gp-size-type {𝓁}` with `glyf-gp-size f g d bud = d` in proofs/Invariants.antt.
- **`pos` is a constructor (of ℤ)**, so it cannot be a binder name in an `.antt` pattern;
  neither can `as` (reserved). The error only says "expected `)`".
- **Avoid overflow side conditions by clamping in the spec**: `min (…) TOP` in the flattener and
  the shear, `min u MAXC` after scaling. Reads from a `Vec<u8>` are only known `< 2^64`, so any
  product needs either a clamp, a `u128` intermediate (`(a as u128) * t / d`, the spec in ℕ), or
  a `requires`; `u128` with the spec unchanged was the cheapest every time.
- **A struct invariant over every element** (`ghost cached: { (i : ℕ) (e : _) → get_elem? entries
  i ≡ Some e → P e }`) is kept through a push or a slot write by moving the write into a helper
  whose clause says where each new element came from: `(get_elem? entries.old i ≡ Some x) ⊎
  (x is the new one)`. Prove it with two small lemmas by induction (`get_elem? (l ++ [x]) i`,
  `get_elem? (set l k x) i`); the caller's invariant goal then goes through by the tactic.
  `rw e h` does not rewrite a hypothesis: use `subst (λ l. get_elem? l i ≡ Some x) e h`.
- **The `Some` injectivity and `None ≢ Some`**: `cc (sym r ∙ e)` gives `a ≡ b` from `r : t ≡ Some
  a`, `e : t ≡ Some b`; `absurd (grind_qf only (r, e))` closes `t ≡ None`, `t ≡ Some b`.
- **A clause about a value (`dims`, `small`) of a big `cond`**: split by `elim (bool-cases c)`
  on each test, get `t ≡ Some (bm_of es)` by `rw (z, t) refl`, then `subst (λ x. P x) (cc …)`.
- **Partial (non-`#[total]`) functions in a binary still need loop invariants**, but `⊤`-like
  ones (bounds from the loop test) do; keep i64 pen arithmetic in range with explicit tests in
  the loop condition rather than invariants.
- **String data with non-ASCII bytes**: `b"…\xc3\xa7…"` escapes work in byte strings; generate
  long ones with a script.
## From the script crate (wave 43, scriptfix)

- **Growing a record the heap invariant mentions (`St`) can break a tactic proof elsewhere**
  that only touched the record indirectly (`ops-put_array`'s loop after `St` gained fields):
  move the loop body into its own function with an `ensures` stating its effect in spec terms
  (`put_elem`), and if the loop step is still not found, a small hand answer in proofs/ with
  `rw` of the body's facts closes it.
- **Spec names are global across a crate's specs/ modules**: a new `abbrev pub fun_of` in
  Eval.antt clashed with Heap's; grep `abbrev pub NAME` in every specs/ file before naming one.
- **Moving a spec function to a lower module** (`is_hidden` from Eval to Numbers so `type_of`
  can use it): delete it from the upper module and import it there; the code function can move
  too (eval to ops) as long as its `ensures` names the spec.
- **`--only PREFIX` runs a mutation check in about a minute** (`tools/rbuild run
  //script:script.dev -- --only eval-lex_check`), against several minutes for the whole crate;
  `git checkout -- system/script` (or a copied file) restores. Do not edit the crate while such a
  loop runs.
- **Byte-string literals in code compared against spec lists are hard to prove**; known atoms
  (`lex::KNOWN`, `str_of(st, A_X)`) give spec-side `str_at st A_X` for free.
- **Default parameters are evaluated per call in node's vm contexts too**: a closure capturing a
  context-global that is deleted right after (`(f, r = __g) => …; delete globalThis.__g`) fails
  at the first call; capture it with an IIFE instead (`(r => f => …)(__g)`).
- **A recursive helper added to the continuation transform needs a `-size`** entry in
  proofs/Invariants.antt even when it only passes `d - 1` on (`cps-switch_region-size`).

## From the boxes crate (wave 48, boxtype)

- **A trait as a spec parameter**: `pub trait Fonts { ghost fm: { Self → specs.FM }; fn width(&self,
  …) -> u32 ensures { result ≡ (fm self.now).width key px text.now }; … }` with `FM` a spec
  `record` of functions. A generic function's contract names the member `F-Fonts.fm fonts.now`;
  an impl gives it with `ghost fm = { λ _. specs.console_fm };` (or `λ fs. specs.f fs.faces …`).
  In `proofs/`, a generic function's clause goals take `generics known` (not `known`) and the
  member is `generics.F-Fonts.fm known.args.fonts.now`; its loop invariants are
  `abbrev pub f {𝓁} : (g : _) → f-given {𝓁, _} g` with `f = λ g. record { … g.F-Fonts.fm … }`.
  Threading the spec record as an explicit argument (`run fm i st items`) through the lemmas cost
  only mechanical edits; the geometric theorems needed no property of the font at all once every
  metric is cut with `sat` where it enters.
- **Types the specs name must live in the crate root**: a struct declared in `mod font` is
  `types.font-GlyphMask` in specs and cannot be named as `Rattle.<crate>.types.GlyphMask`; moving
  it to `lib.rt` was simplest.
- **Pixel loops that read the old pixel** (alpha blending): gfx's `painted x y w h row col g old`
  with a value function `g px py = blend … (old px py)` works unchanged: the point being written
  is not yet painted, so `painted … col row ≡ old col row` (one `grind`), and the read pixel `d`
  is `old col row` by `some-get_or` and the `Agrees` invariant. Then gfx's `paint-step` gives the
  column step; the row step and the final `pixels` clause went through by the tactic.
- **Record updates of a field an invariant does not read are free**: `Inv vw (record st { cur =
  record st.cur { cnt = k } })` was accepted from `Inv vw st` as is (projections reduce).
- **Shadowing a parameter** with a `let` of another type gives "expected `TS`, found `u64`" at a
  later use of the parameter's name; rename one of them.
- **Tests that index results**: `assert!(v.len() >= 3);` before `v[2]` discharges the bounds goal;
  for `a - b == 12` in an `assert!`, write `a > b && a - b == 12` (the `&&` gives the fact).
- **Overflow goals on coordinate products** (`r · w + c` with offsets from untrusted ops): take
  the arguments as `u128` with a `requires` bound (`< 2^66`) and split the rare huge case (`r ≥
  2^64`) into its own branch; cheaper than proving bounds from the callers.
- **(cssbox) Early `return`s against a nested `cond` spec**: a function written as
  `if a { return x } if b { return y } …` whose spec is `cond c (cond a x (cond b y None)) None`
  (the shared outer test first) left four `returns` goals the default tactic would not prove.
  Rewriting the code as one `if c { if … } else { None }` / `else if` chain with the spec's
  nesting proved by default.
- **(cssbox) A caller whose goal blows up on a big spec**: mark the callee's spec `unfoldable`
  (instead of `abbrev`); callers then see it as an opaque function and prove by default, and the
  callee's own goal is answered in `proofs/` with `unfolding NAME` and `grind_qf`. Do this only
  for the callees that choose between values (here `bwide`, `blong`, `qword`); making a
  concatenating spec (`quad`, `bside`) opaque made its own `returns` goal unprovable by grind.
- **(cssbox) Wider tables, same theorems**: the cascade's maximality theorems (`wins-inline`,
  `wins-rule`) carried over to a 79-entry winners table by copying them with the length
  constant changed, because their step lemmas (`offer-le`, `offer-has`, `fold-has`, `fold-le`,
  `fold-length`) are generic in the list. A per-declaration map (`eff_b`) only needs a lemma that
  it keeps the property and the importance (`cond-prop` over its `cond`).
- **(cssbox) A second spec mode inside a reader without restating anything**: replace each call
  `decl_of n v` in the step by `decl_x s.bx n v` with `decl_x b n v = cond b (decl_b n v)
  (decl_of n v)`; the old initial states set `bx = false`, so every old spec reduces to what it
  was and no old theorem changes statement.
- **(cssbox) Generated Rattle from Python**: build the text with `str.replace` of placeholders,
  not `%` formatting — Rattle code is full of `%` (modulo).
- **(cssbox) A long byte string spec**: as html's `sy_ua_text`, spell the bytes out in the spec
  (`[ 104, 116, … ]`, generated) and build the value with one `extend_from_bytes(b"…")` per line
  of the source text; the default tactic proves `result ≡ specs.text` (here 1961 bytes).
- **(cssbox) A goal that was proved stops being proved when a spec it unfolds grows**: `eff_b`
  (which calls `decl_b` twice) proved by default until `box_of` gained the item-5 properties;
  then its `returns` goal failed with no change to `eff_b`. Making `decl_b` `unfoldable` fixed
  it; `decl_b`'s own goal (`decl_of` then `box_of` into the same `&mut Vec`) is then three steps
  by hand: `known.box_of.ensures.value ∙ ap (λ m. m ++ box_of n v) known.decl_of.ensures.value ∙
  append_assoc out.old (decl_of n v) (box_of n v)`.
- **(cssbox) A `requires` bound on a helper (`quad`: `p ≤ 54`) surfaces as a caller goal
  `quad-then-c-eq110-requires`** when a new call passes a larger constant; widen the bound to what
  the casts inside need (`p + 3` fits `u8`).
- **(wirecss) A function too big for the default tactic**: when one clause of a large `match`
  stops being proved after adding a case (nav's `image_step_in` `restyled`), move the work of the
  new branches into small helpers whose clauses say exactly what the caller needs (`slot_ended`,
  `sheet_fetched`) and prove those by hand; the caller's clause then follows from theirs.
- **(wirecss) `rw` that "breaks off" inside a record-valued spec**: prove a congruence lemma over
  the arguments instead (`restyle-cong b b' u u' ts ts' is is' h h' …` by a chain of `ap`) and
  apply it; it does not depend on how the terms print.
- **(wirecss) A field of a struct read through a method in a clause**: `self.browser.columns()`
  in code gives `way.columns.ensures.value : result ≡ self.now.columns`; add it to the `rw` list of
  a hand proof whose goal mentions the method's result (`known.step-…` names it `way.columns`).
- **(wirecss) Indexing `self.v[i]` after a `&mut self` call**: the bound proved before the call is
  lost (`in_bounds` goal); read what you need into locals before calling the method.
- **(wirecss) A packing bound that is exactly tight**: adding a bit to doc's paint made a cell
  reach `2^128` only for code points ≥ 2^21; `push_packs` then needs `requires scalar {
  specs.AllScalar cps.now }` (gfx's `decode` ensures it) and the loop invariant carries
  `AllScalar now.c-iterator`; the callers that pass `decode(..)` are proved without change.
- **(wirecss) Splitting one worktree's changes into per-item commits**: `git stash push
  --keep-index` leaves exactly the staged item in the tree, so its mutation checks and tests see
  no later item's edits; pop after the commit.
- **(render) A tree walk proved equal to its spec in one loop**: mirror the spec as a stack
  machine (`Walk { items, idx, todo, frames }`, spec `wstep`/`wgo` with fuel `2 × nodes + 2`);
  `Vec::pop`'s ensures (`last`, `rest`) match spec `top_t`/`pop_t` written with `get_or` and
  `take (length - 1)`. Children are pushed last-first (`kid_tasks fi (k ∷ ks) = kid_tasks fi ks ++
  [task k]`) so the top of the stack is the first child. The whole invariant is `wgo … now.fuel
  now.w ≡ wgo … (wfuel ds) (walk0 vw vh)` with measure `fuel`.
- **(render) Inheritance without a parent pointer**: keep a table of frames (computed style +
  custom properties) and put the frame index in each task; an element pushes its frame and gives
  its children `fr = old frames.len()`. No frame is ever removed, so indices stay valid and the
  spec is just `get_or frames fi frame0`.
- **(render) A big spec made `unfoldable` and its goal answered by hand**: import the name from its
  own module (`Rattle.render.specs.Items`), not a module that re-exports it, or `unfolding NAME`
  is refused. When `grind_qf` hits its step limit (it unfolds css's specs), a `simp (…ensures…)
  refl` chain over the callee ensures proves the same goal.
- **(render) Concatenating a long byte literal**: `extend_from_slice(b"…")`'s ensures is `Appends
  is_clone old other new` and `grind` with `with_exact_clones` runs out of steps on 300 bytes;
  wrap it in a two-line helper `fn append(t: &mut Vec<u8>, b: &[u8]) ensures { t.new ≡ t.old ++
  b.now }` (default tactic proves it) and use `known.append.ensures.value` directly.
- **(render) Theorems about the output of a spec-level walk**: state a Bool predicate over the
  output (`oks ds items idx`), prove each step keeps it (`cond-dep : (c ≡ true → P a) → (c ≡
  false → P b) → P (cond c a b)` for each `cond` in the step, a lemma per spec function), induct on
  fuel, and expose it as an extra clause of the *caller* of the walk function (`lay_out`), whose
  known facts hold the walk's ensures: `subst (λ w. oks … w.items w.idx ≡ true) (sym
  known.items-w.ensures.value) (items-ok …)`. A clause on the walk function itself would need the
  loop invariant restated.
- **(render) `#[partial]` test helpers still get overflow and bounds goals**: use
  `saturating_add`, `Vec::get`, and give counters a type (`let mut n: usize = 0`, otherwise it is
  `i32` and `saturating_add` "has no method").

## boxes wave 51 (boxflow)

- **(boxflow) `rw e t` searches only the goal**, not the hypotheses: to use `eqb p.va 1 ≡ true`
  on a hypothesis about `hmax_step m p`, state small lemmas whose *goal* mentions the `cond`
  (`step-va : is_va p ≡ true → hmax_step m p ≡ max m p.bh := rw e refl`) and hand their results
  to `omega`. `omega` treats `cond (is_va p) …` as an atom and does not split it.
- **(boxflow) State facts about the record projection the goal will show**, e.g.
  `(piece_frag b y A H d p).y`, not about the helper it unfolds to (`ptop y A H p`): `omega`
  matched atoms by how they print and failed with the helper's name, although both reduce to the
  same term.
- **(boxflow) `_` for the branches of `cond-prop`/`inv-cond` is not always inferable** when the
  term is a nested `cond` produced by an `abbrev` (`add_piece`): name the branches with `let`
  and pass them explicitly.
- **(boxflow) Adding a parameter to the machine's `step`** (`rest`, for lookahead) is cheap: the
  `run` loop's invariant `run fm i st (drop i items)` already matches `step … &items[i]
  &items[i + 1..]`; only the lemma signatures change.
- **(boxflow) Recursive code functions over a slice** (`fc_go(m, &items[1..])`) need
  `abbrev pub MODULE-fn-size : ℕ → RefValue (List Item) → ℕ` in `proofs/Invariants.antt` (one
  argument per parameter; `RefValue` from `RattleOwnership.References`); the default tactic then
  proves each branch equal to the spec's clause.
- **(boxflow) A `while` whose condition reads a `Vec` is named after it** (`loop-stk` for
  `while stk.len() > 0 && …`), and every loop of a function with given records needs an entry,
  even `⊤`, plus a `-measure`.
- **(boxflow) Keep `usize` additions out of contracts and tests**: `r.ox + cut` needed a bound
  `Win` does not give; compute the offset from `u64` values you have bounds for
  (`max(nx, BIAS) - bx`). In `#[partial]` tests, a `for` loop over ops with `o.y + o.h` also
  needed a loop invariant; index a few ops and compare `o.h <= 10 - o.y` instead.
- **(boxflow) Generalise a closing lemma over what the invariant does not read**: `close-top`
  takes the pending margin `P` as a parameter, so new margin rules did not touch its proof.
- **(gweb) A struct of module `m` in specs** is `from Rattle.CRATE.types use m-Name as Name`
  (`chrome-Chrome`), not `Name`. A spec module re-exported from `specs/Lib.antt` with `pub from X
  use *` shares one namespace with the others: a new name equal to an old one (`bar`,
  `status_px` in `Screen.antt`) breaks every file that imports both; prefix the new ones.
- **(gweb) Pixel specs and byte slices**: a clause over `&t[..n]` (as `take n t`) did not prove;
  draw the whole text and let the surface clip it (`text_px` is defined on the full list).
  Coordinates computed as `x + 8` need a `requires { x < 4096 }` or a saturating form.
- **(gweb) Calling a new `&mut self` helper inside a function whose clause is proved by hand**:
  the old chain no longer types (the state after the call is another value). Give the helper an
  `ensures rest { self.new ≡ record self.old { field = self.new.field } }` and append `∙ ap (λ
  x. f x) (ap (λ s. s.part) known.helper.ensures.rest)` to the chain.
- **(gweb) `while` loops in a `#![total]` crate need a measure**; a `for k in 0..n` (or over a
  slice) needs none, and `break`/early `return` inside it is fine.
- **(gweb) Pixel-exact screen tests of a renderer**: give the Linux demo of the same crate the
  mode the program paints in (`render_demo --vh 712 --scroll Y`: the viewport only) and compose
  the rest (chrome, focus ring, pointer) in the rig from the spec; then a dump differs by zero
  pixels or the first differing pixels say which layer is wrong.
- **The dev check (`tools/rbuild run //script:script.dev -- --only X`) caches by mtime**: after
  restoring a file from a backup in a mutation check, `cp -p` keeps the old mtime and the next
  run may reuse the mutated result; `touch` the restored file (wave 49).
- **The tactic does not know that `++` is associative**: write the spec in the order the code
  builds the list (`(a ++ b) ++ c`), or split the code so each step appends one piece.
- **A new branch in a widely used spec (`text_with`, `throw_error`) can make unrelated proofs
  time out or fail** (loop invariants of callers): mark the new helper spec `unfoldable pub` and
  answer its own function's goals in proofs/ with `unfolding NAME` + `grind` (wave 49:
  `is_error`, `error_text`, `stack_text`).
- **A size lambda takes one binder per parameter, the `self`/`st` pair counted, then `d`**: when
  the checker says "this λ has N binders, but its type has room for only M", drop binders until
  it matches (`extras-find_last-size = λ _ _ _ _ _ _ _ d. …` for six parameters).
- **Pure helpers with `for i in 0..n` / `for &x in slice` loops need no invariant record**; a
  `while` loop always does, and any loop in a function taking `&mut St` needs a `Spent`
  invariant. Indexing inside such loops is easiest behind an `if i < v.len()` guard, and
  arithmetic with `saturating_*` and clamping casts (`small_i64`, `small_usize` in
  `src/extras.rt`).
- **Hidden prelude names are U+E000 then `$`** (`cps::hidden`): `\xEE\x80\x80$aw`, not
  `\xEE\x80\x80aw` (that is the parser's temporaries' namespace: a ReferenceError at run time).
- **`+` on the prelude's hidden strings (symbols) throws since wave 49**: build them with
  `"…".concat(…)` in gen/prelude.js.

## boxes wave 53 (floats)

- **(floats) Parenthesise casts in comparisons**: `g.x as u64 < m` does not parse (the `<` is
  read as a generic argument list); write `(g.x as u64) < m`.
- **(floats) `grind only` takes a list in parentheses**: `grind only (e, a)`, not
  `grind only e a`.
- **(floats) Loops whose spec is "first k with P" are easiest with list fuel and a done flag**:
  spec `band (k ∷ ks) … y = cond (fits y) y (band ks … (next y))` with the list being iterated
  as fuel, code `for _k in fs { if !done { if fits { done = true } else { y = next } } }`, and
  invariant `cond now.done now.y (band now._k-iterator … now.y) ≡ band fs … y0`. A nat fuel
  (`fs.len() + 1`) needed an overflow proof and did not unfold under the default tactic.
- **(floats) The same pattern for a scan with a stack** (`fit_w`: `Vec<bool>` pushed at opens,
  popped at closes, stop at the unmatched close): the spec's `Close` clause is
  `elim (get_elem? ks (length ks - 1)) [ None ↦ … | Some k ↦ … (take (length ks - 1) ks) … ]`,
  which `ks.pop()` matches directly, and the invariant is the `cond now.done …` form above.
- **(floats) A byte scan that slices words out of its input**: index the spec by start and
  current position, `tw_go fm t line s k (c ∷ r) b` with `drop s (take k b)` for the word, and
  put `s ≤ k` and `k + length now.c-iterator ≡ length b` into the invariant: that is all the
  slice bounds `&b[s..k]` and the `k + 1` overflow need.
- **(floats) `#[partial]` tests are still bounds-checked**: assert `v.len() == n` before
  indexing `v[i]` in a test, or the build fails on the index goal.
- **(floats) Fields set just before a call and reset in the callee keep lemma statements
  intact**: a cursor field (`Cur.cl`, `nl`, `nr`) written by a step before `open_block` and
  zeroed in `child_cur`/`end_at` changed no lemma statement about `open_frame`. The invariants
  that do not read those fields pass through the record update definitionally; where the step
  is a nested `cond`, one lemma `clset-prop P st … : P st → (∀x. P (record st { cur = record
  st.cur { cl = x } })) → … → P (clset st …)` serves every invariant (`Inv`, `CI`, `Keep`, `FI`).
- **(floats) A closing lemma over "the cursor at the close"**: `close-top` takes the cursor `G`
  the frag is built from with `G.cx ≡ c.cx`, `G.cw ≡ c.cw`, `G.cy ≡ c.cy`, so growing a block
  formatting context's root below its floats (`grow`) needed only `gcur-eq` (a two-case
  `bool-cases` on the root flag).
- **(floats) Pure dynamic checks are a cheap way to a strong theorem**: recording a float only
  when `fok` (disjoint from every earlier float of its context, inside its containing block)
  holds makes `FloatsOk` an invariant proved by one fold lemma; how often the check fails is a
  test question (the model counts it: never, over 1429 floats in 199 random pages).

## Wave 54 (webapi)

- `as` is a reserved word in AnTT: a pattern variable named `as` (`(a ∷ as)`) is a parse error far
  from the cause; name it `rest`.
- A numeral on both sides of `≡` under `cond` (`cond a 1 0 ≡ cond c 1 0`) has no type: write
  `◌≡◌ {A = ℕ} (cond a 1 0) (cond c 1 0)`.
- A lemma helper that `grind` must look into (`psmall`) has to be `abbrev`; a plain definition is
  opaque to it (the error says "write `unfolding psmall`" or "did not look into").
- `rw e t` fails with "no occurrence" when the goal already computes `e`'s left side away (a
  `get_or` of a literal list): pass `t` as it is.
- Adding a loop to a function that already has a record in `proofs/Invariants.antt` makes that
  record miss fields (`loop-k`, `loop-k-measure`); a small helper function with no clauses needs
  none.
- A new field in a struct with a `ghost` invariant (nav's `Persist`) or a new struct field
  read by many clauses is cheap when the clauses use `record self.old { .. }`; a spec function
  gaining an argument (`profile_of`, `saved_profile`) is a restatement every caller must follow.
- script's host table is positional (`NAMES[id]`): to add a host function after one bound
  another way (`ID_FETCH`, `bind_async`), put that name at its index too; `bind_async` rebinds
  it. `Math.random` is a host name like any other (`b"Math.random"`).
- Script code cannot add properties to host objects (`VHost`): set on one goes to `Host::call`.
  The engine's ToString of an object never calls a class's `toString` (`String(url)` is
  `[object Object]`).
- dom's demo `#full` mode and the dom tests embed `corpus/script/*.expected`: after
  `gen/check.sh` writes them, run `python3 gen/pages.py`.
## From the html crate (wave 55, htmltok)

- **Byte machines over `foldl` prove themselves**: write each parser as a record state plus a
  `step : S → ℕ → S` spec of nested `cond`s, the code as `for &b in bytes { s.step(b) }` with
  one method per spec function, and the loop invariant `foldl step now.s now.b-iterator ≡
  foldl step s0 now.bytes.now` (a local `Vec` is `now.toks` without `.now`). With that shape the
  default tactic proved the whole tokenizer (53 states), the decoders, the charset extractor
  and the srcset/sizes readers without one hand proof.
- **Factor compound range tests into named predicates** (`is_lead u = leb 55296 u && leb u
  56319`, with a code helper `fn is_lead(u) -> bool`): an `if a && b {} else if c && d {}` chain
  left a goal the tactic could not close, though every fact was in `known`; the same chain over
  single booleans went through.
- **Keep code arithmetic free of facts the tactic cannot see**: a struct field has only its
  type's range, so `(self.hs - 55296) * 1024` needs an invariant. Store what keeps the
  arithmetic in range (`hs = u - 55295`, 0 for none, so `hs - 1` is safe after `hs != 0`),
  widen to `u64`, and clamp with a spec function both sides share (`ent_cp`: out of range is
  U+FFFD) instead of a `requires`.
- **Caps must be in the spec too**: a code-only `if k < 6 { k += 1 }` guard against overflow
  makes code ≢ spec. Put the cap in the spec (`cond (ltb s.nc H_CAP) (s.nc + 1) H_CAP`) or a
  guard into the spec's condition (`ltb s.k 7 && …`).
- **An identity theorem without an invariant**: write the decoder so that `out ++ seq` is the
  input read so far in every branch (in a lead-byte branch write `s.out ++ s.seq ++ [b]` even
  though `seq` is empty there). Then one case split per step (`bcs` on each `cond` test, `rw
  (c1, c2, …) refl`), a sticky error flag (`run-bad`), and list induction over `foldl` give
  `utf8_ok l ≡ true → from_utf8 l ≡ l` (`html/proofs/Encoding.antt`).
- **Mutation checks come in three kinds**, and a wave should have each: code only (the dev check
  must refuse: code ≢ spec), spec and code together (a test must fail: the spec means the wrong
  thing), and spec and code together breaking a theorem in proofs/ (the dev check and the build
  refuse; the dev check also reads proofs/*.antt).
- **Spec names are global across a crate's `pub from X use *` modules**: a second `CAP` in a
  new spec module clashes with Entity's; grep `^abbrev pub NAME :` before adding.
- **`data` is a reserved word in AnTT**: it cannot name a spec function (the tokenizer's data
  state is `data_step`).
- **Python's `html.parser` makes a weak oracle for a standard tokenizer**: it keeps CR and NUL
  and duplicate attributes, and reads markup inside title/textarea. Write a separate reference
  tokenizer (`html/model/reftok.py`), check hand-worked cases against it, and use `html.parser`
  for information only.
## boxes and render wave 56 (boxpos)

- **(boxpos) A new entry point with conditional clauses keeps old theorems without proving new
  ones**: `layout_full = if plain(items) { layout_with(..) } else { drive(..) }` with clauses
  `specs.plain items ≡ true → <layout_with's clause>` proves automatically (the `if` gives the
  premise); callers restate their own clauses with the same premise (render's `laid`, `covered`,
  `shown`: `λ pl. known.layout_full-l.ensures.covered (rw (known.as_slice.ensures.value, pl)
  refl) ∙ …`). Keep the predicate (`plain`) a total spec function with a code twin and a
  one-line loop invariant (`plain now.items.now ≡ plain now.it-iterator`).
- **(boxpos) Driving the proved machine from outside**: making `init`, `step`, `close_el`,
  `bound` `pub(crate)` and calling `step` item by item lets a new module intercept items
  (substitute an `Image` placeholder, skip a subtree, rewrite a style) with no change to the
  machine's proofs. Nested runs are then plain recursion with a fuel parameter.
- **(boxpos) Mutual recursion needs one size abbrev per function, all with the same measure
  shape**: `drive 4f+3`, `table 4f+2`, `place_abs 4f+2`, `drive_root 4f+1` (each calls the
  others with `fuel - 1` or the same fuel and a smaller constant). The binder names and order in
  `M-f-size` are copied from the error message's `given.M-f-size-type`.
- **(boxpos) Saturating everything is the fastest way through overflow goals in layout code**:
  `s32`, `add32`, `addi` (i64 with clamp), `cut40` (`min v 2^40`), `saturating_sub(1)` for
  "last index", and clamped slice bounds (`let hi2 = min(a.hi, len); let lo2 = min(a.lo + 1,
  hi2); &items[lo2..hi2]`); none of these needed a lemma.
- **(boxpos) A clause about a mapped list needs an abbrev to name `map`**: `std.List.map` cannot
  be written in an `ensures`; `abbrev pub fixed_all sy fs = map (fixup sy) fs` in a spec file
  can, and the loop invariant is `foldl pick … (map (fixup now.sy) now.f-iterator)`.
- **(boxpos) Proving a `deepest`-style clause for a variant**: split the function into a helper
  with only the value clause (proved by the loop), and prove the property clause in
  `proofs/*.antt` by `subst (λ r. Deepest x y (fixed_all sy frags) r) (sym
  known.hit_at_go.ensures.value) (hit-deepest x y (fixed_all sy frags))`, reusing the old lemma
  on the transformed list.
- **(boxpos) A backward scan inside a loop needs its index bound in the invariant**:
  `while pj > 0 && l.frags[pj - 1].depth > g.depth { pj -= 1; … }` needed `now.pj ≤ length
  frags` in `loop-pj` (with measure `now.pj`) for the `pj - 1` index goal.
- **(boxpos) Tests indexing results**: give a test helper `ensures { (result.0 < 2^32) × … }` so
  sums in `assert!` have no overflow goals, and return the item rather than an index into a
  `Vec` to avoid in-bounds goals (`hit_at` returns the item already).
- **(boxpos) A Python port that mirrors the code line by line was pixel-identical on the first
  run** for 1500 lines of composition code: port from the code (not the README), keep the
  same names and the same saturations, and let `check.py` count the features exercised (frags
  with `fix`, kind 7, layers ≥ 128, cells) so that "0 differ" is not vacuous.

## From vector (wave 58)

- Nonlinear overflow goals (`x * y` bounded by bounds on x and y) usually fail in `grind`, but
  a tiny helper whose own clause states the product bound often proves (`mul33(a, b: u64) ->
  u128`, requires `a, b ≤ 2^33`, `ensures small { result ≤ 2^66 }`). Callers then add only
  linear sums. Where it does not, `prove! { p ≤ C }` after the product plus a hand proof with
  `le-mul` (`native.Nat mul-le-mul`) works.
- For signed (i64/i128) arithmetic, bounds in contracts are written `pos 0 -ℤ pos N ≤ℤ v` and
  `v ≤ℤ pos N`. Clamp with a helper that `ensures` them (`c33`), and multiply through sign and
  magnitude (`mag(v) -> u64`, then the u128 product): grind then proves every cast and overflow.
  A struct field (`q.x`) loses the bound across calls, so clamp again at use.
- A spec function used inside a loop invariant that grind must NOT unfold (a big `shade`) makes
  unrelated goals of that function time out. Make the wrapper (`fill_v`) `unfoldable pub` and
  give the hand proof that needs its body an `unfolding fill_v` line. A plain `pub` cannot be
  unfolded outside its module.
- A spec list walk that a `while k < n` loop with an early `return` must match: write it by
  index with fuel (`st_go ss t a k (n - k)` over `get_or ss k dflt`). Then add the
  `X-step : k < n → X … (n - k) ≡ X … (suc (n - (k + 1)))` and `X-end` lemmas to the default
  ruleset, as for `qgo`. `ss[k]` and `get_or ss k _` then meet without help.
- `as` is reserved: it cannot name a binder in antt (`(as bs : List Edge)` fails).
- A new spec module (`specs/Lemmas.antt` for `lemmas/*.antt`) needs a `pub mod Lemmas` line in
  `specs/Lib.antt`, or the files under it are "no module".
- The demo of a crate builds the crate's `.tests` target too: a broken `src/tests.rt` fails the
  demo's build.

## From svg (wave 60)

- **A parser written as a byte machine proves with no hand proof at all.** Write the spec as a
  record state, one spec function per mode, and `parse bytes = finish (foldl step start
  bytes)`. Give each code method `ensures { self.new ≡ specs.f self.old b }`, write the loop as
  `for &b in bytes { s.step(b) }`, and set the invariant to `loop-b = λ now. foldl step now.s
  now.b-iterator ≡ foldl step start now.bytes.now`. The default tactic then proved the XML parser
  (23 modes) and the SVG path grammar outright. The same shape works for a fold over a slice of
  structs (`for d in decls { apply(parent, &mut ps, d) }` with `d-iterator`), and for a fold
  whose step is itself a proved function (`computed` = `foldl cascade`).
- **A `for k in 0..N` that builds a list proves against a spec recursive on ℕ.** The invariant is
  `now.ps ≡ base parent now.k`, with `base _ zero = []` and `base p (suc n) = base p n ++ [entry
  p n]`. `k + 1` meets `suc k` without help.
- **Spec constants as literals.** For `MAXDEPTH` written as an `unfoldable pub` spec constant,
  give the code a `fn maxdepth() -> usize ensures { result ≡ specs.MAXDEPTH }` and answer its
  goal in `proofs/` with an `unfolding MAXDEPTH` line and `refl`.
- **Named implicits.** `lemma {n₁ = 1}` must name the implicit: a positional `{1}` is read as a
  universe level and fails with "numeral too large for universe level".
- **Cheap safety for unproved helpers.**
  - Wrap increments in `inc(x) = if x < MAX { x + 1 } else { x }`.
  - Write `e - 1` as `e > s && e <= b.len() && … b[e - 1]`; the guard is the invariant.
  - Clamp the result of float-to-int with a helper that ensures `(lo ≤ℤ result) × (result ≤ℤ
    hi)`.
  - Do products in u128 and saturate.

  With these, ~2300 lines of renderer passed every overflow and index goal with a single loop
  invariant (the output's length in `to_image`).
- **Recursion through two functions with fuel.** Both `draw_el(…, fuel)` and `draw_symbol(…,
  fuel)` call `fuel - 1` versions of each other, and the sizes `2*fuel+1` and `2*fuel` work.
  The binder list for the `-size` abbrev is the function's argument names, in order.
- **Guard the slice range.** In a range like `(s + 4)..v.len()`, `s + 4` overflows unless
  guarded. Prefer testing `s < v.len() && v.len() - s >= 4` first.
- **Chrome for a reference rendering, offline.** Use `google-chrome --headless=new
  --host-resolver-rules="MAP * ~NOTFOUND" --proxy-server=127.0.0.1:9
  --disable-background-networking --virtual-time-budget=3000 --screenshot=… file://page.html`.
  Without `--virtual-time-budget`, an `<img>` of a local SVG is often not yet decoded when the
  screenshot is taken, and the image comes out blank or half drawn. Make the window larger than
  the image and crop it.

## Wave 57 (events)

- A `for &c in b` loop's invariant names the iterator after the loop variable: `loop-c = λ now.
  now.out.old ++ now.c-iterator ≡ now.args.out.old ++ now.b.now; loop-c-measure = λ now. length
  now.c-iterator`. In a measure a slice argument is written `now.t` (no `.now`).
- A counter written `let mut up = 0;` with no other use is an `i32` (a measure over it is in ℤ and
  fails to type); write `let mut up: usize = 0;`.
- `extend_from_slice` gives `specs.clone.Appends …`, not `++`: for `out.new ≡ out.old ++ b` write a
  `for &c in b { out.push(c) }` helper with the invariant above (`copy` into an empty `Vec` is
  fine: the prover closes it).
- A test function that asserts through `match` arms needs `#[partial]`, as the other tests do.
- A type held in a test's local that is dropped (an enum with `Vec` fields) needs `#[derive(Drop)]`.
- `x - HOST_OBJ` in code where the spec has ℕ subtraction wants a bound; `x.saturating_sub(HOST_OBJ)`
  matches the spec's truncated subtraction without one.
- Expandos on host objects get the host prototype of the moment they are first written: a prelude
  that writes `window.x = …` before `Engine::set_host_proto` leaves window without the prototype's
  methods. Write such expandos after it (dom's `__init_page`).
- A `&mut self` call inside a function whose contract talks about `self` needs a `kept` clause on
  the callee (`ensures kept { self.new ≡ record self.old { script = self.new.script } }`), and a
  bounds re-check (`if i >= self.tabs.len() { return; }`) after each `&mut self` call before
  indexing again.
- When a contract would have to change to admit a new effect (nav's `script_net` and `marks`),
  doing the new effect in a separate public step the shells call keeps the old theorem as it is.
- **(boxproof) A 2400-line composition module proved `≡ spec` mostly by the default tactic**:
  write the spec in the code's own shape (one spec function per code function, the same
  argument order, `cond` for `if`, the same saturations), and loops over indices as
  `rfold f s k (b - k)` (`rfold f s k (suc n) = rfold f (f s k) (k + 1) n`) with the lemma
  `rfold-step` (`k < b → rfold f s k (b - k) ≡ rfold f (f s k) (k + 1) (b - (k + 1))`) and
  `rfold-end` in the default tactic: then every `while k < b { …; k += 1 }` invariant is just
  `rfold F now.x now.k (now.b - now.k) ≡ rfold F x0 k0 (b - k0)`. 150 functions, 45 loops,
  7 hand answers.
- **(boxproof) Reading an element in a spec**: code `match opened(&items[i])` is spec
  `h (get_elem? items i)` with `h None = …; h (Some it) = g (opened it)` as clauses (not `elim`);
  the tactic joins `get_elem?` with the index fact. Guard `k < len` in the code and `ltb k
  (length l)` in the spec when the code checks it.
- **(boxproof) Recursion through a spec parameter**: `drive fm (suc f) items lo … = cond … (table
  fm (drive fm f items) items lo …) (dflow fm (drive fm f items) …)` is accepted (partial
  application of the recursive call); the step specs take `R : Run` and the code's ensures write
  `specs.drive (F-Fonts.fm fonts.now) f items.now` for it.
- **(boxproof) When the tactic gives up on a caller whose callee specs are big `abbrev`s, make
  those callee specs `unfoldable pub`**: callers then compare them by their arguments (cheap),
  and each callee's own `returns` goal is answered by `unfolding NAME` + `grind_qf`.
- **(boxproof) Parameters a loop no longer uses are not in `now`**: write `now.args.base` for a
  moved or unused parameter in an invariant (the error lists the fields that can be named).
- **(boxproof) `tt` cannot name a parameter** (it is taken in clauses); nor can `result`.
- **(boxproof) When a function's `returns` goal hits `grind_qf`'s step limit, split the function
  along the spec's abbrevs** (one Rattle `fn` per spec abbrev, e.g. `d_table` → `dt_go` → `dt_m`
  → `dt_lay`): each small goal closes by the default tactic. New functions inside a recursion
  need their own `-size` (`16 * f + c`, below the caller's).
- **(boxproof) Code-only mutation checks are cheap with `--only`**: once every function equals a
  spec, `tools/rbuild run //X:X.dev -- --only <crate>-<fn>` after mutating `fn` reports its goal
  unproved in minutes, without a full build.
- **(boxcover) A theorem about a function whose body is code: add the clause to a thin wrapper**.
  `fn f(..) ensures { result ≡ specs.f .. } ensures c { P result } { f_go(..) }` with the old
  body moved to `f_go` (same `≡` ensures): the clause goal then gets `known.f_go.ensures.value`
  and is `subst P (sym known.f_go.ensures.value) (lemma ..)`. Loop invariants named
  `compose-f-given` must be renamed to `compose-f_go-given`. Inside a recursion the wrapper and
  `f_go` each need a `-size` strictly between the caller's and the callees'; when there is no
  room (`16 f + 11` over `16 f + 10`) rescale every size of the cycle (`32 f + 2k`, the driver
  `32 * fuel`).
- **(boxcover) A tuple on the left of `≡` whose type is not fixed by the right needs the type**:
  `◌≡◌ {A = A × B} (a1, b1) (a2, b2)`.
- **(boxcover) Simulating a big state fold by a small one**: to prove `(rfold f s k n).text ≡
  T ..`, define a small state (`PD ds = (ds.st.text, ds.st.skip, ds.next, ..)`), a step `g` on it,
  prove `g (PD x) j ≡ PD (f x j)` for one step, and lift with `rfold-comm P f g` (`rfold g (P s)
  k n ≡ P (rfold f s k n)`). For record updates inside `cond`, a `cond-both`/`cond-prop` lemma per
  projection keeps the step proof by cases.
- **(boxcover) `elim (bool-cases b) [ inl q ↦ .. | inr q ↦ .. ]`, not `bool-cases b (λ ..) (λ ..)`**;
  the case variables cannot be named `yes`/`no` (constructors). `cc` will not turn `eqb k j ≡
  true` into `k ≡ j`: use `eqb-true k j q` (lemmas/Line.antt).
- **(boxcover) Clause names of `&mut` functions are still `-returns-clause-NAME`** (e.g.
  `compose-shift_range-returns-clause-moved-goal`); the clause states `l.old`/`l.new`.
- **(boxcover) Multi-line antt in an ensures**: `ensures name {` then the text on the next lines
  and `}` alone; text on the `{` line is refused when it continues below.
- **A match whose arms join can be too big for the tactic.** A function like `simple_text` with
  a dozen arms failed with "tactic doesn't prove returns". Put `return …;` in every arm, and move
  any big arm into a helper with its own `ensures`.
- **Guard test indexing too.** `#[partial]` test code still gets `in_bounds` goals for `l[i]`.
  Small helpers such as `fn at(l, i) -> T { if i < l.len() { l[i] } else { default } }` remove
  them.
- **Long `cond` chains in a spec.** A 50-way `cond (eqb p 79) … (cond (eqb p 80) …)` chain that
  ends in `None`, or an 11-way dispatch, is beyond the tactic. Split it by ranges (`cond (leb p
  99) (part_a p w) (part_b p w)`), with code split the same way.
- **Nested `elim` in an abbrev used elsewhere.** Once `lword` became `elim a [ None ↦ elim b
  [...] | ... ]`, its callers' proofs failed, though `lword` itself still proved. Write it as a
  pattern-matching helper on the two options (`lword_k (Some c) x … = …; lword_k None (Some c)
  … = …; lword_k None None … = None`) and call that.
- **Call the function whose spec the caller's spec names.** `x3_of`'s spec used `x3_code nws`;
  calling `x3_kw(word0(nws))` after a length check did not prove, calling `x3_code(nws)` did.
- **Many pushes.** 79 `v.push(x)` lines prove against a 79-element literal; 154 did not. Use a
  `while i < N { v.push(x); i += 1 }` loop with invariant `now.v ≡ replicate now.i x` and a
  `replicate-snoc` lemma (`replicate-append-replicate j 1 a`) in the crate's ruleset. Declare `i:
  usize`: an unannotated `0` is an i32 and the invariant gets ℤ.
- **Generate tables once for spec and code.** A Python generator writing both the `.antt` and
  the `.rt` (here `model/gen_x3.py`) keeps 100-entry keyword tables and their if-chains in step.
  Avoid spec names that clash with another module's (`ws_table` existed in Value.antt: two
  globs, one name).
- **Keep a crate's growth out of its callers' proofs.** Adding box3 readers behind Sheet.antt's
  reader (through `decl_3` and `needs_t`, both `abbrev`) broke html's proofs of functions that
  only call css (`lsheets_i`, `move_`, `vh1`): their tactic unfolds the whole chain. Making the
  boundary definitions `unfoldable pub` (as BoxVal.antt's `decl_b` already was) and answering
  their own goals in `proofs/` (`unfolding decl_3` with the two `ensures` and `append_assoc`;
  `unfolding needs_t` with `grind_qf`) fixed it. Build `//...` after every change to a spec
  another crate reaches, not only at the end.

## Wave 64 (brotli, woff)

- **The flate `run step fuel state` pattern scales to a whole format with almost no hand
  proof.** Write each spec loop as `run (f_step ..) FUEL init` and the code as `let mut f = FUEL;
  let mut cur = init; loop { if f == 0 {return None;} let (done, next) = match f_step(.., cur)
  { None => return None, Some(x) => x }; if done {return Some(next);} cur = next; f -= 1; }`. The
  invariant is `run step FUEL init ≡ run step now.f now.cur` plus the bounds the step needs, the
  measure is `now.f`, and `run-stop`/`run-done`/`run-next` in the default tactic close the rest.
  The whole woff crate needed one hand proof (a `Vec<Vec<u8>>` element assignment).
- **A step's `requires` bounds must come back as its `within` clause**, e.g. `ensures within
  { (r : _) → result ≡ Some r → r.1.0 ≤ n }`, so that the loop invariant can carry them. If not,
  the invariant's preservation goal fails with no hint of the cause.
- **Constant arrays: read them only through a helper**, `fn at8(l: &[u8], i: usize) -> usize
  ensures value { result ≡ get_or l.now i 0 } { if i < l.len() { l[i] as usize } else { 0 } }`.
  Call it as `at8(&TABLE, i)` and give the spec the same list as an abbrev. A direct `TABLE[i]`
  leaves an element-value goal the tactic cannot close.
- **Struct elements of a slice: spec them through `get_elem?`**, with `e_tl : Option Ent → ℕ`
  (`e_tl None = 0`, `e_tl (Some e) = e.tl`) and two lemmas in the default ruleset:
  `get_elem? es i ≡ Some e → e_tl (get_elem? es i) ≡ e.tl` (`rw h refl`) and
  `length es ≤ i → e_tl (get_elem? es i) ≡ 0` (from `get_elem?-eq-none`). Then
  `if i < es.len() { es[i].tl } else { 0 }` proves itself. A spec with `get_or (map (λ e. e.tl)
  es) i 0` did not.
- **`pad4` of an appended buffer is not the append of `pad4`**: `body.extend(d); pad4(&mut body)`
  does not match a spec `body ++ pad4 d`, even when `body` is always 4-aligned. Pad a copy of `d`
  and append that.
- **Avoid sum-overflow goals by comparing against a difference.** Write `b <= c && a <= c - b`
  for `a + b <= c`, and `tl <= len - off` for `off + tl <= len` (with `off ≤ len` from a
  `requires`). The spec keeps the sum; the tactic sees that both are equal.
- **Names the parser reserves**: `data` cannot be a binder in an `elim` arm (`Some data ↦`);
  write `«data»` or rename it.
- **A spec that uses another crate's spec in a code clause must re-export it**:
  `pub from Rattle.font.specs use csum, dir_ok` in the crate's spec file. Otherwise
  `specs.dir_ok` in `ensures` is "not nameable from here". The same holds for `run` from flate.
- **A record type from code that is generic in a model type needs the parameter in specs**:
  `Blk (ℕ × List ℕ)` when the struct holds a `Huffman` whose model is `ℕ × List ℕ`.
- **Proof modules**: a `Vec<Vec<u8>>` `put` (`if i < v.len() { v[i] = x; }`) proves like the
  `Vec<u8>` one. The `else` path's equation is named `way.end-<param>` (here `end-ds`, not
  `end-v`), and the error message lists the field names.
- **Mutation checks of a clause alone**: change the code and the spec the same way (e.g. the
  size test to `lim + 1`). `value` still holds, so the build fails only on `limited`. Several
  mutations in different functions can share one `tools/rbuild build --keep_going //a:a //b:b`,
  since each failing function is reported separately.
- **Don't wrap `tools/rbuild` in `timeout`**: killing the client leaves the remote build in an
  unknown state. Run it in the background with its output redirected to a file, and poll the
  file.

## From tree (wave 62: the HTML tree builder as a spec machine)

- **A machine of ~350 spec functions is easiest written from a template.** `dom/gen/Build.antt.in`
  writes byte strings as `«name»` and `gen/expand.py` turns them into `[ 110, 97, … ]`; the
  template stays readable and the names cannot drift from the code's `b"name"`.
- **Specs see only what is above them**: a continuation helper used before its definition is an
  "unknown name" error, not a forward reference. Inline it with tuple projections (`(f b x).0`)
  or order the helpers bottom-up.
- **A literal fuel (64) in a recursive spec makes the tactic unfold the machine 64 times** and
  every goal that mentions it (even a loop's `-init`) fails or times out. Name it `unfoldable pub
  TFUEL : ℕ` with `TFUEL-is : TFUEL ≡ 64` (`unfolding TFUEL; refl`), use `TFUEL` in the specs and
  invariants, and give the code a `fn fuel() -> usize ensures { result ≡ specs.TFUEL } { 64 }`
  whose goal is answered by hand (`unfolding TFUEL`, `refl`; import `refl` from
  `RattleGenerated.Prelude`).
- **A big dispatcher called from a small function**: when `f_start` calls `mode_start` (a
  22-mode dispatch), the caller's `returns` goal unfolds the whole dispatch and fails. Make the
  dispatcher's spec `unfoldable` (`t_mode_start b … = t_mode_start_go b …`), give the code a
  one-line wrapper with `ensures ≡ t_mode_start` calling the real one (`≡ t_mode_start_go`), and
  answer the wrapper's goal with `unfolding t_mode_start` and `known.mode_start_go.ensures.value`.
- **Compound `&&`/`||` conditions in a chain of early returns** defeat the tactic (`dt_quirks`):
  give each condition a named predicate function (code and spec), and split the chain into
  helper functions of two or three returns each.
- **`k + 1` where k is an index found by a scan**: the overflow goal is not provable from the
  scan's spec; `k.saturating_add(1)` with spec `sadd k 1` is. In the other direction, where the
  spec says `k + 1` and k is below a length, plain `k + 1` proves.
- **A function mutating fields and computing a value in between** (`inner_step`) is proved far
  more easily split into helpers that each do one mutation and return `(self.new, value)`;
  the spec then nests their functions in the same order.
- **Test helpers are checked too** (even `#[partial]`): index with `.get()`, iterate with `for`,
  use `saturating_add`, and guard constant-array indexes with `if i >= ARR.len() { return … }`.
- **Helpers with no contract still need loop invariants for `while` loops** (and for a `for`
  loop whose body leaves an index or overflow goal). Rewritten as `for k in 0..n` with `.get(k)`,
  `saturating_add`/`saturating_sub` and a skip counter instead of advancing the index by hand,
  the same helpers (`looks_svg`, `svg_case`, `attr_at` in nav's gpage.rt) need no invariant at
  all. A small decimal number: index `b"0123456789".get(n % 10)` rather than casting to `u8`.
- **A failing `#[test]` reports only `panicked`**, with no line: split a long test into several
  `#[test]` functions (one per topic) to see which assertion fails before guessing.
- **html's `pick_source` counts `src` as a 1x candidate after the srcset's** (html's rule): with
  `srcset="s 300w, l 1200w"` and a `src`, at 1024 px the `src` (density 1.00) wins over `l`
  (1.17).
- **Inline `<svg>` without touching render**: replace the element in the lay-out copy of the
  `Dom` by an `img` (`create_element`, `insert_before`, `remove`) whose `src` is a private key
  (`about:inline-svg/N`) and put the drawn picture at that `img`'s place in the picture table;
  dom's `outer_full` lowers attribute names, so restore SVG's mixed-case names (`viewBox`) before
  `svg::parse`.
- **Two `pub from M use *` re-exports in `specs/Lib.antt` must not share a name**: a new spec
  module's `port_or` clashed with `Machine`'s ("comes by two globs and means two things"). Rename
  the new one rather than naming one at every use.
- **A theorem restated with a new parameter can stop catching a mutation**: once a request
  theorem says `ae_for (asks_br f)`, changing `asks_br` in spec and code passes. Add a lemma
  pinning the parameter (`f.transport ≡ Plain → asks_br f ≡ false`) and re-run the mutation.
- **A trace theorem over a machine**: define `run f evs = foldl react f evs` and per-slot
  `bytes k evs`, prove an invariant of every prefix (`inv-step` by event, `inv-run` by
  `foldl-append`), and state the conclusion as a split of the trace (`A0 ++ A1 ++ w ∷ A2 ++
  [d]`) with Σ-types; `run-snoc` (`run f (evs ++ [e]) ≡ react (run f evs) e`) is the one rewrite
  every step needs.
- **A loop over `&[Header]` filtering into a new `Vec<Header>`**: the invariant
  `now.out ++ e2e_from now.hs.now now.h-iterator ≡ end_to_end now.hs.now` with a recursive spec
  over the remaining headers proves with no further lemma (push `Header { name: copy(..), value:
  copy(..) }`).
## Wave 65 (`flex`: flexbox in boxes, render on css's box3 style)

- **A long spec pipeline in one code function overruns `grind_qf`'s step limit** even with
  `only`: split the code along the spec's abbrevs (`fe_1` → `fe_2` → … → `fe_9`, each with
  `ensures { result ≡ specs.fe_k … }`), make the outer spec `unfoldable pub`, and prove its
  returns by hand: `known.fe_1.ensures.value ∙ ap (λ z. fe_1 … z) (…)`. Lemmas about the
  unfoldable function need `unfolding NAME` under their signature.
- **A for-loop inside an `if` gets the name `loop-x-then-rev`** and wants a measure like a while
  loop; moving the loop into a helper function (`m_rev`) gives an ordinary `loop-x`.
- **A parameter the loop does not touch is not in `now`**: use `now.args.lo`. `&mut` parameters
  are `now.x.old` (current) and `now.args.x.old` (initial).
- **Name collisions with other spec modules are silent at the call site**: a code function
  `inc` whose spec was `specs.inc` resolved to another module's `inc` (Flow) and failed later.
  Give new spec functions a prefix (`finc`, `fro_step`, `flp_go`).
- **`simp` with a call's `ensures` can expand an `abbrev` record constructor** (`fr3 r e =
  record { b = r.base; … }`) together with a large callee spec (`computed_box3`) and then fail
  on `refl`; `rw (…) refl` with the same equations kept the terms folded. Split such a goal into
  `let` steps, one per call, and chain them with `ap (λ b. fr3 b e)`.
- **A list theorem is easiest on an index-free recursive spec**: the final clamp written as
  `cm (x ∷ r) t j = fclamp … (get_or t j 0) ∷ cm r t (finc j)` (code: push in a loop, invariant
  `now.out ++ cm now.x-iterator now.t.now now.j ≡ cm now.xs.now now.t.now 0`) made
  `clamped xs (cm xs t j) ≡ true` a two-line induction (`grind (ih)`); the earlier `foldl` of
  `set` at an index had no such proof.
- **Random-page cross-checks fill a small tmpfs**: an 800 × 1000 PPM is 2.4 MB; delete each one
  that matches (boxes' `model/check.py` now does).
- **A property not proved can still be tested exhaustively on the model**: boxes'
  `model/props.py` asserts the flex theorems on every container of the random pages (no binary
  needed), with the premise written on the result.
## From wave 67 (interact: gweb, browse select, nav gstate)

- A spec function used in a lemma by pattern matching must be `abbrev pub` (a plain `pub`
  definition did not reduce: `hits q v j []` stayed stuck). `length` of a list literal does not
  reduce either: recurse over a list (one step per element) rather than over `length l` as fuel.
- `foldl f (j, acc) l` loops over a slice (`for &c in v` with a counter beside) prove with the
  invariant `foldl f (now.i, now.out) now.c-iterator ≡ foldl f (0, []) now.v.now` plus
  `now.i + length now.c-iterator ≡ length now.v.now` (for the counter's overflow) and any facts
  about locals made before the loop (`now.ql ≡ lowered now.q.now`): the default tactic then
  proves the function. A "found exactly the matches" lemma is then one induction over l
  generalised over j and acc (`fold-hits`, `append_assoc`).
- In a non-total binary the prover still treats each call of a pure helper as a new value:
  `if y < top(g) … (y - top(g)) as u32` leaves goals; bind `let tp = top(g);` once. Give small
  geometry helpers `ensures { result ≤ N }` so `as u32` casts and sums need no guards.
- An `ensures` on a `Vec` passed by value names it bare (`specs.vstep t.now out w`), not `out.now`.
- QMP `send-key` takes qcodes: `#` is `shift-3`; chords like `ctrl-tab`, `shift-ret`; a double
  click must be sent in one QMP session (two `qmp.py click` runs are > 500 ms apart).
- An empty `<input>` has a 4-pixel-tall control area in render's geometry: click at its top.
- **(wave 68) A struct invariant goal (`invariant_of-self-N`) is answered with a record**:
  `record { bound = … }`, one field per invariant name; the invariant on entry is
  `known.ranges.self-invariant.bound`.
- **Facts from inside one branch of an `if`/`match` are under `way.`** (the name the `elim`
  case binds), not `known.`: `elim known.match-x.branch [ | inl way ↦ … way.call.ensures… ]`.
  A fact before the branch (e.g. `age`'s `ensures`) is reached the same way when the call is
  inside it.
- **`open` is a reserved word in AnTT**: a spec parameter named `open` fails to parse; use
  another name (`est`).
- **Passing `_` for a record argument that a lemma updates** (`record s { … }`) infers wrong
  components or none; write the record update in full in the proof and pass it explicitly, and
  take the `Op …` proof first so the later implicit arguments come from it.
- **Loop records for loops with no state to carry** (`while i < v.len()` searches) still need
  an entry in `proofs/Invariants.antt`: `loop-i = λ now. ⊤; loop-i-measure = λ now. length
  now.self.idle - now.i`.
- **To prove a counter changes only under a condition** (`parks` changes → `reusable` held),
  compute the condition once before the loop into a local (`keep`) and carry `(now.keep ≡ spec
  …) × ((now.self.old.parks ≡ now.args.self.old.parks) ⊎ (now.keep ≡ true))` as the loop
  invariant; give each other function touched on the way a `same` clause for the counter.

## Wave 70 (`paint`: CSS decorations through vector, calc lengths)

- **Loop invariants live in the crate's `invariants` module only**: `given` records
  (`deco-pic_of = record { loop-i = …; loop-i-measure = … }`) put in a new proofs module were
  ignored ("has goals that proofs/ doesn't answer", listing even `loop-i-init`); the same records
  appended to `proofs/Invariants.antt` (with their `from Rattle.<crate>.crate.given use …-given`
  import) were found.
- **A `for x in slice` loop needs only `loop-x` (no measure)**; a `while` loop needs both, and a
  measure must be a term of the record's fields: hoist a bound computed in the condition
  (`let lim = …; while c < lim`) or the measure cannot name it. A `let mut n = 0` with no type
  is an `i32`, whose field is a `ℤ`: `16 - now.n` then fails "expected type `ℕ`" — write
  `let mut n: u64 = 0`.
- **Narrowing casts are proof goals** (`cast-result : w < 2 ^ 32` for `w as u32`), as are
  `i64` sums and `0 - x`. In code that is not specified (pixel plumbing), `saturating_add`,
  `saturating_sub`, `saturating_mul` on both `u64` and `i64`, small helpers with an `ensures`
  bound (`fn mn(a, b) -> u64 ensures { result ≡ min a b }`, `fn sat8(v) -> u32 ensures
  { result ≤ 255 }`) and a clamp before each cast discharge them without any proof file.
- **Hoist `v.len()` out of a loop that writes `v`**: `while j < len_o && j < o.len()` with
  `let len_o = o.len()` gives a measure (`now.len_o - now.j`) that does not depend on the
  vector's length staying the same through `o[j] = …`.
- **A wrapper keeps an old entry point's behaviour without a new theorem**: `display_list`
  became `dl_x(…, &[], &[])` (the decorated walk with no decorations); its loop invariants
  moved with it (the `given` record is renamed `paint-dl_x`), and `inside` still follows from
  `dl_x`'s own clause.
- **A new operation kind is a new spec fold, not a change of the old one**: `op_px3` (kind 3
  reads the display list's own pictures, the rest is `op_px`) and `paint_all3` beside
  `paint_all`; `paint_list` keeps its clause word for word, and the lemma `paint_all3-old`
  (induction on the list, `rw (op_px3-old …)`) says the two agree when no op is of kind 3.
- **Headless Chrome for reference pictures without the network**: `--proxy-server=127.0.0.1:9
  --host-resolver-rules="MAP * ~NOTFOUND" --disable-background-networking
  --disable-component-update` with `file://` pages and a scratch `--user-data-dir`.
- **In a `given` record, invariants and measures see arguments differently**: a slice argument
  is `length now.t.now` in `loop-x` but `length now.t` in `loop-x-measure` (the measure gets
  values, the invariant references); the checker says "`.now` projects from a record, but this
  has type `ListOf`" when it is the wrong way round. A function whose loops are all `for` loops
  over slices with no goals needs no record at all (an empty `record { }` does not type-check).
- **css's `computed_text3` gives a text property only when its value is one word** (`x3long`
  takes one word; `box-shadow: 0 4px 12px …` comes back empty): a consumer has to read the
  winning declaration's text itself (render's `text_fallback`). And css composites translucent
  colours over 0x101418, so alpha must be recovered from the text if it matters.
- **Several mutations in one build hide each other at different stages**: a broken lemma fails
  `contracts` and stops the build before the code's theorems are checked; run lemma mutations
  apart from code mutations.
- **A spec `abbrev` must stand below every name it uses** (wave 72): `t_fixed` written next to
  `distribute` failed with "`zeros` is not in scope: the file declares it further down"; move the
  new definition below its dependencies rather than reordering old ones.
- **New spec names used only in an invariant need their own import line entry** in
  `proofs/Invariants.antt` (`dsumw1`, `tfx_step`): the error names the module that has them.
- **Generating CSS from attributes is a cheap way to honour HTML's presentational hints**: one
  sheet of `:where(TAG[NAME="VALUE"])…{…}` rules placed second (author level, specificity 0)
  reuses css's parser, matcher and cascade, and the only new proof is the text it writes.
- **Check a hand-written prototype against Chrome before proving anything**: a `<style>` block
  injected into a saved copy of the page showed which hints mattered (bgcolor, width, center,
  quirks text-align) in minutes; the spec then followed the prototype.

## From wave 71 (scriptweb)

- **(scriptweb) Adding a field to `script::St` broke a proof in another crate**: nav's
  `scripts-impl-Session-scripts_begin` returns-clause (a `grind_qf` over the whole state) failed
  once `St` had one more field, even with nothing in nav changed. Keep new engine state in the
  heap instead (wave 71 keeps the global object in a hidden first variable of the global scope,
  and array expandos in the existing `hexp` list) and build `//nav:nav` after any change to a
  struct another crate's proofs see.
- **(scriptweb) An object-literal proof grew past the default tactic once the state grew**:
  moving one arm (`prop_go`'s computed key) into a function of its own, with its own spec and
  size (`8 * d + 1`), made both proofs go through unchanged.
- **(scriptweb) `rattle_test` has no test filter**: to split a slow target, move tests to a
  second crate (`//script/corpus_test`, a library depending on `//script` with only
  `#[cfg(test)]` items), and have the generator write both files.
- **(scriptweb) A `const` array's length is part of its type**: `const KNOWN: [&[u8]; 202]`
  with 203 entries fails in the interface step with a confusing `expected &[u8; 0]` on every
  entry; bump the count with the list.
- **(scriptweb) Two loops in one function**: the second unlabeled loop that mutates the same
  variable gets an unpredictable given name; label it (`'ctor: loop`, `break 'ctor`) and give
  `ctor` / `ctor-measure` in the record.
- **(scriptweb) Loops over constant tables**: `while i < TABLE.len()` needs a measure, and
  `length TABLE` is not in `now`; add a literal bound to the condition (`i < 64 && …`) and use
  `64 - now.i`.
- **(scriptweb) Overflow goals in parsing loops**: guard digit accumulation with
  `saturating_mul`/`saturating_add` rather than a count check the tactic cannot carry across
  iterations; the count check still decides the value.
- **(scriptweb) A hand proof that reads a `known` field ties a mutation test to field names**:
  removing the call that produced the field fails with "record has no field", which still fails
  the build but for a structural reason; mutate the callee's body instead to see the goal fail.
- **(scriptweb) Where `float::parse` is slow**: about 1 ms per call whatever the text; a Clinger
  fast path (≤ 15 digits, |e| ≤ 19, one `mul`/`div`) in front of it made the prelude load 40×
  faster. `float::print` is about 0.1 ms, but `specs.num_text` pins it.
