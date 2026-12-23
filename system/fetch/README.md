# fetch: name to bytes

The crate is the "fetch: name to bytes" item of `docs/STAGE5.md`. `Fetch` is one retrieval of an
`http://host[:port]/path` URL, driven over `stack::Stack`:
- resolve the host: a dotted quad skips DNS; any other name is asked for with a `wire` A query
  over UDP to the configured resolver, asked again on ticks, and the answer is matched by id and
  question;
- connect, send `wire::write_request`, feed `wire::ResponseParser`;
- finish when the response is complete or the peer closes;
- follow up to 5 redirects (`Location`, by the same rules);
- stop at a body cap and at a tick deadline, both parameters.

`Fetch` is pure: `Fetch::step` takes one event, steps the stack on the inputs that the spec machine
decided, and says how the fetch stands. The demo at `demo/` runs it on the nucleus.

Builds and tests (run from the worktree root):

```
tools/rbuild build //fetch/... //wire/... //stack/...  # the verdict: crate, tests, demo
tools/rbuild test //fetch:all                          # 9 unit tests
make build/fetch.elf build/nucleus.elf                 # the demo binary
python3 tests/fetch.py                                 # the demo on QEMU: six URLs
python3 tests/fetch.py --lossy                         # the same, every 7th frame dropped
```

`make test` runs both QEMU tests, from `tests/all.sh`.

## API

The code is in `src/lib.rt` (types, `Fetch::new`, `Fetch::step`), `src/machine.rt` (the machine,
one method per spec function) and `src/quad.rt` (dotted quads). The specs are in `specs/`:
`Machine.antt` (the machine), `Props.antt` (what a step guarantees), `Run.antt` (how the stack is
stepped) and `Quad.antt`.

- **`Params { resolver, dns_port, cap, deadline, retry, tries, seed }`.**
  - `resolver`: the DNS server's address. Queries go to its port 53, from our UDP port `dns_port`.
  - `cap`: the largest body accepted, in bytes.
  - `deadline`: the fetch fails on its `deadline`-th tick, counted from `Start` across redirects.
  - `retry`, `tries`: a query is asked again after `retry` ticks without an answer, `tries` times
    in all.
  - `seed`: the first query has id `seed + 1`, and each new name the next id.
- **`Fetch::new(url: &[u8], params) -> Fetch`.** It is not started. `url` may be any bytes: an
  unparsable URL fails at `Start`.
- **`Fetch::step(&mut self, stack: &mut Stack, ev: Event, frames: &mut Vec<Vec<u8>>, told: &mut
  Vec<Output>) -> Status`.**
  - `Event` is `Start`, `Tick` or `Out(stack::Output)`.
  - The stack's frames to send are appended to `frames`, and what the stack tells is appended to
    `told`.
  - **The caller must give every output of the stack to the fetch as an `Event::Out`, in the order
    the stack told it.** That covers the outputs of the caller's own steps (frames, the timer) and
    those in `told`. The demo keeps one FIFO queue for both.
  - The caller steps the stack on frames and on the timer itself (`Input::Frame`, `Input::Timer`),
    and gives the fetch `Tick`s.
  - **This deviates from the interface in `docs/STAGE5.md`**, which has no `told` parameter. The
    stack's answer to the fetch's own inputs (`Opened(k)` after `Connect`) has to reach the fetch
    somehow. Returning it through the same event path keeps every stack output on one ordered
    path, which the bytes-received theorem below relies on.
- **`Status`**:
  - `Pending`;
  - `Done(HttpResponse)` or `Failed(Error)`, each returned once, on the step that ends the fetch;
  - `Over`, on every later step.
- **`Error`** names every way a fetch can fail: `BadUrl`, `Https`, `BadName`, `NoAddress`,
  `DnsTimeout`, `NoSlot`, `Refused`, `Reset`, `Http(HttpError)`, `BodyTooLarge`,
  `TooManyRedirects`, `Timeout`.
- **`Transport`** sits between the connection and the parser. `outgoing` and `incoming` are the
  points where a TLS session is to go. Today it has one variant, `Plain`, the identity.
- **`quad::literal(&[u8]) -> Option<[u8; 4]>`**: four decimal parts of 1–3 digits, each at most
  255, separated by single dots.
- **Not in `wire` before**: `ResponseParser::body_len` (added to `wire`, with
  `ensures { result ≡ length self.now.body }`).

## What is proved

`tools/rbuild build //fetch/... //wire/... //stack/...` passes with no axioms, no `unsafe` and no
`#[unconfined]` in the crate or the demo. The crate is `#![total]`, so `Fetch::step` terminates
and never panics, on every event in every phase.

