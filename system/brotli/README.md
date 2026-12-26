# brotli: the Brotli decompressor (RFC 7932)

A pure crate that decompresses Brotli streams: every part of RFC 7932, meaning the stream header,
uncompressed, metadata and empty meta-blocks, simple and complex prefix codes, block types and
switches for all three categories, the four context modes and context maps (zero-run coding and
the inverse move-to-front transform), NPOSTFIX/NDIRECT distance codes, the last-distance ring,
and static dictionary references with all 121 transforms. It does no I/O. The crate is
`#![total]`: every function ends on every input and cannot panic, and every index is proved in
bounds. There is no `unsafe`, no axiom and no unproved item.

`tools/rbuild build //brotli/...` proves everything (it also builds `brotli_demo`).
`tools/rbuild test //brotli:all` runs 7 tests (109 assertions).

## API

```rattle
pub fn decode(b: &[u8], lim: usize) -> Option<Vec<u8>>   // the stream's output, at most lim bytes

// parts, public for other crates' proofs and tests
pub fn bits::rd(b: &[u8], p: usize, n: usize) -> Option<(usize, usize)>  // n bits from bit p, next bit
pub fn bits::to_byte(b: &[u8], p: usize) -> Option<usize>             // the next byte boundary, if padding is 0
pub fn prefix::prefix(b: &[u8], p: usize, a: usize) -> Option<(Huffman, usize)>  // a prefix code of alphabet a
pub struct Huffman { .. }                                            // contracts see it as (alphabet, lengths)
```

- `decode` gives `None` for any malformed stream, for output past `lim`, and for input of 2^32
  bytes or more. Bytes after the last meta-block are not read. Nonzero padding bits are refused,
  as RFC 7932 requires (9.1, 9.2), and so are a reserved bit that is set, a nibble count with a
  final nibble of 0, and a distance that goes past the start of the output and also past the
  dictionary.
- The window is 2^WBITS - 16 bytes. The decoder keeps the whole output, so the window only
  decides when a distance refers to the dictionary.

## What is proved

The specs are in `specs/`, one file per part, and each quotes the RFC section it follows:
`Bits` (bit reader, the window), `Prefix` (prefix codes, 3.4 and 3.5), `Meta` (meta-block
header, block counts, context maps, 9.2), `Dict` (dictionary words and the transforms, 8 and
Appendix B), `Command` (commands, literal contexts, distances, 4 to 7, 9.3) and `Stream` (the
stream, 9.1). The model of a `Huffman` is its alphabet size and code lengths, decoded canonically
the way `flate`'s spec decodes them.

The code equals its spec. Every function's `value` clause (or its only `ensures`) says
`result ≡ specs.<same name> ...`, so the code gives `Some d` exactly when the spec does, with the
same `d`. The main theorems:

- `decode`: `result ≡ specs.decode lim b` (Stream.antt). This is totality plus equality: the
  spec is a total function, and every loop in the code is a `run step fuel state` loop that is
  proved to equal the spec's `run` (invariants in `proofs/Invariants.antt`).
- **Output bound** (`decode`, clause `limited`): `result ≡ Some d → length d ≤ lim`. Every
  step that writes output carries the same clause (`uncompressed`, `body`, `mb_step`,
  `blocks`, `copy`, `place`, `dict_ref`, `lits`, `cmds`, `compressed`).
- Prefix codes (`prefix`, `simple`, `complex`, `cl_lens`, `sl_lens`, `repeat`, and
  `Huffman::decode`): equal to Prefix.antt. That spec includes the RFC's checks: simple codes
  with distinct symbols below the alphabet size; the code length code's sum of 32 >> length
  equal to 32, unless it has a single length; repeat codes 16 and 17 with the counts of a
  repeated repeat; and the sum of 32768 >> length equal to 32768.
- Meta-block header (`header`, `blk`, `bcount`, `cmap`, `imtf`, `trees`): equal to Meta.antt.
- Commands (`cmd_step`, `cmds`, `ctx`, `dist_code`, `distance`, `place`, `copy`): equal to
  Command.antt, including the ring of the last four distances (not pushed for distance code 0
  or for dictionary references), the implicit distance code 0, and the context modes with the
  RFC's lookup tables (`lut0`, `lut1`, `lut2` in the spec, `LUT0..2` in the code).
- Dictionary and transforms (`dbyte`, `dword`, `transform`, `upall`, `upper1`, `dict_ref`):
  equal to Dict.antt. The spec's dictionary is the code's constant arrays (`D0..D12`, one per
  word length 4..24), so this proves the transforms and the word indexing (NDBITS, DOFFSET), not
  the bytes of the dictionary itself (see below).

