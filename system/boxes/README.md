# boxes: pixel layout for the browser

`boxes` lays out a box tree in exact integer pixels by CSS 2.1 normal flow (block and inline
formatting), hit-tests the result, makes a display list for a scrolled viewport and paints it on a
`gfx::Surface`: text in real fonts (UTF-8, alpha-blended glyphs), images scaled from pixel tables.
It knows nothing of HTML or CSS text: its input is a box tree with computed styles (see "Wiring"
for how html, css and dom feed it). Floats and clear (wave 53); no positioning, tables, flex or
grid.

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
  (`Len`), `letter_spacing`, `word_spacing` (px), `hidden` (visibility: hidden), `overflow`
  (wave 51), `line_break` (wave 51); wave 53: `float` (0 none, 1 left, 2 right) and `clear` (0
  none, 1 left, 2 right, 3 both), both 0 in `Ext::initial()`; read by nothing yet: `opacity`,
  `radius`, `marker_outside`.
- `layout_with(&fonts, items, vw, root) -> Layout { frags, boxes, text, height }` for any
  `F: Fonts`; `layout(items, vw, root)` with the console font. `frags` in post-order (a box after
  its contents) with `kind` 0 block box, 1 line box, 2 word, 3 image, 4 list marker, `depth`,
  `src` (the item index), border box `x, y, w, h`, content box `cx, cy, cw`, margin box edges
  `mx0, mx1`, `want`, `brk`, a word's face `key`, size `px`, baseline `base` (from its top),
  `color`, `deco`, `ls` (letter-spacing), its bytes `text[off .. off + len]`, an image's `img`, a
  marker's `num`. Wave 53: `Frag.fl` (a float's side, 0 for every other frag), `layer` (0 for
  the flow, one more inside each float, at most 255), `bfc` (the block formatting context a
  block or line lies in: 0 the page's, else one more than the item index of the float or
  overflow block that makes it), `nf` (a line box: how many floats had been placed when it was
  laid out); `Layout.floats: Vec<FBox>` (each float's margin box `x, y, w, h`, `side`, `bfc`,
  containing block `cx, cw`, the top it could not go above `top0`, and its item `src`), in the
  order they were placed. `BoxPaint.layer`, `LSpan` (a line's top, left edge, width).
- `hit(&layout, x, y) -> Option<usize>`: the item of the box under a point in the highest layer
  (a float over the flow), the deepest among those; `hit_frag`.
- Wave 56: `layout_full(&fonts, items, vw, vh, root) -> Layout` (inline-blocks, tables,
  positioning: see "Wave 56" below; `vh` is the viewport height fixed boxes are placed in);
  `plain(items) -> bool` (`specs.plain`: none of those features is used, and then
  `layout_full` is `layout_with`); `hit_at(&layout, x, y, scroll_y)`: `hit` with fixed boxes
  where they are seen when the page is scrolled `scroll_y` (`x, y` page coordinates). `Ext` gains
  `vbase`, `position`, `off_top/right/bottom/left`, `off_neg`, `z_index`, `colspan`, `bspace`
  (`Ext::initial()`: all 0/auto); `Style.display` gains 5 table, 6 inline-table, 7 row group, 8
  row, 9 cell, 10 caption, 11 column (group) (all read by `layout_full` only); `Frag.fix` and
  `BoxPaint.fix` (fixed content: painted and hit without the scroll offset); frag kind 7 (a
  placeholder: hit, never painted).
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
- **Floats (wave 53, CSS 2.1 §9.5, §10.3.5)**: an element with `Ext.float` 1/2 (any display but
  none) is a block box out of the flow (`open_float`, `specs/Flow.antt`; `specs/Float.antt`):
  the line being filled ends; its auto horizontal margins are 0; its width is the specified one
  or, if auto, shrink-to-fit: `min(available, preferred)` clamped by min/max-width, the
  preferred width read ahead from its items (`fit_w`: words in the float's own font and images
  side by side a space apart, a new line at each block box, float and forced break, a block or
  float with a width counted with that width); its margin box goes at the first band, from the
  cursor (plus the pending margin) and no higher than the top of any earlier float of the same
  context or the bottom of the floats it clears, where it fits beside the floats already there
  (`band`, `fl_y`), at the left edge of the room (left float) or its right edge (right float),
  or at the containing block's left edge when nothing fits (`fl_x`). It is a block formatting
  context of its own (its floats do not affect lines outside it, and it grows to hold them) in
  a layer one above its context's, painted after it.
- **Lines beside floats**: a line is filled against `lavail`, the room of the first band from
  the cursor as high as the block's strut; when emitted, its box is placed by `lplace`
  (`specs/Inline.antt`, `lspan`) for its real height and the width of its pieces: at the first
  band from the cursor where the room between the floats of the context is wide enough (or no
  float meets the band), spanning that room. A line taller than its strut can so go lower than
  the band it was filled for.
- **clear**: a block (or float) with `clear` starts at or below the bottom of every float of its
  context on that side (both: either) placed before it (`Cur.cl`, `f_top`, `fl_y0`). Its margins
  are not collapsed with a parent's (the margin chain stops at it).
- **Block formatting contexts**: a block with `overflow` other than visible makes one: its
  children's margins do not collapse with it; it grows at its close to hold its floats
  (`grow`); and if floats of its context reach below its top, it goes beside them, its
  containing block narrowed to the room they leave from its top down (`bfc_set`, `icx`, `icw`),
  when its style's width (margins, padding, borders, specified or min width) fits there; else it
  goes below them (clear both). Without floats it is laid out exactly as before.
- **Painting and hits in layers**: `display_list` paints layer by layer (each layer's boxes,
  inline boxes, then content), so a float's background covers the flow under it; `hit` takes the
  highest layer, then the deepest box.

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

## Wave 53 (floats): what changed

1. Per-line available width: lines are placed by `lplace` (top, left edge, width) and filled
   against `lavail`; `placed`'s line clause says the line lies in `[cx, cx + cw]` (an interval)
   instead of spanning exactly `cx, cw`. Without floats nothing moved.
2. Floats: `Ext.float`, the float state `St.flog` (`FBox`), placement (`band`, `fl_x`), layers,
   and two new clauses on `layout_with`/`layout`: `floats` and `clear` (below).
3. `clear`, block formatting contexts for `overflow` (containment, beside or below floats, no
   margin collapsing through them), shrink-to-fit width for floats with width auto.
4. render maps css's `float` and `clear` onto `Ext` (`ext_of`); corpus pages 21-24 (render).

Items 5-7 of the wave (inline-block, positioning, negative margins) were not started: see "not
established".

## Wave 56 (boxpos): what changed

`layout_with` and its theorems are unchanged. The new entry point `layout_full` lays a page out
with three features `layout_with` does not know, by driving the same proved machine (`init`,
`step`, `close_el`, `bound`, now `pub(crate)` in `flow.rt`) item by item and composing runs
(`src/compose.rt`, about 1500 lines):

1. **Inline-block** (`display` 2 without a float). Its width is shrink-to-fit (`fl_u`, the float
   rule: `min(max(least, available), preferred)`) unless given; its contents are laid out by a
   nested run as a block of that width; in the outer run it is an `Image` of its margin box in an
   inline wrapper with `valign` 6 and `vbase` = the nested run's last line's baseline (CSS 2.1
   §10.8.1; the bottom margin edge with no line or `overflow` 1-3; `overflow` 4 keeps the line's
   baseline, which render uses for text fields). After the run the image frag becomes kind 7 and
   the nested frags are spliced in just before it (moved, one level deeper, their box slots,
   inline-box numbers and text offsets renumbered). `vertical-align` 1-5 apply as for images.
2. **Tables** (`display` 5, inline-table 6; `table()`): anonymous rows and cells (§17.2.1:
   cells outside a row, other content outside a cell; white space between parts dropped; row
   groups looked through; columns skipped); automatic layout (§17.5.2.2 simplified): each cell's
   least width (laid out at width 0) and preferred width (`fit_w`), a px cell `width` a floor;
   spanning cells (`colspan`, at most 256 columns) add what they lack equally; the table width
   is `min(preferred sum, available)` but at least the least sum (or its `width`, at least the
   least sum); `distribute` shares it in integers (in proportion to the preferred widths above
   them, else between least and preferred in proportion to the difference; the rounding
   remainder to the last column). `border-spacing` (`bspace`) around every cell; cell padding,
   borders and background; every cell stretched to its row's height (a px row `height` a floor);
   `vertical-align` middle (2) and bottom (3) move the cell's content, others (baseline
   included) stay at the top; captions above the table at its width. A table is a block
   placeholder of the table's size in the flow, an inline-table an inline-block.
