# Stage 5, wave 1 interfaces

Five components, one agent each, no shared files. Each crate is pure unless it says otherwise.

## Display and keyboard ABI (nucleus, branch `fb`)

Same style as the Device ABI in `STAGE3.md`: devices are files.

- **`/fb`**: a linear framebuffer, 1024×768, 4 bytes per pixel in memory order B, G, R, X, rows top
  to bottom, no padding (stride 4096). `pwrite64(fd, buf, n, off)` copies bytes to framebuffer byte
  `off`; a write past the end is `ENOSPC`; `fstat` gives the size (3,145,728). `pread64` reads back.
  QEMU `-vga std` (Bochs dispi ports 0x1CE/0x1CF, framebuffer at the device's PCI BAR 0). Without
  the device, opening is `ENOENT`.
- **`/fb.info`**: reads as 8 bytes: width, height, each `u32` little-endian.
- **`/kbd`**: `read` blocks until a key event, then returns the buffered PS/2 set-1 scancode bytes
  (IRQ 1), raw.
- Nucleus stays within 1,500 lines in total. A mouse (`/mouse`, IRQ 12, raw 3-byte packets) only if
  the budget allows after the above.

Implemented as follows (what a program author needs to know):

- QEMU flags: `-vga std` (QEMU's default for `pc`; `make run` and `tests/run.sh` pass it explicitly,
  `VGA=none` in `tests/run.sh` removes it). `make run SCREEN=gtk` or `SCREEN=vnc=:1` shows the screen;
  the default `SCREEN=none` is headless, and QMP `screendump` still captures the picture.
- `/fb` is found as PCI device 1234:1111 on bus 0 (first function only); the nucleus sets the
  mode with the Bochs dispi registers at boot and logs `display: 1024x768x32 at <BAR>`. If BAR 0 is
  an I/O BAR, a 64-bit BAR with high bits set, or does not fit under 4 GiB (the identity map), or
  the mode does not read back, there is no display and `/fb` and `/fb.info` are `ENOENT`.
- `/fb` is a regular file (`S_IFREG`, size 3,145,728), seekable: `read`, `write`, `lseek`,
  `pread64`, `pwrite64` at any byte offset and length (a write need not cover whole pixels). A
  write that starts inside and runs past the end is short (it returns the bytes that fit); one that
  starts at or past the end is `ENOSPC`; a read there returns 0. Each call is one `memcpy` under the
  nucleus lock (no page flipping, no vsync, no damage tracking); the screen shows the byte in
  memory as soon as QEMU next refreshes. The X byte is kept but never shown. Several processes may
  open `/fb` at once; nothing arbitrates. Open `/fb` with `O_RDWR` or `O_WRONLY` to write.
- `/fb.info` is a read-only regular file of 8 bytes, seekable.
- `/kbd` is read-only (`S_IFCHR`, not seekable). Bytes are PS/2 scancode set 1 as the i8042
  translates them (make codes, break = make | 0x80, `0xE0` prefixes for extended keys), nothing
  decoded: no key repeat handling, no LEDs, no keymap. One 4,096-byte buffer for the whole system;
  bytes that arrive when it is full are dropped. Several readers share it (each byte goes to one).
  The i8042 is always present on `pc`, so `/kbd` and `/mouse` open even without `-vga std`.
- `/mouse` (IRQ 12) is read-only like `/kbd`: raw 3-byte PS/2 packets in stream mode at the
  device's default rate and resolution (byte 0: buttons in bits 0–2, bit 3 always 1, X and Y sign
  in bits 4 and 5; then dx, dy, with dy positive upwards). Reads return whatever bytes are buffered,
  so a reader must keep its own packet alignment (resynchronise on bit 3 of byte 0); a full buffer
  drops bytes and can break alignment. Wave 67 (wheel): the nucleus enables the IntelliMouse
  protocol (sample rates 200, 100, 80, then reads the id; 3 means a wheel). With a wheel the
  device's 4-byte packets reach `/mouse` as before, as 3-byte packets, and when the wheel turned
  one more byte follows the packet: `0xC0 | (dz & 7) | (dz & 8) << 1`, dz in -8 .. 7 (clamped;
  positive is the wheel turned down, towards the end of a page). Its bit 3 is clear, so a reader
  of 3-byte packets drops it as any byte that cannot start a packet (old readers keep working);
  `browse::MouseDecoder::wheel` reads it. Test: `tests/mouse.c` built as `wheel.elf` (the
  monitor's `mouse_move 0 0 1` and `0 0 -1`).
- Tests: `tests/fb.c` + `tests/fbcheck.py` (picture checked in a screendump, every pixel),
  `tests/kbd.c` (keys pressed over QMP; also `ENOENT` for `/fb` under `-vga none`),
  `tests/mouse.c`, and the first two on 4 CPUs; `tests/qmp.py` drives QEMU.

## gfx: drawing and a text terminal (crate `system/gfx`)

- `Surface { width, height, pixels: Vec<u32> }` (0x00RRGGBB), invariant `len pixels = width*height`.
- `fill_rect`, `blit` (surface onto surface at an offset), `draw_glyph`, `draw_text` with a built-in
  8×16 font for bytes 0x20–0x7e. Every operation is total for every argument (it clips).
- Contract for each: the pixel at every `(x, y)` afterwards equals a spec function of the arguments
  and the pixel before; in particular pixels outside the clipped rectangle are unchanged.
- `TextGrid` (columns × rows of cells, cursor): `put(byte)` handles printable bytes, `\n`, `\r`,
  backspace and scrolling at the bottom; proved equal to a spec over a list of rows.
  `render(&TextGrid, &mut Surface)`: cell `(c, r)` shows its glyph at `(8c, 16r)`.
- `to_bgrx(&Surface, row) -> Vec<u8>`: one row in the `/fb` byte order, with its spec.
- A `demo` binary: draws text and rectangles; writes them to `/fb` if it opens, else to a PPM file
  named by the first argument.

## tcp: segments and the connection machine (crate `system/tcp`, depends on `//net`)

- `TcpHeader { src_port, dst_port, seq, ack, flags, window }` with `parse`/`write` taking the IPv4
  source and destination for the pseudo-header checksum. Same contracts as `net`'s formats: equals
  the spec parser, exact round trip, no over-read, only a correct checksum accepted. Options are
  skipped on input (by data offset); only MSS is written, on SYN.
- Sequence arithmetic mod 2^32 (`seq_lt`, `in_window`) proved against definitions over ℕ.
- `Conn`: active and passive open, data both ways, close both ways, reset. One function
  `step(&mut Conn, Event, out: &mut Vec<Segment>) -> Vec<u8>` where `Event` is `Open`, `Listen`,
  `Segment(header, payload)`, `Send(bytes)`, `Close`, `Tick`; the result is the bytes delivered to
  the application. Fixed receive window, retransmit the oldest unacknowledged segment on `Tick`,
  no SACK, no window scaling, no congestion control.
- Contracts, against a spec transition function in `specs/`:
  - **in order, exactly once**: the bytes delivered so far are always a prefix of the peer's stream
    as determined by accepted segments (no gap, no duplicate, no reordering);
  - **nothing sent is forgotten**: unacknowledged bytes stay in the send buffer; a retransmission
    carries exactly the bytes first sent at that sequence number;
  - **well-formed output**: every emitted segment has `seq` and `ack` in the ranges the state
    allows; `ack` never decreases;
  - `step` is total and never panics for every input, including garbage segments in any state.
- Tests: two `Conn`s joined by a channel that drops, duplicates and reorders, both streams arrive
  intact. No I/O and no `netd` wiring in this wave.

## crypto: what TLS 1.3 needs (crate `system/crypto`, may depend on `//store` for SHA-256)

In this order: ChaCha20, Poly1305, the ChaCha20-Poly1305 AEAD (RFC 8439), HMAC-SHA256, HKDF
(RFC 5869), X25519 (RFC 7748).

- Each function equals a spec written straight from the RFC at the level of mathematics: Poly1305
  as arithmetic mod 2^130 − 5 over ℕ, X25519 as the Montgomery ladder over ℕ mod 2^255 − 19.
- AEAD: `open(k, n, aad, seal(k, n, aad, pt)) ≡ Some pt`; `open` returns `None` unless the tag is
  the spec's tag.
- Total, never panics. The RFC test vectors as tests.
- Not claimed: constant time, or any security property.

## image: prove the I/O order (crate `system/image`, branch `imageio`)

Today the persistence theorems are about byte lists and the order of real writes in `main` is only
tested. Using Rattle's I/O model the way `system/netd` does per frame, prove for each command that
the device operations issued are exactly: the step-1 write at `e + 1`, a sync, the one-byte commit
at `e`, a sync, and only then the command's output; and that no other write to the disk happens.
Join it to the existing lemmas so the statement is about the disk's bytes after each successful
step. Say precisely what the I/O model assumes about `pwrite`/`fsync`.

# Stage 5, wave 2 interfaces

## term: keyboard and screen terminal (crate `system/term`, depends on `//gfx`, `//shell`)

- `Keymap`: a state machine fed `/kbd` set-1 scancode bytes one at a time (US layout; shift, caps
  lock, the 0xE0 prefix; releases and unknown codes give nothing), yielding at most one byte per
  scancode in the alphabet the shell's `LineEditor` takes (printable ASCII, `\n`, 0x08). Proved
  equal to a spec table plus a modifier-state fold; total.
- `Screen`: a `gfx::TextGrid` plus the rows changed since the last flush. `feed(bytes)` equals
  `TextGrid::put_all`; `flush` returns, for exactly the changed text rows, the `/fb` byte offset
  and BGRX bytes of their 16 pixel rows, and after applying them to a framebuffer that matched the
  grid before, the framebuffer equals `render` of the grid now (stated with gfx's specs).
- `demo` binary: the in-memory shell of `system/shell/demo` on `/fb` and `/kbd`, echoing to the
  serial console too. QEMU tests: keys injected over QMP, the screen checked by screendump.

# Stage 5, wave 3 interfaces

QEMU user networking: we are 10.0.2.15/24, gateway and host 10.0.2.2, DNS 10.0.2.3.

## stack: IP host (crate `system/stack`, depends on `//net`, `//tcp`; binary `system/stack/demo`)

- Pure core: `Stack::step(&mut self, Input, out: &mut Vec<Frame>) -> Vec<Output>`, `Input` being a
  received frame, a tick, or an application call (`connect`, `send`, `close`, `udp_send`);
  `Output` being connection events and data, or a UDP datagram. Holds our `Identity`, gateway,
  netmask, an ARP cache, a small fixed table of `tcp::Conn`s keyed by the 4-tuple, and UDP ports.
- Contracts: total, never panics on any frame; every frame emitted is a well-formed Ethernet/IPv4
  frame from our addresses to a next hop the ARP cache resolved (the gateway's for off-link
  destinations); a TCP segment reaches exactly the `Conn` whose 4-tuple it names, or none; each
  `Conn` is stepped only by `tcp::step`, so tcp's per-connection theorems lift (state the lifted
  theorem); what `respond` answered before (ARP, ping) is still answered identically.
- Demo: on `/net`, an HTTP/1.0 GET to 10.0.2.2 on a port, printing the response; a QEMU test with
  a host-side Python server, including a response larger than the window and a lossy variant if
  QEMU allows. Uses a reader thread for `/net` and a timer tick. Its I/O contract in netd's style.

## wire: DNS and HTTP formats (crate `system/wire`, pure)

- DNS (RFC 1035): `query(id, name) -> Vec<u8>` for A records; `parse_response(&[u8]) ->
  Option<Response>` giving id, rcode and the A records, following compression pointers with a
  proved bound (no loops, no over-read). Round trip for queries; parser equals a spec.
- HTTP/1.1 (RFC 9112): `write_request(method, host, path, headers)`; an incremental response
  parser fed bytes in arbitrary pieces, yielding status, headers and body, for `Content-Length`,
  `chunked` and read-until-close bodies. Contract: the result is independent of how the input is
  cut into pieces, and equals a spec parser over the whole byte list; total on any input; bounded
  header size.
- URL: `parse_url` for `http://host[:port]/path` and `https://…`, with a print/parse round trip.

## tls: TLS 1.3 client (crate `system/tls`, depends on `//crypto`, pure)

- RFC 8446 client, one suite: `TLS_CHACHA20_POLY1305_SHA256`, X25519, no PSK, no 0-RTT, no client
  certificates, no HelloRetryRequest (abort instead).
- Record layer: `seal_record`/`open_record` with the per-record nonce, proved: round trip;
  sequence numbers strictly increase and a key is never used with the same nonce twice; a record
  that fails to open is fatal.
- Key schedule (§7.1) equal to a spec built from crypto's HKDF specs.
- Handshake machine `Client::step(input bytes) -> (output bytes, events)`: ClientHello,
  ServerHello, EncryptedExtensions, Certificate, CertificateVerify, Finished; transcript hash;
  the server's Finished is checked before any application data is accepted or sent (proved as a
  state invariant); message parsers equal spec parsers, no over-read; total on any input.
- Certificate chain and CertificateVerify signature checking are NOT in this crate: `step`
  surfaces the certificate bytes and the signature inputs through a `Verifier` hook, and the
  README must say plainly that without a real verifier the connection is unauthenticated.
- Tests: RFC 8448 key-schedule values where the suite allows, and an interoperability test on
  Linux against a real TLS 1.3 server restricted to this suite (a Rattle binary speaking over
  stdin/stdout, bridged to the server by a host script).

## doc: document format and layout (crate `system/doc`, depends on `//gfx`)

The browser's own format (no HTML): UTF-8 text lines; `# `, `## ` headings; blank-line separated
paragraphs; `- ` list items; ``` fenced preformatted blocks; `=> target text` link lines.

- `parse(&[u8]) -> Document` equal to a spec; `print` with `parse (print d) ≡ d` for normalised
  documents; total on any bytes (non-ASCII shown as boxes for now).
- `layout(&Document, columns) -> Vec<Line>`: greedy word wrap. Proved: no line is wider than
  `columns` unless it is a single word longer than that (which is split); the words of each block,
  in order, are exactly the words of the source (nothing lost, duplicated or reordered); each line
  knows its block kind and, for links, its target.
- `View`: a scroll offset over the lines; `draw(&View, &mut gfx::Surface)` showing lines
  `[top, top + rows)` with per-kind colours, stated with gfx's specs; `hit(x, y) -> Option<&Link>`
  equal to a spec; scrolling keeps `top` in range.
- `demo` binary: lays out a built-in document to `/fb` (or a PPM on Linux), checked against an
  independent Python model.

## image on the display (crate `system/image`, branch `imagegfx`)

The system image uses the screen and keyboard when they exist: if `/fb` and `/kbd` open, every
byte it prints also goes through `term::Screen` to `/fb`, and input comes from both the serial
console and `/kbd` (through `term::Keymap`), merged in arrival order. Without them it behaves
exactly as today. Every contract `system/image` proves today stays proved, with the screen's
writes added to the per-command call lists (`/fb` writes are not disk writes: `ran-above`,
`ran-read-only`, `ran-unchanged` and `ran-disk` keep their statements about the disk).

## browse: the browser shell (crate `system/browse`, depends on `//doc`, `//term`, `//gfx`, `//store`)

- Pure core `Browser`: the current page (target, `doc::Document`, its layout, a `doc::View`), the
  selected link, a history stack, and an address line being edited. `step(&mut self, Input) ->
  Vec<Effect>`, `Input` being a key byte (from `term::Keymap`), a mouse event (pointer moved to
  `(x, y)`, button pressed), or `Loaded(target, Result<bytes>)`; `Effect` being `Load(target)` or
  `Redraw`. Keys: scroll by line and page, next/previous link, Enter to follow, back, `g` to edit
  the address line, `q` to quit. A click on a link line follows it.
- Contracts against a spec transition function: the page shown is always `parse` of the bytes
  last loaded for the target at the top of the history; back after following returns to the
  previous target and scroll position; the selected link is always a link line of the current
  layout or none; the view stays in range; a `Load` is only ever issued for a target that is a
  link of the current page or the typed address; total on any input.
- `draw(&Browser, &mut gfx::Surface)`: title bar with the target, the view, the selected link
  highlighted, a status line, the pointer; stated with doc's and gfx's specs.
- Mouse: a pure decoder for `/mouse` 3-byte PS/2 packets (resync on bit 3, signs, clamping the
  pointer to the screen), proved against a spec.
- Targets for now: `about:` built-in pages, and `store:<64 hex>` for an object in a `store::Store`.
  `http:` targets are a later wave; `Load` just carries the bytes of the target.
- `demo` binary on the nucleus: `/fb`, `/kbd`, `/mouse`; a few built-in pages linking to each
  other and to objects put in an in-memory store at start-up. QEMU test: keys and mouse over QMP,
  screendumps checked against an independent Python model, the visited targets logged on serial.

# Stage 5, wave 4 interfaces: authenticating TLS

## rsa: big numbers and RSA signature verification (crate `system/rsa`, depends on `//store`)

- `BigUint` over 64-bit limbs (or smaller if proofs demand), with a model `value : ℕ`: from/to
  big-endian bytes, compare, add, sub, mul, `mod_mul`, `mod_pow(base, exp, modulus)`, each proved
  equal to the operation on ℕ; sizes up to 4096 bits.
- `verify_pkcs1_v15_sha256(n, e, message, signature) -> bool` (RFC 8017 §8.2.2 with
  EMSA-PKCS1-v1_5, full-length exact comparison of the encoded message, no BER leniency) and
  `verify_pss_sha256(n, e, message, signature) -> bool` (§8.1.2, MGF1-SHA256, salt length 32),
  each proved equal to a spec written from the RFC over ℕ and byte lists. Public-key operations
  only. Total, never panics, on any input (including modulus 0 or even, oversized signatures).
- Tests: signatures made independently with Python/OpenSSL on this machine for 2048, 3072 and
  4096-bit keys, corrupted variants, and known forgery shapes (Bleichenbacher e=3 padding garbage).
- Not claimed: constant time. SHA-384/512 variants are a later addition.

## x509: DER and certificates (crate `system/x509`, pure)

- DER reader (X.690): tag, definite length (minimal encoding enforced), nested TLVs, INTEGER,
  OID, BIT STRING, OCTET STRING, UTCTime/GeneralizedTime, the string types as bytes. Proved: equals
  a spec parser; no over-read; every returned slice lies inside its parent; total on any bytes.
- `parse_certificate(&[u8]) -> Option<Certificate>` (RFC 5280 §4.1): the `tbsCertificate` bytes
  exactly as signed, serial, signature algorithm (inner and outer must match), issuer and subject
  as raw DER (for byte comparison), validity, subject public key (algorithm OID + key bits; RSA
  keys decoded to modulus and exponent), and the extensions that matter: basicConstraints,
  keyUsage, subjectAltName (dNSName entries), with unknown critical extensions making the
  certificate unusable. Equals a spec parser.
- `match_hostname(pattern, host) -> bool` per RFC 6125 (one leftmost wildcard label, ASCII
  case-insensitive), against a spec.
- `check_chain(chain, anchors, host, now, verify_sig) -> Result<(), Reason>`: each certificate is
  signed by the next (through the `verify_sig` hook, so this crate has no crypto), issuer/subject
  names chain byte for byte, every certificate is within its validity at `now`, issuers are CAs
  within path length, the last is signed by a trust anchor, the leaf matches `host`. Proved equal
  to a spec predicate that states exactly those conditions; a chain accepted implies each one.
- Tests: real-shaped certificates generated with OpenSSL on this machine (RSA and ECDSA leaf,
  intermediate, root; expired; wrong host; non-CA issuer; bad path length; unknown critical
  extension), parsed fields compared with OpenSSL's own dump.

## fetch: name to bytes (crate `system/fetch`, depends on `//stack`, `//wire`; binary `demo`)

- Pure core `Fetch`: one retrieval of an `http://host[:port]/path` URL, driven over
  `stack::Stack`: `step(&mut self, &mut Stack, Event, frames: &mut Vec<Frame>) -> Status`, `Event`
  being a `stack::Output`, a tick, or `Start`. Phases: resolve (a dotted-quad host skips DNS;
  otherwise a `wire` A query over UDP to the configured resolver, retried on ticks, the answer
  matched by id and name), connect, send `wire::write_request`, feed `wire::ResponseParser`,
  finish on completion or close; one redirect hop limit of 5 (`Location`, same rules); a body cap
  and a tick deadline, both parameters.
