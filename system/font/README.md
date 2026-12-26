# font: TrueType fonts, proved

`font` parses TrueType (`glyf`) fonts, scales glyph outlines to a pixel size, flattens them and
rasterises them with anti-aliasing, and measures UTF-8 text. It is pure (no I/O), crate-wide
`#![total]` (every function is proved to terminate and never to panic, on every input), and every
public function is proved equal to a spec function in `specs/*.antt`. No `unsafe`, no axioms, no
`#[unconfined]`, nothing unproved.

Not supported: hinting (bytecode or auto), CFF/OpenType outlines (`OTTO` fonts are refused),
variable fonts (`fvar`/`gvar` are ignored, the default instance is drawn), GPOS/GSUB (no
shaping, ligatures or GPOS kerning: only the `kern` table), vertical metrics tables, OS/2 metrics
(ascent/descent/line gap come from `hhea`), bitmap strikes, colour glyphs, component scales in
composite glyphs (the 2×2 matrix, flags 0x08/0x40/0x80, is skipped: the component is placed
unscaled; DejaVu uses one, in one Mono-Bold glyph) and point-matched components (placed at offset
0). Text measurement is code point by code point (no combining marks, no bidi).

## API (src/lib.rt)

- `parse(bytes: Vec<u8>) -> Option<Face>` (`specs.parse`): the table directory (sfnt version
  0x00010000 or `true`, every record inside the file and its checksum right, `head` with its
  checksum adjustment skipped), `head` (magic, unitsPerEm 16..16384, loca format), `maxp`
  (glyph count), `hhea` (metrics, number of long metrics ≤ glyphs), `hmtx` and `loca` (long
  enough for the counts), `cmap` (the first usable format 12 subtable of a Unicode full-repertoire encoding
  — (3,10), (0,4), (0,6) — else the first usable format 4 one of (3,1) or (0,0..3); each
  checked to fit inside the table), `kern` (format 0 subtable 0, if present). `None`
  for anything else. `Face`'s invariant gives the bounds the rest relies on (`em`, `glyphs`,
  `offsets`, `metrics` ghost fields).
- `glyph_id(&face, c: u32) -> u64` (`specs.glyph_id`; clause `inside`: `< ng`). 0 = .notdef.
- `advance64(&face, g, px) -> u64`: advance width in 1/64 pixel, rounded (`specs.advance64`).
- `metrics(&face, px) -> Metrics { ascent, descent, line_gap }` in whole pixels (ascent and
  descent rounded up, the gap to nearest) (`specs.metrics`); also `ascent`, `descent`,
  `line_gap`.
- `kerning(&face, left, right, px) -> i64` in 1/64 pixel, negative when `right` moves towards
  `left` (`specs.kerning`); `kern_raw`, `kern_mag`, `kern_neg` underneath.
- `raster(&face, g, px) -> Option<Glyph>` with `Glyph { left, top, w, h, alpha }`: `left` pixels
  right of the pen, `top` pixels above the baseline, `alpha` row after row from the top
  (`specs.raster`; clause `dims`). `None` only if the bitmap would be over 4096 pixels on a side
  or the polygon over 2^20 edges.
- `glyph_bitmap(&face, g, px) -> Option<Bitmap>` (biased coordinates, `zero_px` is the pen's
  pixel), `glyph_edges(&face, g, px) -> Vec<Edge>`, `outline(&face, g) -> Vec<Pt>`,
  `raster_edges(&[Edge]) -> Option<Bitmap>`: the stages, each `≡` its spec.
- `measure64(&face, text: &[u8], px) -> u128` and `measure(…) -> u32` (whole pixels, rounded,
  saturating) (`specs.measure64`, `specs.measure`): UTF-8 decoded by gfx's `utf8::decode`
  (each maximal subpart of an ill-formed sequence is one U+FFFD), the sum of the glyphs'
  advances plus the `kern` value of each pair of neighbours (a negative total counts as 0).
- `styled_bitmap(&face, g, px, bold, oblique) -> Option<Bitmap>`, `styled_advance64(…, bold)`,
  `bold_k(px)` (`specs/Style.antt`): synthetic oblique shears the edges (x += 13/64 of the height
  above the baseline, about 11.5°) before rasterising; synthetic bold smears each row `bold_k px
  = max 1 ((px + 16) / 32)` pixels right (each pixel the larger of itself and its left
  neighbour, one column wider per step) and widens the advance as much.
- `family(&face) -> Vec<u8>`: name ID 1 from `name` (Windows UTF-16BE or Macintosh Roman), as
  UTF-8 (`specs.family`).
