# netd: answers ARP and ping on the nucleus's network card

A `rattle_binary` that reads our hardware address from `/net.mac`, takes 10.0.2.15 as our IPv4
address, and then loops: read one frame from `/net`, pass it to `net::respond`, and write the reply
frame if there is one. Given a decimal number as its first argument, it stops after that many frames;
otherwise it runs for ever. It prints `netd: answering for 10.0.2.15 at MAC` once it is ready.

```
tools/rbuild build //netd/... //net        # the verdict
tools/rbuild fetch //netd:netd build/netd.elf
make test                                   # includes tests/netd.py
```

## What the verdict covers

`step` (`src/main.rt`) handles one frame. Its contract is about the system calls it makes, stated with
std's `Reads`/`Writes` records and `net`'s `specs.respond` (`specs/Lib.antt`):

```rattle
fn step(net: u32, me: &Identity) -> Result<bool, Errno>
    always io { specs.Own (specs.Stepping net me.now io.old) io.log }
    ensures io { specs.Stepped net me.now io.old io.new result }
```

- `ReadsFrame net before after`: since `before`, exactly one `read(net, _, 2048)` call.
- `Ignored`: a `ReadsFrame` whose bytes (`bytes_read`, what the call returned) get no reply:
  `respond me (bytes_read call) ≡ None`.
- `Answered`: a `ReadsFrame`, then exactly one `write(net, reply)` call whose buffer is `reply`,
  where `respond me (bytes_read call) ≡ Some reply`.
- `always`: after each of its calls, the calls so far are a `ReadsFrame` or `Answered`. So `step`
  never makes any other call, and any write it makes carries exactly the spec's reply to the frame
  it read.
- `ensures`: `Ok true` means `Answered`; `Ok false` means `Ignored`, which also says nothing was
  written; an `Err` means the calls are still one of the two shapes (the read failed, or the write did).

The proof (`proofs/Lib.antt`, `proofs/Step.antt`) uses `respond`'s `spec` clause and
`net`'s `Lemmas.Shapes`. There are no axioms, no `unproved` modules, and every index and arithmetic
operation in the crate, `main` included, is proved in bounds.

Mutation check: making `step` write the received frame back when `respond` returns false makes the
build refuse. The new write's `always` goal asks for `Answered` with `respond … ≡ None`, which is false,
and neither the tactic nor the old proof can close it.

## What is only tested, or assumed

- `main` has only `always io { ⊤ }`. Rattle does not let an `#[unconfined]` function call one with
  `io` clauses, so `main` has `io` clauses too, but they claim nothing about the whole program's
  calls. The claim that `main` only reads frames and writes their replies is not proved. `main` is
  short: it parses the argument, opens `/net.mac` and `/net` with raw `openat`, reads 6 bytes,
  prints a line, and calls `step` in a loop. A failed `step` prints a message and the loop goes on.
- The contract is about the requests `step` makes: the `write`'s buffer is the reply. Whether the
  nucleus puts those bytes on the wire, and whether a `read` gives one whole received frame, is the
  nucleus's job (unverified C), checked only by `tests/netd.py`. The contract also doesn't say the
  write sent all of its bytes. `/net` sends a whole frame or fails, and `step` does not retry.
- That `net`'s specs (`specs.respond`, the formats) say what the RFCs say: see `system/net/README.md`.
  `tests/netd.py` checks the replies on the nucleus against an independent Python implementation.
- Frames longer than 2048 bytes would be cut to the buffer, but the nucleus's receive buffers are 2 KiB
  anyway, and Ethernet frames are at most 1514 bytes.

## Tested on the nucleus

`tests/netd.py` boots the nucleus in QEMU (TCG, `-m 256M`, under `timeout`) with the virtio-net card
on a `dgram` netdev bound to 127.0.0.1. Each UDP datagram is one Ethernet frame. The script sends six
frames: an ARP request for 10.0.2.15, an echo request to it with a 64-byte payload, an echo request
to another MAC, an ARP request for 10.0.2.99, an echo request with a bad ICMP checksum, and a UDP
datagram. It checks that only the first two are answered, and that each reply is byte for byte the
one its own implementation builds. The nucleus passes no command-line arguments (argv is just the
multiboot module's string, as one argument), so on the nucleus netd runs for ever and the script stops
QEMU itself.
