# gif: GIF images (first frame)

A pure crate that decodes the first frame of a GIF file (GIF87a and GIF89a, the GIF89a
specification of 1990, which covers both) onto its logical screen, as png's `Image`, so that
`png::to_surface` composites it like a PNG. It depends on `//png` (the `Image` and `Px` types and
`argb`/`piece` of its spec) and `//flate` (the LSB-first bit reader and `copy`). No I/O. The crate is
`#![total]`: every function ends on every input and cannot panic; every index is proved in bounds.
No `unsafe`, axioms or unproved items.

`tools/rbuild build //gif/...` proves everything.
`tools/rbuild test //gif:all` runs 2 tests: 41 files (35 from `gen/gifmake.py`, 6 written by
Pillow) checked pixel for pixel, 24 broken files, and the pixel limit.

## API

```rattle
pub fn decode(b: &[u8], lim: usize) -> Option<png::Image>  // None: malformed, unsupported, or over a limit
// then png::to_surface(&img, bg) composites it over bg

// the decoder's states (public because the specs name them)
pub struct Sub { pub pos, pub dat }                                       // data sub-blocks
pub struct Gw { pub pos, pub tr, pub ti }                                 // the blocks before the image
pub struct Lzw { pub pos, size, next, more, ps, pl, starts, lens, out }   // LZW
```

The brief wrote `decode(limit, bytes)`; the argument order here is png's and jpeg's, `(bytes, lim)`.

What is read (`specs/Gif.antt`, each part citing the specification's section):
- The header "GIF87a" or "GIF89a" (17); the logical screen descriptor (18): screen width and
  height 1 to 16384 (gfx's `MAX_SIDE`), width × height at most `lim`; the global colour table
  (19) if its flag is set, 3 · 2^(size + 1) bytes. The whole file must be under 2^32 bytes.
- Blocks up to the first image descriptor: extensions (0x21, a label, data sub-blocks up to a
  terminator, 15) are skipped; a graphic control extension (0xF9, 23) must start with a 4-byte
  sub-block, and the last one before the image gives the transparency flag (bit 0) and index.
  Anything else, the trailer included, is an error. A size byte or sub-block past the end of the
  file is an error.
- The image descriptor (20): left, top, width, height (each frame side 1 to 65535, width ×
  height at most `lim`), local colour table flag and size, interlace flag; the local colour table
  (21) if present (the frame's colours: the local table, else the global one); the LZW minimum
  code size (22), 2 to 8; the image data as sub-blocks up to the terminator. Nothing after the
  first frame's data is read (later frames, the trailer).
- LZW (appendix F): codes LSB first, m + 1 bits wide at first, clear code 2^m, end code
  2^m + 1; every code after the first since a clear adds an entry (the previous string and the
  first byte of this one), the code size grows by one when the table reaches 2^size entries, up to
  12 bits; a full table (4096) takes no more entries until a clear (a "deferred clear" is read).
  The first code after a clear must be a root; a code past the next one is an error; the data must
  reach an end code and give exactly width × height indices (more is an error as soon as it
  happens). A table entry is kept as the start and length of its string in the output, and a
  code is output by copying that piece (flate's `copy`, so the code equal to the entry being made
  is its own string's prefix plus its first byte, as the standard says).
- Interlaced frames (appendix E): stored rows are the rows 0, 8, 16, ..., then 4, 12, ..., then 2,
  6, ..., then 1, 3, ....
- Pixels: the screen, row after row. Inside the frame (clipped to the screen) each pixel is its
  colour index's table entry, opaque (0xFFRRGGBB), or 0x00000000 if the transparency flag is set
  and the index is the transparent index; an index past the table is an error (also when there is
  no table at all). Outside the frame: 0x00000000 (transparent, as browsers show it; the
  background colour index is not used).

## What is proved

- `decode`, clause `value`: `result ≡ specs.decode lim b`, the code proved *equal* to the spec;
  clause `sized`: an image it returns has 1 ≤ width, height ≤ 16384, width × height ≤ `lim`
  and exactly width × height pixels (so `png::to_surface` always makes it a surface).
- Each step is proved equal to its spec function: `header_ok`, `sig_ok`, `table_len`, `gct_len`,
  `le16`, `flag`, `piece`, `sub_step`/`subs`, `gw_step`/`gws`, `lct_len`, `frame_ok`, `palette`,
  `copy`, `lzw_out`, `lzw_step`/`lzw_all`, `row_at`, `colour`, `screen_px`, `px_step`/`pixels`.
- Bounded memory: `lzw_all`, clause `bounded`: the output is at most width × height bytes (it is
  checked before each copy) and the table at most 4096 entries (invariants `length starts ≤ next ≤
  4096` carried by `lzw_step`'s clause `kept`); `subs`'s clause `kept`: the image data is no longer
  than the file. The screen's pixels are width × height ≤ `lim`.
- Total: every loop runs on fuel (file length + 1 for blocks, 8 · data length + 1 for codes,
  pixels + 1), so the decoder ends on every input.
- Mutation checks (each broke the build): code size growth (`next + 1` → `next + 2`), a root's
  string length, a new entry's length, the size after a clear, an interlace row offset, the green
  channel, the frame's right edge, the transparent index's byte, a sub-block's step, the screen
  limit, the copy distance, the final pixel count (`!= n` → `+ 1 < n`; `< n` is an equivalent
  mutant, since the output never exceeds n).

## Only tested

- That the spec means what the GIF specification says. `gen/model.py` transliterates the spec
  into Python; `gen/gen_tests.py` checks it, for every file, against the pixels `gen/gifmake.py`
  meant (an independent writer: its own LZW encoder from appendix F, interlacing, tables,
  placement, GCE) and against Pillow 11's decoder: 41 files (all minimum code sizes 2 to 8, a
  palette smaller than the codes, local and global tables, local only, a placed and a clipped
  frame, transparency, interlaced frames of 1 to 17 rows, 7-byte sub-blocks, no initial clear
  code, comment and application extensions, a second frame, long strings, full tables with a
  clear and deferred; and Pillow-written P, RGB, L and 1-bit images, interlaced and with
  transparency). Pillow agrees on 39; on the two frames smaller than the screen without
  transparency Pillow fills the rest of the screen with the background colour, where this crate
  (as browsers) leaves it transparent. The 24 broken files (signature, cut header or table,
  screen sides, trailer before the image, unknown block, frame width 0, code sizes 1 and 9, no
  terminator, cut data, a GCE of size 5, a cut extension, too few and too many pixels, no end code,
  a code past the table, a first code that is not a root (also after a clear), an index past the
  palette, no colour table) are refused by the model and the code.

## Not established

- **Fuel**: that the fuel never runs out on a well-formed file is not proved (each block takes
  at least one byte and each code at least 3 bits, so it should not).
- Only the first frame; no animation, disposal methods, delays, plain text extensions (skipped),
  or the background colour.
- A frame index past the decoded indices cannot happen once there are exactly width × height of
  them (the spec reads them with `get_or … 0`); that the interlace row map is a permutation is
  only tested.