- Contracts against a spec machine: the request sent is exactly `write_request` for the URL's
  host and path; the address connected to is an A record of a response whose id and question
  match the query sent (or the literal); the bytes returned are `wire`'s `parse_http` of exactly
  the bytes the connection delivered, in order (using stack's lifted in-order clause); the body
  never exceeds the cap; every failure ends in a named `Error`; total on any event in any phase.
- Demo on the nucleus: fetches a few URLs (by name and by address, one chunked, one redirect, one
  not found, one unresolvable) from host-side Python servers and prints status, length and a
  hash; QEMU tests in the style of `tests/stack.py`, including the lossy link.
- `https:` is a later wave (needs `tls` + `x509` + `rsa`); keep the transport behind a small
  trait or enum so a TLS stream can be slotted between the connection and the parser.

## p256: ECDSA verification on P-256 (crate `system/p256`, depends on `//store`)

- `verify(public_key: &[u8], message: &[u8], signature_der_or_raw) -> bool`: ECDSA with SHA-256
  on secp256r1 (FIPS 186-5 §6.4.2, SEC 1): uncompressed public key `04 ‖ X ‖ Y` checked to be on
  the curve and not the identity; `r, s` in `[1, n-1]`; both the raw 64-byte and the DER
  `SEQUENCE { r, s }` signature forms (strict DER).
- Proved equal to a spec over ℕ: the field mod p and the scalars mod n as plain modular
  arithmetic, the curve's affine group law with the point at infinity, scalar multiplication as
  repeated addition, and verification exactly as the standard's steps. The code may use any
  coordinates and any limb layout, with their equivalence to the affine spec proved (including
  the exceptional cases: doubling, inverse points, infinity).
- Total, never panics on any input. Tests: signatures made with OpenSSL/Python on this machine,
  corrupted variants, and the Wycheproof-style edge cases you can construct (r or s = 0 or n,
  point not on curve, high-s accepted as the standard says).
- Not claimed: constant time. P-384 and SHA-384 are later.

## trust: authenticated TLS (crate `system/trust`, depends on `//tls`, `//x509`, `//rsa`)

- An implementation of `tls`'s `Verifier` hook: the server's certificate list is parsed with
  `x509::parse_certificate`, validated with `x509::check_chain` against a set of trust anchors,
  the expected host name and a time `now`, certificate signatures checked with
  `rsa::verify_pkcs1_v15_sha256`, and the TLS 1.3 CertificateVerify signature
  (`rsa_pss_rsae_sha256`, over `tls`'s `signed_content`) with `rsa::verify_pss_sha256` under the
  leaf's key. ECDSA (`system/p256`, being built in parallel) slots in later behind the same
  `SignatureCheck`: leave the seam, do not depend on it.
- The theorem that matters, stated end to end: if a `tls::Client` using this verifier reaches
  Established, then `x509`'s `Accepted` holds for the server's chain, anchors, host and `now`
  (with `verifies` being the RSA spec), and the spec-level RSA-PSS verification of the
  CertificateVerify signature over the handshake transcript hash succeeded under the leaf's key.
  You may strengthen `system/tls` to make this statable (e.g. tie the verifier's inputs to the
  transcript in `ClientOk`); strengthening and additions only.
- Nucleus additions (the only nucleus changes allowed; total stays ≤ 1,500 lines): `/random`,
  which reads as bytes from RDRAND/RDSEED (`ENOENT` if the CPU has neither), and wall-clock time
  (the CMOS RTC read at boot so `clock_gettime(CLOCK_REALTIME)` is seconds since 1970, or an
  `/rtc` file). With tests.
- Tests: on Linux against `openssl s_server` with an RSA leaf under a test root and intermediate
  made on the spot (good chain; wrong host; expired; unknown root; a CertificateVerify from a
  different key by pointing the server at a mismatched key if it allows, or by corrupting it in
  the bridge). Trust anchors are passed in as DER; shipping a real root set is a later decision.

# Stage 5, wave 5 interfaces: the browser on the network

## html: HTML to documents (crate `system/html`, depends on `//doc`, pure)

A reader's view of real web pages: no CSS, no scripts, no images, no forms.

- `tokenize(&[u8]) -> Vec<Token>`: tags (name lower-cased, attributes with quoted/unquoted
  values), text, comments, doctype, character references (`&amp; &lt; &gt; &quot; &#NN; &#xHH;`
  and a small named table), raw-text elements (`script`, `style`: contents dropped). Total on any
  bytes: malformed markup degrades to text, never an error. Proved equal to a spec tokenizer.
- `to_document(&[Token], base_url) -> doc::Document`: `title`; `h1` → heading, `h2`–`h6` →
  subheading; `p`, `div`, `br`, block boundaries → paragraphs; `li` → items; `pre` →
  preformatted; `a href` → a link line after its paragraph with the label text (relative URLs
  resolved against the base per RFC 3986 §5.2 for the http scheme); whitespace collapsed outside
  `pre`; non-ASCII UTF-8 mapped to ASCII where there is an obvious equivalent (quotes, dashes,
  ellipsis, nbsp) and to `?` otherwise. Proved: equal to a spec; the result is `doc`'s `Normal`;
  the text content is preserved (the document's words, in order, are the words of the visible
  text tokens: nothing invented, nothing reordered); every link target comes from an `href`.
- Tests: real pages saved by hand into the tests (small, e.g. example.com-shaped documents you
  write yourself, a page with nested lists and entities, tag soup), compared with an independent
  Python model using `html.parser`.

## webbrowse: the browser with network targets (binary `system/browse/web`, branch `webbrowse`)

- The browser program for the system: `browse::Browser` on `/fb`, `/kbd`, `/mouse`, with `Load`
  effects served by `about:` pages, `store:` objects (the persistent `/disk` store when present),
  and `http:` URLs through `fetch::Fetch` over `stack::Stack` on `/net`, without blocking the UI:
  a loading status line, `Esc`/a key to cancel, errors shown as a page.
- Relative link targets are resolved against the current page's URL. Content is shown as `doc`
  format when the response says `text/x-doc` or the path ends in `.doc`; other text is shown
  preformatted; a `render(content_type, bytes, url) -> Vec<u8>` seam is left for `html`
  (built in parallel; do not depend on it).
- Proved in the pure parts: which request a `Load` turns into (the URL shown is the URL fetched,
  after redirects the address line shows the final URL); a page shown for an `http:` target is
  `render` of exactly the body `fetch` returned for it. The I/O loop in netd's style where the
  model allows.
- QEMU tests: a host-side server with linked `.doc` pages, a session driven over QMP (open by
  address, follow links by keyboard and mouse, back, a 404, an unreachable host), screendumps
  against a Python model, the server's request log checked.

## tcp2: TCP and stack upkeep (crates `system/tcp`, `system/stack`, branch `tcp2`)

Strengthen, never weaken: every existing clause stays (or is replaced by a stronger one).

- Connections end: a 2MSL timer in TIME-WAIT, and `stack` frees a slot when its `Conn` is
  `Ended` (today a stack gets 8 connections in its lifetime). Local ports chosen so a 4-tuple is
  not reused within 2MSL.
- Sending: more than one segment per event up to the peer's window; retransmission with an RTO
  (RFC 6298, counted in ticks, exponential backoff) instead of every tick, and fast retransmit
  on three duplicate ACKs; a simple congestion window (RFC 5681 slow start and congestion
  avoidance). The lossy 40 KB fetch takes ~16–23 s today; it should take about a second.
- Receiving: an out-of-order reassembly queue (bounded) instead of dropping segments ahead of
  RCV.NXT; delayed-ACK is optional.
- RST is sent for segments to no connection and for unacceptable segments in synchronised
  states as RFC 9293 §3.10.7 says; the stack answers TCP to a closed port with RST.
- Stack: ARP cache expiry and re-resolution; ICMP destination-unreachable for UDP to an unbound
  port (with its spec); IPv4 fragments still dropped (say so).
- The in-order, kept and well-formed theorems must hold for the new machine, with the
  reassembly queue inside `RecvInv` (queued bytes agree with the peer's stream at their
  positions). Tests: the existing simulations plus burst loss and reordering with timing
  asserted in ticks; QEMU `tests/stack.py` and `tests/fetch.py` incl. `--lossy` with their times.
### The nucleus ABI for `trust` (as built)

- **`/random`**: `openat(AT_FDCWD, "/random", flags)` gives a read-only character device (any
  access mode opens it; `write` is `EBADF`). Each `read` of n bytes fills all n from RDRAND, 8
  bytes per instruction (RDSEED if the CPU has only that), and returns n; it never blocks. If the
  instruction fails 100 times in a row the read returns the bytes done so far, or `EIO` if none.
  `pread64` and `lseek` are `ESPIPE`, `fstat` gives `S_IFCHR` and size 0. It is `ENOENT` if the
  CPU has neither instruction; since the nucleus already refuses to boot without RDRAND (it needs
  it for `getrandom`), in practice it is always there. `getrandom` (318) now shares the same code,
  so it too returns `EIO` instead of spinning forever if RDRAND keeps failing. No claim is made
  about the quality of RDRAND's output beyond the test's sanity checks (about half the bits set,
  two reads differ).
- **Wall-clock time**: `clock_gettime(CLOCK_REALTIME)` is seconds and nanoseconds since
  1970-01-01 00:00:00 UTC: the CMOS RTC read once at boot (assumed to hold UTC, as QEMU's default
  `-rtc base=utc` does; BCD or binary, 12- or 24-hour mode; years 2000-2099) plus the PIT ticks
  since. It is not adjusted afterwards and has one-tick (about 1 ms) resolution; it drifts with
  the PIT and has no leap seconds. `CLOCK_MONOTONIC`, `CLOCK_MONOTONIC_RAW` and `CLOCK_BOOTTIME`
  are the ticks alone. No `/rtc` file was added. `trust::time::x509_time` turns the seconds into
  x509's YYYYMMDDHHMMSS.
- Test: `tests/clock.c` (in `tests/all.sh` as `clock`): the host feeds `date +%s` on the console
  and the guest's realtime must be within 5 s of it and advance by the monotonic clock over a
  1 s sleep; `/random` as above (4096-byte reads, a 5-byte read, bit balance, two reads differ,
  `fstat`, `EBADF`, `ESPIPE`, `EFAULT`, `ENOENT` for near names).

## https: fetch over authenticated TLS (crates `system/trust`, `system/fetch`, branch `https`)

- `trust` gains ECDSA through `system/p256`: P-256 subject keys, `ecdsa-with-SHA256`
  certificate signatures, and the `ecdsa_secp256r1_sha256` CertificateVerify scheme, beside RSA,
  with `Authenticated` restated over both (each signature checked by the spec of its own
  algorithm; an algorithm/key mismatch is refused). tls's ClientHello offers both schemes.
- `fetch`'s `Transport` gains `Tls`: an `https://host[:port]/path` URL (default port 443) runs a
  `trust::Connection` for `host` over the TCP connection, the request goes through `send`, the
  parser is fed the `Data` events. Redirects may cross between http and https.
- The theorem, end to end: `Done(r)` for an `https:` URL implies `trust`'s `Authenticated` for the
  URL's host with the anchors and time given, and `r` is `parse_http` of exactly the application
  data the TLS client delivered, in order; no request byte is sent before `Authenticated` holds.
  The http theorems are unchanged.
- Entropy and time come in as parameters; the nucleus demo reads `/random` and CLOCK_REALTIME.
- Demo and QEMU tests on the nucleus: host-side TLS servers (RSA chain and ECDSA chain under a
  test root made on the spot; wrong host; expired; untrusted) in the `tests/fetch.py` rig.

## webhttps: https in the browser (crates `system/nav`, `system/browse/web`, branch `webhttps`)

- First: master does not build since `https` merged: `nav` matches on `fetch::Error` without the
  new `TlsFailed(u8)`. Fix it with a proper error page per alert class (certificate not trusted /
  wrong host / expired where the alert says so, handshake failure otherwise).
- `nav::Session` drives `fetch::Secure` instead of `fetch::Fetch`, so `https:` targets load and
  redirects may cross schemes; the "https is not supported yet" page goes away. Every existing
  nav clause stays; add: a page shown for an `https:` address was fetched with `SecureDone`
  (authenticated for that address's host under the session's anchors and time), and the title or
  status bar marks pages by transport (secure / not secure) from that fact, not from the URL text.
- Trust anchors: the browser needs a root set. Build one at build time from the build machine's
  system CA bundle (Debian `ca-certificates`), keeping the roots `x509::parse_certificate`
  accepts, and get it to the program without the nucleus passing arguments (embedded bytes if
  the compiler copes with the size, else an object in the `/disk` store found through a
  documented convention). Say exactly which roots were dropped and why (v1, unsupported keys).
  Entropy from `/random`, time from CLOCK_REALTIME.
- Tests: `tests/web.py` extended with host-side TLS servers under a test root added to the anchor
  set for the test (good RSA and P-256 pages, wrong host, expired, untrusted), pixel-checked.
  By hand, once: load a few real `https://` sites over QEMU's user network and save screendumps
  under the scratchpad for the reviewer; report honestly which load and which fail and why
  (SHA-384 chains, P-384 keys, servers without ChaCha20 or X25519, and so on).

# Stage 5, wave 6 interfaces

## tcp3: the rest of TCP upkeep (crates `system/tcp`, `system/stack`, branch `tcp3`)

The parts of "tcp2" not started, under the same rule (strengthen, never weaken): a congestion
window (RFC 5681 slow start, congestion avoidance, and window reduction on timeout and on fast
retransmit, with fast recovery); an RTT estimator for the RTO (RFC 6298) in ticks; RST generation
(RFC 9293 §3.10.7) in tcp and by the stack for segments to no connection; stack: ARP cache expiry
and re-resolution, ICMP destination unreachable for UDP to an unbound port. Proved: the window in
use never exceeds min(cwnd, peer window); every existing theorem.

## desk: windows on one screen (crate `system/desk`, depends on `//gfx`, pure)

- `Desk`: an ordered list of windows (id, rectangle, title, a `gfx::Surface` of contents), a
  focused window, a pointer. Operations: open, close, raise, move, resize (contents surface
  replaced by the client), focus by click or key, tile (two or three windows side by side).
- `compose(&Desk, &mut Surface)`: background, each window's frame and title bar and contents in
  order, the pointer. Proved pixel by pixel against a spec stated as "the topmost window whose
  frame or contents cover the point decides it, else the background" (with gfx's specs).
- `route(&mut Desk, Input) -> Vec<(WindowId, Event)>`: keys go to the focused window only; a
  click focuses and raises the topmost window under the pointer and is delivered to it in its own
  coordinates; drags on a title bar move it; a reserved key chord cycles focus. Against a spec;
  the invariants (focused window exists or there are none; ids unique; windows keep a minimum
  visible area) hold after every operation.
- Damage: `changed(&old, &new) -> Vec<Rect>` such that composing only those rectangles onto the
  old screen gives the new screen (proved), for partial `/fb` writes.
- A `demo` binary on the nucleus with three toy windows (a clock from CLOCK_REALTIME, a key echo,
  a colour pattern), mouse and keyboard, QEMU-tested by QMP and screendumps against a model.

# Stage 5, wave 7 interfaces

## desktop: one system image (binary `system/desktop`, branch `desktop`)

The OS as one program: `desk` hosting windows that are the existing verified programs.

- Windows at start: a terminal running the persistent shell (`image`'s journal and commands on
  `/disk`, drawn through `term::Screen` into its window surface) and the browser (`nav::Session`
  + `browse::Browser::draw` into its window surface, network through one shared `stack::Stack`).
  A launcher key opens further terminals or browser windows; a clock in a top bar.
- One event loop: keyboard, mouse, `/net` frames, ticks; `desk::route` decides which window gets
  each input; only `desk::repaint`'s rectangles are written to `/fb`.
- Library crates are used as they are (additions only): reuse `image`'s per-command functions and
  their I/O contracts, `nav`'s session clauses, `desk`'s routing and damage theorems.
- Proved here: the glue's pure parts (window id → program state table; an input routed to window
  w changes only w's program state; a window's surface is that program's `draw`/`flush` picture);
  the disk theorems of `image` still hold for the terminal window's commands (the `/fb` writes of
  the desktop are not disk writes); the `/net` contract as in `browse/web`.
- Long work (TLS handshakes, signature checks) must not freeze the pointer: run fetches on a
  worker thread and pass results through `chan`.
- Requests carry a `User-Agent` header naming the OS (some sites refuse requests without one).
- QEMU test: a session over QMP using both windows (store an object in the terminal, open it in
  the browser by `store:` address, load a host-served page, Alt-Tab, drag), screendumps against
  a model; reboot shows the object persisted. `make run INIT=build/desktop.elf SCREEN=gtk`.

## sha384: the certificates most of the web uses (crates `system/crypto`, `system/p384`, `system/trust`)

Real sites were refused for SHA-384 signatures and P-384 keys. Add:
- SHA-384 and SHA-512 (FIPS 180-4) in `crypto`, proved against a spec in the style of store's
  SHA-256, with the NIST vectors.
- `rsa`: `verify_pkcs1_v15` and `verify_pss` for SHA-384 and SHA-512 (generalise over the hash
  with its DigestInfo prefix; the SHA-256 entry points and their theorems stay).
- `system/p384`: ECDSA verification on P-384 with SHA-384, the same contract shape as `p256`
  (share code with p256 only if the proofs stay clean; a separate crate is fine).
- `p256`: ECDSA P-256 with SHA-384 digests (truncation rule of FIPS 186-5 §6.4.2).
- `x509`: accept what was refused for form only where the RFC allows it (serial number 0 in
  trust anchors only; GeneralizedTime before 2050 in anchors only), keeping leaf and
  intermediate strictness; expose P-384 keys.
- `trust`: the new algorithms in certificate signatures and CertificateVerify
  (`rsa_pss_rsae_sha384/512`, `ecdsa_secp384r1_sha384`), `Authenticated` restated over them.
- `roots`: regenerate; report how many of the 148 are now kept.
- By hand: the 11 real sites from webhttps's table again (with `tests/` rigs passing first).

# Stage 5, wave 8 interfaces

## names + edit: named, editable text (crates `system/names`, `system/edit`, branch `edit`)

The store is content-addressed: objects have hashes, not names. People need names and an editor.
- `system/names` (pure, `#![total]`): a directory is a finite map from names (non-empty UTF-8, no
  `/`, at most 255 bytes) to object hashes, with a canonical byte encoding stored as one object.
  `parse (print d) ≡ Some d`; `print` is injective; `bind`, `unbind`, `lookup`, `list` (sorted)
  against a finite-map spec. A root directory hash is the whole namespace: updating a name gives
  a new root (old roots stay valid: snapshots for free). No store I/O in this crate.
- `system/edit` (pure, `#![total]`, depends on `//gfx`, `//term` for keys only if useful): a text
  buffer with a cursor. Spec: the buffer is a byte string and a cursor index; `insert`, `delete`
  (backspace), `move` (left/right/up/down/home/end, on UTF-8 boundaries and lines) against that
  spec; `text (load bytes) ≡ bytes` and `load (text b)` keeps the text (save/load round trip);
  the cursor is always on a character boundary inside the text. A view (top line, size in cells)
  with `scroll` keeping the cursor visible (proved), and `draw` into a `gfx::Surface` of a given
  size with a pixel-level contract in the style of `term::Screen::draw` (text, cursor, a status
  line with the name and a modified mark). The data structure is free (gap buffer, lines) as long
  as the spec is the byte string.
- A demo binary (`system/edit/demo`, like `desk/demo`): full-screen editor on `/fb`+`/kbd`, opens
  a named file from the root directory on `/disk` through `image`'s store functions (or
  `imagelib`), Ctrl-S saves (new object, new directory, new root, in that order through the
  journal), QEMU test with screendumps against a model and a reboot showing the saved text.
  How the root hash is found at boot (a well-known slot or journal record) is yours to design;
  write it down and prove what you can about "after a successful save, boot finds the new root;
  after a crash, the old or the new".
- Do not change `system/desktop` or `system/desk` (another agent has them); the editor becomes
  a desktop window in the next wave, so keep its program a library (`step: Key → Editor →
  (Editor, Option<Save>)`, `draw`), with the I/O in the demo only.

## wm: windows people expect (crates `system/desk`, `system/desktop`, branch `wm`)

- `desk`: a close button in the title bar (click closes: the window leaves the table, focus goes
  to the topmost remaining, the damage theorem covers the uncovered area); resize by dragging
  the bottom-right corner (min size; the program is told its new size); maximize/restore on
  double-click of the title bar or a key chord. Each as a `route` outcome with its clause, and
  the topmost-window pixel theorem restated with the new decorations.
- `desktop`: use them. Terminal and browser redraw at the new size (`Screen::draw` and
  `draw_window` are already sized; the browser's layout width follows the window: re-layout
  through `doc`/`nav` at the new column count, with the existing wrap theorems). A browser
  window's title shows the page title. Closing a terminal ends that shell session cleanly
  (synced); closing the last window leaves the bar and F1/F2 working. Terminal scrollback
  (PageUp/PageDown over the last N lines) if time allows.
- Keep every existing theorem (strengthen, don't weaken); extend `tests/desktop.py` (close,
  resize, maximize, title) with the pixel model.

# Stage 5, wave 9 interfaces

## relayout: pages that fit their window (crates `system/doc`, `system/browse`, `system/nav`, `system/desktop`, `system/term`, branch `relayout`)

- A browser window's page is laid out at the window's column count: layout width becomes a
  parameter of the page (`browse`'s `Page` invariant restated over a width field instead of the
  constant 126; the 126-column entry points stay as the instance at 126 with their theorems).
  On `Resized`, the session re-lays-out the current page (and history entries lazily) with
  `doc`'s wrap theorems at the new width; the scroll position keeps the same top source line
  where possible (state exactly what is proved about it).
- Terminal scrollback: `term` keeps the last N lines that scrolled off (N fixed, say 1000);
  PageUp/PageDown move a view offset; any typed key snaps back to the bottom. Spec: the picture
  at offset k is the grid of lines `[total−rows−k, total−k)` of the transcript's line list;
  offset 0 is the existing `screen_px`.
- `desktop` uses both; `tests/desktop.py` extended with its pixel model (resize a browser
  narrower: text re-wraps; scroll a terminal back and forward).
- You own `doc`, `browse`, `nav`, `term`, `desktop` (strengthen only). Not `desk`.

## pki: chains as the web sends them (crates `system/trust`, `system/p384`, branch `pki`)

- Path building: the server's chain is checked upward from the leaf and accepted at the first
  certificate that is signed by a trust anchor *or is byte-equal to one / carries an anchor's
  subject and key*, ignoring whatever the server sent above it (cross-signed roots: example.com
  sends SSL.com's root cross-signed by a root outside the bundle). `Authenticated` keeps its
  meaning: a chain of valid signatures from an anchor's key to the leaf key, names and dates
  checked; say precisely what changed in `ChainOk`.
- ecdsa-with-SHA256 signatures by P-384 keys.
- P-384 speed: about 20 s per verification under QEMU TCG is too slow. Profile on Linux
  (`perf`/timing of the test binary), then improve with proofs kept (windowed or wNAF scalar
  multiplication, Shamir's trick for u1·G+u2·Q, mixed Jacobian-affine addition, fewer field
  reductions). Report before/after times for `verify_der` on Linux and under TCG. The same
  for `p256` only if cheap.
- By hand at the end: the real-site table again with `build/web.elf` (ordinary `GET /` only).
- You own `trust`, `p384`, `p256`, `x509`, `roots` (strengthen only). Nothing else.

## nuc: nucleus upkeep (`nucleus/`, `tests/`, branch `nuc`)

- `smp4_fault_threads` and `smp4_shoot_unmap` are timing-dependent (each failed once in
  `make test`, pass alone most runs): the first expects "stopping N thread(s) on other CPUs",
  which the kernel rightly omits when no sibling thread is RUNNING on another CPU at the fault.
  Make the tests deterministic without weakening what they check (e.g. the test program waits
  until its spinners are observed running on other CPUs before faulting; or accept both
  outcomes but assert the stop when it applies). Find and explain the shoot_unmap failure; if
  it is a kernel bug, fix it. Show 20 consecutive passes of each.
- The e1000 receive ring is 16 buffers; bursts drop frames (the lossy-transfer times and the
  netd ping issue noted in `system/netd/README.md`). Enlarge within the line budget and
  measure `tests/fetch.py` / stack lossy times before and after.
- Budget: the nucleus stays at or under 1,500 lines (`cat nucleus/* | wc -l`, now 1,374).
- You own `nucleus/` and the nucleus tests in `tests/`. No `system/` changes.

# Stage 5, wave 10 interfaces

## apps: files and the editor on the desktop (crates `system/desktop`, `system/image`, `system/edit`, `system/names`, branch `apps`)

- The editor is a desktop window (F3, or `edit NAME` in a terminal): `edit::Editor` as a
  program in `Apps` (step, draw at the window's size, `Resized`), its `Save` performed by the
  main thread through the shell's store in the order text, directory, root (the demo's `save`
  and its `saved` clause, moved to a library module so the demo and the desktop share it).
- A files window (F4): the root directory's names, sorted, with sizes; arrows select, Enter
  opens in the editor (or the browser for a `.doc`/`.html` name via a `store:`/`file:NAME`
  address), Delete unbinds (new root; the object stays, so old roots stay valid). Pure program
  with a pixel-level `draw` contract like the others.
- Shell commands over names in `image`: `ls`, `cat NAME`, `save NAME` (binds the last `put`
  hash) or the shape that fits the shell's grammar best, each with its per-command I/O contract
  like the existing commands.
- Join the save chain: prove as one theorem what the edit README assembles in prose (after a
  successful save, the next boot's root is the new directory; after a crash at any point, it is
  the old or the new and the old text still opens). If `length d ≡ size` must be carried
  between commands, carry it.
- `tests/desktop.py` extended with its pixel model: create, save, list, reopen after reboot.
- You own `desktop`, `image`, `imagelib`, `edit`, `names` (strengthen only).

## flate + png: compressed pages and pictures (crates `system/flate`, `system/png`, branch `png`)

- `system/flate` (pure, `#![total]`): DEFLATE decompression (RFC 1951: stored, fixed and dynamic
  Huffman blocks), zlib (RFC 1950, Adler-32 checked) and gzip (RFC 1952, CRC-32 checked)
  containers. Spec: a relational or functional definition of the format (`Encodes bits data`),
  theorem: `inflate b ≡ Some d` exactly when `b` is a valid stream of `d` (soundness at least;
  completeness and uniqueness of the decoding if reachable); output limit as a parameter (no
  decompression bombs: stops at the limit with an error, proved); never reads out of bounds;
  total. Tests: vectors made with Python's zlib at all levels, corrupted streams refused.
- `system/png` (pure, `#![total]`, depends on `//flate`, `//gfx`): PNG decoding (chunks with
  CRC, IHDR/PLTE/IDAT/IEND/tRNS, colour types 0, 2, 3, 4, 6 at 8 bits (16 and <8 bit depths if
  cheap), the five filters, no interlace needed at first) to a `gfx::Surface` or pixel array,
  alpha blended over a given background. Spec for filters and pixel unpacking; proved: decoded
  pixels equal the spec's for a well-formed file; size limits enforced; malformed input gives
  `None`, never a panic. Tests against images generated on the host (Python) incl. each filter.
- A small demo binary showing a PNG from the disk on `/fb` with a QEMU screendump test.
- New crates only; additions elsewhere. Wiring into `fetch` (Content-Encoding: gzip) and the
  browser (images in pages) is the next wave: keep the APIs slice-in, value-out.

## rig: tests that don't collide (`tests/`, `Makefile`, `docs/AGENT_RULES.md`, branch `rig`)

Several worktrees run QEMU tests on one small machine; they collide on fixed host ports
(8091, 8092, …: "Address already in use") and overlap in memory. Fix in the test rigs only:
- One machine-wide lock: every QEMU started by `tests/run.sh` and by the Python rigs runs under
  `flock` on one lock file outside the worktrees (e.g. `/tmp/rattle-os-qemu.lock`), so runs from
  different worktrees queue instead of overlapping. Timeouts must count from when the lock is
  held, not from when it was asked for.
- Ports: each rig asks the OS for free ports (bind to port 0) and passes them to QEMU's
  hostfwd/guestfwd and to the guest (if a guest program has a port compiled in, say so; a
  rig-side relay on a free port is fine).
- `make test` twice at once from two worktrees must pass both; show it.
- Update `docs/AGENT_RULES.md`: the lock replaces "check pgrep first".
- You own `tests/`, `Makefile`, the rig scripts under `system/*/demo/*.py|*.sh`; no `.rt`/`.antt`
  changes, no nucleus changes.

# Stage 5, wave 11 interfaces

## text: the world's letters and styled pages (crates `system/gfx`, `system/doc`, `system/html`, `system/browse`, `system/nav`, `system/edit`, branch `text`)

Pages are shown as ASCII with one style per line kind. Real pages need more.
- UTF-8 through the pipeline: `html` keeps UTF-8 (the `ascii` folding stays as a function but
  is no longer applied by `page`); `doc` text is UTF-8 with layout counted in characters
  (code points; combining marks and wide characters may count as one cell each: say so), wrap
  theorems restated over character cells; a decoder `utf8::decode` proved against the RFC 3629
  definition (shortest form, no surrogates, ≤ U+10FFFF; invalid bytes become U+FFFD one per
  maximal invalid prefix or per byte: choose and specify).
- Glyphs: extend gfx's 8×16 font to Latin-1, Latin Extended-A, general punctuation (dashes,
  quotes, ellipsis, bullet), arrows and box drawing at least; generate from a freely licensed
  bitmap font already on the host if one is installed (record source and licence in the README;
  do not download anything), else draw by composition (base letter + accent) with a script;
  missing glyphs draw the box. `glyph(cp)` spec: the table.
- Inline styles in `doc`: spans within a line carry bold, italic (drawn slanted or coloured if
  no italic font), code, and link (inline links: a line may hold several links; `n`/`p` walk
  them in order; the link-target theorem restated per span). The own-format parse/print round
  trip extended to spans. `html` maps `b/strong/i/em/code/a` to spans (links stay in the flow
  of the paragraph instead of separate link lines), `h1..h6`, `ul/ol` (numbered), `blockquote`,
  `pre`, `hr`, `br`, tables as rows of cells joined by ` | ` at first.
- `edit`: cursor columns and drawing by character, not byte.
- `browse`/`nav`: draw spans; everything else as is. Keep `tests/web.py`, `tests/desktop.py`
  and the browse demo models in step (the Python models must be changed with the pictures).
- You own `gfx`, `doc`, `html`, `browse`, `nav`, `edit`; `term` and `desktop` only where a
  signature forces it. Strengthen or restate with reasons; no theorem silently dropped.

## storage: a store that scales and a save that is one theorem (crates `system/image`, `system/imagelib`, `system/store`, `system/names`, branch `storage`)

- The disk-level save theorem: `ran-disk` also states the disk's length is kept, and one
  theorem carries the disk through `save`'s three commands: after a successful save the disk
  holds the journal of the final store; at every intermediate disk (including a torn tail per
  the existing crash clause) boot recovers a store whose root is the old or the new directory
  and in which the old text still opens.
- `ls`, `cat NAME`, `save NAME TEXT`, `rm NAME` in image's own `serve` loop (the standalone
  shell), with per-command I/O contracts like the existing commands.
- Boot without reading the whole disk: the store's log has a known end (superblock or scan of
  record headers only); objects are read on demand with their hash checked at read (proved:
  a returned object hashes to the asked hash, or the read fails). Disk size no longer bounded
  by memory: test with a 64 MiB disk holding a few thousand objects, boot time before/after.
- Roots history: `roots` (list of past roots with times from the clock) and `checkout ROOT`
  if cheap: snapshots are already there by construction, make them usable.
- You own `image`, `imagelib`, `store`, `names`. `desktop`/`edit` only where a signature
  forces it. Existing disk format may change if the tests' host-side readers
  (`tests/imagelog.py`, `system/edit/demo/session.py disk`) change with it.

# Stage 5, wave 12 interfaces

## gz: compressed responses (crates `system/fetch`, `system/wire`, branch `gz`)

- Requests carry `Accept-Encoding: gzip, deflate` (the request spec and `InputOk` Write clause
  restated with the header, as was done for User-Agent). Responses with `Content-Encoding:
  gzip` or `deflate` (zlib-wrapped per RFC 9110; raw DEFLATE accepted as the common deviation:
  say so) are decoded with `//flate` under the fetch's body limit (the limit applies to the
  decoded size, proved from flate's `limited` clause; the encoded size stays bounded as now).
- Theorems restated: where fetch says the page bytes are the body the parser found
  (`received ≡ D ++ E`, `parse_http D ≡ Ok …`), the result is now `decode_body encoding body`,
  with `decode_body identity b ≡ b`; a body that fails to decode is an error
  (`Error::BadEncoding`), never shown raw. `Secure`/`SecureDone` unchanged in meaning.
- Unknown codings (`br`, `zstd`) → error (we do not ask for them).
- Tests: unit vectors; `tests/fetch.py`, `tests/https.py`, `tests/web.py` host servers gain a
  gzip-served page; expected request bytes updated for the new header.
- You own `fetch`, `wire`; `nav` only for the new error's match arm.

## jpeg: the web's photographs (crate `system/jpeg`, branch `jpeg`)

- Pure, `#![total]`, depends on `//gfx`: baseline sequential JPEG (ITU T.81: SOF0, 8-bit,
  Huffman, 1 or 3 components, sampling factors 1 or 2, restart intervals, JFIF/Adobe markers
  for colour space, EXIF skipped), then progressive (SOF2) if time allows. Output like
  `png::Image` (0xAARRGGBB pixels, alpha 255) with the same size-limit discipline.
