# woff: WOFF 1.0 and WOFF 2.0 web fonts to sfnt

A pure crate that turns a WOFF 1.0 file (zlib, through `flate`) or a WOFF 2.0 file (Brotli,
through `brotli`) into the sfnt (TrueType) font it holds, in a form that `font::parse` takes.
For WOFF 2.0 it reads the table directory with the known-tag indices and UIntBase128 lengths,
rebuilds glyf and loca from the transformed glyf table (the seven streams, 255UInt16, the
triplet point encoding, explicit or computed bounding boxes, composites, instructions, and the
overlap bitmap), and rebuilds a transformed hmtx. It does no I/O. The crate is `#![total]`, and
every index is proved in bounds. There is no `unsafe`, no axiom and no unproved item.

`tools/rbuild build //woff/...` proves everything and builds `woff_demo`.
`tools/rbuild test //woff:all` runs 3 tests (21 generated vectors plus hand-made cases).

## API

```rattle
pub fn decode(b: &[u8], lim: usize) -> Option<Vec<u8>>   // the sfnt, at most lim bytes
```

`decode` returns `None` for anything it does not accept:
- Input of 2^32 bytes or more; a signature other than `wOFF` or `wOF2`; a length field that is
  not the file's length; numTables of 0, or above 4096 (a limit of this crate, so that sorting
  stays cheap); a nonzero reserved field.
- WOFF 2.0 font collections (flavor `ttcf`).
- An sfnt flavor other than TrueType (0x00010000 or `true`). `font`'s `dir_ok` takes no other,
  so CFF fonts (`OTTO`) are refused.
- Two tables with the same tag.
- WOFF 1.0: a table outside the file, compLength above origLength, origLength above `lim`, or
  zlib data that is not exactly origLength bytes. Zlib data must be one complete stream with a
  correct Adler-32 and nothing after it (`flate::zlib`).
- WOFF 2.0: a malformed UIntBase128 (a leading 0x80 byte, more than 5 bytes, or a value of 2^32
  or more); a transform version that is not defined. glyf and loca accept only version 0 (the
  transform) or 3 (none). hmtx accepts 0 or 1. Every other table accepts only 0.
- WOFF 2.0: Brotli data that is not exactly the sum of the tables' lengths; glyf without loca
  or loca without glyf; one of them transformed and not the other; a transformed loca with a
  nonzero transformLength; head's indexToLocFormat different from the glyf header's
  indexFormat; no head table.
- Transformed glyf: a nonzero reserved field; optionFlags other than 0 or 1; streams past the
  table; a bbox bitmap longer than the bbox stream; a stream read past its end; numberOfContours
  other than 0, 1..32767 or -1; a contour of 0 points; more than 65535 points in a glyph; an
  absolute coordinate outside int16; an empty glyph with an explicit box; a composite without an
  explicit box; indexFormat 0 with glyf of 2^17 bytes or more.
- Transformed hmtx: flags other than 1, 2 or 3; numberOfHMetrics of 0 or above numGlyphs; a
  table length other than the one the flags imply; glyf not transformed (its glyphs' xMin is
  needed); hhea or maxp missing or too short; maxp.numGlyphs different from glyf's numGlyphs.
- An sfnt of more than `lim` bytes.

The sfnt puts the tables in ascending tag order whatever the directory order. WOFF 2.0
encoders put loca right after glyf, which `wOF2` allows. Each table starts at a 4-byte boundary
and is zero padded, and each table's checksum is computed again. head's checkSumAdjustment is
left as the file has it. WOFF 1.0 origChecksum, totalSfntSize, the metadata and private blocks
are not read. Rebuilt glyphs are written plainly: one flag byte per point (on curve, plus
OVERLAP_SIMPLE when the overlap bit is set) and 16-bit coordinate deltas. Each glyph is padded
to 4 bytes, as loca's 16-bit format needs.

## What is proved

The specs are written from the W3C recommendations: `specs/Num.antt` (big-endian numbers,
255UInt16, UIntBase128), `specs/Glyf.antt` (WOFF 2.0 5.1 to 5.3: the header, the triplet
encoding, simple and composite glyphs, loca), and `specs/Woff.antt` (the containers, WOFF 2.0
5.4 hmtx, the sorted sfnt layout, and `decode`). Every function in `src/` has a `value` clause
(or a single `ensures`) `result ≡ specs.<same name> ...`. Every loop is a `run step fuel state`
loop proved equal to the spec's `run` (`proofs/Invariants.antt`). So:

- **Code equals spec, and totality:** `decode`: `result ≡ specs.decode lim b`. The same holds
  for `woff1`, `woff2` and `glyf_rec`, and for every step function: `gheader`, `pt_step`,
  `ct_step`, `cm_step`, `simple`, `composite`, `glyph`, `glyph_step`, `u255`, `base128`,
  `w1_step`, `w2_step`, `w2_ent`, `sp_step`, `w2_glyf`, `hmtx_rec`, `hm_step`, `w2_hmtx`,
  `lst_step`, `srt_step`, `lay_step`, `ord_step` and `finish`.
- **Output bound** (clause `limited` of `decode`, `woff1`, `woff2`, `finish`):
  `result ≡ Some s → length s ≤ lim`.
