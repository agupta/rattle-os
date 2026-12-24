# flate: DEFLATE, zlib and gzip

A pure crate that decompresses: raw DEFLATE (RFC 1951: stored, fixed-code and dynamic-code
blocks), zlib (RFC 1950, Adler-32 checked) and gzip (RFC 1952, one member, CRC-32 and ISIZE
checked). It does no I/O. The crate is `#![total]`: every function ends on every input and cannot
panic; every index is proved in bounds. No `unsafe`, axioms or unproved items.

`tools/rbuild build //flate/...` proves everything. `tools/rbuild test //flate:all` runs 13 tests.

## API

```rattle
pub struct St { pub pos: usize, pub out: Vec<u8> }   // position in bits, output so far

pub fn inflate(b: &[u8], lim: usize) -> Option<Vec<u8>>        // raw DEFLATE from byte 0
pub fn inflate_at(b: &[u8], p: usize, lim: usize) -> Option<St> // raw DEFLATE from bit p; where it ended
pub fn zlib(b: &[u8], lim: usize) -> Option<Vec<u8>>
pub fn gzip(b: &[u8], lim: usize) -> Option<Vec<u8>>
pub fn adler32(data: &[u8]) -> u32
pub fn crc32(data: &[u8]) -> u32

// the parts, public for other crates' proofs and tests
pub fn bits::bit(b: &[u8], p: usize) -> usize                // bit p, least significant bit of each byte first
pub fn bits::bits(b: &[u8], p: usize, n: usize) -> usize     // n ≤ 16 bits from bit p, first bit lowest
pub struct Huffman { .. }                                    // contracts see it as its code lengths
impl Huffman {
    pub fn new(lens: &[u8]) -> Option<Huffman>               // None if over-subscribed
    pub fn decode(&self, b: &[u8], p: usize) -> Option<(usize, usize)>   // (symbol, next bit)
}
```

- `lim` is the most output allowed. Output that would pass it makes the whole call `None`.
- Input of 2^32 bytes or more is refused (`None`); so is anything malformed. `inflate` and
  `inflate_at` do not look at bytes after the last block; `zlib` and `gzip` refuse any byte after
  the trailer (gzip: a second member is refused, not read).
- zlib: CM must be 8, CINFO at most 7, the FCHECK test must hold, and FDICT must be clear (no
  preset dictionary is known here). gzip: the reserved FLG bits must be clear; FEXTRA, FNAME,
  FCOMMENT are skipped; FHCRC, when present, is checked.
- Huffman codes: an over-subscribed set of lengths is refused (as zlib does); an incomplete one is
  allowed (RFC 1951 allows a distance code of one code, and zlib allows incomplete codes), and a
  bit pattern with no code is a decoding error.

## What is proved

Specs are in `specs/` (one file per part, each quoting the RFC it follows), lemmas in `lemmas/`
(importable as `Rattle.flate.specs.Lemmas.*`). Each function's clause `value` (or its only
`ensures`) says `result ≡ specs.<same name> ...`: the code is proved *equal* to its spec, so both
directions hold: the code gives `Some d` exactly when the spec does, with the same `d`.

**Bit reader** (`specs/Bits.antt`). `bit`/`bits`: `specs.bit b p = (byte p/8) / 2^(p%8) % 2`
(RFC 1951 3.1.1, least significant bit first) and `specs.bits b p n = Σ_{i<n} bit b (p+i) · 2^i`
(fields packed starting with their least significant bit). Clause `small`: `bits < 2^n`.

