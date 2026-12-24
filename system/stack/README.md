# stack: an IPv4 host

The crate is the "stack: IP host" item of `docs/STAGE5.md`, wave 3. It provides:
- ARP resolution, with a cache and a queue of packets that are waiting for it;
- the choice of next hop;
- UDP send and receive;
- a table of TCP connections (`tcp::Conn`), demultiplexed by their 4-tuple;
- the ARP and ping answers of `net::respond`.

`Stack` is pure. Each call of `Stack::step` takes one input, appends the frames to send, and
returns what the application is told. The demo at `demo/` runs it on the nucleus.

Builds and tests (run from the worktree root):

```
tools/rbuild build //stack/... //net/... //tcp/...  # the verdict, crate and demo
tools/rbuild test //stack:all                       # unit tests and simulated exchanges
make build/stack.elf build/nucleus.elf              # the demo binary
python3 tests/stack.py                              # the demo on QEMU: three HTTP GETs
python3 tests/stack.py --lossy                      # the same, every 7th frame dropped
```

`make test` runs both QEMU tests, from `tests/all.sh`.

## API

The code is in `src/lib.rt`, `src/route.rt` (next hop, ARP cache, routing), `src/demux.rt`
(classifying frames) and `src/table.rt` (the connection table).

- **`Config { me: net::Identity, gateway: [u8; 4], netmask: [u8; 4] }`.** Our MAC and IP, the
  gateway, and the subnet mask.
- **`Stack::new(cfg, seed) -> Stack`.**
  - It starts with an empty ARP cache and no waiting packets.
  - It has 8 idle connection slots and no bound UDP ports.
  - `seed` picks the first local port (49152 + seed mod 16000) and the first ISN.
  - Each slot's `tcp::Conn` has its own reassembly queue (`rq`, up to 32 segments).
- **`Stack::step(&mut self, input: Input, out: &mut Vec<Vec<u8>>) -> Vec<Output>`.** It appends
  the Ethernet frames to send to `out`. The inputs are:
  - `Frame(Vec<u8>)`: a received Ethernet frame. Any bytes are accepted.
  - `Timer`: the ARP cache ages (below), then tcp's `Tick` for every connection. The demo sends
    one every 200 ms.
  - `Connect(ip, port)`: open a connection in a free slot. A slot is free if it is unused, or if
    its connection has `Ended` (tcp ends a connection after 2MSL in TIME-WAIT, or on reset or
    abandon). The local port is the next one (from the rotating start) that no live slot uses
    (`claim`, `choose_port`): TIME-WAIT slots count as live, so a 4-tuple in TIME-WAIT is never
    reused.
  - `Write(slot, bytes)`, `Shutdown(slot)`: tcp's `Send` and `Close` for that slot.
  - `Bind(port)`: receive UDP on `port`. At most 16 ports can be bound.
  - `UdpSend(src_port, ip, dst_port, data)`: send a UDP datagram. Data of 1400 bytes or more is
    dropped.
