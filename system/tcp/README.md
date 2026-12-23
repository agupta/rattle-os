# tcp: TCP segments and the connection machine

A verified TCP for Rattle OS, following the "tcp" section of `docs/STAGE5.md`. The crate does no I/O:
it turns segments into bytes and back, and runs one connection as a pure state machine. The rest of
the OS (`netd`) is not wired to it yet.

Builds and tests (run from the worktree root):

```
tools/rbuild build //tcp/... //net/...    # the verdict: every contract proved
tools/rbuild test //tcp:all               # header vectors and the lossy-channel simulation
```

## API

`src/lib.rt`, `src/header.rt`, `src/seq.rt`, `src/conn.rt`.

- `TcpHeader { src_port: u16, dst_port: u16, seq: u32, ack: u32, flags: u8, window: u16 }`, and the
  flag bits `FIN`, `SYN`, `RST`, `PSH` and `ACK`.
- `parse(src: [u8; 4], dst: [u8; 4], b: &[u8]) -> Option<(TcpHeader, &[u8])>`. It takes the IPv4
  source and destination for the pseudo-header checksum. It returns the header and the payload.
  Options are skipped by the data offset.
- `write(src, dst, h: &TcpHeader, payload: &[u8], out: &mut Vec<u8>)` appends the segment with its
  checksum. It requires `24 + payload.len() < 65536`. A SYN gets the MSS option (1460).
- Sequence arithmetic:
  - `seq_add(a, n)` and `seq_diff(b, a)`, both mod 2^32;
  - `seq_lt(a, b)`, "b is ahead of a by less than 2^31";
  - `in_window(start, n, x)`.
- `Conn::new(local_port, remote_port, iss) -> Conn` makes a connection that does nothing until it is
  given `Open` or `Listen`.
- `step(conn: &mut Conn, ev: Event, out: &mut Vec<Segment>) -> Vec<u8>` is the whole connection
  machine.
  - `Event` is one of `Open`, `Listen`, `Segment(TcpHeader, Vec<u8>)`, `Send(Vec<u8>)`, `Close` or
    `Tick`.
  - `step` appends the segments to send to `out`, as `Segment { header, payload }`, and returns the
    bytes delivered to the application.
  - The caller writes each segment with `write` and feeds parsed segments back as `Event::Segment`.
    `Tick` is the retransmission timer.
- `State` has the RFC 9293 states, plus `Ended` for a connection that was reset, abandoned or fully
  closed. `Tcb` holds the variables:
  - `una`, our SND.UNA;
  - `flight`, the data bytes sent and not acknowledged;
  - `fin_sent`;
  - `irs` and `nxt`, the peer's IRS and RCV.NXT;
  - `wnd`, the peer's window.

  `Conn.buf` is the send buffer: the data not yet acknowledged, from SND.UNA on.

## The specification

| File | What it defines |
|---|---|
| `specs/Header.antt` | The byte layout of a segment, the pseudo-header (`tcp_pseudo`) and the spec parser `tcp_parse` and writer `tcp_write`. |
| `specs/Seq.antt` | `seq_add` and `seq_diff` over ℕ, and `SeqLt` and `InWindow` as "there is a d with ...". |
| `specs/Conn.antt` | The transition function `step : Tcb → List ℕ → Event → Tcb × List ℕ × List Segment × List ℕ` (new TCB, new send buffer, segments sent, bytes delivered). The code mirrors it function for function. |
| `specs/Props.antt` | What the theorems say, written to be read on their own: `RecvInv`, `SendInv`, `Honest`, `WellFormed` and `AckForward`. |

## What is proved

Everything below is checked by `tools/rbuild build //tcp/...`. There is no `unsafe`, no axiom, no
`unproved`, no `#[unconfined]` and no `#[partial]` outside the tests.

### Header (`src/header.rt`; lemmas in `lemmas/Header.antt`)

- `parse`:
  - `spec`: it equals the spec parser `tcp_parse`.
  - `short` and `truncated`: no over-read. Shorter than 20 bytes, or shorter than the data offset,
    gives `None`.
  - `checked`: a segment is returned only if the one's-complement sum over pseudo-header and segment
    is 0.
- `write`:
  - `spec`: it appends exactly `tcp_write`.
  - `round_trip`: parsing what was written, with the same addresses, gives back the header and the
    payload. The proof is lemma `tcp-round-trip`, with `tcp-accepts`, `tcp-ext` and
    `tcp-options-size`.

### Sequence arithmetic (`src/seq.rt`; lemmas in `lemmas/Seq.antt`)

