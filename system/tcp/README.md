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
    `Tick` is the clock: the retransmission timer and 2MSL count in ticks (the stack's demo
    ticks every 200 ms).
- `reset_reply(h: &TcpHeader, p: &[u8]) -> Option<TcpHeader>`: the reset RFC 9293 sends (3.10.7.1,
  CLOSED) in answer to segment `h` with data `p` when there is no connection for it, to be sent
  with no data. `reset_for(t: &Tcb, h, p) -> Option<TcpHeader>`: the reset a connection owes the
  segment (as CLOSED when it is `Closed` or `Ended`; LISTEN and SYN-SENT, below). Both return
  `None` for a segment that carries RST. The stack calls them; `step` never sends a reset.
- `State` has the RFC 9293 states, plus `Ended` for a connection that was reset, abandoned or fully
  closed. `Tcb` holds the variables:
  - `una`, our SND.UNA;
  - `flight`, the data bytes sent and not acknowledged;
  - `fin_sent`;
  - `irs` and `nxt`, the peer's IRS and RCV.NXT;
  - `wnd`, the peer's window;
  - `timer`: the retransmission timer, or the 2MSL timer in TIME-WAIT, in ticks (0 = off);
  - `rto`, the retransmission timeout in ticks (5 to 300);
  - `dupacks`, duplicate ACKs in a row (0 to 3; 3 is fast recovery);
  - `cwnd` and `ssthresh`, the congestion window and slow-start threshold in bytes (RFC 5681);
  - `srtt` (in eighths of a tick), `rttvar` (in quarters), `measured`, and the running
    measurement `rtt_on`, `rtt_seq`, `rtt_ticks` (RFC 6298).

  `Conn.buf` is the send buffer: the data not yet acknowledged, from SND.UNA on. `Conn.rq` is the
  reassembly queue: up to 32 received segments that start after RCV.NXT, in arrival order.

## The specification

| File | What it defines |
|---|---|
| `specs/Header.antt` | The byte layout of a segment, the pseudo-header (`tcp_pseudo`) and the spec parser `tcp_parse` and writer `tcp_write`. |
| `specs/Seq.antt` | `seq_add` and `seq_diff` over ℕ, and `SeqLt` and `InWindow` as "there is a d with ...". |
| `specs/Conn.antt` | The machine's transition function `step : Tcb → List ℕ → Event → Tcb × List ℕ × List Segment × List ℕ` (new TCB, new send buffer, segments sent, bytes delivered), and the connection's step `conn_step : Conn → Event → Run` around it: the congestion window's reaction to a timeout or duplicate ACKs (`congest`), the machine's step, the event's segment queued if it is ahead (`enqueue`), the queue drained into the stream (`drain`), the machine's segments re-acknowledging the final RCV.NXT (`reacks`), the fast retransmit (`fast_rtx`), new segments up to the peer's window (`push_all`), and the timers (`arm`). The code mirrors it function for function. |
| `specs/Props.antt` | What the theorems say, written to be read on their own: `RecvInv`, `ConnRecvInv`, `SendInv`, `Honest`, `WellFormed`, `AckForward` and `WinOk`. |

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
`lemmas/` (the connection-level ones in `lemmas/Run.antt`, the queue in `lemmas/Queue.antt`).

- `spec`: the code is the spec connection step (`specs.DidConn (specs.conn_step ...)`). Every
  helper in `conn.rt` has the matching `ensures`.
- **total and never panics**: the crate is `#![total]` and `step` has no `requires`. So it
  terminates without panicking on every input, including any segment in any state.
