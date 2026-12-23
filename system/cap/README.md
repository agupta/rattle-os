# cap: the capability table

A tree of capabilities, as in seL4's derivation tree. `Table` holds every capability; a `Cap` is a
linear handle to one entry. Interface and contracts: `docs/STAGE2.md`, section `cap`.

```rattle
pub struct Rights(u32);   // Copy; none(), from_bits(), bits(), is_within()
pub struct Cap { .. }     // private field; not Copy, Clone or Drop
pub struct Table { .. }

impl Table {
    pub fn new() -> Table;
    pub fn mint(&mut self, object: u64, rights: Rights) -> Cap;
    pub fn derive(&mut self, from: &Cap, rights: Rights) -> Option<Cap>;
    pub fn check(&self, cap: &Cap, need: Rights) -> Option<u64>;
    pub fn revoke(&mut self, cap: &Cap);
    pub fn delete(&mut self, cap: Cap);
    pub fn forest(&self);   // a no-op whose contract states the invariant
}
```

## The model

Contracts see a `Table` as a list of `specs.Slot` (`live`, `object`, `rights`, `parent`), indexed by a
capability's id, and a `Cap` as its id. `specs.lookup t c` reads that list as the finite map of
STAGE2: `Some (entry object rights parent)` if `c` is live, else `None`. A slot is never reused: a
revoked or deleted capability keeps its index, marked dead, so a stale `Cap` never becomes live again.
Everything below is in `specs/Model.antt`.

## What is proved

Every function is `#[total]` (no panic, terminates), and the full build (`tools/rbuild build //cap`)
checks every contract with no axioms.

- **Mint** (`Minted`): the new id was never used (`length old ≤ c`), it maps to
  `entry object rights None`, and every other id maps to what it did.
- **Attenuation** (`derive`): `refused`: a `None` result means `allows old from rights ≡ false` and the
  table is unchanged. `child`: a `Some c` result means `allows old from rights ≡ true`, and
  `Derived`: `c` is fresh, maps to `entry (object_of old from) rights (Some from)`, and nothing else
  changed. `allows t c need` is `live t c && subset need (rights_of t c)`, with
  `subset a b = eqb (bit_and a b) a`. So `derive` returns `Some` exactly when `from` is live and
  `rights ⊆ rights(from)`.
- **Check**: `result ≡ cond (allows t cap need) (Some (object_of t cap)) None`.
- **Revocation** (`Revoked`): every descendant of `c` (`Desc`, the transitive parent relation) is
  dead afterwards, and every capability that isn't a descendant maps to what it did (so `c` itself is
  kept). **Delete** (`Deleted`): the same, and `c` is dead too.
- **Invariant** (`Forest`), a ghost field of `Table`, and an `ensures forest` of `new` and of every
  function that changes the table: a live capability's parent is live and has a smaller id, has the
  same object, and has every right that the child has. `Table::forest` states it for any `&Table`.
- **Lemmas** (`specs/Lemmas/Forests.antt`, for other crates to cite):
  - `desc_lt`: under `Forest`, an ancestor's id is smaller than its descendant's, and `acyclic`:
    no capability descends from itself (the parent relation has no cycle);
  - `desc_inherits`: a descendant's rights are a subset of its ancestor's, and its object is the
    ancestor's;
  - `root_of`: every live capability is, or descends from, a live root (no parent), whose rights
    include its own and whose object is its own (`RootOf`). This is STAGE2's attenuation lemma.

The proofs are in `proofs/`: `Facts.antt` proves facts about the model alone, including the loop
invariant of `revoke` (`Inv`), and the other files answer the compiler's goals from them.

## By construction, not by theorem

- **Unforgeable**: `Cap` has one private field and no public constructor, and it is neither `Copy`
  nor `Clone`, nor `Drop`. Only `mint` and `derive` make one, and `delete` takes one back. That
  follows from Rattle's visibility and linearity rules; no AnTT theorem states it.
- **`mint` is public.** STAGE2 asks that it be visible only to `system`. Rattle has no visibility
  between two crates, so `mint` is `pub`, and the authority to mint is holding the `&mut Table`. The
  `system` crate should own the table and not lend `&mut` to others.

## What is not proved

- **Which table.** A `Cap` is only an index, and nothing ties it to the table that made it. Given a
  second `Table`, a `Cap` from the first would name whatever has that index in the second. The design
  assumes one table in the image. A table id kept in each `Cap` would need a global counter.
- **Clients don't know that a `Cap` they hold has an id below the table's length**, so from the
  contracts alone a client can't rule out that a later `mint` reuses the id of a stale `Cap` it holds.
  (The code never does: ids grow with the list.)
- **Space.** Dead slots are never reclaimed, so the table only grows. `push` may abort when out of
  memory, as any allocation may.
