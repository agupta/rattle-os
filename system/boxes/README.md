# boxes: pixel layout for the browser

`boxes` lays out a box tree in exact integer pixels by CSS 2.1 normal flow (block and inline
formatting), hit-tests the result, makes a display list for a scrolled viewport and paints it on a
`gfx::Surface`: text in real fonts (UTF-8, alpha-blended glyphs), images scaled from pixel tables.
It knows nothing of HTML or CSS text: its input is a box tree with computed styles (see "Wiring"
for how html, css and dom feed it). No floats, positioning, tables, flex or grid.

Units: whole pixels, `u32` coordinates. Every computed position and size saturates at
`MAXC = 2^32 - 1` (`sat`, `sadd` in `specs/Metrics.antt`, `specs/Width.antt`); a stored size is
"saturated end minus start", so `x + w` is always the saturated end.

## Fonts (wave 48)

Layout and painting take the font as a parameter: any `F: Fonts` (`src/font.rt`), a trait with a
ghost member `fm : Self → specs.FM` (`specs/Metrics.antt`). `FM` is the font's meaning in the
specs: `width key px text` (the advance of UTF-8 `text` set in one piece, kerning inside it
included), `asc`, `desc`, `gap` (line gap) at `px` pixels for face key `key`. The trait's methods
are `width` (`ensures result ≡ (fm self).width key px text`), `vmet` (ascent, descent, gap, each
`≡` the `fm` value) and `glyphs` (the bitmaps to draw, `GlyphMask`: position, size and alpha bytes,
whose type invariant `fits` says `length alpha ≡ w * h`). The face key is
`key_of bold e = family × 4 + bold × 2 + italic` (family 0 sans, 1 serif, 2 mono).

- `Console` is gfx's 8 × 16 character font (all of gfx's code points, others a box) scaled by
  `s = min 4 (max 1 ((px + 8) / 16))`: advance `8s` per code point, ascent `13s`, descent `3s`, gap
  0; bold is the glyph smeared one font pixel right. `layout(items, vw, root)` is
  `layout_with(&Console::new(), …)`, so wave-44 pages lay out as before.
- `FontSet` (`src/fontset.rt`, spec `specs/Fonts.antt`) holds `font` crate faces (`font::parse`)
  for some of the 12 keys. A key without a face of its own is drawn by `fpick`'s first hit among:
  the exact face; the face of the same family and weight, upright, with synthetic oblique; the
  face of the same family and slant, regular weight, with synthetic bold; the family's regular
  face with what is missing; the same four in sans-serif; the sans-serif regular face (key 0)
  with what is missing; else the console font. Width is `font::measure` (words measured whole, so
  kerning inside a word counts) plus, for synthetic bold, `bold_k px` per code point; vertical
  metrics are `font::ascent`/`descent`/`line_gap`; glyphs come from `font::glyph_bitmap` or
  `font::styled_bitmap` placed along the pen (`styled_advance64`, kerning between pairs). The
  spec `fontset_fm` is written from `font`'s specs, and `FontSet`'s `width` and `vmet` are proved
  equal to it (`fs_width`, `fs_met`), so the layout theorems apply to it as to any `Fonts`.
- What `font` does not promise and `FontSet` checks at run time instead (no theorem depends on
  it): `font::styled_bitmap` has only a `value` clause; it lacks
  `ensures dims { (b : _) → result ≡ Some b → length b.alpha ≡ b.w * b.h }` and a `small` clause
  bounding `w`, `h`, `x0`, `y0`, so a synthetic-style glyph is kept only if its alpha length is
  `w · h` and its sizes are below 2^16 (else dropped). `font::glyph_bitmap`'s `small` bounds
  `x0`, `y0`, `w` but not `h`, so `h < 2^16` is tested too.

Vertical metrics: the em box is `asc + desc`; `line_height` 0 (normal) is the em box plus the
line gap; a line height below the em box counts as the em box; half the leading goes above.

Painting a word: `glyphs` gives one mask per code point, at the pen position relative to the
word's left edge and baseline; each becomes a mask operation in the text colour (opaque), and the
painter blends every pixel exactly: a channel `s` over `d` with coverage `a` (0..255) is
`(s·a + d·(255 - a) + 127) / 255` (`specs.blend1`; `a = 255` gives `s`, `a = 0` gives `d`).

## API (src/lib.rt)

- `Item`: the box tree as a list in document order: `Open(Style)`, `OpenX(Style, Ext)`, `Close`,
  `Text(Vec<u8>)` (UTF-8), `Image(w, h, id)` (a replaced box of intrinsic size `w × h` px),
  `Img(Style, w, h, id)` (an image sized by CSS: see below). `Open(s)` is `OpenX(s,
  Ext::initial())`.
