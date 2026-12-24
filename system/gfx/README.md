# gfx: drawing and a text terminal

A pure crate (no I/O): an in-memory image, rectangles, blits, an 8×16 font, text, a text terminal
(`TextGrid`) and its rendering, and the conversion of a row to `/fb`'s byte order. Every function is
`#[total]` (crate-wide `#![total]`): it is proved to terminate and never to panic, for every argument.
Drawing clips at the surface's edges. `demo/` is a binary that draws a picture with it.

## API

| Item | What it does |
|---|---|
| `Surface { width, height, pixels: Vec<u32> }` | An image; pixel `(x, y)` is `pixels[y * width + x]`, `0x00RRGGBB`. Invariant: `length pixels ≡ width * height`, and both sides at most `MAX_SIDE` (16384). |
| `Surface::new(w, h, color) -> Option<Surface>` | A surface filled with `color`; `None` exactly when a side is over `MAX_SIDE`. |
| `s.pixel(x, y) -> u32` | The pixel, or 0 outside the surface. |
| `s.fill_rect(x, y, w, h, color)` | Fills the rectangle at `(x, y)`, `w` × `h`, cut at the edges. |
| `s.blit(&src, dx, dy)` | Copies `src` with its top-left corner at `(dx, dy)`, cut at the edges. |
| `s.draw_glyph(x, y, byte, fg, bg)` | Byte's glyph in the 8 × 16 cell at `(x, y)`, `fg` on `bg` (opaque). |
| `s.draw_text(x, y, bytes, fg, bg)` | The glyphs left to right, 8 pixels apart. |
| `FONT: [u8; 1536]` | The font: glyph `g` (byte `0x20 + g`) is 16 row bytes from `16 g`, bit 7 leftmost. Glyph 95 is a hollow box, shown for every byte outside `0x20..0x7e`. |
| `TextGrid::new(cols, rows)` | A blank grid (spaces), cursor at the top left; each side clamped to `1..=MAX_SIDE`. |
| `g.put(byte)`, `g.put_all(bytes)` | Terminal output: printable bytes, `\n`, `\r`, backspace, scrolling at the bottom. |
| `g.cols()`, `g.rows()`, `g.cursor()`, `g.cell(c, r)` | Reading the grid. |
| `render(&grid, &mut surface, fg, bg)` | Cell `(c, r)` shows its glyph at `(8c, 16r)`. |
| `g.line(r) -> Vec<u8>` | A copy of line `r` (needs `r < rows`). Added in wave 9 for `term::History`. |
| `render_lines(cols, &lines, &mut surface, fg, bg)` | As `render` of a grid `cols` wide with these lines (`cols`, `lines.len()` at most `MAX_SIDE`): byte `c` of line `r` at `(8c, 16r)`, a space past a short line's end, a long line cut at `cols`. Added in wave 9 for `term::History`. |
| `to_bgrx(&surface, row) -> Vec<u8>` | One row in `/fb`'s order: per pixel blue, green, red, 0. |
| `utf8::decode(&[u8]) -> Vec<u32>` | The code points of UTF-8 text (wave 11); each maximal subpart of an ill-formed sequence gives one U+FFFD. |
| `utf8::encode(&[u32]) -> Vec<u8>` | The UTF-8 bytes of code points (RFC 3629 §3; `≡ specs.utf8_encode`). |
| `GLYPHS: [u128; 706]`, `RANGES: [u32; 27]` | The character font (wave 11): glyph `g` is `GLYPHS[g]`, top row in the high byte; `RANGES` holds triples (first code point, count, first glyph). Glyphs 0..95 are those of `FONT`. |
| `glyph_index(c) -> usize` | The glyph of code point `c`: its place in the first range holding it, else 95 (the box). |
| `s.draw_char(x, y, c, fg, bg)`, `s.draw_chars(x, y, &[u32], fg, bg)` | As `draw_glyph`/`draw_text`, for code points: one 8 × 16 cell per code point. |

Differences from the interface in `docs/STAGE5.md`: `render` also takes the two colours; offsets
are `usize`, so a surface can hang off the right and bottom edges but not the left and top ones (to
show part of a surface placed left of or above the screen, draw it to a smaller surface first).

