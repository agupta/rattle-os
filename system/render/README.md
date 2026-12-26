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
- `input`, `select`, `textarea`: `OpenX(style) Text(t) Close` where t is what the control shows:
  ☑/☐ for checkboxes, ◉/○ for radios, nothing for hidden, the value or "Submit"/"Reset" for
  buttons, a bullet per character for passwords, else the value or the placeholder; a select's
  chosen option (the first `selected`, else the first) and " ▾"; a textarea's text;
- any other element: `OpenX(style, ext)`, its children, `Close`. `ext` carries what boxes takes
  beyond `Style`: font family, decoration lines, vertical-align, overflow, opacity, the top-left
  border radius, and `hidden` for `visibility: hidden`.

Text nodes become `Text(bytes)` after the parent's `text-transform` (uppercase/lowercase on ASCII
letters). Comments add nothing. List numbers: `li` count `li` siblings before them and `ol start`.
The UA sheet is css's `ua_box_text` plus `model/ua_extra.css` (form control borders, padding and
font size; `input[type=hidden]` hidden; textarea monospace pre-wrap). The canvas colour is the root
element's background, else the body's, else white.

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
- `lay_out` (and `render_page`, which repeats them for `result.page`):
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
- `node_at` — `ensures result ≡ specs.node_of r.walk.idx (specs.hit x y r.layout.frags)`: the node
  is the index-table entry of boxes' `hit` item; with `tagged`/`oks-at` it is a node of that item's
  kind.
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

## Not established

- Anything about pixels beyond boxes' theorems (placement, coverage); that the UA sheet matches a
  browser's; `@import` addresses are fetched by the caller (relative to the sheet) and only one
  level deep (imports of imported sheets are not followed).

## Demo

`render_demo PAGE.html OUT.ppm [WIDTH] [--fonts DIR] [--css FILE…] [--img FILE…] [--dump]`
(`demo/src/main.rt`, a Linux binary: `tools/rbuild fetch //render/demo:render_demo DEST`). Without
`--css`/`--img` it reads linked sheets, imports and `img` sources relative to the page (local
files only). PNG, JPEG and GIF decode by magic; a missing picture is a grey square. Output is a
P6 PPM as tall as the page (at most 8192 px); it prints title, height, item count and links.
`--dump` prints the item list for the model check.

## What other crates lack (worked around here or left)

- boxes: no borders, padding or backgrounds on inline boxes and no inline-block (form controls
  show their text without a frame); `vertical-align` (sub/sup) not applied; no list marker styles
  other than square/decimal (nested `ul` markers, `disc`, `circle`); dashed/dotted borders draw
  solid; no `Item` for a forced line break (render uses a pre-line `"\n"`), no clipping.
- css: `visibility` is not in `to_boxes` (render maps it to `Ext.hidden`); colours with alpha
  below 1 are composited over a dark 0x101418 instead of kept as alpha; no `letter-spacing`,
  `word-spacing`, `text-transform: capitalize`; the UA sheet lacks `ul ul { circle }` and
  `sup/sub` vertical-align.
- dom: no implied `html`/`head`/`body` elements (pages without them get no body margin); `ancestor`
  has no spec; no accessor proved to give a node's preorder position (needed for the
  document-order theorem above).
- html: short named-entity table (`&eacute;` and most Latin-1 names undecoded).

## What real pages need next (ranked)

1. Floats: done in wave 53 (boxes); a floated `img` needs an `Img` item with an `Ext` (or render
   wrapping it in a floated box).
2. Flex (most current site headers, toolbars and cards).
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
