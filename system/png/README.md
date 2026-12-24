# png: PNG images

A pure crate that decodes PNG files (ISO/IEC 15948, the PNG specification, second edition) and
composites them onto a `gfx::Surface`. It depends on `//flate` (zlib, CRC-32) and `//gfx`. No
I/O. The crate is `#![total]`: every function ends on every input and cannot panic; every index is
proved in bounds. No `unsafe`, axioms or unproved items.

`tools/rbuild build //png/...` proves everything (and builds the demo).
`tools/rbuild test //png:all` runs 4 tests (one of them over 52 images, one over 25 broken files).

## API

```rattle
pub struct Image { pub width: usize, pub height: usize, pub pixels: Vec<u32> }  // 0xAARRGGBB, row after row

pub fn decode(b: &[u8], lim: usize) -> Option<Image>        // None: malformed, unsupported, or over a limit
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
  filter method 0, interlace 0. Width and height are 1 to 16384 (gfx's `MAX_SIDE`), and width × height
  is at most `lim`.
- PLTE (1 to 256 entries; before IDAT, once; refused for types 0 and 4; read but unused for types
  2 and 6), tRNS (before IDAT, once; type 3: after PLTE and no longer than it; type 0: 2 bytes;
  type 2: 6 bytes; refused for 4 and 6), IDAT (they must follow one another; their data together
  is one zlib stream), IEND (empty; there must have been IDAT, and PLTE for type 3). Unknown
  ancillary chunks are skipped, unknown critical ones refused. Bytes after IEND are not read.
- The zlib data must decompress (limit h · (1 + row bytes) bytes, a row padded to a whole byte)
  to exactly that many bytes. Each row's filter type is 0 to 4; the five filters of 9.2 with
  Paeth from 9.4, over bytes, with bpp the bytes of a pixel rounded up to 1.
- Samples: 16-bit samples keep their high byte; 1-, 2- and 4-bit samples (packed from each
  byte's most significant bit) are scaled to 0 ... 255 as `v · 255 / (2^d - 1)`; tRNS colours
  are compared with the samples at their full depth.
- Pixels: greyscale and truecolour are opaque unless equal to the tRNS colour (then alpha 0);
  indexed pixels take their palette colour and the tRNS alpha (255 past its end); an index past
  the palette is an error. Types 4 and 6 carry their alpha.
- Compositing: each channel becomes `(f · a + g · (255 - a) + 127) / 255` (rounded), `g` the
  background's channel.

## What is proved

The spec is `specs/Png.antt`; each part cites the section of the PNG specification it follows.
- `decode`, clause `value`: `result ≡ specs.decode lim b`, the code proved *equal* to the spec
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

- **Not read**: Adam7 interlacing (refused); gamma, colour spaces, sBIT and every other ancillary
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
