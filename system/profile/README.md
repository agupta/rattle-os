# profile: what a browser remembers, as bytes (wave 33)

A browser profile (cookies, visit history, bookmarks), the operations on it, and its file format:
a versioned, length-prefixed binary encoding with a CRC-32C checksum. Round trip, totality and
well-formedness of decode, the operations and the exact file length are proved; so is what the
checksum gives: one byte changed in a valid file never decodes.

`//profile` depends on `//jar` (it uses `jar::Cookie` as is, and `jar::same`, `jar::copy_cookie`),
`//store` (`crc32c`, `le_bytes`/`of_le`, and the record encodings for the save plan) and `//wire`.

## API (`src/lib.rt`)

```
pub struct Visit { pub url: Vec<u8>, pub title: Vec<u8>, pub time: u64 }
pub struct Bookmark { pub url: Vec<u8>, pub title: Vec<u8> }
pub struct Profile { pub cookies: Vec<jar::Cookie>, pub history: Vec<Visit>, pub bookmarks: Vec<Bookmark> }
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
}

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

### The file (`specs/Format.antt`)

```
file     = body ++ crc32c(body) (4 bytes LE)
body     = "RPRF" ++ [1] ++ list(cookie) ++ list(visit) ++ list(bookmark)
list(x)  = count (4 LE) ++ x ...            str = length (4 LE) ++ bytes
cookie   = name value domain path (str each) ++ host_only secure http_only (one byte, 0 or 1)
           ++ expiry ([0] for none, or [1] ++ 8 LE)
visit    = url title (str) ++ time (8 LE)    bookmark = url title (str)
```

`decode` checks, in order: at least 9 bytes (`Short`), the magic (`Magic`), version 1
(`Version`), the checksum (`Checksum`), that the body parses exactly, with counts at most 1000
and flag bytes 0/1 (`Malformed`), and that the result is well formed (`Invalid`). A file always
encodes to `specs.size p` bytes (`specs/Format.antt`, "Size"): 21 for the empty profile.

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
* **The save plan equals its spec**: `save_plan` clause `value`: the list is
  `specs.save_plan end file dir` (`specs/Save.antt`).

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

* `tools/rbuild test //profile:all`: 8 tests: empty and sample round trips, every byte of a
  sample file XORed with 0x5a is rejected, each error code, history bounding/clamping and
  completion, bookmarks add/refuse/move/remove, cookies keep the last 1000, the shape of a save
  plan.
* `//profile/demo:demo` writes the sample profile's file (after checking it decodes and
  re-encodes to the same bytes); `demo dump` decodes standard input and prints its items.
* `gen/model.py DEMO`: a Python model written from the specs. Its sample file equals the
  demo's byte for byte, and for 300 random profiles and 5 corruptions of each (a byte changed,
  a byte dropped, the tail cut, random bytes, a body byte changed with the checksum
  recomputed) the demo's verdict equals the model's: 1800 files, 0 disagreements.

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
