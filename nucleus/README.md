# nucleus

The unverified boot nucleus (C and assembly, at most 1,500 lines): boot, programs loaded from
multiboot modules, preemptive threads on every CPU, the Linux system calls of
docs/RUNTIME_ABI.md, and the devices of docs/STAGE3.md and STAGE5.md. The comments in
`kernel.c` describe each part; this file keeps reasoning that does not fit there.

## Interrupts at start-up, and the smp4_multi hang (wave 74)

`tests/all.sh`'s `smp4_multi` (hello, memory, threads and preempt on 4 CPUs) timed out twice in
about 310 runs on master with the wave-67 nucleus (the IntelliMouse knock in `devices_init`,
`mouse_byte`): `preempt.elf` never finished after the other three had. Wave 74 could not
reproduce it: 900 runs of the same boot (300 on a quiet host, 300 with three busy loops beside
it, 300 with four busy loops and no QEMU monitor or gdb stub, which is exactly `tests/run.sh`'s
command), with a capture of the CPUs' registers, LAPICs and PICs (QEMU's monitor) ready
for a run still going after 45 s. None hung. So the paths named as suspects were reviewed
by reading:

- **A byte left in the i8042 output buffer before the PIC is set up.** This one is real, but it
  cannot stop `preempt`. The knock waits for each answer for a bounded time. If an answer
  arrives late, or a byte arrives after the "drop stale bytes" loop (QEMU's i8042 can hand over
  queued bytes one at a time), the byte is still in the output buffer when `kmain` programs the
  PICs. The i8042 then holds IRQ 1 or 12 high. ICW1 resets the 8259, which clears its
  edge-triggered request bits and its record of the line's level, so it sees no rising edge
  while the line stays high. The byte is never read, and the shared output buffer keeps every
  later keyboard and mouse byte out: input is dead for the whole boot. **Fixed**: `kmain`
  empties the i8042 right after the PICs are programmed, with interrupts still off. The line
  drops, and the next byte gives a new edge. A byte dropped there is an answer to the knock,
  or a key pressed before any program could read it.
- **An interrupt between `devices_init` and the PIC remap, on the BIOS's vectors.** Not
  possible: CPU 0 runs with IF clear from `boot.S`'s `cli` until `begin` first enters a task
  (`rflags` 0x202), which is after the remap. Nothing in `kmain` sets IF, and requests latched
  before the remap are dropped by the ICW1 reset.
- **A LAPIC timer never armed, or its EOI skipped.** Each AP arms its periodic timer in
  `ap_main` before it joins. Vectors 40–46 are acknowledged first thing in `trap`, before the
  lock and before any task switch. The spurious vector 47 is correctly not acknowledged.
  Vectors 32–39 and 48–55 (the 8259's) get no LAPIC EOI. Those arrive only as ExtINT through
  CPU 0's LINT0, which sets no LAPIC in-service bit. The IOAPIC's pins all stay masked (seen in
  the captures) and the APs' LINT0 is masked, so no LAPIC-delivered interrupt on those vectors
  can leave a class-2 or class-3 in-service bit that would block the timer. CPU 0 has no LAPIC
  timer (it is measured masked, then left masked); its slices come from the PIT on IRQ 0, which
  `trap` acknowledges before anything can switch tasks.
- **A lost wake-up in `kick`/`schedule`.** `kick` runs after every system call and every 8259
  interrupt, so a futex wake (`preempt`'s spinners waking its main thread) sends WAKE_VECTOR to
  the idle CPUs. Even if one were lost, an idle AP's own timer runs `schedule` once a slice,
  and `schedule` takes any READY task. A missed kick costs at most one slice (10 ms), never
  liveness. A futex wait compares the word under the lock that a wake also takes, so the wait
  and the wake are ordered.
- **The spurious paths.** LAPIC vector 47 takes the lock, runs `schedule` only if the CPU was
  idle, and sends no EOI, as the SDM requires. An 8259 spurious IRQ 7 (vector 39) or IRQ 15
  (vector 55) goes through `irq`, which sends the master a non-specific EOI (and the slave one
  for 55). Interrupts are off for the whole handler, so the master's in-service register is
  empty then, apart from the cascade bit a slave spurious set. The EOI is harmless, or exactly
  right.

The `preempt` program has to make progress as long as some CPU takes timer interrupts and
takes the lock: two spinners on different CPUs need no preemption at all, and on one CPU they
need that CPU's (or an idle CPU's) timer. Nothing found here removes the timers of all four
CPUs, and no unbounded wait under the lock (`shootdown`'s wait for `seen`, the ICR busy waits,
`putc`) can happen after `threads.elf`'s exit message, which is printed after its shootdown. The
remaining explanations are a fault outside the nucleus (QEMU's multi-threaded TCG under a busy
host) or a path not yet found. If it shows again, `tests/run.sh` with
`QARGS="-gdb unix:SOCKET,server,nowait"` lets a stuck boot be read with gdb: `info threads`,
and with `kernel.c` compiled again with `-g` (the same code; give gdb that ELF) the `tasks`
and `cpus` tables, `big` and `ticks`. That is how the `wheel` test's rare timeout was found to be
a packet QEMU dropped, not a nucleus fault (`tests/qmp.py`).
