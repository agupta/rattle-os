# profile: what a browser remembers, as bytes (wave 33)

A browser profile (cookies, visit history, bookmarks, and since wave 54 the pages'
`localStorage` by origin), the operations on it, and its file format:
a versioned, length-prefixed binary encoding with a CRC-32C checksum. Round trip, totality and
well-formedness of decode, the operations and the exact file length are proved; so is what the
checksum gives: one byte changed in a valid file never decodes.

`//profile` depends on `//jar` (it uses `jar::Cookie` as is, and `jar::same`, `jar::copy_cookie`),
`//store` (`crc32c`, `le_bytes`/`of_le`, and the record encodings for the save plan) and `//wire`.

## API (`src/lib.rt`)

```
pub struct Visit { pub url: Vec<u8>, pub title: Vec<u8>, pub time: u64 }
pub struct Bookmark { pub url: Vec<u8>, pub title: Vec<u8> }
pub struct Profile { pub cookies: Vec<jar::Cookie>, pub history: Vec<Visit>, pub bookmarks: Vec<Bookmark>,
                    pub storage: Vec<Area> }                       // wave 54
pub struct Item { pub key: Vec<u8>, pub value: Vec<u8> }           // wave 54
pub struct Area { pub origin: Vec<u8>, pub items: Vec<Item> }      // wave 54
pub enum Error { Short, Magic, Version, Checksum, Malformed, Invalid }

pub fn encode(p: &Profile) -> Vec<u8>
pub fn decode(b: &[u8]) -> Result<Profile, Error>

impl Profile {
    pub fn new() -> Profile
    pub fn record_visit(&mut self, url: &[u8], title: &[u8], time: u64)
    pub fn complete(&self, prefix: &[u8], k: usize) -> Vec<Vec<u8>>
    pub fn add_bookmark(&mut self, url: &[u8], title: &[u8]) -> bool
    pub fn remove_bookmark(&mut self, url: &[u8])
    pub fn move_bookmark(&mut self, from: usize, to: usize)
    pub fn set_cookies(&mut self, cs: &[jar::Cookie])
    pub fn area(&self, o: &[u8]) -> Vec<Item>                      // wave 54
    pub fn set_area(&mut self, o: &[u8], its: &[Item]) -> bool     // wave 54
}
pub fn items_in(s: &[Area], o: &[u8]) -> Vec<Item>                 // wave 54
pub fn copy_items(s: &[Item]) -> Vec<Item>
pub fn copy_areas(s: &[Area]) -> Vec<Area>

pub enum DiskOp { Write(u64, Vec<u8>), Sync }
pub fn save_plan(end: u64, file: &[u8], dir: &[u8]) -> Vec<DiskOp>
```

* **Well-formed** (`specs.wf`, `specs/Format.antt`): at most 1000 cookies, 1000 visits, 1000
  bookmarks; every string shorter than 2^32 bytes, every time and expiry below 2^64; history
  newest first (`time` never rises along the list); no two bookmarks with the same url.
* `record_visit` puts the visit first and drops the oldest past 1000. Its time is
  `max(time, newest time)`, so a clock that steps back cannot break the order. A url or title of
  2^32 bytes or more is refused (no change).
* `complete(prefix, k)`: the urls of the history that start with `prefix`, newest first, at most
  `k`. No dedupe: a page visited twice appears twice.
* `add_bookmark` appends at the end and returns `true`; it returns `false` and changes nothing
  if the url is already bookmarked, there are already 1000, or a string is too long. It does
  not update the title of an existing bookmark.
* `remove_bookmark(url)` removes the bookmark with that url, if any. `move_bookmark(from, to)`
  takes the bookmark at `from` out and inserts it at `to` (in the list without it); nothing
  happens unless both are below the number of bookmarks.
* `set_cookies(cs)` replaces the cookies by copies of `cs`, without those with a string too
  long, keeping the last 1000. It does not look at expiry (the jar does that); a later wave
  passes `session.jar.cookies`.
* `save_plan(end, file, dir)`: see "The save plan".
* (Wave 54) **Storage**: `storage` holds, per origin (an opaque key: nav's
  `persist::origin_of`), the pairs of that origin's `localStorage`, in the order first set.
  Bounds (`specs/Format.antt`): at most `max_areas` = 16 origins, `max_items` = 64 pairs an
  origin, a key at most `max_key` = 256 bytes and a value at most `max_value` = 4096; so at most
  64 × 4352 bytes of pairs an origin and 16 times that in all. `area(o)` is o's pairs (none if
  it has no area). `set_area(o, its)` makes them `its`: the area is replaced in place, removed
  when `its` is empty, or added at the end for a new origin; it returns `false` and changes
  nothing if `its` is past the limits or there would be more than 16 origins
  (`specs.can_store`). Well-formed also requires distinct origins and the limits.