- `Style` (unchanged from wave 44): `display` (0 inline, 1 block, 2 inline-block, 3 none, 4
  list-item); `width`, `height`, `min_*`, `max_*`, the four margins as `Len` (`kind` 0 auto, 1 px,
  2 %); padding and border widths per side (px); `border_box`; `text_align` (0 left, 1 right, 2
  center, 3 justify = left); `line_height` (px, 0 = normal); `font_size` (px); `bold`;
  `white_space` (0 normal, 1 pre, 2 nowrap, 3 pre-wrap, 4 pre-line); `color`, `background`,
  `border_color` (0xAARRGGBB, alpha 0 = transparent, else opaque); `list_style` (0 none, 1 disc,
  2 decimal) and `list_number` (0 = count automatically). Styles are computed: an inline
  element's `Style` replaces the text style while it is open.
- `Ext` (new in wave 48, `Ext::initial()` gives CSS's initial values): `family` (0 sans-serif, 1
  serif, 2 monospace), `italic`, `valign` (0 baseline, 1 top, 2 middle, 3 bottom, 4 text-top, 5
  text-bottom), `decoration` (bits: 1 underline, 2 line-through, 4 overline), `text_indent`
  (`Len`), `letter_spacing`, `word_spacing` (px), `hidden` (visibility: hidden); and, read by
  nothing yet, `overflow`, `opacity`, `radius`, `marker_outside`.
- `layout_with(&fonts, items, vw, root) -> Layout { frags, boxes, text, height }` for any
  `F: Fonts`; `layout(items, vw, root)` with the console font. `frags` in post-order (a box after
  its contents) with `kind` 0 block box, 1 line box, 2 word, 3 image, 4 list marker, `depth`,
  `src` (the item index), border box `x, y, w, h`, content box `cx, cy, cw`, margin box edges
  `mx0, mx1`, `want`, `brk`, a word's face `key`, size `px`, baseline `base` (from its top),
  `color`, `deco`, `ls` (letter-spacing), its bytes `text[off .. off + len]`, an image's `img`, a
  marker's `num`.
- `hit(&layout, x, y) -> Option<usize>`: the item of the deepest box under a point; `hit_frag`.
- `display_list(&layout, &fonts, npics, scroll_y, w, h) -> DisplayList { ops, masks }`:
  operations cut to the viewport: kind 0 fill a rectangle, 1 blend glyph mask `m` in a colour,
  2 draw picture `m` of the caller's table scaled to the rectangle `fw × fh` of which the part from
  `(ox, oy)` shows; `paint_list(&dl, pics, &mut surface)`; `paint(&layout, &fonts, pics,
  scroll_y, bg, &mut surface)`. `Picture::new(w, h, pixels)` (0xAARRGGBB, row after row, as
  `png::Image` holds them) checks the pixel count.
- `Console`, `FontSet` (`new`, `add(face, key)`), `blend`, `clip`, `text_width`, `scale_of`,
  `console_width`, `advance`, `ascent`, `descent`, `em`, `line_gap`.

## Layout rules (what the spec says)

- **Block width (CSS 2.1 §10.3.3)**, one formula for every case (`used_w`, `used_ml`, `used_mr`):
  width = specified (or containing width minus margins, padding and borders if auto), clamped by
  min/max-width (min wins); the space left goes to the auto margins (halved if both are auto),
  else to the right margin (over-constrained). Margins that are % use the containing block's
  width; `box-sizing: border-box` subtracts padding and borders.
- **Block height**: specified px; % of the containing block's height only if that is specified,
  else auto; auto = the content's extent (to the last line box or child's bottom margin edge);
  min/max-height clamp.
- **Margin collapsing**: exactly one case, adjacent block siblings (and a block after a run of
  line boxes and vice versa): the gap is the larger of the bottom and top margin. Not collapsed:
  parent with first or last child, empty blocks, through-collapsing. Margins are non-negative.
- **Inline formatting**: text is split at white space; `normal`, `nowrap`, `pre-line` collapse
  each run of white space to one space; `pre`, `pre-wrap` keep each white-space byte as a space's
  width; line feeds end the line in `pre`, `pre-wrap`, `pre-line`. Lines wrap greedily at soft
  wrap opportunities (white space, in `normal`, `pre-wrap`, `pre-line`); a word continued across
  inline elements is carried to the next line whole; a word wider than the line overflows.
  Line box height: the largest ascent plus the largest descent of its pieces and of the block's
  own font (the strut), each with half the leading; words and markers sit on the baseline.
  text-align left, right, center (justify = left). A word is measured whole (`fm.width` of its
  bytes: kerning inside it counts, none across white space or element boundaries). A list item
  with a marker starts its first line with an inside marker piece (disc: a square a third of the
  ascent high, centred in a space's width; decimal: the number's last three digits and a dot).
