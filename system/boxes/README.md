# boxes: pixel layout for the browser

`boxes` lays out a box tree in exact integer pixels by CSS 2.1 normal flow (block and inline
formatting), hit-tests the result, makes a display list for a scrolled viewport and paints it on a
`gfx::Surface`. It knows nothing of HTML or CSS text: its input is a box tree with computed styles
(see "Wiring" for how html, css and dom feed it). No floats, positioning, tables, flex or grid.

Units: whole pixels, `u32` coordinates. Every computed position and size saturates at
`MAXC = 2^32 - 1` (`sat`, `sadd` in `specs/Metrics.antt`, `specs/Width.antt`); a stored size is
"saturated end minus start", so `x + w` is always the saturated end. Font: gfx's 8 × 16 bitmap
font, scaled by an integer `s = min 4 (max 1 ((font_size + 8) / 16))` (so 16, 32, 48, 64 px);
advance `8s` for every byte, ascent `13s`, descent `3s`, em `16s`; bold is the glyph smeared one
font pixel right (same advance). Text measurement is the spec function `measure`/`text_width`.

## API (src/lib.rt)

- `Item`: the box tree as a list in document order: `Open(Style)`, `Close`, `Text(Vec<u8>)`,
  `Image(w, h, id)` (a replaced box with its intrinsic size in px).