3. **Positioning**. `relative` (and `sticky`, laid out as relative): the box (or an inline
   element's pieces) moved by `left` (else `-right`) and `top` (else `-bottom`) after the run,
   percentages of the containing block's width (vertical percentages count as 0), into layer
   128 + z-index. `absolute` and `fixed`: taken out of the flow (a 0 × 0 placeholder on a line
   marks the static position), laid out after the run against the padding box of the nearest
   positioned ancestor (the box around its pieces for an inline ancestor), else the run's area
   (the page: the viewport width × max(page height, viewport height)); `fixed` against the
   viewport (in nested runs it acts as absolute). Horizontally §10.3.7: `left`+`width`, `right`
   +`width`, `left`+`right` (width the rest), auto `width` with one side auto is shrink-to-fit,
   both auto margins centre when `left`, `right` and `width` are all given, all auto keeps the
   static position; vertically §10.6.4: `top`, else `bottom` (needs the height, laid out first),
   else static; `top`+`bottom` with auto `height` stretch it; % heights against the containing
   block. Positioned content is in layer 128 + clamp(z-index, -127..127) (z-index auto = 0), so
   it paints over the flow and floats, higher z-index over lower, then in document order; hits
   follow the same layers. Fixed content carries `fix` and is painted (`display_list`) and hit
   (`hit_at`) without the scroll offset.

The painter (`display_list`) now paints every layer up to the highest of boxes **and** frags
(positioned content may hold no box), finds the inline boxes of a line only among that line's own
pieces (depth exactly one more: an inline-block's nested lines are skipped), and never paints
kind 7.

## Wave 59 (boxproof): what changed

`src/compose.rt` was rewritten so that every function equals a spec function
(`specs/Compose.antt`, about 1300 lines): **`layout_full ≡ specs.layout_full fm items vw vh root`**
for every page, not only plain ones. The driver is the same composition as in wave 56, written
so that each piece is a total function of its inputs:

- the run is `rfold dstep` over the item indices (`rfold f s k n` = `f` applied at `k, k + 1,
  …, k + n - 1`; lemma `rfold-step` in the default tactic); the driver state `DS` holds the
  machine state, the waiting layouts (`Sub`), the absolutely positioned boxes (`Abs`), the
  relatively positioned ones (`Rel`), the open ancestors (`Anc`), the next placeholder id and the
  first item not yet skipped;
- the recursion is `drive fm (suc f) items = cond (mode = 1) (table fm (drive fm f items) …)
  (dflow fm (drive fm f items) …)`: every nested run (an inline-block, a table and its cells and
  captions, a positioned box) is `drive` with one less fuel, passed to the step specs as a
  function `R` (`Run`); fuel 0 is the machine alone (`flow_only`);
- signed offsets (`left`, `top`, negative ones) are carried biased (`BIAS + v`, `bpos`, `bneg`,
  `badd`, `bsub`, `addb`, all saturating), so the specs need no integers (only `zlayer` reads the
  `i32` z-index);
- **tokens**: an inline-block's placeholder on its line is now a word piece (kind 2, its image id,
  `off` and `len` its nested text) and the nested run's text goes into the outer text there; a
  table gets a 0 × 0 word frag (`push_token`, at the place its block frag will have) carrying the
  table's text. `splice` replaces each token by its nested frags (text offsets moved by the
  token's `off`); an inline-block's token then becomes the kind 7 frame as before. So the text
  of a page is read in order, and the words keep tiling it (the base of item 2).

Behaviour: pixel-identical to wave 56 on the model's random pages (300 plain and 600 wave-56
seeds compared old model against new model, frags and pixels) except for one fix: an absolutely
positioned box's placeholder is found by its id **and its item** (`static_of`): placeholder ids
are numbered per run, so a nested inline-block could carry the same id and the static position
was taken from it (seed 1000089: a fixed box 88 px too high). Other changes nobody sees: a table
uses a placeholder id; frags' `off`/`len` of kind 7 frames and the order of `text` differ.

Chrome fixes (wave 59, item 5; code, spec and model together, compared with headless Chrome on
`file://` copies of the corpus pages):

- **A table beside floats** (`dt_go`, `dt_m`, `t_room`, `tph_ext2`): with no `clear` and a float
  of its context reaching below its top, a table is a block formatting context's root (CSS 2.1
  9.5, 17.4): it is laid out in the room the floats leave (`bfc_r - bfc_l`) and placed beside
  them (its placeholder has `overflow` 1, so `bfc_set` narrows its containing block), or, when
  its content does not fit there, laid out at the full width and placed below them all. Before,
  the table took the full width and overlapped the float. Table `width: auto` was already
  shrink-to-fit capped by the containing block (`t_wc`: min(sum of maximum widths, available) and
  at least the sum of minimum widths); the corpus difference came from the narrower containing
  block beside floats and the wider DejaVu font.
- **Page height** (`fbot_all`, `grow_h`): the page's height takes in every frag but fixed ones,
  as a browser's scrollable area does, so an absolutely positioned box inside a nested run (a
  dropdown menu in an inline-block, a cell) or a relatively shifted one is no longer cut at the
  bottom of the page. This was the dropdown page's missing bottom border: the menu (`top: 100%`
  of an inline-block) ended below the run's height, and the window ended there.
- The caption text centring is the render UA sheet's (`caption{text-align:center}`), see
  `system/render/README.md`.

On the model's random pages 36 of 200 wave-56 seeds change (pages with tables after floats, or
positioned boxes ending below the page); the model and the demo agree on all of them (0 frags
differ on 260 pages).

## Wave 63 (boxcover): what changed

A proof wave: no behaviour changed (the code gained thin wrappers `f` → `f_go` so that clauses
can be stated on internal functions; the layout, the model and every pixel are as in wave 59).

**Item 1, `covered` on every page.** `specs/Visible.antt` defines **`visible_full items`**, the
visible text of a page in the order the layout shows it:

- within a run (a block flow, a cell, a caption, an inline-block, a positioned box), document
  order, white space dropped as in `visible`, text inside `display: none` skipped (`vsk`);
- an inline-block's or inline-table's text at its placeholder, i.e. where its token is in the
  outer run (`vr_new` kinds 1 and 5);
- a table's (block or inline) text in place of the table: its captions first (in document order),
  then its cells row by row, each row's cells in document order (`table_text`, `sc_text`: the
  order `t_scan` makes them);
- an absolutely positioned or fixed box's text after the text of the run it is declared in, in
  the order they were met (`abs_text`, what `place_abss` appends);
- relatively positioned boxes and floats keep their place (they are in the flow);
- on a plain page `visible_full items = visible items`.

`layout_full` gains clause **`text`**: `result.text ≡ specs.visible_full items.now`, theorem
`layout_full-text` (`lemmas/Text.antt`, ~780 lines): by induction on the fuel (`drive-vt`), each
driver step simulated on a small projection of its state (`PD`: text read, skip depth, next item,
pending positioned boxes) and lifted through `rfold` (`rfold-comm`); `finish`, `splice`,
`place_rels` keep the text; `place_abss` appends each box's run text; a table's text is its
captions' and cells' run texts (`table-vt`). With the wave-59 clause `words` this gives the
coverage statement **`words_text result.text result.frags ≡ specs.visible_full items`** on every
page (render chains them, see `system/render/README.md`).

**Item 2, placed pieces** (clauses on the internal functions that place them; `layout_full`'s
result has no record of cells, rows or which frags a positioned box owns, so the pieces are
stated where those exist):

- (b) tables: `t_scan` clause **`cols`** (`RowCols` and `SpanOk`, `specs/Tables.antt`): a cell
  after another of the same row in the scan starts at or right of its column, and at or right of
  the column after its span while its column is below 256; each cell spans 1 to 256 columns
  (theorem `scan-cols`, `lemmas/Table.antt`, invariant `SI`/`RI` through `ts_step`/`tr_step`).
  With wave 59's `cells-apart` this gives **`scan-cells-apart`**: two cells of a row of the scan,
  in a column below `t_ncol`, get slots (`t_colx` at the column, width `rc_wk` up to `span_b`,
  what `row_cell` uses) with the first one's right edge plus the border spacing at or left of the
  second one's left edge (positions below 2^40): the cells of a row are disjoint and apart by the
  spacing. `distribute` clause **`fills`**: with n > 0 columns whose least widths sum to at most
  the inner width (after `cut40`), the widths sum to at least the inner width
  (`distribute-covers`; equal to it when the widths before the fix-up were below it,
  `dist_fix-covers`). `row_one` clause **`ordered`** (`RowAt`): the row's frame is the last frag
  added, at the running y, and the next row's y is that frame's y + height + spacing (below
  2^32 - 1): rows are ordered and apart by the spacing (`row_one-at`).
