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
