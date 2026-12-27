# fetch: name to bytes

The crate is the "fetch: name to bytes" item of `docs/STAGE5.md`, and the "https" item after it.
`Fetch` is one retrieval of an `http://host[:port]/path` URL, driven over `stack::Stack`:
- resolve the host: a dotted quad skips DNS; any other name is asked for with a `wire` A query
  over UDP to the configured resolver, asked again on ticks, and the answer is matched by id and
  question;
- connect, send `wire::write_request`, feed `wire::ResponseParser`;
- finish when the response is complete or the peer closes;
- follow up to 5 redirects (`Location`, by the same rules);
- decode the body from its content coding (`Content-Encoding: gzip` or `deflate`, with `flate`;
  the request says `Accept-Encoding: gzip, deflate`), added in wave 12;
- stop at a body cap and at a tick deadline, both parameters.

`Fetch` is pure: `Fetch::step` takes one event, steps the stack on the inputs that the spec machine
decided, and says how the fetch stands. The demo at `demo/` runs it on the nucleus.

`Secure` (`src/secure.rt`) is a fetch of an `http:` or `https://host[:port]/path` URL (port 443 by
default): on an `https:` connection it runs a `trust::Connection` for the host between TCP and
the machine. The request goes out through the session's `send`, only once the server is
authenticated; the parser is fed the application data the session reports. Redirects may move
between `http:` and `https:`. The trust anchors, the time and the randomness are parameters. The
demo at `https/` runs it on the nucleus against TLS servers on the host.

Builds and tests (run from the worktree root):

```
tools/rbuild build //fetch/... //wire/... //stack/...  # the verdict: crate, tests, both demos
tools/rbuild test //fetch:all                          # 19 unit tests
make build/fetch.elf build/https.elf build/nucleus.elf # the demo binaries
python3 tests/fetch.py                                 # the demo on QEMU: seven URLs
python3 tests/fetch.py --lossy                         # the same, every 7th frame dropped
python3 tests/https.py                                 # the https demo on QEMU: twelve URLs
```

`make test` runs the three QEMU tests, from `tests/all.sh`.

## API

The code is in `src/lib.rt` (types, `Fetch::new`, `Fetch::step`), `src/machine.rt` (the machine,
one method per spec function) and `src/quad.rt` (dotted quads). The specs are in `specs/`:
`Machine.antt` (the machine), `Props.antt` (what a step guarantees), `Run.antt` (how the stack is
stepped), `Quad.antt` and `Decode.antt` (content codings; code in `src/decode.rt`). `Secure` is in `src/secure.rt` (its types `Core` and `Secure` in
`src/lib.rt`), its specs in `specs/Secure.antt`.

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
- **`Error`** names every way a fetch can fail: `BadUrl`, `Https` (an `https:` URL given to a
  plain `Fetch`), `BadName`, `NoAddress`, `DnsTimeout`, `NoSlot`, `Refused`, `Reset`,
  `Http(HttpError)`, `BodyTooLarge`, `TooManyRedirects`, `Timeout`, `TlsFailed(alert)` (only from
  `Secure`: the alert the session sent or received; 80 if the session could not be made, reported
  no authentication, or the server closed TCP without close_notify while the session was live),
  `BadEncoding` (wave 12: the body is not in the coding its `Content-Encoding` names, decodes to
  more than the cap, or the coding is not `identity`, `gzip`, `x-gzip` or `deflate`).
- **`Transport`** is `Plain` or `Tls`, chosen by the URL's scheme. The machine deals in HTTP bytes
  for both (`outgoing` and `incoming` are the identity); with `Tls`, `Secure` runs the session.
- **`Fetch.tls`**: whether `https:` URLs may be fetched; `false` from `Fetch::new` (they fail with
  `Https`), `true` in `Secure`.
- **`Fetch::decide(&mut self, ev) -> (Vec<Input>, Status)`**: the machine's step without stepping
  the stack (`self.new ≡ settled (react self.old ev)`, the inputs are its `todo`, the status its
  `status`). `Secure` uses it.
- **`Secure::new(url: &[u8], params, anchors: Vec<Vec<u8>>, now: u64, entropy: Vec<[u8; 32]>) ->
  Secure`.** `anchors`: the DER certificates trusted, and nothing else is; `now`: YYYYMMDDHHMMSS
  (UTC); `entropy`: random values, two per TLS connection (12 cover a start and 5 redirects; a
  TLS connection with none left fails with `TlsFailed(80)`).
- **`Secure::step(&mut self, stack, ev, frames, told) -> Status`**, used exactly as
  `Fetch::step` (the same rule about `told`). **`Secure::is_over(&self) -> bool`.**