- (c) positioned boxes: `place_rel` clause **`moved`** (`RelMoved`): a relatively positioned box
  element's frag and the frags inside it (the deeper ones before it, `tlo`) are moved by
  (`rel_dx`, `rel_dy`), its offsets (`left`, else minus `right`, of the containing block's width;
  `top`, else minus `bottom`), into its layer, and every other frag stays (`place_rel-moved`);
  `shift_range` clause **`moved`** (`ShiftedIn`: frags a..b-1 moved by `shf`, the others kept;
  `shift_range-in`). `abs_x` clauses **`left_at`** (`left` = L px: the border box starts at the
  containing block's padding edge + L + the left margin) and **`right_at`** (`left` auto,
  `right` = R px, R + right margin + border box width ≤ the containing block's width: the border
  box ends R px and the right margin left of its right padding edge), below 2^32 - 1
  (CSS 2.1 §10.3.7; `abs_x-left`, `abs_x-right`); `abs_u` clause **`width`**: a given `width` is
  the used width. Fixed boxes: `layout_full` does not read the scroll position, so a fixed frag's
  place does not depend on it; `fixup-hits` (`lemmas/Moves.antt`): scrolled `sy` down, the page
  point (x, y + sy) hits a fixed frag in page coordinates (`fixup`) just when the viewport point
  (x, y) hits it as laid out (its bottom + sy below 2^32).
- inline-blocks: `nest` clause **`baseline`** (`NestBase`): an inline-block's baseline is its
  nested run's last line box's (`last_base`), or its bottom when `overflow` is not visible; an
  inline-table's is its last line box's below its top margin (CSS 2.1 §10.8.1; `nest-base`).
- Not proved: (a) that an inline-block's nested frags lie inside its kind 7 frame, and the
  `fills` upper half and "cells inside the table's content box" in (b), and (d) `Placed`/
  `FloatsOk`/`LinesClear` for the outer run with placeholders and for nested runs. All need a
  placement invariant for `drive`'s output (frags inside `[0, w]` of the run, lines clear of
  floats) carried through `dflow`'s steps (`dstep`, the `d_*` functions, `push_token`, `splice`,
  `place_abss`); wave 59's `Inv`/`Placed` is stated for the machine alone (`layout`). See "What
  is not established".

Recursion sizes of the `drive` cycle were rescaled from `16 f + k` to `32 f + 2k` (driver
`32 * fuel`) to make room for `row_one_go` and `nest_go`.

## Wave 65 (flex): what changed

**Flexbox** (CSS Flexible Box Layout §9). `Style.display` gains **12 flex** and **13
inline-flex**; `Ext` gains (with `Ext::initial()` values, so every existing input keeps its
meaning) `flex_dir` (0 row, 1 row-reverse, 2 column, 3 column-reverse), `flex_wrap` (0 nowrap, 1
wrap, 2 wrap-reverse), `justify` (0 flex-start, 1 flex-end, 2 center, 3 space-between, 4
space-around, 5 space-evenly), `align_items` (0 stretch, 1 flex-start, 2 flex-end, 3 center, 4
baseline), `align_self` (0 auto, else `align_items`' code + 1), `align_content` (0 stretch, 1
flex-start, 2 flex-end, 3 center, 4 space-between, 5 space-around, 6 space-evenly), `grow`,
`shrink` (hundredths: `shrink` 100 initially, the others 0), `basis` (`Len`: 0 auto, 1 px, 2 %,
3 content), `order` (`i32`), `row_gap`, `col_gap` (`Len`). A flex container is laid out by
`drive`'s **mode 2** (`specs.flex`, `src/flex.rt`): block-level (`kind_of` 4, as a table) or
inline-level (`kind_of` 5, as an inline-table: a token in the line, shrink-to-fit without the
minimum: min(available, max-content), clamped).

The algorithm (`specs/Compose.antt`, section "Flexbox", one spec function per code function):

- **Items** (`fx_scan`): each child element is an item; each run of consecutive text and inline
  items that is not all white space is an anonymous item; `display: none` children are skipped;
  absolutely positioned children are out of flow (laid out at the content box's corner, their
  own offsets as positioned boxes elsewhere).
- **Base and hypothetical sizes** (`fm_row`, `fm_col`): `flex-basis` px/% (of the inner main
  size; % of an indefinite height counts as content), else `width`/`height`, else the content
  (row: the max-content width `fi_maxc`, a nested row flex container's items side by side, others
  their lines unbroken; column: the item laid out at its cross size). `box-sizing` is honoured
  (`content_of`). The **automatic minimum** (`min-width: auto`): for an item with `overflow`
  visible, min(min-content, specified width, max) where the min-content width is the item laid
  out at width 0 (a nested flex container measured as block flow: a simplification); with
  `overflow` not visible, 0. Hypothetical size = base clamped to [min, max].
- **order** (`fx_sort`): a stable insertion sort by `order`.
- **Lines** (`fx_lines` = **`specs.flex_lines`**): single-line for nowrap; else greedy: an item
  starts a new line when the outer hypothetical sizes and gaps would exceed the inner main size
  (a line holds at least one item).
- **Resolving flexible lengths** (`fx_resolve` = **`specs.resolve_flex`**, §9.7): per line, grow if
  the outer hypothetical sizes and gaps are below the inner main size, else shrink; freeze
  inflexible items (factor 0, or hypothetical size on the wrong side of the base); loop at most
  n + 1 times: free space = inner size minus the outer sizes (frozen: target, else base); if the
  unfrozen factors sum below 1 (100), at most that fraction of the initial free space; each
  unfrozen item's share is `free × factor / Σ factors` rounded down (shrink: factor = shrink ×
  base), **the last unfrozen item takes the leftover pixels** (`free − Σ others' shares`); clamp
  to [min, max]; freeze all if the total violation is 0, else the min (positive total) or max
  (negative total) violators. Integer arithmetic saturating at 2^40.
- **Main axis** (`fx_mpos`): auto margins share positive free space equally (rounded down), else
  `justify-content` (space-between/around/evenly rounded down; negative free space packs at the
  start); reverse directions mirror positions in max(inner size, used).
- **Cross axis**: each item laid out at its used main size gives its cross size (`fx_hcc`); a
  single-line container's line is the container's inner cross size (its height if definite, else
  the items' largest outer cross size, clamped); `align-content` for multi-line (stretch shares
  the free space, the last line taking the remainder); `align-self` per item: stretch (cross size
  auto, no auto cross margins: the line's size minus margins, clamped), flex-start, flex-end,
  center, **baseline as flex-start** (not done); auto cross margins centre or push.
  wrap-reverse mirrors the lines.
- **Placing** (`fl_go`): each item is laid out by nested layout as a block formatting context at
  its used size (main × cross, as inline-blocks and cells are: `fi_root`), its frags moved into
  place (`add_sub`); a stretched item's definite height makes its children's % heights resolve.
  Nested flex containers are items laid out by mode 2 in turn.

Simplifications, beyond those above: negative free space counts as 0 for alignment (items
overflow at the end); `relative` positioning on flex items is ignored; tables as flex items are
laid out as blocks; a positioned or floated flex container lays its children out as block flow;
right_of (an inline-flex's width as a token) may include overflowing items; an abs child's
containing block is the container's content box.

**Text order** (`covered`): `specs/Visible.antt`'s `flex_text` gives a flex container's text as
its items' run texts **in document order**, not `order` order (an anonymous item's text at its
place, a nested flex container's recursively, an absolute child's in place): `fl_go` appends the
items' nested layouts in that order (it walks the scan, not the sorted list), and screen readers
and selection follow the DOM in browsers too. `layout_full-text` and `words` (wave 63) cover flex
containers, so render's `covered` holds on flex pages without premise.

## Wave 70 (paint): what changed

**calc() lengths** (item 1). `Len` gains kinds **16..27**: `16 + 4·op + 2·pn + xn` with `op` 0
sum, 1 `min()`, 2 `max()`; `v = P·65536 + X`, P hundredths of a percent and X pixels (X < 65536);
`pn`/`xn` make the percentage / pixel part negative. `specs/Width.antt`: `is_calc`, `c_pct`
(P × base / 10000, rounded down, cut at top_px), `c_px`, `c_sum`/`c_min`/`c_max` (a negative
result is 0), **`calc_px`**; `px_of`, `hlen` and `is_auto` read calc lengths (so every width,
height, min/max, margin, padding, offset, gap and flex-basis that goes through them does). The
old kinds (< 16) mean exactly what they meant (`lemmas/Calc.antt`). render maps css's math
lengths onto these (`clen` in render).

**The decorated painter** (item 2). New input types (all additive; old entry points unchanged):

- `DisplayList` gains `pics: Vec<Picture>`: pictures the list made itself (rasterised
  decorations). An `Op` of **kind 3** draws picture `m` of `dl.pics` exactly as kind 2 draws a
  page picture (same placement, straight alpha), its colour's alpha byte an opacity.
  `display_list` never makes kind 3 (it passes no decorations).
- `Deco` (`Deco::plain(colour)` is a box with nothing extra): radii per corner (`r_tl_x` …
  `r_bl_y`, `Len` px or %), border colours `bc_*` and styles `bs_*` per side (css's codes: 1
  solid, 2 dotted, 3 dashed, 4 double, 6 groove, 7 ridge, 8 inset, 9 outset), padding (for the
  padding/content box of `background-clip`/`origin` and pictures), `shadows: Vec<Shadow>`
  (`x, y, blur, spread, color 0xAARRGGBB, inset`), `layers: Vec<BgLayer>` (kind 1 picture, 2
  linear, 3 radial, 4/5 repeating; angle, `circle`, stops `GStop`, repeat x/y, position,
  `size` 0 auto/1 cover/2 contain/3 lengths, origin, clip), outline (style, width, colour,
  offset), `opacity` (0..255), `fit`/`fit_x`/`fit_y` (object-fit and position of an image),
  `ellipsis` (text-overflow), `bg` (a background colour with its own alpha), and transform
  fields `tf`, `ta`..`tf2`, `org_x`, `org_y` that nothing reads yet (item 3 not done).
- `display_list_x(l, fonts, pics, sy, sw, sh, dix, decos)`: `dix[i]` is item i's decoration
  index + 1 (0 none). Boxes with a decoration, or under an `opacity`, are drawn by
  `src/deco.rt` `box_x`: outer shadows (blurred by three box passes), the background colour under
  the last layer's clip box, the layers bottom-up (gradients rasterised by vector's `Canvas`
  with its linear/radial shaders; pictures tiled as kind-2 ops with size/position/repeat and the
  clip box), inset shadows, the border (each side its own clip polygon, from its outer corners
  to the inner corners and the box's centre; dotted/dashed by dashed strokes, double, groove,
  ridge, inset and outset shaded as Blink does), the outline. Rounded shapes are rasterised into
  tiles cut to the clip window and the surface (strips along the edges, plain fills in the
  middle), so large boxes cost little. Text and pictures under `opacity` get the alpha in their
  op colours; an image with `object-fit` or rounded corners is rasterised (`image_x`);
  `text-overflow: ellipsis` cuts the line's clip before an ellipsis glyph it draws (`frag_x`).