- `seq_add` and `seq_diff` equal the specs over ℕ.
- `seq_lt` has clauses `yes` and `no`: it is true exactly when `SeqLt a b`.
- `in_window` has clauses `yes` and `no`: it is true exactly when `InWindow start n x`.
- Lemmas: `seq-diff-unique`, `seq-diff-reaches`, `seq-diff-small`, `seq-lt-test`, `seq-lt-means`,
  `in-window-test` and `in-window-means`.

### The connection machine (`src/conn.rt`)

`step` carries these clauses. Each is answered in `proofs/Step.antt` from `spec` and a theorem in
`lemmas/`.

- `spec`: the code is the spec transition function (`specs.Did (specs.step ...)`). Every helper in
  `conn.rt` has the matching `ensures`.
- **total and never panics**: the crate is `#![total]` and `step` has no `requires`. So it
  terminates without panicking on every input, including any segment in any state.
- **`in_order`** (in order, exactly once) uses theorem `in-order` in `lemmas/Recv.antt`.
  - Let the peer send stream S from ISN `isn`. If D, the bytes delivered so far, satisfies
    `RecvInv S isn conn.old.tcb D`, then `D ++ result` satisfies it for the new TCB.
  - `RecvInv` says:
    - D is a prefix of S, always;
    - nothing is delivered before the peer's SYN;
    - while synchronized, RCV.NXT is the sequence number of S's byte right after D;
    - once the peer's FIN is taken, D is all of S.
  - It follows that bytes are never skipped, repeated or reordered.
  - Main lemmas: `deliver-in-order` (the delivered bytes are S's bytes right after D), and
    `deliver-out-of-order` (a segment that starts after RCV.NXT delivers nothing). Then one lemma per
    stage: `recv-data_stage`, `recv-ack_stage`, `recv-sync_seg`, `recv-listen_seg`,
    `recv-synsent_seg`, `recv-segment`, and the event lemmas `recv-send`, `recv-close`, `recv-tick`
    and so on.
- **`kept`** (nothing sent is forgotten) uses theorem `kept` in `lemmas/Send.antt`.
  - Let A be every byte the application has queued. If `SendInv A old.tcb old.buf` holds, then
    `SendInv (A ++ queued) new.tcb new.buf` holds, the ISN is unchanged, and every segment emitted
    is `Honest` about `A ++ queued`.
  - `SendInv` says:
    - the buffer is A from some position on;
    - while synchronized, SND.UNA is exactly the sequence number of the buffer's first byte, so only
      acknowledged bytes have left the buffer;
    - the bytes in flight are in the buffer;
    - before our SYN is acknowledged the buffer is all of A;
    - once our FIN is acknowledged the buffer is empty.
  - `Honest` means a segment's data are A's bytes at the position its sequence number names, its SYN
    is at the ISN, and its FIN comes right after A's last byte. So a retransmission carries exactly
    the bytes first sent at that sequence number.
  - Main lemmas: `send-take_ack` (an acceptable ACK drops exactly the acknowledged bytes),
    `send-push-data`, `send-push-fin`, `send-resend` and `send-queue`.
- **`well_formed`** (well-formed output, ack never decreases), under the same hypothesis as `kept`:
  - every emitted segment is `WellFormed` against the new TCB:
    - our ports and window;
    - at most 536 bytes of data;
    - with the ACK bit, `ack` is RCV.NXT;
    - `seq` lies at or after SND.UNA, and the segment occupies no number past SND.NXT (`seq_diff
      seq una + seg_len ≤ syn_out + flight + fin_out`);
  - and `AckForward old.tcb new.tcb`: once the peer's SYN has been taken, RCV.NXT (and so every
    `ack` we send) moves forward by k ≤ 8193 (mod 2^32) and never back.
- **`progress`** shows the safety theorems are not vacuous. In ESTABLISHED, take a segment that
  has only the ACK bit, sits at exactly RCV.NXT, acknowledges nothing new, and carries 1 to 8192
  bytes. Then:
  - all of it is delivered;
  - RCV.NXT moves past it;
  - exactly one segment is emitted, and it acknowledges the new RCV.NXT.

  The lemma is `recv-progress`.
- `Conn::new` has clause `starts`: `RecvInv S isn tcb []` and `SendInv [] tcb buf` hold for a fresh
  connection. So, by induction over any run, the invariants hold after every step, provided each
  step's hypotheses hold.

## What is only tested

`src/tests.rt`, 11 tests, all passing:

- **Header vectors** (`syn_writes`, `syn_parses`, `data_round_trip`, `fin_odd_length`,
  `options_skipped`, `rejects`). The bytes and checksums come from an independent Python script
  (kept outside the repository, in the session scratchpad as `vectors.py`). It writes the pseudo-header
  and the one's-complement sum straight from RFC 9293 and RFC 1071. `options_skipped` uses a
  Linux-style SYN-ACK with a data offset of 10.