### The file (`specs/Format.antt`)

```
file     = body ++ crc32c(body) (4 bytes LE)
body     = "RPRF" ++ [2] ++ list(cookie) ++ list(visit) ++ list(bookmark) ++ list(area)
         | "RPRF" ++ [1] ++ list(cookie) ++ list(visit) ++ list(bookmark)       (read only)
list(x)  = count (4 LE) ++ x ...            str = length (4 LE) ++ bytes
cookie   = name value domain path (str each) ++ host_only secure http_only (one byte, 0 or 1)
           ++ expiry ([0] for none, or [1] ++ 8 LE)
visit    = url title (str) ++ time (8 LE)    bookmark = url title (str)
area     = origin (str) ++ list(item)       item = key value (str)              (wave 54)
```

Wave 54 made the format version 2, which adds the storage section. A version 1 file (wave 33's
format) still decodes, with no storage (`specs.rd_store`); `encode` always writes version 2, so
a profile saved once is version 2 from then on.

`decode` checks, in order: at least 9 bytes (`Short`), the magic (`Magic`), version 1 or 2
(`Version`), the checksum (`Checksum`), that the body parses exactly, with counts at most 1000
(16 areas, 64 pairs an area) and flag bytes 0/1 (`Malformed`), and that the result is well
formed (`Invalid`; for storage: distinct origins, keys and values within the limits). A file
always encodes to `specs.size p` bytes (`specs/Format.antt`, "Size"): 25 for the empty profile
(21 before wave 54).

## Proved

Each item is an `ensures` clause on the code, closed by the default tactic or by an answer in
`proofs/Clauses.antt` from the lemma named (`lemmas/`). Nothing uses an axiom, `unsafe`, or an
unproved goal.

* **Round trip**: `encode` clause `round_trip`: `wf p → decode (encode p) ≡ Ok p`, from
  `decode-encode` (`lemmas/RoundTrip.antt`). It goes through readers that are proved to read
  back what each `enc_*` writes, anywhere in a list (`rd-cookie`, `rd-list`, `rd-profile`...).
* **decode is total**: `decode` is `#![total]` code with no `requires`: it returns on every
  byte string, and its clause `value` says it computes `specs.decode b`.
* **decode gives well-formed profiles**: `decode` clause `wf`: `decode b ≡ Ok p → wf p`, from
  `decode-wf` (`lemmas/Decoded.antt`); the bounds come from what the readers can produce
  (`rd-cookie-fits`, `rd-list-gives`), order and distinct urls from the final `valid` check.
* **encode/decode equal their specs**: clauses `value` on both.
* **Exact length**: `encode` clause `length`: `length (encode p) ≡ size p`, from `length-encode`
  (`lemmas/Size.antt`). `size` is the sum of the parts, written out in `specs/Format.antt`.
* **Every operation equals its spec and keeps well-formedness**: on each `Profile` method a
  `value` clause (`self.new ≡ specs.record_visit self.old ...`, `specs/Ops.antt`) and a `wf`
  clause (`wf self.old → wf self.new`), from `record-visit-wf`, `add-wf`, `remove-wf`,
  `move-wf`, `set-cookies-wf` (`lemmas/Ops.antt`); `new` has `value` and `wf`; `complete` has
  `value`; `add_bookmark` also `added` (its result is `specs.can_add ...`).
* **What the checksum gives**: `crc-detects` (`lemmas/Crc.antt`): CRC-32C of `a ++ x ∷ c` and
  `a ++ y ∷ c` differ for any bytes `x ≠ y`, any byte lists `a`, `c` (each bit step, byte step
  and fold of the CRC is injective). From it, `corrupt-rejected` (`lemmas/Corrupt.antt`): if `b`
  is a byte list that decodes, and one byte of it (body or checksum) is changed to another
  byte, the result does not decode to anything. That is all: two or more changed bytes, or an
  insertion or deletion, can pass the checksum (CRC-32C guarantees more, such as all bursts up
  to 32 bits, but that is not proved here), and the checksum is no defence against a writer
  who means it, since anyone can recompute it.
* (Wave 54) **Storage**: the round trip, `decode`'s totality and well-formedness and the exact
  length above cover the storage section (restated by addition: `wf` gained `store_shape` and
  `valid` gained `store_valid`; `profile_of`, `rd_profile` and `size` gained the storage list;
  `decode` accepts version 1 or 2). `area` clause `value` (`specs.items_of`), `set_area` clauses
  `value` (`specs.set_area`), `stored` (its result is `specs.can_store ...`) and `wf`, from
  `set-area-wf` with `has-put`, `distinct-put`, `all-put` (`lemmas/Ops.antt`). A version 1 file
  decodes with no storage: `rd-store-gives` covers both versions in `decode-wf`.