- `paint_list_x(dl, pics, s)` paints kind 3 from `dl.pics`, the rest as `paint_list`; and
  `paint_x(l, fonts, pics, sy, bg, dix, decos, s)` is `paint` with the decorations.

What is not drawn: `transform` (css does not parse it), `background-attachment`, `round`/`space`
repeats (as `repeat`), border images, `mix-blend-mode`, filters. Opacity is applied per item
(an element's children each fade alone, so overlapping children show through each other; CSS
fades the group).

## Wave 72 (hn): what changed

**Fixed-width table columns keep their width.** In the automatic table layout, when the table is
wider than its columns' preferred widths, the room left over used to be shared by every column in
proportion to its preferred width, so a cell with `width: 24px` (Hacker News' logo cell) grew
with the rest. Now a column holding a cell of one column with a px `width` (`t_fixed`, a 0/1
vector) keeps its preferred width and only the other columns share the room (in proportion to
their preferred widths, `dsumw` their sum), as Chrome and Firefox do; when every column is
px-wide (`dsumw` 0) the room is shared as before (`dcol`, `dsumw`, `dcols`, `dist_n`,
`distribute`, `tc_sums`, `tc_mms` in `specs/Compose.antt` gained the `cfix` and `sw`
arguments). Proved: `t_fixed`, `dsumw`, `dcol`, `dcols`, `distribute` ≡ their specs, and
`distribute`'s `fills` clause (`distribute-covers` in `lemmas/Table.antt`, restated with `cfix`:
the widths still sum to at least the inner width whenever the least widths fit) — its proof
uses only the final fix-up (`dist_fix`), so the new sharing did not touch it. Tested:
`w56_distribute` gained a px column beside an auto one (`[20, 75, 25]` for 120 px) and an
all-px case (shared as before). The Python model (`model/model.py`'s `distribute` and `table`)
does the same.

**A text decoration runs under the spaces of its run.** The painter drew each word's underline
(or line-through, overline) across the word only, so a multi-word link looked like several. Now
after each word it also draws the lines across the gap to the next word when that word is on the
same line (same top, height, layer), has the same lines and colour, and comes from the same text
item or the same decorated inline element, and the gap is at most a line height
(`src/gap.rt`, `gap_frag`); the result is one unbroken line per run of a line. Two separately
underlined elements with a plain space between them keep their gap (the space is not theirs).
Proved: nothing new about where the lines go; `display_list`'s `inside` (every operation inside
the surface) and `paint_list`'s `pixels` hold as before (the gap lines go through `deco_ops` and
`push_op` like every other line). Tested: `wave72_underline_spans_spaces` (one 40 px underline
under "ab cd" in the console font; 32 px for two underlined elements with a plain space
between), and the model's painter does the same (`model/check.py`).

Mutation check (`tools/rbuild run //boxes:boxes.dev -- --only compose`, then reverted and
touched): `dcol` (code only) gives a px column its share of the room too: fails in
`compose-dcol` (≡ `specs.dcol`).
`gap_frag` (test-only, nothing is proved about it) returning None for every gap: `tools/rbuild
test //boxes:boxes_test` fails in `wave72_underline_spans_spaces`.