- **`in_order`** (in order, exactly once) is lemma `conn-in-order`.
  - Let the peer send stream S from ISN `isn`. If D, the bytes delivered so far, satisfies
    `ConnRecvInv S isn conn.old D`, then `D ++ result` satisfies it for `conn.new`.
  - `ConnRecvInv S isn c D = RecvInv S isn c.tcb D × Each (λ s. Honest S isn s.header s.payload
    × HeaderOk s.header) c.rq`: tcp's receive invariant, and every queued segment's bytes agree
    with S at the position its sequence number names (its header fields in range).
  - `RecvInv` says:
    - D is a prefix of S, always;
    - nothing is delivered before the peer's SYN;
    - while synchronized, RCV.NXT is the sequence number of S's byte right after D;
    - once the peer's FIN is taken, D is all of S.
  - It follows that bytes are never skipped, repeated or reordered, including the bytes the queue
    delivers.
  - Lemmas: the machine's step is `in-order` (`lemmas/Recv.antt`: `deliver-in-order`,
    `deliver-out-of-order`, one lemma per stage). The queue: `enqueue-each` and `held-each` (a
    segment is queued only from an `Honest` event), `absorb-recv` and `drain-recv` (a pass
    delivers a queued segment only when RCV.NXT has reached it, through the same `deliver`, so
    `RecvInv` carries over), `drain-sub` (what stays queued was queued). Then `arm-recv` (the
    timers change no receive variable) and `push-all-shape` (sending changes none either).
  - **How the old and new statements relate.** The clause before the queue was `RecvInv S isn
    conn.old.tcb D → RecvInv S isn conn.new.tcb (D ++ result)`. With a queue that can no longer
    hold for an arbitrary connection: a dishonest segment already in the queue could be
    delivered. `ConnRecvInv` is the inductive invariant instead. Its first component is exactly
    `RecvInv`, so every conclusion of the old clause is a projection of the new one. The old
    clause holds verbatim when the queue is empty (`in_order_empty` below). Over a run from
    `Conn::new` (`queue`: `rq ≡ []`, so `ConnRecvInv S isn c []` follows from `starts`) with honest
    events, induction gives `ConnRecvInv` after every step, so `RecvInv` too: the old guarantee
    over runs is kept in full.
- **`in_order_empty`**: the old clause, with the extra hypothesis `conn.old.rq ≡ []`. Lemma
  `conn-in-order-empty`.
- **`kept`** (nothing sent is forgotten) is lemma `conn-kept`, from theorem `kept` in
  `lemmas/Send.antt`.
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
    is at the ISN, and its FIN comes right after A's last byte. So a retransmission (by timeout or
    fast retransmit) carries exactly the bytes first sent at that sequence number.
  - Lemmas: `send-take_ack`, `send-push-data`, `send-push-fin`, `send-resend` and `send-queue`
    for the machine; `push-all-kept` (each of up to 32 pushes keeps `SendInv`), `fast-rtx-kept`
    and `out-resend` (the fast retransmit is the timeout's resend segment), `out-reack` and
    `reacks-out` (re-acknowledging changes no sequence number or data), `arm-send`.
- **`well_formed`** (well-formed output, ack never decreases), under the same hypothesis as `kept`
  (lemma `conn-kept`, with `wf-grow`, `out-grow` and `arm-wf`):
  - every emitted segment is `WellFormed` against the new TCB:
    - our ports and window;
    - at most 536 bytes of data;
    - with the ACK bit, `ack` is RCV.NXT (the final one: the machine's segments are re-acknowledged
      after the queue moved RCV.NXT, `reacks-acks`);
    - `seq` lies at or after SND.UNA, and the segment occupies no number past SND.NXT (`seq_diff
      seq una + seg_len ≤ syn_out + flight + fin_out`);
  - and `AckForward old.tcb new.tcb`: once the peer's SYN has been taken, RCV.NXT (and so every
    `ack` we send) moves forward by k ≤ `rcv_wnd` + 1 = 16385 (mod 2^32) and never back. The
    queue is given only what is left of the window after the machine's step (`budget`), so the
    machine and the queue together stay within one window (`drain-len`, `absorb-len`).
- **`time_wait`** (2MSL): entering TIME-WAIT sets the timer to `time_wait_ticks` = 300; in
  TIME-WAIT each `Tick` counts it down by one and nothing else changes it. Lemma `arm-tw`.
- **`time_wait_ends`**: the `Tick` that finds the timer at 1 or 0 in TIME-WAIT makes the state
  `Ended`. Lemma `tick-time-wait`.
- **`backoff`** (RFC 6298 5.5): the `Tick` that finds the timer run out with something in flight
  sets `rto` to `backoff old.rto = min (2 rto) rto_max`. Lemma `conn-backoff`.
- **`rto_range`** (RFC 6298 2.4, 2.5): an `rto` within `rto_min` = 5 and `rto_max` = 300 ticks
  stays within them. Lemma `rto-range`.
- **`rto_estimate`** (RFC 6298 2.2, 2.3): after an ACK of new data (SND.UNA moved) on a step
  that is not a timeout, `rto ≡ cond measured (rto_of srtt rttvar) rto_min` of the new control
  block, where `rto_of s v = min (max rto_min (s/8 + max 1 v)) rto_max` is SRTT + max(G, 4·RTTVAR)
  with G = 1 tick, from the scaled estimates. Lemma `rto-est`. (tcp2 reset `rto` to `rto_min`
  on every new ACK; that is still what happens while nothing is measured.)
