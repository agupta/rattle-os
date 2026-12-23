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
  "Memory use" below: this matters a lot for a kernel without demand paging.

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
| `File` | `openat` (257), `read`, `write`, `close` (3), `fstat` (5), `lseek` (8), `pread64`/`pwrite64`, `preadv`/`pwritev`/`preadv2`/`pwritev2`, `fsync`, `fdatasync`, `statx`, ... |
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

### What the nucleus implements

`write`, `writev`, `pwritev2` (at the cursor only), on descriptors 1 and 2,
to the serial port; `mmap`, `munmap`, `mremap`, `madvise`; `rt_sigaction` and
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

The nucleus allocates every mapping and the whole `memsz` eagerly from
physical memory, zeroed and physically contiguous. A default Rattle
executable therefore needs more than 256 MiB of contiguous RAM to load, and
its heap's habits would use far more RAM than on Linux. Options are in the
report; the most direct is demand-zero paging in the nucleus (one shared page
table, still ring 0, regions backed on first touch).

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
