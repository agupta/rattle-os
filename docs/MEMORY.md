# Memory in the nucleus

All programs and the nucleus share one address space and run in ring 0.
Isolation comes from Rattle's proofs, not from page tables. The address
space is still virtual, so that programs can reserve far more than they
touch, as Rattle's runtime and heap expect (`docs/RUNTIME_ABI.md`, "Memory
use").

## Layout

| Virtual range | What | Mapping |
|---------------|------|---------|
| `0` – `4 GiB` | The nucleus (loaded at 1 MiB), its stacks and tables, multiboot modules, every physical frame, the LAPIC at `0xFEE00000` | Identity, 2 MiB pages built by `boot.S`; the first 2 MiB use 4 KiB pages so that page 0 can be absent |
| `4 GiB` – `1 TiB` | Nothing | Absent |
| `1 TiB` – `127 TiB` (`VBASE`, `VTOP`) | Programs: images, `mmap`s, stacks | 4 KiB pages, made on first touch |
| `127 TiB` – `128 TiB` | Nothing | Absent |

Program images and ordinary `mmap`s are placed as low as they fit, from
1 TiB up. Main stacks and `MAP_STACK` mappings are placed as high as they
fit, below 127 TiB. Rattle's `mremap` routine only tries mappings below the
caller's stack (`runtime/src/pages.rt`, `remap`), as on Linux, so this order
matters. A mapping whose size is a multiple of 2 MiB starts on a 2 MiB
boundary, which Rattle's heap wants.

There is one page table (`pml4` in `boot.S`), shared by every CPU and never
switched. A context switch does not touch CR3.

## Frames

There is one byte per 4 KiB frame (`used`), built from the multiboot memory
map. Everything below the end of the nucleus image and the modules stays
reserved. A frame is zeroed when it is handed out. Only frames below 4 GiB
are used, because the nucleus reaches frames through the identity map; RAM
above 4 GiB is ignored. Supporting it would mean a larger identity map with
1 GiB pages and more `used` bytes; it was left out because QEMU at 256M never
has any.

Page-table pages for the program range come from the same frames. They are
never freed; the program range reuses addresses, so they are reused too.

## Reservations

A sorted array (`res`, at most 4096 entries) records each reserved range
and the process that owns it. Loading a program reserves its whole image
(`memsz`) and an 8 MiB + 64 KiB main stack. `mmap` reserves. `munmap`,
`mremap` and process exit shrink, split or remove reservations. A page
holds a frame only if some reservation covers it.

- **First touch.** A page fault (not a protection fault) at an address in a
  reservation of the faulting thread's process gets a zeroed frame, and the
  instruction runs again. Any other page fault is a program fault (SIGSEGV,
  status 139), including address 0.
- **Out of memory.** If no frame is left for that touch, the process is
  killed ("out of memory: process N (name) killed", status 137, as SIGKILL)
  and its memory is freed. Other programs go on.
- **ELF images.** The bytes from the file (`filesz`) are copied in at load
  time, which backs those pages. The rest of each segment, including `.bss`,
  is backed on touch. The top of the main stack is backed at load time for
  `argv` and the auxiliary vector.
- **The nucleus's own accesses.** Each system call backs every program
  buffer it is about to use before it uses it (`TOUCH` in `kernel.c`), with
  the same rules as a touch. So the nucleus never takes a page fault on
  program memory: a pointer outside the caller's reservations returns
  `-EFAULT`, and running out of memory kills the process. This was simpler
  than backing pages from the page-fault handler in ring 0, because a fault
  in the middle of a system call that runs out of memory could not end the
  process without unwinding the nucleus. A page fault in nucleus code is
  therefore a nucleus bug and halts the machine. `clone` touches no program
  memory.
- **`munmap`** frees the frames in the range and removes it from the caller's
  reservations, splitting one if needed. Pages that belong to other processes
  are left alone.
- **`madvise(MADV_DONTNEED)`** frees the frames but keeps the reservation, so
  the next touch reads zeros. Huge-page advice is accepted and ignored.
- **`mremap`** works within one reservation, as Linux works within one
  mapping. Shrinking frees the tail. Growing extends the reservation in place
  if the space after it is free (the new pages are untouched), or with
  `MREMAP_MAYMOVE` reserves a new range and moves the page-table entries,
  not the bytes.
- **Process exit** frees every reservation and frame of the process, once
  none of its threads is still running on another CPU.

## TLB shootdown

Whenever the nucleus clears or moves page-table entries it bumps a
generation counter, reloads CR3 and sends an IPI (vector 41) to every other
running CPU. Each CPU records the generation it has flushed. The call does
not return until every running CPU has flushed, so once `munmap` or
`madvise` returns no CPU can still reach the old frame. A frame is handed
out again only after that.

The initiator holds the nucleus lock while it waits, and a CPU waiting for
that lock has interrupts off and cannot take the IPI. So `lock()` also
flushes while it spins. A CPU counts as running from the moment it enters
the scheduler; it reloads CR3 then, under the lock. `tests/shoot.c` shows
that after the call returns, a thread on another CPU that was spinning on
the page sees the change on its next read. Without the IPI it went on
reading the old frame for thousands of iterations.

## Waking idle CPUs

After a system call or a timer tick that leaves a task ready, the nucleus
sends a wake IPI (vector 42) to each idle CPU. Before, an idle CPU other
than CPU 0 noticed new work only at its next 10 ms time slice.