- `Font::new(face)`, `Font::glyph(&mut self, g, px) -> Option<Glyph>`: a face with a cache of up
  to 256 glyphs, replaced in turn when full. Ghost invariant `cached`: every entry holds exactly
  `specs.raster face e.g e.px`; so `glyph`'s clause `value` is `≡ specs.raster` whether the glyph
  came from the cache or was drawn.

The names differ from the brief's `Face::parse`, `face.advance(…)`: free functions taking `&Face`
are used throughout (Rattle methods would work the same; nothing depends on the spelling).

## Arithmetic (all integers; no floating point)

- Font units are kept biased: unit `v` is stored as `FB + v` with `FB = 2^20`, clamped to
  `[0, MAXC = 2^21]` (`specs/Glyf.antt`). Composite offsets are added the same way (`mv`).
- Scaled coordinates are 26.6 fixed point (1/64 pixel), biased by `zero64 f px = (FB / upem + 1)
  · size(px) · 64` with `size(px) = min px 2048`. For a biased unit `FB + v` the scaled value is
  exactly `zero64 + round(v · px · 64 / upem)` (half up) (`specs.scale`, comment there).
- Flattening (`specs.nseg`, `specs.quad`): a quadratic Bézier `a, c, b` is cut into `n` equal
  steps of t, with `n` the least number in 1..64 such that `dd ≤ 32 n²`, `dd = max(|a.x + b.x -
  2c.x|, |a.y + b.y - 2c.y|)` (proved clause `fine` of `nseg`: `dd ≤ 32 n² ∨ n = 64`). The
  curve strays from each chord by at most `dd / (4 n²)` per coordinate, so ≤ 8 units of 1/64
  pixel = 1/8 pixel (the mathematical bound for quadratic Béziers; not formalised); the points
  on the curve are rounded to the nearest 1/64 (≤ 1/128 pixel more). With n = 64 (only for
  curves with `dd > 131072`, i.e. over ~2048 px long) the bound is `dd / 16384`.
- Rasterising (`specs/Raster.antt`): the bitmap covers the whole pixels around the edges' bounding
  box; each pixel is sampled at 8 × 8 points (pixel-relative 1/64 positions 4, 12, …, 60); a
  sample is inside by the non-zero winding rule (crossings to its right on its sample line,
  counted up minus down); `coverage = (inside · 255 + 32) / 64`, so 0..255. Crossings use
  `x = xa ± |xb - xa| · (sy - ya) / (yb - ya)` in `u128`, rounded down.

## What is proved (clause and lemma names)

- Every public function `≡` its spec (`ensures value` or the unnamed clause), and total on every
  input: parsing never reads out of bounds (all reads are `u8at`/`u16at`/`u32at`, 0 past the
  end), never overflows, and terminates (loops have measures; `gp`, the glyph walker, recurses
  on depth ≤ `MAXDEPTH = 8` with a budget of `BUDGET = 131072` steps shared across a composite,
  at most `MAXCOMP = 256` components per glyph).
- `glyph_id` clause `inside`: the glyph is a valid index (`< ng`).
- `nseg` clause `fine` (lemma `nseg-fine` in proofs/Outline.antt): the flattening bound above.
- `raster_edges`/`glyph_bitmap`/`raster` clause `dims` (lemmas `raster-dims`, `length-rows`,
  `length-rowacc`, `length-covs` in proofs/Raster.antt): `length alpha ≡ w · h`; with the value
  clause, `w = right - left` and `h = top - bot` of the pixel box around the scaled, flattened
  outline's bounding box (`specs.bm_of`), at most 4096 each (clause `small`, lemma
  `raster-small`). The rasteriser only appends to its output, and every read it makes is proved
  in bounds; coverages are `u8` and equal to `cov c = (min c 64 · 255 + 32) / 64 ≤ 255`.
- `Font`'s invariant `cached` (proofs/Cache.antt: `got-snoc`, `got-set`,
  `cache-store-returns-clause-from`) and `Font::glyph` clause `value`.
- `measure64` clause `small` (`< 2^100`, so `measure` cannot overflow).

## What is only tested

- That the specs mean what the comments say. `model/font.py` is a Python model written from the
  specs, not from a font library. `model/check.py DEMO FONT…` runs `font_demo dump` and compares
  every byte for every code point 32..255 (Basic Latin + Latin-1) at 12, 16, 24 and 48 px:
  glyph id, advance, bitmap position, size and every coverage; for 32..126 the same with
  synthetic bold, oblique and both; the family name; `measure64`/`measure` of five texts (one
  with ill-formed UTF-8). Result on all six DejaVu faces: 12216 glyphs (5376 plain, 1778414
  plain pixels), 0 mismatches.