- **Simulation** (`clean_channel`, `lossy_channel`, `duplicating_channel`,
  `bad_channel_many_seeds`, `one_way`):
  - two `Conn`s exchange segments through `write`/`parse` over a channel that drops, duplicates and
    reorders, driven by a seeded xorshift generator;
  - both streams must arrive intact, and both sides must reach TIME-WAIT or `Ended`;
  - the runs include 10 seeds with 25% loss and 15% duplication, and an ISN just below 2^32 so
    sequence numbers wrap.

  That the two machines terminate and do this end to end is tested, not proved.

## What is not established

- **No liveness theorem.** There is no proof that a connection opens, that data are eventually
  delivered over a lossy channel, or that close completes. `progress` covers one step only.
- **An honest peer is assumed.** The in-order theorem assumes every segment received is `Honest`:
  its data are the peer's stream S at the position its sequence number names, its SYN is at the
  peer's ISN, and its FIN comes right after S.
  - Old duplicates, reordering and loss are allowed. Lying about content is not.
  - The STAGE5 wording, "a prefix of the peer's stream as determined by accepted segments", is
    reached through this S. A hostile peer is not covered beyond "never panics".
  - The `Honest` property of our own output (`kept`) is exactly what makes our segments honest for
    the other side's theorem. That composition is not stated as a theorem.
- **Streams below 2^31 bytes.** The theorems assume |S| < 2^31 and |A ++ queued| < 2^31, so
  positions in the stream never wrap past the sequence space.
- **One step at a time.** The clauses are inductive steps plus `starts`. A corollary over whole runs
  (event lists) is not written out.
- `AckForward` constrains RCV.NXT only once the peer's SYN has been taken. The SYN itself sets
  RCV.NXT.

## Simplifications against RFC 9293

- **Window and segment size.**
  - Fixed receive window 8192; window scaling is not supported.
  - Send MSS 536. The MSS option is written on SYN (1460) but ignored on input.
  - No congestion control, SACK, urgent data, PUSH handling, Nagle or zero-window probing. The
    peer's window is taken without the SND.WL1/WL2 checks.
- **Sending.**
  - At most one new segment per event: a `Send` of many bytes goes out one MSS per event, with
    acknowledgments and `Tick`s.
  - `Send` is refused (the bytes are dropped, and `queued` is empty) outside SYN-SENT, SYN-RECEIVED,
    ESTABLISHED and CLOSE-WAIT.
  - The send buffer is copied on update (O(n)).
- **Receiving.**
  - No reassembly queue: a segment that starts after RCV.NXT is dropped and answered with a
    duplicate ACK.
  - Data on a SYN are ignored.
  - The acceptability test is coarser than RFC 9293's. A segment is acceptable if it holds the next
    byte or starts within the window.
- **Timers.**
  - Retransmission happens on every `Tick`, of the oldest unacknowledged segment (data, then FIN),
    with no RTO estimation or backoff.
  - There is no 2MSL timer, so TIME-WAIT persists.
- **Resets.**
  - No RST is ever sent.
  - An RST is accepted only at exactly RCV.NXT (RFC 5961); elsewhere, and for a SYN in a
    synchronized state, a challenge ACK is sent.
  - In SYN-SENT an RST is taken only with an acceptable ACK.
- **Close.** `Close` in LISTEN, SYN-SENT or SYN-RECEIVED abandons the connection (`Ended`) without a
  FIN.
- **Not supported:** keep-alives and ICMP handling.

## Mutation checks

Each mutation below broke the code in a small way and was confirmed to make `tools/rbuild build
//tcp` fail. Each was then restored.

- **Wrong pseudo-header**: protocol 6 changed to 17 in `sum`. The build failed at the `header-sum`
  goal.
- **`seq_lt` off by one**: `d <= 0x8000_0000`. The build failed at `seq-seq_lt`.
- **Out-of-window bytes accepted**: the window cap was removed from `deliver`, in both spec and code.
  `deliver-small` then fails; `omega` finds a delivery of 8193 bytes, which breaks the `AckForward`
  bound.
- **Delivering before the gap is filled**: segments that start ahead of RCV.NXT but within the
  window were delivered from their first byte, in both spec and code. `deliver-out-of-order` then
  fails, so `in-order` is lost.
- **A byte dropped from the send buffer on an ACK**: `drop (acked_data + 1)`, in both spec and code.
  `send-take_ack` then fails, because the buffer loses a byte nothing acknowledged.
- **Data segments not acknowledged**: only FINs were acknowledged, in both spec and code. Only
  `recv-progress` failed; the safety theorems still held, which is why `progress` is there.

Removing the `in_order` guard from `deliver` is not a real mutation. Out-of-order segments then
deliver nothing anyway (`drop` past the end), and the build still passed.
