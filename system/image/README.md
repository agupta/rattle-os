# image: the first system image

`image` is the program the nucleus boots as process 1. It reads the disk, recovers the object store
(`//store`) from the log on it, prints a banner, and runs the shell (`//shell`) on the console.
Every command that changes the store reaches the disk, and the disk has synced it, before the
command's output is printed. `halt` syncs the disk and exits with status 0.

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

`tools/rbuild build //image` checks all of it, with no axioms. `make test` boots it five times on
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

The specs are in `specs/Disk.antt`; `proofs/Disk.antt` proves the lemmas and `proofs/Journal.antt`
answers the goals of `src/journal.rt` with them.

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
  `appended ≡ tag ∷ rest` and `e + 1 + length body ≤ size`, so a write starts at the log's end and
  never at an earlier record. Its `crash` clause: for any disk `d'` that agrees with an `OnDisk d s e`
  disk on its first `e + 1` bytes, `OnDisk d' s e`. That is every state step 1 can leave, however
  it tears.
- `Journal::commit` requires the step `plan` made, and ensures the new store is `next_state s c`,
  the new end is `e + written step`, the output is the shell's response, and
  `OnDisk d s e → OnDisk (after_step d step) s' e'`: the disk after both writes describes the new
  store and end. `main` calls `commit` only after both writes have synced, and prints its output
  after that.
- `authority::console_in`, `console_out`, `disk_in` and `disk_out` are the only ways to make the
  tokens that the device calls take, and each ensures `given result ≡ permits table cap RIGHT
  OBJECT`, the cap table's own check that `cap` is live, refers to that object, and has that right.
- `push_crlf` ensures its output is `crlf bytes` (each LF becomes CR LF).

## What is only tested

- That `main` does the I/O in this order (write, sync, write, sync, commit, print), that it passes
  `plan`'s step to `commit`, and that the bytes it gives the disk are the ones written. `main`'s I/O
  loop is `#[unconfined]`: the contracts above are about lists, and nothing links them to the
  bytes the device holds. `make test` checks the disk from the host after each boot
  (`tests/imagelog.py`): the log parses to the expected objects and root, and a 0 follows it.
- The torn case on the nucleus: the test zeroes the second half of the last record, boots, sees the
  store before it, then a new `put` persists over the torn bytes.
- Read-only: the disk capability is minted with only the read right, so `disk_out` refuses it; the
  test checks the disk image is byte-for-byte unchanged.
- The console reader thread, which sends what it reads through `chan`'s ordered channel; the
  channel's contracts are checked, but the thread's loop is unconfined.

## What is not established

- That one-byte writes are atomic and that a synced write survives a crash. The proofs assume the
  disk is a list of bytes where a write that hasn't synced may have landed in any part; a device
  that changes bytes it wasn't asked to write, or reorders across a sync, breaks this.
- Nothing ties the store in memory to the disk after a failed step 2; the image exits instead.
- Concurrent writers: one image owns the disk.
- Objects are at most what fits: the record (13 bytes plus the object) and the following 0 must fit
  between the log's end and the disk's end, and a line must be typed in one go on the console. No
  limit beyond that is enforced.
- The read loop reads the whole disk into memory at boot (64 KiB at a time).