- **Images (wave 48)**: `Image(w, h, id)` is `w × h`. `Img(s, iw, ih, id)` is sized by its style
  (`img_w`, `img_h`, CSS 2.1 §10.3.2/§10.6.2 without min/max): `width` px or % of the containing
  block's content width, `height` px (a % height counts as auto); one of them auto keeps the
  intrinsic ratio `iw : ih` (rounded down; the intrinsic size if that side is 0); both auto give
  `iw × ih`. HTML's `width`/`height` attributes map to `width`/`height` px. The painter draws
  picture `id` of the table passed to `paint` scaled to the laid-out size by **nearest neighbour**
  (column `c` of the drawing shows column `c · pw / w` of the picture, row likewise), each pixel's
  alpha (times the operation's opacity, 255) blended exactly; an id not in the table is drawn as a
  grey placeholder box.
- **vertical-align (images)**: an image is placed by the `valign` of the innermost open element
  (wrap it in `OpenX(inline, ext)` to give it one): baseline (bottom on the baseline); top / bottom:
  the top / bottom of the block's strut (its own font's line, `t_a` above and `t_d` below the
  baseline), which is the line box's top / bottom unless something taller is on the line; middle:
  its centre half the x-height above the baseline, the x-height taken as half the ascent;
  text-top / text-bottom: the font's ascent / descent. Text always sits on the baseline.
- **text-indent**: a block's first line starts `text_indent` in (px, or % of its content width),
  marker included.
- **word-spacing, letter-spacing**: a space is `width(" ") + letter_spacing + word_spacing`; a
  word is its measured width plus `letter_spacing` per code point, and the painter moves glyph `k`
  of a word `k · letter_spacing` right.
- **text-decoration**: each word with `deco` bits gets lines `t = max 1 (h / 16)` thick across its
  width in its colour, from its em box (height `h`, baseline `base` below its top, descent
  `d = h - base`): underline at `base + d / 3`, line-through at `base - base / 3`, overline at the
  top. The gaps between words are not decorated.
- **visibility: hidden**: the element keeps its boxes; its text, marker, images, background and
  borders are not painted (colour 0).
- **List numbers**: a list item with `list_number` 0 is numbered one more than the last list item
  of the same containing block (each block's counter starts at 0, so each `<ol>` counts from 1);
  a non-zero `list_number` (e.g. `<ol start>`, `<li value>`) is used and the count goes on from it.
- display: none hides an element and everything in it; inline-block is laid out as inline (its
  box properties are ignored); blocks nested deeper than `MAXD = 65535` are laid out as inline.

## Wave 51 (boxflow): what changed

### Inline boxes, forced breaks, vertical-align against the line box (item 1)

* **Decorated inline elements** (an inline element with padding, borders or a background,
  `specs.deco_inl`): opening one adds a *start piece* (frag kind 5, as wide as its left border and
  padding, with the soft wrap opportunity of the white space before it), closing it an *end piece*
  (kind 6, right padding and border, no wrap opportunity before it). The element gets a number
  (`TS.ib`, from 1); every piece inside carries the innermost number (`Frag.ib`) and
  `Layout.ibs[n - 1]` (`IBox`) holds its paint: enclosing element, background and border colours,
  border widths, vertical padding, its font's ascent and descent. The painter
  (`display_list`, between block boxes and text) draws, for every line box and every element with
  a piece on it (outer elements first), the element's border box: horizontally over its pieces
  on that line, vertically from the line's baseline (`Frag.base` of the line box) up by ascent +
  top padding + top border and down by descent + bottom padding + bottom border; the left border
  only on the line of its start piece, the right one only on that of its end piece (CSS 2.1 8.6:
  `box-decoration-break: slice`). Vertical padding and borders do not change line heights
  (CSS 2.1 10.8.1).
* **Forced line breaks**: `Ext.line_break` (`<br>`): where such an element opens, the line being
  filled is emitted, even an empty one (a strut-high line), and pending white space is dropped.
* **vertical-align top / bottom** (`Ext.valign` 1, 3) on images are now aligned with the finished
  line box (CSS 2.1 10.8): the baseline-aligned pieces and the strut set A and D; the line box is
  `max(A + D, heights of top/bottom pieces)` high; top pieces start at its top, bottom pieces end
  at its bottom. (Wave 48 placed them against the strut.)
* Line frags now record `base` (A, the baseline's distance from the line top) and `want` (the
  width of their pieces before the text-align offset); block frags record their background,
  border colour and border widths (`Frag.bg`, `bc`, `bt`, `br`, `bb`, `bl`), for later waves'
  frag-driven painting.
* **Inline-block** is still laid out as inline (see "missing").

### Margin collapsing (item 2, CSS 2.1 8.3.1)

* **Parent and first child**: a `display: block` element with no top border or padding whose
  first content (past white-space-only text that makes nothing: a collapsing mode that does not
  keep line feeds) is a block starts below the largest of its own top margin and the chain of top
  margins of that block and, while each is `display: block` with no top border or padding, of its
  first block in turn (`specs.fc_go`); the child then starts at the parent's content top
  (`Cur.ab`). Only pixel margins collapse so: a percentage top margin ends the chain (not
  collapsed). A list item contributes its margin but its children are not looked at.
* **Parent and last child**: a block with no bottom padding or border and no specified height
  (`specs.bthru`) ends at its last child's bottom border edge and passes the larger of its own
  and that child's bottom margin on as the pending margin. (A `min-height` that enlarges it does
  not stop the collapse: a simplification.)