- Spec: marker/segment grammar; Huffman tables per Annex C; entropy decoding of DC/AC
  coefficients (Annex F) with byte stuffing; dequantisation; zig-zag; an integer IDCT fixed by
  the spec (state it as a function, e.g. the exact fixed-point algorithm, since T.81 only
  bounds IDCT accuracy), level shift, upsampling (replication at first), YCbCr→RGB in fixed
  point. Proved: `decode b lim ≡ specs.decode b lim` with the spec decoder-independent where
  the standard is (Huffman code construction, coefficient decoding), total, no out-of-bounds,
  sizes bounded. Tested: images written by the host (Pillow, several qualities, subsamplings,
  grey, restart markers) within a stated per-pixel tolerance of Pillow's decode, and exact
  against a Python transliteration of the spec; truncated and corrupted files refused or
  decoded without panic.
- A demo binary showing a JPEG from a disk on `/fb` with a QEMU screendump test (model: the
  Python transliteration), like `png/demo`.
- New crate only; additions elsewhere limited to your test's lines in `tests/all.sh`/`Makefile`.

## lazy: a store bigger than memory (crates `system/image`, `system/imagelib`, `system/store`, branch `lazy`)

Parts 3 and 4 of `storage`, which were not attempted. Boot reads the whole disk and keeps every
object in memory.
- Boot reads record headers only (or a checkpointed index) and builds hash → (offset, length);
  object bytes are read from `/disk` when asked for, and the hash is checked at read: proved,
  a returned object hashes to the asked hash, or the read reports failure.
- The model changes from "the store in memory equals the journal on disk" to "the index
  describes the journal on disk"; `OnDisk`, `Ran`, `Handled`, `Did`, `Saves`, `save-disk`,
  `save-boots` and the session theorem are restated over it, each with the reason. Commands
  that read objects (`get`, `cat`, the browser's `store:` pages, the editor's open) gain disk
  reads in their I/O contracts.
- Plan the proof before coding: write the restated definitions and the list of theorems that
  change into `system/image/README.md` first (commit it), then do the work in steps that each
  build. If the full restatement cannot be finished, finish a smaller sound step instead
  (for example: index built from headers at boot with bodies still cached, hash-checked) and
  report exactly where it stands; never leave unproved code on the branch.
- Test: a 64 MiB disk with a few thousand objects under QEMU `-m 256M`; boot time and memory
  before and after.
- Roots history (`roots`, `checkout ROOT`) only if the above is done.
- You own `image`, `imagelib`, `store`; `desktop`, `edit/demo` only where a signature forces it.

## rich: styled inline text and more of HTML (crates `system/doc`, `system/html`, `system/browse`, `system/nav`, branch `rich`)

Parts 3 and 4 of `text`, not started there (its README notes sketch a plan: mark-up stays in
the document bytes so the round trip is kept, style is packed into the cell value alongside
the code point, links are tracked per span).
- `doc`: inline spans within a block: bold, italic, code, link(target). Own-format syntax for
  them with the parse/print round trip and `Normal` kept; layout wraps the visible characters
  (mark-up takes no cells) with the wrap theorems over visible text; each laid-out cell carries
  (code point, style, optional link index); the view's pixel theorem draws style (bold: the
  glyph OR its copy shifted one pixel; italic and code: colour; link: colour and underline).
- `browse`: links are spans; `n`/`p` walk links in document order (several per line), the
  selected link is highlighted cell-exactly, Enter follows it, a mouse click on a link's cells
  follows it; the link-target theorem restated per span. Link lines of the old kind still work.
- `html`: `a` inline within its paragraph; `b/strong/i/em/code/kbd/samp/tt`; `h1..h6`; `ul`,
  `ol` (numbered, nested with indentation), `blockquote` (prefix), `pre`, `hr`, `br`, `dl`;
  tables as one row per line with cells joined by ` | `; `img` as `[image: ALT]` (a link to
  the image address) until images are drawn; `title` to the page title. The text theorem
  restated precisely: which words are added (numbers, bars, prefixes) and that all source
  text is otherwise preserved in order.
- Python models (`system/browse/demo`, `tests/web.py`, `tests/desktop.py`, the html model) kept
  in step; the QEMU sessions gain a page exercising spans and several links on one line.
- If the whole cannot be finished with proofs, finish `doc`+`browse` spans completely before
  starting the html elements, and report where it stands; no unproved code on the branch.
- You own `doc`, `html`, `browse`, `nav`; `desktop` only where a signature forces it.

# Stage 5, wave 13 interfaces

## lazy2: the shell on the lazy store (crates `system/image`, `system/imagelib`, `system/store`, branch `lazy2`)

