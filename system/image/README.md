# image: the first system image

`image` is the program the nucleus boots as process 1. It reads the disk, recovers the object store
(`//store`) from the log on it, prints a banner, and runs the shell (`//shell`) on the console.
Every command that changes the store reaches the disk, and the disk has synced it, before the
command's output is printed; for each command the order of the system calls is proved. `halt` syncs the disk and exits with status 0.

```
rattle image: 2 objects, root b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9
get b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9
hello world
put third
b1e99324505bd32da0e1f85dcf5e19a09db0481e8a15f62c41eb320304a8e927
halt
bye
```

The disk is `/disk` on the nucleus. On Linux it is the first argument, so `image disk.img` runs the
same program against a file (the file's length is the disk's size; it is never grown). The disk is
read-only if an argument is `--read-only` or the program's name, less `.elf`, ends in `-ro`. Then
`put` and `set-root` print `error: the disk is read-only here` and nothing changes.

`tools/rbuild build //image` checks all of it, with no axioms and no `#[unconfined]`. `make test` boots it five times on
one disk image (`tests/image.sh`).

## The disk

The disk holds the store's log (`system/store/README.md`), then zeros. The image keeps one more
fact: the byte just after the log is 0, or the log reaches the end of the disk. The log's end `e`
is where `Store::recover_end` stops parsing, so it is found again at every boot and never stored.

A command that changes the store appends one record, `tag ∷ rest`, in two synced writes:

1. `rest ++ [0]` at `e + 1`, then sync. The byte at `e` is still 0, so whatever part of this write
   reached the disk, the log still ends at `e` and recovers the old store.
2. `[tag]` at `e`, then sync. This one-byte write is the commit; the new end is `e + length record`,
   and the 0 written in step 1 is the byte after it.