### The terminal's rules (`specs/Terminal.antt`, `put`)

- `\n` (10): cursor to the start of the next line; on the last line, the lines scroll up (the top
  one goes, a blank one comes in at the bottom) and the cursor stays on the last line.
- `\r` (13): cursor to the start of its line. Backspace (8): cursor back one cell, not past column 0;
  no cell changes.
- `0x20..0x7e`: the cell under the cursor takes the byte, and the cursor advances; from the last
  column it goes to the start of the next line (scrolling as for `\n`). This wrap is immediate, so
  writing the last cell of the last line scrolls at once (no deferred wrap as in VT100).
- Every other byte changes nothing.

## What is proved

The specs are in `specs/` and are meant to be read on their own: `Surface.antt` (pixels, rectangles,
blits, the `/fb` byte order), `Font.antt` (glyphs and text) and `Terminal.antt` (the terminal).
`build //gfx/...` checks every clause below with no axioms and nothing unproved.

- **Never panics, terminates**: every function in `src/` (crate `#![total]`), including every index
  and every arithmetic operation, for every argument.
- **Type invariants**: `Surface` (`fits`, `narrow`, `low`) and `TextGrid` (`wide`, `narrow`, `tall`,
  `low`, `even`: every line is `cols` long, `at_col`, `at_row`: the cursor is on the grid) hold after
  every operation.
- **`Surface::new`**: `some` (the sides and `pixels ≡ replicate (w * h) color`) and `none` (only if a
  side is over `MAX_SIDE`). **`pixel`**: `inside` (equals `specs.at`), `outside` (0).
- **Drawing, pixel by pixel**: `fill_rect`, `blit`, `draw_glyph`, `draw_text` and `render` each
  ensure `size` (width and height unchanged) and `pixels`: for every `(px, py)` on the surface, the
  new pixel equals a spec function of the arguments and the old pixel there: `specs.fill_px`,
  `specs.blit_px`, `specs.glyph_at`, `specs.text_px`, `specs.render_px`. Each of these is
  `cond (point is in the drawn area) (drawn value) old`, so every pixel outside the (clipped) area
  is unchanged. With the `fits` invariant these two clauses fix the whole new surface.
  - `glyph_at`: the 8 × 16 cell at `(x, y)` shows `glyph_px b (px - x) (py - y) fg bg`, bit
    `7 - gx` of row `gy` of the glyph in `FONT`.
  - `text_px`: the glyphs drawn one after another, each 8 pixels right of the one before (a fold).
  - `render_px`: point `(px, py)` is in cell `(px / 8, py / 16)`; if the grid has that cell, the point
    shows that cell's glyph at `(px % 8, py % 16)`, otherwise it keeps its pixel.
- **`to_bgrx`**: `result ≡ specs.row_bgrx`: for a row inside, `bgrx` of the row's `width` pixels
  (`p % 256`, `p / 256 % 256`, `p / 65536 % 256`, `0` each); no bytes for a row past the bottom.
- **`TextGrid`**: the model is the record `specs.Term` (`cols`, `lines`: a list of rows, `col`,
  `row`). `put`: `self.new ≡ specs.put self.old b`; `put_all`: `≡ foldl specs.put`; `new`: blank
  lines of the clamped sizes; `cols`, `rows`, `cursor`, `cell` read the model; `line`:
  `result ≡ get_or self.now.lines r []`.
