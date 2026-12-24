# doc: the document format, layout and a scrolled view

The browser's own document format (no HTML), its reader and printer, a layout in lines of a given
width, and a scrolled view of the lines that draws itself on a `gfx::Surface` and says which link
is under a point. Pure code (no I/O); everything in `src/` is `#![total]`: proved to terminate and
never to panic, for every argument. `demo/` is a binary that draws a built-in document.

The layout result is plain data, for a browser shell to use directly: a `Vec<Line>`, each line
with its style (block kind), prefix, text, a `joined` flag and its link target.

## Wave 12 (`rich`): inline spans — the data model and the plan

Written before the code, as the brief asks; the sections below are updated as each part lands.

**Mark-up stays in the block's bytes.** `Block` is unchanged and so are `parse`, `print`,
`Normal` and their theorems (`value`, `normal`, `round_trip`): a span is bytes inside a heading,
subheading, paragraph or item text. Preformatted text and the old `=> TARGET LABEL` link lines
hold no mark-up. Inline syntax, read left to right by a byte machine (`specs/Inline.antt`):

| Bytes | Meaning |
|---|---|
| `\x` | the byte `x` itself (any byte; how the specials below are written as text) |
| `*` | bold on / off |
| `_` | italic on / off |
| `` ` `` | code on / off |
| `[TARGET LABEL]` | a link to `TARGET` (up to the first space) showing `LABEL`; `[TARGET]`, or a label with no byte other than space, tab, CR, shows `TARGET` |
| `[` inside a link, `]` outside one | themselves |

A paragraph's lines are read as one text, each line followed by a space. A link or a style left
open at the end of a block ends there; an unclosed `[TARGET` is a link showing its target.

**Cells.** Each visible character is one *cell*, a number packing the code point and its mark:
`cell = cp + 2^21 · mark`, `mark = bold + 2·italic + 4·code + 8·link`, where `link` is 0 or
`k + 1` for the document's `k`-th link (counted from 0 over the whole document, in order: inline
links and old link lines alike). Mark-up takes no cells. Text between two changes of mark is
decoded as UTF-8 on its own (a character cut by mark-up gives U+FFFD).

**Lines.** `Line { style, prefix: Vec<u32>, text: Vec<u32>, cells: Vec<u128>, joined, target }`:
`cells` is new (the packed cells of the text), `text` stays the code points (`text = map cell_cp
cells`), so readers of a line's text (`browse::line_chars`, `line_bytes`, the desktop's window
title) are unchanged. `target` stays the old link line's target. `links(&Document) ->
Vec<Vec<u8>>` gives the targets of the document's links in order (`specs.links`).

**Drawing a cell** (an addition to `gfx`: `styled_px`, `Surface::draw_styled`): the glyph, OR its
copy one pixel to the right if bold; in the link colour and underlined (pixel row 15) if a link,
else the code colour if code, else the italic colour if italic, else the line's colour; a cell of
the selected link (`View::draw_sel(s, Some(k))`) in the mark colours.

Theorems kept as they are: `parse` (`value`, `normal`), `print` (`value`, `round_trip`), the
view's scrolling, `block_of`, `block_start` and their lemmas. Restated, with the reason (cells):
- `layout`'s `value` (its spec reads each text block through the inline machine, numbering links
  across blocks), `fits` (over `cells`), `blocks` (`Faithful`: the lines' cells joined back are
  the words of the block's cells, each line's `text` is `map cell_cp` of its `cells`);
  `layout-gaps` over the new layout.
- `View::draw`'s `pixels` (`band_px` draws the prefix with `chars_px` and the cells styled;
  `draw_sel` adds the selected link); `hit`/`target_at` (a link *line* under the point) become
  `link_at` (the link of the cell under the point).
New: `links`' value; an inline round trip (`specs.spans_out` prints spans, the machine reads
them back as their cells and targets, for spans whose targets hold no space or `]` and whose
linked text has a non-space byte).

In `browse`, the selection becomes a link number: `SelOk` is `k < length links`; `n`/`p` step
to the next/previous link in document order (with none selected, the first link at or after the
view's top line / the last before its bottom); Enter and a click on a link's cell follow it; the
link-target theorem (`IsLinkOf`) says a load is the target of link `k` of the page's links;
`SelKept` becomes "the selection is unchanged" (a relayout keeps link numbers); the mark layer
is drawn by doc's `draw_sel`.

## The format (`specs/Format.antt` has the exact rules)

Text is read line by line (lines split at byte 10; *n* newlines make *n* + 1 lines). At the start
of a line:

| Line | Meaning |
|---|---|
| empty | ends the paragraph being read |
| ```` ``` ```` … | opens a preformatted block; its lines, unchanged, run to the next line that starts with ```` ``` ```` (or the end of the text) |
| `# TEXT` | heading |
| `## TEXT` | subheading |
| `- TEXT` | list item |
| `=> TARGET LABEL` | link: `TARGET` is up to the first space, `LABEL` the rest (either may be empty) |
| anything else | a line of a paragraph; consecutive such lines are one paragraph |