- **`karn`** (RFC 6298 section 3, Karn's algorithm): a step on which the retransmission timer
  goes off or the third duplicate ACK arrives (the only steps that resend data) leaves no
  measurement running (`rtt_on ≡ false`); a measurement begins only on a step that is neither.
  So no sample times a retransmitted segment. Lemma `karn-off`.
- **`dup_acks`**: a duplicate ACK (`is_dup`: our ports, ACK only, no data, acknowledges exactly
  SND.UNA, same window, data in flight) counts `dupacks` up to 3; a non-duplicate that moves
  SND.UNA resets it to 0. Lemma `conn-dups`. (tcp3: a timeout also resets it to 0, ending fast
  recovery; the clause is unchanged.)
- **`fast_retransmit`** (RFC 5681 3.2): the third duplicate ACK in a row (`dupacks` was 2), while
  data are in flight, makes the output, right after the machine's own segments, contain the
  segment at SND.UNA with the oldest unacknowledged bytes (`data_seg ... una (take (resend_size
  ...) buf)`). Lemma `conn-fast`, with `data-seg-eq`.

  **Change of shape (tcp3).** The clause names the machine's step in its premises and in
  `resend_size`. It used to say `specs.step conn.old.tcb conn.old.buf ev`; it now says
  `specs.step (specs.congest conn.old.tcb (specs.is_tick ev) (specs.is_dup conn.old.tcb ev))
  conn.old.buf ev`, the step the connection actually runs. `congest` changes only `cwnd` and
  `ssthresh`, so the state in the premise is literally the same; the old text cannot be kept,
  because on the third duplicate ACK the reduced window can stop a new segment that the old
  window allowed, and then the old text's `flight` and segment count describe a step that does
  not happen. The guarantee (the oldest data resent at once, right after the machine's
  segments) is the same.
- **`queue_bound`**: a queue of at most 32 stays at most 32. Lemma `conn-queue-bound`, with
  `enqueue-bound` and `drain-shrinks`.
- **`window`** (RFC 5681 section 2: the sender must not send data beyond min(cwnd, rwnd)): if
  the old bytes in flight are within the send buffer (part of `SendInv`), and this step sent any
  data byte for the first time (`unsent new < unsent old + |queued|`: fewer bytes are left unsent
  than before, counting those the event queued), then afterwards `flight ≤ min cwnd wnd`
  (`WinOk`). Lemma `conn-window` (`lemmas/Window.antt`), from `win-step` (every machine branch
  either sends no new data, so no fewer bytes are unsent, or ends with a data `push`, whose size
  `next_size` is at most `min cwnd wnd − flight`: `win-push-data`) and `win-push-all`. No "one
  extra MSS" allowance was needed: every new segment is within the window. The window is the one
  that holds at the end of the step: the congestion stage (`congest`) runs before the machine,
  the ACK's own window update (`take_ack`) before the machine's `push`, and nothing after the
  last push changes `flight`, `cwnd` or `wnd`. (The peer's window can shrink, and a loss shrinks
  `cwnd`, so `WinOk` is not an invariant of every step: after a reduction, data already in
  flight may exceed the window until it is acknowledged, and no new data is sent until then.)
- **`progress`** shows the safety theorems are not vacuous. In ESTABLISHED, take a segment that
  has only the ACK bit, sits at exactly RCV.NXT, acknowledges nothing new, and carries 1 to 16384
  bytes. Then:
  - all of it is delivered, followed by whatever the queue then gives: `result ≡ p ++ rest`, and
    `rest ≡ []` when the queue was empty;
  - RCV.NXT moves past everything delivered;
  - at least one segment is emitted, and every segment emitted has the ACK bit and acknowledges
    the new RCV.NXT;
  - when nothing was waiting to be sent (`unsent ≡ 0`), exactly one segment is emitted.

  Lemma `conn-progress`, from `recv-progress`, `progress-quiet` and `push-all-acks`.

  **How it relates to the old clause.** The old clause said `result ≡ p`, RCV.NXT moves past it,
  exactly one segment is emitted, and it acknowledges the new RCV.NXT. With an empty queue and
  nothing waiting to be sent, the new clause gives all of that (`rest ≡ []`; one segment; `Each`
  over that one segment). It is weaker in one case, on purpose: when data are waiting and the
  peer's window allows, the same event now also sends new data segments (part 2's "several
  segments per event"), so "exactly one" is replaced by "at least one, every one acknowledging
  RCV.NXT". The data bound went from 8192 to 16384 with the window.
- `Conn::new` has clauses `queue` (`rq ≡ []`) and `starts`: `RecvInv S isn tcb []` and
  `SendInv [] tcb buf` hold for a fresh connection (so `ConnRecvInv S isn c []` too, the queue
  being empty). By induction over any run, the invariants hold after every step, provided each
  step's hypotheses hold.

### Resets (`reset_reply`, `reset_for`; RFC 9293 3.10.7)

- **`reset_reply`** has `result ≡ specs.reset_reply h p` and **`form`**: any reset it returns
  has `ResetForm h p r` (`specs/Conn.antt`): the segment had no RST; the reset has the segment's
  ports swapped, RST set, no SYN, no FIN, window 0; if the segment had ACK, `r.seq ≡ h.ack` and
  no ACK (`<SEQ=SEG.ACK><CTL=RST>`), else `r.seq ≡ 0`, `r.ack ≡ seq_add h.seq (seg_len h p)`
  (SEG.SEQ + SEG.LEN, SYN and FIN counted) and ACK set (`<SEQ=0><ACK=SEG.SEQ+SEG.LEN><CTL=RST,ACK>`).
- **`reset_for`** has `result ≡ specs.reset_for t h p`, the same **`form`**, and **`quiet`**: if
  it returns a reset, the machine's step on that segment is `stay t buf` for every buffer:
  the control block, buffer, output and delivered bytes are all unchanged. So a caller that
  sends the reset and also steps the connection (as the stack does) sends nothing else for it.
  `reset_for` answers: `Closed` and `Ended` as `reset_reply`; LISTEN, a segment to our port
  with ACK and without RST (3.10.7.2); SYN-SENT, a segment on our 4-tuple with ACK, without RST,
  whose ACK is not of our SYN (3.10.7.3).
- These were proved by the default tactic (no lemma needed).

### The round-trip time estimator (RFC 6298), as specified

`specs/Conn.antt`, section "The round-trip time estimator"; all of it is in `arm`. One
measurement at a time: it begins on a step that sent new data (`sent_new`: SND.NXT moved further
from SND.UNA) when none is running, with `rtt_seq` = SND.NXT; it counts ticks (`rtt_ticks`, at
most 65535); the first ACK that covers `rtt_seq` on a step that is no timeout is a sample R =
`rtt_ticks`. The first sample sets SRTT = R, RTTVAR = R/2; later ones RTTVAR = 3/4 RTTVAR + 1/4
|SRTT − R| and SRTT = 7/8 SRTT + 1/8 R (2.2, 2.3), kept times 8 and 4 (the BSD scaling, integer
division), capped at 8 and 4 times 65535. The handshake is measured too (our SYN is timed like
data), so the first estimate usually comes from it. At the demo's 200 ms tick the samples on a
local network are 0 ticks, so the RTO stays at its 1 s floor.

### Congestion control (RFC 5681), as specified

`specs/Conn.antt` states the policy; the code is proved equal to it (`spec`), but no clause
restates it, so it is checked by the tests below rather than by a separate theorem.

- Initial window 4 × 536 = 2144 bytes (3.1, SMSS ≤ 1095), ssthresh 65535, `cwnd` at most 65535.
- On an ACK of new data (`take_ack`, `on_ack`): in fast recovery, cwnd = ssthresh (3.2 step 6);
  else slow start below ssthresh, cwnd += min(acked, SMSS) (eq. 2); else congestion avoidance,
  cwnd += max(1, SMSS²/cwnd) (eq. 3).
- Before the machine's step (`congest`): when the retransmission timer goes off, ssthresh =
  max(flight/2, 2·SMSS) (eq. 4) and cwnd = 1 SMSS (the loss window); on the third duplicate ACK,
  ssthresh = max(flight/2, 2·SMSS) and cwnd = ssthresh + 3·SMSS (3.2 steps 2-3); on each further
  duplicate in fast recovery, cwnd += SMSS (step 4).
- Not done: limited transmit (RFC 3042), NewReno partial ACKs (RFC 6582), SACK, holding ssthresh
  on a repeated timeout, cwnd validation after idle (RFC 7661).

## What is only tested

`src/tests.rt`, 24 tests, all passing:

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
- **Sending and timers, counted in ticks:**
  - `window_burst`: with the congestion window opened by hand (`cwnd = 65535`), one `Send` of
    40000 bytes sends 31 segments (16384 bytes, the peer's window) at once; the ACKs for them
    release the next 16384 at once. (`reordering` opens it the same way.)
  - `rto_backoff`: a lost segment is resent at ticks 5, 15, 35 and 75 (timeouts 5, 10, 20, 40);
    after the ACK, `rto` is 5 again and the timer is off.
  - `fast_retransmit`: 4 segments, the first lost; the third duplicate ACK resends it with no
    tick, and the receiver, which queued the other three, delivers all 4 × 536 bytes at once.
- **Reassembly:**
  - `reordering`: 8 segments arrive in reverse order; the first 7 are queued (queue length 1..7,
    nothing delivered), the last delivers all 8 in order, and the final ACK acknowledges all.
  - `burst_none`, `burst_one`, `burst_four` (`ticks_to_deliver`): a 40000-byte one-way
    transfer, data segments numbered from 0 on first sending. No loss: 0 ticks. Segment 3 lost:
    0 ticks (fast retransmit). Segments 3–6 lost (a burst of four): exactly 15 ticks. The first
    of the four is resent at the third duplicate ACK; each of the other three waits one timeout
    of 5 ticks (there is no NewReno partial-ACK retransmit, RFC 6582); everything after each hole
    was queued, so each resend is followed at once by all bytes up to the next hole.

- **Resets:** `reset_closed` (a SYN with 3 data bytes and SEG.SEQ = 2^32 − 2 gets SEQ 0,
  ACK 2, RST|ACK; an ACK gets SEQ = SEG.ACK, RST; an RST gets nothing; an `Ended` connection
  answers as CLOSED) and `reset_listen_synsent` (LISTEN resets an ACK, not a SYN; SYN-SENT resets
  a SYN|ACK acknowledging the wrong number, not the right one; ESTABLISHED gives none).
- **RTT estimator:** `rtt_estimate`: after the handshake's sample of 0 ticks, four exchanges
  whose ACK comes back 4 ticks after the segment give SRTT×8 = 4, 8, 11, 14, RTTVAR×4 = 4, 6, 8,
  8 and RTO = 5, 7, 9, 9 ticks (worked out by hand from RFC 6298's formulas). `rto_backoff`
  also checks Karn: the ACK of a retransmitted segment gives no sample.
- **Congestion control, one round trip per tick** (`rounds`: each tick, a's segments reach b, b's
  answers reach a, a's answers wait for the next tick; 40000 bytes):
  - `slow_start`: a sends 4, 8, 16, 31 (b's window), 17 segments in the five round trips; cwnd
    after each is 4288, 8576, 17152, 33536, 42144; ssthresh stays 65535.
  - `recovery_one_loss` (segment 20 lost): ssthresh 6432 after the third duplicate ACK (24
    segments in flight), cwnd 6432 + 3·536 inflated by four more duplicates to 10184, the
    retransmission goes in the next round with 16 new segments, cwnd deflates to 6432 when the hole
    is filled and then grows by congestion avoidance (6984, 7900, 8354): 6 round trips, no timeout.
  - `recovery_burst` (segments 20–23 lost): two fast retransmits (the second drawn by the new data
    sent after the first hole), then two timeouts: 19 round trips.
  - The instantaneous-round tests above (`burst_none`, `burst_one`, `burst_four`: 0, 0, 15
    ticks) are unchanged with the congestion window.

  That the two machines terminate, and how long recovery takes, are tested, not proved.

## What is not established

- **No liveness theorem.** There is no proof that a connection opens, that data are eventually
  delivered over a lossy channel, that close completes, or that a queued segment is ever
  delivered. `progress` covers one step only. That TIME-WAIT ends is proved only step by step
  (`time_wait`, `time_wait_ends`), not as "300 ticks later".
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
  - Fixed receive window 16384 (was 8192); window scaling is not supported. The window does not
    shrink for queued data: the queue holds at most 32 segments, and 32 × 536 ≥ 16384, so a
    window's worth of segments of our own MSS fits (at 16 segments, the tick tests showed
    window-sized bursts overflowing the queue and needing timeouts).
  - Send MSS 536. The MSS option is written on SYN (1460) but ignored on input.
  - Congestion control as above; no SACK, urgent data, PUSH handling, Nagle or zero-window
    probing. The peer's window is taken without the SND.WL1/WL2 checks.
- **Sending.**
  - Each event sends up to 32 new segments, as far as the peer's window allows (`push_all`).
  - `Send` is refused (the bytes are dropped, and `queued` is empty) outside SYN-SENT, SYN-RECEIVED,
    ESTABLISHED and CLOSE-WAIT.
  - The send buffer is copied on update (O(n)).
- **Receiving.**
  - Reassembly queue of 32 segments. A segment is queued if it has data, no SYN/RST/FIN, starts
    after RCV.NXT and within the window, and the queue has room; otherwise it is dropped (and
    answered with a duplicate ACK by the machine, as before). Queued segments are delivered
    through the machine's own `deliver` once RCV.NXT reaches them. A queued segment that RCV.NXT
    passed is dropped, even if it reaches beyond RCV.NXT (its new bytes come again from the
    peer). A FIN is never queued.
  - Data on a SYN are ignored.
  - The acceptability test is coarser than RFC 9293's. A segment is acceptable if it holds the next
    byte or starts within the window.
- **Timers.**
  - The retransmission timeout starts at 5 ticks (1 s at the demo's 200 ms tick, RFC 6298's
    initial value), doubles on each timeout up to 300, and, when something new is acknowledged,
    is recomputed from the RTT estimate (RFC 6298, above), which undoes the backoff (as BSD
    does); 5 while nothing is measured. The clock granularity is one tick, so RTTs below a tick
    measure as 0.
  - A timeout resends the oldest unacknowledged segment (data, then FIN; SYN while unacknowledged).
  - Fast retransmit on the third duplicate ACK; no fast recovery or NewReno.
  - TIME-WAIT lasts 300 ticks (2MSL with MSL = 30 s), then the connection is `Ended`.
- **Resets.**
  - `step` sends no RST; `reset_reply` and `reset_for` give the resets of 3.10.7.1 to 3.10.7.3
    for the caller to send. Not done: the reset for an unacceptable ACK in SYN-RECEIVED
    (3.10.7.4: our machine answers it with an ACK and drops it), and resets on `Close` with
    unread data or on abort.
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

Mutations for the tcp2 work, each in both spec and code, each confirmed to make `tools/rbuild
build //tcp/...` fail, then restored (`git checkout`):

- **TIME-WAIT never counted down** (`arm`): fails at `arm-tw`.
- **A queued segment's header shifted by one** (`held` stores `seq + 1`): fails in
  `conn-in-order` (Run.antt), where the event's `Honest` hypothesis no longer covers what is
  queued.
- **Queue segments delivered without RCV.NXT reaching them** (the `in_order` test removed from
  `absorb`/`one`): fails, but at `rw` steps in the queue lemmas whose shape changed, so this one
  is weak evidence.
- **No room check when queuing** (`length q < rq_max` removed from `keeps`): `queue_bound`
  fails (`grind` in `enqueue-bound`).
- **Fast retransmit one byte late** (`data_seg u (una + 1)`): `fast-rtx-kept` (the segment is no
  longer `Out`/`Honest`) and `conn-fast` fail.
- **The queue given a full window** (`budget = rcv_wnd`): `conn-kept` fails; `omega` finds RCV.NXT
  moved by 16384 + 2, breaking `AckForward`.
- **The machine's segments not re-acknowledged** (`reacks` dropped): `kept`/`progress` fail
  (output no longer matches; the segments acknowledge a stale RCV.NXT).
- **No backoff** (`new_rto` keeps `rto` on a timeout): `conn-backoff` fails.

Mutations for the tcp3 work (same procedure):

- **The congestion window ignored** (`usable t = t.wnd`, spec and code): `window` fails at
  `win-push-data`; `omega` finds cwnd = 0, wnd = 1, one byte sent.
- **No RTO floor** (`rto_of` without `max rto_min`, spec and code): `rto_range` fails at
  `rto-range` (`omega` finds a computed RTO below 5).
- **Reset in LISTEN for any segment** (`reset_for` without the ACK test, spec and code): the
  build fails, `quiet` and `form` unproved for `conn-reset_for` (a SYN in LISTEN starts a
  connection, so the step is not `stay`).
- **Reset ACK without SYN/FIN counted** (`length p` for `seg_len h p` in `reset_reply`, spec and
  code): `form` fails for `conn-reset_reply`.
- **Karn's rule broken** (a timeout no longer stops the measurement, spec and code): `karn`
  fails at `karn-off`.

Removing the `in_order` guard from `deliver` is not a real mutation. Out-of-order segments then
deliver nothing anyway (`drop` past the end), and the build still passed.