* **Collapsing through**: a block with no frags in it, no vertical padding or borders and used
  height 0 (`specs.thru`) gets a 0-high frag at the cursor where it opened; the cursor stays and
  the pending margin becomes the largest of the one before, its top margin (unless already
  counted in its parent's top) and its bottom margin. (Its bottom margin does not also join its
  parent's top margin when it is a first child.)
* **Negative margins: missing.** boxes' `Len` has no sign (css's `Len.neg`); css's `to_boxes`
  maps negative margins to 0.

`placed` keeps its wording: each of these places a box at or below the previous bottom (`hi ≤
b.y`), so no claim had to change (`f_top-facts`, `tb-facts`, `close-top` in `lemmas/Block.antt`).

### Overflow clipping (item 3)

* `Ext.overflow` other than 0 (css: hidden 1, auto 2, scroll 3, clip 4; all read as hidden, no
  scrolling or scrollbars) clips everything painted inside the block (its descendants' boxes,
  inline decorations, words, images, markers) to its padding box, nested clips intersecting.
  The block's own background and borders are clipped only by the blocks around it.
  `display_list` reads the frags from the last back (a block frag comes after everything in it)
  with a stack of clip windows, giving every frag and every box (through `Frag.slot`) its window;
  `push_op` cuts each operation to its window before `clip` cuts it to the surface, keeping
  `ox`, `oy` (how much was cut at the left and top) and `fw`, `fh` (the whole size), so glyph
  masks and scaled pictures stay in place.
* Proved: `inside` (`display_list`'s every operation lies in the surface) keeps its wording.
  **Not proved**: that every operation lies inside its clip window (tested: the model's painter
  clips the same way and the pixel cross-check covers it; unit test `overflow_clips`).
* Explicit `height`, `min-height` and `max-height` with overflow: heights were already laid out
  (wave 44); content taller than the box now paints clipped when `overflow` is set.

## What is proved

Every function equals its spec function (`ensures { result ≡ specs.… }`), and the crate is
`#![total]`: every function terminates and none can panic.

- `layout_with`'s clause **`placed`** (`specs.Placed vw result.frags`, theorem `layout-placed fm`
  in `lemmas/Block.antt`; predicate in `specs/Geometry.antt`), **for every font**: the theorem
  takes the font's `FM` as a parameter and assumes nothing about it (every metric is cut at
  `top_px` where it enters the layout, and the piece facts it needs, `up ≤ a` and
  `bh ≤ up + dn`, hold by arithmetic for any ascent, descent, width and line height). The frags
  are a forest `Blocks` in the viewport, built only by
  - `b_box`: a block box at depth d whose margin box starts at or right of its containing block's
    content left edge, whose border box lies in its margin box, and whose margin box ends at or
    left of the content right edge **unless** the containing width is less than what the style
    asks for (`want`); its top is at or below the bottom of the sibling before it; its children
    form a forest of the same kind in its own content box, one level deeper;
  - `b_line`: a line box spanning its containing block's content width, at or below the sibling
    before it, whose pieces (words, images, markers) are in order left to right, each inside the
    line box vertically (`Words`), and each ending at or left of the line's right edge **unless**
    no piece after the first has a soft wrap opportunity before it (`NoBrk`). A first line
    indented by `text_indent` and images placed by `vertical-align` are covered by the same
    statement.
- `layout_with`'s clause **`covered`** (`layout-covered fm`, `lemmas/Cover.antt`), for every
  font: `words_text result.text result.frags ≡ visible items`: the words, in frag order, show
  exactly the non-white-space bytes of the text runs outside display:none elements, each once, in
  order (`Img` and `OpenX` items included; visibility:hidden text is still "shown", in colour 0).
