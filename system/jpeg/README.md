# jpeg: the web's photographs

A pure crate that decodes baseline sequential and progressive JPEG files (ITU-T T.81, Annexes
A, B, C, E, F and G; JFIF and Adobe APP14 for the colour space) to 0xAARRGGBB pixels, and makes them a
`gfx::Surface`. It depends on `//gfx`. No I/O. The crate is `#![total]`: every function ends on
every input and cannot panic; every index is proved in bounds. No `unsafe`, axioms or unproved
items.

`tools/rbuild build //jpeg/...` proves everything (and builds the demo).
`tools/rbuild test //jpeg/...` runs 6 tests (44 files, 24 baseline and 20 progressive,
checked exactly against the spec and within a tolerance of Pillow; 78 broken files;
the pixel limit; which decoder takes which kind; the surface).

## API

```rattle
pub struct Image { pub width: usize, pub height: usize, pub pixels: Vec<u32> }  // 0xAARRGGBB (alpha 255), row after row

pub fn decode(b: &[u8], lim: usize) -> Option<Image>   // None: malformed, unsupported, or over a limit
pub fn decode_baseline(b: &[u8], lim: usize) -> Option<Image>     // SOF0/SOF1 files only
pub fn decode_progressive(b: &[u8], lim: usize) -> Option<Image>  // SOF2 files only
pub fn to_surface(img: &Image) -> Option<Surface>      // the pixels without alpha (0x00RRGGBB)

// the decoder's states and parts (public because the specs name them)
pub struct Hdr { pos, q, h, jfif, adobe, frame, ri }   // the walk over the segments
pub struct Frame { width, height, nf, hmax, vmax, mcux, mcuy, bpm, ri, rgb, h, v, off, q, dc, ac }
pub struct Ecs { pos, bytes, cuts, rst }               // the scan's data, unstuffed, and its restart intervals
pub struct Dec { n, pos, preds, coefs }                // decoding the blocks
pub struct Ac { k, pos, coefs }                        // one block's AC coefficients
pub struct Scan { ns, c, ss, se, ah, al, dc, ac, ri, cw, count, upm }  // a progressive scan
pub struct Pdec { n, pos, preds, eob, coefs }          // decoding a progressive scan's blocks
pub struct Pac { k, pos, eob, coefs }                  // a block's band, AC first scan
pub struct Rf { k, pos, eob, zeros, val, mode, coefs } // a block's band, AC refinement scan
pub struct Scans { hdr, coefs }                        // between the scans
pub fn huffman::hdecode(b, o, d, e, p) -> Option<(usize, u128)>   // one Huffman code (F.2.2.3)
pub fn idct::idct(cs, base, b, qo, out: &mut Vec<u8>)             // dequantise + inverse DCT one block
```

`specs/Jpeg.antt` says what a file means: `decode lim b = either_of (baseline lim b)
(progressive lim b)`, the baseline decoding if there is one, else the progressive one.

