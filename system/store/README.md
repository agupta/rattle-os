# store: a content-addressed object store

Objects are byte strings named by their SHA-256. The persistent form is an append-only log, which
`encode` writes and `recover` reads back. File I/O is not part of this crate yet.

```rattle
pub fn sha256(message: &[u8]) -> [u8; 32]
pub fn crc32c(bytes: &[u8]) -> u32
pub enum Record { Put(Vec<u8>), Root([u8; 32]) }
pub struct Store { /* entries: Vec<([u8; 32], Vec<u8>)>, root: Option<[u8; 32]> */ }
impl Store {
    pub fn new() -> Store;
    pub fn put(&mut self, data: &[u8]) -> [u8; 32];
    pub fn get(&self, hash: &[u8; 32]) -> Option<&[u8]>;
    pub fn set_root(&mut self, hash: [u8; 32]);
    pub fn root(&self) -> Option<[u8; 32]>;
    pub fn encode(&self) -> Vec<u8>;
    pub fn recover(log: &[u8]) -> Store;
    pub fn recover_end(log: &[u8]) -> (Store, usize);   // also where parsing stopped
    pub fn len(&self) -> usize;                         // the number of objects
    pub fn object(&self, i: usize) -> Option<&[u8]>;   // the i-th object, in log order
}
pub fn put_record(object: &[u8]) -> Vec<u8>;            // one record, as encode writes it
pub fn root_record(hash: &[u8; 32]) -> Vec<u8>;
pub fn parse_record(b: &[u8]) -> Option<(Record, usize)>; // the record at the start of b (wave 12)
pub fn record_want(header: &[u8], rem: usize) -> usize;     // min (want header) rem, header ≤ 9 bytes (wave 12)
pub struct Index { /* entries: Vec<([u8; 32], usize, usize)>, root */ }  // wave 12
impl Index {
    pub fn new() -> Index;
    pub fn find(&self, hash: &[u8; 32]) -> Option<(usize, usize)>;  // where the object's bytes are
    pub fn add(&mut self, hash: [u8; 32], at: usize, len: usize);   // a put's entry
    pub fn set_root(&mut self, hash: [u8; 32]);
    pub fn root(&self) -> Option<[u8; 32]>;
    pub fn len(&self) -> usize;
}
```

## The index (wave 12)

