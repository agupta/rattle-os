# Contributing

Patches are welcome: new features, stronger theorems, bug reports with a page that renders wrong.
This file is the short version of how the tree works.

## Get it running

`README.md` has both paths: `make prebuilt && make desktop` to run a released image with only
QEMU, and the full build with the Rattle toolchain, which you need to change anything under
`system/`. The nucleus (`nucleus/`, C and assembly) and the test rigs (`tests/`, Python and
shell) need only `gcc`, Python 3 and QEMU.

## How a crate is laid out

Everything above the nucleus is a crate under `system/<name>/`:

| | |
|---|---|
| `src/` | the code (`.rt`) |
| `specs/` | what the code is supposed to do, as AnTT definitions the contracts refer to |
| `lemmas/`, `proofs/` | facts about the specs, and the proofs the checker accepts |
| `README.md` | the interface, **what is proved, what is only tested and what is missing** |
| `BUILD.bazel` | the targets: the crate, its `.dev` target, its tests |

Start with the README of the crate you want to touch. Most of them end with a section named
"What is not established" (or "not proved", or "missing"): those lists are the honest to-do list
of this project, and the best place to find something to work on. `docs/ARCHITECTURE.md` says how
the crates fit together and `docs/RATTLE_NOTES.md` is a long notebook of Rattle and AnTT proof
techniques that came up while writing them; searching it for your error message often pays.

## The working loop

```sh
tools/rbuild run //html:html.dev -- --only PREFIX   # check only the goals whose names start with PREFIX
tools/rbuild build //html/...                       # the verdict: the crate, every proof
tools/rbuild test //html:all                        # its unit tests
make test                                           # everything, end to end, in QEMU
```

`make test` boots the OS many times and takes a while; `tests/all.sh` lists the rigs if you want
to run one. Every QEMU started by the rigs takes a machine-wide lock (`tests/qlock.sh`), so two
test runs on one machine queue instead of fighting over ports and memory.

## What a change has to meet

- **No `unsafe`, no axioms, no unproved items** in `system/`. If something cannot be proved yet,
  leave it out of the contract and say so in the crate's README rather than assuming it.
- **Do not weaken an existing contract** to make a change go through. If a contract is wrong,
  say why in the pull request.
- **Keep the README's ledger true.** If you add a feature, say which parts are proved and which
  are only tested. If you prove something that was only tested, move it.
- **A spec is only as good as its agreement with the standard.** For anything that parses or
  renders, add a test against an independent implementation (the rigs compare with Chrome, Node
  and other reference implementations) as well as the proof.
- **Try to break your own proof.** The convention here is a mutation check: change the code (or
  the spec) in a way that should be wrong, confirm the build fails, change it back. Mention what
  you tried.
- The nucleus stays small (under 1,500 lines) and changes rarely.

## Reporting a page that renders wrong

The most useful bug report is the smallest HTML/CSS/JS file that shows the difference, plus what
Chrome draws for it. `tests/web.py` and `tests/gweb.py` show how local pages are served to the
browser under test.
