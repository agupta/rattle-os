# names: directories of named objects

A pure crate (no I/O, no store): a directory is a finite map from names to 32-byte object hashes,
with one canonical byte encoding, so that a directory can itself be stored as an object and its
hash names the whole namespace below it. Changing a name gives a new directory (a new root); the
old one is untouched, so old roots stay valid (snapshots for free). Every function is `#[total]`
(crate-wide `#![total]`). The definitions are in `specs/Names.antt`, the lemmas in
`lemmas/Dirs.antt`.

## The model

A name is 1 to 255 bytes of well-formed UTF-8 (RFC 3629: no overlong forms, no surrogates, nothing
past U+10FFFF) with no `/` (`specs.name_ok`, with the UTF-8 check a DFA, `specs.utf8`). Names are
ordered bytewise, a prefix first (`specs.cmp`: 0 before, 1 equal, 2 after). A directory
(`specs.Dir`) is a list of entries `(name, hash)` whose names are all valid, whose hashes are 32
bytes, and whose names strictly increase (`specs.dir_ok`); the type `Dir` carries that as a ghost
invariant, so every `Dir` value is one.

The encoding (`specs.print`): `RDIR`, then per entry, in order, one byte holding the name's length,
the name, and the 32 hash bytes. `specs.parse` reads that back and accepts only a well-formed
directory (bad magic, a zero length, a truncated entry, an invalid name or names out of order give
`None`).

## API

| Item | Contract |
|---|---|
| `cmp(a, b) -> u8` | `result ≡ specs.cmp a b` |
| `is_utf8(bytes)`, `name_ok(name)` | `≡ specs.utf8 bytes`, `≡ specs.name_ok name` |
| `Dir::new()` | the empty directory |
| `d.len()` | the number of entries |
| `d.lookup(name) -> Option<[u8; 32]>` | `≡ specs.lookup d name` |
| `d.bind(name, hash) -> bool` | `valid`: `result ≡ specs.name_ok name`; `model`: `d' ≡ cond result (specs.bind d name hash) d` (an invalid name changes nothing) |
| `d.unbind(name)` | `d' ≡ specs.unbind d name` |
| `d.names() -> Vec<Vec<u8>>` | the list: `≡ specs.names d`, in increasing order (see below) |
| `d.print() -> Vec<u8>` | `value`: `≡ specs.print d`; `round_trip`: `specs.parse result ≡ Some d` |
| `Dir::parse(bytes) -> Option<Dir>` | `≡ specs.parse bytes` |

## What is proved

Each contract above, for every argument, and that nothing panics or fails to terminate. And, in
`lemmas/Dirs.antt`, for the specs:

- The order: `cmp-refl`, `cmp-eq` (`cmp a b ≡ 1 → a ≡ b`), `cmp-flip`, `cmp-trans`, `before-trans`.
- The finite map: `lookup-bind` (`lookup (bind d n h) m ≡ cond (same m n) (Some h) (lookup d m)`),
  `lookup-unbind` (for a sorted `d`, `lookup (unbind d n) m ≡ cond (same m n) None (lookup d m)`).
- Directories stay directories: `dir-bind` (valid name, 32-byte hash) and `dir-unbind`.
- The list: `names-lookup` and `lookup-names` (a name is listed exactly when it is bound),
  `names-increase` (each listed name comes strictly before the next).
- The encoding: `parse-print` (`dir_ok d → parse (print d) ≡ Some d`) and `print-injective`
  (two directories with the same encoding are equal). So a directory's hash determines it.
- That the code's search (`place`) does what `bind`/`unbind` say: `bind-at`, `unbind-at`.

Mutation checks (each made the build fail, then was undone): `print` writing a wrong magic byte;
`found` testing `cmp == 0`; `unbind` not removing; `parse` not checking `dir_ok`; `sorted` accepting
equal names; `lookup` matching on `!= 2`; the spec `print` appending a byte (breaks `parse-print`).

## Tested only

`src/tests.rt`: UTF-8 examples (valid and invalid), which names are accepted, and a bind / lookup /
print / parse run including rejected encodings.

## Not established

Nothing about the store: that the hash of `print d` is unique to `d` rests on the store's hash
(SHA-256) being collision-free, which is assumed, not proved. Names are compared bytewise, not
by Unicode normalization (two spellings of "é" are different names).