Every byte list is a document. The format works on bytes and keeps every byte; layout reads each
block's text as UTF-8 (gfx's `utf8::decode`, wave 11): one code point is one cell, an ill-formed
sequence is one U+FFFD per maximal subpart, and a character the font lacks is drawn as gfx's box.

A document is **normalised** (`specs.Normal`) when each of its blocks could have come from text:
no text holds a newline; a link's target holds no space; a paragraph has at least one line and
each line is non-empty and does not start like another kind of line (```` ``` ````, `# `, `## `,
`- `, `=> `); no preformatted line starts with ```` ``` ````. Nothing else is required: empty
headings, items, labels and preformatted blocks, leading spaces, any non-ASCII bytes, and any order
of blocks are all allowed. `parse` only ever gives normalised documents (`parse-normal`), so
`Normal` is exactly as wide as it can be for a printer whose output reads back: the round trip holds
for every document `parse` can give.

`print` writes each block's lines followed by one empty line: `# t`, `## t`, `- t`, `=> target label`
(`=> target` when the label is empty), the paragraph's lines, or ```` ``` ```` + the lines + ```` ``` ````.

## API

| Item | What it does |
|---|---|
| `enum Block { Heading(Vec<u8>), Subheading(Vec<u8>), Para(Vec<Vec<u8>>), Item(Vec<u8>), Pre(Vec<Vec<u8>>), Link(Vec<u8>, Vec<u8>) }` | A block; `Link(target, label)`. |
| `struct Document { blocks: Vec<Block> }` | |
| `parse(&[u8]) -> Document` | Reads text. |
| `print(&Document) -> Vec<u8>` | Writes text. |
| `enum Style { Title, Subtitle, Body, Bullet, Code, Anchor, Gap }` | A line's kind: heading, subheading, paragraph, item, preformatted, link, the empty line after a block. |
| `struct Line { style, prefix: Vec<u32>, text: Vec<u32>, joined: bool, target: Vec<u8> }` | A laid-out line; `prefix` and `text` are code points (wave 11: they were bytes). `prefix` is an item's `"- "` or `"  "`; `joined` says the line continues a word (or preformatted line) the line before had to cut; `target` is the link's (empty for others). |
| `layout(&Document, columns) -> Vec<Line>` | Greedy word wrap at `max(columns, 3)`; each block's lines then one `Gap` line. A word longer than a line is cut into pieces of the width, one per line; a preformatted line is cut the same way. A link shows its label, or its target when the label is empty. |
| `View::new(lines, rows)` | A view of the lines, `rows` text rows high, top line 0. |
| `v.top()`, `v.rows()`, `v.len()`, `v.max_top()` | Reading it; `max_top = len - rows` (0 if all fit). |
| `v.scroll_down(n)`, `v.scroll_up(n)`, `v.scroll_to(t)`, `v.set_rows(r)` | Move the top line, clamped to `0..=max_top`; `set_rows` moves it up if it has to. |
| `v.draw(&mut Surface)` | Text row `k` is the 16-pixel band from `y = 16k`, filled with the style's background, with prefix + text drawn from `x = 0` in the style's colour; rows past the last line are empty bands. Points below the `rows` rows keep their pixel. |
| `v.hit(x, y) -> Option<usize>` | The index of the link line under the point, if the point is on its prefix + text. |
| `v.target_at(x, y) -> Option<Vec<u8>>` | That line's target. |
| `block_of(&[Line], i) -> usize` | The block line `i` is in: the number of `Gap` lines before it (wave 9). |
| `block_start(&[Line], k) -> usize` | The first line of block `k`: 0 for block 0, else the line after the `k`-th `Gap` line (the number of lines if there are fewer gaps). |

Differences from the interface in `docs/STAGE5.md`: `hit` returns the line's index (and
`target_at` a copy of its target) instead of `Option<&Link>`: lines, not blocks, are what is on the
screen, and an index is what a browser needs to follow or highlight the link (no borrow of the view is
held). `draw` draws from
the surface's top-left corner; to place the view elsewhere, draw onto a surface of its size and
blit (as the demo does). The width bound is stronger than the interface asked: no line is wider than
the width at all, since over-long words are cut. `columns` below 3 is taken as 3.

## What is proved

`tools/rbuild build //doc/...` checks every clause below with no axioms and nothing unproved.
The specs are in `specs/` (`Format.antt`, `Layout.antt`, `Scroll.antt`) and the lemmas in `lemmas/`.

- **Never panics, terminates**: every function in `src/` (`#![total]`), every index and every
  arithmetic operation, for every argument.
- **parse**: `value` (`result ≡ specs.parse text`, the line-by-line reader of `Format.antt`) and
  `normal` (`specs.Normal result`, lemma `parse-normal` in `lemmas/Normal.antt`).
- **print**: `value` (`result ≡ specs.print d`) and `round_trip`
  (`specs.Normal d → specs.parse result ≡ d`, lemma `parse-print` in `lemmas/RoundTrip.antt`).
