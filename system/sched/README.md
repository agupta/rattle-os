# sched: task executor

Runs `async` tasks on worker threads. Two parts:

- `RunQueue` (`src/lib.rt`): the sequential core, round-robin over task ids, with a full functional
  contract and the bounded-waiting lemmas.
- `Executor` (`src/executor.rt`): polls `async` tasks on `workers` threads, with real wakers. All
  shared state is one `Mutex<State, Leveled>` at level 20.

`tools/rbuild build //sched` checks everything below that is called proved. It uses no axioms, no
`proved = False` and no `unproved` modules. `demo/` is a small binary that runs six tasks on four
workers; it runs on the nucleus (`-smp 4` and `-smp 1`).

## Proved

### RunQueue (every method `#[total]`)

Model: `List ℕ` (`impl Model for RunQueue`), with the type invariant `specs.nodup tasks ≡ true`. The
spec functions are in `specs/Queue.antt`.

| Method | Contract |
|---|---|
| `new()` | `result ≡ []` |
| `add(task)` | `self.new ≡ specs.add task self.old` (back of the queue if absent, unchanged if present); `specs.nodup self.new ≡ true` |
| `next()` | `result ≡ specs.head self.old`; `self.new ≡ specs.rotate self.old` (head moves to the back); `nodup` |
| `remove(task)` | `self.new ≡ specs.del task self.old`; `nodup` |
| `len()` | `result ≡ length self.now` |
| `contains(task)` | `result ≡ specs.mem task self.now` |

Bounded waiting (`lemmas/Waiting.antt`, importable as `Rattle.sched.specs.Lemmas.Waiting`):

- `bounded_waiting`: for `nodup q` and `get_elem? q k ≡ Some t`: `k < length q`, the `(k+1)`-th
  `next` returns `t` (`head (after_nexts k q) ≡ Some t`), and no earlier one does. So with `n` tasks
  none waits more than `n` calls.
- `bounded_waiting_with_updates`: the same with any `add`s and `remove`s in between
  (`specs.Op`, `specs.nth_result`): if `get_elem? q k ≡ Some t`, no `remove` before then takes `t` or
  a task ahead of it (`specs.Spares`), and the sequence has more than `k` `next`s, then the
  `(k+1)`-th `next` returns `t`.
- `queued_within`: every queued task has a position below `length q`.

### Executor

- **Memory safety and no undefined behaviour**: for every function, as for any proved crate. The
  crate has no `unsafe` and no raw pointers.
- **The lock is at level 20**: `Executor`'s invariant `ghost leveled: { shared ≡ Some 20 }`, set in
  `proofs/Invariants.antt`.
- **Deadlock freedom by lock level, for every critical section**: `add_task`, `wake_task`,
  `take_ready`, `put_back` and `finish` each take the one lock, run a `#[total]` method of `State`
  and unlock. Each is `total_if { MayLock shared.now this-call.lock_limit }` and
  `panics_only_if { ⊥ }`: it ends and never panics whenever its thread may take a level-20 lock.
  No lock is held while a task is polled, dropped or woken, or while a waker is made or dropped,
  since the lock is only ever taken inside these five functions. Taking the lock twice is refused.
- **`spawn` never panics, and ends** whenever the caller may take a level-20 lock:
  `total_if { MayLock (Some 20) this-call.lock_limit }`, `panics_only_if { ⊥ }`. `new` is `#[total]`.
- **How the ready set changes** (`State`'s private contracts; `ready` is the `RunQueue` of tasks that
  are woken and not polled since):
  - `take_ready` (`polls_woken`): the task it hands out to poll is the head of `ready`.
  - `put_back` (`requeues_only_if_notified`), run after a poll returns `Pending`: `ready` is unchanged,
    or the slot's `notified` flag was set (`specs.WasNotified`) and the id is added.
  - `wake` (`adds_only_id`): adds only its own id, or nothing (a stale generation).
  - `add` (`adds_one_id`) adds one id, for the new task; `finish` (`unwakes`) removes the finished id,
    and adds it back only when it gives the id to a new task from `overflow`.

## By construction, not by theorem

- **"A task that returns `Pending` is polled again only after its waker runs."** The per-step facts
  above are proved; joining them over the loop in `work` is not. The argument: a task is polled only
  when `take_ready` hands it out, as the head of `ready`, and removes its id. Its id gets back into
  `ready` only through `State::wake` (called only by its `TaskWaker`, and only with its current
  generation), or through `put_back` if `notified` is set. `take_ready` sets `notified` only for an id
  that it has just popped from `ready` (so a wake happened) while the task was out of its slot being
  polled by another worker. `add` and `finish` add ids only of new tasks. That `take_ready` sets
  `notified` only in that case is visible in its body but has no `ensures`. Stating it (that
  `WasNotified` of the new slots implies `WasNotified` of the old ones or that the id was the head of
  `ready`) leaves one goal about `set` through `deref_mut` on `Vec<Slot>`, which was not finished.
- **No lost wake-ups with several workers**: that is the job of the `notified` flag (above).
- **Ids**: a task's id is its slot index. Freed ids are reused, and each slot's `generation` (bumped
  by `finish`, with wrapping) makes a stale waker wake nothing. Generations would collide only after
  2^64 tasks in one slot. If all 2^32 - 1 ids are taken, a task waits in `overflow` for one.
- **Nothing is dropped under the lock.** `State::keep` moves a task it would overwrite into
  `overflow` rather than dropping it, since a task's drop may panic. By construction no slot is
  ever overwritten.
- `live` uses saturating arithmetic; it cannot reach `usize::MAX`, since each task holds memory.

## Not proved

- **`run` (and `work`, `work_on`, the `Wake` impl) are partial**: they may panic or not end. They
  can't be `#[never_panics]` with today's library and logic. With `#[never_panics]` on `run`, the build
  leaves these goals:
  - `from-waker-allowed`: `Waker::from(Arc<W>)` (like `Waker::new`, `Waker::clone` and
    `wake_by_ref`) is `#[partial]` in `core`/`std`.
  - `drop-allowed` at the waker: `impl Drop for Waker` is `#[partial]`.
  - `poll-poll-allowed`: `CallsMayPanic` on the `dyn Future`. A `dyn`'s `CallsNeverPanic` comes only
    from a coercion whose traits have no clauses (`Future` has), and nothing is known of the value
    after a call that takes `&mut self` (`compiler/proving/statements/README.md`, "Total calls
    through a `dyn`").
  - `drop-in-Ready-allowed`: dropping a finished `Pin<Box<dyn Future>>`. It has no `DropNeverPanics`,
    for the same reason.
  - `drop-shared-allowed`: dropping the `Arc` of the state, which owns tasks.
  Removing these needs a handwritten separation-logic proof that a boxed future, created from an
  `F` whose `poll` and `drop` never panic, keeps that property across polls (as
  `rattle/tests/programs/queue/tasks` does by hand for `FnOnce` tasks, in about 3,000 lines), plus a
  waker made without `Waker::new`. That is well past a day's work.
- **Termination of `run`**: `run` returns once every task has finished, and only then (each worker
  stops at `Step::Done`, that is when `live` is 0). It ends if every task finishes after finitely many
  polls and every `Pending` is followed by a wake. A task that waits for a wake that never comes
  keeps the workers spinning (`thread::yield_now`) forever. None of this is a theorem, since `run` is
  partial. Rattle proves a whole program deadlock-free only if `main` is `#[total]`, which a program
  that runs this executor can't be.
- `bounded_waiting_with_updates` excludes removals ahead of the task. `finish` can remove an id that
  is ahead in `ready`, which only shortens the wait, but that is not proved.