What is read as baseline (`specs/Baseline.antt`, each part citing T.81; until this crate read
progressive files it was `specs/Jpeg.antt`, word for word but for the name `baseline`, which was
`decode`):
- SOI, then marker segments up to SOS (B.1.1, B.2): any number of 0xFF fill bytes before a
  marker; DQT (several tables a segment; Pq = 0, 8-bit values, the only precision baseline
  allows; Tq 0 to 3), DHT (several tables a segment; Tc 0/1, Th 0 to 3; at most 256 codes and
  BITS satisfying Kraft's inequality, i.e. the codes of C.2 fit in 16 bits), SOF0 or SOF1
  (once), DRI (restart interval), APP0 "JFIF", APP14 "Adobe" (its transform flag), other APPn
  (EXIF included) and COM skipped. Every other marker before SOS is refused: SOF2 (read by the progressive spec)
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

What is read as progressive (`specs/Progressive.antt`, Annex G; what it shares with baseline is
specs/Baseline.antt's own functions):
- The segments before the first scan as for baseline, but the frame header is SOF2 (once), and
  SOF0 and SOF1 are refused. The frame: as for baseline (P = 8, sides 1 to 16384, X · Y ≤ `lim`,
  Nf = 1 or 3, sampling factors 1 or 2, distinct identifiers, at most 10 blocks in an MCU), and
  each component's quantisation table defined before the first scan; its geometry is
  `frame_of`'s.
- Scans until EOI (0xFF 0xD9; what follows is not read). Between scans: DHT (tables may be
  redefined), DRI, APPn, COM, fill bytes; DQT after the first scan is refused (the tables are
  those defined before it), and so is every marker the baseline walk refuses.
- Each scan header (B.2.3, G.1.1.1.1): Ns = 1, or all components in the frame's order
  (interleaved); a DC scan has Ss = Se = 0, an AC scan 1 ≤ Ss ≤ Se ≤ 63 and Ns = 1; Al ≤ 13; Ah = 0
  (first scan) or Ah = Al + 1 (refinement); the Huffman tables the scan uses defined. A scan of one
  component covers its own ceil(ceil(X · H / Hmax) / 8) × ceil(ceil(Y · V / Vmax) / 8) blocks
  (A.2.2); every block is kept where a baseline scan would put it, so that the coefficients of
  all scans add up in one list and the baseline sample and pixel functions apply unchanged.
- The data of each scan is split at RST markers as for baseline; each interval restarts the DC
  predictions and the EOB run, and the scan must have exactly the intervals its MCUs need.
- DC first scans (G.1.2.1): the baseline DC difference; the coefficient is prediction · 2^Al;
  prediction and coefficient must fit in 16 bits. DC refinement: one bit per block, 1 adds 2^Al.
- AC first scans (G.1.2.2): RRRR/SSSS with SSSS ≤ 10 and no index past Se (value
  EXTEND(RECEIVE(SSSS), SSSS) · 2^Al, 16 bits); ZRL (not past Se); EOBr: the band ends in this
  block and the next EOBRUN - 1, EOBRUN = 2^RRRR + RECEIVE(RRRR).
- AC refinement scans (G.1.2.3), as the IJG library's `decode_mcu_AC_refine`: a new coefficient
  ±2^Al (SSSS = 1; sign bit 1 is positive) after RRRR zero coefficients, ZRL, EOBr; every
  coefficient already nonzero that the decoding passes takes a correction bit, 1 adding 2^Al to
  its magnitude; any other SSSS, a new coefficient with no zero left for it in the band, and a
  value outside 16 bits are refused. (The IJG library ORs the DC bit in and adds a correction only
  when bit Al is 0; on a well-formed file those bits are always 0, so the two agree.)
- Then dequantisation, IDCT, upsampling and colour exactly as for baseline.

## What is proved

- `decode`, clause `value`: `result ≡ specs.decode lim b` (the clause's text has not changed;
  `specs.decode` now takes progressive files too); clause `baseline`: `specs.baseline lim b ≢
  None → result ≡ specs.baseline lim b`, the old statement for every file the old spec decodes;
  clause `sequential`: `specs.header b ≢ None → result ≡ specs.baseline lim b`, for every file
  whose segments the baseline walk accepts up to SOS (decoded or not), from
  `lemmas/Kinds.antt`: `baseline-not-progressive` (such a file is refused by
  `specs.progressive`; the two walks take each segment alike except the SOF markers:
  `psegment-agrees`, `pseg-agrees`, `prun-agrees`, `header-pheader`, with `segment-frame` and
  `run-frame`), `decode-is-baseline` and `baseline-excludes-progressive` (a file
  `specs.baseline` decodes is never decoded by `specs.progressive`). Clause `sized` as below.
- `decode_progressive`, clause `value`: `result ≡ specs.progressive lim b`; clause `sized` as
  `decode_baseline`'s. Every step is proved equal to its spec function: `psegment`,
  `pseg_step`, `pheader`, `bsegment`, `bseg_step`, `bwalk`, `qcomp_ok`, `pframe_ok` (clause
  `sized` gives `specs.Geom`, so `frame_of` applies), `which`, `comp_w`, `comp_h`, `dc_ok`,
  `ac_ok`, `scan_hdr_ok`, `scan1`, `scan3`, `scan_of`, `sintervals`, `scomp`, `sindex` (`bidx`),
  `pinterval`, `dc_first`, `dc_refine`, `acf_step`/`acfs`, `ac_first`, `acr_rs`, `acr_pass`,
  `acr_step`/`acrs`, `ac_refine`, `pblock`, `prestart`, `pblk_step`/`pblks`,
  `scan_step`/`all_scans`. Ghost invariants on `Scan` (Ns ≤ 3, Ss, Se ≤ 63, Al ≤ 13, blocks
  across ≤ 4096, blocks ≤ 2^38, blocks per MCU 1 to 12), `Pdec`, `Pac` and `Rf` (EOB run ≤ 2^16,
  band index ≤ 1024, a pending value within ±8192) bound every index and product; a coefficient
  is written only through `put` (no write past the end, as `set`), and read through `get`.
  `proofs/Prog.antt`: `bound-scale` (a bounded integer times a bounded natural number), for
  coefficient · 2^Al in 64-bit arithmetic. Memory: the coefficients, 128 bytes per block of the
  frame (allocated once the frame is checked, so bounded by `lim`), one scan's data at a time, and
  the file.
- `decode_baseline` has the contract `decode` had before progressive files, word for word but
  for `specs.baseline` in place of `specs.decode`. Clause `value`: `result ≡ specs.baseline lim
  b`, the code proved *equal* to the spec
  (an image exactly when the spec gives one, and the same one). Every step is proved equal to its
  spec function: `dqt_step`/`dqt`, `dht_step`/`dht` (with `total` and `kraft`), `is_jfif`,
  `adobe_of`, `segment`, `seg_step`, `header`, `comp_ok`, `frame_ok`, `frame_of`/`frame3`,
  `mcus`, `blocks`, `intervals`, `ecs_step`/`ecs`, `extend`, `ac_step`/`acs`, `block`,
  `restart`, `interval_of`, `comp_of`, `blk_step`/`blks`, `bw`, `bh`, `bindex`, `plane`,
  `sample`, `ycc`, `pixel`, `pixels`. The spec's loops are step functions run with fuel
  (`specs.run`), mirrored by the code's loops; `lemmas/Run.antt` has the three ways a step goes.
- `decode_baseline`, clause `sized`: an image it returns has 1 ≤ width ≤ 16384, 1 ≤ height ≤ 16384,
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
  (11.1, libjpeg 6.2 ABI) write 24 baseline files: greyscale at qualities 10, 50, 75, 95, 1 × 1 and
  8 × 8; colour 4:4:4, 4:2:2 and 4:2:0 at qualities 30, 75, 95; 4:2:0 at 1 × 1 and 17 × 9;
  4:2:2 at 9 × 17; restart markers (greyscale every block, 4:4:4 every row, 4:2:0 every 3 MCUs);
  EXIF and COM segments; an Adobe file with transform 0 (RGB); fill bytes. The decoder gives
  exactly the transliteration's pixels on all of them (test `as_the_spec`).
- 14 progressive files written by Pillow (the IJG library's `jpeg_simple_progression` script: an
  interleaved DC first scan with Al = 1, AC first scans of bands 1-5 and 6-63 with Al = 2 and of
  the chroma with Al = 1, AC refinement scans, an interleaved DC refinement scan; for greyscale
  the same with one component): greyscale at qualities 50 and 95 and 1 × 1; colour 4:4:4, 4:2:2,
  4:2:0, 4:2:0 at 1 × 1 and 17 × 9, 4:2:2 at 9 × 17; restart markers (greyscale every block,
  4:4:4 every row, 4:2:0 every 3 MCUs); a noisy 40 × 32 4:4:4 picture; `optimize=True`. The
  decoder gives exactly the transliteration's pixels, and the transliteration decodes each as
  progressive and not as baseline (and each baseline file the other way round; test `kinds` for
  the code). Over these files the transliteration took every path of the AC scans: skipped
  blocks in EOB runs (92), EOB runs longer than one block (36), ZRL in first (76) and refinement
  (20) scans, correction bits of 1 (1544), new coefficients in refinement scans (4812), DC
  refinement bits of 1 (272). During development, progressive and baseline files of the same
  seven pictures (subsampled, odd sizes, restart markers) gave identical images.
- 6 progressive files with scan scripts Pillow cannot write: `gen/progenc.py` takes a Pillow
  baseline file's quantised coefficients (read by the transliteration) and writes them again as
  SOF2 with a given script, entropy-coded as the IJG library's `jcphuff.c` does (EOB runs,
  buffered correction bits), with optimal Huffman tables (Annex K.2) defined anew before each
  scan. The scripts: a DC scan for each component then a full AC scan each (4:4:4 and 4:2:0);
  DC scans of one component at Al = 2, AC bands 1-2, 3-9, 10-63, DC and AC refinements down to
  Al = 0, restart intervals changed by DRI between scans (4:2:2 and 4:2:0); interleaved DC with
  three refinements and AC bands of one coefficient each (4:4:4, 196 scans); greyscale with DC
  Al = 4 refined four times and AC Al = 5. Pillow decodes each exactly as the baseline file it
  came from (checked when the tests are generated), the decoder exactly as the transliteration.
- Against Pillow's own decoding (test `near_pillow`): **0** difference in every channel without
  chroma subsampling (greyscale, 4:4:4, Adobe RGB: 12 baseline and 10 progressive files); with
  subsampling the largest
  per-channel difference measured is **16** (tolerance 16), because Pillow upsamples chroma with
  the IJG library's "fancy" triangle filter and this decoder replicates. On sharp chroma edges
  the difference is larger (67 measured on a test picture with a hue wrap-around).
- 78 broken files (cut at 6 points, 6 bytes changed each, in three baseline files; cut at 5
  points, 8 bytes changed each, in three progressive files; an empty file; a progressive file,
  which is now decoded; CMYK): each is refused or decoded exactly as the transliteration says
  (53 refused, 25 decoded), with no panic; the pixel limit at and one below the image's size.
- The demo (`demo/`) on QEMU: three Pillow-written files (320 × 240 4:2:0, 200 × 150 greyscale
  with restart markers, 160 × 120 4:4:4) on a disk, drawn on `/fb`; the screendump is checked
  against `demo/check.py`'s model (the transliteration), every pixel (`tests/all.sh`, test
  `jpegdemo`).