- `layout` (console font): the same two clauses.
- `hit`'s clause **`deepest`** (`hit-deepest`, `lemmas/Paint.antt`), unchanged.
- `clip`'s and `display_list`'s clauses **`inside`**: every operation of a display list (fills,
  glyph masks, pictures, decorations) lies inside the `w × h` surface, for every font.
- `paint_list`'s clauses **`size`** and **`pixels`**: the surface keeps its size, and pixel
  `(px, py)` ends as `paint_all masks pics ops px py old` says (`specs/Paint.antt`): the
  operations folded over the old pixel in order, a fill setting `color % 2^24` inside its
  rectangle, a mask blending the colour with coverage `cov_at · opacity / 255` (`mask_px`), a
  picture blending its nearest-neighbour pixel with its alpha (`pic_px`), exactly; a mask or
  picture index not in the lists changes nothing. Proved through `blend_mask`'s and `blend_pic`'s
  own `pixels` clauses (loop invariants with gfx's `Agrees`/`painted`, `proofs/Paint.antt`).
  `paint` keeps the surface's size.
- `FontSet`: `width ≡ fontset_fm.width`, `vmet ≡` the font's ascent/descent/line gap (cut at
  `top_px`), from `font`'s `measure`, `ascent`, `descent`, `line_gap`, `bold_k` clauses; `pick ≡
  fpick`. `Console`: `width ≡ cwidth`, `vmet` the console metrics. Every `GlyphMask` either one makes
  satisfies `fits` (`length alpha ≡ w · h`).

Machine invariants used: `Inv` (`lemmas/Block.antt`: each open block frame's level is a forest
ending at its cursor, the innermost level too, and the line being filled fits or cannot break:
`LOk`), `CI` (`lemmas/Cover.antt`: the words emitted and those on the line tile the text read).

### The theorems' wording, wave 44 → wave 48

| clause | wave 44 | wave 48 |
|---|---|---|
| value | `layout(items, vw, root)`: `result ≡ specs.layout items vw root` | `layout_with<F: Fonts>(fonts, items, vw, root)`: `result ≡ specs.layout (F-Fonts.fm fonts) items vw root`; `layout`: `result ≡ specs.layout specs.console_fm items vw root` |
| placed | `specs.Placed vw result.frags` (lemma `layout-placed items vw s`) | the same clause, on both functions (lemma `layout-placed fm items vw s`, for every `fm : FM`) |
| covered | `words_text result.text result.frags ≡ visible items` (`layout-covered items vw s`) | the same clause (`layout-covered fm items vw s`, for every `fm`); `visible` skips `Img` like `Image` and reads `OpenX` like `Open` |
| deepest | `hit`: unchanged | unchanged |
| inside | `display_list(l, sy, w, h)`: `AllIn w h result` (rectangles) | `display_list(l, fonts, npics, sy, w, h)`: `AllIn w h result.ops` (operations) |
| pixels | `paint_list(rs, s)`: pixel ≡ `fill_all rs px py old` (last rectangle containing it) | `paint_list(dl, pics, s)`: pixel ≡ `paint_all dl.masks pics dl.ops px py old` (fills, exact alpha blends of masks and pictures, in order) |

### The theorems' wording, wave 48 → wave 51

All five keep their wording: `placed` (`specs.Placed vw result.frags`, `layout-placed`),
`covered` (`words_text result.text result.frags ≡ visible items`, `layout-covered`), `deepest`
(`hit`), `inside` (`AllIn sw sh result.ops`), `pixels` (`paint_list`). What they now cover:

- `placed`: start and end pieces of decorated inline elements are pieces of their line (kinds 5
  and 6 satisfy `2 ≤ kind`), in order and inside the line box; pieces aligned top/bottom lie
  inside the line box, which is `max(A + D, their heights)` high (`VB`, `Bnd`, `bnd-fold`, `vert`,
  `words-pf` in `lemmas/Line.antt`); forced breaks emit lines like line feeds (`inv-open_el`);
  absorbed first children start at the cursor, blocks collapsing through are 0 high at the cursor
  where they opened, parents ending at their last child keep `hi ≤ b.y` (`f_top-facts`,
  `tb-facts`, `close-top` in `lemmas/Block.antt`).
- `covered`: start and end pieces carry no text (`ci-spacer`, `ci-end_inl`, `ci-open_inl` in
  `lemmas/Cover.antt`); the `step` of every lemma takes the items after the current one (for the
  first-child lookahead) and `visible` is unchanged.
- `inside`: every operation, now cut to its clip window first, still lies in the surface
  (`push_op`).

## What is only tested

- Which operations the display list makes (glyph masks at the pen positions, decorations, marker
  squares, placeholders, the picture's placement): only that they are inside the surface is
  proved, and what painting them does to each pixel. `model/model.py` is a Python model of every
  spec function with the console font and of the display list and painter; `model/check.py` runs
  the demo on random pages (seeded, generated identically in Rattle and Python: wave-48
  properties on random spans and blocks, CSS-sized images with the picture or the placeholder,
  automatic list numbers; wave 51: decorated and nested spans, `<br>` elements, thin-topped and
  thin-bottomed blocks, first-child blocks, empty blocks, `overflow` on blocks) and compares the
  PPMs byte for byte: in wave 51, 100 pages (seeds 1-100) are identical (see the final report). The model has no TrueType rasteriser, so pages set in `FontSet` are only
  looked at (the demo's DejaVu page).
- Unit tests (`src/tests.rt`): widths and centring, margin collapsing, wrapping and right
  alignment, pre and images on the baseline, list markers and hits, painting with scroll; CSS
  image sizes, picture scaling and alpha, `blend`; text-indent, word/letter-spacing, decoration
  fields, vertical-align top/bottom, visibility; list counters; wave 51: `inline_boxes`,
  `line_breaks`, `valign_line_box`, `margin_collapsing`, `overflow_clips`.
- That the rules match browsers: the spec is written from CSS 2.1, and the tests' expected numbers
  were worked out by hand from it; no browser was compared.

## What is not established or missing

- **Floats (wave 51 item 4): missing.** Obstacle: `placed` for floats needs (a) line boxes whose
  left edge and width vary per line (shortened by floats): today `b_line` fixes `l.x ≡ cx`,
  `l.w ≡ cw`, and `LOk`, `emit-top`, `words-pf` and the code's line filling all read the
  context's `cx`/`cw`, so the line-filling invariant has to be redone against an available width
  per line; and (b) a statement of float disjointness over a block formatting context, whose
  floats sit at different depths of the frag forest: `Blocks` would have to carry the BFC's float
  rectangles across nesting levels (or a second invariant over `St` would). Neither was started:
  no float code is in this wave. `Ext` has no `float`/`clear` fields yet; css's `float` (65) and
  `clear` (66) have no counterpart.
- **Positioning (item 5) and tables (item 6): missing** (not started). css's `position` (67),
  `top/right/bottom/left` (68–71), `z-index` (72) have no counterpart.
- **Inline-block: missing** (still laid out as inline, its box properties ignored). An atomic
  inline-block needs a sub-layout of its contents (shrink-to-fit widths from two sub-layouts),
  i.e. layout calling itself from inside `step`; the spec can take it as a fuel-indexed parameter,
  but the code's `step → open_el → layout` recursion and the `placed` forest for a piece that
  holds a forest (a `Pcs`/`Blocks` mutual inductive) were more than this wave had room for.
- **Negative margins: missing** (boxes' `Len` has no sign; map css's negative margins to 0).
- Inline boxes: vertical-align applies to images only (text and markers stay on the baseline);
  no sub/super or lengths; the inline box's vertical extent is its font's em box (not the line
  height), drawn from the line's baseline; a decorated element that holds blocks is not split
  around them. Decorations are per word and placed from the em box. Negative text-indent and
  spacing are not representable (`u32`).
- Margin collapsing: only pixel top margins join a parent's top margin (a percentage ends the
  chain); a list item's children are not looked at; an empty first child's bottom margin does not
  join its parent's top; `min-height` does not stop a parent/last-child collapse.
- Overflow: every non-visible value clips like hidden (no scrolling, no scrollbars); that each
  operation lies inside its clip window is only tested.
- Outside list markers, opacity, border-radius (`Ext` fields nothing reads yet); flex, grid;
  justify; hyphenation or breaking inside words; % heights against auto heights (treated as auto);
  min/max sizes of images.
- Vertical containment: a child may extend below its parent when the parent's height is fixed;
  nothing claims otherwise.
- The glyphs a `Fonts` returns are not tied to its `width` by any theorem (only their bitmaps'
  sizes are promised): a font could draw outside the advance it reported.
- The demo's I/O is only proved safe.

## Mutation checks

Wave 44: each mutation changed the code and its spec together (so code ≡ spec still held) and
the build was run; each failed in the theorem it targets, then the change was reverted:

| mutation (code and spec) | theorem | how the build failed |
|---|---|---|
| `f_top` starts a block 1 px above the cursor | `placed` (siblings stacked) | omega in `open-top`: `f.saved.y ≤ f.y` fails |
| `f_right` 1 px wider than width + padding + borders | `placed` (horizontal containment), `width-fits` | omega: margin box end `≤ cx + cw` fails |
| `emit` leaves the cursor at the line's top | `placed` (lines ordered, disjoint) | `emit-top`: the forest's bottom is not the cursor |
| a word's top ignores its ascent (`sadd y a`) | `placed` (glyphs inside their line box) | omega in `words-pf`: piece bottom `≤` line bottom fails |
| a non-white-space byte stored twice in `text` | `covered` | the coverage lemmas (`cov-byte_step`) no longer type-check |
| `pick` keeps the shallower frag | `deepest` | `good-pick` no longer type-checks (it follows the spec's branches) |
| `clip` does not cut the right edge | `inside` | goal `returns-clause-inside` unproved |
| `paint_list` fills each rectangle 1 px wider | `pixels` | the loop invariant `loop-r` is not preserved |

The last two of the first six fail by structure rather than by a false inequality: the lemmas
restate the spec's branches, so changing the spec breaks them where they are stated.

Wave 48 (code only unless said; each built with `tools/rbuild build //boxes:boxes`, then
reverted):

