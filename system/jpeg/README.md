# jpeg: the web's photographs

A pure crate that decodes baseline sequential JPEG files (ITU-T T.81, Annexes A, B, C, E and F;
JFIF and Adobe APP14 for the colour space) to 0xAARRGGBB pixels, and makes them a
`gfx::Surface`. It depends on `//gfx`. No I/O. The crate is `#![total]`: every function ends on
every input and cannot panic; every index is proved in bounds. No `unsafe`, axioms or unproved
items.

`tools/rbuild build //jpeg/...` proves everything (and builds the demo).
`tools/rbuild test //jpeg:all` runs 5 tests (24 Pillow-written files checked exactly against the
spec and within a tolerance of Pillow, 39 broken files, the pixel limit, the surface).

## API

```rattle
pub struct Image { pub width: usize, pub height: usize, pub pixels: Vec<u32> }  // 0xAARRGGBB (alpha 255), row after row

pub fn decode(b: &[u8], lim: usize) -> Option<Image>   // None: malformed, unsupported, or over a limit
pub fn to_surface(img: &Image) -> Option<Surface>      // the pixels without alpha (0x00RRGGBB)

// the decoder's states and parts (public because the specs name them)
pub struct Hdr { pos, q, h, jfif, adobe, frame, ri }   // the walk over the segments
pub struct Frame { width, height, nf, hmax, vmax, mcux, mcuy, bpm, ri, rgb, h, v, off, q, dc, ac }
pub struct Ecs { pos, bytes, cuts, rst }               // the scan's data, unstuffed, and its restart intervals
pub struct Dec { n, pos, preds, coefs }                // decoding the blocks
pub struct Ac { k, pos, coefs }                        // one block's AC coefficients
pub fn huffman::hdecode(b, o, d, e, p) -> Option<(usize, u128)>   // one Huffman code (F.2.2.3)
pub fn idct::idct(cs, base, b, qo, out: &mut Vec<u8>)             // dequantise + inverse DCT one block
```

What is read (`specs/Jpeg.antt`, each part citing T.81):
- SOI, then marker segments up to SOS (B.1.1, B.2): any number of 0xFF fill bytes before a
  marker; DQT (several tables a segment; Pq = 0, 8-bit values, the only precision baseline
  allows; Tq 0 to 3), DHT (several tables a segment; Tc 0/1, Th 0 to 3; at most 256 codes and
  BITS satisfying Kraft's inequality, i.e. the codes of C.2 fit in 16 bits), SOF0 or SOF1
  (once), DRI (restart interval), APP0 "JFIF", APP14 "Adobe" (its transform flag), other APPn
  (EXIF included) and COM skipped. Every other marker before SOS is refused: SOF2 (progressive)
  and the other SOFn, DNL, DAC, SOI, EOI, RSTn and reserved markers.
- The frame (B.2.2): P = 8, 1 ≤ X, Y ≤ 16384 (gfx's `MAX_SIDE`; Y = 0, height defined by DNL,
  is refused), X · Y ≤ `lim`, Nf = 1 or 3, sampling factors 1 or 2, distinct component
  identifiers, at most 10 blocks in an MCU. The scan (B.2.3): one scan with every component, in
  the frame's order (interleaved for three components, not for one: A.2), tables defined,
  Ss = 0, Se = 63, Ah = Al = 0.
- The entropy-coded data (B.1.1.5, E.1.4, F.1.2.3): stuffed zero bytes removed, fill bytes
  skipped, RST0 … RST7 in order splitting it into restart intervals (each starting byte-aligned
  with the DC predictions reset); the scan must have exactly the intervals its MCUs need, and the
  next marker must be EOI (what follows EOI is not read).
- Blocks (F.2.2): DC difference T = DECODE, EXTEND(RECEIVE(T), T) with T ≤ 11 (a DC value outside
  16 bits is refused); AC coefficients by Figure F.13 (EOB, ZRL, RRRR/SSSS, SSSS ≤ 10, an index
  past 63 refused). Huffman codes are found as Annex C defines them (`specs/Huffman.antt`:
  HUFFSIZE, HUFFCODE, the first index whose size and code match the bits read); data that ends in
  the middle of a code or a coefficient is refused.
- Samples: dequantisation and zig-zag (A.3.6, Figure A.6), the integer inverse DCT fixed as the
  spec: the IJG library's `jidctint.c` "islow" method (13 fraction bits, 2 extra bits between the
  passes, rounding shifts by 11 and 18) with the level shift +128 and **clamping** to 0 … 255
  (`specs/Idct.antt`; the IJG library wraps out-of-range values through a 1024-entry table
  instead, which differs only for values far out of range). Upsampling by replication: pixel x
  takes sample x · H / Hmax (and likewise down).
