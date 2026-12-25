# png: PNG images

A pure crate that decodes PNG files (ISO/IEC 15948, the PNG specification, second edition) and
composites them onto a `gfx::Surface`. It depends on `//flate` (zlib, CRC-32) and `//gfx`. No
I/O. The crate is `#![total]`: every function ends on every input and cannot panic; every index is
proved in bounds. No `unsafe`, axioms or unproved items.

`tools/rbuild build //png/...` proves everything (and builds the demo).
`tools/rbuild test //png:all` runs 4 tests (one of them over 88 images, 36 of them interlaced; one over
31 broken files).

## API

```rattle
pub struct Image { pub width: usize, pub height: usize, pub pixels: Vec<u32> }  // 0xAARRGGBB, row after row

pub fn decode(b: &[u8], lim: usize) -> Option<Image>        // None: malformed, unsupported, or over a limit
pub fn decode_plain(b: &[u8], lim: usize) -> Option<Image>  // non-interlaced files only (what decode was before Adam7)
pub fn decode_adam7(b: &[u8], lim: usize) -> Option<Image>  // Adam7-interlaced files only
pub fn to_surface(img: &Image, bg: u32) -> Option<Surface>  // composited over bg (0x00RRGGBB)
pub fn draw::blend(p: u32, bg: u32) -> u32                  // one pixel over bg

// the decoder's states (public because the specs name them)
pub struct Walk { pub pos, pub phase, pub tr, pub pal, pub trns, pub idat }
pub struct Rows { pub y, pub prev, pub out }
pub struct Px { pub i, pub out }
```