Restated (wording): `distribute`'s `ensures result ≡ specs.distribute cmin.now cmax.now
cfix.now inner` and its `fills` clause now carry `cfix`; `display_list`'s `inside` is unchanged.

## Wave 74 (integrate): waves 70 and 72 together

Both waves added `src/deco.rt`: paint's decorated painter keeps that name, and hn's `gap_frag`
is now `src/gap.rt` (unchanged). The gap lines are drawn in `dl_x`, after every word, whichever
way the word was painted (`frag_ops`, or `deco::frag_x` for an image's decoration, an opacity or an
ellipsis). `display_list`/`paint` and `display_list_x`/`paint_x` both build their lists through
`dl_x`, so both get them. In a block whose text overflows with an ellipsis, a gap's lines are cut
at the ellipsis' right edge (the clip's right side becomes the ellipsis position), as the word's
own lines are cut where the ellipsis starts. No theorem's wording changed: `inside` of
`display_list`/`display_list_x`/`dl_x` holds as before, because the gap lines go through
`deco_ops` and `push_op`. The model (`model/model.py`) draws the gaps on the undecorated path
only; it has no ellipsis.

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
- `layout_with`'s clause **`floats`** (wave 53; `specs.FloatsOk result.floats`, theorem
  `layout-floats fm` in `lemmas/Clear.antt`; predicates in `specs/Geometry.antt`), for every
  font: every recorded float's margin box lies in its containing block (starts at or right of
  its content left edge and ends at or left of its right edge unless it is wider than the
  block), its top is not above the line or cursor where it was declared (`FIn`), and any two
  floats of the same block formatting context do not overlap, the later one's top at or below
  the earlier one's (`FAll`/`FAfter`, `Apart`).
- `layout_with`'s clause **`clear`** (wave 53; `specs.LinesClear result.floats result.frags`,
  `layout-clear fm`), for every font: every line box is apart from every float of its own block
  formatting context placed before it (`LineClear`: `nf` floats had been placed, and the line's
  rectangle `x, y, w, h` is `Apart` from each of them that has its `bfc`); other frags record no
  floats. Key lemmas: `lplace-clear` (a line placed by `lplace` misses the floats of its
  context, from `band-ok`, `clear-room`, `clear-none`, `clear-below`), `floats-fok` (recording a
  float that passes `fok` keeps `FloatsOk`), the chain `fi-emit` … `fi-final`.
- `layout` (console font): the same four clauses.
- Wave 59: `layout_full`'s first clause, **`result ≡ specs.layout_full fm items vw vh root`**,
  for every page and font: every function of `compose.rt` equals its spec function (about 150
  of them; 45 loop invariants in `proofs/Invariants.antt`, sizes `16f + c` for the 23 functions
  of the recursion, seven `unfolding … grind_qf` answers in `proofs/Compose.antt`). Lemma
  `layout_full-plain`: `plain items ≡ true → layout_full fm items vw vh root ≡ layout fm items vw
  root`.
- Wave 59: `layout_full`'s clause **`words`**, for every page and font: `words_text result.text
  result.frags ≡ result.text`: the word frags show the layout's text, each byte once, in order
  (theorem `layout_full-words`, `lemmas/Full.antt`; the code's `len()` gives the text's length
  below 2^64, the theorem's one premise). Proof: the frags tile the text (`Tiled`, `TlS`: words in
  frag order, each starting where the one before ended, offsets compared up to saturation at
  2^64 - 1, `Eqs`); every run keeps the machine's `CI` with an inline-block's or table's token as
  one word holding its nested run's text (`ci-atom_run`, `ci-push_token`); `drive-t` by induction
  on the fuel: splicing nested runs that tile in at their tokens keeps the tiling (`splice-t`,
  using `tls-mv`: moving a run's words by the token's offset), and so do relative offsets
  (`place_rels-t`), absolutely positioned runs appended with their text (`place_abss-t`,
  `tiled-add_sub_t`), tables (captions and cells appended with their text, cells moved
  vertically, `table-t`) and the plain machine (`flow_only-t`, `layout-t`). Which bytes the text
  holds (the visible text in document order, as `covered` says for plain pages) is **not**
  proved for pages with the new features: a table's captions come first, an absolutely
  positioned box's text after its run's.
- Wave 59, about `specs.layout_full`'s pieces (`lemmas/Geom.antt`; lemmas, not `ensures`
  clauses, since they speak of a table's cells and a positioned box inside the spec):
  - **`cells-apart`**: two cells of a row, the first in column c1 spanning up to column b1 ≤ c2,
    the second in column c2, get slots (left `t_colx colw ncol sp` at the column, width `rc_wk`,
    as `row_cell` uses them) with `x1 + w1 + spacing ≤ x2`, when column c2 starts below 2^40;
    via `colx-at` (the positions are `cxp`: spacing, then each column and a spacing) and
    `cxp-sum`/`cs-run` (no saturation below 2^40). That `t_scan` gives the cells of a row such
    columns is not proved (it is how `col_add` numbers them).
  - **`row_one-y`**, **`rows-ordered`**: the next row starts at `s32 (s32 (y + rh) + s32 sp)`
    with `rh` the row's height (its frame is at y with that height), which is `y + rh + sp`
    below 2^32 - 1: rows are stacked in order, apart by the spacing.
  - **`abs_x-left`**: with `left` = L px, an absolutely positioned box's border box starts at
    `cb.x + L + margin-left` (its margin box at the containing block's padding edge + L), below
    2^32 - 1; **`abs_u-width`**: with `width` given, its content width is `used_w`.
- Wave 56: `layout_full`'s clauses **`plain`**, **`placed`**, **`covered`**, **`floats`**,
  **`clear`**, each conditional on `specs.plain items ≡ true` (`specs/Compose.antt`: no element
  with `display` 2 or ≥ 5 and no `position` other than static): then the result is
  `specs.layout fm items vw root` and the four theorems above hold for it. Proved by unfolding
  (`plain ≡ specs.plain`, loop invariant `compose-plain`).
- Wave 56: `hit_at`'s clauses: `result ≡ specs.hit_at x y sy frags` (`= hit x y (fixed_all sy
  frags)`, `fixed_all` moving each `fix` frag down `sy`) and **`deepest`**: `specs.Deepest x y
  (fixed_all sy frags) result` (proof `hit-hit_at-returns-clause-deepest` in
  `proofs/Paint.antt`, from `hit-deepest`).
- `hit`'s clause **`deepest`** (`hit-deepest`, `lemmas/Paint.antt`), restated in wave 53 for
  layers: the frag returned contains the point, and every frag containing the point is
  `NotOver` it (in a lower layer, or in the same layer and not deeper).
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

- Wave 65 (flex): every function of `src/flex.rt` equals its spec function; `flex_el`'s returns
  (`flex-flex_el-returns`, `proofs/Flex.antt`: the code is `fe_1` .. `fe_9`, the spec's
  pipeline); `fx_resolve` clauses **`named`** (`result ≡ specs.resolve_flex xs lines im g`, the
  brief's name for §9.7) and **`clamped`** (`specs.clamped xs result ≡ true`: one size per item,
  each at least the item's min main size and at most max(min, max): theorem `cm-clamped`);
  `fx_lpos` clause **`lines`** (`specs.lines_apart result.0 result.1 ≡ true`: the lines' cross
  positions p and sizes s, in logical order, have p[k + 1] ≥ min(p[k] + s[k], 2^40), i.e. the
  lines do not overlap on the cross axis below 2^40; `wrap-reverse` mirrors them afterwards, not
  covered: theorems `ap-snoc`, `end-snoc`, `lp-inv` over `lpl_go`'s fold, `lp_loop` clause
  `apart`);
  `fx_lines ≡ specs.fx_lines` (= `specs.flex_lines`); `layout_full`'s `text` and `words` on flex
  pages (`flex-t`, `flex-vt` and the `fl_go`/`fe_9`/`flex_el` lemmas in `lemmas/Full.antt`,
  `lemmas/Text.antt`).

Machine invariants used: `Inv` (`lemmas/Block.antt`: each open block frame's level is a forest
ending at its cursor, the innermost level too, and the line being filled fits or cannot break:
`LOk`), `CI` (`lemmas/Cover.antt`: the words emitted and those on the line tile the text read).

- Wave 70: **`display_list_x`'s `inside`** (`specs.AllIn sw sh result.ops`) for any layout,
  font, pictures, `dix` and `decos`: every decoration op goes through `push_op` with the item's
  clip (`emit`, `fill_a`, `image_layer`, carried by the loop records in `proofs/Invariants.antt`).
  **`paint_list_x`'s `pixels`**: each pixel ≡ `specs.paint_all3 dl.masks pics dl.pics dl.ops`
  of the old pixel (`specs/Paint.antt`: `op_px3` draws kind 3 from `dl.pics` by `pic_px`, else
  `op_px`). `lemmas/Deco.antt` **`paint_all3-old`**: with no op of kind 3,
  `paint_all3 ms ps qs os ≡ paint_all ms ps os` (so `paint_list`'s pixels and `paint_list_x`'s
  agree on every list `display_list` makes). `lemmas/Calc.antt`: **`is_calc-old`**,
  **`is_auto-old`**, **`px_of-old`**, **`hlen-old`** (kinds < 16 read as before wave 70) and
  **`calc-sum`** (`kind 16, v = p·65536 + x, x < 65536 → px_of l base ≡ sat (sat (p·base/10000) + x)`).

### The theorems' wording, wave 65 → wave 70

| clause | wave 65 | wave 70 |
|---|---|---|
| `display_list`: `inside` | `specs.AllIn sw sh result.ops` | unchanged (now `dl_x` with no decorations) |
| `paint_list`: `pixels` | `≡ specs.paint_all dl.masks pics dl.ops …` | unchanged |
| `display_list_x`: `inside` | did not exist | `specs.AllIn sw sh result.ops` |
| `paint_list_x`: `pixels` | did not exist | `≡ specs.paint_all3 dl.masks pics dl.pics dl.ops …` |
| `paint_x`: `size` | did not exist | width and height unchanged |
| `px_of`, `hlen`, `is_auto` (spec) | kinds 1, 2 | also calc kinds 16..27; same on kinds < 16 (`lemmas/Calc.antt`) |
| `layout_full` and every other clause | as stated | unchanged in wording |

### The theorems' wording, wave 63 → wave 65

| clause | wave 63 | wave 65 |
|---|---|---|
| `layout_full`: first clause | `result ≡ specs.layout_full …` | unchanged in wording; `specs.layout_full` now lays out displays 12/13 by mode 2 (`specs.flex`); pages without them are laid out as before |
| `layout_full`: text, words | as stated | unchanged in wording; `visible_full` gains `flex_text` (a flex container's text, items in document order) |
| `fx_resolve`: named, clamped | did not exist | `result ≡ specs.resolve_flex …`; `specs.clamped xs.now result ≡ true` |
| `fx_lpos`: lines; `lp_loop`: apart | did not exist | `specs.lines_apart result.0 result.1 ≡ true` |
| every other clause | as stated | unchanged |

### The theorems' wording, wave 59 → wave 63

| clause | wave 59 | wave 63 |
|---|---|---|
| `layout_full`: text | did not exist | `result.text ≡ specs.visible_full items` (no premise) |
| `layout_full`: first clause, plain, placed, covered, floats, clear, words | as stated | unchanged (`covered` keeps its `plain` premise; `words` + `text` give the premise-free coverage) |
| `t_scan`: cols | did not exist | `RowCols result.cells × AllCells SpanOk result.cells` |
| `distribute`: fills | did not exist | `0 < dn cmin cmax → dsum cmin cmax (dn …) false ≤ cut40 inner → cut40 inner ≤ colsum result 0 (dn …)` |
| `row_one`: ordered | did not exist | `RowAt acc result sp` |
| `place_rel`: moved | did not exist | `RelMoved l.old l.new r e` |
| `shift_range`: moved | did not exist | `a ≤ b → ShiftedIn dx dy zl a b l.old.frags l.new.frags` |
| `abs_x`: left_at, right_at | did not exist | as above (`result ≡ cb.x + L + ml`; `result ≡ cb.x + cb.w - R - mr - bw`) |
| `abs_u`: width | did not exist | `is_auto s.width ≡ false → result ≡ used_w s cw` |
| `nest`: baseline | did not exist | `NestBase k e result` |
| every other clause | as stated | unchanged |

### The theorems' wording, wave 56 → wave 59

| clause | wave 56 | wave 59 |
|---|---|---|
| `layout_full`: first clause | `result ≡ specs.layout_full …` held only through `plain` (no spec function for the rest) | `result ≡ specs.layout_full fm items vw vh root` on every page (`specs.layout_full` now specifies tables, inline-blocks and positioning) |
| `layout_full`: plain, placed, covered, floats, clear | `specs.plain items ≡ true → …` | unchanged |
| `layout_full`: words | did not exist | `words_text result.text result.frags ≡ result.text` (no premise) |
| `layout_with`, `layout`, `hit`, `hit_at`, `display_list`, `paint_list` | as below | unchanged |

### The theorems' wording, wave 53 → wave 56

| clause | wave 53 | wave 56 |
|---|---|---|
| `layout_with`/`layout`: placed, covered, floats, clear | as below | unchanged (no restatement) |
| `layout_full`: plain, placed, covered, floats, clear | did not exist | `specs.plain items ≡ true → …` (the `layout_with` statements) |
| `hit`: deepest | `NotOver` over `frags` | unchanged |
| `hit_at`: deepest | did not exist | `specs.Deepest x y (specs.fixed_all sy frags) result` |
| `display_list`: inside | every op inside `w × h` | unchanged; now also covers fixed frags (painted with scroll 0), kind 7 (no op), all layers up to the highest of boxes and frags |
| `Frag`/`BoxPaint` literals in the specs | | gain `fix = false` (`specs/Flow.antt`, `specs/Inline.antt`); `va_up` gains `valign` 6 (`min vbase h`) |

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

### The theorems' wording, wave 51 → wave 53

| clause | wave 51 | wave 53 |
|---|---|---|
| placed | `specs.Placed vw result.frags`: `b_line` with `l.x ≡ cx`, `l.w ≡ cw` (a line spans its block) | the same clause; `b_line` says `cx ≤ l.x` and `l.x + l.w ≤ cx + cw` (a line lies in its block, shortened by floats), pieces start at `l.x`; `b_box` takes `b.fl ≡ 0`; new constructor `b_float` (a float box: kind 0, depth d, top at or below the forest's bottom, `InH` in its containing block, its children a forest in its content box, and the forest's bottom unchanged after it) |
| covered | `words_text result.text result.frags ≡ visible items` | unchanged |
| floats | none | `specs.FloatsOk result.floats` (`layout-floats`) |
| clear | none | `specs.LinesClear result.floats result.frags` (`layout-clear`) |
| deepest | `(g : Frag) → Mem g fs → hits g x y ≡ true → g.depth ≤ f.depth` | `… → NotOver g f`, `NotOver g f = (g.layer < f.layer) ⊎ ((g.layer ≡ f.layer) × (g.depth ≤ f.depth))` |
| inside, pixels | unchanged | unchanged |

`frame-fit` (`lemmas/Block.antt`) is restated over the containing block narrowed by the insets
(`icx`, `icw`): the margin box ends at or left of `cx + cw`, or the containing width is less
than `want`; `close-top` takes the cursor `G` the frag is built from (`gcur`: grown for a block
formatting context's root).

## What is only tested

- Wave 70: what the decorations look like. Pages 33-37 of render's corpus (radius, gradients,
  shadows, border styles, outline, pictures, opacity, object-fit, ellipsis) were compared with
  headless Chrome side by side (contact sheet); `model/check.py` (60 random pages) still matches
  the old painter pixel for pixel, `display_list` being unchanged. Which ops a decoration makes,
  the blur, gradient colours, dash patterns, corner curves, and the alpha arithmetic are not
  specified: only `inside` and the painter's `pixels` are proved.
- Which operations the display list makes (glyph masks at the pen positions, decorations, marker
  squares, placeholders, the picture's placement): only that they are inside the surface is
  proved, and what painting them does to each pixel. `model/model.py` is a Python model of every
  spec function with the console font and of the display list and painter; `model/check.py` runs
  the demo on random pages (seeded, generated identically in Rattle and Python: wave-48
  properties on random spans and blocks, CSS-sized images with the picture or the placeholder,
  automatic list numbers; wave 51: decorated and nested spans, `<br>` elements, thin-topped and
  thin-bottomed blocks, first-child blocks, empty blocks, `overflow` on blocks; wave 53: left and
  right floats with and without a width, nested floats, floats holding images, `clear` on floats
  and blocks) and compares the PPMs byte for byte: in wave 51, 100 pages (seeds 1-100, 26608
  frags) were identical; in wave 53, 60 pages (seeds 1-60, 25522 frags) are identical. The model has no TrueType rasteriser, so pages set in `FontSet` are only
  looked at (the demo's DejaVu page).
- Unit tests (`src/tests.rt`): widths and centring, margin collapsing, wrapping and right
  alignment, pre and images on the baseline, list markers and hits, painting with scroll; CSS
  image sizes, picture scaling and alpha, `blend`; text-indent, word/letter-spacing, decoration
  fields, vertical-align top/bottom, visibility; list counters; wave 51: `inline_boxes`,
  `line_breaks`, `valign_line_box`, `margin_collapsing`, `overflow_clips`; wave 53: `floats`
  (lines beside left and right floats, floats side by side and moving down, hits in layers),
  `clear_bfc_fit` (clear, shrink-to-fit, an overflow block beside a float and holding its own,
  one too wide going below).
- Wave 53, only tested (no theorem):
  - **every float is recorded**: `Layout.floats` holds a float only if `fok` (inside its
    containing block, apart from the earlier floats of its context) passes, which is what makes
    `floats` provable; that `fok` always passes for floats placed by `fl_y`/`fl_x` is not proved.
    The model counts: 1429 floats opened, 1429 recorded, over random pages 1-199 (mutation M1
    below shows that dropping the check breaks the proof).
  - **clearance**: that a block with `clear` starts below the floats it clears (mutation M6:
    ignoring `cl` in `f_top` still builds).
  - **containment**: that a block formatting context's root ends below its floats (mutation M7:
    not growing it still builds); that its box misses the floats it goes beside.
  - **shrink-to-fit**: that `fit_w` is the content's preferred width (it is defined as a scan of
    the items; the tests and the model agree with it, Chrome agrees on the corpus pages).
  - Float placement against browsers: render's corpus pages 21-24 against headless Chrome.
- **Wave 56, only tested (no theorem)**: everything `layout_full` does on a page that is not
  `plain`: that inline-blocks, tables, positioned boxes are placed as described above; that the
  cells of a row do not overlap and stay inside the table horizontally, that rows do not overlap,
  that every word of a cell lies in its cell; that the text the words show (each byte once, in
  order: proved in wave 59, `words`) is the visible text of the items; that a fixed box stays put under scroll
  (painting with scroll 0 is in the code, not in a theorem); that `distribute` sums to the
  table's inner width. Evidence:
  - `model/model.py` ports `layout_full` (`drive`, `table`, `place_abs`, …) and the new painter;
    `model/check.py` runs the demo's random pages from seed 1000000 on (inline-blocks with
    nested inline-blocks and images, tables of 1-3 rows × 1-3 cells with captions, missing rows,
    colspan 2, random valign and border-spacing, relative/absolute/fixed blocks with random
    px/% offsets, negative offsets, z-index -2..2 and nested contents, the body relatively
    positioned at times; painted scrolled 0, 150 or 300 px): **seeds 1000000-1000199 (164288
    frags) identical byte for byte**, and seeds 1-100 still identical (`plain` pages).
  - Unit tests `w56_inline_block` (shrink-to-fit width, position on the line, baseline),
    `w56_table` (column widths, spacing, rows stacked, table size), `w56_distribute`,
    `w56_relative`, `w56_absolute`, `w56_fixed`, `w56_hit_fixed`, `w56_hit_unscrolled`.
  - render's corpus pages (form, data table, card grid, fixed header with badge, dropdown)
    against headless Chrome (render's README).
- **Wave 59, only tested (no theorem)**: of item 3, the lemmas of `lemmas/Geom.antt` cover two
  cells' slots in a row, rows stacked in order, an absolute box's left edge and given width; not
  proved: that nested inline-block frags stay inside their kind 7 frame, that a fixed box ignores
  scroll and a relative one is its static place shifted (stated in the spec, `fixup`,
  `shift_tree`, not as lemmas), that the cells stay inside the table horizontally, that
  `distribute` sums to the inner width, and that the flow around the new boxes still satisfies
  `Placed`/`FloatsOk`/`LinesClear` (proved for plain pages only). Item 5's behaviour (a table
  beside floats, the page height, the caption's centring) is tested: model and demo identical on
  seeds 1-60 and 1000000-1000199 (0 of 189803 frags differ), and the corpus pages against headless
  Chrome (`file://`, contact sheet in the wave's scratch directory).
