# net: packet formats

Pure, `#[total]` parsers and writers for Ethernet II, ARP (IPv4 over Ethernet), IPv4 (no options),
UDP and ICMP echo, the Internet checksum, and `respond`, which answers ARP requests and pings. No
sockets and no I/O. Every function is proved against a spec over lists of bytes in `specs/`.

```rattle
pub fn checksum(data: &[u8]) -> u16
pub struct EthHeader { pub dst: [u8; 6], pub src: [u8; 6], pub ethertype: u16 }
pub struct ArpPacket { pub op: u16, pub sha: [u8; 6], pub spa: [u8; 4], pub tha: [u8; 6], pub tpa: [u8; 4] }
pub struct Ipv4Header { pub tos: u8, pub ident: u16, pub flags_fragment: u16, pub ttl: u8,
                        pub protocol: u8, pub src: [u8; 4], pub dst: [u8; 4] }
pub struct UdpHeader { pub src_port: u16, pub dst_port: u16 }
pub struct IcmpEcho { pub request: bool, pub ident: u16, pub seq: u16 }
pub struct Identity { pub mac: [u8; 6], pub ip: [u8; 4] }
// for X in ethernet, arp, ipv4, udp, icmp (the header type as above):
pub fn X::parse(b: &[u8]) -> Option<(Header, &[u8])>
pub fn X::write(h: &Header, payload: &[u8], out: &mut Vec<u8>)
pub fn respond(frame: &[u8], me: &Identity, out: &mut Vec<u8>) -> bool
```

Fields that are derived from the rest are not in the header structs: IPv4's version, header length,
total length and checksum; UDP's length and checksum; ICMP's type, code and checksum (`request`
says echo request, type 8, or reply, type 0); ARP's hardware and protocol types and lengths.
`write` computes them and `parse` checks them, so the round trip is exact for every header value.

`tools/rbuild build //net` proves all of it, with no axioms; `tools/rbuild test //net:all` runs the
test vectors in `src/tests.rt`.

## What is proved

Contracts are in `src/`, the definitions they use in `specs/`, the theorems in `lemmas/` (which other
crates can import as `Rattle.net.specs.Lemmas.*`).

- **Checksum** (`src/checksum.rt`): `result ≡ specs.checksum data.now`. `specs/Checksum.antt`
  defines it as RFC 1071 does: the big-endian 16-bit words summed as plain numbers, an odd last byte
  padded with zero (`word_sum`), the carries folded back in until the sum fits 16 bits
  (`fold_carries`, RFC 1071 section 4.1), and the 16-bit complement. The code instead adds one word
  at a time with end-around carry; `lemmas/Ones.antt` proves the two agree through the closed form
  `reduce`. `checksum-fills` there proves that filling a 16-bit field at an even offset with the
  checksum of the bytes with that field zero makes the checksum of the whole 0.
- **Each format** (`specs/Formats.antt`: `eth_parse`/`eth_write`, `arp_*`, `ipv4_*`, `udp_*`,
  `icmp_*`):
  - `parse` equals the spec parser: `specs.view result ≡ specs.X_parse b.now` (`view` reads the
    borrowed payload as its list).
  - `write`: `out.new ≡ out.old ++ specs.X_write h.now payload.now`.
  - Round trip, as `write`'s clause `round_trip`:
    `specs.X_parse (drop (length out.old) out.new) ≡ Some (h.now, payload.now)`. The theorem on the
    specs is `X-round-trip : (h) (p) → XOk h … → X_parse (X_write h p) ≡ Some (h, p)` in
    `lemmas/X.antt`, where `XOk` asks only what the field types already give (array lengths,
    integer ranges) and, for IPv4 and UDP, that the payload fits the 16-bit length field, which
    `write` `requires`.
  - No over-read: clause `short` on every `parse` (`length b.now < N → result ≡ None`, N = 14, 28,
    20, 8, 8), and `truncated` on IPv4 and UDP (a buffer shorter than the length field gives
    `None`). Beyond that, every index and slice in the crate is proved in bounds.
  - IPv4 and ICMP accept only a correct checksum (clause `checked`: a `Some` result implies the
    checksum of the 20 header bytes, or of the whole ICMP message, is 0) and `write` produces one
    (part of the round trip). IPv4 rejects a version/header-length byte other than 0x45 (so no
    options), a total length below 20 or above the buffer, and returns the payload cut to the total
    length. UDP rejects a length below 8 or above the buffer and cuts the payload to it. ICMP
    accepts types 0 and 8 with code 0 only.
- **respond** (`src/respond.rt`, `specs/Respond.antt`, `lemmas/Answers.antt`):
  - `spec`: `specs.Outcome (specs.respond me.now frame.now) out.old out.new result`: either the
    spec gives no reply, `result` is false and `out` is unchanged, or it gives `r`, `result` is
    true and `out.new ≡ out.old ++ r`. `specs.respond` answers an ARP request (operation 1) whose
    target protocol address is ours, and an ICMP echo request in an IPv4 packet to our address,
    in a frame sent to our hardware address or to broadcast.
  - `addressed`: `result ≡ true → (take 6 frame.now ≡ me.now.mac) ⊎ (take 6 frame.now ≡ specs.broadcast)`.
  - `replies`: `result ≡ true → specs.Reply me.now frame.now (drop (length out.old) out.new)`.
    `Reply` says the frame parses, the reply parses as an Ethernet frame with header
    `eth_reply me e e.ethertype` (destination: the frame's source; source: our address), and its
    payload parses as the ARP reply `arp_reply me a` to an ARP request `a` for our address (target
    addresses: the requester's), or as an IPv4 packet with header `ip_reply me ip` (destination:
    the request's source) whose payload parses as `echo_reply echo` with the request's identifier,
    sequence number and data. It is proved from the round-trip theorems.

## What is assumed

- The trusted base of any Rattle verdict: the compiler, AnTT, the x86-64 model and the library's
  contracts (`rattle/docs/THREAT_MODEL.md`).
- That the specs say what the RFCs say: `specs/Checksum.antt` (RFC 1071), `specs/Formats.antt`
  (Ethernet II's layout, RFC 826, RFC 791, RFC 768, RFC 792), and that `eth_reply`, `arp_reply`,
  `ip_reply` and `echo_reply` in `specs/Respond.antt` are the right replies. They are short and
  follow the documents' field order. The tests check the code, and so the specs it is proved equal
  to, against RFC 1071's worked example, the IPv4 header of Wikipedia's checksum article (b861),
  and ARP and ping frames with QEMU user networking's addresses, whose checksums and expected
  replies were computed by a separate Python implementation. The frames were built, not captured
  from a running QEMU.

## What is not proved, or not done

- UDP checksums: `write` leaves the field 0 ("no checksum" over IPv4) and `parse` ignores it, since
  the checksum covers a pseudo-header with the IP addresses, which `parse(&[u8])` doesn't have.
- IPv4 options, fragmentation and reassembly: a packet with options is rejected; the flags and
  fragment offset are reported but not acted on, so `respond` would answer a non-first fragment
  that happens to look like a complete echo request.
- `respond`'s ARP reply is 42 bytes, not padded to Ethernet's 60-byte minimum (QEMU accepts short
  frames; a device that needs padding must add it). Replies use TTL 64, identification 0 and no
  flags.
- Performance and running out of memory: the ICMP writer copies the payload once to checksum it.