* **The save plan equals its spec**: `save_plan` clause `value`: the list is
  `specs.save_plan end file dir` (`specs/Save.antt`).

Mutation checks (wave 54; each built, failed, restored): `set_area` without the 16-origin check
(`set_area_value` fails); `rd_profile` reading a storage section in a version 1 file
(`rd_profile` fails).

These are lemmas, not code clauses: `corrupt-rejected` and `crc-detects` (about the specs, which
the code equals by `value`).

## The save plan (`specs/Save.antt`; stated, not wired)

The system's disk is the store's log (`system/store`), reached through `/disk` (pread64,
pwrite64, fsync). Files of the shell are objects of the store named in a directory object the
log's root points to (`system/image`, "The save on the disk"). Saving the profile is what the
shell's save is: three records appended, each in two synced writes:

1. put the file (`encode p`), 2. put the new directory `dir` (it names the file by its hash),
3. set_root to `sha256 dir`.

For a record `tag ∷ rest` at the log's end `e`: write `rest ++ [0]` at `e + 1`, sync; write
`[tag]` at `e`, sync. `save_plan(end, file, dir)` is this list of 12 operations.

Why it is crash safe, from the store's proved lemmas, not re-proved here for the plan: until a
record's tag is synced the byte at `e` is still 0 and the log still ends at `e` (`parse-zero`),
and a torn record is ignored (`recover-torn`, `prefix-put`, `prefix-root`, store
`lemmas/Boundary.antt`). So after a crash at any point the log recovers to the old root, or to
the old root with the file and directory stored but unnamed, or to the new root; the new root is
never set before the file and directory it names are on the disk. The old profile stays
readable until the switch.

Not established: a theorem about the plan's prefixes (that idea is the argument above, made of
the store's lemmas); building `dir` (the shell's `print`, `system/image`); running the plan;
and the `end` offset and the bound `end + |file| + |dir| + 256 < 2^64` are the caller's.

## How a later wave wires nav to this

* Keep a `Profile` beside `nav::Session`. After each page is shown from a response (where nav
  sets `title`/`title_page`), call `record_visit(page, title, now)`.
* Before a save, `set_cookies(&session.jar.cookies)`; on start, after `decode`, put
  `profile.cookies` (with `jar::copy_cookie`) into `session.jar.cookies`, dropping expired ones
  with the jar's `expired`.
* The address bar's completion is `complete(typed, k)`; bookmarks keys call `add_bookmark`,
  `remove_bookmark`, `move_bookmark`.
* Load: read the profile's file from the store, `decode` it; on `Err`, start from
  `Profile::new()` (and keep the bad file). Save: `encode`, then the writes of `save_plan`
  with the directory built by the shell.

## Only tested (`src/tests.rt`, `gen/model.py`, `demo/`)

* `tools/rbuild test //profile:all`: 10 tests: empty and sample round trips (the sample with
  an area), every byte of a sample file XORed with 0x5a is rejected, each error code, history
  bounding/clamping and completion, bookmarks add/refuse/move/remove, cookies keep the last
  1000, the shape of a save plan; (wave 54) storage areas replaced, added, removed, refused past
  each limit and at 17 origins, and a version 1 file decoding to the same profile.
* `//profile/demo:demo` writes the sample profile's file (after checking it decodes and
  re-encodes to the same bytes); `demo dump` decodes standard input and prints its items.
* `gen/model.py DEMO`: a Python model written from the specs. Its sample file equals the
  demo's byte for byte, and for 300 random profiles and 5 corruptions of each (a byte changed,
  a byte dropped, the tail cut, random bytes, a body byte changed with the checksum
  recomputed; wave 54: random storage areas, and the same file as version 1 when it has no
  storage) the demo's verdict equals the model's: 1889 files, 0 disagreements.

## Not established

* Anything about two or more changed bytes (see above).
* Uniqueness of the encoding beyond round trip, i.e. `encode (decode b) ≡ b` for every file
  that decodes: it holds by construction, and the demo checks it on what it reads, but it is not
  proved.
* Deduplication: history keeps repeated visits, completion repeats urls.
* Expiry handling, cookie identity (name/domain/path) and ordering are the jar's, not checked
  here.
* The save plan is stated, not run, and its crash safety rests on the store's lemmas as argued
  above.
