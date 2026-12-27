# rattle-os

rattle-os is an operating system built from scratch for x86-64. It runs in QEMU
and includes a scheduler, persistent storage, a TCP/IP stack, a window manager,
a shell, a text editor and a web browser.

The system services and applications are written in [Rattle](https://github.com/anthropics/rattle),
a Rust-like language that checks proofs about the code at build time. They run
together as one executable on a small kernel written in C and assembly.

![The rattle-os desktop with Hacker News open over HTTPS, a file list and a terminal](docs/img/desktop-hn.png)

## Run it

On x86-64 Linux, install QEMU with GTK display support, `make`, `gcc`, Python 3 and `curl`.
You can boot the [latest release](https://github.com/agupta/rattle-os/releases/latest)
without installing Rattle.

```sh
make prebuilt
make desktop
```

Press **F3** to edit `notes.txt` and **Ctrl-S** to save it. Open a terminal with
**F1** and run `cat notes.txt` to read it back. **F4** opens the file list and
**Alt-Tab** switches windows. Files persist in `build/desktop-disk.img` between boots.

Press **F5** for the graphical browser and **g** to enter a URL.
For VNC, run `make desktop SCREEN=vnc=:1`.

![The terminal showing the contents of notes.txt and the file manager listing a newly saved file](docs/img/desktop.png)

## How the system fits together

The [nucleus](nucleus/README.md) boots the machine, schedules threads across CPUs
and handles interrupts and device access. It implements the subset of Linux
system calls that the Rattle runtime uses.

Rattle checks one executable at a time. Linking the services and applications
into [one system image](docs/ARCHITECTURE.md) lets the checker use a service's
contracts when checking the code that calls it. Installing an application means
rebuilding the image.

| Component | What it does |
| --- | --- |
| [Scheduler](system/sched/README.md) | Runs async tasks on a pool of worker threads. |
| [Channels](system/chan/README.md) and [capabilities](system/cap/README.md) | Move values between tasks and track rights to objects. |
| [Storage](system/store/README.md) | Stores objects by content hash in an append-only log. The [shell](system/image/README.md) and editor share a directory of named files. |
| [Networking](system/stack/README.md) | Handles IPv4, UDP and TCP. Higher layers provide DNS, HTTP/1.1, TLS 1.3 and certificate validation. |
| [Desktop](system/desktop/README.md) | Manages windows, keyboard and mouse input, and the framebuffer. Hosts the terminal, file list, editor and browsers. |
| [Web browser](system/browse/README.md) | Parses HTML and CSS, lays out pages, renders fonts and images, and runs JavaScript with DOM events. |

## What the proofs cover

The proofs relate code to specifications written in AnTT. A few examples from
different parts of the system:

- **Scheduling** — in a queue of *n* tasks, the round-robin scheduler returns
  each task within *n* calls to `next`. The [proof](system/sched/lemmas/Waiting.antt)
  covers the queue. It gives no timing bound for execution on worker threads.
- **Access control** — a capability derived from another can only carry rights
  held by its parent. Revoking a capability invalidates its descendants.
- **Storage** — if the log ends partway through a record, recovery returns the
  state before that record was appended.
- **Browser** — the [navigation code](system/nav/README.md) tracks whether the
  server was authenticated for the page's host. The [compositor](system/browse/proofs/Chrome.antt)
  draws the padlock based on that flag and keeps page pixels out of the address bar.

The proofs rely on the nucleus implementing the runtime interface correctly.
The nucleus, hardware, QEMU and Rattle toolchain are outside their scope.
Each crate's README describes the properties it proves and the behavior it tests.

## Current limits

The system targets QEMU on x86-64. Many sites still render poorly. CSS Grid,
transforms, canvas, audio and video
are missing. In a [run against 18 public pages](docs/REALWEB.md), a Wikipedia
article exhausted the guest's 256 MiB of memory. The report includes
[small HTML reproductions](tests/realweb/) for layout and scripting bugs.

## Build from source

1. Check out [Rattle](https://github.com/anthropics/rattle) at the commit in
   [tools/rattle-version](tools/rattle-version) and [build its compiler](https://github.com/anthropics/rattle/tree/main/rattle#readme).
   The Rattle authors estimate four to six hours and 32 GiB of RAM for the bootstrap.
2. Install [Bazelisk](https://bazel.build/install/bazelisk) as `bazel`.
3. Set `RATTLE_HOME` to the root of the Rattle checkout and build the desktop.

```sh
export RATTLE_HOME=~/rattle
make build/desktop.elf
make desktop
```

The build stops if a proof fails. Run `make test` for the end-to-end tests in QEMU.
To work on one crate, use [tools/rbuild](tools/rbuild) from the repository root.

```sh
tools/rbuild build //html/...
tools/rbuild test //html:all
```

## Contributing

The [contribution guide](CONTRIBUTING.md) covers the build and test workflow.
Under `system/<crate>/`, you'll find the implementation in `src/`, the
specifications in `specs/` and the proofs in `lemmas/` and `proofs/`.

I used Claude agents to plan and implement the system, write proofs and review
changes. The [development plan](docs/STAGE5.md) and [proof notes](docs/RATTLE_NOTES.md)
record the work.

## Licence

Copyright 2026 Anish Gupta. The code is under the [Apache License 2.0](LICENSE).
The bundled [DejaVu fonts](system/font/data/LICENSE) and [Brotli dictionary](system/brotli/LICENSE-dictionary)
have their own licences.