Mutation checks (each made the build fail; each was undone by a reverse edit):
- `ctx`: `p1 % 64` changed to `p1 % 63` in the code. The build failed: `cmd-ctx` returns.
- `upper1`: `c ^ 32` changed to `c ^ 33`. The build failed: `xform-upper1` returns.
- `front` (move-to-front): it pushed `l[0]` instead of `l[i]`. The build failed: `meta-front`
  returns.
- Output bound: the limit test of `uncompressed` was changed to `lim + 1`, in the code and in
  the spec alike, so that `value` still holds. The build failed on clause `limited` alone
  (`stream-uncompressed` returns-...-clause-limited).
- Tests: changing an expected output (`hello` to `hellp`) made `hand_streams` fail.

## The static dictionary

`src/dict.rt` holds the 122,784-byte dictionary, written by `gen/gen_dict.py`. No download was
used. The script reads the dictionary from this machine's
`/usr/lib/x86_64-linux-gnu/libbrotlicommon.so.1` (Debian's libbrotli1, the reference library)
through its exported `BrotliGetDictionary()` with ctypes. It reads the 121 transforms of
Appendix B the same way, through `BrotliGetTransforms()`. It then checks the RFC's CRC-32,
0x5136CB04 (Appendix A), and refuses to write anything if the CRC differs. The SHA-256 of the
dictionary is 20e42eb1b511c21806d4d227d07e5dd06877d8ce7b3a817f378f313653f35c70. The same bytes
are present in `/usr/bin/node`. The unit test `dictionary_crc` computes the CRC-32 of `D0..D12`
again inside the crate and expects 1362545412 (0x5136CB04).

## What is tested

- `tests.rt`: hand-assembled streams: an uncompressed `hello`; a refused nonzero padding bit; a
  refused 5-nibble MLEN with a final nibble of 0; a refused reserved WBITS; literals, a copy, and
  dictionary word 7 of length 5 through transforms 0, 9, 44 and 3 (`black`, `Black`, `BLACK`,
  `lack`). Also the output limit, for a compressed and an uncompressed stream decoded at their
  exact length and at one byte short, and the dictionary's CRC.
- `vectors_tests.rt` (`gen/vectors.py`): 48 streams of the reference encoder (node's zlib),
  covering qualities 0 to 11, windows 10 to 24 and the three modes. The inputs are up to 1.2 KB
  of random bytes, a 4-letter alphabet, English words, HTML, one repeated byte, UTF-8, binary
  and JavaScript. Each stream is checked by output length and FNV-1a hash. Also 40 streams of
  `gen/enc.py`, a random writer built from the RFC independently of the decoder. Those streams
  use what the reference encoder rarely or never uses: block switches in all three categories,
  all context modes, context maps with zero runs and move-to-front, NPOSTFIX/NDIRECT, every
  distance code kind, the dictionary with any transform, simple codes of 1 to 4 symbols with
  both tree shapes, and metadata and empty meta-blocks.
- `gen/model.py` transliterates the specs into Python. `gen/check_enc.py` decoded 20,000
  `enc.py` streams: node and the model each gave the intended output every time.
- Fuzzing, `gen/fuzz.py` with `brotli_demo` against node and the model (seed 2, 100,000
  cases): 25,000 valid `enc.py` streams (all accepted, 4.8 MB of output); 25,000 mutated
  `enc.py` streams (3,889 accepted, 21,111 refused); 25,000 mutated reference streams (1,697
  accepted, 23,303 refused); 25,000 random byte strings (894 accepted, 24,106 refused). There
  were 0 crashes and 0 disagreements: in every case, the demo, node and the model gave the same
  bytes or all refused.
- `brotli_demo` decoded all 60 node vectors.

## Not established

- The bytes of the dictionary are proved equal to the spec's constants only because they *are*
  those constants. Their correctness rests on the CRC-32 check and the tests.
- The fuel of the command loop (`cmds`: MLEN + 8·(input length) + 1 commands) and of the
  meta-block loop (8·(input length) + 1) is argued in the specs, not proved. Every command
  outputs a byte or reads a bit, except a dictionary reference with an empty transform result
  read with zero-bit codes. A stream that needed more steps than the fuel would be refused even
  if the RFC accepted it. Node and the tests never hit this.
- `dict_ref`'s check that a word index lies inside the dictionary is in the spec and the code,
  but no proof shows that it never fails for indices the RFC allows.
- Performance: the decoder keeps the whole output in one `Vec` and checks every step. It is
  meant to be correct and bounded, not fast.

## Demo

`brotli_demo` (in `demo/`, a Linux binary) decodes standard input (at most 16 MiB) to standard
output (at most 64 MiB). Exit 0: decoded. Exit 1: invalid, or too much output. Exit 2: an I/O
error or too much input. Example: `tools/rbuild fetch //brotli/demo:brotli_demo /tmp/bd`, then
`node -e "process.stdout.write(require('zlib').brotliCompressSync('hello'))" | /tmp/bd`.