| mutation | theorem | how the build failed |
|---|---|---|
| `blend_mask` reads the mask one column to the right (`+ 1`) | `pixels` (mask blending) | `proofs/Paint.antt`: the column step's `vg` no longer matches `mask_v` (types differ at `ox + 1`) |
| `clip` does not cut the right edge (`x1 = xe`) | `inside` | goal `returns-clause-inside` of `clip` unproved |
| an image's descent 0 (`dn = 0`, code and spec) | `placed` (pieces inside their line box) | omega in `inv-image_run`: `bh ≤ up + dn` fails (`bh = 1`, `up = 0`) |
| the console glyph's alpha one byte longer than `w · h` | `GlyphMask`'s `fits` | `console_glyph`'s loop invariant `length alpha ≡ w · h` fails at entry |
| `word_piece` ignores letter-spacing (code only) | `word_piece ≡ specs.word_piece` | goal `returns` of `word_piece` unproved |

Wave 51:

| mutation | theorem | how the build failed |
|---|---|---|
| `ptop` puts a vertical-align: top piece 1 px low (code only) | `ptop ≡ specs.ptop` | goal of `inline-ptop` unproved |
| a vertical-align: bottom piece starts at the line box's bottom (`sadd y hh`, code and spec) | `placed` (pieces inside their line box) | omega in `vert` (`lemmas/Line.antt`): piece bottom `≤ sadd y H` fails |
| an inline element's start piece is a word (kind 2, code, spec and lemmas) | `covered` | `ci-open_inl`: `eqb p.kind 2 ≡ false` is `true ≡ false` |
| an absorbed first child starts 1 px above the cursor (`c.y - 1`, code and spec) | `placed` (siblings stacked) | omega in `f_top-facts`: `c.y ≤ f_top c s` fails |
| `push_op` makes a clipped operation 1 px wider than `clip`'s window | `inside` | `AllIn` of the pushed op: `r.x + (r.w + 1) ≤ sw` does not follow |