### The machine, and how the stack is stepped

The spec machine is `specs.react : Fetch → Event → Fetch` (`specs/Machine.antt`). It changes only
the fetch:
- the inputs for the stack go to `todo`;
- how the fetch stands goes to `status`.

Every method in `src/machine.rt` has the clause `self.new ≡ specs.NAME self.old …` for its
namesake. They are all proved by the default tactic (`proofs/Lib.antt`). `quad::literal` equals
`specs.ipv4_literal`, a byte-at-a-time machine (`specs/Quad.antt`).

`Fetch::step` has these two clauses:
- **`value`**: `self.new ≡ settled (react self.old ev)` and `result ≡ (react self.old ev).status`.
- **`stack`**: `Ran stack.old (react self.old ev).todo frames.old told.old stack.new frames.new
  told.new` (`specs/Run.antt`). The stack was stepped on exactly the inputs the machine decided,
  in order. Each step `Stepped` is everything `Stack::step` promises:
  - `config`;
  - `frames` (`Emitted`: respond's answer, and frames to cached next hops);
  - `slots` (`SlotsMoved`);
  - `in_order` (`InOrder`).

  `told` gained exactly the steps' outputs. The proof is the loop invariant of `run` and the lemma
  `ran-snoc` (`proofs/Run.antt`).

### What a step guarantees

The clauses below are stated in `specs/Props.antt` without the machine's internals. Each is
proved for every fetch and every event by a lemma in `lemmas/Machine.antt`. Most are one
`grind_qf` per kind of event. A few use helper lemmas (`begin-url`, `redirect-url`,
`conclude-url`, …). The clauses on `step` cite them (`proofs/Step.antt`). Below, g is
`react self.old ev`.

- **`inputs`** (`machine-inputs`): `Each (InputOk self.old ev g) g.todo`. Every input the stack
  was stepped on is one of these:
  - **`Connect a p`**:
    - p is the URL's port.
    - On a datagram event (`ConnectFrom`), the datagram arrived while resolving, to our DNS port,
      and parses (`wire::parse_response`) as a response with id equal to the fetch's query id,
      question name (`wire::dns::name_at d 12`) equal to the host, and rcode 0. a is its first A
      record, and the host is unchanged.
    - On any other event, a is the host itself, read as a dotted quad (`ipv4_literal g.host ≡
      Some a`).
  - **`Write k r`**: k is the connection the fetch held, which was still opening, so this is the
    only write. r is exactly `wire::write_request "GET" host path []` for its host and path.
  - **`Shutdown k`**: only of the connection the fetch held.
  - **`Bind p`**: only the DNS port.
  - **`UdpSend sp ip dp q`**: from the DNS port, to port 53 of the resolver. q is exactly
    `wire::query id host` for the id and host the fetch then holds.
  - Never a frame or the timer.
- **`url`** (`machine-url`; `Fetch::new` has it too): `HoldsUrl`. In every phase from resolving
  to receiving, the host, port and path are the parts of the URL text the fetch holds, as
  `wire::parse_url` reads it: not `https`, port 80 if none is given. So the request's host and
  path, and a literal address, are the URL's.
- **`query_kept`** (`machine-kept`): while resolving, the query's id and host do not change. So
  the id an answer is matched against is the id of the query that was sent.
- **`received`** (`got-step`, `got-open`; from `machine-fed` and `machine-opens`). Write
  `Got f D` for "the fetch's parser has read exactly D". Then:
  - while the fetch holds connection k before and after the event, `Got` goes from D to
    `D ++ data_for k ev`. `data_for k ev` is the bytes of an `Out(Data(k, b))`, and nothing for
    any other event;
  - a connection is taken up only on the stack's `Opened(k)`, with `Got … []`.
- **`answer`** (`got-answer`; from `machine-answer`). If `Got self.old D` holds for the fetch's
  connection k and the step returns `Done(r)`, then:
  - `wire::parse_http (D ++ data_for k ev) ≡ Ok r`;
  - `length r.body ≤ cap`.

  So a response returned is `wire`'s spec parser on exactly the bytes delivered on its
  connection, in order. By `wire`'s `cut-independence`, how they were cut makes no difference.
- **`status`** (`machine-status`):
  - a fetch that was over stays over, asks for nothing, and says `Over`;
  - otherwise the status is `Done` or `Failed` exactly when the fetch has just ended, and
    `Pending` if not.

  Every failure is a named `Error` (by its type).
- **`ticked`** (`machine-ticked`):
  - a `Tick` while under way either ends the fetch, or adds one to the count and leaves it below
    `deadline`;
  - no other event changes the count.

  So a started fetch is over after at most `deadline` ticks.

### With the stack: the bytes are the peer's stream

Suppose the caller keeps the rule above: every stack output goes to the fetch, in order. Then D
in `received`/`answer` is the concatenation of the stack's `Data(k, _)` outputs since
`Opened(k)`, which is `stack`'s `delivered k` over those steps. `stack`'s `in_order` clause
(tcp's theorem, lifted) applies to that same D: under `PeerHonest`, D is a prefix of the peer's
stream S, each byte once, and it is all of S once the peer's FIN is taken. Two consequences:
- a `Done(r)` returned on the peer's close (`CloseWait`) is `parse_http S`;
- a `Done(r)` returned at completion is `parse_http` of a prefix of S.

**The composition itself is not one theorem.** `Fetch::step`'s `received`/`answer` clauses and
`Stack::step`'s `in_order` clause are each proved. The step from "the caller gives every output, in
order" to "D is `delivered k` over all the stack's steps since `Opened(k)`" is not proved, because
the demo's control logic is not (see below).

### The demo's I/O contract

This is in `stack`'s demo style, in `demo/src/main.rt` and `demo/specs/Lib.antt`.
- `turn` steps the stack on a frame or the timer and writes its frames. It is proved
  (`Emitted … × SentFrames`): its only system calls are one `write` on `/net` for each frame
  `Stack::step` emitted, in order.
- `fetch_turn` steps the fetch and writes the frames of the stack steps it made. It is proved
  (`Ran … × SentFrames`): its only system calls are one `write` on `/net` for each frame those
  steps emitted, in order. The steps are on exactly the inputs the machine decided (`react`).
- So every write to `/net` is a frame `Stack::step` emitted.
- The reader thread's reads are not described (`AnyCall`), as in `stack`.

## What is only tested

- **Unit tests** (`src/tests.rt`, `tools/rbuild test //fetch:all`, 9 tests):
  - dotted quads, valid and invalid;
  - a literal URL: the `Connect`, outputs for other slots ignored, the exact request bytes, a
    response cut in three, then `Over`;
  - chunked and close-delimited bodies, a truncated body (`Http`), a reset (`Reset`);
  - the cap, both just over and exactly at it;
  - redirects: the `Shutdown` and the new `Connect`, a sixth redirect (`TooManyRedirects`),
    `https:` (`Https`), a 3xx without `Location`;
  - DNS: the exact query bytes, and answers ignored for the wrong port, id or question and for
    garbage. Then the matching answer, and NXDOMAIN (`NoAddress`);
  - query retries and `DnsTimeout`, and the deadline (`Timeout`, with a `Shutdown`);
  - refused URLs and names, `Full` (`NoSlot`), a refused connection;
  - one fetch through `Fetch::step` with a real `Stack`.
- **QEMU** (`tests/fetch.py`, in `tests/all.sh`). The demo fetches six URLs from a Python server
  at 10.0.2.2:8091:
  - `/small` by address;
  - `/big` (40000 bytes) by name;
  - `/chunked` (5000 bytes in 700-byte chunks) by name;
  - `/redirect`, a 302 to `http://www.fetch.test:8091/small`;
  - `/missing`, a 404;
  - `http://nowhere.fetch.test:8091/`, NXDOMAIN.

  The script checks:
  - each status, body length and FNV-1a hash;
  - that each of the 6 requests arrived exactly once, byte for byte as `write_request` writes it
    (`GET /small HTTP/1.1\r\nHost: 10.0.2.2\r\n\r\n`, …);
  - that every DNS query was one well-formed A query, for the two test names only.
- **DNS in the tests.** The card is always on a `dgram` netdev, relayed by the script to a
  user-network hub, as in `tests/stack.py --lossy`. The relay answers every UDP datagram to
  10.0.2.3:53 itself, from its own table (`www.fetch.test` is 10.0.2.2; anything else is
  NXDOMAIN), and never passes it on. So QEMU's resolver, and through it the host's, is never
  asked.
- **QEMU, lossy** (`tests/fetch.py --lossy`): every 7th frame each way is dropped, DNS answers
  included. A run dropped 26 frames. The names were asked 7 times in all, so retries happened,
  and every fetch still came through. It passes on 1 and on 2 CPUs.

## What is not established

**What is assumed about the network.**
- **An honest TCP peer on the connection's 4-tuple.** The bytes theorem above holds only under
  `stack`'s `PeerHonest`, which is tcp's `Honest` for every segment naming the connection's
  4-tuple:
  - its data are the peer's stream at the position its sequence number names;
  - its SYN is at the peer's ISN;
  - its FIN comes right after the stream.

  A host on the path that forges segments with that 4-tuple can choose the bytes. Beyond that,
  only totality and the clauses about our own outputs hold: the fetch's inputs, the cap, the
  status. The same goes for any peer that sends a response other than the server's. Nothing
  authenticates the server: this is plain HTTP.
- **DNS answers are unauthenticated.** Anyone who can put a datagram on the path to our DNS port,
  with the right 16-bit id and the question echoed, chooses the address we connect to. In
  detail:
  - the ids are sequential from `seed`, so they are predictable;
  - the answer's source address and port are not checked;
  - the A record used is simply the first one in the answer section. Its owner name, and any
    CNAME chain, are not checked;
  - there is no DNSSEC and no 0x20 case randomisation.

  The theorem only says that the address is the first A record of a datagram that matches the
  query's id and question.

**The fetch.**
- **Composing with the stack** is described above and not proved as one theorem. The fetch does
  not check that `Opened(k)` answers its own `Connect`. A caller that runs several fetches on one
  stack must route each `Opened`/`Full` to the fetch that asked.
- **Liveness.** Nothing says that a fetch completes. The deadline bounds the ticks it can take
  (`ticked`), not time: the demo's ticks come from `park_timeout`, checked against `Instant`, as in
  `stack`.
- **The cap** is checked after every delivered piece. The parser may hold one piece, at most a
  segment, beyond the cap before the fetch fails. Total memory is not bounded by a theorem (the
  head is, by `wire`'s `Bounded`).
- **Redirects:**
  - only absolute `http:` URLs in `Location` are followed. Relative references fail with
    `BadUrl`, and `https:` with `Https`;
  - every 3xx (301, 302, 303, 307, 308) is followed with `GET`, the only method;
  - the 3xx body is read to completion and dropped.
- **The request:**
  - `Host:` carries the host without the port;
  - no `Connection: close` is sent. A keep-alive server's response ends at its `Content-Length`
    or last chunk, and the fetch then closes;
  - a 1xx is refused (`wire`).
- **Closing.** After `Done` the fetch shuts its side and forgets the connection. tcp has no 2MSL
  timer, so a connection we close first stays in TIME-WAIT for good, and `Stack` slots are freed
  only when `Ended`. So a stack can run at most 8 fetch connections (redirects count) before
  `Connect` gives `Full` (`NoSlot`). The demo makes 6.
- **The demo's control logic** (the queue, when it stops) is not proved. Only its writes to
  `/net` are.
- **Not implemented:** `https:` (TLS goes in `Transport`), IPv6, AAAA records, DNS over TCP (a
  truncated answer is used as it is), more than one A record, and the URL forms `wire` refuses
  (userinfo, percent-encoding, a query without a path).

## Mutation checks

Each mutation was applied, `tools/rbuild build //fetch/...` was run, and the file was then
restored. Changes to spec and code together test the theorems. A code-only change tests the
`value` clauses.

| Mutation | Build | Failed at |
|---|---|---|
| Code only: `write_request(b"PUT", …)` | fails | `send_request` (code ≠ spec) |
| Request path is the host, in spec and code | fails | `machine-inputs` (Status case: `Write` not `write_request "GET" host path`) |
| DNS answer accepted without the id check, in spec and code | fails | `machine-inputs` (Udp case) |
| No body cap at conclusion, in spec and code | fails | `machine-answer` (Data and Status cases) |
| Each delivered piece fed twice, in spec and code | fails | `machine-fed`, `machine-answer`, `machine-inputs` |
| The tick never reaches the deadline, in spec and code | fails | `machine-ticked` |
| `run` appends nothing to `told` | fails | `run`'s loop invariant (`Ran`) |
| A retry takes a new id, in spec and code | fails | `machine-kept` |
| `done` leaves the phase, in spec and code | fails | `machine-status`, `machine-fed` |
| `Shutdown` of another slot (the id), in spec and code | fails | `machine-inputs` |

A first version of the request mutation passed: `InputOk` then said `request f ≡ Some r`, using
the machine's own `request`, which the mutation changed too. `InputOk` now names
`write_request [71, 69, 84] f.host f.path []` directly, and the mutation fails. `HoldsUrl` and
`Ticked` were rewritten the same way, so as not to use the machine's `port_or` and `active`.

Not caught by any theorem: a change to `specs.ipv4_literal` together with the code (for example
parts up to 256). `InputOk` states a literal address in terms of `ipv4_literal`, which is checked
against intent only by reading it and by the `dotted_quads` test.