`lazy` built and proved the pieces (`store::Index`, `Lazy::plan`/`commit` with `commit-holds`,
`read_exact`, `fetch` with `hashed`, the boot `scan` with `Scanned`, the I/O statements restated
to allow reads) and wrote the plan in `system/image/README.md` ("A store bigger than memory:
where it stands"). Not done: using them.
- Wire `Lazy` into `run_command`, `set_named`, `save_named`, `run_named`, `handle_line`,
  `serve` and `run` (boot calls `scan`); `get`, `cat`, `ls` sizes, `save`/`rm` directory reads
  go through `fetch`. Re-answer the goals in `Run.antt`, `Named.antt`, `Session.antt` and the
  `Serving` invariant; `ran-disk`, `save-disk`, `save-boots` and the session theorem hold in
  their restated forms. `host.rt`'s `Shell` (desktop terminals, editor, files window, the
  worker's `store:` pages) moves to the lazy store too: the worker makes no system calls, so
  the main thread fetches and hands bytes over, as it already hands objects.
- Do it in steps that each build with proofs (boot scan first with objects still cached; then
  one command at a time), committing each; if it cannot all be finished, stop at a step where
  everything on the branch is proved and used, and say which commands still use the cache.
- Measure with `tests/bigdisk.py`/`tests/bigboot.py`: boot time and the smallest `-m` that
  boots, before (6 s at 256M, fails at 128M) and after; add the big-disk boot to `make test`
  only if it runs in under a minute.
- Roots history (`roots`, `checkout ROOT`) only if the above is done.
- You own `image`, `imagelib`, `store`; `desktop`, `edit/demo` only where a signature forces it.

## htmlrich: real pages with style (crate `system/html`, branch `htmlrich`)

`rich` gave `doc` inline spans (bold, italic, code, link) and `browse` links as spans, and
made `html` escape doc's mark-up bytes. Not done: `html` producing spans. Its README ("Not
established") has the planned design, and the reverted work in progress is at
`/tmp/claude-1000/s/640752285673/scratchpad/rich/html-part3-wip.patch` (may be gone; then
start from the README).
- Inline: `b/strong`, `i/em/cite/var`, `code/kbd/samp/tt` to spans; `a href` to a link span
  inside its paragraph (no more separate link lines for inline links; a link outside any text
  block still gets its own line). Nested and unclosed tags handled totally (a style ends at
  its block's end). The `links` theorem restated: the document's link spans, in order, are
  the page's `a href` targets resolved against the base; the `text` theorem: visible words
  preserved in order, mark-up adds none.
- Blocks: `h1..h6`; `ul`, `ol` (numbered from `start`, nested with indentation); `blockquote`
  (prefix); `pre` (verbatim); `hr`; `br`; `dl/dt/dd`; tables as one line per row, cells joined
  by ` | `, `th` bold; `img` as a link span `[image: ALT]` to the resolved `src` (until images
  are drawn); `title` exposed as the page title (nav uses it if present); `head`, `script`,
  `style`, `template`, `noscript` content dropped. The text theorem states exactly which
  words are added (list numbers, bars, quote prefixes, the image label).
- Python html model and `tests/web.py`'s served HTML page kept in step, with a page using
  every element above, pixel-checked.
- Inline first, fully proved, before blocks. You own `html`; `nav` only for the title;
  `doc`/`browse` additions only if a needed lemma is missing.

## pageimg: images in pages (branch `pageimg`) — wave 14

Goal: an HTML page's `<img src>` is fetched, decoded and drawn in the browser (standalone `browse/web` and the desktop's browser windows).

Owns: `system/html` (only the `img` step), `system/doc` (a new image block), `system/browse`, `system/nav`, `system/desktop` (worker/browser glue and window title only). Uses `png`, `jpeg`, `fetch`, `gfx` as they are (bug fixes allowed, statements kept).

Steps, each proved and committed on its own:
1. **doc**: a block kind `Image { target, alt }` with a source syntax line (pick one that cannot collide with existing mark-up; escape as html already does). `doc_words` for it are the alt words; a new `images doc` list beside `links`. Existing theorems keep their statements.
2. **html**: `<img src alt>` produces that block (target = `link_target base src`), replacing the `[image: ALT]` label when `src` is present. New clause: every element of `images result` is the resolved `src` of an `img` on the page (same shape as `targets`). `links` clause word for word.
3. **browse**: layout takes a map target -> decoded picture (width, height, RGBA); an image block with a picture occupies `ceil(h / line_height)` rows, scaled down (nearest neighbour, proved bounds: never writes outside the window's content rectangle) when wider than the content width; without a picture it shows the alt label as now. Scrolling and link selection theorems (`TopKept`, `SelKept`) keep their statements.
4. **nav**: after a page loads, fetch each image target (same scheme rules as navigation: an https page never loads http images; cap count 32, bytes 4 MiB each, pixels 4 Mpx), decode by content (PNG signature / JPEG SOI), store results in the session. A failed or refused image leaves the alt label; it never fails the page. Theorem: a picture shown for target `t` is `decode (body fetched for t)` per the png/jpeg specs.
5. **desktop + web**: wire it (fetches stay one at a time on the worker); also use `nav::title_for` for the window title when non-empty.
6. tests: model + pages with a PNG and a baseline JPEG served by `tests/web.py`'s server, screen dumps against the model; a broken image; an http image on an https page.

## progjpeg: progressive JPEG (crate `system/jpeg`, branch `progjpeg`) — wave 15

Most JPEGs on the web are progressive (SOF2); today they are refused. Add progressive decoding: spectral selection and successive approximation, DC and AC scans, EOB runs, refinement scans, multiple scans accumulated into the coefficient arrays, then the existing dequantise/IDCT/upsample/colour path. Spec first (extend `jpeg`'s spec and `gen/jpegspec.py`, checked against Pillow on real progressive files generated locally with PIL), then code proved `≡` spec with the existing output limit kept. `decode`'s existing statement for baseline files must still hold word for word; the progressive case is an added disjunct or a generalised spec that reduces to the old one for SOF0 (prove that reduction). Refused inputs stay refused totally (no panic, bounded memory). Owns `system/jpeg` only; add a progressive JPEG to tests/web.py's image page only if all else is done.

## puthash: a boot that does not hash the disk (crates `system/store`, `system/image`, `system/imagelib`, branch `puthash`) — wave 15

After lazy2 the boot scan hashes every object (10.5 s for 64 MiB at 256M, was 6.3 s). Change the log format so a put record carries its object's hash and length up front, the scan builds the index from record headers alone, and `fetch` (which already checks the hash of what it reads) remains the place where content is verified. State exactly what the scan theorem now gives (index pinned to the headers; content pinned at fetch) and what a corrupted body does (fetch reports it; never a wrong answer). Keep a format version byte so an old disk is refused cleanly, update `tests/imagelog.py`, `tests/bigdisk.py`, `bigboot.py`, and the host-side tools. Measure before/after with the 64 MiB / 3000 object disk at `-m 128M` and `-m 256M`. Also in scope (tests only): `tests/all.sh` `console` and `clock` feed input after a fixed sleep and can lose the first byte on a slow boot — make them wait for a boot line first, as `tests/image.sh` now does.

## deskstore: the desktop on the lazy store (branch `deskstore`) — wave 16

Today `host::Shell` (system/image/src/host.rt), and through it the desktop, its terminals, the files window, the editor (and `system/edit/demo`) and `store:` pages in the browser, hold the whole disk in memory (`Journal`/`Store`). Move them onto `Lazy` (index in memory, objects read from disk on demand, header-only scan from wave 15) so the desktop boots on a disk larger than memory.

Owns: `system/image` (host.rt and what it needs), `system/desktop`, `system/edit` (demo glue), `system/nav` (only how `store:` pages get their bytes). I/O ownership cannot cross threads: disk reads happen on the thread that owns the disk; the worker asks for an object by hash over the existing channel pattern and gets bytes back (one request at a time is fine).

Steps, each proved and committed: (1) `host::Shell` over `&mut Lazy` with its contracts restated the way lazy2 restated the standalone shell's (old clause word for word under `ForAll`/`Holds`/`ReadsIn`; say so in the README); (2) terminals in the desktop; (3) files window and editor load/save; (4) `store:` pages in nav/worker via fetch-by-hash; (5) remove the in-memory `Journal` path if nothing uses it, or say what still does; (6) a desktop boot test on a disk bigger than guest memory is NOT added to `make test` (too slow) but run once by hand and reported (`tests/bigdisk.py`, `-m 128M`, 200 MiB disk).

## pix2: interlaced PNG and GIF (crates `system/png`, new `system/gif`, branch `pix2`) — wave 16

1. **png**: Adam7 interlaced PNGs are refused today. Add them: spec (the seven passes, per-pass scanline sizes and filtering, placement) then code proved `≡` spec; the non-interlaced statement kept word for word (or a proved reduction, as progjpeg did for baseline). Same output limit. Also list in the README which colour types / bit depths / tRNS cases are handled and add any that are missing and cheap.
2. **gif**: a new crate `system/gif` in the shape of `png`: `decode(limit, bytes) -> Option<Image>` (same `Image` type the browser takes from png/jpeg), GIF87a/89a, first frame only, global/local colour table, LZW with variable code size and clear/end codes, interlaced frames, transparency index composited like png's alpha (see how nav's `decode_image` composites), frame placed on the logical screen. Spec + Python model checked against Pillow on locally generated files; code proved `≡` spec, total, bounded memory, refuses everything else.
3. **nav**: one added arm in `decode_image` (GIF signature) with its theorem extended the same way; touch nothing else in nav (another agent is editing nav's `store:` path).
4. tests: add an interlaced PNG and a GIF to tests/web.py's picture page only if 1-3 are done.

## forms: typing into pages (branch `forms`) — wave 17

Goal: a page's `<form>` with text fields and a submit button works in the browser (standalone `browse/web` and desktop browser windows), for `method=get` and `method=post` with `application/x-www-form-urlencoded`.

Owns: `system/html` (form elements only), `system/doc` (a field/button block or span kind), `system/browse` (focus and editing of a field, drawing), `system/nav` (submission), `system/fetch` + `system/wire` (request body for POST: `Content-Length`, `Content-Type`), desktop/web key routing only.

Steps, each proved and committed:
1. **wire/fetch**: POST with a body; request-bytes theorem extended (the bytes sent are exactly `request_bytes method target headers body`); GET statements unchanged. Redirect rules: 303 (and 301/302 after POST) continue as GET without the body; 307/308 after POST are refused (shown as an error), never re-sent silently.
2. **doc + html**: `input type=text|search|hidden|submit` (others shown as a label, not submitted except `hidden`), `textarea` (single-line edit is acceptable), `button`, `form action method`. A new `forms doc` list: for each form its resolved action, method and ordered fields (name, initial value, kind). Theorem in the shape of `targets`: every form action is the resolved `action` of a `form` on the page; field names/values are the page's attribute bytes. Existing clauses keep their statements.
3. **browse**: n/p selection also visits fields and submit buttons; Enter on a field starts editing (reuse `edit`'s proved line-editing by character if it fits), Enter again or on a button submits. Editing state is per page; drawing proved in bounds like pictures.
4. **nav**: `submit` builds the urlencoded body (spec: exact percent-encoding per the URL standard's form-urlencoded serializer, proved `≡` spec; round-trip lemma decode∘encode = id), GET appends `?query` replacing any existing query, POST sends the body. Scheme rules as for navigation: a form on an https page never submits to http (refused with a message). Theorem: the request made is exactly the one the spec derives from the page's form and the user's field values.
5. tests: `tests/web.py`'s server gets an echo endpoint for GET and POST; type into a field over QMP, submit, compare screen dumps with the model.

## cookies: a cookie jar (crates `system/wire`, `system/fetch`, `system/nav`, branch `cookies`) — wave 18

Goal: sites that set cookies (logins, sessions) work across requests within one browser session. Memory only (nothing written to the store yet).

1. **wire**: parse `Set-Cookie` (name, value, `Domain`, `Path`, `Secure`, `HttpOnly`, `Max-Age`, `Expires` in the three HTTP date forms, `SameSite` read but only recorded) per RFC 6265 section 5.2, total, proved `≡` spec; serialise a `Cookie:` header.
2. **jar** (in nav or a new small crate `system/jar`): storage model of RFC 6265 5.3 and matching of 5.4: host-only flag, domain-match, path-match, default-path, expiry against the session clock, replace on same (name, domain, path), limits (4096 bytes per cookie, 50 per domain, 1000 total, oldest evicted). Refuse a `Domain` that is not the request host or a parent of it, and refuse single-label and (a small built-in list of) public-suffix domains (`com`, `org`, `net`, `co.uk`, … — say in the README that the full public suffix list is not included).
   Theorems: (a) a cookie is sent to a request only if its domain matches the request host, its path matches, it is not expired, and — if `Secure` — the request is https; (b) a cookie set by host H is never sent to a host that is neither H nor inside the `Domain` H was allowed to set; (c) the `Cookie` header bytes are exactly the serialisation of the matching cookies in the RFC's order.
3. **fetch/nav**: requests carry the jar's `Cookie` header (also image fetches and form submissions, also across redirects with the jar updated at each hop); responses update the jar. The request-bytes theorems are extended, statements for the no-cookie case kept (as forms did with `sent-get`).
4. tests: tests/web.py's server gets a login-ish flow (a POST sets a cookie, a later page needs it; a Secure cookie not sent over http; a cookie for another host refused), driven like tests/forms.py.

## tlsproof: what the TLS layer guarantees (crate `system/tls` and its users' glue only where needed, branch `tlsproof`) — wave 18

Today nothing proved says that an https request leaves the machine encrypted, or that the transcript hash checked in Finished is the hash of the messages actually exchanged. Close as much of that as fits, in this order, each a committed proved step; where something does not fit, state precisely what remains assumed:
1. **Record layer**: every byte the connection writes to the transport after the handshake keys are installed is an AEAD record `seal(key, nonce(seq), aad, plaintext‖type)` per the RFC 8446 record spec, with the sequence number incrementing by one per record and never reused under one key; application data handed to `write` appears on the wire only inside such records (no plaintext path).
2. **Transcript**: the hash fed to the Finished/CertificateVerify checks equals the hash of exactly the handshake messages sent and received so far, in order (a ghost transcript carried in the connection state).
3. **Key schedule**: the traffic keys installed are `derive(...)` of the spec's key schedule from the shared secret and that transcript (spec written against RFC 8446 section 7.1; code `≡` spec).
4. **Server authentication link**: the connection reaches the "application data may be sent" state only if the certificate path check accepted for the name asked and CertificateVerify verified under the leaf's key over that transcript and the server Finished verified. State this as one theorem on the state machine (`Established c → Authenticated c name`).
5. A README section "What a padlock means here" listing exactly the assumptions left (crypto primitives' own security, not constant time, no revocation, DNS, the unverified nucleus and randomness source).
Existing statements are kept. No behaviour change is expected; tests must pass unchanged.

## forms2: fields in the page (branch `forms2`) — wave 19

Wave 17 put a page's forms in a separate panel (`f`); the page shows only labels. Make forms part of the page.

Owns: `system/doc`, `system/html` (form elements), `system/browse`, `system/nav` (formview, submit, the jar hand-back), desktop/web key routing and tests.

1. **doc + html**: a field span/block kind so that `input` (text, search, password shown as dots, checkbox, radio, submit), `textarea`, `select`/`option` (shown as its chosen option; Enter cycles options) and `button` (with its own text) appear where they are in the page, in document order with links. `forms` (wave 17) keeps its theorem; add: the i-th field shown is the i-th control of `forms_of`.
2. **browse**: n/p visit links and controls in page order; Enter on a text control edits in place (caret drawn, proved in bounds), Space/Enter toggles a checkbox, selects a radio (clearing its group), cycles a select; Enter on a submit control (or in a text field) submits. Values are per page and survive scrolling and relayout (`resize`), with a theorem like `SelKept`.
3. **nav**: form data per the HTML rules (checked checkboxes/radios only, default value `on`, the chosen option's value or text, the activated submit button's name/value only); `submission` theorem extended, wave-17 statement kept for forms with only text/hidden/submit controls. Proved clause that the submitted values are the ones shown (wave 17 left this unproved). Remove the panel, or keep `f` as a list that jumps to a control.
4. **jar hand-back**: today a page fetch and an image fetch each start from a copy of the session's jar and the session keeps whichever was stepped last, so a cookie can be lost. Make updates merge (apply each response's `Set-Cookie` to the session's jar) and state it as a clause.
5. tests: `tests/forms.py` drives inline fields, a checkbox, a radio group, a select; screen dumps compared with the model (extend session.py's model); one form driven inside a desktop browser window (`tests/desktop.py`).

## css: style sheets (new crate `system/css`, branch `css`) — wave 20

A standalone crate; nothing else is touched (html, browse and nav are being edited by `forms2`; wiring comes in a later wave).

1. **Parse**: `parse(bytes) -> Sheet`, total, never panics, bounded (rule/declaration limits, refusing nothing: unknown or malformed rules and declarations are skipped as CSS Syntax 3 error recovery says, including nested blocks, strings, comments, escapes, at-rules skipped whole except `@media` whose `screen`/`all` contents are kept). A `Sheet` is an ordered list of rules; a rule is a selector list and declarations (property, value, `!important`).
2. **Selectors**: type, universal, class, id, attribute (`[a]`, `[a=v]`, `[a~=v]`), compound, the descendant and child combinators, comma lists; `:link`, `:first-child`; others make that selector never match (the rest of a comma list still counts). Specificity as Selectors 4. `matches(sel, path)` where `path` is the element and its ancestors, each with tag, id, classes, attributes and child index. Spec in `specs/` readable against the standard; code proved `≡` spec.
3. **Cascade**: `computed(sheets, path, inline, parent) -> Style` for the properties a page here can show: `color`, `background-color`, `font-weight`, `font-style`, `text-decoration`, `text-align`, `display` (`none`/`block`/`inline`/`list-item`), `white-space` (`normal`/`pre`), `margin-left`/`padding-left` as an indent in px, `font-size` as a size class; colours as html's inline styles take them (names, `#rgb`, `#rrggbb`, `rgb()`), shorthand `background`, `font`, `margin` as far as they set the above. Order: importance, then inline over sheet, then specificity, then source order; inheritance for the inherited properties; `inherit`/`initial`. Spec: the winning declaration is the maximum of that order among the matching ones; code proved `≡` spec.
4. **Print**: `print(sheet)` with `parse(print(s)) ≡ s` for every sheet `parse` can return.
5. Tests: a Python model of the spec (`model/`) run against the crate on generated sheets and paths; hand cases from the standards' examples. No reference engine is on this machine: say so in the README.

## script: a small script engine (new crate `system/script`, branch `script`) — wave 20

A standalone crate; nothing else is touched. The aim is the core of ECMAScript that page scripts use, run with hard bounds, so a later wave can give it a document to act on.

1. **Syntax**: lexer and parser for: `var`/`let`/`const`, functions (declarations, expressions, arrows), `if`/`else`, `while`, `do`, `for` (classic and `for…of` over arrays), `return`, `break`, `continue`, `throw`, `try`/`catch`/`finally`, blocks, expression statements; literals (numbers, strings with escapes, template literals without tags, booleans, `null`, `undefined`, arrays, objects); operators with the standard precedence (arithmetic, comparison, `===`/`!==`/`==`/`!=`, logical with short circuit, `?:`, assignment and compound assignment, `++`/`--`, `typeof`, unary, `in`, comma, member, index, call, `new` only for the built-ins below); automatic semicolon insertion. Anything else is a syntax error with a position, never a panic. `print(ast)` with `parse(print(a)) ≡ Some a`.
2. **Values and evaluation**: undefined, null, booleans, numbers (IEEE doubles if the language can do them exactly; if not, say precisely what number model is used and why), strings, objects (insertion-ordered properties, prototype-less except for the built-ins), arrays, closures with lexical scope (`let`/`const` block scope, `var` function scope, hoisting of function declarations). Built-ins: the usual `String`/`Array` methods that need no regexp (`length`, `indexOf`, `slice`, `substring`, `split`, `join`, `push`, `pop`, `map`, `filter`, `forEach`, `concat`, `toUpperCase`, `toLowerCase`, `trim`, `charAt`, `charCodeAt`, `includes`), `Math` (floor, ceil, abs, min, max, round), `parseInt`, `String()`, `Number()`, `JSON.stringify` for plain data, `Object.keys`. The embedder passes a host table of named native functions (`console.log` in the demo).
3. **Bounds**: `run(limits, source, host) -> Outcome` with a step budget and a heap budget (cells and string bytes); running out of either is an ordinary outcome. Proved: total, never panics, the heap never exceeds the budget, steps never exceed the budget. No recursion deeper than a stated bound on the machine stack (an explicit stack or a depth budget).
4. **Meaning**: a spec semantics in `specs/` (big-step with fuel is fine) for at least expressions, variables, control flow and calls, and the evaluator proved `≡` it; built-ins may be specified one by one or left tested, said which. State plainly where the semantics departs from ECMAScript.
5. Tests: `node` may be on this machine (check; install nothing): a corpus of small programs whose output under the crate equals `node`'s, generated and hand written; without `node`, expected outputs written by hand from the standard. A demo binary `system/script/demo` that runs a script from stdin on Linux.

## forms3: the rest of the controls (crates `system/html`, `system/doc`, `system/browse`, `system/nav`, `system/desktop`, branch `forms3`) — wave 21

What `forms2` left out (see its "Not done" in the html, browse and nav READMEs).

1. **Checkbox and radio**: state in the page (`[x]`/`[ ]`, `(o)`/`( )`), Enter or Space toggles a checkbox and chooses a radio (un-choosing the others of the same name in the same form), `checked` gives the initial state. Form data per the HTML standard: only checked ones, value defaulting to `on`. Extend the spec of `form_data` and the `shown` theorem (`ShownSub`) so that what is submitted is exactly what the page shows, including these; the wave-17 statement kept for forms without them (or a proved reduction).
2. **select/option**: shown as `{CHOSEN}`, Enter cycles options (`selected` gives the initial one, else the first), submitted value is the chosen option's `value` or its text. Same theorem. `multiple` is shown and submitted as single-choice; say so.
3. **textarea**: shown as a field with its text as the initial value, typed like a text field (one line; say so).
4. **`<button>`** shows its own text alone; `type=submit` default, `type=button`/`reset` do not submit (`reset` restores the initial values, proved to equal the freshly loaded page's values).
5. **Loose ends**: a second control clicked while typing moves the caret (only one caret drawn); a page brought back with `b` can submit (keep forms with the history entry, with the theorem that the form used is the one of the page shown); `hidden` inputs still submitted and never shown.
6. tests: tests/forms.py gets a page with every control and checks the server received exactly the shown values; the desktop form test gains one checkbox and one select.

## scriptsem: what a script means (crate `system/script`, branch `scriptsem`) — wave 22

Wave 20 left the evaluator proved total and bounded but with no statement of what it computes.

1. `specs/Eval.antt`: a big-step semantics with fuel over the crate's AST and heap model (the heap primitives already equal `specs/Heap.antt`): expressions, variables and scopes (TDZ, `var` hoisting, closures), assignment, control flow (`if`, loops, `break`/`continue`/`return`), calls, `throw`/`try`/`catch`/`finally`, and the budgets as outcomes. Written to be read against ECMAScript with the README's departures; built-ins enter as an abstract function of their arguments unless specified.
2. The evaluator proved `≡` that spec (same outcome, same final heap, same steps), in stages: expressions without calls; statements; calls and closures; exceptions. Commit per stage; report exactly how far the `≡` reaches.
3. Printer round trip `parse(print(a)) ≡ Some a` proved, or the precise obstacle.
4. Specs for the pure built-ins that are cheap (`indexOf`, `slice`, `substring`, `charAt`, `includes`, `join`, `Math.*`, `parseInt`), each `≡`.
No behaviour change except bug fixes the proofs uncover (list them, each with a corpus case checked against `node`). Do not change the number model: another agent is building `system/float` and a later wave swaps it in.

## float: IEEE doubles as functions (new crate `system/float`, branch `float`) — wave 22

A standalone software binary64, so that script numbers can be real doubles with results stated as functions.

1. `F64` as its 64 bits. Spec (`specs/`): the value of a bit pattern as an exact rational (or ±inf/NaN), and `round` = round-to-nearest-even of an exact rational to binary64, including subnormals, overflow to infinity and signed zero.
2. `add`, `sub`, `mul`, `div`, `rem` (ECMAScript `%`), `sqrt`, `neg`, `abs`, `floor`, `ceil`, `trunc`, `round` (ECMAScript `Math.round`), comparisons (`eq`, `lt`, `le` with NaN and ±0 rules), `from_i64`, `to_i64` (exact when integral and in range), `to_int32`/`to_uint32` (ECMAScript ToInt32/ToUint32). Each proved `≡` `round(exact op)` with the IEEE special cases spelled out in the spec; total, no panics.
3. `parse(decimal bytes) -> F64` correctly rounded for every input (ECMAScript StringToNumber grammar: sign, digits, fraction, exponent, `Infinity`, hex/octal/binary integer literals), and `print(F64) -> bytes` = ECMAScript Number::toString (shortest digits that round-trip, its exponent rules). Proved: `parse(print(x)) ≡ x` for every non-NaN x if reachable; at least: both total, and print's digits parse back (state which is proved, which tested).
4. Tests: against this machine's hardware doubles through Python `struct`/`float` and `node` (both local): directed edge cases (subnormals, ties, overflow, signed zero, NaN) and a few hundred thousand random operand pairs generated into test vectors of reasonable size (keep the checked-in vectors under 1 MB; a larger sweep may run from a script and be reported).

## styled: pages that follow their style sheets (crates `system/html`, `system/doc`, `system/browse`, `system/nav`, `system/gfx` if needed, branch `styled`) — wave 23

`system/css` exists and is used by nothing. Wire it in, in this order.

1. **html → css**: `<style>` contents and `style="…"` attributes are parsed with `css::parse`/`parse_declarations`; while building the document each element's path (tag, id, classes, attributes, child index, ancestors) is kept and `css::computed` gives its style. Theorem: the style each piece of text is given is `css::computed` of the page's sheets (in document order), its element path, its inline declarations and its parent's style. A built-in user-agent sheet (as css text in the crate) expresses today's tag behaviour (`b`, `i`, `h1`…, `pre`, `a`), so a page without CSS produces exactly the document it does today (proved or, failing that, checked on the whole html test corpus with 0 differences; say which).
2. **What shows** (doc and browse; see "What doc can show" in css's README): `display: none` drops the element; `font-weight`, `font-style`, `white-space: pre`; **`color` and `background-color`** on spans and blocks; `text-decoration` underline/line-through; `text-align` left/center/right for a block; `margin-left`/`padding-left` as an indent in character cells; font-size classes onto the heading sizes that exist. doc's text format gains the mark-up needed (kept a strict extension: every old document parses as before, `Plain` and the round-trip theorems restated only as far as needed and listed). browse draws them; the layout theorems (`layout_pics`, `page_lines`, fit-in-window, relayout keeps bytes) are kept.
3. **Inline controls**: form controls and their labels sit in the line of text they are in (today each is a block of its own), unless styled `display: block`; a control never splits across lines; the `fields`/`ShownSub` theorems are kept.
4. **External sheets**: `<link rel=stylesheet href>` fetched by nav the way images are (same jar, same padlock rules: a sheet fetched over http on an https page is refused), page shown first without and relaid when sheets arrive; bounded count and size. Do this only if 1–3 are done.
5. tests: a styled page in tests/web.py with colours, hidden elements, centred text, an indent and an inline form, pixel-checked through the Python models (extended); the unstyled corpus unchanged.
Not in this wave: floats, positioning, flex/grid, tables beyond today's, box borders, fonts. Scripts are another agent's (do not touch `system/script`, `system/float`).

## scriptnum: script numbers are doubles (crate `system/script`, additions to `system/float`, branch `scriptnum`) — wave 24

1. **Swap the number model**: a script number is a `float::F64`. `specs/Numbers.antt`, `specs/Ops.antt` and `specs/Eval.antt` restated with ECMAScript's Number semantics through float's spec functions (`+ - * / %`, comparisons with NaN and ±0, `===`/`==`, ToInt32 for bitwise operators, which are added: `& | ^ ~ << >> >>>`; `**` for non-negative integer exponents by repeated multiplication is NOT ECMAScript-exact, so leave `**` out unless exact). The `Agrees` theorems of wave 22 kept for all four stages. RangeError for fractions/large values goes away; -0 exists; literals are any decimal ECMAScript accepts.
2. **Texts**: ToString(number) is `float::print` and StringToNumber is `float::parse`, so the wave-22 UNSPECIFIED hole for string→number closes as far as float states those functions (they are tested, not specified: in script's spec they enter as float's functions, and say so). Array indices, `length`, `charAt` etc. take ToIntegerOrInfinity-style conversions, specified.
3. **Math**: `floor`, `ceil`, `round`, `abs`, `min`, `max`, `sqrt`, `trunc`, `sign`, plus `Number.isInteger`, `isNaN`, `isFinite`, `toFixed` (if exact through float's big-number path; else leave out), `Math.random` through the host (not specified).
4. **Specs for the remaining built-ins** left UNSPECIFIED in wave 22 (`split`, `toUpperCase`, `toLowerCase`, `trim`, `charCodeAt`, `concat`, `push`, `pop`, `map`, `filter`, `forEach`, array `slice`/`indexOf`/`includes`, `Object.keys`, `JSON.stringify`), each proved; report those not reached.
5. **Arena-independent printer statement**: define the tree an arena denotes from its root and prove `denote(parse(print(a))) ≡ denote(a)` for every `a` that `parse` returns, or get as far as possible and state the obstacle.
6. Corpus: extended with fraction, NaN/Infinity/-0, bitwise and formatting cases checked against local `node`; the wave-20 departures list in the README updated.

## styled2: colour, alignment and inline controls (crates `system/doc`, `system/html`, `system/browse`, `system/nav`, `system/gfx` if needed, branch `styled2`) — wave 25

Wave 23 did step 1 of `styled` (html computes every element's style, theorem `run-chain`) and, of step 2, only what doc could already show. The rest of that brief, unchanged in intent, in this order:

1. **doc + browse**: the doc text format and model gain, as a strict extension (every old document parses and lays out exactly as before): a foreground and a background colour on inline spans and on blocks, underline / line-through spans, block alignment (left/centre/right), block indent in character cells. browse draws them. Layout theorems (`layout_pics`, `page_lines`, fit-in-window, relayout keeps bytes, the forms `fields`/values clauses) kept; new clauses: a centred/right line still fits the window; an indented block's lines start at the indent; colours do not change layout (layout of a document equals layout of the same document with colours erased).
2. **html**: the style pass maps `color`, `background-color`, `text-decoration`, `text-align`, `margin-left`/`padding-left` from the computed `css::Style` onto that mark-up, with the theorem extended: what each piece of text is given is a stated function of its element's computed style. Link colour stays doc's unless the page sets one. Contrast guard: none (say so).
3. **Inline controls**: form controls and their labels sit in the line of text they are in unless `display:block`; a control never splits across lines; `fields`/`ShownSub`/`reset-fresh` kept.
4. **User-agent origin**: the built-in sheet loses to any page rule regardless of specificity (fix of a wave-23 departure), with `run-chain` restated accordingly (add an origin-aware entry to css if needed, as an addition).
5. **External sheets** (`<link rel=stylesheet>`): fetched by nav like images (same jar, mixed-content refusal), bounded count and size, page relaid when they arrive. Only if 1–4 are done.
6. tests: the styled page in tests/web.py gains colours, centred and indented text, a line-through, and an inline form, pixel-checked through the extended Python models; all existing dumps unchanged.

## dom: a document scripts can act on (new crate `system/dom`, additions to `system/script`, branch `dom`) — wave 26

A standalone crate (html, doc, browse, nav are being edited by `styled2`; wiring into the browser is a later wave). It depends on `system/html` (tokenizer, read-only), `system/css` (selectors) and `system/script`.

1. **Tree**: `Dom` = an arena of nodes (element with tag and attributes, text, comment) built from `html::tokenize`'s tokens with html's own nesting rules (the same implied end tags the builder uses; say where it differs from the HTML standard's tree construction). `serialize(dom) -> bytes` such that `build(tokenize(serialize(d))) ≡ d` for every `d` that `build` returns or that the mutation operations below produce (proved, or the exact obstacle), and for a page `p` with no script, `html::page(serialize(build(tokenize(p))))` equals `html::page(p)` (proved or corpus-tested with 0 differences; say which). Bounded: node and byte budgets, total, no panics.
2. **Operations** (each with a spec on the abstract tree, proved): `get_element_by_id`, `query_selector`/`query_selector_all` (through `css::matches` on the node's path), `text_content` get/set, `get_attribute`/`set_attribute`/`remove_attribute`, `create_element`, `create_text_node`, `append_child`, `insert_before`, `remove_child` (no cycles: proved the tree stays a tree), `inner_html` get/set (set = parse fragment), `children`, `parent`, `tag_name`, `class_list` add/remove/contains, `value`/`checked` for controls as attributes.
3. **Binding to script**: a `script::Host` implementation exposing `document.getElementById`, `document.querySelector(All)`, `document.createElement`, `document.createTextNode`, `document.body`, `document.title`, and on elements the operations above as properties/methods, plus `addEventListener(type, fn)` (listeners recorded; `dispatch(dom, engine, node, type)` calls them through `Engine::call`, bubbling to ancestors, `event.target`, `preventDefault` flag returned), `console.log` (collected), `setTimeout(fn, ms)` (queued; `run_timers` runs due ones in order under the budgets), `alert` (collected). If script's host table cannot yet pass object handles or callbacks the way this needs, add that to `system/script` (additions; its `Agrees` theorems kept) and describe it.
4. **Page run**: `run_page(limits, html bytes) -> (Dom, log, outcome)`: build, run each inline `<script>` in document order (external `src` scripts are skipped and listed), then `DOMContentLoaded`/`load` listeners. Budgets cover the whole page; a script that throws or runs out does not stop later scripts except on budget exhaustion. Proved: total, bounded, the tree invariant holds after any script.
5. Tests: a Linux demo `system/dom/demo` (html on stdin → serialized html after scripts, and the log); a corpus of pages whose result equals what local `node` computes for the same script against a tiny reference DOM written for the test in JavaScript (`gen/`), plus hand cases. No browser engine is on this machine: say so.

## styled3: inline controls, origins, external sheets (crates `system/doc`, `system/html`, `system/browse`, `system/nav`, `system/css` additions, branch `styled3`) — wave 27

What waves 23 and 25 left of the `styled` brief, in this order:

1. **Backgrounds fill**: a span's background covers the spaces between its words, and a block's background covers the block's whole lines (indent to the right edge of the text column). `layout.uncoloured` kept.
2. **User-agent origin**: the built-in sheet loses to any page rule regardless of specificity; `color: black` set by a page shows as black (today it is confused with the initial value). css gets an origin-aware entry as an addition; `run-chain` restated accordingly.
3. **Inline controls**: form controls and their labels sit in the line of text they are in unless `display:block`; a control never splits across lines; typing, toggling, cycling, reset and submit work as now; `fields`/`ShownSub`/`reset-fresh`/`ValuesKept` kept (restated only as the block model forces, listed).
4. **External sheets** (`<link rel=stylesheet href>`): fetched by nav like images (same jar, a sheet over http on an https page refused, bounded count and size), page shown first without and relaid when they arrive, with the theorem that the sheets used are the responses to those targets, in document order with the `<style>` blocks.
5. tests: tests/web.py's styled page gains an inline form and a linked sheet; tests/forms.py's dumps change only where controls are now inline (say which); everything pixel-checked through the models.

## tlsrecv: what the TLS client hands up is what the server sent (crate `system/tls`, `system/trust` only if a clause must be lifted, branch `tlsrecv`) — wave 28

Waves 18–19 proved the send direction (the wire is the records of the spec's acts under the derived keys) and that Established means authenticated. The receive direction is untraced. Close it:

1. A ghost **read trace**: the sequence of records opened under the read keys (key epoch, sequence number, inner content type, plaintext), with the invariant that record i of an epoch was opened with `record_nonce iv i` under that epoch's `KeysOk` read keys, in order, none skipped or repeated (the sequence number is exactly the count of records opened in the epoch).
2. **Handshake stream**: the bytes appended to the handshake buffer are exactly the concatenation, in order, of the handshake-type plaintexts of the read trace (plus the plaintext ServerHello record), and the transcript's server messages are that stream cut at message boundaries. Joined with `EstablishedOk`: the Finished that was checked is the one that arrived in that stream.
3. **Application data**: the bytes handed to the caller (`Data` events / `recv`) are exactly the concatenation, in order, of the application-data plaintexts of the read trace after the handshake, each record opened under `traffic_keys (server_ap_secret shared transcript)`; nothing is delivered from a record that failed to open (fatal, proved), nothing before Established, and after a close_notify or fatal alert nothing more. State the theorem on `step`/`recv` so fetch could use it; lift it through trust's `Connection` if cheap (additions only).
4. README: "What a padlock means here" updated with the receive direction and what it assumes (AEAD integrity is an assumption about the primitive, not proved: say precisely what "opened under key K" does and does not imply). KeyUpdate, if implemented, covered or listed.
No behaviour change. Mutation checks for each theorem (e.g. deliver before the tag check, skip a sequence number, deliver handshake bytes as data).

## pagescript: pages that run their scripts (crates `system/html`, `system/dom`, `system/nav`, `system/browse`, `system/desktop`, branch `pagescript`) — wave 29

`system/dom` runs a page's scripts against a tree and serializes the result; the browser does not use it. Wire it in.

1. **html keeps script text**: the tokenizer keeps a `<script>` element's content as a token (as wave 23 did for `<style>`), never shown; every `to_document` clause keeps its wording. dom's `scripts_of` then reads html's tokens, and dom keeps script text in the tree so `serialize` round-trips it.
2. **Load**: when nav shows an HTML page that has inline scripts, it builds the `Dom`, runs `dom::run_page` under fixed budgets (steps, heap, nodes; stated in the README) and shows `html::page_x(serialize(dom))` in place of the source. Theorems: a page with no script is shown exactly as before (the dom path is not taken: proved); for a scripted page, what is shown is `page_x` of the serialization of the tree `run_page` returned (proved), the tree is well-formed (dom's `DomOk`), and the run stayed in budget. Links, images, sheets and forms of the *resulting* document are what nav uses, with their existing theorems restated over the shown bytes. The padlock statements are unchanged: scripts make no requests in this wave (no fetch/XHR; say so).
3. **Events**: following a link or pressing a button/submit first dispatches `click` (and `submit` for a form) to the element; `preventDefault` cancels the navigation or submission; typing in a field updates the element's `value` and dispatches `input`/`change`; after any dispatch or timer run that changed the tree the page is re-rendered in place (scroll position and field values kept, as `restyle` does). The element a shown link/control corresponds to is identified by a stated rule (e.g. its index among links/controls in document order), proved to agree between html's document and dom's tree, or tested with the gap stated.
4. **Timers**: `setTimeout` callbacks run from the session's idle step using the RTC, bounded per tick; `setInterval` if cheap.
5. **The engine survives the page**: one engine+dom per shown page, dropped on navigation; history `b` reloads from the kept source and reruns scripts (say so). `console.log` goes to the serial log as `web: console: …`; `alert` shows as a status line.
6. **External scripts** (`<script src>`): fetched like sheets (wave 27: same jar, same mixed-content rule, bounded count and size) and run in document order with the inline ones, only if 1–5 are done.
7. tests: tests/web.py gets a scripted page (script builds part of the page, a button with a click handler changes text, a prevented link, a timer), pixel-checked; the Python model gets the expected final HTML from `system/dom/gen/refdom.js` under local `node`. Desktop: one scripted page in a browser window.

## scriptobj: the object side of the language (crate `system/script`, branch `scriptobj`) — wave 30

The engine has no `this`, no prototypes and methods only in call position, which rules out most real page scripts. Add, each with its spec in `specs/Eval.antt`/`Ops.antt` and the `Agrees` theorems kept for all stages:

1. **`this` and method values**: `obj.f(...)` binds `this`; a function read as a value and called plainly has `this` undefined (strict); arrows capture `this` lexically; `f.call`, `f.apply`, `f.bind`.
2. **Prototypes**: every object has a prototype slot; property lookup walks the chain (bounded by a stated depth; cycles impossible by construction, proved); `Object.create`, `Object.getPrototypeOf`, `Object.setPrototypeOf` (refusing cycles), `hasOwnProperty`, `in` over the chain; `new F(...)` for script functions with `F.prototype`; `instanceof`; `class` with constructor, methods, `static`, `extends`/`super` if reachable. String/array methods become ordinary properties of built-in prototypes so they work as values (`[].map.call`, passing `s.trim`), with the wave-22/24 built-in specs kept.
3. **Syntax people use**: `switch`, `for…in`, object/array destructuring in declarations and parameters, default and rest parameters, spread in calls and literals, shorthand and computed properties, optional chaining `?.`, `??`, `**` only if exact through float (else leave out), getters/setters in literals if cheap, labelled `break`/`continue`.
4. **Library**: `JSON.parse`, `Array.from`, `Array.prototype.{find, findIndex, some, every, reduce, sort (stable, comparator), reverse, splice, shift, unshift, fill, flat}`, `String.prototype.{startsWith, endsWith, repeat, padStart, padEnd, replace/replaceAll with string patterns, lastIndexOf}`, `Object.{entries, values, assign, freeze}`, `Number.prototype.toString(radix)`, `Date.now()` through the host; specs for the callback-taking ones written against the evaluator spec (they call back into script), plus `split`/`map`/`filter`/`forEach`/`JSON.stringify`/`Object.keys` left from wave 24.
5. Corpus: each feature gets `node`-checked programs. README departures list updated. No regular expressions in this wave (list as missing).
The embedding API (`Host`, `Reply`, `Engine`, host objects `VHost`) stays source-compatible: `system/dom` and another agent's browser wiring depend on it.

## inline: form controls in the line of text (crates `system/doc`, `system/html`, `system/browse`, `system/nav`, branch `inline`) — wave 31

The one thing, attempted and left by waves 25–27: a control and the text around it share a line. Nothing else is in scope; do not stop before it is drawn and pixel-checked. Start from the design wave 27 wrote down (doc and html READMEs: flag byte `+` on the field key, a join command `\{+}`, U+00A0 blanks inside a control so it never splits, layout by runs `layout_run`/`extend`) and its stated obstacle (`Blocks`/`Placement` restated per run, `layout-gaps`, the uncoloured proof); change the design if a simpler one carries the same theorems, and say so.

1. **Layout**: a control (text, password, checkbox, radio, select, textarea, button, submit, reset) inside a paragraph, label or other inline context is placed in that line's flow; it wraps to the next line as one unit; `display:block` on it, or a control that is a direct child of a form/block, keeps today's own-line behaviour. `<label>` text sits beside its control. Pages scripts produce go through the same path (nav shows `serialize_full` output).
2. **Behaviour unchanged**: focus order (`n`/`p`), typing, toggling, cycling, reset, submit, hidden inputs, events from page scripts (`click`, `input`, `change`, `submit`) work as now.
3. **Theorems**: `fields`, `ShownSub`, `ChooseOk`, `CycOk`, `RstOk`, `reset-fresh`, `hidden-sent`, `ValuesKept`, `layout.placed`, `layout.uncoloured`, `page_forms` `shown`, nav's `scripts_begin`/`rerender` clauses kept; restate only what the new model forces and list each restatement with old and new wording. New: a control's cells are contiguous on one line (stated and proved), and a page without inline controls lays out exactly as before (proved, not only tested).
4. **Tests**: tests/forms.py and tests/web.py gain pages with a sentence containing two controls, a label+checkbox row, and a control too wide for the rest of the line; say which existing dumps change and why; all pixel-checked through the models; tests/desktop.py still passes.

## regex: regular expressions (new crate `system/regex`, branch `regex`) — wave 32

A standalone library; `system/script` binds it in a later wave, so nothing outside `system/regex` changes.

1. **Syntax** (the JavaScript one, `u`-less): literals and escapes, `.`, classes with ranges and negation, `\d \w \s \b \B` and their complements, `^ $`, groups (capturing, non-capturing, named), alternation, greedy and lazy quantifiers `* + ? {n} {n,} {n,m}`, backreferences, lookahead (positive and negative); flags `g i m s y`. Lookbehind and Unicode property escapes may be left out (listed). Input is bytes; matching is over UTF-16 code units as script strings will need (say how the UTF-8 strings of `system/script` are to be mapped), or over bytes with the difference listed — choose and justify.
2. **Spec**: `specs/Match.antt` gives the backtracking semantics as a relation or function over the parsed pattern (ECMAScript's continuation-passing matcher is the reference); the parser has its own spec with the printer round trip proved if reachable.
3. **Engine**: total, with a step budget (returns `OutOfSteps` rather than running long on `(a*)*b`); proved: a reported match (span and every capture) is the spec's first match in priority order; `None` means the spec has no match from any start; budget exhaustion is the only other outcome. A memoising or Pike-style path for backreference-free patterns is welcome if proved equal to the spec.
4. **API**: `compile(pattern, flags) -> Result<Regex, Error>`, `exec(&Regex, input, start, steps) -> Outcome { Match { start, end, groups }, NoMatch, OutOfSteps }`, `group_names`, plus `replace_template` expansion (`$1`, `$<name>`, `$&`, `` $` ``, `$'`, `$$`).
5. **Tests**: a corpus checked against local `/usr/bin/node` (generator committed, like script's `gen/corpus.py --node`), a Python or node model, mutation checks, a demo binary, README with what is proved, tested and missing.

## profile: what a browser remembers, as bytes (new crate `system/profile`, branch `profile`) — wave 33

Cookies, history and bookmarks are memory-only today. This wave is the standalone half: the data model and its on-disk encoding. Nothing outside `system/profile` changes; a later wave has nav load and save it.

1. **Model**: `Profile { cookies, history, bookmarks }`. Cookies carry what nav's jar holds (read `system/nav` for the jar's fields: name, value, host/domain, path, secure, host-only, expiry if any — mirror them as plain data without depending on nav if that keeps the crate standalone, and say how the two convert). History: visits `(url, title, time)` newest first, bounded (drop oldest), with `record_visit` and prefix search for address completion. Bookmarks: ordered `(url, title)` with add/remove/move, no duplicates by url.
2. **Encoding**: a versioned, length-prefixed binary format with a checksum (use an existing hash crate); `encode: Profile -> bytes`, `decode: bytes -> Result<Profile, Error>`.
3. **Proved**: `decode (encode p) ≡ Ok p` for every well-formed profile; `decode` is total and never panics on any bytes; a successful decode yields a well-formed profile (bounds, no duplicate bookmarks, history order); every operation keeps well-formedness and equals its functional spec; `encode` output length is bounded by a stated function of the profile. Corruption: any single-byte change to an encoding is rejected or decodes to the same profile only if stated — prove what the checksum actually gives and no more.
4. **Atomic save plan**: a pure function describing the write sequence for crash safety (write new file, then switch) against the file operations the system offers (read how `/disk` and the file system crate work); state, don't yet wire.
5. Tests, a Python model, mutation checks, demo binary that round-trips a sample profile, README (proved / tested / missing).

## scriptlib: the rest of the language and its library, with regular expressions (crate `system/script`, depends on `system/regex`, branch `scriptlib`) — wave 34

What wave 30 left, plus binding wave 32's `system/regex`. Each item with its spec and the `Agrees` theorems kept; restatements listed. `Host`, `Reply`, `Engine`, `VHost` stay source-compatible (`system/dom`, `system/nav` depend on them; they must still build and their tests pass).

1. **Syntax**: `for…in`, `for…of` over arrays and strings if absent, object/array destructuring in declarations, parameters and assignment, labelled `break`/`continue`, optional calls `f?.()`, getters/setters in literals and classes, `**` only if exact through `float` (else left out and listed), template literals and `typeof`/`delete`/comma if absent (check first).
2. **Library**: `JSON.parse`, `Array.from`, `Array.isArray`, `Array.prototype.{sort (stable, comparator), reverse, splice, shift, unshift, fill, flat, includes, concat, slice, join, indexOf}` where absent, `String.prototype.{repeat, padStart, padEnd, replace/replaceAll with string patterns, lastIndexOf}`, `Object.{entries, values, assign, freeze}`, `Number.prototype.toString(radix)`, `Math` gaps, `Date.now()` through the host; specs for `split`, `JSON.stringify`, `Object.keys` left from wave 24.
3. **Regular expressions**: literals `/…/flags` (lexer: the division/regex ambiguity resolved by the standard previous-token rule, stated), `new RegExp(s, flags)`, `test`, `exec` (result array with `index`, `groups`), `lastIndex` with `g`/`y`, `String.prototype.{match, matchAll, replace, replaceAll, search, split}` taking a regex, replacement templates via `regex::replace_template` and function replacers. Strings are UTF-8 bytes here and regex works on UTF-16 units: use the mapping the regex README gives and state what indices scripts see. The regex step budget is charged to the engine's step budget (`OutOfSteps` becomes the engine's budget error); the spec says a regex operation's result is `regex`'s `exec_spec` on the converted input — proved, using regex's `ensures` clauses (another crate's `proofs/` are not usable).
4. Corpus: `node`-checked programs for every item (`gen/corpus.py --node`); dom's script corpus still passes; README's departures list updated; mutation checks.

## dom2: the DOM API pages actually call (crate `system/dom`, branch `dom2`) — wave 35

Only `system/dom` changes (nav picks the additions up without edits; anything nav must call differently is listed for a later wave, not done here). Check what exists first; add what is missing, each operation ≡ its spec in `specs/Ops.antt` with `DomOk` kept:

1. **`innerHTML`/`outerHTML`/`insertAdjacentHTML`**: get is serialization of the subtree (the spec `ser_full` restricted to it); set parses a fragment with the same tree builder the page uses, in the context of the element, and replaces the children. Proved: set-then-get on a tree the builder made returns the serialization of what the fragment parses to; the rest of the tree is unchanged. `textContent` set/get, `innerText` as `textContent`.
2. **Selectors**: `querySelector`, `querySelectorAll`, `matches`, `closest` through `system/css`'s selector parser and `matches` (dependency on `//css`; not modified), so a page's script and its sheet agree on what a selector means — stated: the result is the document-order list of nodes for which `css.matches` holds. `getElementsByTagName`/`ClassName`, `getElementById` kept.
3. **Tree and attributes**: `createElement`, `createTextNode`, `createDocumentFragment`, `appendChild`, `insertBefore`, `removeChild`, `replaceChild`, `remove`, `cloneNode(deep)`, `append`/`prepend`/`before`/`after`, `children`, `childNodes`, `firstChild`/`lastChild`/`nextSibling`/`previousSibling` and the `Element` variants, `parentNode`, `contains`; `getAttribute`/`setAttribute`/`removeAttribute`/`hasAttribute`, `id`, `className`, `classList` (add/remove/toggle/contains), `dataset`, `style.X = …` writing the `style` attribute (so html's style pass sees it), `value`/`checked`/`disabled`/`href`/`src` reflected.
4. **Events and timers**: `setInterval`/`clearInterval`/`clearTimeout` (bounded as timers are now), `removeEventListener`, `once`/capture options, `DOMContentLoaded` and `load` dispatched after the scripts ran, `event.target`/`currentTarget`/`type`, `stopImmediatePropagation`.
5. Tests against `gen/refdom.js` under local `node` extended to every item; corpus pages; mutation checks; README (proved / tested / missing).

## persist: the browser remembers (crates `system/nav`, `system/browse`, `system/desktop`, `system/profile` additions only if a clause is missing, branch `persist`) — wave 36

Wire wave 33's `system/profile` into the browser, following the wiring notes in its README.

1. **Load and save**: on start the browser reads the profile file from the disk store (missing or undecodable → empty profile, logged, never a crash; a corrupt file is left in place, not overwritten until the next successful save); cookies go into the session jar, dropping expired ones by the RTC. Save runs the `save_plan` sequence after a change, coalesced (at most one save per N seconds and on quit). Session cookies (no expiry) are not saved. Two browser windows on the desktop share one profile; say who owns the file and how the other sees updates (the existing shared-jar mechanism is the model).
2. **History**: every page shown is recorded with its title and RTC time; a history page (`about:history`) lists visits as links; the address prompt (`g`) completes from history by prefix, with a key to accept.
3. **Bookmarks**: a key adds/removes the current page; `about:bookmarks` lists them as links; reorder is optional.
4. **Theorems**: what is saved is `profile.encode` of a profile whose cookies are exactly the jar's persistent cookies, whose history is the old history with the visits of this session recorded in order, and whose bookmarks are the old ones edited by the commands given; what is loaded is `profile.decode` of the file read; loading then saving with no activity writes nothing or the same bytes; the padlock statements, `JarShared`, and nav's existing clauses keep their wording (restatements listed). The `about:` pages are documents built by a specified function of the profile (links ≡ the urls, in order).
5. **Tests**: a rig that sets a persistent cookie, visits pages, bookmarks one, quits, boots again on the same disk image and checks the cookie is sent, the history and bookmarks pages (pixel-checked through the models), and completion; a rig that corrupts the file between boots and checks the browser starts empty and logs it; tests/desktop.py still passes.

## css2: more of CSS reaches the screen (crates `system/css`, `system/html`, `system/doc` only if a command is missing, branch `css2`) — wave 37

Check what exists first; add what is missing. css additions keep `parse`/`matches`/`specificity`/`computed*` ≡ their specs (extended, restatements listed) and the `wins-*` theorems; html's style pass keeps `run-chain` and every `to_document` clause.

1. **Selectors**: attribute selectors (`[a]`, `=`, `~=`, `^=`, `$=`, `*=`), `:not()`, `:first-child`, `:last-child`, `:nth-child(an+b)`, `:only-child`, `:root`, `:checked`/`:disabled` from attributes, sibling combinators `+` `~`, selector lists; `:hover`/`:focus`/`:visited` parse and never match (listed). `system/dom` calls `css::matches`: its signature and clauses stay source-compatible (dom must build untouched; if `El` needs sibling information dom cannot yet give, add it as an optional extension and say what dom should pass later).
2. **Values**: `#rgb`/`#rgba`/`#rrggbbaa`, `rgb()/rgba()/hsl()/hsla()` (alpha composited over the page background, exact integer arithmetic stated in the spec), the full named-colour table, `currentColor`, `inherit`/`initial`/`unset`, `!important` in the cascade order (proved in `wins-*` terms), custom properties `--x` with `var(--x, fallback)` (bounded substitution depth, cycles → invalid, proved total).
3. **At-rules**: `@media` with `screen`/`print`/`all`, `min-width`/`max-width` in px/em against the browser's text column (a parameter of `computed*`; the cell grid's width in CSS px stated), `prefers-color-scheme: dark` true; `@import` parsed and returned as a list for nav to fetch later (not fetched here); unknown at-rules skipped with correct brace matching (proved: parsing is total and a skipped rule changes no other rule's result).
4. **Properties that the cell grid can show**, through html's style pass to doc commands: `text-transform`, `white-space: pre/nowrap/pre-wrap`, `text-decoration` variants, `font-weight`/`font-style` to the bold/italic marks, `margin-top/bottom` to blank lines (rounded, stated), `margin-left`/`padding-left` to indent, `list-style-type` (disc/decimal/none), `visibility: hidden` (cells blank, space kept), `display: inline/block/none/list-item` on any element, `content` on `::before`/`::after` with string values.
5. Tests: css model extended and cross-checked; a tests/web.py page per group, pixel-checked through the models; existing dumps unchanged unless stated; mutation checks; READMEs.

## netscript: scripts from the network, and scripts that use it (crates `system/nav`, `system/dom`, `system/browse`/`system/desktop` only for wiring, branch `netscript`) — wave 38

1. **External scripts** (wave 29's step 6): `<script src>` is fetched by nav through the slot sheets and images use (same jar; a script over http on an https page is refused and logged; bounded count and size; `type` other than JavaScript/module-less classic skipped; `defer`/`async` treated as in-order after parsing, stated). Scripts run in document order, inline and external interleaved as written: the page waits for each external script before running later ones. Theorem in the style of `SheetTaken`: the program run for the n-th script element is the response body for its resolved `src` (or the inline text), in document order — for http and https steps alike (say what blocks https if it is still blocked, and unblock `SheetTaken` for https too if the same lemma does it).
2. **`fetch` and `XMLHttpRequest`** for page scripts: same-origin requests only (cross-origin refused with a `TypeError`, logged; no CORS in this wave), GET and POST with a body and headers from an allow-list, cookies from the jar, response `status`/`ok`/`headers.get`/`text()`/`json()`; `fetch` returns a promise — so the engine needs **promises and `async`/`await`**: check `system/script` for them; if absent, implement the minimum in `system/dom`'s host as a job queue driven by nav's tick (`then`/`catch`/`finally`, `Promise.resolve/reject/all`) and list `async`/`await` as needing a script wave (do not edit `system/script`: another agent is in it). XHR: async `open/send/onload/onerror/readyState/responseText/status`.
3. **Padlock**: a request a script makes never changes the page's `Secure` mark except to remove it when a refused or mixed request is attempted (state and prove what the existing mark's clauses give); requests go through the same verified fetch path as navigation (no second HTTP client).
4. **`location` and `history`**: `location.href` get/set (set navigates), `location.reload()`, `history.back()`, `document.title` set (window title and history title follow), `document.cookie` get/set through the jar with the jar's rules (`HttpOnly` invisible — check the jar records it; if not, list).
5. **Tests**: tests/web.py pages: external + inline order, a refused mixed script, `fetch` of a same-origin JSON file rendered into the page, a refused cross-origin fetch, XHR, `location.href =`; pixel-checked; server request log checked in order. tests/desktop.py still passes.

## scriptasync: promises, async functions and what the library still lacks (crates `system/script`, `system/float`, `system/regex` only for one added clause, branch `scriptasync`) — wave 39

`Host`, `Reply`, `Engine`, `VHost` stay source-compatible; `system/dom` and `system/nav` are being changed by another agent and must build untouched.

1. **Promises in the engine**: `Promise` (constructor with resolve/reject, `then`/`catch`/`finally`, `resolve`/`reject`/`all`/`allSettled`/`race`/`any`), thenable adoption, a microtask queue owned by the engine and drained after each `run_main`/`call`/`run_more` entry returns (bounded by the step budget; the order specified: FIFO, per ECMAScript's job queue) and `queueMicrotask`. Spec in `specs/Eval.antt` terms: the queue is part of the state, draining is a specified function, `Agrees` covers it. An embedding entry `settle(promise_value, Reply)` so a host (dom's `fetch`, timers) can resolve a promise it handed out, and `Engine::pending_jobs`.
2. **`async`/`await`, generators, iterators**: `async function`/arrow/method and `await` (as a specified state-machine or continuation transform — say which, and prove the evaluator against the transformed tree as other desugarings are, or directly); `function*`/`yield` and the iterator protocol (`Symbol.iterator` as a well-known key, `for…of` over any iterable, spread of iterables, `Map`/`Set` with insertion order, `WeakMap` as `Map` over objects) if reachable after async; list what is not.
3. **Numbers**: `float::pow`, `exp`, `log`, `log2`, `log10`, `sin`, `cos`, `tan`, `atan`, `atan2`, `hypot`, `cbrt` in `system/float`: correctly rounded where provable (say which), otherwise within a stated ulp bound proved or tested against local `node` on a corpus (say which); then `**`, `**=`, `>>>=`, `Math.*` bound in script. `toFixed`/`toPrecision`/`toExponential` and StringToNumber specs if reachable.
4. **Regex steps clause**: add to `regex::exec` an `ensures` giving the steps used (so script can call `exec`), nothing else in regex.
5. **Leftover specs**: `split`, `JSON.stringify`, `JSON.parse`, `Object.keys` on arrays/strings, `sort` (stable; result is a permutation, ordered when the comparator is a consistent order — stated precisely), `splice`, `map`/`filter`/`forEach`.
6. Corpus under local `node` for every item (promise ordering programs especially), mutation checks, README departures.

## http2: the HTTP client grows up (crate `system/fetch`, wiring in `system/nav` and `system/dom` only where listed, branch `http2`) — wave 40

HTTP/1.1 only (no h2/h3). Check what `system/fetch` does today first; every existing `ensures` clause, the trust lift (`SecureDone` and the padlock statements) and nav's use keep their wording unless a restatement is forced and listed.

1. **Requests**: caller-supplied headers from an allow-list (forbidden names — `Host`, `Cookie`, `Content-Length`, `Connection`, … — refused, stated as a spec function; proved: the bytes sent are `render(method, target, headers, body)` and no forbidden header comes from the caller), methods GET/HEAD/POST/PUT/DELETE/PATCH, bodies with a caller content type. Then wire: dom's `fetch`/XHR pass their headers and content type through nav (wave 38 accepted and dropped them).
2. **Responses**: `Transfer-Encoding: chunked` if absent, `Content-Encoding: gzip`/`deflate` through `system/flate` (decoded size bounded; proved: the body handed up is `inflate` of the bytes received, or an error), `Content-Length` mismatches and truncated bodies are errors, never short bodies (stated and proved against the parser spec), header size/count limits, 1xx skipped, 204/304 bodiless.
3. **Redirects**: 301/302/303/307/308 with the method rules, a hop bound, loop detection, `https → http` downgrade refused (padlock theorem keeps its wording), cookies re-evaluated per hop — check what nav already does and move nothing without need.
4. **Cache**: an in-memory cache keyed by URL for GET: `Cache-Control` (`max-age`, `no-store`, `no-cache`, `private` ok), `Expires`, `ETag`/`Last-Modified` revalidation with `If-None-Match`/`If-Modified-Since` and 304 handling, `Vary` minimal (`Accept-Encoding` only; other `Vary` → don't cache), bounded size with eviction. Spec: a function from (cache, request, clock) to hit/revalidate/miss; proved: a hit returns bytes a server response to that URL carried within its freshness lifetime by the RTC; a `Secure` page is only served from entries fetched over an authenticated connection. Back/forward use it.
5. **Connections**: keep-alive reuse of one connection per origin when the response framing allowed it (proved safe: a reused connection is the same authenticated `Connection`), else close; idle bound.
6. **Tests**: rig server pages for each item (chunked, gzip, truncated, redirect chain and loop, downgrade, cache hit/revalidate/no-store, header echo for fetch), request log checked byte for byte; tests/web.py still passes pixel-for-pixel.

## domasync: dom hands out engine promises (crates `system/dom`, `system/nav` only if forced, branch `domasync`) — wave 41

Master after merging waves 38 and 39 has two failing tests (`dom::tests::page_network`, `nav::tests::scripts_on_the_network`): dom's wave-38 prelude defines its own `Promise` job queue and `JSON.parse`, and the engine now has both. Do the hand-over wave 39's script README describes:

1. dom's prelude loses its `Promise`, job queue and `JSON.parse`; `fetch` is bound with `Engine::bind_async` and settled with `Engine::settle` when nav delivers the response; XHR callbacks and timers stay host-driven through `call`; after each host entry the engine's queue is drained (`run_jobs`), and budget cuts with `pending_jobs() > 0` are resumed on the next tick with the tick's added steps (state what happens to the job cut mid-run).
2. `async`/`await` page scripts work with `fetch` (`const r = await fetch(u); const j = await r.json()`), promise ordering matches `node` for the corpus pages (`gen/refdom.js`), unhandled rejections are logged to the console line (`web: console: Uncaught (in promise) …`) if the engine exposes them, else listed.
3. Every existing clause of dom and nav keeps its wording (`spent`, budgets, `script_net` padlock/refused, `run_one ran`, …); list any forced restatement. Both failing tests pass again without weakening what they check; tests/web.py's `net`, `netx`, `go` pages still match pixel for pixel, plus one new page using `async`/`await` with `fetch`, `Map`, a regex and a class, pixel-checked.

## csskin: what wave 37 left between css and html (crates `system/css`, `system/html`, branch `csskin`) — wave 42

1. **Sibling information**: html's style pass passes `css::Kin` (preceding element siblings nearest first, the parent's element child count) to `computed_k`/`content_k`, so `+`, `~`, `:last-child`, `:only-child`, `:nth-last-child` match in pages; `run-chain` restated over `computed_k` with the kin the spec computes from the token stream (stated as a spec function of the tokens; proved equal to what the pass passes). `system/dom` is not edited: say exactly what call dom should switch to (a later wave does it).
2. **Custom properties per element**: `--x` declared on any element inherits down the tree and `var()` resolves against the element's own environment (wave 37 has them global from `:root` only); in `style` attributes too; `var()` inside `content`. Bounded depth, cycles → invalid at computed-value time, total. If `Style` being fixed-size blocks it, carry the environment beside `Style` and say so.
3. **Text column width**: html takes the column width as a parameter and uses `css::parse_w(bytes, 8 * columns)`; the existing entry points keep their behaviour at 126 columns (proved equal). List what browse/desktop should pass (a later wave wires it).
4. **`@import` in html's sheet assembly**: `to_document_x` accepts imported sheet texts in the cascade position CSS gives them (before the importing sheet's own rules), with the list of addresses html wants (`page_sheet_links` extended or a sibling function) so nav can fetch them later; nav not edited.
5. `text-decoration: overline` if a doc command is added (additive in `system/doc`, allowed for this only); otherwise listed.
6. Tests: css and html models extended; tests/web.py's css37 pages gain sibling-selector and inherited-variable cases, pixel-checked; mutation checks; READMEs.

## scriptfix: what the browser found wrong with the engine (crate `system/script`, `system/regex` for item 5, branch `scriptfix`) — wave 43

Embedding API additions only; existing `Host`/`Reply`/`Engine` uses in `system/dom`/`system/nav` must build untouched.

1. **Redeclaration across scripts**: a later `run_more` script's top-level `function f`/`var f` replaces/keeps an existing global as ECMAScript's GlobalDeclarationInstantiation says (`<script>function f(){return 1}</script><script>function f(){return 2}</script>` → 2; `let`/`const`/`class` redeclaration → SyntaxError; the engine's own prelude names stay replaceable by pages as in browsers). Spec'd in `specs/Eval.antt`, `Agrees` kept, corpus with multi-script programs (the `node` reference runs them as successive `vm.runInContext` scripts).
2. **Unhandled rejections**: `Engine::take_unhandled() -> Vec<(value text)>` after a drain (a rejection with no handler when the queue empties; handled-later ones removed), specified as a function of the queue/promise state.
3. **`settle` with any value**: a `Reply` (or sibling entry `reject(p, value)`) that rejects with a given script value, not only a message.
4. **Drain after an uncaught exception** in an entry (`call`/`run_more`), as browsers do, and a job that throws is reported as a job (distinct outcome), not as the script; a job cut by the step budget is put back at the head of the queue (or its promise settled with a stated error) instead of being lost — say which and prove the queue function.
5. **regex**: `exec_steps` (or `exec` returning the steps used) with an `ensures` relating it to `run_machine`'s `used`, additive; script switches to it only if that simplifies `rx_exec`.
6. **Leftovers by use in pages**: `Symbol()` and symbol-keyed properties, class computed method names and `*[Symbol.iterator]()`, async generators and `for await`, `await` inside `switch`, per-iteration `let` bindings in loops inside async bodies, string spread/iteration by code point, `Object.defineProperty`/`getOwnPropertyDescriptor` (enumerable/writable honoured; non-enumerable class methods), `Object.freeze` real, `Date` (constructor from the host clock, `getTime`, `toISOString`, getters in UTC, `Date.parse` of ISO strings), `structuredClone`, `Array.prototype.{includes with NaN, findLast, toSorted}`, `String.prototype.{normalize listed missing, at}`, `Number` formatting specs (`toFixed`, `toPrecision`) — do them in this order and list what is left.
7. Corpus under local `node` for every item, mutation checks, README departures updated.

## boxes: pixel layout, the start of a real rendering engine (new crate `system/boxes`, branch `boxes`) — wave 44

The browser draws on a grid of character cells. This wave builds, standalone, the layout core a graphical browser needs; a later wave feeds it from html/css and draws it. Nothing outside `system/boxes` changes (it may depend on `//css`, `//gfx`, `//image*` read-only).

1. **Input**: a box tree — elements with computed style (`display` block/inline/inline-block/none/list-item, `width`/`height`/`min-`/`max-` in px/%/auto, margin/padding/border widths per side, `box-sizing`, `text-align`, `line-height`, `font-size`, `font-weight`, `white-space`, `color`/`background-color`/border colours, `vertical-align` baseline only), text runs, replaced boxes with intrinsic size (images). Define it as plain data; say how css's `Style` maps to it and what css lacks.
2. **Fonts**: a proportional bitmap font is needed. Use what `system/gfx` has; if it is one fixed cell font, define a `Font` interface (advance width per glyph, ascent, descent, line gap at a size) with scaled sizes of the existing font as the first implementation (integer scaling, bold by smear) and say what a real font wave must supply. Text measurement is a spec function of the font.
3. **Layout** (CSS 2.1 normal flow, exact integer arithmetic in 1/64 px or whole px — choose and state): block formatting (vertical stacking, margin collapsing between siblings and parent/first-child at least in the simple cases — state exactly which), containing-block width resolution (the `auto` rules of CSS 2.1 §10.3.3), inline formatting (line boxes, word wrap at spaces, `white-space` modes, `text-align`, baseline alignment, inline-block and images in lines), percentage and min/max resolution, list markers. No floats, positioning, tables, flex or grid in this wave (listed).
4. **Output**: a fragment tree / display list: for each box its border-box rectangle in page pixels, backgrounds, borders, text runs with glyph positions, images. Plus `hit(x, y) -> node` and the page height.
5. **Spec and theorems**: `specs/Layout.antt` as a functional spec (layout as a function of tree and viewport width); code ≡ spec; and geometric theorems proved over the spec: every child's margin box lies within its parent's content box horizontally unless it overflows by a stated cause (unbreakable word, explicit width); block siblings do not overlap vertically; line boxes in a block do not overlap and are in order; every glyph of a text run lies in its line box; the display list covers every non-`display:none` text byte exactly once, in document order; layout is total; `hit` returns the deepest box containing the point.
6. **Painter and demo**: `paint(display_list, scroll_y, &mut gfx surface)` with clipping to the viewport, proved in bounds; a demo binary rendering a sample tree to a .ppm; a Python model of the same arithmetic cross-checked pixel for pixel on a corpus of trees; mutation checks; README (proved / tested / missing, and the plan for wiring html+css into it).

## font: real type (new crate `system/font`, branch `font`) — wave 45

Standalone; nothing outside `system/font` changes. `system/boxes` defines the `Font` interface it wants (advance per glyph, ascent, descent, line gap at a size): implement a type that a later wave plugs into it (do not edit boxes; say what adapter it needs).

1. **Parser**: TrueType (`glyf` outlines) files: table directory with checksums and bounds, `head`, `maxp`, `hhea`, `hmtx`, `cmap` (formats 4 and 12), `loca`, `glyf` (simple and composite glyphs, with a component depth bound), `kern` format 0 and/or `GPOS` pair kerning only if cheap, `OS/2`/`name` for metrics and family. Total on arbitrary bytes: any malformed file is an error or yields in-bounds glyph data, never a panic (proved). A parser spec with what "well-formed" means; no hinting bytecode, no CFF, no variable fonts (listed).
2. **Outlines**: glyph → contours of lines and quadratic Béziers in font units, scaled to a pixel size with exact fixed-point arithmetic (26.6 or 16.16 — state it); curve flattening with a stated error bound (proved or tested — say which).
3. **Rasteriser**: anti-aliased coverage (signed-area accumulation or supersampled scanlines — choose) to an 8-bit alpha bitmap; spec: coverage of a pixel is a stated function of the flattened polygon (non-zero winding); proved: output bitmap dimensions equal the scaled bounding box, every write in bounds, coverage ∈ [0,255], and for the exact-area method the sum relation to the polygon's area if reachable (else tested against a Python model pixel for pixel). Synthetic bold (outline offset or smear) and oblique (shear) for when a face is missing.
4. **Text API**: `Face::parse(bytes)`, `glyph_id(codepoint)`, `advance(gid, px)`, `kerning(a, b, px)`, `metrics(px) -> {ascent, descent, line_gap}`, `raster(gid, px) -> Bitmap{left, top, w, h, alpha}`, a bounded glyph cache, and `measure(text_utf8, px)` as a spec function (UTF-8 decoded with replacement for invalid sequences, stated).
5. **Font data**: this machine has DejaVu (Bitstream Vera licence, embedding and redistribution allowed with the licence text) under `/usr/share/fonts/truetype/dejavu/`. Copy DejaVuSans, DejaVuSans-Bold, DejaVuSans-Oblique, DejaVuSerif, DejaVuSansMono (regular and bold) into `system/font/data/` with the licence file, and say how the image should carry them (embedded bytes vs files on the disk store) and the size cost. Nothing is downloaded.
6. **Tests**: a Python reference (written from the spec, not a library) cross-checked on every glyph of Basic Latin + Latin-1 at 12/16/24/48 px pixel for pixel or within a stated tolerance; if local `python3` has `freetype`/PIL with FreeType, an additional visual comparison with unhinted FreeType reporting max per-pixel difference (informative only); fuzzed malformed files (truncations, bit flips) through the parser; a demo binary writing a .ppm with paragraphs at several sizes and faces; mutation checks; README.

## cssbox: the box properties (crate `system/css` only, branch `cssbox`) — wave 46

`system/boxes` (wave 44) lays out from a computed style css cannot yet produce; its README has the mapping table and the list of what css lacks. Add to css, each parsed and computed ≡ spec with the cascade theorems kept (restatements listed), existing public functions and `Style` uses in html/dom source-compatible (they must build untouched — if `Style` being `Copy`/fixed-size forces a second record, e.g. `BoxStyle` from `computed_box`, do that):

1. **Lengths**: a `Len` type (px, em, rem, %, auto, and `pt`/`vw`/`vh` if cheap) with `calc()` only for `+`/`-` of two lengths if cheap; resolution of em/rem at computed-value time (font-size chain), percentages kept for layout.
2. **Properties**: `width`, `height`, `min-`/`max-width`/`height`, `margin` and `padding` (four sides, shorthands with 1–4 values, `auto` margins), `border` (width/style/colour per side, the `border`, `border-top…`, `border-width/style/color` shorthands; styles none/solid at least, others parsed and shown solid), `box-sizing`, `line-height` (number, length, %, normal), `font-size` in every unit and keyword (`small`…`xx-large`, `larger`/`smaller`), `font-family` as a generic class (serif/sans-serif/monospace from the list, first known wins), `font` shorthand, `text-indent`, `vertical-align` keywords, `overflow` (visible/hidden/auto/scroll), `display: inline-block/flex/grid/table*` recognised as values (layout comes later), `float`/`clear`, `position` + `top/right/bottom/left`, `z-index`, `opacity`, `border-radius` (parsed), `background` shorthand colour part, `list-style` shorthand, `cursor` ignored.
3. **UA sheet**: the default margins/paddings/font sizes of HTML elements (body 8px, p/ul/ol/h1–h6/blockquote/pre/hr/table as in the HTML spec's rendering section) as a second built-in sheet for box layout, separate from the cell browser's one so today's pages render unchanged.
4. **`to_boxes` mapping**: a function (in css, or a small new module) from the computed style to exactly the plain data `system/boxes` takes (depend on `//boxes` read-only), proved total; `visibility: hidden` represented as boxes' README suggests or listed.
5. Model (`model/css_model.py`) extended and cross-checked with generated tests; mutation checks; README.

## wirecss: the pages get what css can now do (crates `system/nav`, `system/dom`, `system/browse`, `system/desktop`, `system/doc` for overline only, branch `wirecss`) — wave 47

Wave 42's README lists what other crates should call; do it:

1. **nav fetches `@import`ed sheets** (`html::page_sheet_imports`, resolve per source, the linked-sheet rules: same slot, jar, mixed-content refusal, bounds; then `html::page_i`), with the `SheetTaken`-style theorem extended to imports; one level, as html supports.
2. **dom matches with kin**: `querySelector*`/`matches`/`closest` use `css::matches_k` with real sibling information, so `+`, `~`, `:last-child`, `:nth-last-child` agree between scripts and sheets (spec restated: result is the document-order list where `matches_k` with the node's kin holds).
3. **Column width**: browse and each desktop browser window pass their real column count (`html::page_c`), relaid on window resize, so `@media (max-width)` follows the window.
4. **Overline** in doc (`\{o}`/`\{O}`, additive; Colour lemmas restated as html's README describes) and html emits it.
5. **`:hover`/`:focus`** for the focused link/control: nav passes the focused element so `:focus` matches (restyle on focus change, bounded), `:hover` follows the desktop mouse if cheap, else listed.
6. Tests: tests/web.py pages for each item, pixel-checked; tests/desktop.py still passes, plus one resized-window check.

## boxtype: the layout engine gets real type and real pictures (crate `system/boxes`, depends on `system/font`, `system/gfx`, image crates read-only, branch `boxtype`) — wave 48

`system/boxes`' input data (`Style`, `Len`, `Item`) stays source-compatible (additive fields with defaults only): another agent is building css's `to_boxes` against it now.

1. **Fonts**: text is UTF-8, measured with `font::measure` (kerning included, each word whole) and painted by alpha-blending `Font::glyph` bitmaps in the text colour over what is beneath (blend arithmetic exact, stated); a font set (sans/serif/mono × regular/bold/oblique, real faces where present, synthetic otherwise) chosen by a `font_family` class + weight + style on the style; vertical metrics from `font::metrics`, `line-height` honoured; the old scaled console font stays available as a fallback `Font` implementation (and for tests without font files). The layout theorems (`placed`, `covered`, `deepest`, painter `inside`/`pixels`) are re-proved over the font interface as a parameter — stated for any font satisfying the interface's stated properties (non-negative advances, bitmap inside its stated box), with the real font proved to satisfy them from font's own clauses.
2. **Images**: `Image` items carry decoded pixels (or an id into a table the caller passes to `paint`); painted scaled to the laid-out size (nearest or box filter — state it), alpha honoured; `width`/`height` attributes and CSS sizes with aspect ratio preserved when one is auto.
3. **Inline boxes**: padding, borders and backgrounds on inline elements (split across lines as CSS 2.1 says), `inline-block` as an atomic inline with its own block formatting inside, `vertical-align` top/middle/bottom/baseline, `text-decoration` underline/line-through/overline drawn from font metrics, `text-indent`, `letter-spacing`/`word-spacing` if cheap.
4. **Block gaps left by wave 44**: parent/first-child and parent/last-child margin collapsing and collapse-through of empty blocks (CSS 2.1 §8.3.1, state exactly which cases), negative margins, `overflow: hidden` clipping in paint (the painter's clip stack proved in bounds), `height` with overflow, outside list markers, `<ol>` counters computed by boxes from the items, `visibility: hidden` (laid out, not painted), `opacity` if cheap, `border-radius` listed.
5. Python model extended and still pixel-identical on random pages; demo renders the sample page with DejaVu and an image; mutation checks; README.

## scriptprops: property attributes and the last language gaps (crate `system/script` only, branch `scriptprops`) — wave 49

Embedding API stays source-compatible (dom/nav build untouched; dom's 22 corpus pages and tests/web.py keep their output — say exactly which changes if any).

1. **Property attributes**: writable/enumerable/configurable in the heap's property record and in every read/write/delete/enumeration spec (`specs/Heap.antt`, `Ops.antt`, `Eval.antt`; `Agrees` kept; restatements listed): `Object.defineProperty/defineProperties/getOwnPropertyDescriptor(s)`, real `Object.freeze/seal/preventExtensions` + `isFrozen/isSealed/isExtensible`, non-enumerable class methods and built-in prototype methods (so `for…in` over instances matches `node`), accessors visible to `Object.keys`/spread/`JSON.stringify`/`+=`/`++` as ECMAScript says, strict-mode TypeError on writes to non-writable.
2. **ToPrimitive**: `valueOf`/`toString`/`Symbol.toPrimitive` honoured by `+`, comparisons, template literals, `String()`/`Number()`, property keys; `Date` arithmetic and `JSON.stringify(date)` (`toJSON`) then follow; symbols throw on implicit string conversion, `description`, `new Symbol()` throws.
3. **Async generators and `for await`**, `await` in `switch` case tests, destructuring of strings/iterables with rest.
4. **Numbers and strings**: `toFixed`, `toPrecision`, `toExponential`, `Number.parseFloat/parseInt` and StringToNumber with specs over `float`'s `print_text`/`parse` (exact where float proves it; say which), `Intl`-free `toLocaleString` as `toString`, `String.prototype.normalize` listed, `findLast`/`findLastIndex`/`toSorted`/`toReversed`/`with`, `Object.fromEntries`, `Array.of`, `Number.EPSILON`-family already present, `globalThis`, getter/setter `static` blocks if cheap, tagged templates and `String.raw`, `label:` on blocks, `with` refused (listed), `eval` refused (listed), `try`/`catch` without binding, numeric separators, `BigInt` listed missing.
5. **Errors**: `error.stack` as a stable short text, `cause`, `AggregateError`, `instanceof` for the native error classes by prototype (not by name), `Error.captureStackTrace` no-op.
6. Corpus under local `node` for every item; mutation checks; README departures list pruned of what this fixes.

## render: HTML and CSS through the pixel engine (new crate `system/render`, branch `render`) — wave 50

The pieces exist separately: `system/dom` (tree from html's tokens, `serialize_full`), `system/css` (`ua_box`, `parse_bw`, `parse_inline_b`, `env_k`, `computed_box`, `to_boxes`, `Kin`), `system/boxes` (`layout_with`, `display_list`, `paint_list`, `hit`, `FontSet`, `Item::{Open, OpenX, Text, Img, Close}`), `system/font`, the image decoders. This wave joins them, standalone: nothing outside `system/render` changes (nav/browse/desktop are being changed by another agent; a later wave puts this on the screen in the browser).

1. **Styled tree → items**: `items(dom, sheets, viewport) -> (Vec<boxes::Item>, Vec<NodeId>)`: walk the dom in document order; per element compute `BoxStyle` with its real path, kin, inline `style`, parent box style and variable environment, per the "API a later wave uses" section of css's README; `display: none` subtrees skipped; `<head>`, `<script>`, `<style>`, `<title>`, `<template>` not rendered; text nodes → `Text`; `<br>` → a forced break (add what boxes needs to its README's list if it has none, and use `white-space: pre` newline as the interim); `<img>` → `Img` with attribute and CSS sizes and an id into the picture table; `<ol start>`/`<li value>` counters; `Ext` filled from css (`family`, italic, decoration, indent, spacing, valign, `hidden` from `visibility`); form controls rendered as inline boxes with their value text and a border (text/password/checkbox/radio/select/button/textarea — static appearance; behaviour is a later wave); `<a>` colour/underline from the UA sheet; `<hr>`, `<table>` rows as blocks (listed as wrong), `<pre>`.
2. **Sheets**: the page's `<style>` blocks and given external sheet texts in document order, with imports, under `ua_box()`; `@media` against the viewport width in px.
3. **Theorems**: the item list is a specified function of the tree and sheets (`specs/Items.antt`), code ≡ spec; the index table maps every `Open*/Text/Img` item to the node it came from (so `boxes::hit` composed with it returns a node whose subtree contains the point's text — state what is provable); every text node not under `display:none`/unrendered elements contributes its bytes exactly once in order, so with boxes' `covered` the painted words are the page's visible text (stated end to end over the two crates' clauses; another crate's `proofs/` cannot be used, only `ensures` clauses); total within stated node/item budgets.
4. **`render_page(html_bytes, sheet_texts, pictures, fonts, viewport_w, scroll_y, &mut surface) -> PageInfo { height, links: [(rect, href)], title }`** and `node_at(x, y)`.
5. **Demo and corpus**: a Linux-ABI binary `render_demo PAGE.html OUT.ppm [WIDTH] [--fonts DIR] [--css FILE…] [--img FILE…]`; a corpus of ~20 hand-written pages exercising headings, paragraphs, lists, links, images (PNG/JPEG/GIF through the existing decoders), box model, centred fixed-width layouts, nested blocks, `pre`/code, forms, `@media`, variables, sibling selectors; a Python model for the item list (not the pixels) cross-checked on the corpus; for pixels, the same pages rendered by local headless Chrome if one is installed on this machine (it is used as a local program only; no network), compared side by side in a contact sheet PNG with per-page notes on visible differences — informative, not a gate.
6. Mutation checks; README: proved / tested / missing, the ranked list of what real pages need next (floats, flex, tables, positioning, inline-block, clipping), and the plan for putting this in nav/browse/desktop (which calls, where the padlock/forms/scripts hooks attach).

## boxflow: the layout features real pages lean on (crate `system/boxes` only, branch `boxflow`) — wave 51

Input types stay source-compatible (additive: new `Ext` fields with `Ext::initial()` defaults, new `Item` variants only if unavoidable — another agent is generating items against the current types). The proved theorems (`placed`, `covered`, `deepest`, `inside`, `pixels`) keep their wording or are restated with old and new listed; where a feature breaks a wave-44 geometric claim (floats and positioned boxes overlap siblings by design), state the new claim precisely rather than dropping it.

1. **Inline boxes** (left by wave 48): padding, borders, backgrounds on inline elements, split across lines; `inline-block` as an atomic inline with block formatting inside (shrink-to-fit width per CSS 2.1 §10.3.9); `vertical-align` against the finished line box; a forced line break item (`<br>`).
2. **Margins**: parent/first-child, parent/last-child collapsing, collapse-through of empty blocks, negative margins (CSS 2.1 §8.3.1; state exactly which cases).
3. **Overflow and clipping**: `overflow: hidden/auto/scroll` clip in paint (clip stack proved in bounds; `inside` kept), explicit `height` with overflow, `max-height`.
4. **Floats**: `float: left/right`, `clear`, line boxes shortened beside floats, block formatting contexts (`overflow` ≠ visible, inline-block, floats themselves) containing their floats, float placement rules of CSS 2.1 §9.5.1 (state which of the nine are proved as theorems: floats don't overlap each other, stay inside the containing block's content edges horizontally unless wider than it, a float's top is not above earlier floats' tops or the current line).
5. **Positioning**: `position: relative` (offset in paint and hit), `absolute`/`fixed` against the nearest positioned ancestor/viewport with `top/right/bottom/left` and auto sizes (§10.3.7 for the common cases — state which), `z-index` painting order for positioned boxes (a simplified stacking order, stated), `sticky` as relative (listed).
6. **Tables** (if the above are done): `display: table/table-row/table-cell` with the automatic table layout's fixed-point-free version: column widths from min/max content widths, cells stacked in rows, `border-spacing`, `colspan`; `rowspan`, captions, collapsed borders listed.
7. Python model extended and pixel-identical on random pages including the new features; demo page; mutation checks; README.

## gweb: the graphical browser (crates `system/nav`, `system/browse`, `system/desktop`, `system/dom`/`system/render`/`system/html` additions as needed, branch `gweb`) — wave 52

`system/render` draws pages in pixels but nothing shows it. Put it on the screen, following the wiring plan in render's README. The character-cell browser stays as it is (all its tests and dumps unchanged); the graphical one is a second front end over the same nav session, fetch path, jar, profile, scripts and padlock.

1. **nav**: for an HTML response nav keeps, beside the cell document, what render needs: the dom, sheet texts and import texts (already fetched), and decoded pictures for `render::img_nodes` (through the existing image slot and decoders; a failed image is the 1×1 grey picture so ids stay aligned); layout is re-run when the width changes or the dom changes (scripts, form edits), painting on scroll only. Fonts are loaded once from the disk store (the six DejaVu files from `system/font/data/` put on the test disk images by the rigs; if absent the console font is the fallback) and shared.
2. **browse/gweb** (new binary beside `browse/web`): chrome in pixels (address bar with the padlock mark, back/forward, status line showing the link under focus/mouse), the page viewport painted by `render::paint_page` with scrolling (keys, page up/down, mouse wheel if the nucleus reports it), links followed by mouse click (`links` rects) and by Tab/Enter focus order, text selection not required. Mouse pointer drawn. `g` address entry with history completion as in web.
3. **Forms**: clicking or tabbing to a control focuses it; typing edits text fields; checkbox/radio/select/button/submit behave as in the cell browser — by driving the same nav form state (`fields`, `ShownSub`, …) and reflecting it into the dom attributes render reads, so the proved submission theorems keep applying; say exactly how the rendered control maps to nav's field number (the mapping the cell browser proves or tests) and what is only tested.
4. **Scripts**: the page's engine runs as now; after each script/event/timer round the dom is re-laid out and repainted (bounded: at most once per tick); click events go to the dom node `render::node_at` gives; `alert` in the status line.
5. **Padlock**: the chrome's mark is drawn from the same `Secure` state with the same meaning; the statement that a padlock is shown only for `Secure` pages is restated for gweb's chrome (which pixels are the mark, that page content cannot paint over the chrome: the page is painted clipped to the viewport rectangle — proved from boxes' `inside` clause).
6. **desktop**: a graphical browser window type using the same code (window surface → render), resize re-lays out; the cell browser window stays.
7. **Tests**: `tests/gweb.py` rig: loads corpus pages from the rig server over http and https, dumps the screen, compares pixel for pixel with `render_demo`'s output for the same page composed with a Python model of the chrome (or with a stated tolerance of zero); follows a link by mouse click and by keyboard; fills and submits a form (server sees the right request); a scripted page changes on click; scroll; padlock on/off pages. Added to tests/all.sh; `make test` green; all existing dumps unchanged.

## floats: floats, inline-block, positioning (crate `system/boxes`, and `system/css`'s `to_boxes` + `system/render`'s item walk for the mapping only, branch `floats`) — wave 53

Wave 51 stopped before floats and said why (boxes README): `b_line` fixes every line to the block's `cx`/`cw`, and float disjointness is a property of a block formatting context whose floats sit at different depths of the frag forest. This wave is that redesign; it is the only job.

1. **Per-line available width**: the line-filling invariant restated against an available interval `[lx, lx+lw)` per line (a function of the float state at the line's y), with `placed`'s line clauses restated (old and new wording listed): a line lies inside its block's content box and beside, not under, the floats that intersect its vertical extent.
2. **Float state per block formatting context**: carried through the layout state across nesting levels (a list of float margin rectangles with side), established by the root, floats, `overflow` ≠ visible, and inline-blocks. `float: left/right`, `clear: left/right/both`, shrink-to-fit width for floats without a width (CSS 2.1 §10.3.5), a float too wide for the remaining space moves down, BFC roots grow to contain their floats, a BFC block box beside a float is narrowed or moved below (§9.5).
3. **Theorems**: floats of one context do not overlap each other; a left float's left edge is not left of its containing block's content edge (symmetrically right) unless it is wider than the block; a float's top is not above the top of any earlier float in the context nor above the line it was declared in; line boxes do not overlap floats; `covered` kept (text inside floats counted in document order — state the order used); `deepest` restated so a float wins over the block it overlaps.
4. **inline-block**: an atomic inline whose inside is a block formatting context laid out by a nested layout call at shrink-to-fit width (§10.3.9), baseline = last line box's baseline (or bottom margin edge if none/overflow ≠ visible); `placed` gains the forest-holding piece wave 51 described.
5. **Positioning**: `relative` (offset at paint and hit), `absolute`/`fixed` out of flow against the nearest positioned ancestor's padding box / the viewport, `top/right/bottom/left/width/height` with the common auto cases of §10.3.7/§10.6.4 (state which), painted after in-flow content in `z-index` order (a stated simplified stacking order); `covered` and `deepest` restated to include them.
6. **Negative margins** (a sign on the relevant `Ext` fields or `Len`, additive) if cheap.
7. **Mapping**: css `to_boxes` (or a sibling `to_ext`) and render's walk pass float/clear/position/offsets/z-index/overflow/`inline-block`/`line_break` for `<br>` — the smallest edits that do it, with their specs; render's theorems kept.
8. Python model extended, pixel-identical on random pages with floats; render's corpus gains float-layout pages (two-column, image floated in text, nav bar of inline-blocks, a positioned badge) compared in the Chrome contact sheet if local Chrome is present (file:// only, no network); mutation checks; READMEs.

## webapi: the window a page script expects (crates `system/dom`, `system/nav`, wiring in `system/browse`/`system/desktop`, branch `webapi`) — wave 54

`system/script` is being changed by another agent (embedding API source-compatible); `system/render`, `system/boxes`, `system/css` by another: do not edit them.

1. **Engine hand-over from wave 43**: dom runs scripts with `enter_script`, events/timers with `enter_call`, drains with `run_jobs` reporting each job error as a job's, logs `take_unhandled()` as `Uncaught (in promise) TEXT` on the console line, rejects fetch failures with `Engine::reject` and a real `TypeError` value (dropping wave 41's rejected-promise workaround), and sets the engine clock (`set_time`) from the RTC each tick so `Date.now()`/`new Date()` are real. dom's `spent`/budget clauses kept.
2. **Globals**: `window`/`self`/`globalThis` identity, `document.readyState`, `document.body/head/documentElement/forms/links/images/scripts`, `document.createEvent`/`new Event`/`CustomEvent`/`dispatchEvent`, `navigator` (`userAgent` as the fetch crate sends it, `language`, `onLine`), `location` parts (`protocol`, `host`, `hostname`, `port`, `pathname`, `search`, `hash`, `origin`, `assign`, `replace`) and `URL`/`URLSearchParams` (through nav's proved URL resolver: stated that `new URL(r, b).href` is `resolve b r`), `history.pushState/replaceState/state` + `popstate` and `hashchange` (same-document navigation: the address changes, no load; back/forward fire the events), `console.log/info/warn/error/debug/table/assert/group` to the serial console line, `setTimeout`/`setInterval` extra arguments, `requestAnimationFrame` (once per tick), `performance.now()`, `atob`/`btoa`, `encodeURIComponent` family if absent, `TextEncoder`/`TextDecoder` (UTF-8), `crypto.getRandomValues`/`randomUUID` from the `/random` device through the host.
3. **Storage**: `localStorage` per origin persisted through `system/profile` (additive: a storage section in the profile with its round-trip theorem extended, bounded per origin and in total; `system/profile` may be edited for this) and `sessionStorage` per session; `storage` events not required. Proved: a page reads only its own origin's storage (origin = scheme, host, port; stated over nav's URL type); what is saved is the encoding of exactly the stored pairs.
4. **Input events from the graphical browser**: `keydown`/`keyup`/`keypress` with `key`/`code`, `mousedown`/`mouseup`/`click`/`dblclick`/`mousemove`/`mouseover`/`mouseout` with `clientX/Y`, `focus`/`blur`, `input`/`change` on controls, `submit`, `scroll`, `resize`; `element.focus()/blur()/click()`, `form.submit()/reset()`, `getBoundingClientRect`/`offsetWidth`/`offsetHeight`/`clientWidth`/`scrollTop` answered from render's layout through a host callback nav supplies (nav owns the layout; dom asks through an added trait/closure — do not make dom depend on render), `window.innerWidth/innerHeight/scrollTo/scrollY`, `matchMedia` through css's media evaluation.
5. **Tests**: dom corpus pages (node reference `gen/refdom.js` extended) for items 1–3; tests/gweb.py pages for item 4 (a key-driven counter, a mouse-tracking box, a hash-routed single page app with pushState, localStorage surviving a reboot), pixel-checked; tests/web.py and tests/desktop.py unchanged and passing.

## htmltok: the tokenizer real pages need (crate `system/html` only, branch `htmltok`) — wave 55

`system/dom`, `system/nav`, `system/render` consume html's tokens and are being changed by other agents: every public function they call keeps its signature and `ensures` clauses; the cell browser's dumps (tests/web.py) stay pixel-identical unless a page relied on a bug (say which).

1. **Character references**: the full HTML named entity table (2,231 names incl. the legacy ones without `;` with the attribute-value exception), numeric decimal/hex references with the replacement rules (0, surrogates, > 0x10FFFF → U+FFFD; the C1 remapping table), in text and attribute values. The table is generated from a list committed in the crate (written out from the HTML standard's table as known — no download; a generator script and a checksum; where unsure of an entry leave it out and list it). Spec: `decode_refs` as a function; code ≡ spec; total.
2. **Encodings**: bytes → code points before tokenizing: BOM sniffing, `<meta charset>`/`http-equiv` prescan (bounded), a `Content-Type` charset parameter passed in by the caller (new entry point; old ones mean UTF-8 as today), decoders for UTF-8 (WHATWG error handling), windows-1252/ISO-8859-1, UTF-16LE/BE, others → windows-1252 fallback listed. Proved total; UTF-8 valid input is unchanged (identity theorem).
3. **Tokenizer states** per the standard where today's differ: RCDATA (`title`, `textarea`), RAWTEXT (`style`, `xmp`, `iframe`, `noembed`, `noframes`), script data incl. the `<!--` escaped states, PLAINTEXT, comments incl. `--!>` and bogus comments, DOCTYPE, CDATA in foreign content treated as bogus comment, attribute syntax (unquoted, duplicate attributes dropped, `/` handling), NUL and newline normalisation (CRLF → LF), EOF in every state. State the tokenizer as a spec state machine (`specs/Token.antt`) with code ≡ spec.
4. **Conformance corpus**: tests in html5lib tokenizer-test style written locally (inputs and expected token lists authored here from the standard's rules; ~300 cases across the states) plus a Python reference tokenizer written from the same spec text for random cross-checking; if `python3 -c "import html5lib"` or `html.parser` is available locally use it as an extra informative comparison (report mismatches, do not gate).
5. **Head metadata** helpers: `<base href>` (first one; resolved by the caller), `<meta http-equiv=refresh>` parsed to (seconds, url), `<link rel=icon>` listing, `<meta name=viewport>` parsed, `srcset`/`sizes` candidate selection for a given width and density (spec function), `<picture><source>` listed as missing.
6. Mutation checks; README (proved / tested / missing; what dom's tree builder should do next: implied `html`/`head`/`body`, the insertion modes it lacks).

## boxpos: inline-block, positioning, tables, control frames (crates `system/boxes`, `system/render` for the walk/mapping and corpus, `system/css` only for a mapping gap, branch `boxpos`) — wave 56

What waves 51 and 53 left. boxes' entry points and input types, and render's public API, stay source-compatible (the graphical browser and nav call them; additive `Ext` fields must also be added to render's `ext_of` record literal and its spec). Existing theorems (`placed`, `covered`, `floats`, `clear`, `deepest`, `inside`, `pixels`; render's `tagged`, `shown`) keep their wording or are restated with old and new listed.

1. **inline-block**: an atomic inline whose inside is a block formatting context laid out by a nested layout at shrink-to-fit width (CSS 2.1 §10.3.9), explicit width/height honoured, baseline = its last line box's baseline (bottom margin edge if it has no line or `overflow` ≠ visible); `placed` gains the piece holding a nested forest (stated), `covered` counts its text in document order, `hit` descends into it.
2. **Form control frames** (render): text/password/textarea as inline-blocks with border, padding, a fixed width from `size`/`cols` (or CSS), value or placeholder text clipped; checkbox/radio as small bordered boxes with a mark; select with its arrow; buttons with border, background and padding; `disabled` greyed; focus ring drawn by render when given the focused node (parameter; the browser passes it). An empty control is clickable (the gap wave 52 listed). render's index theorem extended to the frames.
3. **Positioning**: `relative` (offset at paint and hit, flow unchanged), `absolute`/`fixed` out of flow against the nearest positioned ancestor's padding box / the viewport, `top/right/bottom/left` + `width/height` for the common auto cases of §10.3.7 / §10.6.4 (state which), shrink-to-fit when width is auto with left/right auto; painted after in-flow content ordered by `z-index` then document order (a stated simplified stacking order, layers as wave 53 introduced them); `fixed` stays put under scroll (paint takes scroll); `covered`/`deepest` restated to include positioned boxes; `sticky` as relative (listed).
4. **Tables**: `display: table/inline-table/table-row-group/table-row/table-cell/table-caption` (css's box UA sheet already gives table elements these): anonymous row/cell wrapping for stray children (state the cases), automatic layout — column min/max content widths, distribution of the table width (stated algorithm, integer arithmetic), cells stacked in rows with equal row height, `border-spacing`, cell padding/borders/backgrounds, `colspan`, `width` on table/cells, `text-align`/`vertical-align` top/middle/bottom in cells, caption above; `rowspan`, `border-collapse: collapse`, `table-layout: fixed` listed if not done. Theorems: cells of a row do not overlap and lie inside the table horizontally; rows do not overlap vertically; every cell's text is covered.
5. **Negative margins** and a floated `<img>` (give `Img` an `Ext`, additively) if cheap.
6. Python model extended, pixel-identical on random pages with the new features; render corpus pages (a form, a data table, a card grid of inline-blocks, a fixed header with a positioned badge, a dropdown positioned under a button) in the Chrome contact sheet if local Chrome is present (file:// only, network blocked); mutation checks; READMEs.

## events: script listeners the host can call, input events, history (crates `system/script`, `system/dom`, `system/nav`, wiring in `system/browse`/`system/desktop`, branch `events`) — wave 57

What wave 54 left: its items 2 (rest) and 4, and the three engine gaps it listed. `system/render`, `system/boxes`, `system/css` (another agent) and `system/html` (another agent) are not edited; their public APIs are used as they are.

1. **script**: (a) ToString/ToPrimitive of an object uses a class's own or inherited `toString`/`valueOf` everywhere a string is wanted (`String(x)`, template literals, `+`, property keys) — find why `String(new C())` with a class `toString` gives `[object Object]` and fix at the root; (b) script code can add and read ordinary properties on host objects (expando: a per-host-object property table in the engine state, own properties shadowing host answers only where the host says the name is free), specified; (c) a host-to-engine call: `Engine::call_value(f, this, args)` (or the existing `enter_call` made sufficient) so a host can invoke a stored script function with arguments and read its result/exception, budgeted and counted as wave 43's entries are. `Agrees` and the totality/budget theorems kept; corpus programs vs node.
2. **dom events proper**: `EventTarget` on nodes, document and window: `addEventListener` (capture, once, passive flags), `removeEventListener`, `dispatchEvent` with capture → target → bubble order, `stopPropagation`/`stopImmediatePropagation`/`preventDefault`/`defaultPrevented`, `event.target/currentTarget/type/bubbles/eventPhase`, `on*` attribute and property handlers, `new Event`/`CustomEvent`/`createEvent`. Spec: the listener order as a function of the tree path and the registered listeners (`dispatch_order`), code ≡ spec; existing click/submit handling restated through it (old and new wording).
3. **Input events from the graphical browser** (nav + browse/gweb + desktop F5 window): keydown/keyup/keypress (`key`, `code`, modifiers), mousedown/mouseup/click/dblclick/mousemove/mouseover/mouseout (`clientX/Y`, `button`), focus/blur, input/change on controls, submit, scroll, resize; default actions run after dispatch unless prevented (stated per event). `element.focus()/blur()/click()`, `form.submit()/reset()`.
4. **Geometry** answered by nav from render's layout through a host callback (dom does not depend on render): `getBoundingClientRect`, `offsetWidth/Height/Left/Top`, `clientWidth/Height`, `scrollTop`, `window.innerWidth/innerHeight/scrollY/scrollTo`, `matchMedia` via css's media evaluation (calling css is fine; editing it is not).
5. **History**: `history.pushState/replaceState/state/back/forward/go/length`, `popstate`, `hashchange`, fragment navigation scrolling to the target; the address bar follows; nav's session-history theorems restated to include same-document entries. `location` setters and `assign/replace/reload`. A theorem for `URL`: `new URL(r, b).href` is nav's `resolve b r` serialised.
6. **Tests**: dom corpus vs node (dispatch order page, expando page, toString page); tests/gweb.py pages, pixel-checked: a key-driven counter, a mouse-tracking box, a pushState single-page app with back/forward, a page reading `getBoundingClientRect`. tests/web.py, tests/desktop.py unchanged and passing.

## vector: 2D vector graphics (new crate `system/vector`, branch `vector`) — wave 58

A standalone crate (own BUILD.bazel is all the registration needed); depends only on `gfx`-style pixel buffers of its own (`Vec<u32>` 0x00RRGGBB + width/height, as boxes' paint uses), `system/font` for glyph outlines, and `system/float` if needed (prefer fixed point: 24.8 or 16.16 integers, stated). It will later back `<canvas>` 2D, SVG, rounded corners and anti-aliased borders; no other crate is edited.

1. **Paths**: move/line/quadratic/cubic/arc/close, rectangles, rounded rectangles, ellipses; affine transforms (integer fixed-point matrices); flattening of curves to polylines with a stated error bound (≤ 1/4 px, proved or stated tested).
2. **Fill**: scanline rasteriser with anti-aliasing by exact area coverage (as `font`'s rasteriser does — read `system/font/README.md` and reuse its proved coverage core if it can be called, else restate), non-zero and even-odd rules, clip rectangle and clip path.
   Spec: coverage of a pixel = the exact area of the polygon ∩ pixel square under the fill rule, quantised to 0..255 (stated rounding); code ≡ spec for polygons (flattened input). Theorems: nothing is written outside the clip or the buffer; a pixel fully inside (outside) the shape gets coverage 255 (0); filling two shapes with disjoint interiors that share an edge leaves no seam (coverages on the shared edge sum to 255 ± stated).
3. **Stroke**: width, butt/round/square caps, miter (with limit)/round/bevel joins, dashes — by converting the stroke to a fill path (spec: the stroke outline as a function); tested against the reference.
4. **Paint**: solid colour with alpha, linear and radial gradients (stops, pad), image pattern (nearest and bilinear), global alpha, source-over compositing (spec: per-channel `(s·a + d·(255−a) + 127) / 255` or the stated formula; code ≡ spec), plus `copy`, `destination-over`, `multiply`, `screen`, `lighter` if cheap.
5. **Text**: `fill_text`/`stroke_text` through `font` glyph outlines at any size and transform; `measure_text`.
6. **A canvas-like state API**: `save/restore`, `translate/scale/rotate/transform`, `fill_style/stroke_style/line_width/…`, `begin_path/…/fill/stroke/clip`, `fill_rect/stroke_rect/clear_rect`, `draw_image` (with scaling), `get_image_data/put_image_data` — named after the HTML canvas 2D context so the later dom binding is mechanical.
7. **Reference and tests**: a Python reference rasteriser (exact rational area coverage) for pixel-exact comparison on random polygons; a demo binary (Linux ABI) drawing a test card (shapes, strokes, gradients, text, an image) to PPM/PNG; if local Chrome is present, an informative side-by-side with the same canvas script (file:// only, no network); mutation checks; README (proved / tested / missing).

## boxproof: theorems for the composed layout (crates `system/boxes`, `system/render`, branch `boxproof`) — wave 59

Wave 56 landed inline-blocks, tables and positioned boxes through `layout_full` with no spec for non-plain pages: `placed`, `covered`, render's `laid`/`covered`/`shown` hold only under `specs.plain items`. Every page with a form control is non-plain. This wave removes that premise. It is a proof wave: behaviour changes only for the three fixes in item 5. Entry points and input types stay source-compatible (nav/browse call `lay_out`, `paint_page`, `paint_page_f`, `node_at`, `node_at_s`, `node_rect`, `links`, `img_nodes`, `page_sheets`; another agent is editing nav and browse).

1. **A spec for `layout_full`** on every page: `specs.layout_full fm items vw vh root` as a function (the composition: outer run with placeholders, nested runs, tables, relative shift, absolute/fixed pass), code ≡ spec; the `plain` clause becomes a lemma (`plain items → layout_full ≡ layout`).
2. **`covered` for every page**: the text bytes of the frags, in the order stated (say exactly which order: document order within a run, nested runs spliced at their placeholder, absolute boxes after the flow), are the visible text of the items — every byte once. This is the theorem render's `shown` needs; restate render's `covered`/`shown` without the `plain` premise.
3. **`placed` for every page**, in pieces if needed, each without `plain`: (a) nested: an inline-block's frags lie inside its kind-7 frame (unless overflow is visible and content overflows — state it) and satisfy `placed` relative to the frame; (b) tables: cells of a row do not overlap and lie inside the table's content box horizontally, rows do not overlap vertically and are in order, a cell's content lies inside the cell horizontally, `distribute` sums to the inner width; (c) positioned: a fixed frag's place is independent of scroll (`hit_at`/paint), a relative frag is its static place shifted by the offsets, an absolute box with both `left` and `width` given sits at containing-block-left + left; (d) the flow outside these still satisfies wave 53's `placed`, `floats`, `clear`.
4. **render**: `laid` restated against `specs.layout_full` without the premise; `tagged`/`node_at`/`node_at_s` kept.
5. **Fixes seen against Chrome** (model and corpus updated together): a table with `width: auto` is shrink-to-fit (its max-content width capped by the containing block), not full width; `caption` text is centred by default (UA style) ; an absolutely positioned box's bottom border is painted (the dropdown page loses it today — find why).
6. Negative margins if time remains. Mutation checks: T1–T3 from wave 56 (border-spacing dropped, relative offsets ignored, inline-block baseline moved) must now fail the build, or say which still do not. Python model still pixel-identical. READMEs.

## svg: SVG images (new crate `system/svg`, branch `svg`) — wave 60

A standalone crate over `system/vector` (and `system/font` through it; `system/float` or fixed point for numbers, `system/css` may be called for colour/declaration parsing if its public API fits — do not edit it). It turns the bytes of an SVG document into pixels at a requested size, so `<img src=x.svg>`, CSS backgrounds and inline `<svg>` can use it later. No other crate is edited; if `vector` lacks something, work around it and list it.

1. **XML subset parser** (own module, spec'd as a function, total, bounded depth): elements, attributes, text, comments, CDATA, the five predefined entities and numeric references, `<?xml?>`/DOCTYPE skipped, namespaces by prefix (`xlink:href`). No external entities, no DTD processing (stated; a security property: the parser never asks for a resource).
2. **Structure**: `svg` (`width`, `height`, `viewBox`, `preserveAspectRatio`), `g`, `defs`, `use` (bounded recursion, cycle refused), `symbol`, nested `svg`; `transform` lists (matrix/translate/scale/rotate/skew); units (px, pt, em, %, unitless).
3. **Shapes**: `path` — the full path data grammar (all commands, relative forms, implicit repeats, elliptical arc conversion, number forms like `1e-3`, `.5.5`, flags without separators) with spec `parse_path` and code ≡ spec; `rect` (rx/ry), `circle`, `ellipse`, `line`, `polyline`, `polygon`.
4. **Painting**: `fill`, `stroke`, `fill-rule`, `stroke-width/linecap/linejoin/miterlimit/dasharray/dashoffset`, `opacity`, `fill-opacity`, `stroke-opacity`, colours (names, hex, rgb()/rgba(), `currentColor`, `none`), presentation attributes and `style=""`, a `<style>` element with simple selectors (type, class, id) if css's API allows; `linearGradient`/`radialGradient` (`gradientUnits`, `gradientTransform`, `stop`, `href` inheritance); `clipPath` (rect and path); inheritance of properties down the tree (spec: the computed paint of a node as a function of its ancestors).
5. **Text**: `text`/`tspan` with `x`, `y`, `font-size`, `font-weight`, `text-anchor`, through vector's text and the system faces (caller passes the font set).
6. **API**: `parse(bytes) -> Result<Doc>`, `size(doc) -> (w, h)` (intrinsic), `render(doc, w, h, fonts) -> Pixmap` (RGBA with alpha so it composes over a page), bounded work (a budget: elements, path segments, pixels) with a total function and "never writes outside the pixmap".
7. **Tests**: a corpus of 30+ hand-written SVGs (icons, a logo-like mark, a chart, gradients, nested transforms, `use`, text, malformed inputs that must fail cleanly); a Python reference for the parser and path grammar; if local Chrome is present an informative contact sheet (file:// only, network blocked); a fuzz run (random bytes and mutated corpus: no crash — which the totality proof already says; report); mutation checks; README (proved / tested / missing: filters, masks, patterns, markers, animation, `foreignObject`, text on a path).

## css3: what modern sheets use (crate `system/css` only, branch `css3`) — wave 61

`system/render` (another agent) reads `BoxStyle` by field and calls `page`-level functions (`parse_bw`, `parse_inline_b`, `env_k`, `computed_box`, `ua_box`, `to_boxes`, `matches_k`, …): every existing public function keeps its signature and `ensures`; every existing `BoxStyle` field keeps its meaning and codes (render maps display codes itself, so existing codes must not move — new displays get new fields or new codes above the existing ones, stated). New behaviour that would change an existing spec function's result on existing inputs is listed (which corpus pages move). Only `system/css/**` changes.

1. **Math and functions in values**: `calc()` with + − × ÷, nesting and mixed units resolved against the usual bases (font size, viewport, containing-block percentage kept symbolic as `Len` percent + px pair — add a `Len` kind for `calc(% + px)`, additive), `min()`, `max()`, `clamp()`, `var()` inside them (custom properties exist), `rem`, `vw/vh/vmin/vmax`, `ch`, `ex`. Spec function for evaluation; code ≡ spec; total.
2. **Flexbox properties** computed into `BoxStyle` (new fields): display flex/inline-flex (kept distinct from block/inline-block in a new field so render can still read the old code), `flex-direction`, `flex-wrap`, `flex-flow`, `justify-content`, `align-items`, `align-self`, `align-content`, `flex-grow`, `flex-shrink`, `flex-basis`, `flex` shorthand (all forms), `order`, `gap`/`row-gap`/`column-gap`.
3. **Grid properties**, parsed and computed (layout comes later): display grid/inline-grid, `grid-template-columns/rows` (track lists with px, %, fr, auto, min-content, max-content, `minmax()`, `repeat()` incl. auto-fill/auto-fit), `grid-auto-flow/columns/rows`, `grid-column/row` (line numbers and spans), `grid-area` (numeric), `place-items/content/self`.
4. **Box properties not yet read**: `border-spacing`, `border-collapse`, `table-layout`, `caption-side`, `box-sizing`, `min/max-width/height`, `aspect-ratio`, `object-fit`, `border-radius` (all four corners, both radii), `box-shadow` (list), `outline` longhands and `outline-offset`, `background` shorthand in full (image url, position, size, repeat, attachment, multiple layers listed; gradients `linear-gradient()`/`radial-gradient()` parsed to a stops structure), `transform` (2D functions to a matrix; fixed point), `transition`/`animation` parsed and stored only, `cursor`, `pointer-events`, `user-select`, `white-space` longhands, `text-overflow`, `word-break`/`overflow-wrap`, `line-clamp`, `font` shorthand with `/line-height`, `inset` shorthands, logical properties (`margin-inline`, `padding-block`, `inline-size`, … mapped for horizontal-tb ltr).
5. **Selectors and state**: `:hover`, `:focus`, `:focus-visible`, `:focus-within`, `:active`, `:checked`, `:disabled`/`:enabled`, `:required`/`:optional`, `:placeholder-shown`, `:target`, `:visited`/`:link`, `:root`, `:empty`, `:is()`/`:where()`/`:not()` with lists and correct specificity, `:has()` (bounded), `:nth-*` with `of S`, attribute selectors' `i` flag, `::before`/`::after` with `content` (strings, `attr()`, counters listed if not done), `::placeholder`, `::selection`, `::marker` — element state comes in through `Kin` (additive state bits: hovered, focused, active, checked, disabled, target, visited); `matches_k` spec extended, code ≡ spec; specificity theorem kept.
6. **At-rules and cascade**: `@media` with range syntax and `prefers-color-scheme`/`prefers-reduced-motion`/`hover`/`pointer`, `@supports` (evaluated against what this crate reads), `@layer` (cascade layers, order theorem: stated as part of the cascade's sort key), `@font-face` (parsed and listed for the caller), `@keyframes` (parsed and stored), CSS nesting (`&`, nested rules desugared — spec: `desugar` as a function), `!important` ordering across layers, `revert`/`revert-layer`.
7. Python model extended; the css corpus gains pages per item; mutation checks; README (proved / tested / missing; for render: which new `BoxStyle` fields to read for flex, grid, radius, shadow, border-spacing, box-sizing, min/max sizes).

## tree: the HTML tree builder and what pages are made of (crates `system/dom`, `system/nav`, wiring in `system/browse`/`system/desktop`; `system/html` only for additive helpers, branch `tree`) — wave 62

`system/css` (another agent), `system/boxes`, `system/render`, `system/script` are not edited; their public APIs are used as they are (render now offers `paint_page_f`, `node_at_s`, `node_rect`; svg offers `parse`/`size`/`render`).

1. **Tree construction** in dom, per the HTML standard's insertion modes, as a spec state machine (`specs/Build.antt`: mode × stack of open elements × token → actions), code ≡ spec: implied `html`/`head`/`body`; head content vs body content; void elements; implied end tags (`p`, `li`, `dd/dt`, `option`, `tr/td/th`, headings, …) with the scopes (in scope, list item, button, table scope); the list of active formatting elements with reconstruction and the adoption agency algorithm (bounded as the standard bounds it); table modes with foster parenting; `select`, `template` (contents kept, inert), `textarea`/`title`/`script`/`style` text modes driven by the builder (html's tokenizer switches by tag name already — keep them consistent, state how); `body`/`html` attribute merging; text node coalescing; comments; DOCTYPE and quirks mode flag (exposed, `document.compatMode`); foreign content (`svg`, `math`) kept as elements with their subtree (namespace flag), enough for inline SVG to be handed to the svg crate later. `innerHTML`/fragment parsing with a context element. Theorems: the builder is total; the result is a tree (every node but the root has one parent, no cycles — dom's existing tree invariant); every text token's bytes appear in exactly one text node, in order, except those the standard drops (state which); the stack of open elements is always a path from the root.
   Conformance: a corpus in html5lib tree-construction style authored locally (~300 cases across the modes, expected trees written from the standard's rules) plus a Python reference builder written from the same rules for random cross-checking; if `python3 -c "import html5lib"` works locally use it as an informative comparison (do not gate; install nothing).
2. **Pages are decoded**: nav decodes response bytes with html's `decode_page`/`sniff` (Content-Type charset from fetch's headers, BOM, meta prescan) for pages, and the declared/sniffed charset for scripts and sheets; `document.characterSet`. Theorem kept: for UTF-8 pages what is shown is what it was (use html's `page-identity`).
3. **URLs in pages**: `<base href>` honoured for every relative URL (links, images, sheets, scripts, forms) through nav's resolver — restate nav's link/form/image URL clauses with the base (old and new wording); `<meta http-equiv=refresh>` (bounded: at most one pending, a stated minimum delay, cancelled by navigation; never to a non-http(s) scheme); `<link rel=icon>` fetched and shown in the chrome (16×16, any decoder already present: png/gif/jpeg/svg); `srcset`/`sizes` via html's `pick_source`; `<picture>` first matching `source` if cheap; `loading=lazy` ignored.
4. **SVG images**: `<img src=*.svg>` (by Content-Type `image/svg+xml` or sniffed `<svg`) rendered through `system/svg` at the box's size into the picture table the renderer already takes; inline `<svg>` elements in a page serialised from the tree and rendered the same way as a replaced element (the smallest route: nav turns the subtree back to bytes and treats it as an image at the element's `width`/`height`/viewBox size) — state limits.
5. **gweb and the desktop window use render's newer calls**: `paint_page_f` for the focus ring (unchecked checkboxes and empty fields get a ring), `node_at_s` for clicks (fixed headers hit under scroll); nav's own ring removed if redundant. `:hover`/`:focus` element state is **not** in scope (css agent is adding the selectors; wiring comes later).
6. **Tests**: dom corpus (tree cases vs the Python reference; node has no HTML parser, so `gen/refdom.js` is not the reference here); tests/web.py and tests/gweb.py pages: a windows-1252 page and a UTF-16 page, a page with `<base>`, a meta refresh, a favicon, an SVG image and an inline SVG, a page with misnested markup (`<b><p>…</b>…`, table with stray text) — pixel-checked; existing dumps unchanged unless a page relied on a builder bug (say which).

## boxcover: coverage and placement on every page (crates `system/boxes`, `system/render`, branch `boxcover`) — wave 63

Wave 59 gave `layout_full` a spec on every page and proved `words` (the word frags show the layout's text once, in order). Still conditional on `specs.plain`: boxes' `covered`, `placed`, `floats`, `clear`, and render's `covered`/`shown`. A proof wave; behaviour changes only in item 4. Public entry points and input types stay source-compatible (nav/browse are being edited by another agent); contracts only get stronger.

1. **`covered` on every page**: `result.text` of `layout_full` is the visible text of the items in the stated order (document order within a run; an inline-block's text at its placeholder; a table's captions first then cells in row order; an absolutely positioned box's text after its run's) — define `specs.visible_full items` as that function and prove `result.text ≡ specs.visible_full items`; with `words` this gives every visible byte shown once. If `visible_full` can be made plain document order by splicing differently (code change allowed, model in step), prefer that and say so. Then render's `covered` and `shown` without the `plain` premise (old and new wording).
2. **`placed` pieces as `ensures` clauses of `layout_full`** (wave 59 has some as lemmas): (a) an inline-block's nested frags lie inside its kind-7 frame horizontally (and vertically unless overflow is visible) ; (b) cells of a row are disjoint and inside the table's content box horizontally, rows are ordered and disjoint, `distribute` sums to the inner width, a cell's line boxes lie inside the cell horizontally; (c) a fixed frag's painted place is independent of scroll, a relative frag is its static place shifted by its offsets, an absolute box with `left`+`width` (or `right`+`width`) sits where §10.3.7 says; (d) the flow outside these (the outer run with placeholders) satisfies wave 53's `Placed`, `FloatsOk`, `LinesClear` — stated for the outer run of every page, and for each nested run relative to its frame.
3. Mutation checks: for each new clause, a code-and-spec mutation that must now fail (wave 59's T2/T3 changed in both code and spec included).
4. **Negative margins** (vertical and horizontal, in block flow and on inline-blocks; collapsing with negatives per CSS 2.1 §8.3.1: max of positives plus min of negatives), mapped from css (render's `ext_of`/style mapping: the smallest edit); theorems restated where a "does not overlap"/"inside" claim no longer holds with negative margins (state the premise `no negative margins` exactly where needed and only there).
5. Python model pixel-identical; corpus pages for negative margins in the Chrome contact sheet if local Chrome is present (file:// only, network blocked); READMEs.

## brotli: Brotli and web fonts (new crates `system/brotli`, `system/woff`, branch `brotli`) — wave 64

Standalone crates (own BUILD.bazel each); `system/flate` and `system/font` are read, not edited. They will later give `Content-Encoding: br` to fetch and `@font-face` fonts to the renderer.

1. **`system/brotli`**: a decoder for RFC 7932 — stream header, meta-blocks (uncompressed, compressed, metadata, empty last), prefix codes (simple and complex, with the code-length code), block types and counts for literals / insert-and-copy / distances, context modes and context maps (with the inverse move-to-front and run-length), distance codes with the ring buffer and the direct/postfix parameters, the static dictionary with its 121 transforms, window sizes up to 24 bits (large-window not required).
   The static dictionary (122,784 bytes) is not downloaded: generate it only if a copy exists on this machine (e.g. inside an installed brotli library or Python module — look; verify against the RFC's stated CRC-32 `0x5136cb04` of the dictionary); if none is found, build everything else, make dictionary references fail with a distinct error, and say so.
   Spec: `specs.decode bytes : Option (List u8)` as a function following the RFC's structure (as `flate`'s spec does for RFC 1951 — read `system/flate/README.md` and follow its proof plan); code ≡ spec; total; output bounded by a caller-given limit (`decode(bytes, lim)` with the clause that the result is `Some d` only if `length d ≤ lim`, exactly as `flate::gzip`).
   Tests: vectors produced locally if an encoder exists on this machine (`brotli` binary or Python module — use only what is installed, install nothing); otherwise hand-assembled streams (uncompressed meta-blocks, a simple-prefix-code block, a complex one written by a small Python encoder you write) and a Python reference decoder written from the RFC for cross-checking on random valid/invalid streams.
2. **`system/woff`**: WOFF 1.0 (zlib tables via `flate`) and WOFF 2.0 (brotli stream, the table directory with known-tag indices, UIntBase128/255UInt16, the transformed `glyf`/`loca` reconstruction, transformed `hmtx`; collections refused) to the bytes of an sfnt that `system/font` parses. Spec functions for the container parsing and the `glyf` reconstruction; code ≡ spec where stated, total everywhere; checksums recomputed. Theorem: the output's table directory is well formed for `font`'s parser (sorted tags, offsets in range, 4-byte aligned), or the result is an error.
   Tests: if `fontTools` or `woff2_compress` is installed locally, convert the six DejaVu faces in `system/font/data/` and check `woff → sfnt` gives a font whose glyph outlines and metrics equal the original through `font` for every glyph (the reconstruction is not byte-identical by design; say what differs); otherwise a small Python WOFF1/WOFF2 writer of your own for the same check.
3. Demo binaries (Linux ABI) `brotli_demo` (stdin → stdout) and `woff_demo`; fuzz runs (random and mutated streams: no crash, bounded output — report counts); mutation checks; READMEs (proved / tested / missing).

## flex: flexbox layout and the css3 box model (crates `system/boxes`, `system/render`, branch `flex`) — wave 65

css (wave 61) now computes `BoxStyle3` (`computed_box3`: `base`, `flex`, `grid`, `deco`, `ui`; Len kinds 14–16 for `calc`/`min`/`max` of % and px; `shadows`, `bg_layers`). render still reads the old `BoxStyle`. `system/css` is read, not edited (list what is missing). nav/browse/dom are being edited by another agent: render's public API (`render_page`, `lay_out`, `paint_page`, `paint_page_f`, `node_at`, `node_at_s`, `node_rect`, `links`, `img_nodes`, `page_sheets`, …) and boxes' entry points stay source-compatible; contracts only get stronger. tests/gweb.py compares with `render_demo` (both move together); tests/web.py dumps do not involve render.

1. **render reads `computed_box3`**: lengths of kinds 14–16 resolved where the percentage base is known (widths, margins, padding, offsets), `border-spacing` (h/v) for tables, `box-sizing` and `min/max-width/height` honoured in block, inline-block, float, absolute and table-cell sizing (CSS 2.1 §10.4/§10.7 order: max then min), `aspect-ratio` for replaced and block boxes with one auto dimension, `object-fit` for images (fill, contain, cover, none, scale-down — clipped to the box), `caption-side: bottom`, `text-overflow: ellipsis` on a single clipped line if cheap. render's index theorems kept; the mapping functions ≡ their specs.
2. **Flexbox** (CSS Flexible Box Layout §9, single- and multi-line): a flex container is a block-level (or inline-level for inline-flex) box whose children are flex items (text runs wrapped in anonymous items; absolutely positioned children out of flow); `order`; main axis row/row-reverse/column/column-reverse; flex base size and hypothetical main size from `flex-basis`/width/content (min-content contribution as the automatic minimum for `min-width: auto` — state the simplification used); line breaking with `flex-wrap` (wrap, wrap-reverse); resolving flexible lengths (the §9.7 loop with freezing, integer arithmetic with a stated rounding and where the leftover pixels go); cross sizes, `align-items`/`align-self` (stretch, flex-start, flex-end, center, baseline as flex-start if baseline is not done — say), `align-content` for multi-line, `justify-content` (flex-start, flex-end, center, space-between, space-around, space-evenly), `gap`; auto margins absorbing free space; items laid out as block formatting contexts by nested layout at their used size (as inline-blocks and cells are); percent heights of stretched items; nested flex containers.
   Spec: `specs.flex_lines` and `specs.resolve_flex` as functions; code ≡ spec. Theorems (as `ensures` of the flex step, without `plain`): the frozen sizes of a line sum to the container's inner main size minus gaps when at least one item can flex in the needed direction and no min/max clamps bind (state exactly); no item is smaller than its min or larger than its max main size; items of one line do not overlap on the main axis and are in `order` order; lines do not overlap on the cross axis; `covered`: flex items' text appears in `visible_full` at the stated place (document order, or `order` order — state which and why) so render's `covered` stays without premise.
3. Python model extended, pixel-identical on random pages with flex containers; render corpus pages (a nav bar with `space-between`, a holy-grail layout with `flex: 1`, a wrapping card grid with `gap`, centred content both axes, a column layout with a sticky footer, nested flex, a form laid out with flex, min/max clamping) in the Chrome contact sheet if local Chrome is present (file:// only, network blocked); mutation checks; READMEs (proved / tested / missing).

## fetch2: connections that last, Brotli, more of HTTP (crates `system/fetch`, `system/wire`, `system/tcp`/`system/tls` only if needed, branch `fetch2`) — wave 66

`system/nav` is being edited by another agent and calls fetch's machine as it is: every existing public function keeps its signature and `ensures`; new behaviour comes through new entry points or options that default to today's behaviour. `system/brotli` is read, not edited.

1. **`Content-Encoding: br`** through `brotli::decode` with the same output cap as gzip (the bound clause kept: decoded length ≤ cap, by brotli's `limited`), `Accept-Encoding: gzip, deflate, br` on https only (as browsers do) — the request-bytes theorem restated (old and new wording); multiple codings in a list (`gzip, br` order) if cheap.
2. **Persistent connections**: a connection pool keyed by (scheme, host, port) (bounded size, idle timeout, max requests per connection); reuse only after a response whose framing is certain (Content-Length or chunked, fully read) and without `Connection: close`; a request on a reused connection that fails before any response byte is retried once on a fresh connection only if idempotent (GET/HEAD/…), never POST; TLS session stays as established (no renegotiation) — state: a response is attributed to a request only if it arrived on the connection that request was written to, after it, and the connection had no unread bytes before the request was sent (else the connection is dropped) — the response-smuggling guard, as a theorem over the machine's trace. The padlock theorem (server authenticated for the host) restated per reused connection (same host, same certificate validation result).
3. **HTTP details**: 1xx responses skipped (100, 103 ignored; 101 refused), HEAD with no body, 204/304 no body, `Transfer-Encoding` + `Content-Length` conflict refused (smuggling), obs-fold refused, header size and count limits stated, `Connection` header's listed hop-by-hop headers dropped, trailers ignored after chunked, `Retry-After` exposed, 301/302/303/307/308 method rules (stated table; redirect limit kept), `Location` with fragment, `Referer` policy (`strict-origin-when-cross-origin` as a spec function) and `Origin` on unsafe methods, `Cache-Control`/`Expires`/`Age`/`Vary` freshness as a spec function for the existing cache (heuristic freshness bounded), `ETag`/`Last-Modified` revalidation kept.
4. **Tests**: the local rig servers (tests/*.py) extended: keep-alive with several requests on one connection (the server counts connections), a server that closes an idle connection (retry path), a pipelining/smuggling attempt (extra bytes before the request: dropped), br bodies (produced locally through node's zlib Brotli — /usr/bin/node is installed; install nothing), 103 early hints, conflicting lengths. `make test` passes with existing dumps unchanged. Mutation checks; README.

## interact: the browser feels like one (nucleus mouse; crates `system/nav`, `system/browse`, `system/desktop`, `system/dom` for state only, branch `interact`) — wave 67

`system/boxes`, `system/render` (another agent), `system/fetch`, `system/wire` (another agent), `system/css`, `system/script`, `system/html` are not edited; their public APIs are used as they are (css: `state_attr(k)`, `ST_HOVER` … for element state through reserved attributes; render: `paint_page_f`, `node_at_s`, `node_rect`).

1. **Mouse wheel** in the nucleus (C, unverified as the rest of it): enable the IntelliMouse 4-byte PS/2 protocol (the 200/100/80 sample-rate knock, device id 3), deliver wheel delta on the `/mouse` device in a backward-compatible record (state the format; old readers keep working), QEMU test with `sendkey`-style monitor mouse events (`mouse_move`/`mouse_button`, wheel via the monitor's `mouse_move dx dy dz`). gweb and desktop windows scroll by the wheel; `wheel` events to scripts (preventable).
2. **Element state**: nav tracks hovered, active, focused, target (URL fragment), visited (from the profile's history, same-origin only to avoid history sniffing — state the rule) and checked/disabled (already attributes or control state) and gives them to css through `state_attr` on the layout copy of the tree before each layout; a state change re-lays out only if some rule's selector mentions that state for an affected element (a cheap sound over-approximation, stated: "no re-layout ⇒ same styles" as a lemma if cheap, else tested); the pointer cursor shape follows `cursor` (arrow, pointer, text) and links by default; `title` tooltips in the status line.
3. **Scrollbars and scrolling**: a vertical scrollbar in the chrome's viewport edge (thumb proportional; drag, page click), Home/End/PageUp/PageDown/arrow keys, smooth enough stepping, horizontal scroll when the page is wider than the viewport (`overflow-x`), scroll position restoration on back/forward (kept), fragment navigation scrolls to the target (`#id`, `a[name]`) without reload on script-less pages too (wave 57 left this).
4. **Text selection and clipboard**: drag to select text across frags (by render's word frags: selection is a range of text offsets in `visible_full` order, spec'd; highlight painted by browse over render's frame — or through a render call if one fits), double-click selects a word, Ctrl+A, Ctrl+C to an OS clipboard (a store path or desktop-held buffer shared between windows; state it), Ctrl+V/Ctrl+X in text fields, caret movement and selection inside text fields (arrows, Home/End, Shift+arrows), `selectionStart/End` and `select()` for scripts if cheap. Theorem: the copied bytes are exactly the selected range of the visible text.
5. **Find in page** (Ctrl+F): incremental search over the visible text, matches highlighted, Enter/Shift+Enter cycle, scrolls to the match; count shown. Theorem: every highlighted range is an occurrence of the query in the visible text and none is missed (case-insensitive ASCII; state it).
6. **Chrome**: reload (F5 / Ctrl+R) and stop, a loading indicator, the title in the window/tab bar, tabs in gweb (Ctrl+T/W, Ctrl+Tab; each tab its own session sharing the profile and jar under the existing locking/merge rules — state them), middle-click or Ctrl+click opens a link in a new tab, context-free keyboard shortcuts listed in the status line help. Desktop: the F5 graphical window gets the same chrome features where the window is big enough.
7. **Tests**: tests/gweb.py steps for each item, pixel-checked against `render_demo` plus the chrome model; nucleus mouse test; existing dumps unchanged except where the chrome gained the scrollbar/tab bar (say which and update the model). READMEs; mutation checks.

## tlskeep: HTTPS connections that last (crates `system/fetch`, `system/trust`/`system/tls` additively if needed, branch `tlskeep`) — wave 68

Wave 66 gave plain http a pool and proved attribution for one fetch per connection; https still opens a connection (a full handshake) per request, because `Secure`'s invariant says the session's received data is `D ++ E` with D the bytes this fetch's parser read since the session began. `system/nav`, `system/browse`, `system/dom` are being edited by another agent: existing entry points keep signatures, `ensures` and behaviour.

1. **`Secure` over a reused session**: the invariant and `SecureDone` restated with a prefix P (the bytes earlier responses on this session consumed): received data is `P ++ D ++ E`; the trust::Connection (handshake result, anchors, validation time, server name) moves from one fetch to the next unchanged. Re-prove `op`, `feed`, `events` and the lemmas of `lemmas/Secure.antt` over the new invariant; the old statements follow as the case P = [] (lemmas, word for word).
2. **Padlock per reused connection** (theorem): a `Done r` on a reused session came from a server authenticated for the request's host under the anchors at the session's validation time — same host (exact, case-insensitive match as the certificate check used), same port, same scheme; never reused across hosts even when a certificate covers both (stated; no connection coalescing). A session is not reused after its certificate's notAfter has passed relative to the current time, nor after a stated maximum age.
3. **Attribution for https**: wave 66's `Attributed` over the decrypted stream: the response is parsed from exactly the plaintext that arrived after the request was written, with no unread plaintext before it (a server that sends application data before the request: the session is dropped). close_notify and truncation: a response delimited by connection close needs close_notify (kept from before); a session that received close_notify is never reused.
4. **The pool takes https**: `Pool` (or a `SecurePool` sharing its gates) keyed by (scheme, host, port) with the same limits, `reusable` and `may_retry` rules; and **give `Pool::step` an `ensures`** tying it to those gates (wave 66 left the pool's behaviour only tested): a connection is offered for reuse only if `reusable` held for the previous response; a retry happens only if `may_retry` held, at most once.
5. **Tests**: tests/keep.py extended to the TLS rig server (several requests on one session, the server counts handshakes; data-before-request dropped; close_notify then a new session; expired-cert rule by setting the clock). `make test` passes, existing dumps unchanged. Mutation checks; README saying exactly what nav should call for http and https.

## realweb: the first real sites (tests only: `tests/realweb.py`, a report; no crate edited; branch `realweb`) — wave 69

The user has allowed requests to real internet sites carrying `User-Agent: rattle-os` (what fetch already sends). Until now every test server was local. This wave finds out what breaks. It edits **no crate**: other agents are in nav, browse, dom, fetch, boxes, render. It adds a rig and a findings document; fixes come in later waves.

1. **Rig** `tests/realweb.py` (not in `tests/all.sh`: it needs the internet and is not deterministic): boots the OS in QEMU with user networking to the outside (through tests/qlock.sh, `-m 256M`, under timeout), drives gweb to a URL, waits for the page to settle or a timeout, takes a screen dump, saves the serial log, quits. One site per boot or several in one boot, whichever is more robust.
2. **Sites**: a short, fixed list of well-known public pages meant for anyone to fetch, plain page loads only — e.g. `example.com`, `example.org`, `info.cern.ch`, `www.w3.org`, `www.iana.org`, `httpbin.org/html`, `en.wikipedia.org/wiki/HTML`, `news.ycombinator.com`, `lite.cnn.com`, `text.npr.org`, `motherfuckingwebsite.com`-style minimal pages, `www.gnu.org`, `www.kernel.org`, `www.sqlite.org`, `developer.mozilla.org` (expect failure), over http and https where offered. **Politeness rules (binding):** at most ~20 distinct sites; each page loaded at most 3 times in total across the whole wave; at least 5 s between requests to one host; no logins, no form submissions, no search queries, no POSTs; nothing sent but what the browser sends for a plain page load (its `User-Agent: rattle-os`, no cookies carried between boots unless the site set them in that boot); no crawling beyond the page's own subresources; stop a site at the first sign it objects (403/429/captcha) and note it.
3. **Findings** `docs/REALWEB.md`: per site — did DNS/TCP/TLS succeed (certificate chain validated against the root store? which failure otherwise, exact log line), HTTP outcome (status, redirects, encodings), did scripts run or throw (first errors), what rendered vs. headless Chrome's screenshot of the same URL at 1024×768 if local Chrome is present (Chrome under the same politeness rules), time and memory, and a ranked list of the defects that block the most sites, each with the crate it belongs to and a minimal local reproduction (an HTML/CSS/JS snippet or a captured response saved under `tests/realweb/` — only small excerpts needed for the reproduction, not whole third-party pages or images).
4. Side-by-side PNGs (ours | Chrome) for each site under the scratchpad; pick the three best and three most instructive failures for the report.

## paint: CSS painting and the lengths layout could not hold (crates `system/boxes`, `system/render`, branch `paint`) — wave 70

css (wave 61) computes them; wave 65 listed what boxes had nowhere to put. `system/css`, `system/vector`, `system/svg` are read, not edited (list what is missing). nav/browse/dom are being edited by other agents: render's and boxes' public entry points stay source-compatible, contracts only get stronger. tests/gweb.py compares with `render_demo` (both move together).

1. **Lengths**: boxes' `Len` gains the `calc` form (a percent part plus a px part, signed; min/max of the two — css Len kinds 14–16) wherever a length is resolved against a known base (widths, heights, margins, padding, offsets, flex-basis, gaps); `specs.resolve` restated (old kinds unchanged: lemma). Vertical `border-spacing`. `caption-side: bottom`. `aspect-ratio` (replaced and non-replaced boxes with one auto dimension; with min/max). `object-fit`/`object-position` for images (the picture drawn scaled and clipped to the content box — spec: the source rectangle and destination rectangle as functions). `text-overflow: ellipsis` on a clipped single line. An empty text `input`'s height is one line (wave 65 noted 4 px).
2. **Painting through `system/vector`** (the display list gains items; `paint_list` calls vector's proved `fill`): `border-radius` (elliptical corners, per corner; borders of unequal widths and colours along rounded corners with a stated join; background and content clipped to the rounded padding edge under `overflow: hidden`), `box-shadow` (outer and inset; offset, blur by a box-blur approximation of the Gaussian — 3 passes, stated — spread, colour, lists), `opacity` as a group (the subtree painted to a layer then composited — or the stated simplification), `outline` (+offset), `background` layers: colour, `linear-gradient`/`radial-gradient` (css `bg_layers`' stops; angles/corners; repeating if cheap), `background-image: url()` pictures from the caller's picture table with `background-repeat/position/size/clip/origin` (`cover`, `contain`, lengths, keywords), multiple layers in order; `border-style` dashed/dotted/double (solid exists); `visibility`; anti-aliased edges for all of the above.
   Theorems kept or restated: `inside` (nothing is painted outside the frame's clip — now including shadows clipped to the viewport/overflow clip), `pixels` for pages using none of the new features (lemma: a display list without the new items paints exactly as before), hit testing unchanged by decoration (a shadow is not hit; a rounded corner's outside is not hit if cheap — else stated).
3. **`transform`** (2D: translate/scale/rotate/skew/matrix; css keeps it as text — parse it in render with a small spec'd parser, list this as missing from css): painted through vector's affine transforms about `transform-origin`, layout unaffected, hit testing through the inverse matrix (singular: not hit); creates a containing block for fixed/absolute descendants and a stacking layer (stated simplification).
4. Python model: geometry stays pixel-identical; for anti-aliased decoration compare against vector's own model (`system/vector/model`) so the check stays exact. render corpus pages (cards with radius+shadow, gradient buttons, a hero with a cover background image, avatars with `object-fit: cover` and 50% radius, dashed/dotted borders, a rotated badge, ellipsis in a table cell, calc() widths) in the Chrome contact sheet if local Chrome is present (file:// only, network blocked); mutation checks; READMEs (proved / tested / missing).

## scriptweb: the JavaScript real pages run (crate `system/script`; `system/dom` only for item 6, branch `scriptweb`) — wave 71

Wave 69 loaded real sites; most page scripts died early. Reproductions are in `tests/realweb/` on branch `realweb` (read them with `git show realweb:tests/realweb/<file>`; `docs/REALWEB.md` likewise). The embedding API stays source-compatible (dom and nav call it; another agent is editing dom/nav for input handling — touch dom only for item 6's two small fixes). `Agrees`, totality and budget theorems kept or restated (old and new wording).

1. **Sloppy mode**: scripts are sloppy unless they say `"use strict"` (function- and script-level directive prologues; classes and modules always strict): assignment to an undeclared name creates a global; `this` in a plain call is the global object; the global object is real — `var`/function declarations at top level are its properties, `window.x = 1` makes `x` resolvable as an identifier and vice versa (dom's `window` and `globalThis` are that object: state how the host object and the engine's global object are tied); `arguments` (mapped not required); `with` still refused; octal literals; duplicate parameter names; `delete name`. ReferenceError messages carry the name (`x is not defined`).
2. **Grammar gaps found by real libraries**: `for (x in a, b)`; the comma operator everywhere the grammar allows; ASI corner cases (restricted productions, `++`/`--`, regex-vs-division after `)` and `}`), labelled continue, `do…while` without semicolon, getters/setters named by keywords, `async` as an identifier, HTML-like comments (`<!--`, `-->`) in scripts, `\u{…}` escapes, class fields (public, static, private `#x`) and static blocks, optional catch binding, `??=`/`||=`/`&&=`, `new.target`, `import()`/`import.meta` refused cleanly. A minified-code corpus: write ~40 snippets in the style minifiers emit (authored here) and check against node.
3. **Library holes**: results of `String.prototype.match`/`matchAll`/`RegExp.prototype.exec`/`split` are real arrays with `index`/`input`/`groups` and every Array method (the `match(...).pop()` failure); named groups; `Array.prototype` complete per ES2023 (flat, flatMap, at, copyWithin, fill, includes, lastIndexOf, reduceRight, …) on array-likes via `.call`; `Function.prototype.call/apply/bind` complete incl. bound constructors; `Object.getOwnPropertyNames/Descriptors`, `Object.setPrototypeOf`, `Reflect.*`, `Proxy` (get/set/has/deleteProperty/apply/construct traps at least), `WeakMap`/`WeakSet`/`WeakRef` (strong is acceptable: state it), `Symbol.iterator` protocols on all built-ins, `JSON` edge cases, `Intl` minimal (`DateTimeFormat`/`NumberFormat` returning en-US fixed formats, stated), `String.prototype.normalize` (NFC for Latin-1 composed pairs at least; state), `localeCompare`, `BigInt` refused cleanly, `eval`/`new Function` of a string: parse and run in global scope (indirect eval semantics; direct eval's local scope access stated as missing).
4. **Memory**: a garbage collector for the engine heap (mark from the roots the engine knows: global object, scopes on the continuation stack, pending jobs, host-held handles — give the host a `retain`/`release` or a root-set callback, additive; sweep with a free list) run when the heap passes a threshold or on allocation failure; the heap can also grow up to a host-given limit. Theorem: a collection does not change the meaning of the program — stated as: after `collect`, every cell reachable from the roots has its contents unchanged and `Agrees` still holds (reachability as a spec relation); unreachable cells are the only ones reused. If the full theorem resists, prove "contents of reachable cells unchanged" and state the rest. `out of heap` becomes a catchable `RangeError` when even collection cannot help. Measure: the heap high-water mark on the corpus before and after.
5. **Speed**: profile the interpreter on a loop-heavy and a property-heavy benchmark (authored here); the cheap wins only (variable slots resolved at parse time instead of name lookup, property lookup caching by shape if objects have shapes, avoiding list copies) — each kept only if its proof obligations stay discharged; report before/after.
6. **dom (two fixes)**: `insertBefore`/`prepend`/`before` with a reference node equal to the inserted node or its sibling handled per the DOM standard (no HierarchyRequestError for `parent.insertBefore(node, node)`-style moves: the standard's "if child is node, set child to node's next sibling"); `document.currentScript`.
7. Corpus vs local node for every item; dom and nav suites and `make test` green; mutation checks; README.

## hn: Hacker News like Chrome (crates `system/render`, `system/boxes`, `system/css` if needed, `system/nav` only for item 4, branch `hn`) — wave 72

https://news.ycombinator.com/ in the graphical browser must look like Chrome's rendering of it (it will be the project's front-page picture). docs/REALWEB.md defects 7 and 11, reproductions `tests/realweb/hn-table-attrs.html` and `link-underline-gaps.html`. **Another agent (wave 70, `paint`) is editing boxes and render at the same time** (painting: radius, shadows, gradients, `Len` calc form, display list items): put new code in new files where possible (`render/src/hints.rt`, `specs/Hints.antt`, …), keep edits to shared files small and local, and do not reformat or reorder them. Public entry points source-compatible; contracts only get stronger.

1. **Presentational hints** (HTML standard §15 "Rendering"): attributes mapped to author-level declarations of specificity 0 placed before the author sheets — spec function `hints tag attrs : List Decl`, code ≡ spec: `bgcolor` (body, table, tr, td, th; legacy colour parsing rules incl. names, `#rgb`, `#rrggbb`, and the legacy fallback algorithm), `background` listed, `text`/`link`/`vlink`/`alink` on body, `width`/`height` (table, td, th, col, img, hr; pixels and percentages; `0` handling), `align` (table left/right/center → margins or float; td/th/tr/div/p/h1–6 text-align incl. the `-webkit-center`-like block centring that `<center>` and `align=center` give to block children), `valign`, `cellpadding` (padding of every cell of that table), `cellspacing` (border-spacing), `border` (table border and 1px inset cell borders), `nowrap`, `<center>`, `<font color/size/face>`, `hspace`/`vspace`, `<img border>`, `<br clear>`, `hidden`, `<hr>` attributes, list `type`/`start`/`value`, `dir` listed as missing.
2. **Quirks and table details HN depends on** (find them by rendering the real page, item 5): percentage table widths (`width="85%"`) with auto margins; table cells' percentage and pixel widths in the automatic table layout (CSS 2.1 §17.5.2.2 as browsers do it — state the algorithm); nested tables; `<td>` default alignments; quirks mode (dom exposes the flag): table font-size/colour inheritance reset, `body` margins, line-height of cells with only images, the 1×1 spacer GIF idiom (`<img height=1 width=0>`), `<tr style="height:5px">` spacer rows (row height from a cell-less row), `vertical-align` on cells, `white-space: nowrap`; `<a>` colours and `:visited` state untouched.
3. **Underlines**: a text decoration is drawn across the whole inline box of the decorating element, including the spaces between words and across child inlines, at one thickness and offset per line (CSS 2.1 §16.3.1) — fix where it is cheapest (boxes' display list emitting one decoration rect per line box fragment of the decorating element, rather than per word); `inside`/`pixels` theorems kept (restate if the decoration item is new).
4. **nav**: `<link media>`/`<style media>` honoured (docs/REALWEB.md defect 8; print sheets not applied) if it is a few lines through css's media evaluation; `.ico` favicons (ICO container with PNG or BMP entries) decoded for the chrome if cheap. Another agent's `interact` branch (scrollbars, tabs; not yet merged) also edits nav and gweb: keep this item tiny or skip it and say so.
5. **Working from the real page**: you may load `https://news.ycombinator.com/` **at most twice in total** (plus its own stylesheet and images, once each) to capture what it serves — with curl or the realweb rig, sending only `User-Agent: rattle-os`, no cookies, no other host, ≥5 s between requests; save the capture under the scratchpad (not in the repo: it is third-party content) and iterate offline against it with `render_demo` and local headless Chrome on the saved files (network blocked). Add to `tests/realweb/` only small hand-written reproductions of each rule you fix. The acceptance picture: `render_demo` on the capture at 1024×768 beside Chrome's on the same files — the orange bar, the logo, the header links on one line, left-aligned numbered rows with the grey subtext lines, the same row rhythm (font differences aside).
6. Corpus pages for hints in the Chrome contact sheet; Python model in step where boxes changes; mutation checks; READMEs.

## netnav: the browser on the modern fetch path (crates `system/nav`, `system/browse`, small `system/desktop`, `system/css` for item 5, branch `netnav`) — wave 73

nav still fetches the old way: one connection and one DNS query per request, no Brotli, strict nothing. Waves 66 and 68 built the replacement (`Fetch::modern()`, `Secure::modern()`, `Pool`, `SecurePool`, `fetch::policy`); wave 70 gave render background pictures (`Rendered.bg_urls`, picture index `npics + k`). This wave makes the browser use them. docs/REALWEB.md defects 3, 6, 8, 14, 15 and its "also" list. Padlock theorems (`chrome`, `page`, `padlock`, `locked`, wave 67's view clauses) keep their wording; where `SecureDone` becomes `SecureDoneP` say exactly what the padlock now rests on.

1. **Pools**: every page, subresource, script, stylesheet, picture, form and redirect fetch goes through `Pool` (http) or `SecurePool` (https) with `.modern()`: keep-alive, `Accept-Encoding: gzip, br`, strict parsing. One pool set per browser (shared by tabs), bounded (state the bounds: connections per host, total, idle time); closed on quit. A resolved address is remembered per host for the pool's lifetime bound (state it), so a page's subresources cost one DNS query per host. Counters shown by a `--stats` line the rigs read: connections opened/reused, handshakes, DNS queries. Target on the local rig: a page with 20 same-host subresources opens ≤ 2 connections and makes 1 DNS query.
2. **Request headers**: `Accept` per destination (document, style, image, script — the Fetch standard's values), `Accept-Language: en`, `User-Agent` unchanged; nothing else new. **Redirects**: a relative `Location` is resolved against the request URL (RFC 9110 §10.2.2; defect 6), with the existing limits; 303/307/308 method rules stated and tested.
3. **Duplicate fetches**: one fetch per distinct picture URL per page load (in-flight and finished requests shared), honouring `fetch::policy` freshness for repeat visits within a session (memory cache with a stated byte bound; no disk cache).
4. **Background pictures** (defect 3): nav fetches `Rendered.bg_urls` (same checks as `<img>`: scheme, mixed content rule, size limits) and appends the decoded pictures in the order render expects; missing or failed ones are transparent. `image-set()` not needed.
5. **Stylesheet media** (defect 8): `<link media>`, `<style media>` and `@import … media` evaluated with css's media evaluation against the window (screen, width); print sheets are not applied. **`light-dark()`** (defect 13) in css: light scheme always.
6. **Pictures on big pages** (defect 14): `keep_picture` keeps pictures in document order up to the pixel budget and decodes the rest on scroll into view or leaves them as sized boxes with alt text (say which); the budget is stated; a page never loses all its pictures because one is large. `.ico` favicons (ICO with PNG or BMP entries) for the tab and chrome.
7. **Save path**: browse/web's short-write save bug (the pattern wave 67 fixed in gweb with `write_all_at`).
8. **Desktop**: the F5 window uses the same pools and gets what item 4–6 give; nothing else.
9. Rigs: `tests/gweb.py` and `tests/keep.py` extended (connection/DNS counts from the local servers' own logs, br pages, relative redirects, background pictures pixel-checked, media sheets); tests/realweb reproductions for defects 3, 6, 8, 13, 14 pass. No requests to internet sites in this wave.

## integrate: five waves in one tree (any crate, smallest edits; branch `integrate`) — wave 74

Waves 67 (`interact`), 68 (`tlskeep`), 70 (`paint`) are merged on master; 72 (`hn`) and 71 (`scriptweb`) are not. Each passed alone; together they do not yet. Make one tree with all five that passes everything, changing no theorem's wording except where two waves restated the same one (then state the combined wording).

1. `git merge hn`: conflicts with `paint` in `boxes/src/deco.rt` (both added the file: paint's decorated painter, hn's `gap_frag` — keep both, rename hn's part to its own file if cleaner), `boxes/src/paint.rt`, `render/proofs/Invariants.antt`, both READMEs, RATTLE_NOTES. hn's underline gaps must work in paint's `display_list_x`/`paint_list_x` path as well as the old one; hn's hints sheet and paint's decorations both reach `page_sheets`/items. Then `git merge scriptweb` (script, dom; expected clean apart from RATTLE_NOTES).
2. `tests/gweb.py` on master fails at "dump focus: the field focused by a click (… an empty field shows no caret)" since paint (an empty text field now holds one U+00A0 so it is a line high) met interact (field focus and caret). Decide what is right (a focused empty field should show its caret at the field's start, as browsers do), make gweb, the desktop window and the rig's model agree, and say what changed.
3. `tests/all.sh` `smp4_multi`: its text `60 turns (forced by the timer` spans two console writes, so another CPU's output can land between them (seen: `hello from preempt: build/hello.elf60`); match one write. Separately, **a rare hang**: with the nucleus of wave 67 (mouse wheel: the IntelliMouse knock in `devices_init`, `mouse_byte`) `smp4_multi` timed out 2 times in ~310 runs with `preempt.elf` never finishing (hello, memory, threads done), 0 in 30 runs with the nucleus before it — not enough to blame the change. Reproduce if you can (the stock `tests/run.sh` loop reproduced it at ~1 in 30 while other work ran on the host; a variant with a QEMU monitor socket did not in 220 runs), capture CPU/LAPIC/PIC state at the hang, find the cause in the nucleus (suspects: a byte left in the i8042 output buffer with its interrupt latched before the PIC is initialised; an interrupt arriving between `devices_init` and the PIC remap on the old vectors; the LAPIC timer on one CPU never armed or its EOI skipped; a lost wake-up in `kick`/`schedule`; the spurious vector path) and fix it there, with the reasoning written in the nucleus README. If it cannot be reproduced in 300 runs, say so, and review those paths by reading.
4. The HN picture: with everything merged, load the saved capture (`/tmp/claude-1000/s/640752285673/scratchpad/hn/cap/`, `page/`; served by a local test server as wave 72 did — **no request to the real site**) in the desktop's F5 window arranged as in `/tmp/claude-1000/s/640752285673/scratchpad/hn/desktop-hn.png`, and report every visible difference from that picture in the window's page area and chrome. Save it as `…/scratchpad/integrate/desktop-hn-merged.png`.
5. `tools/rbuild build //...`, `tools/rbuild test //...`, and a full `make test` green on the final commit (nothing else is using the QEMU lock now).

## scriptlang: what real scripts still trip on (crates `system/script`, `system/dom` for item 5, branch `scriptlang`) — wave 75

Left by wave 71. Contracts only get stronger; corpus against node as before.

1. **Class expressions** (`var C = class {}`, `{ K: class extends B {} }`, named class expressions, classes as arguments), **class fields** (public, private `#x`, static, static blocks, computed names) and accessors/static methods where missing.
2. **Built-in prototypes accept new properties** (`Array.prototype.x = …`, `String.prototype.y`, `Object.defineProperty(Element.prototype, …)` for host prototypes if cheap): polyfills that extend them work; existing built-ins can be overwritten where the standard says writable/configurable.
3. **`Symbol.iterator` and friends as real properties** of arrays, strings, `arguments`, Map, Set, typed results (`arr[Symbol.iterator]()`, user iterables already work); `Symbol.asyncIterator`, `Symbol.toStringTag`, `Symbol.hasInstance`, `Symbol.toPrimitive` where missing.
4. **`eval` and `new Function` of a string** run in global scope (indirect eval semantics; direct eval's local scope stated as missing). Wave 71 found programs live in `Engine` outside `St`: find a design that keeps nav's proof (for example a queue of programs added between steps, with the call suspended like an await), or state precisely why not and keep the refusal. **BigInt**: literals, arithmetic, comparisons, `BigInt()`/`asIntN`/`asUintN`, mixing errors — spec'd against a ℤ model if it comes cheaply, else tested.
5. **Memory**: a free list so collected cells are reused (theorem: a reused cell was unreachable at the collection that freed it), strings collected, and **dom collects**: listeners, timers, pending fetches, node wrappers passed as extra roots at safe points; the engine heap bound per page stated; a page that allocates in a loop for a long time (animation timer churn rig) stays under the bound. Number-to-text: a fast path for integers and short decimals in front of `float::print`, proved equal to `specs.num_text` on its domain.
6. Proxy `has`/`deleteProperty`/`ownKeys`/`construct` traps and properties added later, if the object model allows it without slowing ordinary property access; else say why.
7. Corpus additions per item, mutation checks, README; timings table before/after for the wave 71 benchmarks plus a string-building one.