- **Wave 65 (flex), only tested (no theorem)**: (a) that a line's frozen outer sizes and gaps sum
  to the inner main size when it flexes and no clamp binds; (c) that the items of a line do not
  overlap on the main axis and are in `order` order; and of (d) the mirrored `wrap-reverse`
  positions (the logical ones are proved: `lines`). `model/props.py` checks (a), (c), (d) and
  `clamped` on every flex container of the random
  pages, the premise of (a) stated on the result: free space not 0, the factors of the needed
  direction summing to at least 1, every item strictly between its min and max or inflexible at
  its base size, nothing saturated at 2^40; seeds 2000000-2000999: no violation in 30178 items
  (min/max), 19275 adjacent pairs (order), 12292 adjacent pairs on a line (overlap), 6983
  adjacent lines, 3629 lines meeting (a)'s premise. (c) would take `lines`' method on
  `fx_mpos`'s `mp_step` fold (auto-margin shares, `justify` offsets, then the reverse mirror
  `m_rev`, which needs max(inner, used) ≥ every end); (a) needs the freezing loop's last round
  (no violation, every unfrozen item takes its share, the last one the leftover) as an invariant
  of `r_iter` through `rd_1`..`rd_4`'s saturating sums: not done in the time.
  - `model/model.py` ports `flex` (`flex_el`, `fx_scan` … `fx_places`); `model/check.py` on the
    demo's random pages from seed 2000000 on (flex and inline-flex containers of 1-5 items: flex
    items with random grow/shrink/basis/order/align-self, absolute items, text runs, images,
    nested flex containers; random direction, wrap, justify, align-items/-content, gaps and
    heights): seeds 2000000-2000239 identical byte for byte, and seeds 1-40, 1000000-1000039 still
    identical.
  - Unit tests `w65_row` (grow shares: 97/113/90 px), `w65_shrink_min` (shrink, a binding
    min-width), `w65_wrap` (wrap, wrap-reverse, row gap), `w65_column` (column stretch, a sticky
    footer), `w65_align` (justify center with a gap, align center, space-between, an auto margin,
    stretch, row-reverse), `w65_nested_order` (a nested column container, `order: -1`, the text
    in document order).
  - render's corpus pages 25-32 against headless Chrome (render's README).
