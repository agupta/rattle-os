# Rules for every implementing agent

You work only in your own git worktree and branch. Sibling agents work in other worktrees at the
same time: never touch them or the main tree `/home/anish/code/rattle-os`.

## Read first
1. `/home/anish/code/rattle/skills/rattle/SKILL.md`, `/home/anish/code/rattle/skills/antt/SKILL.md`,
   and `/home/anish/code/rattle/rattle/docs/GUIDE.md` as needed (`/home/anish/code/rattle` is a
   read-only clone of the language repo).
2. `docs/ARCHITECTURE.md`, `docs/RATTLE_NOTES.md` (tips from earlier agents; they save hours),
   your section of `docs/STAGE5.md`, and the READMEs and specs of the crates you depend on.

## Building
- The Rattle toolchain is not on this machine. From your worktree: `tools/rbuild run
  //X:X.dev -- --only PREFIX` to iterate on proofs, `tools/rbuild build //X/...` for the verdict,
  `tools/rbuild test //X:all` for tests, `tools/rbuild fetch //pkg:name OUT` to copy a binary back.
- Never run Bazel here. The build host `agni-dev` is shared and under heavy load from other
  people: use only `tools/rbuild` (and plain `ssh agni-dev` to read files under
  `~/code/rattle-os-wt/<your worktree>/`); change nothing else there; do not raise `--jobs`.
- This machine has under 8 GiB RAM. QEMU only through `make test` / `tests/*.sh` / the Python
  rigs, or with `-m 256M` under `timeout`; never leave one running. `make test` needs the
  binaries in `build/`. Stop only processes you started, by pid. Install no system packages.
- One QEMU at a time on the whole machine, by a lock, not by looking: every QEMU runs under
  `flock` on `/tmp/rattle-os-qemu.lock` (`tests/qlock.sh`; `tests/run.sh`, the shell rigs, the
  Python rigs through `tests/qemulock.py` and `make run` take it themselves), so runs from
  several worktrees queue. This replaces "check `pgrep qemu-system` first". A QEMU you start by
  hand goes under it too: `sh tests/qlock.sh timeout 120 qemu-system-x86_64 -m 256M ...` (the
  timeout then counts from when the lock is held). A new rig takes the lock for its whole QEMU
  session (all boots that share a disk image or host ports) and gets host ports from the OS
  (bind to port 0, `tests/qemulock.py`), never fixed ones; a port a guest program has compiled
  in stays as it is, and the rig maps it to its free host port (`tests/fetch.py`'s `relay`
  with `ports`). A waiting run prints `qlock: waiting for ...` on stderr; that is normal.
- Temp files: `/tmp/claude-1000/s/640752285673/scratchpad/<your branch>/`.

## Non-negotiable
- No `unsafe`, axioms, `proved = False`, `--unproved`/`unproved`, or `#[unconfined]` to dodge a
  proof. Never weaken a contract from the interface to make it provable: prove the strongest
  statement you can and say exactly what is missing and why.
- Other crates: additions only (new lemmas, new functions); their builds and tests must still pass.
- The nucleus (`nucleus/`, ≤ 1,500 lines in total) changes only if your brief says so.
- Specs are what gets reviewed hardest: write them so a reader can check them against intent (or
  the RFC) without reading the code, and make sure no theorem is vacuous.
- Mutation checks: for each main theorem, break the code in a small way and confirm the build
  FAILS; restore. Report each, and any the proofs did not catch.
- Write the crate's `README.md`: API; what is proved (clause and lemma names); what is only
  tested; what is not established. Append reusable tips to `docs/RATTLE_NOTES.md`.
- Commit on your branch in small commits, each message ending with the line
  `Claude-Session: https://claude.ai/code/session_01MLK79AVdgB8uatTBLFjSk1`
  Do not push. Send no personal or project details to outside services.

## Final report
Plainly: what is built; proved vs only tested vs not established; the exact final commands and
their results (build exit status, test tallies); mutation checks; anything unfinished or weaker
than the interface. Never describe unproved, failing or skipped things as done.