**Canonical Huffman codes** (`specs/Huffman.antt`, RFC 1951 3.2.2). The spec does not decode with
tables: `bl_count`, `next_code` and `code_of` are the RFC's three steps transliterated; a symbol
of length `l` with code `c` is the first symbol of that length whose `code_of` is `c`
(`sym_with`); `specs.decode lens b p` reads 1, 2, ... 15 bits most significant first
(`code_bits`, the RFC's "Huffman codes are packed starting with the most significant bit") and
stops at the first length that has a symbol for those bits. `prefix_ok` is the Kraft test.
- `Huffman::new`: `result ≡ cond (specs.prefix_ok lens) (Some lens) None` (the model of a
  `Huffman` is its list of lengths). Its invariant (fields `counted`, `ordered`) ties the tables
  `count` and `symbol` to `specs.counts` and `specs.sorted` (symbols sorted by length, then value).
- `Huffman::decode` (puff's table-driven loop over `count`/`symbol`): `result ≡ specs.decode
  self b p`, through the lemmas `decode-hit`, `decode-miss` (`lemmas/Huffman.antt`), which show
  that the index arithmetic over `count` and `symbol` finds exactly the canonical symbol
  (`find-upto-is`, `sym-with-is`, `sorted-at`); clause `within`: the next bit is in the input.

**DEFLATE** (`specs/Inflate.antt`, RFC 1951 3.2.3 to 3.2.7): blocks (BFINAL, BTYPE), stored blocks
(LEN, NLEN one's complement, byte aligned), the fixed codes of 3.2.6, dynamic code lengths (the
code-length code in its permuted order, repeats 16/17/18, a repeat of 16 needing a previous
length, HLIT ≤ 286 checked), length and distance symbols with their extra bits (tables of 3.2.5;
symbols 286, 287 and distance codes 30, 31 refused), and the LZ77 copy that may overlap its own
output (`specs.copy`, one byte at a time). A distance past the start of the output is refused.
- `inflate`: `result ≡ specs.inflate lim b`; `inflate_at`: `result ≡ specs.inflate_at lim b p`,
  likewise every step (`sym_step`, `symbols`, `stored`, `fixed`, `dynamic`, `lengths`, `block`,
  `block_step`).
- **Output limit**, clause `limited` of `inflate`, `inflate_at`, `zlib`, `gzip`:
  `result ≡ Some d → length d ≤ lim`, carried through every step by the same clause. Checked by
  a mutation that changes the limit test in both the code and the spec the same way: the build
  then fails on `limited` alone.
- Clause `within` everywhere: positions stay inside the input.

**Checksums** (`specs/Check.antt`).
- `adler32`: `result ≡ specs.adler32 data`, where the spec is the RFC 1950 definition as sums:
  `A = 1 + Σ D_i`, `B = Σ_k A_k = n + Σ (n-i+1) D_i`, both mod 65521, `B · 65536 + A`. The code
  reduces mod 65521 after every byte; lemmas `adler-step`, `mul-mod-in` show that equals the sums.
- `crc32`: `result ≡ specs.crc32 data`. The spec is the shift register of RFC 1952 section 8 bit
  by bit (`crc_bit`: shift right, XOR 0xEDB88320 when the outgoing bit differs from the data bit;
  initial all ones, final complement). The code is that loop, per byte.

**Containers** (`specs/Container.antt`). `zlib`: `result ≡ specs.zlib lim b`; `gzip`:
`result ≡ specs.gzip lim b` (header fields, optional parts, then DEFLATE from the next byte, then
the trailer at the next byte boundary and nothing after it).

## Only tested

- That the specs mean what the RFCs mean: `gen/model.py` is a transliteration of the spec into
  Python; it agrees with Python's zlib on every test stream and on 400 randomly bit-flipped zlib
  streams (each accepted by both with the same output, or refused by both). The generated tests
  (`gen/gen_tests.py`, `gen/gen_containers.py`, outputs in `src/*_tests.rt`) run the Rattle code
  on streams from Python's zlib at levels 0 to 9 and with the strategies Z_FIXED,
  Z_HUFFMAN_ONLY and Z_RLE, a 100000-byte stream, empty and one-byte streams, 58 corrupted raw streams, gzip files
  with every optional header part, broken zlib and gzip containers, the limit one below and at
  the output's length, and the known checksums (Adler-32 of "Wikipedia" is 0x11E60398; CRC-32 of
  "123456789" is 0xCBF43926).
- RFC 1951 3.2.2's own example (lengths 3,3,3,3,3,2,4,4) decodes to its listed codes.

## Not established

- **Fuel**: each loop of the spec (`run`) has fuel (blocks and symbols: 8 · length + 1 steps; code
  lengths likewise). It is not proved that the fuel never runs out on a valid stream (each
  block and symbol consumes at least one bit, so it should not), so "a valid stream decodes" is
  only as strong as that argument; the code and spec agree either way.
- The CRC-32 spec is the RFC's bitwise register, not polynomial division over GF(2); that the
  two agree is not proved here (it is the standard reflected form, and it is tested against the
  check value and zlib).
- No compressor, no preset dictionaries, no multi-member gzip.
- Speed: one bit at a time, a table walk per symbol (puff's method); fine for files of a few
  hundred kilobytes, not tuned.