- Colour: one component is grey; three are YCbCr converted with the IJG library's `jdcolor.c`
  fixed point (16 fraction bits, rounded: 91881, 22554, 46802, 116130), except that with no JFIF
  segment and an Adobe segment saying transform 0 they are R, G, B as stored (the IJG library's
  rule). Each channel is clamped to 0 … 255; alpha is 255.

## What is proved

- `decode`, clause `value`: `result ≡ specs.decode lim b`, the code proved *equal* to the spec
  (an image exactly when the spec gives one, and the same one). Every step is proved equal to its
  spec function: `dqt_step`/`dqt`, `dht_step`/`dht` (with `total` and `kraft`), `is_jfif`,
  `adobe_of`, `segment`, `seg_step`, `header`, `comp_ok`, `frame_ok`, `frame_of`/`frame3`,
  `mcus`, `blocks`, `intervals`, `ecs_step`/`ecs`, `extend`, `ac_step`/`acs`, `block`,
  `restart`, `interval_of`, `comp_of`, `blk_step`/`blks`, `bw`, `bh`, `bindex`, `plane`,
  `sample`, `ycc`, `pixel`, `pixels`. The spec's loops are step functions run with fuel
  (`specs.run`), mirrored by the code's loops; `lemmas/Run.antt` has the three ways a step goes.
- `decode`, clause `sized`: an image it returns has 1 ≤ width ≤ 16384, 1 ≤ height ≤ 16384,
  width × height ≤ `lim`, and exactly width × height pixels. `frame_ok`'s clause `sized` gives
  `specs.Geom`, from which `frame_of` builds a `Frame` whose ghost invariants (`small`, `each`:
  sampling factors 1 or 2, MCU counts ≤ 2048, blocks per MCU ≤ 12, offsets ≤ 12) bound every
  index and product of the decoder; memory is that of the coefficients, 128 bytes per block, and
  the file.
- `huffman::hdecode`, clause `value`: `result ≡ specs.hdecode b o d e p`, where the spec is
  decoder-independent: the code whose bits are read is looked up in HUFFSIZE/HUFFCODE as Annex C
  builds them (C.1, C.2), the shortest match first; the code is zlib-`puff`-style (MINCODE
  computed from BITS on the way). The link is `specs/Lemmas/Huffman.antt`: `size-at`, `code-at`
  (where the codes of each length are, in order), `find-block-same`, `find-block-other`,
  `find-all` and `sym-with-is` (the search finds exactly code `first_code l + j`, j < BITS[l], at
  index `upto (l - 1) + j`), and `decode-hit`, `decode-miss`, `decode-out` for the decoder's
  three outcomes, used in `proofs/Huffman.antt`. Clause `within`: the code ends within the
  interval and the symbol is a byte.
- `idct::idct`, clause `value`: `out.new ≡ out.old ++ specs.idct cs base b qo`, the 64 samples
  of `jidctint.c`'s islow transform as the spec writes it out (`even`, `odd`, `column`, `row`,
  `level`); every intermediate is proved to fit (`Bound`s: 8355840 after dequantisation, the
  column pass in 64 bits and its results in 32, the row pass in 64), so the i32/i64 code computes
  exactly the spec's integers.