- That the rules match browsers: the spec is written from CSS 2.1, and the tests' expected numbers
  were worked out by hand from it; no browser was compared.

## What is not established or missing

- Wave 70: **not done**: `transform` (item 3: css parses no transform; `Deco`'s transform
  fields are unread), vertical `border-spacing` (one value for both directions, `bspace`) and
  `caption-side: bottom` (captions always above): both change the table layout's spec and its
  `placed`/`ordered` proofs, left for another wave. Opacity is per item, not per group. A
  translucent border colour is opaque (css composites it over its page colour before boxes sees
  it); background colours and shadows keep their alpha (render reads it from the value text).
- **Floats: simplifications** (wave 53). A float ends the line being filled (CSS places a float
  met inside a line beside that line if it fits); a float's preferred width reads every word in
  the float's own font (nested inline font changes, `white-space`, letter/word-spacing of
  descendants ignored) and treats each text item as ending a word; a line is filled for the
  strut's band and placed for its real height (it may land lower, with room left unused);
  a block with both `clear` and `overflow` only clears; floats' negative margins and
  `position` interplay are absent; a block box in the flow does not shorten beside floats
  (only its lines do), as in CSS. Hits and painting order use layers: a float over a float of
  the same layer paints in document order.
- **Clearance and containment are not theorems** (see "only tested"), nor is "a block
  formatting context's box misses the floats of its context".
- **Wave 56 features, wave 63 state**: `layout_full ≡ specs.layout_full` on every page, the
  words tile the text (`words`) and the text is `visible_full` (`text`, wave 63), but placement
  (`Placed`, `FloatsOk`, `LinesClear` with nested runs) is proved for plain pages only (see
  "only tested").
- **Tables, missing**: `rowspan` (cells span one row), `border-collapse` (always separate),
  `table-layout: fixed` (always automatic), `vertical-align: baseline` for cells (laid out as
  top), percentage cell/column widths (auto), `<col>` widths (columns are skipped), caption
  side (always above), `empty-cells`, separate horizontal and vertical `border-spacing`.