- **Resets.** A received TCP segment that names no slot is answered as RFC 9293's CLOSED
  answers it (tcp's `reset_reply`); one that names a slot gets the reset that slot's connection
  owes (tcp's `reset_for`: when it has `Ended`, in LISTEN, in SYN-SENT for a wrong ACK). The
  reset is decided on the slot before its step and sent after the step's segments
  (`on_tcp`, `table::reset_owed`, `send_reset`). An RST is never answered.
- **Port unreachable.** A UDP datagram to our address for a port nobody bound, from a source
  that names one host (not 0/8, 127/8 or 224 and up), is answered with ICMP destination
  unreachable, code 3, quoting the datagram's 20-byte IP header and its first 8 bytes (RFC 792;
  RFC 1122 3.2.2.1 and 3.2.2). No rate limit.
- **The outputs** are:
  - `Opened(slot)` and `Full`: the answer to `Connect`;
  - `Data(slot, bytes)`: bytes that tcp delivered;
  - `Status(slot, State)`: the connection's state changed;
  - `Udp(src_ip, src_port, dst_port, data)`: a datagram for a bound port.
- **Limits:**
  - ARP cache: 8 entries. A new entry goes first, and the oldest entry is dropped. Each entry
    lives 300 timer inputs (`route::ARP_TTL`, 60 s at 200 ms) from when it was last learned;
    then it is dropped, and the next packet to that address finds no entry, sends an ARP
    request and waits (re-resolution). There is no refresh before expiry, so a busy address
    waits for one ARP round trip every 60 s.
  - Waiting packets: 16. Further packets are dropped.
  - TCP segments: only those with fewer than 1400 bytes of payload are sent. tcp's MSS is 536,
    so none is refused in practice.
  - Outgoing IPv4: TTL 64, DF set, the identification counts up.

## What is proved

`tools/rbuild build //stack/...` passes with no axioms, no `unsafe` and no `#[unconfined]`.

### Totality

The crate is `#![total]`. So `Stack::step` terminates and never panics, on every frame and every
input.

### `Stack::step`: the `config` clause

`self.new.cfg ≡ self.old.cfg`: our addresses never change.

### `Stack::step`: the `frames` clause

It states `specs.Emitted self.old.cfg input self.new.cache out.old out.new`. What `step` appends
to `out` is two parts, in order:
1. **First:** `respond`'s answer to a received frame (`replies`, built from `reply_of`), exactly as
   `net::respond` gives it. So everything `respond` answered before, an ARP request for our
   address or a ping, is still answered with the identical frame.
2. **Then:** frames `s` with `AllOk cfg cache s`. Each one meets `FrameOk` (`specs/Route.antt`):
   - Either it is exactly `arp_request cfg hop`: a broadcast ARP request from our MAC and IP.
   - Or it meets `IpOut`. The frame parses as Ethernet from our MAC with type 0x0800, and its
     payload parses as IPv4 from our IP. Its destination MAC is what the (new) ARP cache holds
     for `next_hop cfg ip.dst`. `next_hop` gives the destination itself if it is on our subnet,
     and the gateway otherwise.

The pieces behind it are:
- `route::route` and `route::flush` have the clause `Sent`. Lemmas `sent-none`, `sent-one` and
  `sent-trans` compose it.
- `route::next_hop`, `lookup`, `learn` and `arp_request` each equal their spec.
- `on_frame` uses `outcome-out`, which takes respond's `Outcome` to `Emitted`.

### `Stack::step`: the `arp_expiry` clause

`input ≡ Timer → (self.new.cache ≡ specs.age self.old.cache) × specs.Fresh self.new.cache`
(`specs/Route.antt`): the timer makes every entry one input older and drops those that reach
`arp_ttl` (300), so no entry is that old (`Fresh`). The `frames` clause sends frames only to the
hardware address the new cache holds. Not proved as one statement: that no frame ever goes to an
address learned 300 or more timer inputs ago. That would also need "inputs other than `Timer` and
ARP leave the cache alone" (true in the code: only `on_tick` and `route::learn` write it, and
`learn` gives the new entry age 0), which has no clause. Pieces: `route::age` (clauses `returns` and `fresh`, lemma `age-fresh`
in `lemmas/Route.antt`), `on_tick`, `on_timer`'s new `cache` clause (the cache is unchanged by
the slots' ticks).

### ICMP port unreachable

