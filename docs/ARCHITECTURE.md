# Architecture

## What Rattle can prove, and what follows from it

Rattle's theorem covers one process: a static, position-independent x86-64 executable against a model
of the Linux system-call interface. Nothing is proved across two executables. Three decisions follow.

1. **The system is one verified image.** `cap`, `chan`, `sched`, `store`, the drivers' logic and every
   application are Rattle crates linked into a single executable, `system`. The compiler then composes
   their contracts, and one verdict covers all of it. Installing an application means rebuilding and
   re-verifying the image. Loading separately built programs is a later stage, and needs a theorem
   that Rattle doesn't have yet.
2. **The nucleus is the model's other side.** It is the unverified base (`nucleus/`, C and assembly,
   under 1,500 lines) and implements only the system calls that Rattle's runtime makes
   (`docs/RUNTIME_ABI.md` on the `nucleus` branch). Every behaviour it has must be one the model allows.
3. **Privileged work stays in the nucleus.** A verified program may only run instructions the user-mode
   model covers, so port I/O, MMIO and interrupts are reached through file descriptors that the nucleus
   serves. Device protocol logic (parsing, queues, state machines) lives in Rattle.

## Authority

Types are linear by default in Rattle, so a capability is a value: a type whose constructor is private
to `cap`. Code can use a device, a channel end or a store root only if it was passed one. There is no
global namespace, no user identity and no ambient call that returns authority. `system`'s `main`
receives the root capabilities and hands out narrower ones.

## Concurrency

The nucleus schedules threads (preemptive, round-robin, all cores). Inside the image, `sched` runs
`async` tasks on a pool of those threads. Locks are `Mutex<T, Leveled>` so that deadlock freedom is
proved; level numbers are assigned in `docs/STAGE2.md`.

## Rules for every crate

- `#![targets("x86_64-linux")]`; no `proved = False`, `unproved`, or `axioms` beyond what is listed for it.
- A contract is never weakened to get a pass. An unprovable claim is reported with its open goal.
- Each public function's contract covers every case of its result and new state; break the body once
  on purpose and confirm the build refuses it.
- Prefer indices, slices and library collections over raw pointers.
