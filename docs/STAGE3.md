# Stage 3 and 4 interfaces

## Device ABI (nucleus side)

Verified code can't run privileged instructions, so devices appear as files. The nucleus owns the
transport (PCI, virtqueues, interrupts); Rattle code owns everything above bytes. Paths are opened
with `openat(AT_FDCWD, path, flags)`; anything else is `ENOENT`.

- **fd 0, console in**: `read` blocks until at least one byte has arrived on the serial port, then
  returns what is buffered, up to the count. Raw bytes: no echo, no line editing. fds 1 and 2 stay
  serial out.
- **`/disk`**: the first virtio block device, presented as a regular file of fixed size. `pread64`,
  `pwrite64` (and whichever of `read`/`write`/`lseek`/`preadv`/`pwritev` Rattle's std uses for
  files) work at any byte offset and length; `fstat` gives `S_IFREG` and the size; `fsync`/
  `fdatasync` return after the device has acknowledged all earlier writes; a write past the end is
  `ENOSPC`, a read past the end returns 0.
- **`/net`**: the first virtio network device. One `read` returns exactly one received Ethernet
  frame (without virtio header; blocks until one arrives; `EMSGSIZE`-free: a frame longer than the
  buffer is truncated). One `write` sends one frame.
- **`/net.mac`**: reads as the 6-byte hardware address.
- **`/random`** (added for `trust`, see `docs/STAGE5.md`): read-only; each read returns the bytes
  asked for, from RDRAND.
- `close` works on all of these. No other paths, no directories.

QEMU devices: `-drive file=build/disk.img,format=raw,if=none,id=d0 -device
virtio-blk-pci,drive=d0,disable-modern=on` and `-netdev user,id=n0 -device
virtio-net-pci,netdev=n0,disable-modern=on`.

## net: packet formats (Rattle crate `system/net`)

Pure, `#[total]` parsers and writers over byte slices, each proved against a spec over `List ℕ`.
No sockets and no I/O in this crate.

- `checksum(data: &[u8]) -> u16`: the Internet checksum (RFC 1071) against a direct spec.
- For each of Ethernet II, ARP (IPv4 over Ethernet), IPv4 (no options accepted on input, none
  written), ICMP echo, UDP: a `struct` for the header, `parse(&[u8]) -> Option<(Header, &[u8])>`
  and `write(&Header, payload: &[u8], out: &mut Vec<u8>)`.
- Contracts: `parse` equals the spec parser; **round trip** `parse (write h p) ≡ Some (h, p)` for
  every header meeting its stated validity predicate; **no over-read**: `parse` returns `None` on any
  input shorter than the header says; IPv4 and ICMP `parse` accept only a correct checksum and
  `write` produces one; IPv4 `parse` rejects a total length larger than the buffer and returns the
  payload cut to the total length.
- Then, if time allows: a `respond(frame: &[u8], me: &Identity, out: &mut Vec<u8>) -> bool` that
  answers ARP requests for our address and ICMP echo requests, with the contract that any reply is
  a well-formed frame addressed to the sender, and that it never replies to a frame not addressed
  to us or to broadcast. TCP is a later crate.

## shell: command language (Rattle crate `system/shell`)

Pure and `#[total]`; the I/O loop comes with the system image.

- `LineEditor`: fed one input byte at a time, handles printable bytes, backspace (0x08 and 0x7f)
  and newline; yields the bytes to echo and, at newline, the finished line. Contract: the line is
  the spec's fold of the bytes fed; it never exceeds a fixed capacity; echo is exactly what a
  terminal needs to show the line.
- `parse(line: &[u8]) -> Result<Command, ParseError>`: words separated by spaces, double quotes
  with `\"` and `\\` escapes. Commands: `put <text>`, `get <hex hash>`, `root`, `set-root <hex
  hash>`, `help`, `halt`. Contract: equals the spec parser; `parse (print c) ≡ Ok c` for every
  valid command; hex decoding and encoding are inverse on 32-byte values.
- `execute(cmd: Command, store: &mut Store, out: &mut Vec<u8>) -> Outcome` using the `store`
  crate: contract ties the store's model change and the output bytes to the command (for example
  `get h` prints the object exactly when the model has it).