- `Style`: `display` (0 inline, 1 block, 2 inline-block, 3 none, 4 list-item); `width`, `height`,
  `min_*`, `max_*`, the four margins as `Len` (`kind` 0 auto, 1 px, 2 %); padding and border
  widths per side (px); `border_box`; `text_align` (0 left, 1 right, 2 center, 3 justify = left);
  `line_height` (px, 0 = normal = the font's em height; smaller values count as the em height);
  `font_size` (px); `bold`; `white_space` (0 normal, 1 pre, 2 nowrap, 3 pre-wrap, 4 pre-line);
  `color`, `background`, `border_color` (0xAARRGGBB, alpha 0 = transparent, else opaque);
  `list_style` (0 none, 1 disc, 2 decimal) and `list_number`. Styles are computed: an inline
  element's `Style` replaces the text style while it is open, so inherited values must already be
  filled in by the caller.
- `layout(items, vw, root) -> Layout { frags, boxes, text, height }`: `frags` in post-order (a
  box after its contents) with `kind` 0 block box, 1 line box, 2 word, 3 image, 4 list marker,
  `depth`, `src` (the item index of the `Open`/`Text`/`Image`), border box `x, y, w, h`, content
  box `cx, cy, cw`, margin box edges `mx0, mx1`, `want`, `brk`, glyph `scale`/`bold`/`color`, and
  a word's bytes as `text[off .. off + len]`; `boxes`: the block boxes' backgrounds and borders in
  pre-order (outer first); `height`: the page height.
- `hit(&layout, x, y) -> Option<usize>`: the item of the deepest box under a point;
  `hit_frag` returns the frag.
- `display_list(&layout, scroll_y, w, h) -> Vec<Rect>`: the rectangles to fill, cut to the
  viewport; `paint_list(&rects, &mut surface)`; `paint(&layout, scroll_y, bg, &mut surface)`.
- `clip`, `text_width`, `scale_of`, `advance`, `ascent`, `descent`, `em`, `line_gap`.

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
  own font (the strut), each with half the leading; every piece sits on the baseline
  (vertical-align: baseline only). text-align left, right, center (justify = left). Images are
  pieces of their intrinsic size on the baseline; a list item with a marker starts its first line
  with an inside marker piece (disc, or the number's last three digits and a dot).
- display: none hides an element and everything in it; inline-block is laid out as inline (its
  box properties are ignored); blocks nested deeper than `MAXD = 65535` are laid out as inline.

## What is proved

Every function equals its spec function (`ensures { result ≡ specs.… }`), and the crate is
`#![total]`: every function terminates and none can panic.

- `layout`'s clause **`placed`** (`specs.Placed vw result.frags`, theorem `layout-placed` in
  `lemmas/Block.antt`; predicate in `specs/Geometry.antt`): the frags are a forest `Blocks` in
  the viewport, built only by
  - `b_box`: a block box at depth d whose margin box starts at or right of its containing block's
    content left edge, whose border box lies in its margin box, and whose margin box ends at or
    left of the content right edge **unless** the containing width is less than what the style
    asks for (`want`: margins that are not auto, padding, borders and the larger of width and
    min-width); its top is at or below the bottom of the sibling before it (siblings do not
    overlap vertically, and the first child starts at or below the parent's content top); its
    children form a forest of the same kind in its own content box, one level deeper;
  - `b_line`: a line box spanning its containing block's content width, at or below the sibling
    before it (line boxes are ordered and disjoint, from each other and from block siblings),
    whose pieces (words, images, markers) are in order left to right, each starting at or right of
    the end of the one before, each inside the line box vertically (`Words`: glyph boxes lie in
    their line box), and each ending at or left of the line's right edge **unless** no piece after
    the first has a soft wrap opportunity before it (`NoBrk`: a single long word, nowrap, pre).
  The widths part rests on `width-fits`: if `wanted s cw ≤ cw` then
  `used_ml + (used_w + hpad) + used_mr ≡ cw`.
- `layout`'s clause **`covered`** (`layout-covered`, `lemmas/Cover.antt`): `words_text
  result.text result.frags ≡ visible items`: the words, in frag order, show exactly the
  non-white-space bytes of the text runs outside display:none elements, each once, in order.
- `hit`'s clause **`deepest`** (`hit-deepest`, `lemmas/Paint.antt`): if `hit` returns `Some(s)`,
  some frag (not a line box) from item s contains the point and no frag containing the point is
  deeper; if `None`, no frag contains it.
- `clip`'s and `display_list`'s clauses **`inside`**: every rectangle of a display list lies
  inside the `w × h` surface.
- `paint_list`'s clauses **`size`** and **`pixels`**: the surface keeps its size, and pixel
  `(px, py)` ends as the last rectangle containing it colours it (`fill_all`), else unchanged.
  `paint` keeps the surface's size.

Machine invariants used: `Inv` (`lemmas/Block.antt`: each open block frame's level is a forest
ending at its cursor, the innermost level too, and the line being filled fits or cannot break:
`LOk`), `CI` (`lemmas/Cover.antt`: the words emitted and those on the line tile the text read).

## What is only tested

- Which rectangles the display list draws (glyph runs, borders, image placeholders) and so the
  pixels: only that they are inside the surface is proved. `model/model.py` is a Python model of
  every spec function and of the painter; `model/check.py` runs the demo on random pages (seeded,
  generated identically in Rattle and Python) and compares the PPMs byte for byte: 60 pages
  (seeds 1–60, 10950 frags) are identical.
- Unit tests (`src/tests.rt`): widths and centring, margin collapsing, wrapping and right
  alignment, pre and images on the baseline, list markers and hits, painting with scroll.
- That the rules match browsers: the spec is written from CSS 2.1, and the tests' expected numbers
  were worked out by hand from it; no browser was compared.

## What is not established or missing

- Floats, positioning, tables, flex, grid (out of scope); inline-block as a box; padding, borders
  and backgrounds of inline elements; vertical-align other than baseline; text-indent,
  letter/word-spacing, justify; hyphenation or breaking inside words; outside list markers and
  automatic list numbering (the caller passes `list_number`); negative margins; parent/child and
  empty-block margin collapsing; % heights against auto heights (treated as auto).
- Vertical containment: a child may extend below its parent when the parent's height is fixed
  (overflow: visible); nothing claims otherwise.
- Images are drawn as grey placeholders (boxes has no image data). Bytes outside 32..126 draw
  gfx's box glyph; UTF-8 is not decoded (one byte, one glyph).
- The demo's I/O is only proved safe.

## Mutation checks

Each mutation changed the code and its spec together (so code ≡ spec still held) and the build
was run; each failed in the theorem it targets, then the change was reverted:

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

## How css's `Style` maps onto boxes' `Style`, and what css lacks

css (`system/css`) computes per element: `color`, `background`, `weight`, `italic`,
`decoration`, `lines`, `align`, `display`, `white_space`, `margin_left`, `padding_left`, `size`,
`transform`, `visibility`, `list_style`, `margin_top`, `margin_bottom`. Mapping:

| css | boxes |
|---|---|
| `color`, `background` (0xAARRGGBB, 0 transparent) | `color`, `background` (same encoding) |
| `weight` ≥ 600 | `bold` |
| `align` (0 left, 1 right, 2 center, 3 justify) | `text_align` (same codes; justify laid out as left) |
| `display` 0 inline, 1 block, 2 list-item, 3 none | `display` 0, 1, 4, 3 |
| `white_space` (0..4) | `white_space` (same codes) |
| `size` (class 0..7, 8 smaller, 9 larger, resolved by css) | `font_size` in px through a table, e.g. 9, 10, 13, 16, 18, 24, 32, 48 (boxes then scales by `(px + 8) / 16`, 1..4) |
| `margin_left`, `margin_top`, `margin_bottom` (px) | `Len { kind: 1, v }` |
| `padding_left` (px) | `padding_left` |
| `list_style` 0 disc, 1 numbered, 2 none | `list_style` 1, 2, 0 |
| `italic`, `decoration`/`lines`, `transform` | no counterpart (transform can be applied to the text bytes before layout) |
| `visibility: hidden` | no counterpart: needs an "invisible" flag that keeps the space (later wave) |

css lacks, for a later wave: `width`, `height`, `min-/max-width`, `min-/max-height`;
`margin-right`; percentages and `auto` for margins (auto centring); `padding-top/right/bottom`;
border widths, style and colour; `box-sizing`; `line-height`; `display: inline-block` (css reads
it as inline); list counters for `<ol>`. Until then the caller fills those with the initial values
(`auto`, 0, `line_height` 0).

## Wiring html + css + dom into boxes (plan)

1. html parses into dom's tree; css's cascade gives each element its computed `Style` (with
   inheritance done, as boxes expects).
2. A walk of the dom tree in document order emits `Open(style)` for an element, `Text(bytes)` for
   a text node, `Image(w, h, id)` for `<img>` (intrinsic size from the decoded image, `id` an
   index into the page's images), and `Close` after an element's children. `<br>` becomes
   `Text(b"\n")` inside an element with `white_space` pre-line, or a forced break piece (a later
   addition). `list_number` is counted per `<ol>` during the walk.
3. `layout(items, viewport_width, root_style)`; keep the `Layout` and a table from item index to
   dom node, so `hit(x, y + scroll)` gives the node under the mouse (links, focus).
4. `paint(layout, scroll, bg, surface)`, then blit images over the placeholder rectangles (a later
   painter that takes image surfaces by id), and `layout.height` sets the scroll range.

## Files

- `src/`: `lib.rt` (types), `font.rt`, `width.rt`, `flow.rt` (block machine), `inline.rt`
  (inline formatting), `hit.rt`, `paint.rt`, `tests.rt`.
- `specs/`: `Metrics`, `Width`, `Inline`, `Flow` (the machine), `Geometry` (`Placed`), `Cover`
  (`visible`, `words_text`), `Hit`, `Paint`.
- `lemmas/`: `Line` (line facts), `Block` (`width-fits`, `Inv`, `layout-placed`), `Cover`
  (`layout-covered`), `Paint` (`hit-deepest`, `allin-snoc`).
- `proofs/`: loop invariants and the clause answers.
- `demo/`: `boxes_demo OUT.ppm [SEED]` lays out and paints the sample page (or a random page).
- `model/`: the Python model and the cross-check.

Build: `tools/rbuild build //boxes/...`; tests: `tools/rbuild test //boxes:all`; demo:
`tools/rbuild fetch //boxes/demo:boxes_demo D && D out.ppm`; cross-check:
`python3 model/check.py D OUTDIR 1 60`.
