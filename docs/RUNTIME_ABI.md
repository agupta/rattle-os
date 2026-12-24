# What a Rattle executable expects of the kernel

This is what the nucleus has to provide so that executables emitted by
Rattle's compiler run as their proofs assume. It was read from the Rattle
sources in `/home/anish/code/rattle/rattle` (paths below are relative to
that directory). No Rattle compiler was available to build and run a real
executable, so everything here comes from reading source and docs; places
where that was not enough are marked **Unknown**.

The short version:

- Executables are **static PIEs** (`ET_DYN` with `DF_1_PIE`, no interpreter)
  that **relocate themselves**. Any number can be loaded at different
  addresses in one address space.
- Thread locals are reached through **`r14`**, not FS. The stack limit is in
  **`r15`** and checked in software. **No `arch_prctl`**, no TLS segment.
- **No vDSO is needed.** Without `AT_SYSINFO_EHDR` in the auxiliary vector,
  `clock_gettime` falls back to the system call.
- The kernel must give **x86-64-v3** (AVX2 etc.) with AVX state enabled in
  XCR0, and AVX-512 too for programs built with `--processor x86-64-v4+...`.
- Every executable has a **256 MiB `.bss` by default** (the table space), and
  the heap and stack assume **memory is committed lazily**, as on Linux. See
  "Memory use" below. The nucleus therefore pages on demand (`docs/MEMORY.md`).

## The executable

Written by `compiler/backend/link/src/elf.rt` (`write`, whose contract is
`IsStaticPie`):

| Item | Value |
|------|-------|
| `e_type` | `ET_DYN` (3), `e_machine` 62 |
| Segments | `PT_PHDR`; three `PT_LOAD`: R (headers page, `.rela.dyn`, `.rodata`), R+X (`.text`), R+W (`.data`, `.bss`, shortcuts, thread locals; `memsz > filesz`); `PT_DYNAMIC`; `PT_GNU_STACK` (RW, not executable); `PT_NOTE` (build id) |
| Not present | `PT_INTERP`, `PT_TLS` |
| Addresses | Virtual addresses start at 0 (the first page holds the ELF header). The marker `LoadAddress` is 0 (`link/src/layout.rt:156`) |
| Alignment | The first `PT_LOAD`'s `p_align` is the largest alignment of any item, at least a page (`link/src/section.rt`, `Sizes::align`). It can exceed 4 KiB if a thread local is aligned more than a page. The loader must honour it |
| Relocation | `.rela.dyn` has only `R_X86_64_RELATIVE` entries (`write_pointer_entry`). The **start code applies them itself** (`runtime/src/thread.rt`, `fill_in_pointers`, using RIP-relative addresses of `PointersStart`/`PointersEnd` and `LoadAddress`). The kernel only has to copy the segments to any suitably aligned base and zero the rest of `memsz` |
| Entry | `_start` (`runtime/src/lib.rt`, `Runtime::Start`) |

`docs/THREAT_MODEL_DETAILS.md` ("The machine") says "the kernel starts the
file itself, as nothing is proved of the dynamic table that another loader
would read": the dynamic table exists only so tools recognise a PIE.

So executables are **position independent**, and several can share one
address space. The nucleus loads each at an address from its page allocator.

## Start-up state

From `runtime/src/thread.rt` (`start`, `run_program`, `run_main`),
`runtime/src/launch.rt` and `runtime/src/inputs.rt`.

**Registers.** Only `rsp` is read at entry. `rdx` (the atexit pointer on
Linux) is ignored. The start code sets `rbp = 0`, `r14 = 0` and
`r15 = stack limit` itself before `main`.

**Stack.** `rsp` points at `argc`, then the `argv` pointers and a null, the
`envp` pointers and a null, then the auxiliary vector, as Linux lays it out.
The start code finds the top of the stack from the strings (`find_top`):

1. the highest `argv` pointer, skip its string: end of arguments;
2. the highest of that and the `envp` pointers, skip its string: end of
   environment (with no environment, that is the last argument again);
3. **skip one more string: the program's path**, which Linux puts right
   after the last environment (or argument) string;
4. add 9216 (`BYTES_ABOVE_PATH`), round down to a page: `rbp`, "an address at
   or above the top of the stack".

So the kernel must put `argv[0]` (if there are no variables, the last string)
and then the path string, contiguously, near the top of the initial stack.
With `argc == 0` the code would read a string at address 0, so `argc >= 1`
is required in practice. `argv`, `envp` and the strings stay where the kernel
put them; `std::env` reads them there through `_input_bounds`.