## How css's `Style` maps onto boxes' `Style` and `Ext`, and what css lacks

css (`system/css`) computes per element: `color`, `background`, `weight`, `italic`,
`decoration`, `lines`, `align`, `display`, `white_space`, `margin_left`, `padding_left`, `size`,
`transform`, `visibility`, `list_style`, `margin_top`, `margin_bottom`. Mapping:

| css | boxes |
|---|---|
| `color`, `background` (0xAARRGGBB, 0 transparent) | `color`, `background` (same encoding) |
| `weight` ≥ 600 | `bold` |
| `italic` | `Ext.italic` |
| `decoration` / `lines` | `Ext.decoration` (1 underline, 2 line-through, 4 overline) |
| `visibility: hidden` | `Ext.hidden` |
| `align` (0 left, 1 right, 2 center, 3 justify) | `text_align` (same codes; justify laid out as left) |
| `display` 0 inline, 1 block, 2 list-item, 3 none | `display` 0, 1, 4, 3 |
| `white_space` (0..4) | `white_space` (same codes) |
| `size` (class 0..7, 8 smaller, 9 larger, resolved by css) | `font_size` in px through a table, e.g. 9, 10, 13, 16, 18, 24, 32, 48 |
| `margin_left`, `margin_top`, `margin_bottom` (px) | `Len { kind: 1, v }` |
| `padding_left` (px) | `padding_left` |
| `list_style` 0 disc, 1 numbered, 2 none | `list_style` 1, 2, 0; `list_number` 0 (boxes counts) |
| `transform` | no counterpart (apply it to the text bytes before layout) |