- **Well-formed directory** (clause `formed` of the same four):
  `result ≡ Some s → specs.dir_ok s ≡ true × specs.order_ok s ≡ true`. `dir_ok` is `font`'s
  own `specs.dir_ok`: the flavor is TrueType, the records fit in the file, and every table lies
  inside the file with a correct checksum. That is the check `font::parse` makes first.
  `order_ok` says the tags are strictly ascending and every table offset is a multiple of 4.
  `finish` runs `font::dir_ok` and its own `order_ok` on the bytes it built, so this holds by
  construction. The layout always passes when the tables fit (checked by every test and by
  fuzzing), and the theorem holds either way: a result is well formed, or it is an error.

Mutation checks (each made the build fail; each was undone by a reverse edit):
- `xmag`: `d0` changed to `d1` for flags 10 to 19. The build failed: `glyf-xmag` returns.
- `w2_tr`: version 3 changed to 2 for glyf and loca. The build failed: `woff-w2_tr` returns.
- `hm_step`: lsb from `xm_at(xm, g + 1)`. The build failed: `woff-hm_step` returns.
- `finish`: the size test changed to `lim + 1` and the `order_ok` test dropped, in the code and
  in the spec alike, so that `value` still held. The build failed on `limited` and on `formed`
  (`woff-finish` returns-then-dir_ok-clause-limited / -clause-formed).
- Tests: a changed byte of an expected sfnt made `one_table` fail.

## What is tested

- `src/tests.rt`: a one-table WOFF 1.0 file and its exact sfnt bytes; the output limit (32 bytes
  given, 31 refused); a wrong length field, a table past the end, bad zlib data, wrong
  signatures, empty and short input.
- `src/vectors_tests.rt` (`gen/vectors.py`): 21 files, each with the length and FNV-1a hash of
  the reference decoder's sfnt, or refused. They are hand-assembled containers (reverse tag
  order, zlib tables, duplicate tags, a CFF flavor, flavor `true`, a collection, a wrong length,
  no tables) and WOFF 1.0 and WOFF 2.0 files of subsets (1 to 30 glyphs) of the six DejaVu
  faces. The WOFF 2.0 files mix transformed and plain hmtx, and loca after glyf or in tag order.
- `gen/woff_ref.py` is a Python model of the specs, written line by line. `gen/woff_write.py` is
  a WOFF 1.0 / WOFF 2.0 writer: there is no fontTools or woff2_compress on this machine. It has
  a triplet encoder, the glyf and hmtx transforms, and uses node for Brotli at quality 11.
- `gen/check_demo.py`, through `woff_demo`. Each of the six DejaVu faces in
  `system/font/data` was written as WOFF 1.0 and as WOFF 2.0 in three variants (hmtx
  transformed, hmtx plain, loca after glyf). That is 24 files, for 3316 to 6253 glyphs per face.
  Every one decoded to the same bytes as the reference. Through `font::parse`, every glyph's
  outline (points, on-curve bits, contour ends), its advance at 64 px and the font's metrics
  equal those of the original TTF. The script also checks this machine's real web fonts
  against their TTFs: fontawesome-webfont .woff and .woff2, MaterialIcons-Regular .woff,
  and Lato Regular, Bold, Italic and BoldItalic .woff2, written by the reference woff2
  encoder. All are equal byte for byte with the reference, and all glyphs and metrics are
  equal through `font`. MaterialIcons-Regular.woff2 is a different build from the TTF
  (instructions stripped, no cvt), so it is only compared with the reference. Result: 0
  failures in 32 files.
- Fuzzing, `gen/fuzz_woff.py` with `woff_demo` against the reference (seed 2, 3000 cases, small
  subsets of the DejaVu faces):

  | kind | cases | decoded | refused |
  |---|---|---|---|
  | valid WOFF 1.0 | 315 | 315 | 0 |
  | WOFF 1.0, mutated bytes | 334 | 15 | 319 |
  | WOFF 1.0, tables mutated before zlib | 326 | 326 | 0 |
  | valid WOFF 2.0 | 343 | 343 | 0 |
  | WOFF 2.0, loca after glyf | 319 | 319 | 0 |
  | WOFF 2.0, plain hmtx | 343 | 343 | 0 |
  | WOFF 2.0, header/directory mutated | 324 | 44 | 280 |
  | WOFF 2.0, stream mutated before Brotli | 344 | 308 | 36 |
  | WOFF 2.0 header, random bytes after | 352 | 0 | 352 |

  There were 0 crashes and 0 disagreements: every case gave the same sfnt bytes from both, or
  both refused.

## Not established

- That the layout never makes `finish` refuse on `dir_ok` or `order_ok`. The check runs, so
  the theorem holds, but no proof shows that a valid file is never refused there. Tests and
  fuzzing never saw it happen.
- WOFF 2.0 conformance beyond this decoder's spec: the reference encoder's real files and this
  crate's writer were tested. Producers that use other legal choices were not, for example a
  WOFF 1.0 table with compLength equal to origLength holding zlib data.
- The spec's reading of the W3C texts. In particular, the triplet table is written as
  arithmetic (`xmag`, `ymag`). It agrees with the real WOFF2 files above for every glyph.
- Performance: sorting is quadratic in numTables (at most 4096), and glyphs are rebuilt into
  growing vectors.

## Demo

`woff_demo` (in `demo/`) decodes the WOFF or WOFF2 file on standard input (at most 16 MiB) to
the sfnt on standard output (at most 64 MiB). Exit 0: decoded. Exit 1: invalid. Exit 2: an I/O
error or too much input. `woff_demo glyphs` reads a WOFF, WOFF2 or TTF on standard input,
parses it with `font` and dumps the glyph count, the metrics at 64 px, and each glyph's advance
and outline. `gen/check_demo.py WOFF_DEMO WORKDIR` uses it.