- **`render_lines`** (wave 9): `size`, and `pixels`: every pixel equals `specs.render_px` of the
  grid `record { cols = cols; lines = lines; col = 0; row = 0 }` over the old pixel (the same
  clause as `render`'s, for lines that need not be `cols` long). Its loop invariants are `render`'s
  (`drawn`); the cell step is `render-step` with the byte read as `get_or line c 32`.

The main lemmas: `lemmas/Grid.antt` (`idx-below`, `idx-inj`: a point's index is in range and
determines the point; `write-pixel`: writing one index changes one point; `paint-step`: the
row-by-row painting invariant moves on one point; `render-step`: drawing one cell moves the render
invariant on one cell, using `px / 8`, `py / 16`) and `lemmas/Lines.antt` (`even-replicate`,
`even-scroll`, `even-set`: the lines stay `cols` long). The answers to the goals that the default
tactic leaves are in `proofs/Fill.antt`, `proofs/Text.antt` and `proofs/Grid.antt`.

### Mutation checks

Each of these was applied on its own and `tools/rbuild build //gfx:gfx` then failed (exit 1);
the code was restored afterwards: `fill_rect` starting one column early; `fill_rect` clipping at
`w + 1`; `blit` clipping rows by the source's width; glyph bits read right to left (`>> gx`);
`draw_text` putting glyphs 7 apart; `to_bgrx` writing red first; scrolling that drops the bottom line
instead of the top; scrolling one line early; `\r` also feeding a line; `render` putting cells 9
pixels apart; byte 0x7f taken as printable. Wave 9: `render_lines` reading a line's last byte as
a space (`c + 1 < len`): its loop proof fails.

### Characters and UTF-8 (wave 11)

- **`decode`** (`specs/Decode.antt`, `lemmas/Utf8.antt`): `value` (`result ≡ specs.utf8_decode
  bytes`: a byte machine whose continuation ranges are RFC 3629's UTF8-2/3/4 rules: 0xA0..0xBF
  after 0xE0, 0x80..0x9F after 0xED, 0x90..0xBF after 0xF0, 0x80..0x8F after 0xF4, else
  0x80..0xBF); `valid` (for every list `cps` of scalar values, bytes equal to
  `specs.utf8_encode cps`, RFC 3629 §3's table in shortest form, decode to exactly `cps`; lemma
  `decode-encode`, from one lemma per row of the table, `one-byte` … `four-f4`, and
  `encode-one`); `scalar` (every code point given is a Unicode scalar value: not a surrogate,
  at most U+10FFFF; lemma `decode-scalar`, from `step-good` over the invariant `dec_ok`, which is
  also `Utf8`'s struct invariant and bounds the arithmetic).
  Ill-formed input: **one U+FFFD per maximal subpart** (Unicode §3.9, also the WHATWG decoder):
  a byte that cannot start a character is one U+FFFD; a character cut short by a byte outside
  its range is one U+FFFD and that byte is read again; one cut short by the end of the text is
  one U+FFFD.
- **`encode`**: `result ≡ specs.utf8_encode chars` (the same `utf8_encode` as in `decode`'s
  `valid` clause, so `decode (encode cps) = cps` for scalar values).
- **Character font** (`specs/Chars.antt`): `glyph_index` equals `specs.char_glyph`, the lookup
  of `RANGES` (`lookup`: the first range holding the code point, else 95); `char_pixel` equals
  `specs.char_px` (bit `7 - gx` of row `gy` of the glyph; a glyph index past the table reads as
  0); `draw_char` and `draw_chars` have `size` and `pixels` clauses against `specs.char_at` and
  `specs.chars_px`, as `draw_glyph`/`draw_text` do. One code point is one cell: combining marks
  and wide (East Asian) characters are not treated specially; each takes one cell and, having no
  glyph, shows the box.
- Covered code points (`RANGES`, `font/unicode.py`): U+0020..U+007E, U+00A0..U+017F (Latin-1,
  Latin Extended-A), U+0384..U+03CE (Greek), U+0400..U+045F (Cyrillic), U+2010..U+203E (dashes,
  quotes, bullet, ellipsis, …), U+20AC, U+2122, U+2190..U+2195 (arrows), U+2500..U+259F (box
  drawing, block elements); 24 code points of these ranges that no source font has show the box.

Wave 11 mutation checks (each built with `tools/rbuild run //gfx:gfx.dev -- --only …`, which
failed, then restored): the range after 0xF4 widened to 0x80..0x90 in code, spec and invariant
(`scalar` fails: U+110000 reachable); the range after 0xED widened to 0x80..0xA0 likewise
(`scalar` fails: surrogates reachable); the continuation step adding `b - 127` in code and spec
(`valid` fails); the code alone accepting 0xA0 after 0xED (`value` fails); `encode` without the
`% 8` (`encode`'s value fails); `glyph_index` stepping by 2 (its loop invariant fails);
`char_pixel` reading the glyph's bits mirrored (`char_pixel`'s value fails). Not covered by a
theorem: that overlong forms are rejected (it is in the definition of `utf8_decode`, and tested);
no stated theorem rules out a decoder (code and spec together) that accepts 3-byte overlongs.

## What is only tested

- `src/tests.rt` (19 tests; wave 11 adds UTF-8 decoding of valid text (every row end of RFC
  3629's table) and of ill-formed text (Unicode's table 3-8 example, overlongs, surrogates, past
  U+10FFFF), the glyph table, `draw_chars` of ASCII equal to `draw_text`, and U+00E9's pixels; wave 9 adds `render_lines` equal to `render` of the same lines, one
  short and one too long, and `line` reading a line back; `tools/rbuild test //gfx:all`): sizes and `None` from `new`; clipping of
  rectangles, blits and text at every edge and at `usize::MAX`; glyph pixels of `A` and the box
  against `font/glyphs.txt`; wrapping, scrolling, backspace, `\r` and ignored bytes; `render` equal
  to the same glyphs drawn one by one; the `/fb` byte order of two pixels.
- That the glyphs look like their characters: the font is data, `src/font.rt` is generated from
  `font/glyphs.txt` by `font/gen.py`. The contracts say only that the code draws what `FONT` holds.
- `demo`: run on Linux it wrote a 1024 × 768 PPM, and `demo/check.py` (a separate model of the same
  picture, written in Python from the rules above) matched all 786,432 pixels. The demo's own code is
  proved safe (no panic, no out-of-bounds access, the path passed to `openat` is a C string), but its
  I/O carries no functional contract.

## Not established

- The `/fb` path of the demo has not run: the device is being built in parallel. It opens `/fb`
  `O_RDWR` and `pwrite64`s each row's `to_bgrx` bytes at `row * width * 4` (4096 for 1024 wide).
- Nothing about speed: drawing is pixel by pixel, and `TextGrid` scrolling moves the line list.
- No cursor is drawn, and there is no terminal escape handling (no ANSI sequences, no tabs).

## The font

The ASCII glyphs and the box (`FONT`, and glyphs 0..95 of `GLYPHS`) were drawn for this project (by
hand, in `font/glyphs.txt`) and placed in the public domain; they copy no other font.

The other glyphs of `GLYPHS` (`font/unicode.txt`) come from the 8 × 16 "VGA" console fonts of
Debian's `console-setup` package (`/usr/share/consolefonts/*-VGA16.psf.gz`, read on the build
machine by `font/unicode.py`; nothing was downloaded). Their source is `u_vga16.bdf`, under this
licence (from `/usr/share/doc/console-setup/copyright.fonts.gz`):

> Copyright © 2000, 2001 by Dmitry Bolkhovityanov. All Rights Reserved.
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
> associated documentation files (the "Software"), to deal in the Software without restriction,
> including without limitation the rights to use, copy, modify, merge, publish, distribute,
> sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions: The above copyright notice and this
> permission notice shall be included in all copies or substantial portions of the Software.
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
> NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
> NONINFRINGEMENT. IN NO EVENT SHALL THE XFREE86 PROJECT BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
> CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE. Except as contained in
> this notice, the name of Dmitry Bolkhovityanov shall not be used in advertising or otherwise to
> promote the sale, use or other dealings in this Software without prior written authorization from
> the Dmitry Bolkhovityanov.

`unicode.py` moves those glyphs down one row to stand on the ASCII glyphs' baseline (not the box
drawing block), and composes the few the fonts lack (Ĕĕ Ĭĭ Ĳĳ Ŀŀ ŉ Ŏŏ ſ ‣ ․ ‥ ‧ from other glyphs,
the block elements U+2581..U+259F as patterns). Run `python3 font/unicode.py` (needs the fonts)
and then `python3 font/gen.py` (writes `src/font.rt` and `src/glyphs.rt`); `font/table.py` is the
same table for the Python models. `python3 font/gen.py --show` prints the byte font.

## Running the demo

```sh
tools/rbuild run //gfx/demo:demo -- /home/admin/code/rattle-os-wt/rattle-os-gfx/demo.ppm  # no /fb on Linux
scp agni-dev:code/rattle-os-wt/rattle-os-gfx/demo.ppm /tmp/demo.ppm
python3 system/gfx/demo/check.py /tmp/demo.ppm
```