`Index` is what a reader that keeps objects on the disk holds (`system/image`'s standalone shell):
for each object its hash and where its bytes are, `(hash, at, len)`, in the order of the puts, and
the root. Its model is `specs.Idx` (`specs/Index.antt`); `find` is `specs.find` (the first entry
with the hash), `add` is `specs.index_add` (an entry unless the hash has one, as `put` keeps the
first object of a hash), `set_root` is `specs.index_root`. `parse_record` is `specs.parse`.

`view d x` is the store an index stands for on a disk whose bytes are `d`: each entry with the `len`
bytes at `at` of `d`. `lemmas/Index.antt`: `lookup-view` (a look-up in `view d x` reads where `find`
points), `view-add` (if the bytes at `at` are the object and the hash is its SHA-256, `view` of the
index after `add` is `put` of the object), `view-root`, `view-agree` (two disks that agree below
`e` give the same `view` of an index whose entries end by `e`, `InLog`), and `in-log-*` (`InLog` is
kept by `add` of an entry that ends by `e`, and by a larger `e`). `record_want` is `min (specs.want
header) rem`, how many bytes the record whose first (up to 9) bytes are `header` takes; `parse-found`
gives the shape of a parsed record and `parse-want` that its length is `want` of its first 9 bytes,
so a reader can read a record's header, then exactly the record. Tests in `src/tests.rt`.

`recover_end` also ensures `Prefix (take end log) store` (`specs/Boundary.antt`: the bytes before
`end` are complete records that replay to `store`, whatever follows them) and that nothing parses
at `end`. `lemmas/Boundary.antt` proves what a writer of the log needs: `prefix-put` and
`prefix-root` (appending a record to a `Prefix` gives the next state's `Prefix`), `recover-prefix`
(a `Prefix` followed by bytes that don't parse recovers its state), `recover-torn`, and
`parse-zero` (bytes starting with 0 don't parse, so zeros after a log end it).

`tools/rbuild build //store` proves all of it, with no axioms; `tools/rbuild test //store:all` runs
the test vectors and round trips in `src/tests.rt`.

## The log format

```
put       0x01, len: 8 bytes little-endian, data (len bytes), crc: 4 bytes little-endian
set_root  0x02, hash (32 bytes),                              crc: 4 bytes little-endian
```

The CRC-32C covers the record's body, that is every byte before it. The log of a store is a `put`
for each object in the order they were added, then a `set_root` if there is a root. `recover`
replays records until the first one that is incomplete, fails its checksum or has an unknown tag,
and ignores the rest.

## What is proved

- **`object`** (added for the browser, which scans the store for trust anchors): `some`: if
  entry `i` exists, the result is its data; `none`: past the end, `None`. Proof in
  `proofs/Object.antt`.


Every function is `#[total]`: it terminates and doesn't panic (it can still run out of memory).
The contracts are in `src/`; the definitions they use are in `specs/`.

- **SHA-256** (`sha256`): `result ≡ specs.sha256 message.now`, where `specs/Sha256.antt` is written
  from FIPS 180-4: padding (5.1.1), the message schedule (6.2.2 step 1), the round with Ch, Maj,
  Σ0, Σ1, σ0, σ1 and ROTR defined as in 4.1.2 and 3.2, the constants (4.2.2, 5.3.3), and the digest.
  Each code function proves one spec definition.
- **CRC-32C** (`crc32c`): `result ≡ specs.crc32c bytes.now`, the bitwise definition in
  `specs/Crc32c.antt` (reflected polynomial 0x82F63B78, initial and final xor 0xFFFFFFFF).
- **Model** (`specs/Log.antt`): a store is `State = Entries × Option hash`, where `Entries` is the
  list of `(hash, object)` pairs in the order they were added. `new` gives `empty`; `put` gives
  `specs.put`, which adds `sha256 data ↦ data` unless that hash is already stored, and returns
  `sha256 data`; `get` is `specs.lookup` (its `hashed` clause: what it finds has the asked hash as
  its SHA-256); `set_root` and `root` set and read the root. The type's invariant `specs.Good` says
  that every key is the SHA-256 of its object, no key is stored twice, every object's length fits
  the 64-bit length field, and the root is 32 bytes.
- **Encoding**: `encode` gives `specs.encode self.now`, and `recover` gives `specs.recover log.now`
  (`replay` from the empty store).
- **Round trip**: `encode`'s clause `round_trip` is `specs.recover result ≡ self.now`. The theorem
  on the model is `round-trip : (s : State) → Good s → recover (encode s) ≡ s` in
  `lemmas/Replay.antt`.
- **Crash consistency**: `encode`'s clause `torn` is
  `(t : List ℕ) → specs.Torn t → specs.recover (result ++ t) ≡ self.now`, and the lemma is
  `crash-consistency : (s : State) (t : List ℕ) → Good s → Torn t → recover (encode s ++ t) ≡ s`.
  `Torn t` says that `t` is a strict prefix (possibly empty) of the bytes of one record of either
  kind. So a write torn at any byte loses only the record in flight, and the root is the last one
  whose record was complete.

### Why crash consistency needs nothing of the checksum

The lemma assumes nothing about CRC-32C, and no part of the log's theory opens the definitions of
`sha256` or `crc32c`: the proofs in `lemmas/` hold for any functions in their place. A strict
prefix of a `put` record either has fewer than 13 bytes, which no record has, or holds the whole
length field, which then asks for more bytes than the prefix has (`parse-torn-put` in
`lemmas/Records.antt`). A strict prefix of a `set_root` record is shorter than 37 bytes. So the
length prefix alone rules out a torn record parsing as a complete one, and a colliding checksum
can't make it. The checksum only stops replay at a corrupted record, as STAGE2 asks.

## What is assumed

- The trusted base of any Rattle verdict: the compiler, AnTT, the x86-64 model and the library's
  contracts (`rattle/docs/THREAT_MODEL.md`).
- That `specs/Sha256.antt` and `specs/Crc32c.antt` say what FIPS 180-4 and RFC 3720 say. They are
  short and follow the documents' structure, and the tests check the standard vectors (FIPS 180-4's
  "abc", 448-bit and 896-bit messages, a million "a", the empty message; CRC-32C's "123456789" and
  RFC 3720 B.4's 32 zeros and 32 0xFF bytes) against the code, and so against the spec it is
  proved equal to.

## What is not proved

- Anything about collisions. Two objects with the same SHA-256 can't both be stored: `put` keeps
  the first, and the model says so. Nothing claims that collisions are hard to find.
- Corruption other than at the tail: a corrupted record stops replay, and the records after it are
  ignored even if they are intact.
- SHA-256 of a message of 2^61 bytes or more: FIPS 180-4 doesn't define it, and the spec then
  takes the bit length modulo 2^64, as the code does.
- File I/O, performance, and running out of memory. The index is a list with linear search.