**Auxiliary vector.** Only `AT_SYSINFO_EHDR` (33) is read, and only if the
program reads a clock (`runtime/src/vdso.rt`, `find_library`). If it is
absent, the clock routine uses the `clock_gettime` system call. Nothing else
in the auxiliary vector is read (no `AT_RANDOM`, `AT_PHDR`, `AT_HWCAP`). The
nucleus passes `AT_PAGESZ` and `AT_NULL`.

**Claiming the main stack** (`launch.rt`, `ask_for_memory`, `pick_most`,
`ask_for_limit`, `pick_sizes`, `claim_stack`, `probe`):

1. `sysinfo(buf)` into the settings static; reads `totalram` (offset 32) and
   `totalswap` (offset 64), treated as bytes (`mem_unit` is ignored).
2. `getrlimit(RLIMIT_STACK, buf)`; if it fails, the default (8 MiB,
   `limits::DEFAULT_STACK_BYTES`, or `--stack-size`) is used.
3. size = min(limit, max(default, ram + swap), ~21 TiB).
4. Probe: `rt_sigprocmask(3 /* invalid how */, set = rbp - size, NULL, 8)`.
   Linux reads `*set` first (growing the stack to it, or failing with
   `EFAULT`) and only then rejects `how` with `EINVAL`. **The start code
   treats `-EINVAL` as "this much stack is mine"** and anything else as "try
   half the size, at most the default". It aborts (as a stack overflow) if
   the size leaves no room below `rsp`.
5. The main thread's stack is then `[rbp - size + 4096, rsp)`. It is touched
   on demand, never all at once.

The same size (capped by the default when `ulimit -s` exceeds memory) is used
for every spawned thread that does not name a size.

Then `rt_sigaction(SIGPIPE, {SIG_IGN}, NULL, 8)` (`ignore_broken_pipes`), the
tables are built, `main()` is called and its `u8` result goes to
`exit_group`.

**Initial CPU state.** Not stated anywhere; the code assumes what Linux gives:
DF clear, MXCSR and x87 control word at their defaults (`0x1F80`, `0x37F`),
AVX state usable. **Unknown** whether anything depends on the initial
contents of vector registers (Linux zeroes them).

## Threads and thread locals

`runtime/src/thread.rt` (`spawn`, `find_region`, `run_child`, `end_child`,
`find_thread_pointer`) and `runtime/src/slots.rt`:

