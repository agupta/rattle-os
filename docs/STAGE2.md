# Stage 2 interfaces

Four library crates under `system/`. Signatures are the required public surface; names of spec
functions are suggestions. Each agent turns the prose contract into AnTT in `specs/`, and may add
functions but not remove or weaken these. Lock levels: `store` 40, `chan` 30, `sched` 20, `cap` 10
(take higher levels first).

## cap: capability table

A tree of capabilities, as in seL4's derivation tree. Model: a finite map from `CapId` to
`(object: ℕ, rights: ℕ (a bit set), parent: Option CapId)`.

```rattle
pub struct Rights(u32);                 // Copy; bit set
pub struct Cap { /* private; linear, not Copy, not Drop */ }
pub struct Table { /* private */ }

impl Table {
    pub fn new() -> Table;                                   // empty model
    pub fn mint(&mut self, object: u64, rights: Rights) -> Cap;          // root; crate-visible to `system` only
    pub fn derive(&mut self, from: &Cap, rights: Rights) -> Option<Cap>; // child of `from`
    pub fn check(&self, cap: &Cap, need: Rights) -> Option<u64>;         // the object, if live and allowed
    pub fn revoke(&mut self, cap: &Cap);                     // removes every descendant, keeps `cap`
    pub fn delete(&mut self, cap: Cap);                      // removes `cap` and every descendant
}
```

Contracts, all `#[total]`:
- **Attenuation**: `derive` returns `Some` exactly when `from` is live and `rights ⊆ rights(from)`; the
  child has `from`'s object and the given rights. Lemma: every live capability's rights are a subset
  of its root's.
- **Check**: `Some object` exactly when the capability is live and `need ⊆ rights`.
- **Revocation**: after `revoke c`, no descendant of `c` is live and everything else is unchanged.
  After `delete c`, `c` isn't live either.
- **Invariant**: the parent relation is a forest (no cycles, every parent live).
- **Unforgeable**: `Cap` has no public constructor and is neither `Copy` nor `Clone`. State in the
  README that this is by construction, not by theorem.

## chan: typed channels

A bounded queue that moves ownership of `T` (which may be linear).

```rattle
pub struct Queue<T> { /* ring buffer */ }          // the sequential core
impl<T> Queue<T> {
    pub fn new(capacity: usize) -> Queue<T>  requires capacity > 0;
    pub fn push(&mut self, value: T) -> Result<(), T>;     // Err(value) when full
    pub fn pop(&mut self) -> Option<T>;
    pub fn len(&self) -> usize;
}
pub fn channel<T>(capacity: usize) -> (Sender<T>, Receiver<T>);
impl<T> Sender<T>   { pub fn send(&self, value: T) -> Result<(), T>; }   // blocks while full; Err if receiver gone
impl<T> Receiver<T> { pub fn recv(&self) -> Option<T>; }                 // blocks while empty; None if all senders gone
```

Contracts:
- **Queue** (`#[total]`, model `List T`): `push` appends when `length < capacity` and otherwise
  returns the same value and leaves the model unchanged; `pop` returns and removes the head. So
  nothing is lost, duplicated or reordered. A queue that still holds values can't be dropped unless
  `T: Drop`.
- **Channel**: memory safe, `never_panics`, and deadlock-free by lock level. Then prove as much of
  "the receiver sees exactly the sent values, in order per sender" as Rattle's logic for locks
  allows (start from `rattle/tests/programs/counter` and `forks`). Report precisely what was and
  wasn't proved.

## sched: task executor

Runs `async` tasks on worker threads.

```rattle
pub struct RunQueue { /* sequential core: round-robin over task ids */ }
impl RunQueue {
    pub fn new() -> RunQueue;
    pub fn add(&mut self, task: u32);
    pub fn next(&mut self) -> Option<u32>;      // the task to poll now; it goes to the back
    pub fn remove(&mut self, task: u32);        // finished
}
pub struct Executor { /* private */ }
impl Executor {
    pub fn new(workers: usize) -> Executor;
    pub fn spawn<F: Future<Output = ()> + Send + Drop>(&self, task: F);
    pub fn run(self);                           // returns when every task has finished
}
```

Contracts:
- **RunQueue** (`#[total]`, model `List ℕ`, no duplicates): `next` returns the head and rotates it to
  the back. Lemma (bounded waiting): a task at position `k` is returned by the `k+1`-th `next`,
  provided nothing before it is removed; so with `n` tasks none waits more than `n` calls.
- **Executor**: memory safe, `never_panics`, deadlock-free by lock level. A task that returns
  `Pending` is polled again only after its waker runs. Report what can be said about `run`
  terminating.

## store: content-addressed object store

Objects are byte strings named by their SHA-256. The persistent form is an append-only log.

```rattle
pub fn sha256(data: &[u8]) -> [u8; 32];
pub struct Store { /* index: hash -> bytes, and the current root */ }
impl Store {
    pub fn new() -> Store;
    pub fn put(&mut self, data: &[u8]) -> [u8; 32];
    pub fn get(&self, hash: &[u8; 32]) -> Option<&[u8]>;
    pub fn set_root(&mut self, hash: [u8; 32]);
    pub fn root(&self) -> Option<[u8; 32]>;
    pub fn encode(&self) -> Vec<u8>;                 // the whole log
    pub fn recover(log: &[u8]) -> Store;             // never fails; ignores a damaged tail
}
```

Log records: `put` is `0x01, len: u64 LE, data, crc32c`; `set_root` is `0x02, hash, crc32c`.

Contracts, all `#[total]`:
- **sha256** equals a spec written directly from FIPS 180-4 over `List ℕ`; test vectors as `#[test]`s.
- **Model**: a `Store` is `(objects: map from hash to bytes, root: Option hash)`. `put` adds
  `sha256 data ↦ data` and returns that hash; `get` is lookup; every stored key is the hash of its value.
- **Round trip**: `recover (encode s) ≡ s`.
- **Crash consistency**: for a log `encode s ++ r` where `r` is a strict prefix of one record,
  `recover` gives `s`. So a write torn at any byte loses only the record in flight, and the root is
  always the last one whose record was complete. State and prove this as a lemma in `lemmas/`.
- **Corruption** is out of scope beyond the checksum stopping replay at the first bad record.
- File I/O is a thin wrapper added after these are proved (copy `rattle/tests/programs/save`).