- `model/fuzz.py DEMO FONT COUNT --compare 2`: mutants of a font (truncations; random bytes in a
  random table with that table's checksum fixed so the damage gets past the directory check;
  directory fields; loca/glyf damage with checksums fixed; garbage) through `font_demo dump`: it
  must exit 0 or 1, never die; accept/refuse must agree with the model; every other parsed
  mutant's whole dump is compared with the model. (Totality is proved; this checks the model
  and the spec agree on malformed input.) Result for 1500 mutants of DejaVuSansMono (seed 1):
  592 parsed, 908 refused, none died, 296 whole dumps compared, 0 mismatches.
- `model/freetype.py FONT` (informative only): against FreeType 2.13.3 through PIL, which hints
  (PIL cannot turn hinting off). DejaVuSans, 189 glyphs: mean |difference| 10.6% (12 px), 10.1%
  (16, 24 px), 5.5% (48 px) of full scale over inked pixels; 1.2–2.1% of pixels differ by more
  than half; the maximum is 255 (hinting moves stems by a pixel).
- The demo picture (`font_demo render OUT FONT…`) by eye.
- Mutation checks: twelve mutations of code or spec (parse, cmap, composite offsets, the
  flattening bound, the winding test, the coverage clamp, the dims spec, the fits test, the cache
  store, measure's kerning sign, the bold smear, the name record test) each make the build fail.

## What is not established

- That the flattening error bound `dd / (4 n²)` holds of the true curve (a fact about real
  Béziers; the integer recurrence and the choice of n are proved, the geometry is not).
- That the coverage approximates area coverage (64 point samples; 1/64 resolution).
- Any comparison with an unhinted reference rasteriser.

## Font data (data/)

Copied from this machine's `/usr/share/fonts/truetype/dejavu/` (Debian fonts-dejavu-core):
DejaVuSans.ttf 759720 bytes, DejaVuSans-Bold.ttf 708920, DejaVuSans-Oblique.ttf 637648,
DejaVuSerif.ttf 380660, DejaVuSansMono.ttf 343140, DejaVuSansMono-Bold.ttf 334268 — 3164356
bytes (3.1 MB) in all; `data/LICENSE` is `/usr/share/doc/fonts-dejavu-core/copyright` (Bitstream
Vera licence and the DejaVu changes; redistribution and embedding allowed with this notice).

How the image should carry them: as files in the `/disk` store, not embedded bytes. The parser
takes a `Vec<u8>` that it owns, so reading a file into memory is all a program needs (the demo
reads with `openat`/`pread64`). Embedding all six would add 3.1 MB to every binary that links
them; a desktop that wants one face built in can embed DejaVuSans (742 KiB) alone, and use
synthetic bold and oblique (`styled_bitmap`) for the rest, at the cost of their looks (see the
demo picture: real and synthetic are shown together).

## Plugging into boxes

`system/boxes` measures with gfx's 8 × 16 font at integer scale `s = 1..4` (`specs/Metrics.antt`
there: `adv s bold b = 8s` per byte, `ascent 13s`, `descent 3s`, `em 16s`, `line_gap 0`,
`measure`/`text_width` sums per byte). An adapter for this crate needs:

- a font handle in place of `s`: boxes' functions take `(s, bold, bytes)`; they would take a
  `&Font` (or a face index into a set: regular/bold/oblique/mono) and a pixel size `px`;
- `advance` per glyph rather than per byte: text must be decoded (UTF-8) first, so `measure`
  becomes `font::measure(&face, bytes, px)` (with kerning) and boxes' per-byte `measure` spec is
  replaced by `specs.measure`; words must still be measured whole (kerning across a break is
  dropped, which `measure` of each word does);
- `ascent`, `descent`, `line_gap` from `font::metrics(&face, px)`; `em = ascent + descent`;
- painting: `font::Font::glyph` bitmaps (`left`, `top`, `alpha`) blended at the pen position
  rounded to whole pixels, instead of gfx's 1-bit glyphs; bold is a real bold face or
  `styled_bitmap(…, bold = true, …)` with `styled_advance64`.

## Commands

    tools/rbuild run //font:font.dev            # iterate
    tools/rbuild build //font/...               # verdict (library, test, demo)
    tools/rbuild test //font:all
    tools/rbuild fetch //font/demo:font_demo /tmp/font_demo
    /tmp/font_demo render page.ppm data/DejaVuSans.ttf b:data/DejaVuSans.ttf …
    python3 -I model/check.py /tmp/font_demo data/*.ttf
    python3 -I model/fuzz.py /tmp/font_demo data/DejaVuSansMono.ttf 1500 --compare 2
