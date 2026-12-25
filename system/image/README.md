# image: the first system image

`image` is the program the nucleus boots as process 1. It reads the disk, recovers the object store
(`//store`) from the log on it, prints a banner, and runs the shell (`//shell`) on the console.
Every command that changes the store reaches the disk, and the disk has synced it, before the
command's output is printed; for each command the order of the system calls is proved. `halt` syncs the disk and exits with status 0.
Where the nucleus has a display (`/fb` and `/kbd`), the image also shows everything it prints on the
screen and takes input from the keyboard as well as the serial console (below).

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

Besides the shell's commands (`//shell`: `put`, `get`, `root`, `set-root`, `halt`, ...), the loop
runs four commands over the store's named files (wave 11; `src/files.rt`, below):

| Line | Does | Prints |
|---|---|---|
| `ls` | nothing to the store | the root directory's names, each then LF |
| `cat NAME` | nothing to the store | the file's bytes then LF, or `not found` |
| `save NAME TEXT` | `put TEXT`, `put` of the new directory, `set-root` to its hash (`files::save`'s steps) | `saved NAME`, or `error: the save failed` (each failed step has printed its own message first) |
| `rm NAME` | `put` of the directory without `NAME`, `set-root` to its hash | `removed NAME`, `not found` (nothing written), or `error: the change failed` |

`NAME` is a name `names::name_ok` accepts (1 to 255 bytes of UTF-8, no `/`; for `save`, up to the
first space); `TEXT` is the rest of the line after that space. A line that is none of these goes to the shell's parser as before.

`tools/rbuild build //image` checks all of it, with no axioms and no `#[unconfined]`. `make test` boots it nine times on
one disk image (`tests/image.sh`; boots 6 and 7 run `save`, `ls`, `rm`, `cat`, and check the log from the host; boot 4b tears a record's object, wave 15) and once on a disk of the old log format, which it refuses (boot 8), then twice more with keys typed on the display's keyboard and the
screen checked pixel by pixel, and the five boots again with no display (`tests/imagescreen.sh`).

## The screen and the keyboard

At boot, before anything else, the image opens `/fb` (to write, a raw descriptor as for the disk) and,
if that worked, `/kbd` (a `std::fs::File`). If both open, it keeps a `term::Screen` (128 × 48 text
cells, light grey on dark blue) and:

- everything `say` prints on the console (each LF as CR LF), and the line editor's echo, also goes to
  the screen: `Screen::feed`, then each write `Screen::flush` returns as one `pwrite64` to `/fb`. The
  echo is drawn once per piece of input and before each finished line runs, the rest at once. If a
  write to `/fb` fails or is short, the image gives the screen up and carries on with the console;
- a second thread reads scancodes from `/kbd`, turns them into bytes with `term::Keymap` (US layout:
  printable ASCII, Enter as LF, Backspace as 8) and sends them through the same channel as the
  console reader, so the shell sees the two inputs merged in the order they arrived.

If `/fb` doesn't open (`-vga none`, or Linux), nothing of this happens: one `openat` that fails, then
exactly the calls of before. (If `/fb` opens but `/kbd` doesn't, which the nucleus never does, `/fb`
stays open and unused.)

```sh
tools/rbuild build //image && tools/rbuild fetch //image:image build/image.elf
make run INIT=build/image.elf SCREEN=gtk    # type in the window or on this terminal; Ctrl-A X quits
```

`make run` has no time limit when `SCREEN` isn't `none` (headless runs and the tests keep theirs).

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

## The shell in another program: `src/host.rt` and `//imagelib:image`

(Since wave 16 the shell here is on the lazy journal, as `run`'s: see "The desktop's store on the
disk (wave 16)" below, which supersedes what this section says of `Journal`, `store()` and the
contracts.)

`image::host::Shell` (added in wave 7 for `system/desktop`) is this program's shell as a value that a
window system drives: `Shell::boot(path, read_only, shown)` does what `run` does before the loop
(capabilities, opening and reading the disk, `Journal::boot`, the repair write, the banner) with no
display; `shell.line(line, shown)` runs one finished line as `handle_line` does, appending each
message printed in full to `shown` (for the caller's screen); `shell.echo(bytes)` writes a line
editor's echo to the console; `store()`, `end()`, `sync()`, `read_console(sender)`, `close()`.
Their contracts are this crate's: `line`'s clause `io` is `specs.Handled disk None (permits …)` for
the journal before and after, with the disk, the table, the shell's capability and the journal's
writable flag unchanged (`run_command_shown`, `handle_line_shown` and `say_shown` are copies of
`run_command`, `handle_line` and `say` with no display and an `ensures shown` clause; proofs in
`proofs/Host.antt`). `//imagelib:image` builds the same sources, specs and proofs as a library crate
named `image`, with `fn main` left out of its copy of `src/main.rt` (a crate with a `main` sets the
program's allocator, and only one crate may).

`shell.command(cmd, shown)` (added in wave 8 for `system/edit`'s demo) runs a command the caller
built rather than parsed (a `put` of bytes no line could hold). Its clause `io` is `specs.Ran` for
that command, as `line`'s, and also: from any disk `d` with `length d ≡ size` and
`OnDisk d s e`, the calls lead to a disk `d2` (`io.old ++ calls ≡ io.new`, `disk_after disk d calls
≡ d2`) with `OnDisk d2 s' e'`, or, with status 3, `OnDisk d2 (next_state s cmd) (e + length
(appended s cmd))` (`ran-disk`), and `length d2 ≡ length d` (wave 11). Its clause `fits` (wave 11): `specs.Fits cmd`.
Its clause `state`: the store after is the one before or
`next_state s cmd` (`ran-state`, `proofs/Host.antt`).

## Named files: `src/files.rt` (wave 10)

`image::files` is the store's named files, shared by `system/edit`'s demo and `system/desktop`
(moved here from the demo). The store's root is the hash of a directory object (`names::Dir`'s
encoding) that binds each name to the hash of the file's bytes.

| Item | Contract |
|---|---|
| `root_dir(store)`, `current_dir(store)` | `≡ specs.root_dir s` / `specs.current_dir s` (the empty directory if the root names none) |
| `open_file(store, name)` | `≡ specs.open_file s name` |
| `holds(store, hash, object)` | true → `lookup s hash ≡ Some object` |
| `set_dir(shell, dir, shown)` | `set`: true → store `≡ specs.dir_store old dir` (`put` of `print dir`, then `set-root` to its hash) |
| `save(shell, dir, name, text, shown)` | `saved`: true → store `≡ specs.save_store old name text dir` and `dir' ≡ specs.saved_dir dir name text` |
| `ls_text(store)`, `cat_text(store, name)` | `≡ specs.ls_text s` (the names in order, each then LF), `≡ specs.cat_text s name` (the bytes then LF, or `not found`) |
| `ls(shell, shown)`, `cat(shell, name, shown)` | `io`: true → `specs.Said None (ls_text s)` (resp. `cat_text s name`): exactly the calls of one shell message, the store untouched (`&Shell`); false → `Says` |
| `push_dec`, `push_decimal` | `out' ≡ out ++ specs.dec fuel n` / `specs.decimal n` |
| `Shell::say(text, shown)` (in `host.rt`) | `say_shown`'s contract: `Said None text` / `Says text` |

`proofs/Files.antt`: `put-keeps`, `put-finds`, `put-held`, `open-put`, `save-root`, `open-save`
(from the demo), and `save-chain`, the save as one statement about stores: from a store `s`, for a
valid directory and name and no hash collision (`NoClash`, a hypothesis), the stores after the first
and the second `put` keep the root and open every file `s` opened with the same bytes, and the store
after the save has the new directory's hash as root and opens `name` as `text`. The same on the disk
is `save-disk`, next section.

Since wave 11 `set_dir` and `save` also have an `ensures io` clause: `specs.Sets` /
`specs.Saves` (`specs/Save.antt`) for the journal before and after, `stop` the status a command
stopped on, and the journal's writable flag, the disk, the table and the shell's capability
unchanged. (`files::copy` replaces `to_vec` in both, so that the bytes put are named in a clause.)

## The save on the disk (wave 11): `specs/Save.antt`, `proofs/Crash.antt`, `proofs/Save.antt`

`Sets f v w s e size nd before after stop ok s' e'` is the calls of making directory `nd` the root:
the `put` of `print nd` stopped (its `Ran`, `stop ≡ r`, `ok ≡ false`); or it went on (`Ran … None`),
the bytes are held under their hash, and the `set-root` to `sha256 (print nd)` ran (`Ran`, `stop ≡
r`; `ok ≡ true` only if it returned `None` and the root is that hash). `Saves … name text d …` is the
`put text` that stopped, or went on, and then: the name was refused (nothing more, `ok ≡ false`), or
`Sets` for `saved_dir d name text`. Each command's `Ran` is on the journal the previous one left.

`Every f P d calls`: `P` holds of the modelled disk `d` and after each of the calls (`disk_step`).
`Carries f P d before after d'`: `before ++ calls ≡ after`, `disk_after f d calls ≡ d'`, and
`Every f P d calls`.

- `ran-every` (`proofs/Crash.antt`): a `Ran` from a disk `d` of the journal's size with `OnDisk d s
  e` and `Fits c` carries `BeforeOrAfter (length d) s e c` (every disk on the way, the intermediate
  ones inside `persist`'s two writes included, has the same length and holds `OnDisk … s e` or
  `OnDisk … (next_state s c) (e + length (appended s c))`) to a `d'` with `OnDisk d' s' e'`, or status
  3 with the other journal. `ran-disk` is now derived from it and states also `length d' ≡ length d`
  (an addition; the old proof in `proofs/Commands.antt` was replaced by this one).
- `sets-disk` / `saves-disk` (`proofs/Save.antt`): a `Sets` / `Saves` from such a disk carries
  `DirBoot s nd (length dk)` / `SaveBoot s name text d (length dk)` to a `dk'` with `OnDisk dk' s' e'`
  or `stop ≡ Some 3`, and `ok ≡ true → s' ≡ dir_store s nd` / `save_store s name text d`. `SaveBoot`
  says the disk has the length and `OnDisk` one of the four stores `SaveStage`: `s`, `put s text`,
  `put (put s text) (print nd')`, `save_store s name text d`.
- `save-disk`, the save as one theorem: the same, plus `length dk' ≡ length dk`, and `ok ≡ true →
  s' ≡ save_store … × OnDisk dk' (save_store …) e'` (with `saves-ok-stop`: a save that answered true
  stopped nothing).
- `save-boots`: at any `SaveBoot` disk `x` (so at every disk the save passes through) there are
  `s'`, `e'` with `recover x ≡ s'`; every `x'` that agrees with `x` on its first `e' + 1` bytes (a
  later write torn anywhere) recovers `s'` too; every object of `s` is in `s'` (`Kept`); and either
  the root is the old one and every file `s` opened opens in `s'` with the same bytes, or (the last
  stage) for a valid directory and name, a 32-byte hash and no clash, `open_file s' name ≡ Some
  text`. `dir-boots` is the same for `DirBoot` (`rm`, `set_dir`).

So a crash at any point of a save leaves a disk whose boot gives the old root, with every old file
opening as before, or the new root with the new file. The device assumptions are those of the I/O
model below.

## Commands over names in the loop (wave 11): `src/main.rt`, `proofs/Named.antt`

`named(line)` parses the four lines above into `Named` (`Ls`, `Cat(name)`, `SaveAs(name, text)`,
`Rm(name)`); `run_named` runs one. Its `ensures io` is `specs.Did disk v w s e size n before after r
s' e'` and the journal's size unchanged (since wave 13 through `LazyDid`, for every store the index
describes, with `ls`/`cat` reading through `fetch`: `Reports`), with these cases (`specs/Save.antt`):

- `Ls`, `Cat name`: the journal unchanged, `Apart disk v`, and `Prints v (ls_text s)` / `Prints v
  (cat_text s name)` (the text printed by `say`, or status 2 if the console write failed);
- `SaveAs name text`: `Saves … (current_dir s) …`, then `Ends v (saved_text name)
  save_failed_text stop ok`: if a command stopped the shell, nothing more and that status;
  otherwise the success or failure line printed;
- `Rm name`: the name not bound, the journal unchanged and `not found` printed; or `Sets … (unbind
  (current_dir s) name) …` and `Ends v (removed_text name) change_failed_text …`.

`set_named` and `save_named` are `files::set_dir` / `files::save` over the main loop's journal and
display; their `io` clauses are `Sets` / `Saves` for the display at the start. A command may give
the screen up, so the next runs with no screen; `ran-within`, `sets-within`, `ends-within` (and their
kin for `Paints`, `Echoes`, `Shows`, `Prints`) say a call list with the screen `v'` (`Within v v'`:
the same or none) is one with the screen `v`. `keeps-join` chains the screen's `Keeps`.
`handle_line` tries `named` first; `Handled` gained a third case, `(n : Named) × Did …`, so `Serves`
and `Served` cover the new commands with no other change (the session specs moved from
`specs/Io.antt` to `specs/Session.antt`, as they now name `Did`).

## A store bigger than memory (wave 12, `lazy`): the plan

Written before the code, as STAGE5 asks; the sections below say what was done. Until now `run`
read the whole disk into memory and the journal kept every object (`store::Store`). Now the
standalone shell (`main.rt`) keeps only an index, and reads an object from `/disk` when a command
needs its bytes.

**The model.** The abstract store `s : State` stays what every statement is about. It is no longer
a value the program holds: it is described by the index in memory and the disk's bytes.

- `store::Index` (new, `//store`): entries `(hash, offset, length)` in log order and the root; model
  `Idx = List (List ℕ × ℕ × ℕ) × Option (List ℕ)`. `view d x : State` reads each entry's bytes,
  `take length (drop offset d)`, off the disk `d`. `find` (lookup by hash), `add` (a `put`'s entry,
  unless the hash is there), `set_root`. Lemmas: `lookup (view d x).0 h` is `find x h`'s bytes;
  `view` of `add` is `put` of `view` when the entry's bytes are the object; `view` depends only on
  the bytes below any `e` that every entry ends before (`InLog x e`).
- The journal of the standalone shell becomes `Lazy` (`src/lazy.rt`), model `(x, e, size)`.
  `Holds d j s = (view d x ≡ s) × OnDisk d s e × InLog x e × (length d ≡ size)`: the index
  describes the journal on the disk. `OnDisk` keeps its meaning.
- A device assumption for reads, beside `disk_step` for writes (`ReadsOk f d before after`): a
  `pread64` on the disk that answered `n ≥ 0` received the `n` bytes at its offset of the disk as
  the calls before it left it.

**Contracts that change, and why.**

- `run_command`, `set_named`, `save_named`, `run_named`, `handle_line`, `serve` (main.rt): their
  `io` clause is the old one for every disk and store the index describes:
  `(d : List ℕ) (s : State) → Holds d journal.old s → ReadsOk disk d io.old io.new → (s' : State) ×
  OLD-SPEC … s … s' … × (status 3 ⊎ (d' : List ℕ) × Moves disk io.old io.new d d' × Holds d'
  journal.new s')` (for `serve`, `Served` alone). Reason: the store is no longer a field of the
  journal; the last part is what lets one command's clause feed the next one's.
- `Ran`: case 3 (a command that appends nothing) said `Prints v (response s c)`; it becomes
  `Answers f v s c`, which is that for every command but `get`, and for `get` reads of the disk
  (`Reads f`, `pread64` calls on the disk), then the response, or a message if a read failed or the
  bytes read don't hash to the asked hash. Reason: `get` now reads.
- `Did`: `ls` and `cat` read first (the root directory, the file), then print the text or a
  message; `save` and `rm` read the root directory first (a failed read: a message, nothing
  changed). `Sets` / `Saves`: after the `put`, the check that the store holds the bytes reads them
  back (`Reads`), and a failed check ends the save with `ok ≡ false`. Reason: those bytes are on
  the disk now.
- The kinds of call in the theorems about `Ran` gain `DiskRead f` (a `pread64` on the disk, which
  `disk_step` leaves alone): `ran-read-only` (and `-console`), `ran-unchanged` (and `-no-screen`),
  `ran-above` (and `-no-screen`). Reason: a `get` reads, in read-only mode too.
- `Journal`'s contracts become `Lazy`'s: `plan` holds for `view d x` for every `d`; `commit` (not
  for `get`) gives the new index and, from `Holds`, `Holds` after the step's writes.

**Statements that stay as they were** (their proofs change only for the new cases): `OnDisk`,
`Prefix`, `appended`, `BeforeOrAfter`, `Every`, `Carries`, `DirStage`/`DirBoot`,
`SaveStage`/`SaveBoot`, `Kept`, `Handled`, `Serves`, `Served`, `ran-disk`, `ran-every`,
`sets-disk`, `saves-disk`, `save-disk`, `save-boots`, `dir-boots`, `save-chain`, and the store's
round trip and crash theorems.

**Boot.** The disk's size from `lseek(disk, 0, SEEK_END)`; the log read one record at a time (its
header, then the rest of it), each record checked as `recover` checks it (the put record has no hash
in it, so the hash is computed from the bytes, and the checksum covers them), and only the index
kept. Contract of the scan: under `ReadsOk`, `Holds d (x, e, size) (recover d)` for the disk `d`
(after the repair of the byte at `e`).

**Reads.** `fetch(h)`: the index's entry, the bytes read (looping over short reads), then
`sha256` checked. Proved without any device assumption: a returned object hashes to `h`, or the
answer is a failure. With `Holds` and `ReadsOk`: an object returned is `lookup s h`'s, and `Absent`
means `lookup s h ≡ None`.

**What stays in memory.** `host::Shell` (the desktop, the editor's demo) keeps the in-memory
journal and its contracts: the desktop's network thread makes no system call and `nav` reads a
`&store::Store`, so its `store:` pages can't read the disk without changing `nav` (not this crate).

Steps, each building and passing the tests: (1) `store::Index`; (2) the reads in the statements,
with the in-memory store (read lists empty); (3) `Lazy`, `fetch`, the ∀-disk contracts, the scan at
boot; (4) the 64 MiB test and measurements.

## A store bigger than memory: where it stands (wave 13, `lazy2`)

The standalone shell (`src/main.rt`, `run` … `serve`) runs on `Lazy`: `run` calls `disk_size`,
`scan`, `Lazy::new` and `repair_disk`, and keeps only the index (32 + 16 bytes an object) and the
log's end; every read of an object goes to the disk through `fetch`. `get`, `ls`, `cat`, `save` and
`rm` read the root directory and the files through `fetch` (`get_text`, `read_dir`, `ls_bytes`,
`cat_bytes`, `stored`). `Journal::boot`, `read_disk` and the in-memory `Store` are used only by
`src/host.rt` now (below). Each step built with all proofs and passed `tests/image.sh`.

**Which paths still use the in-memory store.** `host::Shell` (`Shell::boot` reads the whole disk
with `read_disk` and recovers the store with `Journal::boot`; `line`, `command`, `store()`), so the
desktop (`system/desktop`) and the editor's demo (`system/edit/demo`) keep every object in memory, as
before. Moving them (step 5 of the plan) needs the desktop's worker thread to hand reads to the main
thread and `nav` to read objects by hash instead of a `&store::Store`; their contracts name
`shell.journal.0` (the store). Not done.

**The contracts, restated (the reason: the store is no longer a field of the journal; the last part
is what lets one command's clause feed the next one's).** For `run_command`, `set_named`,
`save_named`, `run_named`, `handle_line` and `serve`, the old `io` clause (`Ran`, `Sets`, `Saves`,
`Did`, `Handled`, `Served`, each unchanged) now holds of every store the journal describes
(`specs/Loop.antt`):

- `ForAll f j before after Q`: the calls are `before ++ new ≡ after`, and for every disk `d` and store
  `s` with `Holds d j s` (the index is the log's, `view d j.0 ≡ s`, `OnDisk d s j.1`, every entry
  before the end, `length d ≡ j.2`), if every read among `new` read right (`ReadsIn`), `Q s
  (disk_after f d new)`.
- `LazyRan f v w j c before after r j'` is `ForAll` of `(s') × Ran f v w s j.1 j.2 c before after r
  s' j'.1 × ((r ≡ Some 3) ⊎ Holds d' j' s')`, and `LazySets`, `LazySaves`, `LazyDid`,
  `LazyHandled` the same way: the old clause, and the disk after the calls holds the new journal
  (with the store after the command), unless the shell stopped with status 3. So the old clauses are
  kept word for word for the store the index stands for, and `ran-disk`'s conclusion is now part of
  each function's contract instead of a separate theorem applied by hand.
- `serve`: `LazyServed`, `ForAll` of `(s') × Served … s j.1 r s' j'.1`; its loop invariant
  `LazyServing` (`proofs/Invariants.antt`) says the calls so far are `Serves` from the store at the
  start, and the disk after them holds the journal now.
- `run_command` dispatches `get` to `run_get` (`get_text`, then `report`), and every other command
  to `run_change`, which requires `NotGet`. `get_text`'s clause: `Reads`, and with `Holds` and
  `ReadsOk`, the answer is `None` (a read failed or the bytes didn't hash right) or `Some
  (found_text (lookup s.0 hash))`. `report` prints that text, or `error: the disk read failed` for
  `None`.

Proved lemmas (`proofs/Loop.antt`, `proofs/Steps.antt`): composition of `ForAll` across calls
(`join2`, `join3`, `split2`, `split3`, `held-after`), the cases of `run_change` (`lazy-read-only`,
`lazy-full`, `lazy-nothing`, `lazy-persisted`, `lazy-body-fails`, `lazy-commit-fails`,
`lazy-overflow`) and of `get` (`lazy-get`, `answers-prints`, `reports-all`), and the steps of
`run_named` (`lazy-did-save`, `lazy-did-rm`, `lazy-did-reports`), `handle_line` and `serve`
(`lazy-serving-start/shown/command`, `lazy-served-console/handled/closes`). The goal answers are
in `proofs/Run.antt` (`run_change`, `run_command`), `proofs/Reads.antt` (`get_text`, `run_get`,
`read_dir`, `cat_bytes`), `proofs/Shell.antt` (`set_named` … `serve`) and `proofs/Window.antt`.

**The scan reads through a window** (`window_read`): a record's bytes come from the bytes read
before when they are in them, else from one read of the 64 KiB-aligned window around them (more if
the record is longer), which becomes the window. `ScanInv` gained `WindowOk`: with every read right,
the window is the disk's bytes at its base (`window-slice`). Without it the scan made two reads per
record (header, then record), each a nucleus request of about 5 ms under QEMU.

The rest of wave 12 is used as described before it: `//store`'s `Index`, `parse_record`,
`record_want`; `src/lazy.rt`'s `Lazy` (`commit-holds`, `appended-holds`); `read_exact`
(`read-into-ok`); `fetch` (`hashed` with no device assumption; `absent`; `io`); `disk_size`; and
`scan`'s `Scanned d x e repair` (`proofs/Scan.antt`, `scan-record`, `scan-put`, `scan-stop`), with
`recover-prefix` giving `recover d ≡ view d x`. (Wave 15 restated `Scanned` and replaced those three
lemmas: see "A boot that does not hash the disk".)

**Measured.** 64 MiB disk, 3000 objects of 20000 bytes (`tests/bigdisk.py`, log end 60039037);
QEMU under `tests/bigboot.py`, `get` of the last object then `halt`, on the shared build host (load
5 to 11, so the seconds are rough):

| | before (wave 12) | lazy, a read per header and record | lazy, windowed scan |
|---|---|---|---|
| `-m 128M` banner | none (the log doesn't fit) | 30.0 s | 13.7 s |
| `-m 256M` banner | 6.3 s | 18.8 s | 10.5 s |
| Linux, max RSS | 126756 KB | 1904 KB | 1944 KB |
| Linux, wall | 1.07 s | — | 0.99 s |

The boot was still slower than reading the whole disk at 256M: the scan hashed every object (the put
record carried no hash) and copied each record out of the window. Wave 15 (`puthash`, below) reads
headers only. Not added to `make test`: the
disk takes about 17 s to generate and the boot 10-14 s on a loaded host, too close to the 1-minute
limit.

Not started: the roots history (step 7 of `docs/STAGE5.md`'s `lazy2`).

## A boot that does not hash the disk (wave 15, `puthash`)

The log is in format 2 now (`system/store/README.md`): a put record is a 45-byte header (tag 3, the
object's SHA-256, its length, the CRC-32C of those 41 bytes), then the object. So the standalone
shell's scan at boot reads only headers: for each record the first 45 bytes at its start (through the
window, as before), `store::parse_head`, then the next record starts after the object. It reads no
object and hashes none, except the last record's (below). The index entry of a put is `(hash in
the header, start + 45, length in the header)`; `next_index` and `Lazy::commit` use `end + 45` too.

**What the scan's theorem gives now (restated).** `scan`'s clause `io` is as before: with every read
right (`ReadsOk`) and a disk `d` of the size, a returned `(x, e, repair)` has `specs.Scanned d x e
repair` (`specs/Lazy.antt`). `Scanned` changed:

- `ScanAt d e x`: there is an `ok : Bool` with `Walk d e x ok`, an inductive family that says the
  record headers read from byte 0 (`head (read d a 45) (length d - a)`, each whole and carrying its
  checksum, each put's object inside the disk), one record after another, lead to `e` and give the
  index `x`, with `ok` true exactly when every put among them has an object that hashes to its
  header's hash; and `ok ≡ true → Prefix (take e d) (view d x)`; and `InLog x.0 e`. The index is
  pinned to the headers whatever the objects hold; it is pinned to the store `recover` reads (the
  wave-12 statement) only when every object on the way is intact, a fact about the disk the scan
  does not check.
- `e ≤ length d`, `parse (drop e d) ≡ None` (nothing `recover` would read at `e`: no header there,
  or the last put's object does not hash right), and the repair clauses, as before.

Before wave 15 `Scanned` had `Prefix (take e d) (view d x)` with no condition, because the scan
hashed every object. The proofs: `scan-put-step`, `scan-root-step`, `scan-none`, `scan-bad`,
`head-bytes`, `index-undo` (`proofs/Lazy.antt`), and the goal answers in `proofs/Scan.antt`, on
`//store`'s `parse-head` and its corollaries (`lemmas/Heads.antt`).

**Content is checked at fetch.** `fetch` was already the place where an object is checked: its
clause `hashed` (no device assumption) says a returned object hashes to the asked hash, and `absent`
that `None` from the index means no entry. A put whose object is corrupted (a header intact, its
object's bytes changed) is indexed under its header's hash; `fetch` of that hash reads the bytes,
finds they don't hash right and answers `None` (the shell prints `error: the disk read failed`);
never a wrong object. Every other object is read as before, the records after it included (before
wave 15 the scan stopped at such a record, and the repair then wrote a 0 over its tag, which cut
off every record after it). What `fetch`'s clause `io` proves with `Holds` (the object is `lookup s
h`'s) still needs `Holds`, which a disk with a corrupted object does not give for any store; `run`
calls `Lazy::new` on the scan's result as before (the boot is unproved, `always io { ⊤ }`).

**A torn write vs corruption.** Appends are as before: the record's bytes after its tag are written
and synced, then the tag (`persist`). So a crash can't leave a committed record whose object is
partly written, and every record but the last is followed by a record whose tag was written after
it was synced. The scan therefore checks the last record's object, and only that one: when no
header parses at `e`, `settle` (`src/main.rt`) reads the object of the last record if it was a put
and compares its SHA-256 with the header's hash; if it differs (a write torn in it, or the device lost
part of it), the log ends at that record's start instead, its entry is dropped (`Index::truncate` to
the length before it), and `repair` is true, so the boot writes a 0 over its tag as for any torn
record. `settle`'s contract: from `Stopped d x e repair last` (`Scanned` and `Pending`, which keeps
the walk before the last put) it gives `Scanned` of what it returns. A record torn in its header
fails `head` (its checksum, or too few bytes), as a torn record failed `parse` before. So the end of
the log is repaired as before: `tests/image.sh` boot 4 still zeroes the second half of the last
record (now its header's hash and length) and sees the store before it, and the new boot 4b zeroes
the second half of the last record's object only (its header whole) and sees the same. A corrupted
object in any other record is the case of the paragraph above.

**An old disk is refused.** A format-1 log has a put (tag 1) at a record boundary unless it holds
only roots (whose records are the same bytes in both formats, and read as such). The scan stops at
that byte 1; `run` then reads the byte at the end (`old_format`) and, if it is 1, prints `fatal: the
disk's log is in an old format (put records with tag 1); nothing was changed` and exits with status
1 before the repair, so nothing is written (`tests/image.sh` boot 8 checks the image is unchanged).
`host::Shell::boot` does the same from the bytes it read. Unproved, as the rest of the boot.

**`host::Shell` and `Journal`.** They keep the in-memory store and read the disk with
`Store::recover_end`, which reads format 2 (objects checked, as `recover` checks them). Their
contracts and theorems are unchanged word for word: they are stated with `specs.put_record`,
`specs.recover`, `appended`, `Prefix`, whose definitions changed with the format, and `//store`'s
lemmas (`parse-put_record`, `put_record-length`, `prefix-put`, `parse-torn`, `crash-consistency`,
`round-trip`) were re-proved for it. Nothing had to be restated there. One difference from the
standalone shell remains: `Journal::boot` stops at a corrupted object (as `recover` does) and the
repair then zeroes that record's tag, so the desktop and the editor's demo cut the log at a corrupted
object where the standalone shell reads past it, as both did before wave 15 for any corrupted record.

**Measured** (64 MiB disk, 3000 objects of 20000 bytes, `tests/bigdisk.py` (log end 60039037 in
format 1, 60135037 in format 2), `tests/bigboot.py`, `get` of the last object then `halt`; the
wave-14 image on a format-1 disk against this one on a format-2 disk, run one after the other on
this machine at load about 1; seconds from QEMU's start):

| | before (wave 14, every object hashed) | after (headers only, the last object hashed) |
|---|---|---|
| `-m 128M` banner | 5.1 s | 0.5 s |
| `-m 256M` banner | 5.2 s (5.5 s in an earlier run) | 0.6 s |
| Linux (`--read-only`, file in the page cache), wall | 0.98 s | 0.02 s |
| Linux, max RSS | 1908 KB | 1896 KB |

The wave-13 table below was taken under a load of 5 to 11 and is not comparable with these. The
scan still reads every 64 KiB window of the log when records are smaller than a window, as here (a
header is in each); a record longer than a window is now skipped without reading its middle. The
big disk is still not in `make test` (its generation takes about 17 s).

## The desktop's store on the disk (wave 16, `deskstore`)

`host::Shell` is now `main.rt`'s shell itself on `Lazy`: the struct holds the capabilities, the
disk's descriptor and the lazy journal (index, end, size), nothing of the disk but the index.
`Shell::boot` does what `run` does before the loop with no screen (`disk_size`, `scan`, `Lazy::new`,
the format-1 refusal, `repair_disk`, the banner from the index). Every command runs through
`main.rt`'s own functions with the display `Display::Window(Vec<u8>)`: `Display` became an enum
(`Fb(fb, Screen)` for `/fb`, `Window(bytes)` for a program with its own windows), `paint` appends to
the window's bytes what it would show on `/fb`, and `specs.fb_of (Some (Window _)) ≡ None`, so a
window display makes no system call and every clause of `main.rt` holds with `v ≡ None` (no screen,
`Apart disk None` is `⊤`). The bytes collected are appended to `shown` (the caller's screen).
`Journal` (the in-memory journal: `boot`, `plan`, `commit`), `proofs/Journal.antt`, `main.rt`'s
`read_disk`, the copies `run_command_shown` / `handle_line_shown` and their proofs are gone; what
`lazy.rt` uses of `journal.rt` (`tail_and_zero`) stays. Nothing in the image, the desktop or the
editor's demo holds the store in memory now. (`files`' pure functions over a `&Store`, `root_dir`,
`current_dir`, `open_file`, `holds`, `ls_text`, `cat_text`, stay: they are what the specs' functions
are about, and nothing on a path from the disk calls them.)

| `Shell::` | Through | Contract (`v ≡ None`, `f` the disk, `w` the shell's write permission) |
|---|---|---|
| `line(line, shown)` | `handle_line` | `LazyHandled f None w j io.old io.new r j'`, the size, the disk, the table, the capability unchanged |
| `command(cmd, shown)` | `run_command` | `LazyRanThen … (λ s s'. old disk clause × old state clause)`, the same unchanged; `fits` |
| `named(cmd, shown)` (new) | `run_named` | `LazyDid` |
| `set_dir(dir, shown)` (new) | `set_named` | `LazySets` |
| `save(dir, name, text, shown)` (new) | `save_named` (now `&mut Dir`, clause `bound`) | `LazySaves`; `bound`: true → `dir' ≡ saved_dir dir name text` |
| `fetch(hash)` (new) | `fetch` | `fetch`'s `hashed`, `absent`, `io` |
| `current_dir()` (new) | `read_dir` | reads; with every read right, `None` or `Some (current_dir s)` |
| `open_file(name)` (new) | `read_dir`, `fetch` (`file_bytes`) | reads; with every read right, `None` or `Some (open_file s name)` |
| `root()`, `count()`, `end()` | the index | `≡ j.0.1`, `≡ length j.0.0`, `≡ j.1` |
| `size_of(hash)`, `object_at(i)` (new) | the index (`Index::entry`, added to `//store`) | none (sizes for the files window, the anchor scan) |
| `say`, `echo`, `sync`, `read_console`, `close` | as before | as before |

**Restated contracts** (the reason, as in wave 13: the store is no longer a field of the journal, so
a clause that named `shell.journal.0` can't be stated; each old clause is kept word for word inside
the wrapper that says "for every store `s` the index describes on the disk, with every read right",
lazy2's pattern):

- `Shell::line`: `specs.Handled …` → `specs.LazyHandled …` (`Handled` unchanged inside).
- `Shell::command`: `specs.Ran …` and the disk clause and `state` → `specs.LazyRanThen f None w j cmd
  io.old io.new r j' P` (new in `specs/Loop.antt`: `ForAll` of `Ran`, the disk after holding `j'` and
  `s'` unless status 3, and `P s s'`), with `P` the old disk clause word for word (`shell.old.journal.0`
  read as `s`, `shell.new.journal.0` as `s'`) and the old `state` clause (`s' ≡ s ⊎ s' ≡ next_state s
  cmd`). Proved in `proofs/Desk.antt` from `run_command`'s `LazyRan` with `ran-disk` and `ran-state`
  (`lazy-ran-then`).
- `files::set_dir`, `files::save`: their `io` (`Sets` / `Saves`) → `LazySets` / `LazySaves`; their
  `set` / `saved` clauses about the store after → `specs.LazyAfter f j io.old io.new ok j' (λ s s'.
  s' ≡ dir_store s dir)` (resp. `save_store s name text dir`), new in `specs/Loop.antt`: if the
  answer is true, the disk after holds `j'` with a store `s'` that the old clause names
  (`lazy-sets-after`, `lazy-saves-after`, from `sets-ok-stop` / `sets-store` and the save's). The
  `saved` clause's `dir' ≡ saved_dir dir name text` part is unchanged.
- `files::ls`, `files::cat`: `Said None (ls_text s)` → `LazyDid … Ls` / `LazyDid … (Cat name)`: the
  root directory is read from the disk, so a read can fail (a message then), and they take `&mut
  Shell` (the journal is passed as `main.rt`'s `run_named` takes it; it is unchanged, `LazyDid`).
- `files::save_current`, `files::unbind_current` (new, for the desktop): the root directory read, then
  `save` / `set_dir` from it; `LazyAfter … (λ s s'. s' ≡ save_store s name text (current_dir s))` /
  `(… dir_store s (unbind (current_dir s) name))` (`lazy-after-reads`). They carry the desktop's
  `save_file` / `unbind_file` clauses (`saved`, `unbound`), restated the same way.

Mutation-checked (each: the code or the statement changed, the check fails, undone): `command`'s
`P` with `s' ≡ next_state s cmd` alone for the old `state` clause; `file_bytes` giving empty bytes
for a file found; `files::set_dir`'s `LazyAfter` with `dir_store s []`; `save_current`'s with
`save_store s name text []`; `Index::entry` giving `(e.0, e.1)`; in `nav`, `store_arrived` with the
hash check taken out and `begin_wait` keeping the URL as `asked`.

**Measured by hand** (not in `make test`): see "Measured (wave 16)" below.

### Measured (wave 16): the desktop on a disk bigger than memory

By hand, not in `make test`: `tests/bigdisk.py DISK 200 95 2097152` (a 200 MiB disk: 95 objects of
2 MiB, the root set to the last one, log end 199233752), `build/desktop.elf` under QEMU `-m 128M`
(the nucleus: "123 MiB free of 127 MiB"), `-vga std -display none`, a restricted user-mode network
card, the QEMU lock held, lines typed on the serial console (the first terminal). The serial log:
the banner `rattle image: 95 objects, root 42f6b65a…`, `desktop: 10.0.2.15 up` 0.3 s after QEMU
started, `desktop: web: the store has 95 objects, 146 trust anchors` (no object read for anchors:
each is over 64 KiB); `root` printed the root; `save note.txt hello big disk` read the root object
(2 MiB, not a directory, so the empty directory), put the text and the directory, set the root
(`desktop: saved note.txt, root 9b8d0e99…`, the store then 97 objects), about 6 s after it was
typed; `cat note.txt` printed `hello big disk`; `ls` printed `note.txt`. Before wave 16 the
desktop's `Shell::boot` read the whole disk into memory (`read_disk`), 200 MiB into 127 MiB; that
was not run again here.

## What is proved

The specs are in `specs/Disk.antt` and `specs/Io.antt`. `proofs/Disk.antt` proves the disk lemmas,
`proofs/Journal.antt` answered the goals of `src/journal.rt` until wave 16 (`Journal` is gone; the
theorems below about `Journal` describe what it proved, and `Disk.antt`'s lemmas remain), `proofs/Io.antt` and `proofs/Run.antt`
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
the console through `write` on descriptor 1, and the screen through raw `pwrite64` on `/fb`'s
descriptor. `v : Option ℕ` below is the screen's descriptor (`fb_of display`), `None` with no screen.

- `authority::write_disk(right, disk, bytes, at)`: its calls so far are always `pwrite64` calls on
  `disk`, each for the bytes not yet written at the offset just past those written (`Pwriting`, built
  on `PwritesOn`). If it answers `true`, all of `bytes` were written at `at` (`Pwrote`). Short writes
  are continued, `EINTR` (-4) is retried, and any other error, a 0, or an impossible count gives up.
- `authority::sync_disk`: exactly one `fsync(disk)` (`Syncs`); `true` only if it answered 0.
- `authority::write_console`: only `write(1, …)` calls, each for the rest of the bytes
  (`WritesOn 1`); `true` only if every byte was written.
- `show(fb, screen, bytes)`: only `pwrite64(fb, …)` calls (`Paints (Some fb)`: a `Segment` of
  `ScreenWrite fb`). `paint(display, bytes)`: `Paints (fb_of display)`, so no call at all with no
  screen (`OnScreen None` is `⊥`); and `Keeps`: afterwards the screen is the same descriptor, or gone.
- `say(…, display, text)`: if `true`, `Said v text`: all of `crlf text` written to the console, then
  writes to the screen only (`Echoes`); if `false`, `Says text`: some of `crlf text` written to the
  console and nothing else. Its `always io` clause (`Saying`) holds after each call.
- `persist(right, disk, e, e + 1, tag, body)` (`Wrote`): if it answers `Done`, its calls were
  `Pwrote body (e + 1)`, an `fsync` that answered 0, `Pwrote [tag] e`, an `fsync` that answered 0,
  in that order and nothing else (`Persisted`); if `BodyFailed`, step 1's write or sync gave up and
  nothing was sent at `e` (`BodyFails`); if `CommitFailed`, step 1 completed and step 2's write or
  sync gave up (`CommitFails`). Its `always io` clause (`Persisting`) also holds after every single call.
- `run_command`'s `ensures io` is (since wave 13, through `LazyRan`, above: for every store `s` the
  journal's index describes on the disk) `specs.Ran disk v w s e size c io.old io.new result s' e'`, with `w`
  the disk capability's write right, `v` the screen's descriptor, and `(s, e, size)` / `(s', e')` the
  journal before and after. It requires `Apart disk v` (the screen's descriptor isn't the disk's,
  which `run` checks once, in `apart`), and `Ran` starts with that fact. It lists every call the
  command makes, in order, in exactly one of these cases (a "message" or "response" is printed by
  `say`, so when it is printed in full it is followed by writes to the screen and nothing else):
  - read-only (`changes c`, `w ≡ false`): console writes only, nothing changes;
  - full: console writes only, nothing changes;
  - nothing appended, not `halt`: the response on the console, nothing else; `s' ≡ next_state s c`;
  - `halt`: the response, then one `fsync` if `w` (status 0 only if it answered 0);
  - appended, `appended s c ≡ tag ∷ rest`: `Persisted disk e tag (rest ++ [0])` (the write of
    `rest ++ [0]` at `e + 1`, a sync, the write of `[tag]` at `e`, a sync), and only then the
    response, `crlf (response s c)`, on the console; `s' ≡ next_state s c`,
    `e' ≡ e + length (rest ++ [0])`, and `w ≡ true`;
  - step 1 failed: `BodyFails`, then a message; nothing changes;
  - step 2 failed: `CommitFails`, then a message (`Echoing`: perhaps not all of it, and screen writes
    only after all of it), and status 3;
  - `e + 1` overflows a `usize` (impossible, as the record fits on the disk, but not proved here):
    no call at all, status 3.
- `repair_disk(table, cap, disk, e)` (`Repairs`): no call (no write right), or a write of `[0]` at
  `e` that gave up, or all of it written at `e` and then one `fsync`, which answered 0 if the
  result is `true`.

Theorems about those calls (`proofs/Commands.antt`), for any `Ran disk v w s e size c before after r
s' e'`:

- `ran-read-only : … → w ≡ false → Segment (Shown v) before after`: in read-only mode a
  command's calls are all `write(1, …)` or writes to the screen (`Shown v = ConsoleWrite ⊎ OnScreen v`).
- `ran-unchanged : … → appended s c ≡ [] → Segment (Quiet disk v) before after`: a command that
  appends nothing makes only console writes, screen writes and `fsync`s, no disk write.
- `ran-above : … → Segment (Above disk v e) before after`: every call is a console write, an
  `fsync`, a `pwrite64` to the disk at offset `e` or later, or a screen write; no write to the disk
  starts below the log's end.
- With no screen (`v ≡ None`) the three hold in exactly their form from before the screen:
  `ran-read-only-console` (`Segment ConsoleWrite`), `ran-unchanged-no-screen` (console writes and
  `fsync`s) and `ran-above-no-screen` (console writes, `fsync`s, disk writes at `e` or later).
- `ran-disk : … → length d ≡ size → OnDisk d s e → Fits c → (d' : List ℕ) × Moves disk before after
  d d' × (OnDisk d' s' e' ⊎ ((r ≡ Some 3) × OnDisk d' (next_state s c) (e + length (appended s c))))
  × (length d' ≡ length d)` (the last conjunct added in wave 11; proof in `proofs/Crash.antt`),
  where `Moves disk before after d d'` says the calls from `before` to `after` take the modelled disk
  (`disk_after`, below) from `d` to `d'`. So after every command the disk holds the journal after it:
  after a successful append `OnDisk d' (next_state s c) e'`; after a step-1 failure, however far
  the write got, `OnDisk d' s e`. The only exception is a failed commit (status 3), after which the
  disk holds either the old store at `e` or the new store after the record, one of the two.
- `repairs-disk` / `repairs-on-disk`: `repair_disk`'s calls write the 0 at `e` or nothing; if it
  answered `true`, the disk is `write d e [0]`, and, with `Prefix (take e d) s` and `e < length d`,
  `OnDisk d' s e` (the store `Journal::boot` recovered).

### A whole session: `serve`

(Since wave 13 the clauses below hold through `LazyHandled` / `LazyServed`, above, for every store
the journal's index describes on the disk, and also give the disk after them.)

`handle_line`'s `ensures io` is `Handled disk v w s e size before after r s' e'`: a command `c`
that `Fits`, with `Ran` for it; or a line that is no command, a message printed (console and
screen writes only, `Segment (Shown v)`), the journal unchanged and `r` `None` or `Some 2`; or
(wave 11) a command over names `n` with `Did` for it.

`serve`'s `ensures io` is `Served disk v w size io.old io.new s e result s' e'`, with `(s, e)` the
journal when it starts and `(s', e')` when it returns: the calls are `Serves … m s1 e1` up to some
`m`, then the end, exactly one of: an echo that couldn't be written (console writes only, status 2),
a line that ended the shell (`Handled`, status as it says), or the input ended (`Closes`: one
`fsync`, or nothing if the disk may not be written). `Serves` (an inductive family in
`specs/Io.antt`) is built from a start, segments of console and screen writes (`serves_echo`), and
handled lines that let the shell go on (`serves_command`). So between commands nothing touches the
disk, and each command's calls are its `Ran`, run on the journal the previous one left. The screen
can only be the first one or none (`Within`), and stays apart from the disk. The loop invariant is
`Serving` (`proofs/Invariants.antt`); the answers are in `proofs/Session.antt`.

### How the statements changed for the screen

Before the screen, `Ran` had no `v`, `say` wrote only to the console, and the three kinds of call
had no screen case. The changes, all additions:

- `Ran disk w …` became `Ran disk v w …` `= Apart disk v × (the same nine cases)`. In each case the
  console text is as before; where a message or response was printed in full (`Said text`,
  `WritesOn 1 bytes … []`), it is now `Said v text` / `Echoes v bytes`: the same console writes,
  then `Paints v`. The failed-commit case's message, which `run_command` prints without looking at
  the answer, went from "some console writes" to `Echoing v bytes` (some console writes; or all of
  them, then screen writes). With `v ≡ None`, `Paints None before after` holds only for
  `before ≡ after`, so each case says exactly what it said before.
- `Quiet disk`, `Above disk e` and `ConsoleWrite` (in `ran-read-only`) gained the screen case:
  `Quiet disk v`, `Above disk v e`, `Shown v`; with `v ≡ None` that case is `⊥`, and the
  `…-no-screen` / `…-console` theorems restate the old forms.
- `ran-disk` is unchanged but for `v`: the disk model does not move on a screen write, since
  `disk_step` changes the disk only for a `pwrite64` whose first argument is the disk's descriptor,
  and `Apart` says the screen's isn't (`step-screen`, `on-screen-keeps`). `repairs-disk` and
  `repairs-on-disk` are unchanged.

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

- The order of calls at boot: `run` and `session` have only `always io { ⊤ }`. So that the
  repair at boot comes before the banner and the first command, and that `main` opens the disk
  read-only when the root capability can't write it (and skips the repair then), are read off the
  code and tested, not proved. (Between commands, `serve`'s contract now proves it, above.) `make
  test` checks the disk from the host after each boot (`tests/imagelog.py`): the log parses to the
  expected objects and root, and a 0 follows it.
- That the bytes the model says are on the disk are what the device holds (see the model above).
- The commands over names on the nucleus (`tests/image.sh`, boots 6 and 7): `save` of a new and of a
  stored text, `ls`, `rm` twice (the second prints `not found`), a reboot, `cat`; the log checked
  from the host. A crash in the middle of a save is proved (`save-boots`), not tested on the nucleus.
- The torn case on the nucleus: the test zeroes the second half of the last record, boots, sees the
  store before it, then a new `put` persists over the torn bytes. Since wave 15 also with only the
  second half of the last record's object zeroed, its header whole (boot 4b, `imagelog.py
  tear-object`): `settle` drops it the same way.
- Read-only on the nucleus: the disk capability is minted with only the read right, so `disk_out`
  refuses it; the test checks the disk image is byte-for-byte unchanged.
- The console reader thread, which sends what it reads through `chan`'s many-sender `channel`; the
  channel's safety and lock order are checked (it makes no functional claim), and the reader's reads
  go through a `StdinSession` whose ghost allows every call, so they are claimed by nothing.
- The keyboard thread, the same way: its reads go through the `/kbd` `File`, whose ghost allows
  every call; `term::Keymap`'s own contracts hold of the bytes it sends. That the two inputs arrive in
  order is the channel's FIFO queue, tested, not proved.
- What the screen shows. The contracts say that every screen call is a `pwrite64` to `/fb`'s
  descriptor and when they happen, not which bytes they write; `term` proves that `Screen::flush`'s
  writes bring `/fb` to the grid's picture (`term`'s README), and `show` makes exactly those writes,
  in order, stopping at the first that fails (read off the code). `tests/imagescreen.sh` checks the
  screen after a typed session, every pixel, against `tests/imagecheck.py`'s model, and that the
  serial log shows the same text.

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
- `host::Shell::boot`, like `run`, is unproved (the scan's theorems are; the boot's sequence is read
  off the code). Since wave 16 the desktop and the editor's demo keep no object in memory.
- That the scan is fast: it reads each 64 KiB window of the log that holds a record header once and
  hashes only the last record's object (wave 15), measured, not proved.
- That the log's objects are intact (wave 15): the scan does not read them, so `Scanned` gives
  `Prefix (take e d) (view d x)` (the wave-12 statement) only under `Walk d e x true`, every object
  on the header walk hashing to its header's hash, which nothing checks at boot but for the last
  record. A corrupted object is found when it is read (`fetch`'s `hashed`), and the session's
  `Holds`-based clauses say nothing about a disk with one.
- That a disk of log format 1 is refused (`old_format` in `run`, and in `host::Shell::boot`): read
  off the code and tested (`tests/image.sh` boot 8), not proved; the boot is unproved.
- `ReadsOk` (wave 12) is an assumption about the device, as `disk_step` is: a `pread64` or `lseek`
  on the disk answers the disk's bytes and size. `fetch`'s `hashed` clause does not need it.
- `save-boots`'s second case needs `NoClash` (no two stored objects with one hash) as a hypothesis,
  as `save-chain` does.
- With a display, the end of the console's input no longer ends the shell while the keyboard thread
  still holds its sender (on the nucleus the console never ends; on Linux there is no display).
- The screen redraws the whole 1024 × 768 picture for each `flush` (`term`'s README): fine for typing
  and for the commands' output under QEMU, slow for a long paste.

## Why not more

- Calls through `std::fs::File` belong to another session of the I/O model, and `Own` (the form of
  an `always io` claim) holds only when the last call went through no `File`
  (`std/specs/System/Io.antt`, the comment on `Own`). So the disk is a raw descriptor here.
- A closure can't have `io` clauses, and a function with them can't call an `#[unconfined]` one,
  nor the reverse; so the reader thread uses `StdinSession`, whose `read` has plain clauses. A thread
  can't make a raw system call at all, and the nucleus has no non-blocking read or `poll`; so the
  keyboard thread reads `/kbd` through a `File` (opened by `File::open`, whose ghost the image sets
  to allow every call), the one other way std gives a thread to read a descriptor. `/fb` stays raw so
  that its writes are among `main`'s own calls, in `Ran`.
- The boot half of a session-level contract (repair before anything else) would put `run` itself
  under an `ensures io`; `run` calls `session`, whose threads' calls (`StdinSession`, the `/kbd`
  `File`) belong to other sessions of the I/O model, so `Own` can't be carried across that call as
  it stands. Not attempted. `serve`'s `Served` does not carry the journal's `OnDisk` either: it
  gives each command's `Ran`, and `ran-disk` takes the disk from one to the next.
