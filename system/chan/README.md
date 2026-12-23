# chan: typed channels

A bounded queue that moves ownership of its values (which may be linear), and two channels built on
it. Every lock is a `Mutex<_, Leveled>` at level 30 (`docs/STAGE2.md`). `tools/rbuild build //chan/...`
checks the library and both demos, with no axioms.

| Item | File |
|---|---|
| `Queue<T>`: the sequential core | `src/queue.rt`, specs in `specs/Queue.antt` |
| `channel`, `Sender`, `Receiver`: many senders, the STAGE2 surface | `src/channel.rt` |
| `ordered`, `OrderedSender`, `OrderedReceiver`, `Stream`: one sender, with a functional contract | `src/ordered.rt`, specs in `specs/Ordered.antt` |
| `demo`: a proved two-thread program whose exit status (10) follows from `ordered`'s contracts | `demo/` |
| `many`: three senders and a receiver, which exits with 165 on the nucleus | `many/` |

## What is proved

**`Queue<T>`** (every method `#[total]`). The model is `specs.Contents T`: the list of values from the
front, and the capacity. Its invariant says that the length never passes the capacity, and that the
capacity isn't 0.

- `new(capacity)` requires `0 < capacity` and gives `specs.contents [] capacity`.
- `push` meets `specs.Pushed`: with room, `after ≡ contents (items ++ [ value ]) capacity` and the result is
  `Ok`. Without room (`capacity ≤ length items`), the result is `Err value`, the same value, and
  `after ≡ before`.
- `pop` meets `specs.Popped`: `None` only if the queue was empty, and then it is unchanged. `Some v` means
  `before.items ≡ v ∷ after.items`, with the capacity unchanged.
- `len`, `capacity`, `is_empty` and `is_full` report the model exactly. `destroy_empty` requires
  `items ≡ []`.

Each contract fixes the new state and the result completely, so nothing is lost, duplicated or reordered.

**`channel`.** `send` and `recv` are `#[never_panics]`. `try_send`, `try_recv`, `clone` and both `close`s are
total whenever the caller may take a level-30 lock (`specs.MayLock (Some 30) this-call.lock_limit`), so a
thread that holds only locks above 30, such as `store`'s at 40, may call them. Every end has the invariant
that its mutex is at level 30. The lock proof shows that each path releases the guard it took and that no
call under the lock can block or take a lock of level 30 or below. So no thread sleeps while it holds
the lock, and the lock can't take part in a deadlock.

**`ordered`** (one sender, one receiver). The ends agree on `K: Stream<T>`, whose ghost members are
`allows : ℕ → T → Type 0` (what value number `n` may be), `ends : ℕ → Type 0` (what holds when the sender
closes after `n` values) and the names of four pairs of `std::algebra::Half`. The models are the number
sent and the number received.

- `send(&mut self, v)` requires `K-Stream.allows self.old v` and meets `specs.Sent`: `Ok` means
  `self.new ≡ self.old + 1`; `Err back` means `back ≡ v` and `self.new ≡ self.old`. `try_send` is the same,
  and total.
- `recv(&mut self)` meets `specs.Receives allows ends`: `Some v` means `allows self.old v` and
  `self.new ≡ self.old + 1`; `None` means `self.new ≡ self.old` and `ends self.old`. `try_recv` meets
  `specs.TryReceives`, which says nothing more for `None`.
- `OrderedSender::close` requires `K-Stream.ends self`. `abandon` closes the sender only if the receiver has
  already closed, and otherwise gives it back unchanged.

The shared state's invariant (`State` in `src/ordered.rt`) holds this together: sent ≡ received + queue
length, and the queue's values are `specs.AreFrom allows received`.

With `allows n v = (v ≡ list n)` for any list, `recv` returns value number `n` only if it is the sender's
value number `n`, and `None` only once the receiver has had every value sent. `demo` uses
`allows n v = (v ≡ n) × (n < 10)` and `ends n = (n ≡ 10)`, and its `main` is proved to return 10. That
holds only if the receiving thread got exactly 0, 1, …, 9 in that order, and it does so on 4 CPUs.

## Not by theorem, but by construction

- **Values are linear.** `Queue<T>` is `Drop` only if `T` is, and so are the channels' leftovers. The ends
  are linear in every case, so they must be closed, and `close` returns the leftover queue (`Some`) to the
  last end that closes. The compiler refuses to drop a `Queue<T>` when `T` isn't `Drop`. We tried that in
  `take_rest`.
- **`channel` loses no value.** Every value comes back from `send`, comes out of `recv`, or stays in
  the queue that the last `close` returns. This follows from the types and from `Queue`'s contracts, but
  no theorem states it for the channel.

## Not proved

- **What `channel` delivers.** `Sender::send(&self)` and `clone` match STAGE2, but an `&self` method can't
  advance a per-sender ghost count, since `Half::advance` needs `&mut`. So `channel` claims only memory
  safety, freedom from panics, and the lock order. `ordered` makes the functional claim for one sender.
  For several senders, the proof would give each sender its own pair of halves, made when the channel
  is, so their number is fixed. Each queued value would carry its sender's index, and the invariant would
  be `AreFrom` for each sender's part of the queue, which needs lemmas about filtering lists. This needs
  no proof by hand in separation logic, but it changes the signatures: `send(&mut self)`, a fixed number
  of senders, and a `recv` that returns the index. It isn't done.
- **That `send` and `recv` return.** They are partial, like every blocking call in Rattle: `Listener::wait`
  is partial, and nothing proves that the other end will act. Rattle proves a program free of deadlock
  only if its `main` is `#[total]`, and a total `main` can't block. What is proved is the lock order
  above. That `recv` returns `None` after the senders close is visible in the code but isn't a theorem.
- **The count of senders.** `clone` saturates at `usize::MAX`, and `close` stops at 0. Each sender also
  holds an `Arc`, whose count would run out first.
- **`abandon`'s claim** that the receiver has closed once `send` gave a value back holds in the code, but
  its contract says only `Ok` or `Err(self)`.

## Deviations from STAGE2

- `channel(capacity)` takes a capacity of 0 as 1. It has no `requires`.
- `Sender` and `Receiver` are linear, with `close(self) -> Option<Queue<T>>`. A destructor can't do this,
  because the queue may hold linear values. `Sender::clone` is an inherent method that takes the lock, not an impl of `Clone`.
- Added: `try_send`, `try_recv`, `Queue::{capacity, is_empty, is_full, destroy_empty}`, and the `ordered`
  family with `Stream`. `chan` gives `std::marker::Brand` an impl of `Stream` with placeholder members,
  so that a caller's proof can pick them, as `demo` does in `proofs/Invariants.antt`.
