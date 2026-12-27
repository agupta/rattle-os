# render: HTML page to pixels

`render` puts the browser's pieces together: it reads a page with `dom`, gathers the page's style
sheets in cascade order (`css`), computes a style for every element, turns the tree into boxes'
item list (with an index table from items back to tree nodes), lays it out and paints it with
`boxes`, and answers what the browser needs: page height, the links' areas, the title, and which
node is under a point.

## API (`src/lib.rt`)

- `render_page(html, sheets, pics, fonts, vw, scroll_y, &mut surface) -> Shown { dom, page, info }`
  where `info: PageInfo { height, links: Vec<Link{x, y, w, h, href, node}>, title }` and
  `page: Rendered { walk, layout, bg }`. `sheets` are the user agent's first, then the page's, as
  `page_sheets` gives them; `pics` are the pictures of the page's `img` elements in the order of
  `img_nodes` (a missing picture should still take its place, as the demo's grey square does).
- `node_at(&rendered, x, y) -> Option<usize>`: the tree node of the item of the deepest box at
  page point (x, y).
- The steps on their own: `sheet_links(&dom)` (addresses of linked sheets, in document order),
  `page_imports(&dom, ext)` (the `@import` addresses of the page's sheets, in order),
  `page_sheets(&dom, ext, imps, vw)` (UA sheet, then each page sheet after its imports, `@media`
  read at width `vw`), `img_nodes(&dom)`, `sizes_of(pics)`, `items(&dom, sheets, sizes, vw, vh)`
  (the walk: `items`, `idx`), `lay_out(fonts, &dom, sheets, sizes, vw, vh)`,
  `paint_page(&rendered, fonts, pics, scroll_y, &mut s)`, `links(&dom, &rendered)`, `ua_sheet()`,
  `root_style(vw, vh)`, `ext_of(&box_style)`.
- Wave 56 (additions; nothing existing changed its signature):
  - `paint_page_f(&rendered, fonts, pics, scroll_y, focus: Option<usize>, &mut s)`:
    `paint_page`, then a 2 px focus ring (0x5e81ac) 2 px outside `node_rect` of node `focus`.
  - `node_rect(&rendered, node, scroll_y) -> Option<(x, y, w, h)>`: the page rectangle around
    every frag of node `node`'s items (boxes, words, images, control frames; not line boxes),
    fixed frags at `+ scroll_y`. Unlike nav's `node_box` it includes an empty control's frame.
  - `node_at_s(&rendered, x, y, scroll_y) -> Option<usize>`: the node under **viewport** point
    (x, y) when the page is scrolled `scroll_y`: boxes' `hit_at` at page point `(x, y +
    scroll_y)`, so fixed boxes are hit where they are seen. (`node_at` takes page points and
    treats fixed boxes as unscrolled.)
- Wave 65 (additions): `ua_sheet3()` (the UA sheet read in box3 mode, the first sheet
  `page_sheets` now gives); `Frame` gains `flex`, `grid`, `deco`, `ui` (the box3 style's parts
  beside `b`, its `base`). No signature changed.
- Budgets: `MAX_NODES = 200000` nodes, `MAX_BYTES = 2^25` bytes of text (dom's budgets).

### What the item list holds (`specs/Items.antt`, `specs/Text.antt`)

The walk goes through the tree in document order with a stack of tasks (enter node n with parent
frame f / leave element n) and a table of frames (an element's computed css box and its custom
properties, for its children to inherit). For each element: `head`, `script`, `style`, `title`,
`template` are skipped; otherwise its style is css's `computed_box` over the sheets with the
element's real ancestor path (dom's `path`), kin (sibling position and count, `kins`) and inline
`style` attribute (`parse_inline_b`), inheriting from its parent's frame. If css's `to_boxes` gives
display:none the element and its subtree add nothing. Otherwise:

- `img`: one `Img(style, w, h, id)`: `id` is its position among all the page's `img` elements,
  intrinsic size from the caller's table, HTML `width`/`height` used where the CSS size is auto;
- `br`: `OpenX(pre-line inline) Text("\n") Close`;
- `input`, `select`, `textarea`: `OpenX(ctl_style, ctl_ext) Text(t) Close` where t is what the
  control shows (`ctl_shown`): wave 56: ✓ in a checked checkbox, ● in a checked radio button,
  nothing in an unchecked one; nothing for hidden; the value or "Submit"/"Reset" for buttons; a
  bullet per character for passwords; else the value or the placeholder; a select's chosen
  option (the first `selected`, else the first) and " ▾"; a textarea's text. Wave 56: every
  control is an inline-block (`ctl_style`, the UA sheet's border and padding kept): text fields
  (`is_field`: input types other than checkbox/radio/hidden/buttons/image, and textarea) are
  `size × font size × 11/20` px wide (default 20; `cols × font size × 3/5` for a textarea,
  default 20) unless css gives a width, `rows × line` high for a textarea (default 2), on one
  line (`white-space: pre`) unless a textarea, clipped (`ctl_ext`: overflow 4 for inputs, whose
  baseline stays their text's, 1 for textarea), the placeholder grey (0xff767676 → colour
  4285887861) when the value is empty; checkboxes and radio buttons (`is_box`) are 11 × 11 px
  boxes (padding 0, margins 3 3 0 4, the mark centred at 11 px); a `disabled` control's text is
  grey (0xff9a9a9a). An empty control still makes a box (frag kind 7 in boxes), so it is hit;
  `render_demo` lists it by that frame.
- wave 56: a floated `img` (css `float` on the element): `OpenX(fl_wrap) Img(fl_img) Close`, a
  floated block holding the image, the image's margins moved to the wrapper;
- any other element: `OpenX(style, ext)`, its children, `Close`. `ext` carries what boxes takes
  beyond `Style`: font family, decoration lines, vertical-align, overflow, opacity, the top-left
  border radius, and `hidden` for `visibility: hidden`. Wave 56: `display` codes for table parts
  are remapped onto boxes' (`tdisp`: css 9 table → 5, 10 inline-table → 6, 11-13 row groups → 7,
  14 row → 8, 15 cell → 9, 18 caption → 10, 16-17 columns → 11; css's `to_boxes` was not
  changed); `ext_of` adds `position` (css 67), `top/right/bottom/left` (68-71, negative values
  as `off_neg` bits), `z-index` (72), `border-spacing` 2 px for tables (css has no
  `border-spacing`); `ext_el` adds `colspan` (attribute, at most 1000) for `td`/`th`; a cell's
  `vertical-align: baseline` is sent as middle (`ext_c`: the UA's `td { vertical-align: middle }`
  is what pages expect and css lacks it).

Text nodes become `Text(bytes)` after the parent's `text-transform` (uppercase/lowercase on ASCII
letters). Comments add nothing. List numbers: `li` count `li` siblings before them and `ol start`.
The UA sheet is css's `ua_box_text` plus `model/ua_extra.css` (form control borders, padding and
font size; `input[type=hidden]` hidden; textarea monospace pre-wrap). The canvas colour is the root
element's background, else the body's, else white.

## Wave 65 (flex): render reads css's box3 style

Sheets are read in box3 mode (`page_sheets`: `ua_sheet3()`, then each page sheet by css's
`parse_b3w`, spec `mk_sheet`), style attributes by `parse_inline_b3`, and each element's style is
`computed_box3` under its parent's box3 style (`el_frame`; the root's parent `initial_box3`).
`Frame.b` is the box3 style's `base`, so everything read before reads the same fields
(`bstyle_of`, `ext_of`, `transform`). New in the item list:

- `display: flex` / `inline-flex` (css 5 / 6) → boxes 12 / 13 (`tdisp`);
- `ext3` (= `ext_of` plus the frame's flex properties; used for every element where `ext_of` was):
  `flex-direction`, `flex-wrap` as they are; `justify-content` (`jc_of`: normal, flex-start,
  start, left, stretch → flex-start; flex-end, end, right → flex-end; center; space-between,
  -around, -evenly), `align-items` / `align-self` (`ai_of`: normal, stretch, auto → stretch;
  flex-start, start, self-start → flex-start; flex-end, end, self-end → flex-end; center;
  baseline; `align-self: auto` → 0), `align-content` (`ac_of`: normal, stretch → stretch;
  flex-start, start, baseline → flex-start; flex-end, end → flex-end; center; space-*),
  `flex-grow`, `flex-shrink` (hundredths, at most 10^6), `flex-basis` (`basis_of`: px, %,
  content → boxes kind 3, auto and math lengths → auto), `order` (`ord_of`: ±10^6), `row-gap`,
  `column-gap` (px, %; normal → 0);
- `border-spacing` (horizontal; css's `deco.spacing_h`) for tables instead of the fixed 2 px,
  0 with `border-collapse: collapse`; the UA sheet gains `table{border-spacing:2px}` (Chrome's
  default) so default tables keep 2 px.

Not done from item 1 (css computes them; boxes has nowhere to put them): `calc()`/`min()`/`max()`
lengths (css Len kinds 14-16 are sent as auto: boxes' `Len` holds one px or % value), separate
vertical border-spacing (boxes has one spacing), `caption-side: bottom` (boxes places captions
above), `aspect-ratio`, `object-fit` (boxes' `Img` has neither), `text-overflow: ellipsis`.
`box-sizing` and min/max-width/height were already mapped by css's `to_boxes` and honoured by
boxes (blocks, inline-blocks, floats, absolute boxes, cells, and now flex items).

**Corpus** (`corpus/25-flex-nav.html` … `32-flex-minmax.html`): a nav bar with `space-between`
and a gapped link row, a holy-grail layout with `flex: 1` and stretched columns, a wrapping card
grid with `gap`, content centred on both axes with `space-around`/`space-evenly` rows, a column
with a sticky footer, nested flex with row-reverse and `order`, a form laid out with flex, min/max
clamping in grow and shrink. Compared with headless Chrome (`file://` pages, network blocked,
contact sheet in the wave's scratch directory): positions and sizes agree up to font widths
(Chrome's default sans is narrower than DejaVu Sans), including grow shares, wrapping, gaps,
stretch, centring, the sticky footer, `order` and the min/max cases. Differences: an empty text
`input` is 4 px tall here (no strut for an empty control, as in normal flow since wave 56).

Proved: `ext3`, `jc_of`, `ai_of`, `ac_of`, `basis_of`, `ord_of`, `fr3`, `b3_of`, `tdisp`, each ≡
its spec; `items ≡ specs.items_w` with the box3 cascade (`items-el_frame-returns`, rewritten as a
chain through `env_k`, `computed_box3`, `fr3`); `ua_sheet3`'s `ensures` and `whole`
(`page-ua_sheet3-returns*`). The index theorems (`tagged`, `shown`, `covered`) are kept and
proved as before: boxes' `text`/`words` cover flex containers (boxes' README, wave 65).

Mutation check (built with `tools/rbuild build //render:render`, then reverted and touched): R4
`jc_of` (code only) maps css's `right` (10) to flex-start: fails in `items-jc_of` (`≡
specs.jc_of`).

Restated meaning (wording unchanged): `page_sheets`' `result ≡ specs.page_sheets …` now means
the box3 reading (`ua_s3`, `mk_sheet w t = record { rules = parse_b3w w t }`; wave 63: `ua_s`,
`parse_bw`); `items`' `result ≡ specs.items_w …` now cascades with `computed_box3` (wave 63:
`computed_box`). `ua_sheet` is unchanged (`parse_bw`, `ua_s`), but `ua_text` gained the
`table{border-spacing:2px}` rule.

## Wave 70 (paint): calc, aspect-ratio, fields, decorations

**Item 1.** `clen` (≡ `specs.clen`) maps css's math lengths (kinds 14 sum, 15 `min()`, 16
`max()`: `pc` hundredths of a percent, `v` hundredths of a px, `pc_neg`/`neg` signs) onto boxes'
calc lengths (kind `16 + 4·op + 2·pc_neg + neg`, `v = min(pc, 65535)·65536 + min(px, 65535)`);
`calc_st` applies it to width, height, min/max, margins; `ext3` to gaps, `text-indent` and
offsets; `basis_of` to `flex-basis`. `asp_st`: `aspect-ratio` with one side px and the other
auto sets the other (rounded down). `fld_sp`: an empty single-line text field (also password)
shows one U+00A0, so it is one line high as in browsers (it was 4 px). Not done: vertical
`border-spacing`, `caption-side: bottom` (boxes' table layout has neither), `object-position`
(css does not parse it: `fit_x`/`fit_y` stay centred).

**Item 2: decorations** (`src/deco.rt`, not specified). `lay_out` also computes, for each item,
a `boxes::Deco` (`Rendered` gains `dix: Vec<u32>` (item → deco index + 1), `decos`, and
`bg_urls: Vec<Vec<u8>>`, the background picture addresses, without `url(…)` and quotes, in
order: picture `npics + k` is `bg_urls[k]`, which the caller appends to the page's pictures).
`paint_page` paints with `boxes::paint_x`. Read from the computed box3 style: radii
(horizontal from `BoxStyle`, vertical from `deco.radius_v_*`), border styles and colours per
side, padding, `outline-*`, `opacity`, `object-fit` (for `img`), `text-overflow`; from css's text
properties (`computed_text3` 135 box-shadow → `css::shadows`, 137 background-image or 136
background → `css::bg_layers`) shadows and layers (stops, angle, `circle`, repeat, origin, clip;
position and size read from the layer's remaining words here: `left`/`right`/`top`/`bottom`/
`center`, lengths, `/ cover|contain|lengths`). A Deco is made only when something in it is not
what plain boxes paint (a radius, a non-solid or multicoloured border, a translucent colour, a
shadow, a layer, an outline, opacity below 1, an `img` with object-fit, an ellipsis).

Work-arounds for css: `computed_text3` gives a box-shadow or background value only when it is a
single word (several words are not read as text: `x3long` takes one word), so `text_fallback`
finds the winning declaration's text among the matching rules and inline declarations
(`!important`, then inline, then specificity, then order; `var()` not substituted). css
composites a translucent colour over a fixed 0x101418, so `part_rgba` recovers the alpha of
`rgb()`/`rgba()` colours written in box-shadow and background (a border colour stays opaque).

Proved: `clen`, `calc_st`, `ext3`, `basis_of`, `asp_st`, `bst`, `fld_sp` ≡ their specs, so
`items ≡ specs.items_w` covers them; `tagged`, `shown`, `covered` unchanged. Decorations are
only tested: corpus pages `33-radius` … `37-images-opacity` against headless Chrome (contact
sheet), and `model/items_model.py` (35 of 37 pages agree at 800 px; 04-forms and 24-badge
differed before this wave).

Mutation check (built with `tools/rbuild build //render:render`, then reverted and touched): R5
`clen` (code only) maps css kind 14 (sum) to boxes' `min()` (`l.kind - 13`): fails in
`items-clen` (`≡ specs.clen`).

## Wave 72 (hn): presentational hints

HTML attributes that browsers turn into CSS (HTML §15 "Rendering": `bgcolor`, `width`, `align`,
`cellpadding`, `<center>`, …) now style the page. `hints_text(&dom)` (`src/hints.rt`, spec
`specs/Hints.antt`) writes one CSS rule per distinct hinted attribute value, of the form
`:where(TAG[NAME="VALUE"])SUFFIX{DECLARATIONS}` (the suffix reaches a table's or row's cells, or
an element's children), and `page_sheets` places that sheet right after the UA sheet and before
the page's sheets. css's cascade puts every sheet after the first at author level, and `:where()`
has specificity 0, so a hint is what §15.3 says it is: an author-level declaration of
specificity 0 that every page rule beats. Duplicate rules are written once.

Mapped (the header of `specs/Hints.antt` has the full list): `bgcolor` with HTML's legacy colour
parsing (`hlegacy`: named colours, `#rgb`, and the "chucknorris" algorithm for anything else;
`transparent` and blank values give nothing); `width`/`height` (non-zero px or %); `align` on
tables (float or auto margins), images, `hr`, cells, divs, rows and headings; `valign` on cells
and from rows and row groups; `nowrap`; `cellspacing` (border-spacing) and `cellpadding` (padding
of the table's own cells); `border` on tables, their cells and images; `hspace`/`vspace`;
`font color/face/size`; `hr color/noshade`; `br clear`; list `type`; `pre wrap`; body text/link
colours and margins. Always: the children of `center` get auto side margins (Chrome's
`-webkit-center`). In quirks mode (dom's flag) tables do not inherit font and text-align
(`table{…:initial}`, §15.3.9). A value is copied into a rule only if it holds no byte that could
end the string or the rule (`hok`), so a page cannot inject CSS through an attribute.

Not mapped: `background` images, `dir`, `hr size`, table `frame`/`rules`, `col span`.
Hacker News against Chrome after this wave (saved copy, 658, 720 and 1024 px): the same layout
up to fonts (DejaVu Sans is wider than Chrome's sans, so a few titles wrap their domain at 658 and
720 px), but the vote arrows are missing (CSS `background-image`, REALWEB defect 3), the 1024 px
(desktop) layout runs "Hacker News" into "new" (`.hnname`'s `margin-right`: boxes has no
horizontal margins on inline elements) and its rows are 2 px taller (line heights of the font).
Written but not yet visible: the hints for image `border` and list `type` (`a`, `i`, `square`, …)
are in the sheet, but boxes draws no border around an image and only disc and decimal markers
(`corpus/34-hints-font.html` against Chrome shows both).

API: `hints_text(dom) -> Vec<u8>` (the sheet text), `hints(tag, attrs)` (one element's rules),
`ahints` (one attribute's), `hlegacy(value) -> Option<u32>` (a legacy colour). css gained
`named_colour` (its named-colour table, public).

Proved: every function of `src/hints.rt` ≡ its spec in `specs/Hints.antt` (loops by invariants in
`proofs/Invariants.antt`), and `page_sheets`' `ensures`.

Restated meaning: `page_sheets`' `result ≡ specs.page_sheets dom.nodes dom.shape dom.quirks ext
imps w` now reads `ua_s3 ∷ mk_sheet w (hints_text ds s q) ∷ asm w imps (page_texts ds s ext)`:
one more sheet, the hints, in second place (wave 65: `ua_s3 ∷ asm …`), and the dom's quirks flag
is an argument.

Tested (`src/tests.rt`): `wave72_legacy_colours` (named, short hex, odd lengths, the
"chucknorris" family, overlong values), `wave72_hint_rules` (exact rule texts; zero widths and
unsafe values give nothing), `wave72_hints_lay_out` (a 50% table in `center` laid out centred
with its `bgcolor` and a cell's). Compared with headless Chrome (network blocked) on a saved copy
of news.ycombinator.com at 720 and 1024 px and on `tests/realweb/hn-table-attrs.html`: the orange
header bar, the #f6f6ef 85% table centred, left-aligned stories and right-aligned ranks match.
Corpus pages `corpus/33-hints-table.html` (bgcolor incl. legacy values, % and px widths,
`center`, cellpadding/cellspacing, align/valign, nowrap, border, an aligned table) and
`corpus/34-hints-font.html` (font, hr, img align/hspace/vspace, br clear, list type, body
margins and link colour) match Chrome at 720 px up to fonts, but for the two items above.

Mutation check (`tools/rbuild run //render:render.dev -- --only hints`, then reverted and
touched): `hclear` (code only) maps `clear="right"` to `left`: fails in `hints-hclear` (≡
`specs.hclear`).

## Proved (code ≡ spec, and theorems about the spec)

Every function in `src/` is total (`#![total]`) and proved free of overflow and out-of-bounds
access. Main contracts:

- `items` — `ensures result ≡ specs.items_w sheets dom.nodes dom.shape sizes vw vh`: the item list
  and index table are the stated function of tree, sheets and sizes (`specs/Items.antt`); proved
  via the loop invariant `items-items` (proofs/Invariants.antt) and `items-el_frame-returns`,
  `kins-step` (proofs/Items.antt).
- `page_sheets` — `ensures result ≡ specs.page_sheets dom.nodes dom.shape ext imps w`
  (`specs/Sheets.antt`: UA sheet `ua_s`, then `asm`: each of `page_texts` — style elements' text
  and linked sheets' texts in document order — after its `imports`); likewise `sheet_links`,
  `page_texts`, `page_imports`; `ua_sheet` `ensures whole { result ≡ specs.ua_s }`
  (proofs/Page.antt `page-ua_sheet-returns-clause-whole`, proofs/Sheets.antt).
- `lay_out` (and `render_page`, which repeats them for `result.page`); wave 56: the layout is
  boxes' `layout_full`, so `laid`, `covered` and `shown` are restated with the premise
  `specs.plain result.walk.items ≡ true` (the page uses no inline-block, table or positioned
  box: see the table below); `walk` and `tagged` are unconditional as before:
  - `walk`: the walk is `items_w`; `laid`: the layout is boxes' `specs.layout` of those items;
  - `covered`: boxes' coverage clause, `words_text layout.text layout.frags ≡ visible items`;
  - **`tagged`** (index theorem): `specs.oks dom.nodes walk.items walk.idx ≡ true`, i.e. the
    table has exactly one entry per item, and each `OpenX` item's entry is an element whose style is
    not display:none, each `Text` item's entry is a text node or an element (`br`/control), each
    `Img` item's entry is an `img` element, and no `Open`/`Image` items occur (`specs/Shown.antt`
    `tag_ok`, `oks`). Proof: proofs/Shown.antt `items-ok` from `wgo-ok`, `visit-ok`, `v_node-ok`,
    `v_box-ok`, `v_kind-ok`, `put-ok`/`put3-ok`/`oks-snoc`; clause proof
    `page-lay_out-returns-clause-tagged`. `oks-at` gives the per-entry form (entry i is the node of
    item i) and `oks-len` the lengths.
  - **`shown`** (coverage, end to end): `words_text layout.text layout.frags ≡ texts walk.items`:
    the words painted show, in order, exactly the non-white-space bytes of the text items (no
    item is hidden by a display:none box, since `oks` says no open item is display:none). Proof:
    `vis-texts` and `page-lay_out-returns-clause-shown`, using only boxes' `covered` clause.
- Wave 59 (`lay_out` and `render_page`): **`laid`** is restated without premise, `result.layout ≡
  specs.layout_full fm walk.items vw vh (root_style vw vh)` (boxes' first `layout_full` clause:
  boxes' specified layout on every page, tables, inline-blocks and positioned boxes included);
  the wave-56 statement is kept as `laid_plain`. New **`words`**: `words_text layout.text
  layout.frags ≡ layout.text` on every page: the words painted show the layout's text, each byte
  once, in order (boxes' `words` clause). Which bytes that text holds is proved for plain pages
  only (`covered`, `shown`).
- Wave 63 (`lay_out` and `render_page`): **`covered`** and **`shown`** hold on every page, with
  no premise. `covered`: `words_text layout.text layout.frags ≡ visible_full walk.items`, where
  boxes' `specs.visible_full` (`system/boxes/specs/Visible.antt`) is the items' visible text in
  the order the page shows it: document order within a run, an inline-block's (or
  inline-table's) text at its place in its line, a table's captions first and then its cells row
  by row, and an absolutely positioned or fixed box's text after the text of the run it is in; on
  a plain page it is `visible`. `shown`: the same words are `cond (plain walk.items) (texts
  walk.items) (visible_full walk.items)`: on a plain page exactly the non-white-space bytes of the
  text items in document order (as before), on any other page `visible_full`. Proofs:
  `page-lay_out-returns-clause-covered` (boxes' `words` and new `text` clauses chained) and
  `page-lay_out-returns-clause-shown` (case split on `plain`, `vis-texts` in the plain case).
- Wave 59 (Chrome fix): the UA sheet (`ua_extra`, `model/ua_extra.css`) gains
  `caption{text-align:center}`, so a table's caption is centred as in Chrome (the caption is laid
  out at the table's width by boxes). `ua_sheet ≡ specs.ua_sheet` holds with the new bytes.
- `node_at` — `ensures result ≡ specs.node_of r.walk.idx (specs.hit x y r.layout.frags)`: the node
  is the index-table entry of boxes' `hit` item; with `tagged`/`oks-at` it is a node of that item's
  kind.
- Wave 56: `node_at_s` — `ensures result ≡ specs.node_of r.walk.idx (specs.hit_at x (min (y +
  scroll_y) (2^32 - 1)) scroll_y r.layout.frags)`; with boxes' `hit_at` `deepest` clause the item
  is the topmost, deepest box at that point with fixed boxes moved by the scroll.
- Wave 56: the index theorem `tagged` is extended to the new items: controls (`OpenX` of
  `ctl_style`/`ctl_ext`, then `Text`), floated images (`OpenX` of `fl_wrap`, then `Img`), table
  parts (`OpenX` with `ext_el`), all proved in `proofs/Shown.antt` (`v_kind-ok`, `v_box-ok`
  rewritten for `bstyle_of`, `ext_el`, the float branch).

Theorem wording, wave 53 → wave 56:

| clause | wave 53 | wave 56 |
|---|---|---|
| `lay_out`/`render_page` `laid` | `result.layout ≡ specs.layout fm walk.items vw (root_style vw vh)` | `specs.plain result.walk.items ≡ true → result.layout ≡ …` (same) |
| `covered` | `words_text … ≡ visible walk.items` | `specs.plain … ≡ true → …` (same) |
| `shown` | `words_text … ≡ texts walk.items` | `specs.plain … ≡ true → …` (same) |
| `walk`, `tagged` (`oks`) | as stated | unchanged wording; `items_w` now emits controls as styled inline-blocks, floated images in wrappers, table display codes, the new `Ext` fields |
| `node_at` | `node_of idx (hit x y frags)` | unchanged |
| `node_at_s` | did not exist | `node_of idx (hit_at x (min (y + scroll_y) (2^32-1)) scroll_y frags)` |

Theorem wording, wave 56 → wave 59:

| clause | wave 56 | wave 59 |
|---|---|---|
| `lay_out`/`render_page` `laid` | `specs.plain walk.items ≡ true → result.layout ≡ specs.layout fm walk.items vw (root_style vw vh)` | `result.layout ≡ specs.layout_full fm walk.items vw vh (root_style vw vh)` (no premise; implies the old one by boxes' `layout_full-plain`) |
| `laid_plain` | did not exist | the wave-56 `laid`, word for word |
| `words` | did not exist | `words_text layout.text layout.frags ≡ layout.text` (no premise) |
| `covered`, `shown`, `walk`, `tagged`, `node_at`, `node_at_s` | as stated | unchanged |

Theorem wording, wave 59 → wave 63:

| clause | wave 59 | wave 63 |
|---|---|---|
| `lay_out`/`render_page` `covered` | `specs.plain walk.items ≡ true → words_text layout.text layout.frags ≡ specs.visible walk.items` | `words_text layout.text layout.frags ≡ specs.visible_full walk.items` (no premise; on a plain page `visible_full` is `visible`, so it implies the old one) |
| `shown` | `specs.plain walk.items ≡ true → words_text … ≡ specs.texts walk.items` | `words_text … ≡ cond (specs.plain walk.items) (specs.texts walk.items) (specs.visible_full walk.items)` (no premise; the plain branch is the old statement) |
| `laid`, `laid_plain`, `words`, `walk`, `tagged`, `node_at`, `node_at_s` | as stated | unchanged |
- `render_page` — `tree`: `result.dom ≡ specs.page_dom html` (dom's `parse_s` with the budgets);
  `info`: `height ≡ layout.height`, `title ≡ title_of dom`; `size`: the surface keeps its size.
- `sizes_of` ≡ `specs.sizes`; `root_style` ≡ `specs.root_style`; `ext_of`, `img_nodes`, `num_of`,
  `tx`, `input_text`, `ctl_text`… each ≡ its spec.

## Only tested

- `links` (dom's `ancestor` has no spec) and the canvas colour: tests in `src/tests.rt` and the
  corpus (`render_demo` prints the links).
- That the walk ends within its fuel (`wfuel = 2 × nodes + 2`, enough when every node is reached
  once, which needs dom's tree shape to be a tree): test `every_item_has_its_node` checks the task
  stack is empty; the corpus agrees with the model.
- That `items_w` is "every text node not under display:none, in document order": `items_w` is
  defined as that walk over dom's `kids` lists, but no theorem relates it to dom's own preorder
  (`below`). Cross-checked instead against `model/items_model.py`, an independent Python model
  (Python's html.parser, its own small cascade): `python3 model/items_model.py --check DEMO FONTS
  WIDTH corpus/*.html` agrees on 19 of the 20 corpus pages at widths 800 and 400 (items and the
  painted words). The one difference is html's tokenizer leaving `&eacute;` undecoded (its named
  entity table is short) — an html gap.
- Rendering: the 24 hand-written pages in `corpus/`, compared by eye with headless Chrome.
  Wave 53 added four float pages (`21-two-column`, `22-float-image`, `23-nav`, `24-badge`):
  `ext_of` now maps css's `float` (65) and `clear` (66) onto boxes' `Ext.float` (0 none, 1 left,
  2 right) and `Ext.clear` (0 none, 1 left, 2 right, 3 both); other values give 0 (spec
  `ext_of` in `specs/Items.antt`, proved equal as before). Compared with Chrome (a contact sheet
  of the four pages, local `file://` pages only): floats beside text, clearing, a nav bar of
  shrink-to-fit floats in an `overflow: hidden` bar that grows to hold them, and a floated tag
  match up to fonts, and a block with `overflow: hidden` goes beside a floated sidebar as in
  Chrome; `position` is not laid out (the badge stays in the flow). A floated `img` element itself is
  not floated (render emits `Img` items, which carry no `Ext`): wrap it in a floated element.

- (Wave 52) `render_demo PAGE OUT WIDTH --vh H --scroll Y`: the viewport only (WIDTH × H),
  painted scrolled down Y px, as the graphical browser paints it, and one line
  `control X,Y WxH NODE NAME` per word or image inside a form control; `tests/gweb.py` compares
  the browser's screens with this output.

- Wave 56, only tested: everything about the layout of pages that are not `plain` (forms are
  not plain any more: every control is an inline-block). Tests `controls_and_breaks` (✓ shown),
  `wave56_tables` (cells of a row side by side inside the table, rows stacked, a colspan cell as
  wide as its columns and the gap, the next block below), `wave56_controls` (an unchecked
  checkbox's frame is 20 × 16 with its margins and hit by `node_at`; `size=10` gives 77 px),
  `wave56_positioned` (absolute at its relative parent's corner, fixed hit by `node_at_s` under
  scroll). Corpus pages written for this wave (not checked in; HTML and PNGs in the scratch
  directory `corpus/`): a form, a data table with caption, colspan and valign, a card grid of
  inline-blocks with inline-block tags and a two-line inline-block on a baseline, a fixed header
  with a positioned badge, relative, absolute and z-indexed boxes, a dropdown menu under a
  button covering the paragraphs below. Compared with headless Chrome (`file://` pages, contact
  sheet `contact.png`): positions match up to fonts (Chrome's default sans is narrower than
  DejaVu Sans); differences: captions are left-aligned here (centred in Chrome), Chrome draws
  native control chrome (rounded buttons, select arrow box, textarea resize grip), a table's
  `th` text is bold and centred in both.

- Wave 56 mutation checks (each built with `tools/rbuild build //render:render`, then
  reverted): R1 inputs get `overflow` 3 instead of 4 in `ctl_ext` (code only): fails in
  `items-ctl_ext` (`≡ specs.ctl_ext`); R2 `lay_out` passes `vh, vw` to `layout_full`: fails in
  `page-lay_out` (`laid`); R3 `node_at_s` does not add the scroll: fails in `page-node_at_s`.

## Not established

- Wave 56: placement for pages with controls, tables, inline-blocks or positioned boxes (only
  the `plain` case is proved). Wave 59: for those pages the layout is boxes' spec (`laid`) and its
  words tile its text (`words`), but that the text is the items' visible text in document order
  (`covered`, `shown`) was proved only for plain pages. Wave 63: `covered` and `shown` hold on
  every page, but on a non-plain page `shown` says the words are `visible_full` (boxes' order:
  nested runs at their place, table captions first, positioned boxes after their run), not
  "the text items' bytes in document order" (that is false there: a table's caption is read
  first, an absolute box's text after its run). Not done: `rowspan`,
  `border-collapse`, `table-layout: fixed`, negative margins (still mapped to 0), `<col>`
  widths, vertical `border-spacing` (wave 65: the horizontal one is read), the `button` element's
  content is laid out as ordinary inline content inside its UA border (not as a control).
- Anything about pixels beyond boxes' theorems (placement, coverage); that the UA sheet matches a
  browser's; `@import` addresses are fetched by the caller (relative to the sheet) and only one
  level deep (imports of imported sheets are not followed).

## Demo

`render_demo PAGE.html OUT.ppm [WIDTH] [--vh H] [--scroll Y] [--focus NODE] [--fonts DIR] [--css FILE…] [--img FILE…] [--dump]`
(`--focus`, wave 56: the focus ring around node NODE, through `paint_page_f`)
(`demo/src/main.rt`, a Linux binary: `tools/rbuild fetch //render/demo:render_demo DEST`). Without
`--css`/`--img` it reads linked sheets, imports and `img` sources relative to the page (local
files only). PNG, JPEG and GIF decode by magic; a missing picture is a grey square. Output is a
P6 PPM as tall as the page (at most 8192 px); it prints title, height, item count and links.
`--dump` prints the item list for the model check.

## What other crates lack (worked around here or left)

- boxes: no borders, padding or backgrounds on inline boxes and no inline-block (form controls
  show their text without a frame); `vertical-align` (sub/sup) not applied; no list marker styles
  other than square/decimal (nested `ul` markers, `disc`, `circle`); dashed/dotted borders draw
  solid (wave 70: drawn by `paint_x` with decorations); no `Item` for a forced line break (render uses a pre-line `"\n"`), no clipping.
- css: `visibility` is not in `to_boxes` (render maps it to `Ext.hidden`); colours with alpha
  below 1 are composited over a dark 0x101418 instead of kept as alpha; no `letter-spacing`,
  `word-spacing`, `text-transform: capitalize`; the UA sheet lacks `ul ul { circle }` and
  `sup/sub` vertical-align.
- dom: no implied `html`/`head`/`body` elements (pages without them get no body margin); `ancestor`
  has no spec; no accessor proved to give a node's preorder position (needed for the
  document-order theorem above).
- html: short named-entity table (`&eacute;` and most Latin-1 names undecoded).

## For browse/nav (wave 56; browse and nav were not changed)

- Focus ring: call `render::paint_page_f(&g.page, fonts, pics, scroll, Some(node), view)` with
  the focused control's or link's node instead of `paint_page` plus nav's own ring; the ring
  then also surrounds empty controls (nav's `node_box` reads words only, so an unchecked
  checkbox or an empty field gets no ring from nav today). For a link, nav's link areas remain
  the better rectangle.
- Clicks: `render::node_at_s(&g.page, x, y_in_view, scroll)` instead of `node_at(&g.page, x, y
  + scroll)` so that a click on a `position: fixed` header hits it under scroll. Click targets
  of controls moved: controls are boxes now (an unchecked checkbox is an 11 × 11 frame with no
  word; a field is as wide as `size` says); `render_demo` lists the frame of a control that has
  no word, and tests/gweb.py takes its click points from that output.
- `links()` gives page coordinates; for a link inside a fixed box they are the unscrolled ones.

## What real pages need next (ranked)

1. Floats: done in wave 53 (boxes); a floated `img` needs an `Img` item with an `Ext` (or render
   wrapping it in a floated box).
2. Flex: done in wave 65 (boxes' mode 2, css's box3 style).
3. Inline-block and inline box decoration (buttons, form controls, badges, link backgrounds).
4. Tables as grids (data tables, many older sites' whole layout).
5. Positioning (absolute/fixed/sticky headers, overlays) and z-order.
6. Clipping (`overflow: hidden/auto`) and scroll containers.
7. `@font-face`/web fonts, `vertical-align`, more list styles, `::before`/`::after` content.

## Wiring plan for nav, browse and desktop

- nav (fetch): for a page, `dom::parse` once, then `sheet_links(&dom)` → fetch each (same TLS
  policy as the page; failed fetch → empty text), `page_imports(&dom, &ext)` → fetch, then
  `page_sheets(&dom, &ext, &imps, vw)`; `img_nodes(&dom)` → fetch each `src` and decode with
  png/jpeg/gif (failure → a 1×1 grey `Picture` so ids stay aligned). Re-run `page_sheets` and
  `lay_out` only when the width changes (`@media`); keep the `Rendered`.
- browse (the browser app): `lay_out` on load and resize; `paint_page(&r, fonts, pics, scroll_y,
  surface)` on every scroll; `links(&dom, &r)` for hover/click targets (resolve `href` against the
  page address); `node_at` for clicks on controls (the node's tag/attributes say which control)
  and text selection; `dom.title()` for the window title; padlock state from nav, drawn by the
  browser chrome, not the page. Forms: `node_at` gives the `input`/`select` node; editing changes
  the dom attribute (`value`, `checked`, `selected`) and re-runs `lay_out`; submission is html's
  form encoding. Scripts: none run; `noscript` content shows (a later script engine would mutate
  the dom and re-run `lay_out`).
- desktop: the browser window owns a `gfx::Surface` of its client area; `render_page` paints into
  it at `scroll_y`; the page height from `PageInfo` sizes the scroll bar.