`put` of an object already stored appends nothing (the store ignores it anyway), and nothing else
changes the store. At boot, if the byte at `e` isn't 0 (a torn record that left its tag), the image
writes a 0 there before anything else (and exits with status 3 if it can't).

If a record doesn't fit (`e + 1 + length rest + 1` past the disk), the command prints
`error: the disk is full; nothing changed`, and the store in memory and on disk are as before. If
step 1's write or sync fails, the command prints `error: the disk write failed; nothing changed`,
and the same holds (the crash clause below covers whatever step 1 left). If step 2 fails, the
image prints `fatal: the disk write failed` and exits with status 3, since it can't know whether
the record is on the disk; the next boot recovers one or the other state.

## What is proved

The specs are in `specs/Disk.antt` and `specs/Io.antt`. `proofs/Disk.antt` proves the disk lemmas,
`proofs/Journal.antt` answers the goals of `src/journal.rt`, `proofs/Io.antt` and `proofs/Run.antt`
answer the I/O goals of `src/authority.rt` and `src/main.rt`, `proofs/Model.antt` proves what each
kind of call does to the modelled disk, and `proofs/Commands.antt` proves the theorems below about
whole commands.

### The store on the disk

- `appended s c` is the bytes a command appends: `put_record text` if the object is new, `root_record
  hash` for `set-root`, otherwise nothing. `journal::appended` computes exactly that.
- `appended-prefix : Prefix p s → Fits c → Prefix (p ++ appended s c) (next_state s c)`, where
  `Prefix p s` (added to `//store`) says that `p` is complete records that replay to `s`, whatever
  follows. With `recover-appended`, for any `t` that doesn't parse (zeros included, `parse-zero`),
  `recover ((p ++ appended s c) ++ t) ≡ next_state s c`.
- `recover-torn-append : Prefix p s → Torn t → recover (p ++ t) ≡ s`: a torn record after complete
  records recovers the state before it (with the store's torn-write lemma).
- `OnDisk d s e` says that `take e d` is complete records replaying to `s`, `e ≤ length d`, and the
  byte at `e` is 0 (or past the end). `on_disk-recovers : OnDisk d s e → recover d ≡ s`.
- `Journal::boot(disk)` returns the store `recover disk`, its end `e`, and whether to write the 0;
  its contract is `OnDisk (repaired disk e repair) store e`.
- `Journal::plan` returns `Nothing`, `Full`, or `Write(e, tag, rest ++ [0])` with
  `appended ≡ tag ∷ rest` and `e + 1 + length body ≤ size`. Its `crash` clause: for any disk `d'`
  that agrees with an `OnDisk d s e` disk on its first `e + 1` bytes, `OnDisk d' s e`. That is every
  state step 1 can leave, however it tears.
- `Journal::commit` requires the step `plan` made, and ensures the new store is `next_state s c`,
  the new end is `e + written step`, the output is the shell's response, and
  `OnDisk d s e → OnDisk (after_step d step) s' e'`.
- `authority::console_in`, `console_out`, `disk_in` and `disk_out` are the only ways to make the
  tokens that the device calls take, and each ensures `given result ≡ permits table cap RIGHT
  OBJECT`, the cap table's own check that `cap` is live, refers to that object, and has that right.
- `push_crlf` ensures its output is `crlf bytes` (each LF becomes CR LF).

### The system calls

No function in `src/` is `#[unconfined]`. Every one that makes system calls has an `always io`
clause, so Rattle checks the claims below against the calls the compiled code makes, in order. The
disk is reached only through raw `pwrite64` / `fsync` / `pread64` on its descriptor (`authority.rt`),
and the console through `write` on descriptor 1.

- `authority::write_disk(right, disk, bytes, at)`: its calls so far are always `pwrite64` calls on
  `disk`, each for the bytes not yet written at the offset just past those written (`Pwriting`, built
  on `PwritesOn`). If it answers `true`, all of `bytes` were written at `at` (`Pwrote`). Short writes
  are continued, `EINTR` (-4) is retried, and any other error, a 0, or an impossible count gives up.
- `authority::sync_disk`: exactly one `fsync(disk)` (`Syncs`); `true` only if it answered 0.
- `authority::write_console`: only `write(1, …)` calls, each for the rest of the bytes
  (`WritesOn 1`); `true` only if every byte was written. `say` writes `crlf text` the same way.
- `persist(right, disk, e, e + 1, tag, body)` (`Wrote`): if it answers `Done`, its calls were
  `Pwrote body (e + 1)`, an `fsync` that answered 0, `Pwrote [tag] e`, an `fsync` that answered 0,
  in that order and nothing else (`Persisted`); if `BodyFailed`, step 1's write or sync gave up and
  nothing was sent at `e` (`BodyFails`); if `CommitFailed`, step 1 completed and step 2's write or
  sync gave up (`CommitFails`). Its `always io` clause (`Persisting`) also holds after every single call.
- `run_command`'s `ensures io` is `specs.Ran disk w s e size c io.old io.new result s' e'`, with `w`
  the disk capability's write right and `(s, e, size)` / `(s', e')` the journal before and after.
  It lists every call the command makes, in order, in exactly one of these cases:
  - read-only (`changes c`, `w ≡ false`): console writes only, nothing changes;
  - full: console writes only, nothing changes;
  - nothing appended, not `halt`: the response on the console, nothing else; `s' ≡ next_state s c`;
  - `halt`: the response, then one `fsync` if `w` (status 0 only if it answered 0);
  - appended, `appended s c ≡ tag ∷ rest`: `Persisted disk e tag (rest ++ [0])` (the write of
    `rest ++ [0]` at `e + 1`, a sync, the write of `[tag]` at `e`, a sync), and only then the
    response, `crlf (response s c)`, on the console; `s' ≡ next_state s c`,
    `e' ≡ e + length (rest ++ [0])`, and `w ≡ true`;
  - step 1 failed: `BodyFails`, then a message; nothing changes;
  - step 2 failed: `CommitFails`, then a message, and status 3;
  - `e + 1` overflows a `usize` (impossible, as the record fits on the disk, but not proved here):
    no call at all, status 3.
- `repair_disk(table, cap, disk, e)` (`Repairs`): no call (no write right), or a write of `[0]` at
  `e` that gave up, or all of it written at `e` and then one `fsync`, which answered 0 if the
  result is `true`.

Theorems about those calls (`proofs/Commands.antt`), for any `Ran disk w s e size c before after r
s' e'`:

- `ran-read-only : … → w ≡ false → Segment ConsoleWrite before after`: in read-only mode a
  command's calls are all `write(1, …)`.
- `ran-unchanged : … → appended s c ≡ [] → Segment (Quiet disk) before after`: a command that
  appends nothing makes only console writes and `fsync`s, no disk write.
- `ran-above : … → Segment (Above disk e) before after`: every call is a console write, an
  `fsync`, or a `pwrite64` to the disk at offset `e` or later; no write starts below the log's end.
- `ran-disk : … → length d ≡ size → OnDisk d s e → Fits c → (d' : List ℕ) × Moves disk before after
  d d' × (OnDisk d' s' e' ⊎ ((r ≡ Some 3) × OnDisk d' (next_state s c) (e + length (appended s c))))`,
  where `Moves disk before after d d'` says the calls from `before` to `after` take the modelled disk
  (`disk_after`, below) from `d` to `d'`. So after every command the disk holds the journal after it:
  after a successful append `OnDisk d' (next_state s c) e'`; after a step-1 failure, however far
  the write got, `OnDisk d' s e`. The only exception is a failed commit (status 3), after which the
  disk holds either the old store at `e` or the new store after the record, one of the two.
- `repairs-disk` / `repairs-on-disk`: `repair_disk`'s calls write the 0 at `e` or nothing; if it
  answered `true`, the disk is `write d e [0]`, and, with `Prefix (take e d) s` and `e < length d`,
  `OnDisk d' s e` (the store `Journal::boot` recovered).

## The I/O model

Rattle describes a program's I/O as the list of its system calls as they completed: each one's
request (name, arguments, buffers sent), its result, and the buffers received
(`std/specs/System/Io.antt`). A call through `std` (`linux::pwrite64`, `linux::fsync`, `io::write`)
ensures that the list grew by exactly that request with whatever result the nucleus gave. The proofs
assume nothing about the results: a `pwrite64` may write fewer bytes than asked (the nucleus moves
at most a window at a time), answer an error, or answer 0, and every case is in the contracts.

What the disk holds is not part of Rattle's model: std's own counts of bytes "miss calls like
`pwrite64`" (`std/specs/System/Io.antt`, before `bytes_in`). So `specs/Io.antt` adds `disk_step` /
`disk_after`, this crate's assumption about the device:

- a `pwrite64(disk, bytes, at)` that answered `n ≥ 0` replaced the `n` bytes at `at` with the first
  `n` of `bytes`; one that answered an error changed nothing;
- every other call (`write` to the console, `fsync`, reads) changed no byte of the disk;
- nothing else writes the disk.

"Synced" means only that an `fsync(disk)` call that answered 0 appears in the list after the
writes; the model has no notion of what reaches stable storage. The crash argument is the same as
before: `plan`'s `crash` clause covers any disk that agrees on the first `e + 1` bytes, so whatever
part of step 1 reached the device, the log ends at `e`; it relies on the device persisting a write
that `fsync` acknowledged and on the one-byte commit write landing whole or not at all.

## What is only tested

- The order of calls across a whole session: each `run_command` call's calls are proved
  (`Ran`), and `repair_disk`'s, but `run`, `with_names`, `serve` and `handle_line` have only
  `always io { ⊤ }`. So that the repair at boot comes before the banner and the first command, that
  no other code between commands touches the disk, and that `main` opens the disk read-only when the
  root capability can't write it (and skips the repair then) are read off the code and tested, not
  proved. `make test` checks the disk from the host after each boot (`tests/imagelog.py`): the log
  parses to the expected objects and root, and a 0 follows it.
- That the bytes the model says are on the disk are what the device holds (see the model above).
- The torn case on the nucleus: the test zeroes the second half of the last record, boots, sees the
  store before it, then a new `put` persists over the torn bytes.
- Read-only on the nucleus: the disk capability is minted with only the read right, so `disk_out`
  refuses it; the test checks the disk image is byte-for-byte unchanged.
- The console reader thread, which sends what it reads through `chan`'s ordered channel; the
  channel's contracts are checked, and the reader's reads go through a `StdinSession` whose ghost
  allows every call, so they are claimed by nothing.

## What is not established

- The nucleus and the device: that `pwrite64`, `fsync` and `write` do what their results say, that
  one-byte writes are atomic, that a write acknowledged by `fsync` survives a crash, and that the
  device doesn't change bytes it wasn't asked to write or reorder writes across a sync.
- Whole-program liveness: that the shell keeps reading, that a call returns, that `halt` is reached.
  The contracts say what holds when a function returns.
- Nothing ties the store in memory to the disk after a failed step 2; the image exits instead.
- That `e + 1` never overflows (the overflow case of `Ran` exists only because it isn't ruled out).
- Concurrent writers: one image owns the disk.
- Objects are at most what fits: the record (13 bytes plus the object) and the following 0 must fit
  between the log's end and the disk's end, and a line must be typed in one go on the console. No
  limit beyond that is enforced.
- The read loop reads the whole disk into memory at boot (64 KiB at a time).

## Why not more

- Calls through `std::fs::File` belong to another session of the I/O model, and `Own` (the form of
  an `always io` claim) holds only when the last call went through no `File`
  (`std/specs/System/Io.antt`, the comment on `Own`). So the disk is a raw descriptor here.
- A closure can't have `io` clauses, and a function with them can't call an `#[unconfined]` one,
  nor the reverse; so the reader thread uses `StdinSession`, whose `read` has plain clauses.
- A contract at the session level would need `serve`'s loop to carry the journal's `OnDisk`
  through the channel from the reader thread; that is the next step, not done here.