- **layout**: `value` (`result ≡ specs.layout columns d`); `fits`
  (`Each (Fits (width columns)) result`: every line, prefix included, is at most `max(columns, 3)`
  code points, that is cells; lemma `layout-fits`); `blocks` (`Blocks d result`; lemma `layout-blocks`): the lines are,
  block after block, a body faithful to the block followed by one `Gap` line, where *faithful*
  means that joining the body's texts back (each preceded by a space, or a newline for a
  preformatted block, unless it is `joined` to the line before) gives exactly the block's words
  (maximal runs of code points other than space, tab, CR in the block's text decoded as UTF-8:
  `source (Heading t) = words (utf8_decode t)`, a paragraph's lines decoded one by one), or its
  decoded lines, in order, each preceded by the separator; and every line of the body has the block's style and link target. An empty layout
  does not satisfy it: `Blocks` asks for one body and one gap per block, and a body joins back to
  its block's words, so it is non-empty when the block has any.
- **View**: the type invariant `in_range` (`top ≤ length lines - rows`) holds after every
  method; each scroll method equals its spec (`scroll_down`, `scroll_up`, `scroll_to`,
  `set_rows` in `Scroll.antt`); `draw` has `size` (dimensions unchanged) and `pixels`: every pixel
  equals `specs.view_px v px py old`, stated with gfx's `chars_px` (character by character, gfx's
  character font; wave 11, was `text_px`)
  through `band_px` (helper lemmas `band-split`, `text-off-band`, `row-step`, `draw-step` in
  `lemmas/View.antt`); `hit` and `target_at` equal `specs.hit` and `specs.target_at`
  (`hit-yes`, `hit-not-link`, `hit-past-text`, `hit-bound`).
- **Blocks of lines** (wave 9; `specs/Place.antt`, `lemmas/Place.antt`): `block_of` and
  `block_start` equal `specs.block_of` (`gaps (take i ls)`) and `specs.block_start`. Lemmas:
  `layout-gaps` (a layout has exactly one `Gap` line per block: `gaps (layout c d) ≡ length d`, so
  block k of a document is block k of its layout at any width); `block_start-block` (for
  `k ≤ gaps ls`, the line `block_start ls k` is in block k); `block_start-starts` (that line starts
  a block: it is line 0 or follows a `Gap` line, `StartsBlock`); `block_of-mono` (block numbers
  never decrease down the lines). `browse` uses them to keep a page's place when it is laid out at
  a new width.

Mutation checks (each made the build fail, then was undone): a paragraph printed without its
blank line (round trip), wrapping that allows a line one byte too long (fits), wrapping that drops
the space between words (blocks), lines that drop their text (blocks), text drawn 8 pixels to the
right (draw pixels), `hit` accepting the column just past the text, `scroll_down` clamped wrongly,
`flush` not resetting the mode, a link split at the second space, `starts` comparing one byte
short, and a `flush` that adds an empty paragraph (`parse-normal`). Wave 9: `block_start`'s loop
stepping its line index by 2 (its loop invariant fails), and `StartsBlock` asking for a line after
a non-gap line (lemma `block_start-starts` fails).

Wave 11 (layout in code points) mutation checks, each failing, then restored: the spec's paragraph
source not decoded (the `Blocks` proof fails: the code decodes, so the theorem is tied to
`utf8_decode`); a list item wrapped one column narrower only (`fits` fails); the view's characters
drawn 8 pixels right (`draw`'s pixels fail). Restated in wave 11, with the reason (text is UTF-8):
`source` and `segs` take each text through `utf8_decode`; `Line.prefix`/`text` are code points;
`band_px` uses `chars_px` (was `text_px` over bytes). The theorems themselves (`fits`, `blocks`,
`draw`) are unchanged in form.

## What is only tested

- `src/tests.rt` (8 tests, `tools/rbuild test //doc:all`): each kind of line, odd lines, print and
  read back, wrapping, wrapping by character (accented, Greek and a cut-short sequence), narrow widths, scrolling, and a drawn view compared with gfx's own drawing,
  `hit` and `target_at` on and off a link.
- `demo/`: `demo/check.py` is a separate Python model of the format, the layout and the drawing
  (from the rules above, Python's UTF-8 decoder and gfx's font sources through
  `gfx/font/table.py`, not from the Rattle code; the demo page has a line of accented, Greek,
  Cyrillic, punctuation, arrow and block characters); it compares every
  pixel of the demo's picture. On Linux: `tools/rbuild run //doc/demo:demo -- OUT.ppm`, then
  `python3 system/doc/demo/check.py OUT.ppm`. On the nucleus: the `docdemo` test in `tests/all.sh`
  (`make test`) runs the demo with `/fb`, takes a QEMU screendump after `doc: drawn`, and checks
  it and the log (`doc: first link doc://format`, found with `target_at`) with `check.py`.

## What is not established

- The demo's own I/O (writing `/fb` and the PPM, reading stdin) is proved safe only; its picture
  is tested, not proved.
- One code point is one cell: combining marks, wide (CJK) characters and right-to-left text are
  not shaped; a character outside the font is a box. Words are split only at space, tab and CR
  (not at U+00A0 or other Unicode spaces).
- Nothing about speed: layout is linear in the text, but `draw` redraws every row.