What is read:
- The signature, then IHDR first (5.6) with its CRC; then every chunk's length (below 2^31) and
  CRC-32 are checked. IHDR: colour type 0, 2, 3, 4 or 6 with the bit depths table 11.1 allows
  (1, 2, 4, 8, 16 for greyscale; 1, 2, 4, 8 for indexed; 8, 16 for the rest), compression 0,
  filter method 0, interlace method 0 or 1 (Adam7). Width and height are 1 to 16384 (gfx's `MAX_SIDE`), and width × height
  is at most `lim`.
- PLTE (1 to 256 entries; before IDAT, once; refused for types 0 and 4; read but unused for types
  2 and 6), tRNS (before IDAT, once; type 3: after PLTE and no longer than it; type 0: 2 bytes;
  type 2: 6 bytes; refused for 4 and 6), IDAT (they must follow one another; their data together
  is one zlib stream), IEND (empty; there must have been IDAT, and PLTE for type 3). Unknown
  ancillary chunks are skipped, unknown critical ones refused. Bytes after IEND are not read.
- The zlib data must decompress (limit h · (1 + row bytes) bytes, a row padded to a whole byte)
  to exactly that many bytes. Each row's filter type is 0 to 4; the five filters of 9.2 with
  Paeth from 9.4, over bytes, with bpp the bytes of a pixel rounded up to 1.
- Adam7 (8.2, interlace method 1): the decompressed data is the seven passes one after another,
  pass p holding the pixels of columns x0, x0 + dx, ... and rows y0, y0 + dy, ... (x0, y0, dx, dy
  as figure 8.1: (0,0,8,8), (4,0,8,8), (0,4,4,8), (2,0,4,4), (0,2,2,4), (1,0,2,2), (0,1,1,2)), so
  ceil((w - x0) / dx) × ceil((h - y0) / dy) pixels. Each pass with pixels is stored as an image of
  its own (rows of a filter byte and `row_bytes` of the pass's width; its first row filtered
  against zeros); a pass without pixels takes no bytes at all. The zlib data must be exactly the
  passes' total. Each pass is unfiltered and unpacked by the same functions as a whole image, and
  pixel (x, y) is then taken from its pass (the 8 × 8 pattern of 8.2) at ((x - x0) / dx, (y - y0) /
  dy).
- Samples: 16-bit samples keep their high byte; 1-, 2- and 4-bit samples (packed from each
  byte's most significant bit) are scaled to 0 ... 255 as `v · 255 / (2^d - 1)`; tRNS colours
  are compared with the samples at their full depth.
- Pixels: greyscale and truecolour are opaque unless equal to the tRNS colour (then alpha 0);
  indexed pixels take their palette colour and the tRNS alpha (255 past its end); an index past
  the palette is an error. Types 4 and 6 carry their alpha.
- Compositing: each channel becomes `(f · a + g · (255 - a) + 127) / 255` (rounded), `g` the
  background's channel.

Which images are read: every colour type and bit depth of table 11.1 (greyscale 1, 2, 4, 8, 16;
truecolour 8, 16; indexed 1, 2, 4, 8; greyscale with alpha 8, 16; truecolour with alpha 8, 16),
interlaced or not; tRNS for greyscale (one grey sample, compared at full depth), truecolour (one
colour, compared at full depth) and indexed (alpha per palette entry, 255 past the tRNS data);
tRNS is refused for the two types with alpha, which 11.3.2.1 forbids. Nothing allowed by table
11.1 is left out, so nothing was added here beyond Adam7.

## What is proved

The spec is `specs/Png.antt`; each part cites the section of the PNG specification it follows.
`specs.decode lim b` is `specs.interlaced lim b` when the interlace byte (byte 28) is 1 and
`specs.plain lim b` otherwise; `specs.plain` is the spec `decode` was before Adam7 was read, word
for word but for its name.
- `decode`, clause `value`: `result ≡ specs.decode lim b` (the clause's text has not changed, so
  nav's `decode_image` statement now covers interlaced files with no change to nav); clause
  `plain`: `eqb (specs.byte b 28) 1 ≡ false → result ≡ specs.plain lim b`, the old statement for
  every file that is not interlaced; clause `sized` as below.
- `decode_adam7`, clause `value`: `result ≡ specs.interlaced lim b`; clause `sized` as
  `decode`'s. Each step is proved equal to its spec function: `header_il` (IHDR with interlace
  method 1; `header_ok` is `header_il` with 0), `adam_x0`, `adam_y0`, `adam_dx`, `adam_dy`,
  `pass_of`, `pass_w`, `pass_h` (each by cases on the pass), `row_bytes`, `pass_len`, `pass_off`,
  `pass_first`, `pixel_bytes`, `pass_step`/`passes` (each pass through the proved `unfilter` and
  `pixels` below), `place`/`place_at` (placement). `proofs/Adam7.antt`: `pass_off-le` (offsets
  grow) and `pass_off-within` (pass p < 7 lies within the passes' total), which give every slice
  bound; all products are bounded through `mul`.
- `decode_plain`, clause `value`: `result ≡ specs.plain lim b`, the code proved *equal* to the spec
  (so it gives an image exactly when the spec does, and the same one). Each step is proved equal
  to its own spec function: `header_ok`, `chunk_kind` and `chunk_step` (chunks and their order
  rules), `chunks`, `paeth`, `predict`, `recon` (a row: `specs.recon`, left to right, `Recon(x) =
  Filt(x) + predictor(a, b, c) mod 256`), `row_step`/`unfilter` (rows, the first against a row of
  zeros), `sample` and `to8` (a sample at any depth, as 8 bits), `pixel`/`px_step`/`pixels`
  (unpacking with the palette and tRNS).
- `decode`, clause `sized`: an image it returns has 1 ≤ width ≤ 16384, 1 ≤ height ≤ 16384,
  width × height ≤ `lim`, and exactly width × height pixels. With `to_surface`'s clause `none`
  (it gives `None` only if a side is over 16384 or the pixel count is wrong), a decoded image
  always becomes a surface.
- `to_surface`, clause `some`: the surface has the image's size and its pixels are
  `specs.blend_upto`, each pixel `specs.blend p bg`; `blend` and `mix` likewise.
- The zlib data and CRCs are checked with `flate::zlib` and `flate::crc32`, whose contracts are
  proved in flate.

## Only tested

- Adam7: `gen/pngmake.py` interlaces with its own code (`adam7_data`, the table of 8.2, each pass
  filtered as an image); `gen/gen_tests.py` makes 36 interlaced images (each colour type at 1 × 1,
  3 × 2, 5 × 7, 13 × 11, 17 × 9, so with empty passes and partial 8 × 8 blocks; depths 1, 2, 4
  greyscale and indexed, 16-bit truecolour with and without alpha; tRNS greyscale and indexed;
  IDAT split) whose pixels are the source samples, and 6 broken interlaced files (a pass short, a
  byte too many, an empty pass given a filter byte, a bad filter type in pass 7, a palette index
  out of range, plain data under interlace method 1) plus interlace method 2. Pillow 11 decodes
  all 36 interlaced files to the same pixels (cross-check, not part of the build). A Python
  transliteration of `pass_w`, `pass_h`, `pass_of`, `pass_first` and `place` was checked to put
  every pixel of every image up to 19 × 19 where the passes of 8.2 take it.
- That the spec decodes PNG as the standard means: `gen/pngmake.py` is an independent PNG writer
  (its own filters from 9.2, Python's zlib) with a pixel model written from the standard;
  `gen/gen_tests.py` makes 52 images (8 bits: types 0, 2, 4, 6 with each of the five filters and
  mixed filters; type 3 with each filter; tRNS for types 0, 2, 3; a suggested palette in type 2;
  IDAT split in five; ancillary chunks; a 1 × 1 image; a stored zlib stream; 16 bits: types 0, 2,
  4, 6 with every filter, tRNS for 0 and 2; 1, 2 and 4 bits: greyscale, indexed, greyscale with
  tRNS, at widths that leave part of the last byte unused) and checks every pixel, 25 broken
  files (signature, CRCs, unsupported IHDR fields, missing or misplaced chunks, bad
  filter type, short or long data, IDAT runs split, palette index out of range, ...), the pixel
  limit at and one below the image's size, and compositing.
- Cross-check (not part of the build): Pillow 11 decodes the same 52 files to the same pixels
  for 46 of them; the 6 others are 16-bit greyscale (Pillow clips its 16-bit values when it
  converts to RGBA) and tRNS in 16-bit truecolour and 1/2/4-bit greyscale (which Pillow's RGBA
  conversion ignores). Pillow is lenient: it opens 11 of the 25 broken files.
- The demo (`demo/`) on QEMU: four PNG files on a disk, drawn on `/fb`; the screendump is checked
  against `demo/check.py`'s model, every pixel (`tests/all.sh`, test `pngdemo`).

## Not established

- **Adam7 placement index**: `specs.place` reads its pass's pixel with `get_or … 0`; that the index
  is always within the pass's pixels (so the default is never used) is not proved, only checked by
  the Python model and the tests above.
- **Not read**: gamma, colour spaces, sBIT and every other ancillary
  chunk (skipped). 16-bit samples are cut to their high byte rather than rounded.
- **Fuel**: the spec's chunk walk has length(b) + 1 steps, rows h + 1, pixels n + 1. That these
  never run out on a well-formed file is not proved (each chunk takes at least 12 bytes, so they
  should not).
- The spec is written in the decoder's order (chunk walk, then unfiltering, then unpacking); it
  is a transliteration of the standard, checked by the tests above, not derived from a more
  abstract statement.

## Demo

`demo/` (`//png/demo:demo`): reads `/disk` ("RPNG", a count, then each file's length and
bytes), decodes each file, composites it over a grey and blits it framed onto a 1024 × 768
screen, writes `/fb` and logs `png: drawn on /fb`. `python3 demo/check.py disk OUT` writes the
disk; `python3 demo/check.py check PPM` checks a screendump. `make build/pngdemo.elf` builds it.