- **Positioning, simplifications**: `sticky` is relative; vertical % offsets of relative boxes
  count as 0; an absolute box's containing block for an inline ancestor is the box around its
  pieces (not the first/last fragment rule); `right`/`bottom` with an auto size are resolved
  after shrink-to-fit; z-index makes no stacking contexts beyond layers (a positioned box inside
  another adds 1 to the layer, an inner z-index does not escape); fixed boxes inside an
  inline-block, table cell or absolute box act as absolute; `clip`, `overflow` on the
  containing block does not clip positioned descendants by containing block (they are clipped
  by their flow ancestors' frags); absolute frags come after the flow's (not in post-order).
  Wave 59: a table beside floats has a placeholder with `overflow` 1, so an absolutely positioned
  box inside it is clipped to the table's box; a table that does not fit beside the floats goes
  below them all (Chrome may also place it lower beside a shorter float).
- **Inline-block, simplifications**: its preferred width uses `fl_u` (the float rule, with its
  simplifications above); its baseline is its last line's in layer 0; `vertical-align` lengths
  are absent.
- **Wave 63, not proved**: placement on non-plain pages (`Placed`, `FloatsOk`, `LinesClear` for
  the outer run with placeholders and for nested runs, item 2(d)); an inline-block's nested frags
  inside its frame (item 2(a)); that a table's cells lie inside its content box and that the
  column widths sum to at most the inner width (the upper half of `fills`: it needs
  `Σ floor(a_i k / s) ≤ floor(Σ a_i k / s)` through `dcols`' `cut40`/`sa`/`muldiv` saturations);
  cell line boxes inside their cell. The obstacle for all but the `fills` half is the same: no
  placement invariant for `drive`'s output (frags inside `[0, w]`) exists; it would have to be
  carried through every driver step (`dstep`'s `d_*` cases, `push_token`'s 0 × 0 token, `splice`,
  `place_rels`, `place_abss`) and through `drive`'s fuel induction as `drive-vt` does for the text.
- **Negative margins: missing** (boxes' `Len` has no sign; render maps negative margins to 0;
  wave 63 item 4 not done: the block machine `step` that both `layout_with` and `layout_full`
  use would need signed (biased) margins, and `layout_with`'s unconditional `placed`, `covered`,
  `floats`, `clear` theorems would have to be re-proved or restated).
  **Floated `img`** (wave 56 item 5): done in render, not here: a floated `img` becomes a
  floated block wrapper (the image's margins, its own size auto, no padding or borders) holding
  the `Img` with its margins zeroed, so boxes' float rules apply unchanged.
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
- Outside list markers, opacity, border-radius (`Ext` fields nothing reads yet); grid;
  justify; hyphenation or breaking inside words; % heights against auto heights (treated as auto);
  min/max sizes of images.
- Vertical containment: a child may extend below its parent when the parent's height is fixed;
  nothing claims otherwise.
- The glyphs a `Fonts` returns are not tied to its `width` by any theorem (only their bitmaps'
  sizes are promised): a font could draw outside the advance it reported.
- The demo's I/O is only proved safe.

## Mutation checks

Wave 70 (each built with `tools/rbuild build //boxes:boxes`, then reverted and the file touched):

| mutation | theorem | how the build failed |
|---|---|---|
| P1: `emit` (code only) pushes its kind-3 op unclipped (`dl.ops.push(Op { … })` instead of `push_op`) | `display_list_x`: `inside` | `deco-emit`: goal `specs.AllIn sw sh dl.new.ops` not proved |
| P2: `paint_op3` (code only) takes kind 3's picture from the page's pictures `ps`, not `qs` | `paint_list_x`: `pixels` | `paint-paint_op3`: the `pixels` clause (`≡ specs.op_px3 …`) not proved |
| P3: `NoPics` (lemma) drops the "not kind 3" condition | `paint_all3-old` | `lemmas/Deco.antt`: expected `eqb o.kind 3 ≡ false`, found `⊤` |
| P4: `c_pct` and `width.rt` (code and spec) divide by 1000, not 10000 | `calc-sum` | `lemmas/Calc.antt`: the types differ only in `10000` / `1000` |

Wave 65 (each built with `tools/rbuild build //boxes:boxes`, then reverted and the file touched):

| mutation | theorem | how the build failed |
|---|---|---|
| F1: `cm` (code and spec) takes max(min, size) without the max clamp | `clamped` | `grind` in `cm-clamped` (`proofs/Flex.antt`) finds no proof |
| F2: `lp_v` (code and spec) advances by the gap only, not the line's size | `lines` | `lp-inv`: the step's stated end bound no longer matches `lp_step` |
| F3: `r_sh` (code only) gives the last unfrozen item half the leftover | `fx_resolve ≡ specs.resolve_flex` (via `r_sh ≡ specs.r_sh`) | `flex-r_sh` returns goal not proved |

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

Wave 53 (each built with `tools/rbuild build //boxes:boxes`, then reverted):

| mutation | theorem | result |
|---|---|---|
| M1: every float recorded, `fok` dropped (code and spec) | `floats`, `clear` | fails: `lemmas/Clear.antt` (`floats-fok`/`fi-end_float` no longer match `end_float`'s `flog`) |
| M2: a line starts at `cx` beside a left float (`lplace`'s `x`, code and spec) | `placed`, `clear` | fails: `lplace-ok` (`lemmas/Block.antt`: `cx ≤ sp_l …`) and `lplace-clear` (`lemmas/Clear.antt`) |
| M3: `hit` ignores layers (`over` compares depth only, code and spec) | `deepest` | fails: `lemmas/Paint.antt` (`good-hit`: `NotOver` not shown) |
| M4: a float may start above the cursor (`fl_y0` without `l_top`, code and spec) | `placed` (`b_float`: top at or below the forest's bottom) | fails: omega in `open-ftop` |
| M5: the left inset is not capped at the containing width (`icx` uses `nl`, code and spec) | `placed` (`InH` of a narrowed block) | fails: omega in `frame-fit` (`cx = 0, nl = 1, cw = 0`) |
| M6: `f_top` ignores the clearance floor `cl` (code and spec) | none | **builds**: clearance is only tested |
| M7: a block formatting context's root is not grown around its floats (code, spec, lemma terms) | none | **builds**: containment is only tested |


Wave 56 (each built with `tools/rbuild build //boxes:boxes`, then reverted; script
`mut/run.py` in the scratch directory):

| mutation | theorem | result |
|---|---|---|
| M1: `new_st` ignores `position` (code only) | `plain ≡ specs.plain` (the premise of every `layout_full` clause) | fails: goal of `compose-new_st` unproved |
| M5: `layout_full` drives plain pages too (`if plain(items) && vw > 100000`) | `layout_full` `plain`, `placed`, … | fails: `compose-layout_full` goals unproved (`drive` has no spec) |
| M2: `hit_at` picks over unshifted frags (code only) | `hit_at ≡ specs.hit_at` | fails: goal of `hit-hit_at_go` unproved |
| M3: `fixup` does not move fixed frags (code only) | `fixup ≡ specs.fixup` | fails: goal of `hit-fixup` unproved |
| M6: `hit_at` ignores fixed boxes in code, spec and loop invariant (`hit x y fs`) | `hit_at` `deepest` (stated over `fixed_all sy frags`) | fails: `proofs/Paint.antt` (`frags` expected, `map (fixup sy) frags` found) |
| M4: `clip` does not cut the right edge (`x1 = xe`) | `display_list` `inside` | fails: goal of `paint-clip` unproved |
| T1: table columns lose their `border-spacing` (`colx` without `sp`) | none | **builds**; unit test `w56_table` fails |
| T2: relative offsets ignored for boxes (`shift_tree(l, q, 0, 0, zl)`) | none | **builds**; `w56_relative` and `w56_absolute` fail |
| T3: an inline-block's baseline is its bottom edge | none | **builds**; `w56_inline_block` fails |

T1-T3 show what "only tested" meant in wave 56: nothing in the build checked the new layout;
the unit tests and the model cross-check did.

Wave 59 (code only, the spec left as it is, each checked with `tools/rbuild run
//boxes:boxes.dev -- --only compose-<fn>`, then reverted):

| mutation | theorem | result |
|---|---|---|
| T1: `t_colx` without `sp` (`x = 0`, `x = cut40(sa(x, colw[j]))`) | `layout_full ≡ specs.layout_full` | fails: goal of `compose-t_colx` unproved |
| T2: `place_rel` calls `shift_tree(l, q, 0, 0, zl)` | `layout_full ≡ specs.layout_full` | fails: goal of `compose-place_rel` unproved |
| T3: an inline-block's baseline is its bottom (`last_base` replaced by `h`) | `layout_full ≡ specs.layout_full` | fails: goal of `compose-nest` unproved |

T1-T3 now fail the build: the code of every page equals the spec, so a change of the code alone
leaves a goal unproved. A change made in code and spec together is caught only where a theorem
speaks of it: T1 in both (`cx_step` and the code without the spacing after each column) fails
in `cx-run` (`lemmas/Geom.antt`, which `colx-at` and `cells-apart` use); T2 and T3 in both would
build (no theorem states relative offsets or inline-block baselines; not run).

Wave 63 (each a change of code and spec together unless marked, so `≡ spec` still holds; checked
with `tools/rbuild run //boxes:boxes.dev -- --only <goal prefix>`, then reverted; script
`mut/run.py` in the scratch directory):

| mutation | theorem | result |
|---|---|---|
| text: an inline-block's nested text not appended (`atom_run`) | `layout_full` `text` | fails, first in wave 59's `lemmas/Full.antt` (the words' tiling, `CovP (atom_run …)`) |
| vis_order (spec only): `visible_full` reads a table's rows before its captions | `layout_full` `text` | fails: `table-vt` (`lemmas/Text.antt`) |
| vis_fuel (spec only): `visible_full` with fuel 23 instead of 24 | `layout_full` `text` | fails: `layout_full-text` |
| cols: `col_add` does not advance the column | `t_scan` `cols` | fails: `cell-snoc` (`lemmas/Table.antt`) |
| fills: `dist_fix` never fixes up | `distribute` `fills` | fails: `dist_fix-covers` |
| ordered: the next row starts at `ry + sp` (row height dropped) | `row_one` `ordered` | fails: `row_one-at`, and wave 59's `row_one-y` |
| moved: `shift_frag` skips frag 0 | `shift_range` `moved` | fails: `shift_frag-in` (and the wave 59 tiling and text lemmas) |
| left_at: `abs_x` drops the left margin | `abs_x` `left_at` | fails: `abs_x-left` |
| right_at: `abs_x` drops the right margin | `abs_x` `right_at` | fails: `abs_x-right` |
| width: a given width is `used_w + 1` | `abs_u` `width` | fails: `abs_u-width` |
| T2 (wave 59): `place_rel` calls `shift_tree(l, q, 0, 0, zl)`, in code and spec | `place_rel` `moved` | fails: `place_rel-moved` (wave 59: built) |
| T3 (wave 59): an inline-block's baseline is its bottom, in code and spec | `nest` `baseline` | fails: `nest-base` (wave 59: built) |

So wave 59's T2 and T3 changed in both code and spec, which built in wave 59, now fail; T1 in
both already failed in wave 59 (`cx-run`).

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
| `float_side` (65: 0 none, 1 left, 2 right) | `Ext.float` (same codes; render's `ext_of`, wave 53) |
| `clear_side` (66: 0 none, 1 left, 2 right, 3 both) | `Ext.clear` (same codes; render's `ext_of`, wave 53) |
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
  `flow.rt` (block machine, floats, clear, shrink-to-fit), `float.rt` (float room and placement,
  wave 53), `inline.rt` (inline formatting), `compose.rt` (wave 56: `layout_full`, inline-blocks,
  tables, positioning), `hit.rt`, `paint.rt`, `tests.rt`.
- `specs/`: `Compose` (wave 56: `new_st`, `new_it`, `plain`), `Metrics` (`FM`, `console_fm`, `key_of`), `Fonts` (`fpick`, `fontset_fm`), `Width`,
  `Inline`, `Flow` (the machine), `Float` (wave 53: `band`, `fl_x`, `fok`, `cbot`), `Geometry`
  (`Placed`, `FloatsOk`, `LinesClear`), `Cover` (`visible`, `words_text`), `Visible` (wave 63:
  `visible_full`), `Tables` (wave 63: `RowCols`, `RowAt`, `ShiftedIn`, `RelMoved`, `NestBase`), `Hit`,
  `Paint` (`blend`, `mask_px`, `pic_px`, `paint_all`).
- `lemmas/`: `Line` (line facts), `Room` (wave 53: facts about the room floats leave), `Block`
  (`width-fits`, `Inv`, `layout-placed`), `Cover` (`layout-covered`), `Clear` (wave 53:
  `layout-floats`, `layout-clear`), `Paint` (`hit-deepest`, `allin-snoc`, `painted-here`),
  `Full`/`Geom` (wave 59), `Text` (wave 63: `layout_full-text`), `Table` (wave 63: `scan-cols`,
  `scan-cells-apart`, `distribute-covers`, `row_one-at`), `Moves` (wave 63: `shift_range-in`,
  `place_rel-moved`, `abs_x-right`, `nest-base`, `fixup-hits`).
- `proofs/`: loop invariants and the clause answers (`Paint.antt`: the blending column steps).
- `demo/`: `boxes_demo OUT.ppm [DIR/ | SEED]`: the sample page in the console font, in the DejaVu
  faces of DIR (e.g. `system/font/data/`), or a random page.
- `model/`: the Python model and the cross-check.

Build: `tools/rbuild build //boxes/...`; tests: `tools/rbuild test //boxes:all`; demo:
`tools/rbuild fetch //boxes/demo:boxes_demo D && D out.ppm system/font/data/`; cross-check:
`python3 model/check.py D OUTDIR 1 100`.