`port_unreachable` has `result ≡ specs.port_unreachable ports kind f` (`specs/Props.antt`): for
`UdpIn src h d` with `h.dst_port` not bound, `src` a host (`unicast_src`) and the frame at least 42
bytes, `Some (src, unreach_msg (take 28 (drop 14 f)))`, where `unreach_msg q` is type 3, code 3,
the Internet checksum of the message with that field zero (`net`'s `checksum` spec), four zero
bytes, then `q`; `None` otherwise. `on_frame` decides it before the datagram is handled and sends
it after (`send_icmp`); the frame is covered by the `frames` clause (an IPv4 frame from our
addresses to the next hop's cached hardware address). That the frame carries exactly that
message is tested, not proved.

### Resets

`table::reset_owed` has `result ≡ specs.reset_owed slots src h p` (`specs/Table.antt`: tcp's
`reset_reply` if `find` gives no slot, else tcp's `reset_for` on that slot's control block; proof
`table-reset_owed-returns`) and `form`: any reset it gives is in RFC 9293's form for the segment
(tcp's `ResetForm`). With tcp's `quiet`, a slot that owes a reset is left unchanged by its step.
The reset frames are covered by the `frames` clause like every other frame (`on_tcp` frames
proof: `sent-trans`). That the frame `on_tcp` sends carries exactly `reset_owed`'s header is
tested, not proved (the `frames` clause describes addresses, not TCP contents).

### `Stack::step`: the `slots` clause

It states `specs.SlotsMoved self.old.cfg input self.old.slots self.new.slots result`. It holds for
every slot index k. Either:
- **`Opens`:** the input is `Connect`, the slot was free, and it now holds a fresh `tcp::Conn`
  (`fresh local port iss`, empty buffer and queue) stepped once on `Open`. Nothing is delivered
  for k. Its local port is used by no slot that is not free (`port_taken`; lemma
  `port-taken-false`), so no live connection, TIME-WAIT included, shares it.
- **Or the slot is moved:** the new slot is `moved (slot_event cfg input old k) s`, and the bytes
  delivered for k (`delivered k result`, the concatenation of its `Data` outputs) are exactly what
  that step returned (`got`).

`moved` is the only way a connection changes. If the slot is in use, it replaces the connection
with `tcp::step`'s result on the event (`moved`, `specs/Table.antt`). Otherwise it leaves the slot
alone. So every `Conn` is stepped only by `tcp::step`, and tcp's theorems apply to it.

`slot_event` says which event each slot gets:
- **A received TCP segment** goes only to `find slots src h`: the first in-use slot whose remote
  IP, remote port and local port it names (`names`). It goes to that slot or to none, and every
  other slot gets no event (`segment_event`, `is_index`).
- **`Timer`** gives `Tick` to every slot.
- **`Write` and `Shutdown`** give an event only to the slot they name.
- **Everything else** gives no event.

The pieces behind it are:
- `table::drive` has the clause `Drove`.
- The lemmas are `drove-point`, `delivered-told`, `delivered-append`, `kind-moved-found`,
  `kind-moved-none`, `sweep-step`, `sweep-done` (the timer's loop), and `connect-found` and
  `connect-none` with `first-free-some` (Connect).

### `Stack::step`: the `told` clause

For a received frame, `result ≡ frame_told ports slots (classify cfg f)`. The application is told
one of two things:
- the datagram, for UDP to a bound port (`udp_told`);
- what the named slot's step told, for TCP.

### `Stack::step`: the `header_ok` clause

A TCP header that `classify` finds has its fields in their ranges (`HeaderOk`).

### `Stack::step`: the `in_order` clause (tcp's theorem, lifted)

It states `specs.InOrder self.old.cfg input self.old.slots self.new.slots result`. Take any slot k
holding s, any stream S with `length S < 2^31`, any `isn < 2^32`, and any D with
`ConnRecvInv S isn s.conn D`. Suppose `PeerHonest cfg S isn s input` holds. Then:
- **Either** `Connect` reused the slot (`Opens`). The slot was free, and its old connection is
  gone.
- **Or** the new slot n satisfies `ConnRecvInv S isn n.conn (D ++ delivered k result)`.

`ConnRecvInv` is tcp's connection invariant: `RecvInv` for the TCB, and every segment in the
connection's reassembly queue agrees with S at its position (`Honest`, header in range).
`RecvInv` says:
- the bytes delivered so far are a prefix of S;
- nothing is delivered before the SYN;
- RCV.NXT points just past them;
- once the FIN is taken, they are all of S.

**Old against new.** Before tcp's reassembly queue, `InOrder` took and gave `RecvInv S isn
s.conn.tcb D`. A queued dishonest segment could break that, so the invariant now carried is
`ConnRecvInv`, whose first component is that `RecvInv`. Every slot starts from `Conn::new` with
an empty queue (`queue`), where `ConnRecvInv` is `RecvInv` plus nothing, so over a run the old
conclusion is kept in full.

Applied at every step, starting from `Conn::new`'s `starts` and `queue` clauses, this gives the
result for one connection. The concatenation of all `Data(k, _)` outputs for it is, at every
point, a prefix of the peer's stream, in order, each byte once. After the peer's FIN, it is the
whole stream.

The proof is lemma `lifted-in-order` (`lemmas/Lifted.antt`). It uses `recv-moved`, `slot-facts`,
`segment-facts` and `index-names`, and calls tcp's `conn-in-order` on each step. tcp's range
hypotheses come from two places:
- `TcbOk` comes from the slots' range facts, via the run-time no-op `tcbs_ok(&[Slot])` and its
  clause `AllTcbOk`;
- `HeaderOk` comes from `header_ok`.

**What is assumed about the peer** (`PeerHonest`, `specs/Props.antt`). Every TCP segment that a
received frame carries and that names slot s's 4-tuple is `Honest` (tcp's sense) about S. That
means:
- its SYN is at isn;
- its data are S's bytes at the position its sequence number names;
- its FIN comes right after S.

The peer may resend, reorder and duplicate segments freely. Nothing is assumed about segments for
other 4-tuples, or about any other input. A third host that forges segments with this 4-tuple is
outside the assumption. That case is covered only by totality and by `slots`: such a segment can
still reach only that one connection, and only through `tcp::step`.

### The demo's I/O contract

This is in netd's style, in `demo/src/main.rt` and `demo/specs/Lib.antt`.
- `turn(st, net, input)` makes the step and writes its frames. It is proved to meet
  `always io { Own (Turning net cfg input io.old) io.log }`.
- Its result clause is
  `(frames) × Emitted cfg input st.new.cache [] frames × SentFrames net frames io.old io.new ok`.
  That means: while it runs and when it returns, its only system calls are one `write` on `/net`
  for each frame of `frames`, in order (`WroteFrames`). `frames` is exactly what `Stack::step`
  emitted, so each write is respond's reply or a `FrameOk` frame. After a failed write, a prefix
  has been written.
- `send_frames` has the same clauses for any list of frames. The proof is in
  `demo/proofs/Lib.antt`, with lemmas `wrote-snoc`, `take-snoc1` and `take-all` in
  `demo/proofs/Io.antt`.
- The main thread is the only one that writes to `/net`.
- The reader thread reads `/net` through a `std::fs::File` session (`Logged::read`) that claims
  nothing about its reads (`AnyCall`).

## What is only tested

- **Unit tests** (`src/tests.rt`, `tools/rbuild test //stack:all`, 11 tests):
  - ARP requests and pings are answered byte for byte as `respond` answers them.
  - A UDP datagram waits for ARP. An off-subnet one asks for the gateway. Both go out, to the
    peer's MAC, once the reply comes.
  - UDP is received only on bound ports.
  - Whole exchanges run against a `tcp::Conn` peer behind hand-built frames: a 300-byte response,
    a 30000-byte one (beyond the 16384-byte window), and two lossy runs (every 5th or every 3rd of
    our frames dropped). Each checks the exact bytes, the peer's close and the request received.
  - 200 garbage frames change nothing visible.
  - `arp_entry_expires_and_is_resolved_again`: an entry still answers after 299 timer inputs,
    is gone after 300; the next datagram sends an ARP request and waits, and goes when the
    reply comes (the new entry has age 0).
  - `udp_to_unbound_port_answered_with_port_unreachable`: the answer parses as IPv4 from us to
    the peer, protocol 1, 36 bytes, type 3, code 3, checksum 0, unused bytes 0, and bytes 8 to
    35 are the datagram's IP header and UDP header; after `Bind`, no answer.
    `udp_received_only_on_bound_ports` changed: it used to check that nothing was sent; now the
    datagram to the then-unbound port is answered, so it checks for exactly the ARP request that
    answer waits on.
  - `closed_port_answered_with_reset`: a SYN and an ACK to ports with no connection get
    RST|ACK (SEQ 0, ACK SEG.SEQ+1) and RST (SEQ SEG.ACK) with no data; an RST gets nothing.
  - `slots_freed_after_time_wait`: eight connections closed from our side wait out TIME-WAIT
    in their slots; with all eight there a ninth `Connect` is refused (`Full`); after 300 timer
    inputs every slot is `Ended`, free, and reused. The live connections' local ports are
    distinct.
- **QEMU** (`tests/stack.py`, in `tests/all.sh`). The demo makes three HTTP/1.0 GETs to a Python
  server on the host at 10.0.2.2:8089 (QEMU user networking). The script checks each byte count
  and FNV-1a hash against what it sent, that the server closed first, that the connection ended,
  and that each request arrived intact. The three GETs are:
  - `/small`: 302 bytes.
  - `/big`: 40042 bytes, more than the window.
  - `/close`: the server closes without answering.
- **QEMU, lossy** (`tests/stack.py --lossy`). The card is on a UDP backend. The script relays its
  frames to a user-network hub in the same QEMU and drops every 7th frame each way. One run
  dropped 21 frames, and every byte still came through. The run passes on 1 and on 2 CPUs.
  `/big` under loss took 23.5 s before the tcp2 work, 17.8 s with several segments per event and
  RTO backoff, and 14.6 s with the reassembly queue (fetch's lossy `/big`: 15.7 s, 16.5 s,
  10.6 s). After tcp3 (congestion window, RTT estimator, resets, ARP expiry, port
  unreachable): `/big` 14.5 s, fetch's 10.5 s, unchanged within noise, as expected with our side
  the receiver. See "Performance" below for why it is not about a second.

## What is not established

- **Timing.** Nothing about liveness or timing is proved.
- **The demo's control logic** (when to send the request, when to close) is not proved; only its
  writes to `/net` are.
- **The ticker.** `std::thread::sleep` (`nanosleep`) is `#[unconfined]` in std, and a spawned
  thread can't call a function with `io` clauses. So the ticker waits with
  `thread::park_timeout`, a timed futex wait that may return early. The main thread counts a
  tick only once `Instant` (`clock_gettime`) shows at least 150 ms since the last one.
- **The reader thread's reads** are not described by any contract (`AnyCall`).
- **Performance.** The lossy `/big` takes about 14.6 s. A frame trace of the relay (session
  scratchpad, `stack_trace.py`) shows the remaining time is the peer's, QEMU's user-network
  TCP (slirp), not ours:
  - a lost SYN-ACK: slirp drops our retransmitted SYNs while in SYN-RECEIVED and resends its
    SYN-ACK only after about 5.8 s;
  - each lost data segment: slirp's congestion window lets it send only 2 segments after the
    hole, so it gets 2 duplicate ACKs, not the 3 that start its fast retransmit, and it waits its
    retransmission timeout (about 1.4 s), 4 times in the run. Our side queues everything after
    each hole, so one resend fills it (the ACK jumps over the queued segments);
  - the relay itself polls each direction with a 50 ms timeout, adding up to 50 ms per frame.
  When our tcp is the sender (tcp's tick tests), one loss costs no tick and a burst of four
  costs 15 ticks.
- **Segment size.** Received segments are not checked against an MSS.
- **Not implemented:**
  - IP fragment reassembly: IPv4 fragments are still dropped (a fragment is handled as if it
    were a whole packet, so its checksum almost always fails);
  - ICMP errors other than port unreachable (no time exceeded, no protocol unreachable, no
    handling of received ICMP errors), and no rate limit on the ones sent;
  - choosing a source address;
  - more than one interface;
  - ARP refresh before expiry, and retrying an ARP request on its own (a waiting packet is
    asked for again only when something new is routed to the same hop);
  - DHCP (the address is fixed at 10.0.2.15).
- **`Connect` reuse.** `Connect` may reuse an `Ended` slot. The theorem's `Opens` case says so;
  there is no claim about the old connection after that.
- **Ports and ISNs.** Local ports cycle through 49152–65535, skipping any port a live slot uses
  (proved, `Opens`). ISNs advance by 2^24 per connection from `seed`. A port a slot that has
  `Ended` used may be chosen again at once: TIME-WAIT has already run out for it.

## netd's dropped pings (an open item from netd)

netd answered 110 of 200 back-to-back maximum-size pings. The likely cause is the nucleus's
receive side, not its 1024-entry queue limit. `nucleus/kernel.c` has `#define NRX 16`, and
`docs/RUNTIME_ABI.md` says that while all 16 receive buffers are full and unread, the device drops
frames. netd is single-threaded and writes each reply before its next read, with one frame in
flight at a time, so a burst of pings soon fills 16 buffers. This was found by reading the source
and was not confirmed by experiment.

## Mutation checks (tcp3)

- **Wrong reset sequence number** (`table::reset_owed` answering a segment for no connection with
  SEQ = SEG.SEQ instead of tcp's header): the build fails, `form` unproved for
  `table-reset_owed` (and its `returns` proof fails at `proofs/Stack.antt`).
- **ARP entries age** (spec and code drop entries at `e.age < arp_ttl` instead of
  `e.age + 1 < arp_ttl`, the lemma's case split adjusted): the build fails at `age-fresh`
  (`grind` cannot show `e.age + 1 < 300`).
- **The timer forgets to age the cache** (`dispatch` calls `on_timer`, not `on_tick`): the build
  fails, `arp_expiry` unproved for `dispatch`.
- **Port unreachable sent to bound ports too** (the `bound` test dropped from
  `udp_unreachable`): its `returns` clause fails.
- **Checksum bytes swapped** in `unreach_msg`: its `returns` clause fails.