Wave 51 additions to the input types (all additive; `Ext::initial()` gives the defaults) and what
css's `to_boxes` should map onto them:

| boxes (wave 51) | default | css's `to_boxes` should map |
|---|---|---|
| `Ext.line_break: bool` | `false` | `true` for a `<br>` element (instead of `Text(b"\n")` in pre-line) |
| `Ext.overflow: u8` (now read) | 0 | css `overflow` (64): 0 visible, 1 hidden, 2 auto, 3 scroll, 4 clip (all non-zero clip like hidden) |
| `Ext.valign` 1 / 3 (now against the line box) | 0 | css `vertical-align` top → 1, bottom → 3 (others as in wave 48) |
| `Style.padding_*`, `border_*`, `background`, `border_color` on `display: 0` elements (now read) | 0 | the inline element's computed padding, borders and colours (`to_boxes` dropped % paddings to 0: keep doing so, or resolve them against the containing block's width) |
| `Style.margin_top`/`margin_bottom` kind 1 (px) on blocks | | as before; parent/child collapsing uses them (percentage top margins are not collapsed with a parent) |

Output additions (not inputs): `Frag.ib`, `bg`, `bc`, `bt`, `br`, `bb`, `bl`, `ov`, `slot`;
line frags' `base` and `want`; frag kinds 5 and 6; `Layout.ibs` (`IBox`). Nothing existing was
renamed or re-shaped; `Style`, `Len`, `Item`, `layout_with`, `display_list`, `paint_list`, `hit`,
`FontSet`, `Picture` are unchanged.

css lacks, for a later wave: `font-family` (for `Ext.family`), `vertical-align`, `text-indent`,
`letter-spacing`, `word-spacing`; `width`, `height`, `min-/max-*`; `margin-right`; percentages
and `auto` for margins; `padding-top/right/bottom`; borders; `box-sizing`; `line-height`;
`display: inline-block`. Until then the caller fills those with the initial values.

## Wiring html + css + dom into boxes (plan)

1. html parses into dom's tree; css's cascade gives each element its computed `Style` and `Ext`
   (inheritance done, as boxes expects).
2. A walk of the dom tree in document order emits `OpenX(style, ext)` for an element, `Text(bytes)`
   for a text node, `Img(style, w, h, id)` for `<img>` (intrinsic size from the decoded image,
   `width`/`height` attributes and CSS sizes in `style`, `id` its index in the page's pictures),
   and `Close` after an element's children. `<br>` becomes `OpenX(style, ext)` with
   `ext.line_break = true`, then `Close` (wave 51).
3. Fonts: parse the system's faces once into a `FontSet` (`add(face, key_of(bold, family,
   italic))`); `layout_with(&fonts, items, viewport_width, root_style)`; keep the `Layout` and a
   table from item index to dom node, so `hit(x, y + scroll)` gives the node under the mouse.
4. Decode images with `png` into `Picture::new(w, h, pixels)` (same 0xAARRGGBB layout), and
   `paint(&layout, &fonts, &pictures, scroll, bg, &mut surface)`; `layout.height` sets the scroll
   range.

## Files

- `src/`: `lib.rt` (types), `font.rt` (`Fonts`, `Console`), `fontset.rt` (`FontSet`), `width.rt`,
  `flow.rt` (block machine), `inline.rt` (inline formatting), `hit.rt`, `paint.rt`, `tests.rt`.
- `specs/`: `Metrics` (`FM`, `console_fm`, `key_of`), `Fonts` (`fpick`, `fontset_fm`), `Width`,
  `Inline`, `Flow` (the machine), `Geometry` (`Placed`), `Cover` (`visible`, `words_text`), `Hit`,
  `Paint` (`blend`, `mask_px`, `pic_px`, `paint_all`).
- `lemmas/`: `Line` (line facts), `Block` (`width-fits`, `Inv`, `layout-placed`), `Cover`
  (`layout-covered`), `Paint` (`hit-deepest`, `allin-snoc`, `painted-here`).
- `proofs/`: loop invariants and the clause answers (`Paint.antt`: the blending column steps).
- `demo/`: `boxes_demo OUT.ppm [DIR/ | SEED]`: the sample page in the console font, in the DejaVu
  faces of DIR (e.g. `system/font/data/`), or a random page.
- `model/`: the Python model and the cross-check.

Build: `tools/rbuild build //boxes/...`; tests: `tools/rbuild test //boxes:all`; demo:
`tools/rbuild fetch //boxes/demo:boxes_demo D && D out.ppm system/font/data/`; cross-check:
`python3 model/check.py D OUTDIR 1 100`.