- `to_surface`, clauses `some` and `none`: the surface has the image's size and its pixels are
  `specs.rgb_upto` (each pixel mod 2^24); it is `None` only if a side is over 16384 or the pixel
  count is wrong, so (with `sized`) every decoded image becomes a surface.

## Only tested

- That the spec decodes JPEG as the standard and the IJG library do: `gen/jpegspec.py` is a
  line-by-line Python transliteration of `specs/`; `gen/gen_tests.py` has the host's Pillow
  (11.1, libjpeg 6.2 ABI) write 24 files: greyscale at qualities 10, 50, 75, 95, 1 × 1 and
  8 × 8; colour 4:4:4, 4:2:2 and 4:2:0 at qualities 30, 75, 95; 4:2:0 at 1 × 1 and 17 × 9;
  4:2:2 at 9 × 17; restart markers (greyscale every block, 4:4:4 every row, 4:2:0 every 3 MCUs);
  EXIF and COM segments; an Adobe file with transform 0 (RGB); fill bytes. The decoder gives
  exactly the transliteration's pixels on all of them (test `as_the_spec`).
- Against Pillow's own decoding (test `near_pillow`): **0** difference in every channel without
  chroma subsampling (greyscale, 4:4:4, Adobe RGB: 12 files); with subsampling the largest
  per-channel difference measured is **15** (tolerance 16), because Pillow upsamples chroma with
  the IJG library's "fancy" triangle filter and this decoder replicates. On sharp chroma edges
  the difference is larger (67 measured on a test picture with a hue wrap-around).
- 39 broken files (cut at 6 points, 6 bytes changed each, in three files; an empty file;
  progressive; CMYK): each is refused or decoded exactly as the transliteration says (25 refused,
  14 decoded), with no panic; the pixel limit at and one below the image's size.
- The demo (`demo/`) on QEMU: three Pillow-written files (320 × 240 4:2:0, 200 × 150 greyscale
  with restart markers, 160 × 120 4:4:4) on a disk, drawn on `/fb`; the screendump is checked
  against `demo/check.py`'s model (the transliteration), every pixel (`tests/all.sh`, test
  `jpegdemo`).

## Not established

- **Not read**: progressive JPEG (SOF2, refused: there was not time to do it with proofs),
  arithmetic coding, 12-bit samples and 16-bit quantisation tables, hierarchical and lossless
  modes, 2 or 4 components (CMYK, YCCK), sampling factors 3 and 4, files with several scans or
  DNL. EXIF orientation and ICC profiles are ignored.
- **Upsampling** is replication, not the IJG library's "fancy" upsampling, so subsampled images
  differ from libjpeg's/Pillow's decoding (see above). The IDCT clamps where the IJG library
  wraps (only out-of-range values, from unusual or corrupt files).
- **Lenience**: libjpeg pads data that ends early with zeros and resynchronises on misplaced
  restart markers; this decoder refuses both. The reserved all-ones code is not refused.
- **Fuel**: the spec's walks have length(b) + 1 steps (segments, tables, data), 65 for a block's
  AC coefficients, blocks + 1 for the blocks. That these never run out on a well-formed file is
  not proved (each step consumes a byte, a coefficient or a block, so they should not).
- The spec is written in the decoder's order; it is a transliteration of the standard and the
  IJG library's arithmetic, checked by the tests above, not derived from a more abstract
  statement (e.g. of the DCT as real numbers).

## Demo

`demo/` (`//jpeg/demo:demo`): reads `/disk` ("RJPG", a count, then each file's length and
bytes), decodes each file, blits it framed onto a 1024 × 768 screen, writes `/fb` and logs
`jpeg: drawn on /fb`. `python3 -I demo/check.py disk OUT` writes the disk; `python3 -I
demo/check.py check PPM` checks a screendump. `make build/jpegdemo.elf` builds it.