- A thread's region is one `mmap(NULL, size, PROT_READ|PROT_WRITE,
  MAP_PRIVATE|MAP_ANONYMOUS|MAP_STACK, -1, 0)`: `reserve` bytes for code that
  doesn't check the limit, the stack, and the thread locals at the top.
- `clone(flags = 0x50f00, newsp, ...)`: `CLONE_VM | CLONE_FS | CLONE_FILES |
  CLONE_SIGHAND | CLONE_THREAD | CLONE_SYSVSEM`. **No `CLONE_SETTLS`, no
  `CLONE_CHILD_CLEARTID`, no `CLONE_PARENT_SETTID`.** The child must get
  every register as the parent had it (it uses `rdx`, `rsi`, `r8`, `r9`)
  except `rax = 0` and `rsp = newsp`.
- The thread pointer is **`r14`**: the distance from a thread local's symbol
  to this thread's copy (`find_thread_pointer`). The main thread uses the
  executable's own copy (`r14 = 0`). **FS and GS are never used**, so
  `arch_prctl` and `set_tid_address` are not needed.
- Stack limits are checked in code against `r15`; there are no guard pages to
  provide. Stack overflow ends in `int3; ud2` (`breakpoint`).
- When a thread's entry returns it either leaves its region in one of two
  slots for reuse or **unmaps the region it is running on and then calls
  `exit(0)` without touching the stack** (`end_child`). So the kernel must not
  use the user stack for anything between those two calls: interrupts need
  their own stacks. (The comment says this is safe because no signal has a
  handler.)
- Joining is done by the library with futexes on ordinary memory.

## System calls

### Made by the runtime itself

From `runtime/src/linux.rt`, `pages.rt`, `futex.rt`, `thread.rt`,
`launch.rt`, `report.rt`. The kernel must provide all of these.

| Nr | Call | Arguments used | Notes |
|----|------|----------------|-------|
| 9 | `mmap` | `(0, size, PROT_READ\|PROT_WRITE, MAP_PRIVATE\|MAP_ANONYMOUS [\|MAP_STACK], -1, 0)` | Anonymous only. Size 0 becomes 1. Expects zeros. The heap expects a mapping whose size is a multiple of 2 MiB to start on a 2 MiB boundary as Linux 6.7+ does, else it maps 4 MiB and trims (`library/heap/README.md`, Limits) |
| 11 | `munmap` | any page range, including part of a mapping | The heap trims the ends of 4 MiB mappings |
| 25 | `mremap` | `(old, old_size, new_size, MREMAP_MAYMOVE)` | Only grows, never from size 0. Not attempted for mappings above the caller's `rsp` (the routine assumes mappings lie below the stack, as on Linux). Used by `Vec` growth (`THREAT_MODEL_DETAILS.md`) |
| 28 | `madvise` | `MADV_DONTNEED` (4), `MADV_HUGEPAGE` (14), `MADV_NOHUGEPAGE` (15) | `DONTNEED` comes just before `munmap` of 256 KiB or more; after each `mmap`: `HUGEPAGE` if the size is exactly 2 MiB, nothing if it is another multiple of 512 KiB, `NOHUGEPAGE` otherwise (`advise_on_huge_pages`). Failures are ignored |
| 13 | `rt_sigaction` | `(SIGPIPE, {SIG_IGN}, NULL, 8)` | Once at start-up |
| 14 | `rt_sigprocmask` | `(3, addr, NULL, 8)` | The stack probe above: must return `-EFAULT` for an address the process cannot read and `-EINVAL` for one it can |
| 24 | `sched_yield` | | A timed wait of 0 ns |
| 56 | `clone` | flags `0x50f00`, new stack | See above |
| 60 | `exit` | `0` | End of a spawned thread |
| 97 | `getrlimit` | `RLIMIT_STACK` (3) | |
| 99 | `sysinfo` | | `totalram`, `totalswap` |
| 202 | `futex` | `FUTEX_WAIT_PRIVATE` (128) with optional relative timeout; `FUTEX_WAKE_PRIVATE` (129) with count up to `0x7fffffff` | Results are not checked: a wait may return early |
| 228 | `clock_gettime` | | Only if the vDSO lookup failed or there is no vDSO |
| 231 | `exit_group` | `main`'s `u8` result | |
| 328 | `pwritev2` | `(2, iov, 1, -1, 0, 0)` | The panic report (`report.rt`): "a program can't make this form of `pwritev2`, so a trace or a filter can tell a report from its writes". Only in programs that can panic |

A panic then executes `ud2` (`Runtime::Panic`), which Linux turns into
`SIGILL`. Stack overflow is `int3`, `SIGTRAP`.

Every system call routine also zero-extends 32-bit arguments first (`lib.rt`,
`system_call`), "since a seccomp filter sees the upper half".

### Made by `std`, only if the program uses that part of `std`

A program may make any call in `runtime/src/calls.rt` (`CALLS`, about 330
named forms, generated from the logic's `allowed` list in
`logic/linux`). Only those a program uses get a routine
(`runtime/src/wanted.rt`). The ones `std` itself reaches for common features
(`library/std/src`):

| Feature | Calls |
|---------|-------|
| `print!`, stdout, stderr | `write` (1), `writev` (20) |
| stdin | `read` (0) |
| `File` | see "Calls on files" below |
| `Instant`, `SystemTime` | `clock_gettime` (228) with `CLOCK_MONOTONIC` (1) and `CLOCK_REALTIME` (0) (`time/clock.rt`) |
| `thread::sleep` | `nanosleep` (35) (`thread/sleeping.rt`) |
| `HashMap` random state, DNS ids | `getrandom` (318), flags 0 (`collections/hash_map/random_state.rt`) |
| `available_parallelism` | `sched_getaffinity` (204) |
| is-a-terminal | `ioctl(TCGETS)` (16) |
| `env::current_dir` | `getcwd` (79) |
| signals as files | `rt_sigprocmask` (`SIG_BLOCK`), `signalfd4` (289) |

**Unknown:** which of the ~330 forms real programs in the planned OS will
need. That depends on the programs; the nucleus only needs those its
programs use, and logs any other.

### Calls on files

Read from `library/std/src` (paths relative to it). A `File` is a descriptor; each
operation `std` offers on one makes exactly one call:

| Operation | Call | Where |
|-----------|------|-------|
| `File::open`, `File::create`, `OpenOptions::open` | `openat(AT_FDCWD, path, flags, mode)` (257); `AT_FDCWD` arrives zero-extended as `0xffffff9c` (`runtime/src/calls.rt`: `("openat", 257, 13)`, arguments 0, 2, 3 are `u32`). Flags are `0x80100` (`O_RDONLY\|O_NOCTTY\|O_CLOEXEC`) plus `O_WRONLY`/`O_RDWR`/`O_CREAT`/`O_TRUNC`/`O_EXCL`/`O_APPEND` and custom flags | `fs/file/calls.rt` (`open_with`), `fs/file.rt:28-39`, `fs/options.rt` (`flags_and_mode`) |
| `read` (also `Read for &File`, `read_to_end`) | `read` (0) | `fs/file/calls.rt` (`call_read`), `fs/file/shared.rt`, `io/filling.rt` |
| `write` | `write` (1) | `fs/file/calls.rt` (`call_write`) |
| `read_vectored`, `write_vectored` | `readv` (19), `writev` (20) | `fs/file/shared.rt:53,82` via `io/vectored.rt:112,132` |
| `metadata`, and the size hint of `fs::read`/`read_to_end` | `fstat` (5) | `fs/file/calls.rt` (`call_status`), `fs/file.rt:103`, `fs/system.rt:58` |
| `close`, drop | `close` (3) | `fs/file/calls.rt` (`call_close`), `fs/file.rt:313` |
| `sync_all`, `sync_data` | `fsync` (74), `fdatasync` (75) | `fs/file/other_calls.rt:28,42` |
| `set_len` | `ftruncate` (77) | `fs/file/other_calls.rt:56` |
| `seek`, `seek_to`, `seek_to_end`, `position`, and `read_to_end` first asks the position | `lseek` (8) | `fs/file/other_calls.rt:70`, `io/seek.rt:72`, `fs/system.rt` (`read_rest`) |
| `read_at`, `read_exact_at`, `write_at`, `write_all_at` | `pread64` (17), `pwrite64` (18) | `fs/file/other_calls.rt:88,106`, `fs/file/offsets.rt:110,123` |
| `read_entries` (directories) | `getdents64` (217) | `fs/file/other_calls.rt:123` |

Not made by any `File` method: `preadv`/`pwritev`/`preadv2`/`pwritev2` exist only as free
functions in `io/vectored.rt` (`read_vectored_at` and so on) that nothing in `std` calls;
`newfstatat` (`fs::metadata`, `fs/metadata.rt:67`; `fs/directory.rt:179`) and `statx`
(`fs/extended.rt:29`) take a path, not a `File`. Short counts are fine for `std`:
`read_exact_at` and `write_all_at` loop (`fs/file/offsets.rt`), as do `read_to_end` and
`write_all`. Stdin is `read(0, ...)` (`io/session.rt:131`).

### Files and devices in the nucleus

`docs/STAGE3.md` ("Device ABI") is the specification; this is what the nucleus does.

- **Descriptors** are per process, 16 each. 0 is console input (read only), 1 and 2 console
  output (write only), as at load. `openat` takes `AT_FDCWD` and exactly `/disk`, `/net` or
  `/net.mac` (anything else, or a device that is absent, is `ENOENT`), gives the lowest free
  descriptor (`EMFILE` past 16), and honours only the access mode: a write on a descriptor
  opened `O_RDONLY` is `EBADF`. `O_CREAT`, `O_TRUNC`, `O_EXCL`, `O_APPEND` are ignored, so
  `File::create("/disk")` opens the disk without truncating it. `/net.mac` is always read only.
- **Calls**: `read`, `write`, `readv`, `writev`, `pread64`, `pwrite64`, `lseek`, `fstat`,
  `close`, `fsync`, `fdatasync`, plus `ftruncate` (`EINVAL`: a device's size is fixed) and
  `getdents64` (`ENOTDIR`). `pread64`/`pwrite64`/`lseek` work on `/disk` and `/net.mac`;
  on the console and `/net` they are `ESPIPE`. `readv`/`writev` on anything but console
  output transfer only the first non-empty buffer (a short count), since each device
  transfer is one call. `fstat` gives `S_IFREG|0644` and the size for `/disk` and
  `/net.mac` (6), `S_IFCHR` for the console and `/net`.
- **Blocking.** A call that must wait (no console input, no received frame, the previous
  frame still being sent, the disk busy or its request in flight) puts the task to sleep
  with its `rip` moved back onto its `SYSCALL`, so that when a device interrupt wakes it
  it makes the same call again. Every device interrupt wakes every task waiting for I/O;
  each one checks again and sleeps again if it still has to. Other tasks and CPUs run
  meanwhile (`tests/spin.c` measures it).
- **Interrupts** go through the legacy 8259 PIC (master at vector 32, slave at 48), to CPU 0
  only; no IOAPIC. The PCI interrupt line comes from config space as SeaBIOS left it. The
  handler drains the UART, reads each virtio device's ISR status (which lowers the line),
  wakes the waiters and acknowledges the PIC.
- **Console input**: COM1 interrupts on received data; bytes go to a 4 KiB buffer, and
  bytes beyond it are dropped until a read takes some. `read` returns at once with what
  is buffered, up to its count, or sleeps if there is nothing.
- **`/disk`**: the first legacy virtio-blk device (PCI 1af4:1001) on bus 0. One request
  at a time through one 64 KiB bounce buffer: a call transfers at most up to the end of
  the aligned 64 KiB window its offset is in, so larger calls return short counts.
  A write that does not start and end on a sector boundary reads those sectors first and
  writes them back, all inside one call and with the device held, so two partial writes
  to one sector cannot lose each other. Every write call returns after the device has
  acknowledged it; `fsync`/`fdatasync` then send `VIRTIO_BLK_T_FLUSH` when the device
  offers `VIRTIO_BLK_F_FLUSH` (QEMU does), else return 0. A read at or past the end
  returns 0, a write starting there is `ENOSPC`, one crossing it is cut at the end. A
  device status other than OK is `EIO`. If the process whose call owns the device dies,
  its request is left to finish and the next caller frees the device.
- **`/net`**: the first legacy virtio-net device (1af4:1000). 256 receive buffers of
  2 KiB (fewer if its receive queue is shorter; QEMU's has 256); while all are full and unread the device drops frames, and the oldest frames are
  read first. A `read` returns one frame without the 10-byte virtio header, cut to the
  buffer. A `write` of at most 1514 bytes queues one frame (`EMSGSIZE` above) and returns
  once it is queued; one frame is in flight at a time. No checksum offload, no merged
  buffers. `/net.mac` reads as the 6 bytes of the device's MAC address.
- **Queues** may have up to 1024 entries (QEMU's legacy virtio-blk has 1024, virtio-net
  256); a device with larger queues is skipped and its paths are `ENOENT`.
- **Not handled**: a device that never answers leaves its callers asleep for ever (there
  is no timeout); no virtio feature beyond `FLUSH` and `MAC` is accepted; only the first
  device of each kind is used.

QEMU flags (`make run`, `tests/all.sh`): `-drive file=build/disk.img,format=raw,if=none,id=d0
-device virtio-blk-pci,drive=d0,disable-modern=on` and `-netdev user,id=n0 -device
virtio-net-pci,netdev=n0,disable-modern=on,romfile=` (`romfile=` skips the network boot
ROM, which nothing needs). `make run` creates a 64 MiB `build/disk.img` if there is none
(`DISK=` and `DISK_BYTES=` override); the serial console is the terminal, so typed bytes
reach fd 0. Tests pass `-nic none` so QEMU adds no default network card.

### What the nucleus implements

The file calls above (see "Files and devices in the nucleus"); `pwritev2`
at the position only (offset -1); `mmap`, `munmap`, `mremap`, `madvise` (reservations
backed on first touch, `docs/MEMORY.md`); `rt_sigaction` and
`rt_sigprocmask` (accepted, no signal is ever delivered; the probe works);
`getrlimit` (stack: 8 MiB); `sysinfo`; `sched_yield`; `nanosleep`; `futex`
(wait with timeout, wake); `clone` (exactly flags `0x50f00`); `exit`;
`exit_group`; `clock_gettime` (realtime, monotonic, monotonic raw, boottime);
`getrandom` (RDRAND); `getpid`; `gettid`. Anything else is logged and returns
`-ENOSYS`.

## CPU features

`docs/THREAT_MODEL_DETAILS.md` ("The machine"): "We assume an x86-64-v3
processor". A verdict for `--processor x86-64-v4+vbmi2+vnni+vpopcntdq` also
assumes AVX-512F/BW/CD/DQ/VL, VBMI, VBMI2, VNNI and VPOPCNTDQ, "and that
Linux enables them" (`compiler/backend/runtime/src/config.rt`,
`uses_avx512`). So the kernel must:

- set CR4.OSFXSR, CR4.OSXMMEXCPT, CR4.OSXSAVE and XCR0 = x87 | SSE | AVX
  (plus opmask, ZMM_Hi256, Hi16_ZMM for v4 programs);
- save and restore the full XSAVE state of each thread on every switch;
- not set CR4.TSD if the program reads a clock ("If the program reads a
  clock, `RDTSC` isn't turned off"; it is the vDSO that uses it).

The processor model covers Intel from Haswell and AMD from Zen, and excludes
FRED, SEV and TDX (`THREAT_MODEL_DETAILS.md`). QEMU TCG is not a processor the
model covers, which matters for proofs about timing-dependent behaviour only
in principle; the nucleus checks the v3 features at boot and halts if any is
missing.

## Signals

The proofs assume no signal arrives except a `SIGPIPE` that the program's own
call raises (and which it ignores), and those it subscribed to before
spawning a thread (`THREAT_MODEL_DETAILS.md`). The runtime installs no
handlers. A kernel that never delivers signals meets this. Death by a fault
(`SIGILL` from `ud2`, `SIGTRAP` from `int3`, `SIGSEGV`) ends the process.

## Memory use

These do not change the system call list, but they decide whether a kernel
without demand paging can run real Rattle programs:

- **Table space: 256 MiB of `.bss` per executable by default.** The settings
  static is `Contents::Zeroed(slots::END + tables, 8)` (`runtime/src/lib.rt`,
  `settings`), where `tables` defaults to `limits::DEFAULT_TABLE_SPACE_BYTES`
  = 256 MiB (`compiler/limits/src/lib.rt:129`). `docs/REFERENCE.md:446`: "An
  executable reserves 256 MiB of address space for the tables". It can be
  lowered with `--table-space BYTES`; the verdict then notes "the program may
  abort where it needs more" (`compiler/cli/rattle/src/proofs.rt`,
  `note_space`). On Linux untouched `.bss` costs nothing.
- **The main stack is claimed up to `RLIMIT_STACK`** (or memory + swap if that
  is unlimited) and touched on demand.
- **The heap expects lazy commit** (`library/heap/README.md`): 2 MiB segments,
  4 MiB mappings trimmed to 2 MiB, up to 64 empty segments (128 MiB) kept
  mapped, freed large blocks of up to 64 MiB kept for reuse (up to 880 MiB),
  "with huge pages, one touched byte may take 2 MiB".

The nucleus first allocated every mapping eagerly, so a default executable
could not even load in 256 MiB. It now reserves address space and gives a
page a zeroed frame on first touch, as Linux does; `docs/MEMORY.md`
describes how, and `tests/bigbss.c` loads a 256 MiB `.bss` at `-m 256M`.

## Process model

`x86-model/x86-user/docs/CLAIM.md` is the contract between the model of
x86-64 Linux and a real system: a run must be explained by the model's
`Initial` state, calls and world actions. The parts that bind the nucleus
most directly:

- **L9, L11, L12 (Kernel):** the kernel acts as Linux 6.18 intends
  (`THREAT_MODEL_DETAILS.md`: "Other releases differ, as in loading, signals
  and how threads end"); the vDSO, if mapped, is Linux's code.
- **L13 to L16 (Launch):** the stack is within its limit at start, the file is
  the one loaded, read whole.
- **L18 (Resources):** a page Linux touches for the process can be brought in
  or the process is killed from outside. Running out of memory may kill a
  program but must not corrupt it.
- **U-items:** nothing outside the process changes its memory, registers or
  stack limit (no debugger, no `/proc/pid/mem`).
- **Fairness (`CLAIM.md` "Fairness", `library/os/README.md`):** liveness
  results ("taking a lock with a level is total") assume a fair scheduler.
  Round-robin preemption gives that; a kernel that could starve a ready
  thread would void them.

**Unknown:** the model's full list of call semantics (`x86-model/x86-user`
Lean sources) was not read; only `CLAIM.md`. Whether the nucleus's
simplified calls (for example `futex` waking by slot order, not FIFO, or a
1 ms clock) stay inside what the model allows was judged from Linux's
documented behaviour, not checked against the model.