- **Readers** (added for `nav`): `Secure::url(&self) -> &[u8]` (ensures `result ≡
  self.core.fetch.url`), `Secure::is_tls(&self) -> bool` (ensures `result ≡ specs.is_tls
  self.core.fetch`, the machine's transport), `Secure::phase(&self) -> u8` and
  `Secure::slot(&self) -> u8` (the machine's phase and connection slot, as `Fetch`'s; no
  clause beyond safety).
- **`decode::decode_body(lim: usize, c: wire::Coding, b: &[u8]) -> Option<Vec<u8>>`** (wave 12):
  the body `b` in content coding `c` decoded, at most `lim` bytes of output for a compression.
  An empty body is itself in every coding; `Identity` is the body; `Gzip` is `flate::gzip` (one
  member, CRC-32 and ISIZE checked); `Deflate` is `flate::zlib` (RFC 9110's `deflate` is the zlib
  format), or, when the bytes are not a zlib stream, `flate::inflate` (raw DEFLATE, which some
  servers send: a deviation accepted on purpose); `Unknown` is `None`. The coding comes from
  `wire::content_coding` (`system/wire/README.md`).
- **POST (wave 17).** `Fetch::new_post(url, params, body: &[u8]) -> Fetch` (clause `value`: `result
  ≡ record (fresh url params) { post = true; body = body }`, and `url`) and `Secure::new_post(url,
  params, body, anchors, now, entropy)` (clause `fresh`, as `new`'s with `post` and `body`). The
  `Fetch` struct has two new fields, `post: bool` and `body: Vec<u8>` (`false` and empty from
  `new`). A POST writes `POST path HTTP/1.1`, `Host`, `User-Agent`, `Accept-Encoding`, then
  `Content-Type: application/x-www-form-urlencoded` and `Content-Length: n` (n = the body's
  length, `wire::decimal`), the empty line, and the body (`wire::write_request_body`).
  Redirects: every redirect followed is fetched as a GET without the body (so 303, and 301/302
  after a POST, continue as GET); a 307 or 308 answering a POST fails with the new error
  **`PostRedirect`** (with a `Shutdown`), never re-sent. A 307/308 after a GET is followed as
  before. (`nav` shows `PostRedirect` as "Form not sent again".)
- **Methods, body types and caller headers (wave 40).** `Fetch` has five new fields: `verb: u8`
  (0 GET, or POST when `post`; 1 HEAD, 2 PUT, 3 DELETE, 4 PATCH: `specs.method_of verb post`),
  `ctype` (the body's Content-Type; empty: `application/x-www-form-urlencoded`), `extra` (the
  caller's headers), `etag` and `since` (the cache's validators). `Fetch::with_request(verb,
  ctype, headers)` (clause: `result ≡ record self { verb; ctype; extra }`) and
  `Secure::with_request` / `Secure::with_validators(etag, since)` (record updates, anchors and
  time unchanged) set them. `fetch::forbidden(name)` (`specs.forbidden`, `specs/Headers.antt`)
  is true for a name scripts may not set: Accept-Charset, Accept-Encoding,
  Access-Control-Request-Headers/-Method, Connection, Content-Length, Content-Type, Cookie,
  Cookie2, Date, DNT, Expect, Host, If-Modified-Since, If-None-Match, Keep-Alive, Origin, Referer,
  Set-Cookie, TE, Trailer, Transfer-Encoding, Upgrade, User-Agent, Via (any case), and every name
  starting `proxy-` or `sec-`. The request is `METHOD path HTTP/1.1`, Host, User-Agent,
  Accept-Encoding, then for a body Content-Type (`ctype` or the form type) and Content-Length,
  then `allowed_only extra` (the caller's headers without the forbidden ones, in order), then the
  validators (`If-None-Match: etag`, `If-Modified-Since: since`, each only if not empty), then
  Cookie. Redirects: a 303 makes any method but HEAD a GET, and a redirect after a body is a GET
  without it (`next_verb`); other methods are kept (a DELETE followed through a 301 is a
  DELETE); the caller's headers are kept, the validators dropped. A 307/308 after a body still
  fails with `PostRedirect`.
- **The cache (wave 40, `src/cache.rt`, `specs/Cache.antt`).** `Cache::new()`,
  `Cache::lookup(url, now, tls) -> Lookup` (`Hit(HttpResponse)`, `Revalidate(etag, modified)`,
  `Miss`; clause `value`: `specs.lookup`), `Cache::store(url, &r, now, tls)` (`specs.store`),
  `Cache::renew(url, now, tls) -> Option<HttpResponse>` (`specs.renew` and `specs.after_304`),
  `Cache::len()`. `now` is clock seconds (nav: `clock_of` of the RTC); `tls` says the page is
  `https:` (lookup, renew) or the response came over TLS (store). Rules (RFC 9111, a subset):
  only 200 responses are stored, never with `Cache-Control: no-store`, never with a `Vary` other
  than `Accept-Encoding`, only with a freshness lifetime above 0 or a validator (ETag or
  Last-Modified), body at most `MAX_ENTRY` (128 KiB); the lifetime is `max-age`, else Expires
  minus Date, else Expires minus the time received, else 0; a lookup finds the entry for the URL
  (a new store replaces it); an `https:` lookup ignores entries fetched without TLS; an entry
  without `no-cache` and younger than its lifetime is a `Hit`; otherwise one with validators is
  `Revalidate`; otherwise `Miss`. A 304 (`renew`) makes the entry's age count from then. At most
  `MAX_ENTRIES` (16) entries; the oldest goes first. `private` is ignored (the cache is a
  browser's own).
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
    only write. r is exactly `sent_request f` (`specs/Props.antt`): for a GET (`f.post` false,
    every fetch `new` makes) `wire::write_request "GET" host path sent_headers` for its host and
    path, where `sent_headers` (written out there, not taken from the machine) is `User-Agent:
    rattle-os`, which names the system (added in wave 7 with `system/desktop`), then
    `Accept-Encoding: gzip, deflate` (added in wave 12: the codings `decode_body` decodes); for a
    POST, `wire::write_request_body "POST" host path (post_sent_headers (length body)) body`:
    the same headers, `Content-Type: application/x-www-form-urlencoded`, `Content-Length:
    decimal (length body)`, then exactly the body. **Restated in wave 17** (this one place): the
    clause was the GET statement alone; lemma `sent-get` (`f.post ≡ false → sent_request f ≡
    write_request "GET" …`) gives it back for every GET fetch. The machine's `request` is
    `unfoldable` (lemma `request-sent`: it is `sent_request`), so the other machine lemmas see it
    as one term.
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
  connection k and the step returns `Done(r)`, then `Decoded (parse_http (D ++ data_for k ev)) r
  cap` (`specs/Props.antt`): `parse_http (D ++ data_for k ev) ≡ Ok q` for a response q, and
  (`DecodedFrom q r cap`):
  - `r.status ≡ q.status` and `r.headers ≡ q.headers` (the headers as sent, Content-Encoding
    included);
  - `decode_body cap (content_coding q.headers) q.body ≡ Some r.body`;
  - `length q.body ≤ cap` (the body as sent, as before) and `length r.body ≤ cap` (decoded).

  So a response returned is `wire`'s spec parser on exactly the bytes delivered on its
  connection, in order, with its body decoded. By `wire`'s `cut-independence`, how they were cut
  makes no difference. **Restated in wave 12**: the clause was `parse_http (…) ≡ Ok r` and
  `length r.body ≤ cap`. That is now false for a compressed response (r's body is the decoded
  one), so it became `Decoded`; for a response with no `Content-Encoding` (or `identity`) the old
  statement follows: lemma `decoded-identity` gives `r ≡ q`, from `decode-identity`
  (`decode_body lim Identity b ≡ Some b`). `decoded-ok` takes `Decoded` apart for users.
  Nothing is weakened: the body as sent is still within the cap, and a body that does not decode
  is never returned (`Failed BadEncoding`, from `done_status`).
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

- **`posting`** (wave 17, `machine-posting`): `Posting self.old g`: if g posts, then the fetch
  before posted, with the same body and the same redirect count. So no step starts posting (a
  `new` fetch never posts), and a `new_post` fetch sends its body only to its first URL: every
  redirect followed is a GET without the body. Mutation: keeping `post` across a redirect (spec,
  code and the lemma records) fails `machine-posting`. That a 307/308 after a POST *fails*
  (rather than being followed as a GET) is the machine spec (`may_follow`, `refusal`, proved equal
  to the code) and a unit test, not a property in `Props`.

### Cookies (wave 18)

A `Fetch` holds a cookie jar (`jar`, `system/jar`) and a clock (`clock`, seconds since 1970).
`Fetch::new` gives an empty jar and clock 0; `Secure::with_cookies(jar, clock)` sets both;
`Secure::jar()` copies the jar back out. `Secure::set_jar(jar)` (wave 19, an addition; clause:
the machine is `record old { jar = jar }`, anchors and time unchanged) replaces the jar of a fetch
started or not, so that `nav`'s session can give each of its fetches its one jar before each step.

- **The request** (`specs/Machine.antt`): `request f` appends `cookie_part f`, a `Cookie` header
  whose value is `jar`'s `cookie_header f.jar f.host f.path (is_https f.transport) f.clock`, or
  nothing if that is empty. It goes after `Accept-Encoding` for a GET and after `Content-Length`
  for a POST. So every request carries it: the first one, each redirect's, and a form's POST.
- **The response**: `conclude_with` puts the response's Set-Cookie headers into the jar
  (`jar_after f hs = jar_take f.jar f.host f.path f.clock hs`) before anything else. On a redirect,
  the next request (to the `Location`) is written from the updated jar.
- **Restated: `InputOk` (`Write`) through `sent_request`**. `sent_request f` now writes
  `sent_headers ++ sent_cookies f` (GET) and `post_sent_headers n ++ sent_cookies f` (POST).
  `sent_cookies f` is `Cookie: v` with v = `sent_cookie_value f`, or nothing if v is empty.
  By `jar`'s theorems (a)–(c), v is exactly the serialisation of the jar's cookies that may go
  with that request, longer paths first.
- **Lemmas for the old statements**:
  - `sent-no-cookies`: `sent_cookie_value f ≡ [] → sent_request f ≡ sent_request_plain f`, where
    `sent_request_plain` is the wave-17 definition, word for word.
  - `empty-no-cookies`: an empty jar has no cookie to send.
  - `sent-get` (restated): now has the premise `sent_cookie_value f ≡ []`.
  - So the old theorem holds for every fetch made by `new` or `new_post`.
- `cookie_part` and `jar_after` are `unfoldable`, opened by `cookie-part-is` and `jar-after-is`
  (both in the `default_tactic`), as `request` is.
- **Mutation**: the request's Cookie header was taken with https always true, in the machine
  spec and the code (not in `Props`). The build fails at `request-sent`: the request is not
  `sent_request`.
- **Not a theorem**: that responses update the jar is the machine spec, proved `≡` the code. No
  `Props` property mentions the jar after a response, so dropping the update from spec and code
  together would build.

### Requests, framing and the cache (wave 40)

- **Restated: `sent_request`** (`specs/Props.antt`; `InputOk`'s `Write` case, so `machine-inputs`
  and `request-sent` now prove it). Old wording (wave 18):
  `sent_request f = cond f.post (write_request_body [80,79,83,84] f.host f.path (post_sent_headers
  (length f.body) ++ sent_cookies f) f.body) (write_request [71,69,84] f.host f.path (sent_headers
  ++ sent_cookies f))`. New wording: `sent_request f = cond f.post (write_request_body (method_of
  f.verb true) f.host f.path (body_sent_headers f.ctype (length f.body) ++ allowed_only f.extra
  ++ validators f.etag f.since ++ sent_cookies f) f.body) (write_request (method_of f.verb false)
  f.host f.path (sent_headers ++ allowed_only f.extra ++ validators f.etag f.since ++ sent_cookies
  f))`. So the bytes written are `render(method, target, headers, body)` with the caller's
  headers filtered. The old definition is kept word for word as `sent_request_w18`, and lemma
  **`sent-w18`**: `verb ≡ 0`, `ctype ≡ []`, `extra ≡ []`, `etag ≡ []`, `since ≡ []` give
  `sent_request f ≡ sent_request_w18 f` (so the old theorem holds for every fetch not given a
  method, type, header or validator).
- **Restated: `sent-get`** (now also needs `verb ≡ 0`, `extra ≡ []`, `etag ≡ []`, `since ≡ []`)
  and **`sent-no-cookies`** (now also needs `verb ≡ 0`, `ctype ≡ []`, `extra ≡ []`, `etag ≡ []`,
  `since ≡ []`); nav's `lemmas/Cookies.antt` passes those facts.
- **No forbidden header from the caller** (`lemmas/Headers.antt`): `allowed-only-ok`:
  `AllAllowed (allowed_only hs)` (every header kept has `forbidden name ≡ false`);
  `allowed-only-all`: a list with no forbidden name is kept whole.
- **Never a short body** (`lemmas/Framing.antt`, against `wire`'s spec parser): `no-short-body`:
  `parse_http bytes ≡ Ok r`, with the parser's `has_length` true, `chunked` false and a status
  other than 204 and 304, gives `length r.body ≡` the Content-Length. Proved by an invariant
  `len_ok` kept by every byte (`step-ok`, `feed-ok`). With the machine's `Answer` property (the
  response is the parse of the bytes), a fetch never reports a body shorter than its
  Content-Length: the parse ends in `Truncated` instead.
- **The cache** (`lemmas/Cache.antt`): every function of `src/cache.rt` is proved `≡` its spec.
  `lookup-hit`: `lookup es u now tls ≡ Hit r → HitOk es u now tls r`: some entry e of the cache
  has `e.url ≡ u`, `e.resp ≡ r`, `now < e.stored + lifetime r.headers e.stored` (received or last
  confirmed at `e.stored`, within the freshness lifetime its own headers give), no `no-cache`,
  and `tls ≡ true → e.tls ≡ true` (an `https:` page is only served from a response fetched over
  an authenticated connection). `lookup-check`: a `Revalidate et m` names the ETag and
  Last-Modified of such an entry. `renew-ok`: what `renew` returns is the stored response of an
  entry for the URL (from TLS when `tls`). `store-bounded`: `length es ≤ MAX_ENTRIES →
  length (store es u r now tls) ≤ MAX_ENTRIES`. That `e.resp` is what a server sent for `u` is
  what nav's `req_status` does (it stores the response the fetch got at that address), not a
  clause.

### Content codings (wave 12)

- **The machine** (`specs/Machine.antt`): a response the fetch ends with goes through `done`,
  whose status is `done_status cap r` (`unfoldable`, so the machine's other lemmas treat it as
  one term): `Done` of r with the body `decode_body cap (content_coding r.headers) r.body`, or
  `Failed BadEncoding` if that is `None`. The body as sent is first checked against the cap as
  before (`conclude_with`). A redirect's own body is never decoded (it is dropped).
- **`decode_body`** (`specs/Decode.antt`, `src/decode.rt`): clause `value`, `result ≡
  specs.decode_body lim c b`; clause `limited`, `length b ≤ lim → result ≡ Some d → length d ≤
  lim`. The spec writes the bound visibly (`within lim (gzip lim b)`: `Some d` only if `length d ≤
  lim`), and the code calls `flate::gzip(b, lim)` with no check of its own: the proof that the
  code equals the spec is flate's `limited` clause. So the limit on the decoded size comes from
  flate; a mutation that makes `within` strict (`ltb`) fails `decode_body`'s `value` clause.
- Lemmas (`lemmas/Decode.antt`, `lemmas/Machine.antt`): `decode-limited`, `decode-identity`,
  `done-finished`, `done-answer`, `redirect-answer`, `conclude-with-answer`, `conclude-answer`,
  `after-feed-answer`, `status-answer` (the last two answer `machine-answer`'s Data and Told
  cases by hand: the added case split made `grind_qf` give up there), `decoded-identity`,
  `decoded-ok`. `done-status-is` (unfolding `done_status`) is in the default tactic's ruleset,
  so the code's `done_status` is proved by the tactic.
- **`nav`**: its lemma `done-held` named the old `machine-answer` type in a `λ`; that one proof
  line now names `Decoded` (its statement is unchanged), beside the new error's match arm.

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

### https: `Secure`

Specs: `specs/Secure.antt`; lemmas: `lemmas/Secure.antt`; the answers to the code's goals:
`proofs/Secure.antt`. `Secure` holds a `Core`: the machine (`fetch`), the session of the last TLS
connection (`session: Option<trust::Connection>`), whether it is live on the connection the
fetch holds (`live`, in slot `slot`), the anchors, the time, the entropy.

**The machine.** `Fetch`'s spec machine is the same, with three changes, each an addition: a
`tls` flag (`https:` URLs fail with `Https` unless it is set, as before for a plain `Fetch`), the
`Tls` transport and port 443 for `https:` URLs (`HoldsUrl` now says `transport ≡ cond u.https Tls
Plain`, the port is 443 or 80 by scheme, and `https → tls`), and `react_fail f a`: the session
failed with alert a, so the connection is closed and the fetch fails with `TlsFailed a`. The
clauses of `Fetch::step` are unchanged in meaning (`url`'s `HoldsUrl` is stronger).

**The invariant `Bound`** (the struct invariant of `Secure`, `BoundAhead s []`):
- **live session** (`LiveAhead`): if `live`, the session exists, it checks the server against
  exactly the anchors given (`parse_all anchors ≡ Some c.trust.anchors`) at the time given, the
  fetch holds the connection in `slot` with transport `Tls`, the session's server name is the
  fetch's host, and the parser has read exactly `c.received`, all the application data the
  session reported (`Got fetch D` with `c.received ≡ D`);
- **no request before authentication**: an `https:` fetch in phase RECEIVING (the phase the
  machine enters when it writes its request, which `inputs` says is its only write) has a live
  session with `trust`'s `Authenticated` for its client;
- **before the session**: an `https:` fetch that holds a connection without a live session is
  opening it, and its parser has read nothing;
- `HoldsUrl` and `tls ≡ true`.

**The clauses of `Secure::step`**:
- **`done`**: `result ≡ Done r` and the fetch's transport is `Tls` → `SecureDone`: there is a
  session c with `Authenticated c.trust.anchors c.trust.now c.client`, c checks against
  exactly the anchors and time given to `new` (`Anchored`, and the `config` clause below), its
  server name `c.client.name` is the fetch's host, which is the host of its (final, after
  redirects) URL, an `https:` URL (`UrlHost`); and `c.received ≡ D ++ E` with `Decoded
  (parse_http D) r cap` (restated in wave 12, as `answer`: it was `parse_http D ≡ Ok r` and
  `length r.body ≤ cap`; the meaning is unchanged but for the decoding). D is everything the
  session reported up to and including the event on which the response completed; E is what it
  reported after that in the same step (records that arrived in the same segment).
- **`request`**: transport `Tls` and phase RECEIVING → live and `Authed` (from `Bound`).
- **`config`**: the anchors and the time do not change.
- **`plain`**: if the transport is `Plain` before and after the event (an `http:` URL), the step
  is `Fetch::step`: `self.new.core.fetch ≡ settled (react old ev)`, the status is `react`'s, and
  `Ran stack.old (react old ev).todo …`: the stack was stepped on exactly the machine's inputs.

`Authenticated` is `trust`'s statement (`system/trust/README.md`): the chain parsed and was
accepted for `c.client.name` under the anchors at the time (`ChainOk`), the CertificateVerify was
checked under the leaf's key over the transcript (`SignedBy`), and the server's Finished was
checked (`HandshakeOk`).

**How it is proved.** The code mirrors the specs. `dispatch` decides who handles a raw event
(`specs.dispatch`): on the TLS connection the fetch holds, bytes go to the live session (or are
dropped before it starts), TCP established starts the session (or is ignored), and TCP closed by
the server while the session is live is a failure; everything else goes to the machine (`op`:
`decide`, then the inputs through the session by `wrap`, then the stack). Each part has a
relation in the specs (`Op`, `OpFail`, `OneRel`, `KeptC`, `Kept`) proved by the default tactic,
and the lemmas prove what each part keeps:
- `op-ok` (with `op-live`, `op-recv`, `op-idle`, `op-done`): one machine step on an event that is
  `Ready` keeps `BoundAhead` (the event's bytes on the slot moving from `ahead` to the parser),
  a live session means the status is `Pending`, and a `Done` is a `SecureDone`. `Ready` says: the
  event's bytes on the live slot are the first of `ahead`; TCP-established and bytes on a TLS
  connection reach the machine only from a live, authenticated session; nothing is delivered
  before the session starts. `ready-raw` proves raw events that `dispatch` sends to the machine
  are `Ready` (`dispatch-data`, `dispatch-up`, `dispatch-dataon`); `ready-data`, `ready-up`,
  `ready-close` the session's events, under a runtime `authenticated()` check (`authed`).
- `fail-ok`: the same for `react_fail`.
- `open-ok`: starting the session (`Trust::new`'s `made`, `Connection::new`'s `made` and
  `empty`, `start`'s `same` and `kept`) gives a live session with `received ≡ []`.
- `tls-in-ok`: the session's `step` (`trust`'s `same`, `authenticated`, `received`, `name`)
  keeps everything, with `ahead` the data of its events.
- `one-ok`, `skip-ok`: the loop over the session's events (`events`, loop invariant `LoopOk now.c
  (app_data remaining) acc`).
- `pass-ok`, `fail-bound`: the cases of `step_core`.

Where the request goes: `through_one` gives a machine `Write` on the live slot to `seal`, which
calls `Connection::send` and has `requires { Authenticated … }`; writes for any other slot are
dropped, and with no live session on a TLS connection all writes are dropped (`no_writes`). That
the request bytes reach the stack only as `send`'s records is by reading `through_one`, not a
theorem (see the mutation table).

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

### Wave 66: the modern fetch, persistent connections, header policy

Nothing here changes an existing entry point: `Fetch::new`, `Fetch::new_post`,
`Fetch::with_request`, `Secure::new`, `Secure::with_request`, `Fetch::step` and `Secure::step`
keep their signatures, `ensures` and behaviour. A fetch is *modern* only if its caller says so
(`modern` is false from `new`, `new_post` and `fresh`).

**New API (what `nav` should call to opt in).**
- `Fetch::modern(self) -> Fetch` and `Secure::modern(self) -> Secure`: the same fetch, made
  modern. For a page or a script request nav would write `Secure::new(url, params, anchors,
  now, entropy).modern()` (and `.with_request(verb, ctype, headers).modern()` for one with a
  verb), then step it exactly as today. A modern fetch: sends `Accept-Encoding: gzip, deflate, br`
  on https only (plain http keeps `gzip, deflate`); decodes `Content-Encoding: br` and lists of
  up to `MAX_CODINGS` = 4 codings (`gzip, br`) through `decode_all`, within the same cap; parses
  strictly (`wire`'s `ResponseParser::with_mode(true, head)`: 1xx other than 101 skipped (100 and
  103 ignored), 101 refused (`Unsupported`), Transfer-Encoding with Content-Length refused
  (`Malformed`), at most `MAX_HEADERS` = 100 header lines (`TooLarge`), a HEAD response has no
  body); and fails (`Http(Malformed)`) if a byte arrives on its connection before its request is
  written.
- `fetch::pool::Pool` (plain http only): `Pool::new(fetch, again)`, `Pool::begin(fetch, again)`
  for the next fetch, `Pool::step(stack, ev, frames, told) -> Status` in place of
  `Fetch::step`, `Pool::fetch()`, `Pool::idle_count()`, `Pool::counts() -> (opened, reused,
  retried)`. `again` is a copy of the fetch to retry with (`None`: never retried). A connection is
  kept after a response only if `pool::reusable` (`specs.reusable`): the fetch is modern and
  plain, the response ended by its framing (Content-Length, chunked, or no body: 204, 304,
  HEAD), no byte came after it (`has_surplus` false), no `Connection: close`, fewer than
  `MAX_USES` = 100 requests on it, fewer than `MAX_IDLE` = 4 idle connections. An idle
  connection serves only the same host and port (`serves`), and is dropped after `IDLE_TICKS`
  = 25 ticks or when the server closes it. A fetch on a reused connection is retried once on a
  fresh connection only if `may_retry`: the connection was reused, no response byte came, it was
  not retried already, and the method is idempotent and not a POST (`retryable`: GET, HEAD,
  DELETE; PUT, which carries a body, is not). nav would keep one `Pool` per browser session for plain http fetches made modern
  (`Pool::new(Fetch::new(url, params).modern(), Some(copy))`), and step it instead of the fetch.
  https fetches keep using `Secure` (no reuse: see below).
- `fetch::policy`: `retry_after(headers, now)` (Retry-After as seconds to wait),
  `end_to_end(headers)` (hop-by-hop headers and those a Connection header lists dropped),
  `referer(from, to)` (strict-origin-when-cross-origin), `origin_for(post, verb, from)` (Origin
  on methods other than GET and HEAD), `location_fragment(from, loc)` (a Location without a
  fragment keeps the old URL's). `fetch::cache::fresh_life`, `current_age`, `fresh_left`
  (RFC 9111 4.2 with a heuristic of 10% of Date minus Last-Modified, at most `HEURISTIC_MAX`
  = 86400 s). Each is proved equal to its spec; the machine and `Cache` do not call them.

**Theorems.**
- `attribution` (`lemmas/Attribution.antt`, statement `Attributed` in `specs/Trace.antt`): for
  a modern fetch that holds no connection, and any trace of events `evs ++ [d]` after which it
  is `Done r`, the trace splits as `A0 ++ A1a ++ w ∷ A1b ++ [d]` where the fetch took its
  connection k up at the end of `A0` (`Taken`), held k throughout (`Held`), no byte arrived on k
  in `A1a ++ [w]`, `w` is the event on which the fetch wrote its request on k (`Sent`: its only
  input is `Write k` of the request's bytes), and `r` is the response parsed (in the fetch's
  mode) from exactly the bytes that arrived on k after the write (`bytes k (A1b ++ [d])`),
  decoded. So a response is attributed to a request only if it came on the connection the request
  was written to, after it, and the connection had no unread byte before; else the fetch fails.
- Request bytes, restated (`specs/Props.antt`). Old: "the request is `write_request` of GET,
  the host, the path, `User-Agent: rattle-os`, `Accept-Encoding: gzip, deflate`, …". New: the
  same with `Accept-Encoding: ae_for (asks_br f)`, where `asks_br f = f.modern && is_https
  f.transport`. The old wording is kept word for word as `sent_request_w40` and
  `sent_request_w17`, with `sent-w40`, `plain-w17` (equal when `asks_br f ≡ false`),
  `plain-no-br` and `old-no-br` (a plain fetch, and one not made modern, never ask for `br`) and
  `plain-w40`.
- `SecureDone` (the padlock theorem for a `Done`), restated: old, "`D` is a prefix of the
  session's data and `r` is `parse_http D` with its body decoded"; new, "`r` is `finish (feed
  (start_with st h) D)` with `ModeOk modern st h` (the old mode, where it is `parse_http D`,
  unless modern), its body decoded by `decode_all`". `secure-done-old` gives the old wording for
  a fetch not made modern. Fetch's `answer` likewise reads `specs.parse_from`; `parse-from-old`
  gives the old.
- `decode-all-limited` (a decoded body is within the cap), `decode-all-old` (one coding decodes
  as before), `heuristic-bounded`, the redirect table (`redirect-keeps`, `redirect-303-head`,
  `redirect-303-get`, `redirect-post-get`, `redirect-post-307`, `redirect-limit`: 301/302/307/308
  keep the method, 303 makes all but HEAD a GET, a POST becomes a GET, 307/308 after a POST are
  not followed, at most 5 hops), `referer-downgrade` and `referer-cross`.

**Only tested.** `Pool::step` has no `ensures`: that it hands the fetch every stack output on its
connection, keeps connections only when `reusable` says so, and retries only when `may_retry`
says so, is tested (`pool_keeps_and_reuses`, `pool_drops_and_retries`, and `tests/keep.py` on
the nucleus: 18 requests on 7 connections checked byte for byte with the connection they came
on, keep-alive across Content-Length, chunked and 204, br and `gzip, br` bodies made by node's
zlib, 103 Early Hints, HEAD, a smuggled second response (answered from the first, connection
dropped), a server closing a kept connection at the next request (GET retried once on a fresh
connection; POST not, `Http(Truncated)`), Transfer-Encoding with Content-Length
(`Http(Malformed)`), `Connection: close`, an idle connection closed by the server). The
attribution theorem covers each fetch the pool drives, as a trace of machine events.

**TLS session reuse** was not done in wave 66 (the obstacle: `Bound`/`LiveAhead` and
`SecureDone` said the session's data was `D ++ E` from its start). Wave 68 restates them with a
prefix and does it: see below.

**Only tested (wave 66), now proved (wave 68):** `Pool::step` has `ensures kept`, `retry` and
`once` (below).

### Wave 68: TLS sessions kept between fetches (`spool.rt`)

**What nav should call.** Nothing changes for a caller that does not opt in: `Secure::new`,
`Secure::step` and their clauses (`done` is still the wave-66 `SecureDone`) are as before.
- **http** (modern fetches, connections kept): one `fetch::pool::Pool` per browser session.
  `Pool::new(Fetch::new(url, params).modern(), Some(copy))` for the first fetch,
  `Pool::begin(Fetch::new(url, params).modern(), Some(copy))` for each next one, and
  `Pool::step(stack, ev, frames, told)` in place of `Fetch::step` (every output of the stack
  given back as `Event::Out`, in order, as for `Fetch::step`). `copy` is a second
  `Fetch::new(url, params).modern()` (or `None`: never retried). `Pool::counts()`,
  `Pool::kept()`.
- **https** (sessions kept): one `fetch::spool::SecurePool` per browser session.
  `SecurePool::new(Secure::new(url, params, anchors, now, entropy).modern(), Some(copy))`, then
  `SecurePool::begin(Secure::new(..).modern(), Some(copy))` for each next fetch, and
  `SecurePool::step(stack, ev, frames, told)` in place of `Secure::step`. Each `Secure` gets the
  session's anchors and the current time as today; `entropy` is used only if a new session is
  made. `SecurePool::step`'s `done` is `specs.DoneOk` of its core, that is `SecureDoneP` for a
  response to an `https:` URL (below), not `SecureDone`: nav's `bound.3` (`HoldsUrl`) is
  unchanged, and where nav reads the padlock from `SecureDone` it reads the same parts from
  `SecureDoneP` (authenticated, `Anchored`, name ≡ host, `UrlHost`, the response decoded from
  `feed (start_with st h) D`), with the session's data `P ++ D ++ E` instead of `D ++ E`.
  `SecurePool::is_over()`, `url()`, `counts() -> (opened, reused, retried, kept)`,
  `is_reused()`, `idle_count()`. An `http:` fetch (or redirect) run in a `SecurePool` opens its
  own connection, as in `Secure`; nav can keep a `Pool` beside it for plain http.

**How it works.** The pool holds the fetch's `Core` with the invariant `Bound`, as `Secure`
does, and steps it with `Secure::step`'s own function. In pool mode (`keep`) the core does not
give the stack a TLS fetch's `Connect` (it notes it: `asked`) nor, after a response on the live
session, the `Shutdown` of its connection (`held`); the pool decides both (`withhold`).
- A `Connect` is answered with an idle session if one `fits`: `serves_tls` (a modern `https:`
  fetch, the same host byte for byte, the same port), the same address the fetch asked for,
  fewer than `MAX_USES` requests, and `young` (made at most `MAX_AGE` = 10000, one hour of the
  YYYYMMDDHHMMSS clock, before the fetch's time, never after it). `adopt` (`secure.rt`) then
  checks that the session authenticated its server, accepts the server's chain again under the
  fetch's anchors at the fetch's time (`trust`'s new `Connection::recheck`: every certificate's
  validity, notAfter included, at the new time; the signatures checked again), checks the
  session's server name against the fetch's host, tells the fetch the slot opened, makes the
  session its live session with `pre` = the session's data so far, and tells the fetch the
  connection is established. If a check fails before the fetch is told anything, the session is
  shut and a new connection made (the `expired` case in the rig).
- A withheld `Shutdown`: the session is kept (`parks`; idle at the next `begin`) only if
  `reusable_tls` holds: `reusable`'s rules for the response (certain framing, read whole, no byte
  after it in the parser, no `Connection: close`, uses and idle count below their bounds), the
  session still Established (`is_connected`: no close_notify received or sent), and no
  application data after the response (`received_len = pre + got`). Otherwise close_notify and
  `Shutdown` (`close_held`). A kept or idle session that gets any byte (a close_notify, data no
  request asked for) or news of its connection is shut and forgotten; one idle for `IDLE_TICKS`
  is shut.
- A fetch that failed on a reused session before any byte of a response (`got` 0) is tried once
  more on a new connection from its copy if `may_retry`.

**Theorems (all proved; `specs/Secure.antt`, `lemmas/Secure.antt`, `proofs/Secure.antt`).**
- **Item 1, the invariant with a prefix.** Old `LiveAhead s A`: "the session's data is
  `D ++ A`, D what the parser read (`Got s.fetch D`)". New: "`(P : List ℕ) × (D : List ℕ) ×
  (length P ≡ s.pre) × (c.received ≡ P ++ D ++ A) × Got s.fetch D`", plus (item 3) `D ≡ []` in
  OPENING, `s.sent ≡ s.pre` in RECEIVING, `s.got ≡ capped (length D)`, `s.mirror ≡
  s.fetch.parser`; `Bound` gains `SessionAnchored` (a session held is under the fetch's anchors).
  `SecureDoneP` (new): "the session authenticated the server (`Authenticated c.trust.anchors
  c.trust.now c.client`) with `AnchoredP` (anchors parsed from the fetch's, time the fetch's),
  name ≡ host, `UrlHost`, data `P ++ D ++ E` with `length P ≡ s.pre`, r decoded from `finish
  (feed (start_with st h) D)`, and (item 3) `modern → s.sent ≡ s.pre`, `s.got ≡ capped (length
  D)`, `s.mirror ≡ feed (start_with st h) D`". `DoneOk` now says `SecureDoneP`. The old
  `SecureDone` is unchanged, word for word, and follows for P = [] (`pre ≡ 0`):
  `secure-done-fresh : s.pre ≡ 0 → SecureDoneP s r → SecureDone s r`, `done-ok-fresh`. `Secure`
  gains the invariant `fresh` (`pre ≡ 0`), so `Secure::step`'s `done` is still `SecureDone`.
  `op`, `feed`, `events`, `one`, `open`, `tls_in` re-proved (`op-live`, `op-done`, `open-ok`,
  `tls-in-ok`, `one-ok`, `up-ok`); `trust::Connection` moves between fetches unchanged except by
  `recheck` (anchors and time) and `close`.
- **Item 2, the padlock per reused connection.** `adopt-op` (with `adopt-ok`): the core after
  `adopt` is `Bound` and `DoneOk`; so a response on a reused session satisfies `SecureDoneP`:
  authenticated under **this fetch's anchors at this fetch's time** (the chain checked again at
  the take-over: `recheck`'s `took` and `authenticated` clauses; `AnchoredP` is now `(parse_all
  s.anchors ≡ Some c.trust.anchors) × (c.trust.now ≡ s.now)`, unconditionally), for **exactly
  the URL's host** (`c.client.name ≡ s.fetch.host`, checked with `same`, `same-equal`: no
  coalescing onto another host the certificate covers), scheme https (`s.fetch.transport ≡
  Tls`). No reuse after the certificate's notAfter follows from the recheck (a chain with a
  certificate out of its validity at the new time is not `Accepted`). Same port, same address,
  and the maximum age are the contracts of `serves_tls`, `young` (equal to their specs) and the
  code of `fits`, not a theorem about the session (see "not established").
- **Item 3, attribution over the decrypted stream.** `Ready` gains: the news that the
  connection is established (on which the machine writes its request) comes with nothing
  reported and not yet given (`ahead' ≡ []`; `one` defers the handshake's end to `up`, after the
  input's other events, and data in that input fails the fetch), and no data reaches the parser
  in OPENING (`one` gives data only in RECEIVING). With `Counted` (`op` keeps `got`, `mirror`, and
  `sent` = the session's data length at the step OPENING → RECEIVING), `SecureDoneP`'s last parts
  say: the response is parsed from exactly D, the plaintext that arrived after the request was
  written (`s.sent ≡ s.pre ≡ length P`: P is all the session had reported when the request went
  out, and D starts right after it), with no unread plaintext before it. A body delimited by the
  connection's end still needs close_notify: a TCP FIN while the session is live fails the fetch
  (`dispatch` 4), and the machine's close comes only from `PeerClosed` (`OneRel`). A session that
  received close_notify is never kept (`reusable_tls` requires `est_phase`, false once Closed).
- **Item 4, the pools' decisions.** `Pool::step` (plain): `ensures kept` — a connection is kept
  (`parks` changes) only on a step returning `Done r` with `reusable fetch mirror r uses n`
  true; `ensures retry` — a retry (`retries` changes) only if `may_retry (settled (react fetch
  ev)) reused (saw seen fetch ev) retried` held, `retried` false before and true after; `ensures
  once` — once retried, never again. `SecurePool::settle` (where the https decisions are made):
  `kept` with `reusable_tls` of the session then, `retry` with `may_retry fetch reused (got > 0)
  retried`, `once`; `SecurePool::step`: `done` (`DoneOk`) and `once`.

**Tested (`tests/keep.py`, second part, `build/tlskeep.elf`).** Two TLS 1.3 servers (Python's
ssl) count handshakes and log every decrypted request with its session: three requests on one
session (t1–t3, one handshake); stray data on an idle session (dropped; the next fetch makes a
new session and gets its own response); a second response in the same session (`surplus`: the
first answered, the session not kept); close_notify on a kept session (dropped); a body ended by
close_notify (answered, not kept); reuse ten minutes later (the chain checked again); at 12:40,
after the leaf's notAfter (12:30), the idle session is not used and the new handshake fails
(`TlsFailed(42)`); a session two hours old is not used (`young`); a server closing a reused
session at the next request (the GET tried again once on a new session). 18 lines, 18 requests
on 8 sessions, 9 handshakes attempted, each checked.

## What is only tested

- **Unit tests** (`src/tests.rt`, `src/decode_tests.rt`, `tools/rbuild test //fetch:all`, 17
  tests):
  - content codings (`src/decode_tests.rt`, generated by `gen/gen_decode_tests.py` from Python's
    gzip and zlib): `decode_body` on gzip, zlib and raw deflate, a gzip body under `deflate` and
    the other way round, a bad CRC-32, `Unknown`, the limit at and one below the decoded size,
    empty bodies; through the machine: gzip, `deflate` (zlib and raw), chunked with gzip, no
    Content-Encoding (the gzip bytes are the body), the decoded size at and over the cap,
    `br`, a broken body and two Content-Encoding headers (`BadEncoding`, with a `Shutdown`), an
    empty 204 under `br`, a 302 under `br` (followed: its body is not decoded), and a gzip body
    ended by the peer's close;
  - POST (wave 17): the exact request bytes with Content-Type, Content-Length and the body (and
    `Content-Length: 0` for an empty body); a 303 and a 302 after a POST followed as a GET (the
    exact GET bytes on the next connection); 307 and 308 after a POST fail with `PostRedirect`
    and a `Shutdown`; a 307 after a GET is followed;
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
  - one fetch through `Fetch::step` with a real `Stack`;
  - `Secure`, with a real `Stack` and the server's side given by hand (no TLS server is written
    in Rattle): an `http:` fetch to `Done`; an `https:` fetch (port 443, transport `Tls`) whose
    TCP comes up: the session starts and takes two random values, the request is not sent (phase
    stays OPENING), a second "established" changes nothing, and a plaintext HTTP response is not
    taken for one (`TlsFailed`); failures with no randomness left, an anchor that does not parse,
    and TCP closed by the server during the session (`TlsFailed(80)` each); bytes before the
    session starts are dropped; a redirect from `http:` to `https:` (transport `Tls`, port 443).
- **QEMU** (`tests/fetch.py`, in `tests/all.sh`). The demo fetches seven URLs from a Python server
  at 10.0.2.2:8091:
  - `/small` by address;
  - `/big` (40000 bytes) by name;
  - `/chunked` (5000 bytes in 700-byte chunks) by name;
  - `/redirect`, a 302 to `http://www.fetch.test:8091/small`;
  - `/missing`, a 404;
  - `http://nowhere.fetch.test:8091/`, NXDOMAIN;
  - `/gzip` by name: 30000 bytes of text sent with `Content-Encoding: gzip` (2128 bytes on the
    wire); the demo prints the decoded length and hash.

  The script checks:
  - each status, body length and FNV-1a hash;
  - that each of the 7 requests arrived exactly once, byte for byte as `write_request` writes it
    (`GET /small HTTP/1.1\r\nHost: 10.0.2.2\r\nUser-Agent: rattle-os\r\nAccept-Encoding: gzip,
    deflate\r\n\r\n`, …);
  - that every DNS query was one well-formed A query, for the two test names only.
- **DNS in the tests.** The card is always on a `dgram` netdev, relayed by the script to a
  user-network hub, as in `tests/stack.py --lossy`. The relay answers every UDP datagram to
  10.0.2.3:53 itself, from its own table (`www.fetch.test` is 10.0.2.2; anything else is
  NXDOMAIN), and never passes it on. So QEMU's resolver, and through it the host's, is never
  asked.
- **QEMU, lossy** (`tests/fetch.py --lossy`): every 7th frame each way is dropped, DNS answers
  included. A run dropped 26 frames. The names were asked 7 times in all, so retries happened,
  and every fetch still came through. It passes on 1 and on 2 CPUs.

- **QEMU, https** (`tests/https.py`, in `tests/all.sh`). The script makes certificates on the
  spot with `openssl` (RSA-2048 keys by default, P-256 for the EC chain), runs four TLS 1.3
  servers with Python's `ssl` (RSA chain; P-256 chain; an expired leaf; a chain under a root the
  guest is not given) and a plain HTTP server that serves the two roots the guest trusts. The
  demo (`https/`, `build/https.elf`) fetches, each on a fresh stack: the two roots over HTTP;
  `https://rsa.https.test:8443/small` (300 bytes); `https://ec.https.test:8444/big` (40000
  bytes, many records); `https://ec.https.test:8444/close` (no `Content-Length`: the body ends
  with close_notify); `http://10.0.2.2:8092/to-https` (a redirect to `https:`);
  `https://rsa.https.test:8443/to-http` (a redirect to `http:`); the RSA server as
  `wrong.https.test`, the expired leaf and the untrusted chain (each `TlsFailed(42)`,
  bad_certificate, sent by the client); `http://10.0.2.2:8092/small` as a baseline; and
  `https://rsa.https.test:8443/gzip` (20000 bytes decoded, sent gzipped over TLS). The
  script checks each line (status, length, FNV-1a), that each TLS server received exactly the
  expected decrypted requests (`GET /small HTTP/1.1\r\nHost: rsa.https.test\r\n\r\n` twice,
  …) and that the three failing servers received none (their handshakes failed), the plain
  requests, and the DNS queries.

  Times under QEMU TCG (one CPU, `-cpu max`), whole fetches from `Start` to the status, so the
  TLS handshake and the request (by the plain baseline, about 150 ms of each is TCP and HTTP):

  | Fetch | RSA-2048 run | RSA-4096 run (`HTTPS_RSA_BITS=4096`) |
  |---|---|---|
  | `http://…/small` (no TLS) | 151 ms | 180 ms |
  | RSA chain, 300 bytes | 814 ms | 2017 ms |
  | P-256 chain, 40000 bytes | 6015 ms | 5860 ms |
  | P-256 chain, 3000 bytes, close_notify | 5982 ms | 5835 ms |
  | redirect `http:` → `https:` (RSA) | 1032 ms | 2327 ms |
  | redirect `https:` (RSA) → `http:` | 1002 ms | 2227 ms |
  | wrong host (fails at the name, before any signature) | 260 ms | 161 ms |
  | expired leaf | 263 ms | 162 ms |
  | untrusted root | 603 ms | 1326 ms |

  The P-256 chain costs about 6 s: three ECDSA verifications (two certificates and the
  CertificateVerify), each about 2 s in `p256`'s spec-shaped arithmetic (affine points, inverses
  as `a^(p-2)`) under TCG. RSA verification (e = 65537) is cheap: 2048-bit keys keep the suite
  short; 4096-bit keys work and add about a second per chain. The suite uses 2048.

- **Cookies across a redirect** (wave 18, `cookies_across_redirects`): a POST answered by a 303
  with three Set-Cookie headers (plain, Secure, another domain) keeps two. The redirect's GET
  carries `Cookie: sid=abc`. A POST made with a copy of that jar carries it after
  `Content-Length`; another host gets none. On the nucleus: `tests/cookies.py` (see nav).

- **Wave 40** (`methods_and_caller_headers`, `cache_rules`): a PUT with a JSON body and caller
  headers (Host, a mixed-case Cookie, Content-Length, `Sec-` and `Proxy-` names dropped); a 303 to
  GET keeping the caller's headers; a DELETE through a 301 and a 303; a PATCH with the form type;
  the cache's max-age, Expires minus Date, no-store, 404, `Vary`, no-cache revalidation, renewal,
  TLS rule and bound. On the nucleus, `tests/http.py` (see nav): every request byte for byte,
  chunked, gzip, deflate, chunked gzip, a cut body and a cut chunked body (a `TypeError`, never a
  short body), a 204, a redirect chain, a loop stopped after 5 redirects, a POST answered by a
  303, and the cache.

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
  authenticates the server of an `http:` URL. For `https:` see below.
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
  - only absolute `http:` URLs in `Location` are followed by a plain `Fetch`, and `http:` and
    `https:` ones by `Secure`. Relative references fail with `BadUrl`, and `https:` with `Https`
    in a plain `Fetch`;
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
  `Connect` gives `Full` (`NoSlot`). The demo makes 7.
- **The demo's control logic** (the queue, when it stops) is not proved. Only its writes to
  `/net` are.
- **Not implemented:** IPv6, AAAA records, DNS over TCP (a truncated answer is used as it is),
  more than one A record, and the URL forms `wire` refuses (userinfo, percent-encoding, a query
  without a path).

**Content codings.**
- Only `gzip` (and `x-gzip`), `deflate` and `identity`, one coding per response: a list
  (`gzip, gzip`) or two Content-Encoding headers are `Unknown` and fail with `BadEncoding`, as
  do `br`, `zstd` and `compress` (we do not ask for them). An empty body is accepted under any
  coding.
- `deflate` as a raw DEFLATE stream is accepted when the body is not a zlib stream (a common
  deviation from RFC 9110); `flate::inflate` reads to the last block and ignores bytes after it,
  so a raw stream with trailing garbage is accepted. gzip and zlib refuse trailing bytes.
- Decoding happens once the whole body has arrived (no streaming), so memory holds the body as
  sent and the decoded one (each at most the cap). flate decodes a bit at a time; the 30000-byte
  page of `tests/fetch.py` takes about as long as an uncompressed fetch under QEMU, and larger
  pages are not timed.
- `BadEncoding` does not say whether the body was malformed or decoded to more than the cap:
  flate gives `None` for both.
- A response whose headers say `Content-Encoding: gzip` keeps them as sent although its body is
  now decoded; a caller that serves it again must drop the header.
- That the specs mean what RFC 9110 means is by reading and by the tests; flate's own list of
  what is not established applies (`system/flate/README.md`), notably its fuel argument.

**https (`Secure`).**
- **What the authentication rests on.** `done` gives `trust`'s `Authenticated` for the URL's
  host, which is only as good as its inputs and `trust`'s own list of what is not established
  (`system/trust/README.md`):
  - **the trust anchors are whatever the caller passes**: no root set is shipped, and any
    certificate given is trusted as a root for any name. The https demo fetches its two roots
    over plain HTTP from the test host, which is a test arrangement: a real caller must get its
    anchors some trusted way;
  - **the time is whatever the caller passes**: the demo reads CLOCK_REALTIME, the CMOS RTC read
    at boot, which nothing authenticates; a wrong clock accepts expired certificates or refuses
    good ones;
  - **the randomness is whatever the caller passes**: the demo reads `/random` (RDRAND); nothing
    is claimed about its quality, and reused values would break the session's secrecy (not its
    authentication of the server);
  - `trust` checks no revocation (no OCSP, no CRL), no name constraints, no certificate
    transparency; RSA (sha256WithRSA, PSS) and P-256 (ecdsa-with-SHA256) only;
  - `tls` is one suite (TLS_CHACHA20_POLY1305_SHA256) with X25519. The theorems say who the
    server is, not that the session's bytes are secret: confidentiality and the integrity of the
    records rest on the AEAD and key schedule being right, which `tls` proves equal to its specs,
    not secure.
- **The response is `parse_http` of a prefix D of what the session reported**, not of all of it:
  E (records after the response completed, in the same step) is dropped. D starts at the
  session's first byte: `received` is empty when the session is made (`empty`) and grows only by
  `step`'s events (`received`), both proved in `trust`.
- **The request going out encrypted is not proved.** What is proved: the machine writes its
  request only on entering RECEIVING, and an `https:` fetch is in RECEIVING only with an
  authenticated session (`Bound`); `seal`, the only caller of `Connection::send`, requires
  `Authenticated`. That `through_one` passes the machine's write only to `seal` (and drops other
  writes on a TLS connection) is by reading the code; a mutation that passes it on in clear is
  not caught (mutation table).
- **Redirects may go from `https:` to `http:`.** `done` speaks only of a fetch whose final URL is
  `https:` (transport `Tls`); a response after a redirect to `http:` comes with the plain
  theorems only. A caller that needs the authentication must check the transport (or the final
  URL) itself. An `http:` page can redirect to `https:` and is then authenticated.
- **Closing.** A body that ends with the connection (no `Content-Length`, not chunked) ends with
  the server's close_notify; a TCP FIN while the session is live fails the fetch
  (`TlsFailed(80)`), so a cut cannot shorten such a body. After `Done` the fetch sends
  close_notify and shuts TCP. Alerts the server sends end the fetch with `TlsFailed(alert)`.
- **Memory.** The session keeps every byte it reported (`received`) beside the parser's copy:
  about twice the response. Not bounded by a theorem.
- **The https demo's I/O contract** is weaker than `demo/`'s: `fetch_turn` writes some frames to
  `/net` and nothing else (`AnySending`); that they are the frames the stack emitted is not
  stated, since `Secure`'s inputs to the stack are not described for TLS connections. Its
  control logic is not proved either. Each fetch runs on a fresh `Stack` (seeded so that ports
  differ), because a stack has 8 slots and closed connections stay in TIME-WAIT.

- **Cookies** (wave 18): the jar is in memory only and lives as long as the caller keeps it (nav:
  one browser session). The clock is whatever the caller gives (nav: the session's `now`
  converted). A fetch's jar is not shared with others running at the same time.

- **Wave 40, not done.** 1xx responses are refused (`wire`'s `end_headers`: `Unsupported`), not
  skipped; HEAD has no framing (nav refuses it); both would change `wire`'s parser spec, which
  this wave does not change. (Wave 66: both done for a fetch made `modern`; see above.) Header limits are `wire`'s (a line at most 8192 bytes, status line,
  headers and trailers at most 65536 bytes together), with no separate count limit. Redirects:
  nothing new (up to 5, which also stops loops; `https:` to `http:` is followed for a page, which
  then loses the padlock, and refused for a script's request by nav). Keep-alive: done in waves
  66 (`Pool`, plain) and 68 (`SecurePool`, TLS). The cache: `private`, `s-maxage`, `must-revalidate`,
  heuristic freshness, `Age`, updating stored headers from a 304, and invalidation after an
  unsafe method are not done; no theorem ties an entry to the server's bytes (only to what
  `store` was given).

- **Wave 68, not established.** That a reused session is for the same port and address, and at
  most `MAX_AGE` old, is the code of `fits` (whose parts `serves_tls` and `young` equal their
  specs), not a theorem about the session or the response; the padlock (`SecureDoneP`) does
  not depend on them. `SecurePool::step` states `done` and `once`; its `kept` and `retry` are
  stated on `settle`, where the decisions are made, not lifted to `step`. The idle list's
  sessions are not covered by an invariant: `adopt` checks everything it needs at take-over.
  Expiry while a response is being read is not checked (the chain is checked at the take-over
  and when the session is made).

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
| `Secure`: bytes on the TLS connection before the session starts go to the machine (`dispatch` 3 → 0), in spec and code | fails | `dispatch-data`, `dispatch-dataon` (false: such bytes reach the parser) |
| `Secure`: TCP-established on the live TLS connection goes to the machine (`dispatch` 3 → 0), in spec and code | fails | `dispatch-up` (false: the machine would send its request before authentication) |
| `Secure`: `through_one` seals without the `authenticated()` check | fails | `through_one` (`seal`'s `requires`) |
| `Secure`: the session checks the time `now + 1` | fails | `open` (`Anchored`) |
| `Secure`: the session is made for the URL's path, not its host | fails | `open` (server name ≡ host) |
| `Secure`: the raw TLS bytes go to the machine (`op`) instead of the session (`feed`) | fails | `step_core`, at the proof's shape (no `feed` clause); the lemma that would be needed, `pass-ok`, requires `dispatch ≡ 0`, and it is 1 here |
| `Secure`: the session's application data dropped before the machine (`Data(slot, [])`), in `OneRel` and code, the proof patched to the new event | fails | `one-ok` (`Ready … (d ++ A)` for an event with no bytes: false, the parser would miss d) |
| `Secure`: a machine write on a TLS connection without a live session passed on in clear | **passes** | not caught: no theorem describes the bytes written on a TLS connection (see "not established") |
| (wave 12) `Accept-Encoding: gzip` instead of `gzip, deflate`, in the machine's spec and code | fails | `machine-inputs` (`InputOk`'s `sent_headers`) |
| (wave 12) the response returned with its body as sent (`status_of r (Some b) = Done r`), in spec and code | fails | `status-of-answer` (`DecodedFrom`: the body must be `decode_body` of the body sent) |
| (wave 12) no cap check of the body as sent at conclusion, in spec and code | fails | `conclude-with-answer` (a body over the cap is no longer refused); two other lemmas also hit their step limits |
| (wave 12) `within` made strict (`ltb`) in `specs/Decode.antt` | fails | `decode_body` (`value`: flate may return exactly `lim` bytes) |
| (wave 12) `decode_body`'s `limited` clause without its premise `length b ≤ lim` | fails | `decode_body` (an `identity` body is not bounded) |
| (wave 12) code only: `deflate` drops a zlib result (`Some(_d) => None`) | fails | `deflate` (`value`) |
| (wave 12) code only: `wire::content_coding` returns `Identity` for the one header found | fails | `wire`'s `content_coding` |
| (wave 40) the caller's headers sent unfiltered (`caller_part f = f.extra`), machine spec and code | fails | `request-sent` (the request is not `sent_request`) |
| (wave 40) code only: `allowed` replaced by a copy of every header | fails | `send_request` (code ≠ spec) |
| (wave 40) the validators written after the Cookie header, machine spec only | fails | `request-sent`, `request-is` |
| (wave 40) the GET-side method always GET (`method_of 0 false`), machine spec and code | fails | `request-sent`, `request-is` |
| (wave 40) cache: freshness `≤` instead of `<`, spec and code | fails | `fresh-parts`, so `lookup-hit` |
| (wave 40) cache: no TLS check in `decide`, spec and code | fails | `decide-hit`, `decide-check` (an `https:` page served from an entry fetched without TLS) |
| (wave 40) cache: evict only above `MAX_ENTRIES + 1`, spec and code | fails | `room-len`, so `store-bounded` |
| (wave 40) cache: a 304 renews every entry, not only the URL's, spec and code | **passes** | not caught: no theorem says what `renew` leaves of other entries |
| (wave 40) framing invariant: phase 2 off by one (`length body + left + 1`) | fails | `ends-ok`, `byte-ok` |
| (wave 40) `no-short-body` without the premise `chunked ≡ false` | fails | `finish-full` (false: a chunked body ignores Content-Length) |

A first version of the request mutation passed: `InputOk` then said `request f ≡ Some r`, using
the machine's own `request`, which the mutation changed too. `InputOk` now names
`write_request [71, 69, 84] f.host f.path []` directly, and the mutation fails. `HoldsUrl` and
`Ticked` were rewritten the same way, so as not to use the machine's `port_or` and `active`.

Not caught by any theorem: a change to `specs.ipv4_literal` together with the code (for example
parts up to 256). `InputOk` states a literal address in terms of `ipv4_literal`, which is checked
against intent only by reading it and by the `dotted_quads` test.

Wave 66 mutations (spec and code changed together unless said):

| Mutation | Build | Failed at |
|---|---|---|
| No failure on bytes before the request (OPENING data fed to the parser) | fails | `quiet-opening` (`lemmas/Attribution.antt`), `machine-answer` |
| `br` decoded with no bound (`Some (b ++ b)`) | fails | `with-limited` (Brotli case), under `decode-all-limited` |
| `br` asked for on plain http too (`asks_br f = f.modern`) | fails | `plain-no-br` (it first **passed**: the restated request theorems are parametric in `asks_br`; `plain-no-br`, `old-no-br` were added) |
| Pool keeps a connection with bytes after the response (no `surplus` test) | proofs pass | `tests/keep.py`: after-smuggle on connection 1, 6 connections, not 7 (no theorem about `Pool`) |
| Strict mode accepts Transfer-Encoding with Content-Length (`wire`) | proofs pass | `wire` test `strict_mode` (no theorem names the refusal) |
| Referer sent from https to http | fails | `referer-downgrade` |

Wave 68 mutations (code only, each run with `tools/rbuild run //fetch:fetch.dev -- --only
secure|pool|spool`, the file then restored):

| Mutation | Build | Failed at |
|---|---|---|
| `adopt` takes the session up without `recheck` | fails | `secure-adopt` (no `took` fact: `AnchoredP` under the fetch's anchors and time unproved) |
| `adopt` without the server-name checks (`same`) | fails | `secure-adopt` (name ≡ host unproved) |
| `one` passes the session's data to the machine outside RECEIVING | fails | `secure-one` (`OneRel`) |
| `op` does not record `sent` at OPENING → RECEIVING (`c.sent = 0`) | fails | `secure-op` (`Op`: `Counted`) |
| `Pool` keeps a connection whatever `reusable` says (`… \|\| true`) | fails | `pool-impl-Pool-done_step` (loop invariant) |
| `Pool` retries whatever `may_retry` says (`… \|\| true`) | fails | `pool-impl-Pool-after` (`retry`, `once`) |
| `SecurePool` keeps a session whether or not it is Established (close_notify) | fails | `spool-impl-SecurePool-keeps` |
| `fits` without `young`, or without the port check | not run | only `tests/keep.py` (a3, after-surplus) would catch them: no theorem about `fits` |
