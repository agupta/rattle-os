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

## What is only tested

- `src/tests.rt` (14 tests; wave 9 adds `render_lines` equal to `render` of the same lines, one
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

Drawn for this project (by hand, in `font/glyphs.txt`) and placed in the public domain; it copies no
other font. Run `python3 font/gen.py` after editing it, and `python3 font/gen.py --show` to print it.

## Running the demo

```sh
tools/rbuild run //gfx/demo:demo -- /home/admin/code/rattle-os-wt/rattle-os-gfx/demo.ppm  # no /fb on Linux
scp agni-dev:code/rattle-os-wt/rattle-os-gfx/demo.ppm /tmp/demo.ppm
python3 system/gfx/demo/check.py /tmp/demo.ppm
```