## Not established

- **Not read**: arithmetic coding, 12-bit samples and 16-bit quantisation tables, hierarchical
  and lossless modes, 2 or 4 components (CMYK, YCCK), sampling factors 3 and 4, sequential files
  with several scans, DNL. In progressive files: a scan of two of three components (interleaved
  DC scans of a subset; mozjpeg can write these, e.g. Cb and Cr together), and DQT after the first
  scan, are refused. EXIF orientation and ICC profiles are ignored.
- **Progressive files from other encoders are untested**: no downloads were allowed, so every
  test file comes from Pillow or from `gen/progenc.py`, whose encoding was checked only by
  Pillow decoding it. The order of the scans is not checked (T.81 G.1.1.1.2 constrains it; the
  IJG library only warns): a file with them out of order decodes as its scans say.
- **Upsampling** is replication, not the IJG library's "fancy" upsampling, so subsampled images
  differ from libjpeg's/Pillow's decoding (see above). The IDCT clamps where the IJG library
  wraps (only out-of-range values, from unusual or corrupt files).
- **Lenience**: libjpeg pads data that ends early with zeros and resynchronises on misplaced
  restart markers; this decoder refuses both. The reserved all-ones code is not refused.
- **Fuel**: the spec's walks have length(b) + 1 steps (segments, tables, data, a progressive
  file's scans), 65 for a block's AC coefficients (and a block's band in an AC first scan), 200
  for a block's band in an AC refinement scan, blocks + 1 for the blocks of a scan. That these never run out on a well-formed file is
  not proved (each step consumes a byte, a coefficient or a block, so they should not).
- The spec is written in the decoder's order; it is a transliteration of the standard and the
  IJG library's arithmetic, checked by the tests above, not derived from a more abstract
  statement (e.g. of the DCT as real numbers).

## Demo

`demo/` (`//jpeg/demo:demo`): reads `/disk` ("RJPG", a count, then each file's length and
bytes), decodes each file, blits it framed onto a 1024 × 768 screen, writes `/fb` and logs
`jpeg: drawn on /fb`. `python3 -I demo/check.py disk OUT` writes the disk; `python3 -I
demo/check.py check PPM` checks a screendump. `make build/jpegdemo.elf` builds it.
