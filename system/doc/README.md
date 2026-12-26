# doc: the document format, layout and a scrolled view

The browser's own document format (no HTML) with inline spans (bold, italic, code, links), its
reader and printer, a layout in lines of a given width, and a scrolled view of the lines that
draws itself on a `gfx::Surface` and says which link is under a point. Pure code (no I/O); everything in `src/` is `#![total]`: proved to terminate and
never to panic, for every argument. `demo/` is a binary that draws a built-in document.

The layout result is plain data, for a browser shell to use directly: a `Vec<Line>`, each line
with its style (block kind), prefix, text, styled cells, a `joined` flag and its link target.

## Inline spans (wave 12, `rich`)

**Mark-up stays in the block's bytes.** `Block` is unchanged and so are `parse`, `print`,
`Normal` and their theorems (`value`, `normal`, `round_trip`): a span is bytes inside a heading,
subheading, paragraph or item text. Preformatted text and the old `=> TARGET LABEL` link lines
hold no mark-up. Inline syntax, read left to right by a byte machine (`specs/Inline.antt`,
`src/inline.rt`):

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
The machine also keeps the visible bytes it decodes (`Ink.raw`: mark-up removed, escapes undone,
a blank label's target included), for a reader of the bytes such as a converter's text theorem.

**Cells.** Each visible character is one *cell*, a number packing the code point and its mark:
`cell = cp + 2^21 · mark`, `mark = bold + 2·italic + 4·code + 8·link`, where `link` is 0 or
`k + 1` for the document's `k`-th link (counted from 0 over the whole document, in order: inline
links and old link lines alike). Mark-up takes no cells. Text between two changes of mark is
decoded as UTF-8 on its own (a character cut by mark-up gives U+FFFD). The space put between two
words when a line is wrapped is a cell with mark 0 (so a link's words are underlined and
clickable, the space between them is not).

**Lines.** `Line { style, prefix: Vec<u32>, text: Vec<u32>, cells: Vec<u128>, joined, target }`:
`cells` is new (the packed cells), `text` stays the code points (`text ≡ cps cells`, part of the
`blocks` theorem), so readers of a line's text (`browse::line_chars`, `line_bytes`, the desktop's
window title) are unchanged. `target` stays the old link line's target. `links(&Document) ->
Vec<Vec<u8>>` gives the targets of the document's links in order (`specs.links`).

**Drawing a cell** (an addition to `gfx`: `styled_px`, `Surface::draw_styled`): the glyph, OR its
copy one pixel to the right if bold; in the link colour (0x81a1c1) and underlined (pixel row 15)
if a link, else the code colour (0xa3be8c) if code, else the italic colour (0xb48ead) if italic,
else the line's colour; a cell of the selected link (`View::draw_sel(s, Some(k))`) in the mark
colours (text 0x101418 on 0x81a1c1), still underlined and bold as marked.

## Images (wave 14, `pageimg`)

`Block::Image(target, alt)`, written `!> TARGET ALT` on a line of its own (split like a link line;
`!> TARGET` when the alt text is empty). `!` is no inline mark-up and `!> ` started no kind of line
before, so the new line kind takes nothing from the other kinds except paragraph lines starting
`!> `, which `Normal` now excludes (html puts a space in front of such a line, as it does for the
other kinds). Laid out by `layout`, an image is the text `[image: ALT]` (`[image]` for an empty
alt, `specs.img_shown`), decoded as UTF-8, as cells with no mark and no link, in the `Body` style,
wrapped like a paragraph: an image adds no link to `links`. `images(d)` lists the image targets in
order.

Pictures (`specs/Pictures.antt`): `layout_pics(d, columns, sizes)` lays `d` out as `layout` does,
except that an image block whose target has an entry `(target, n)` in `sizes` (the first such) is
`n` lines of a new style `Figure` (no cells, no text, the target in `target`), then its `Gap`
line. A browser that has a picture of `n` text rows for the image draws it over those lines
(`browse`). `Figure` rows are drawn as empty rows in the page's colours (`fg_of`/`bg_of`, like
`Body`). Proved: `layout_pics` equals `specs.layout_pics`; lemma `layout-pics-nil` (with no sizes it
is `layout`: `layout_pics c [] d ≡ layout c d`); lemma `layout-pics-gaps` (with any sizes, one Gap
line per block: `gaps (layout_pics c sz d) ≡ length d`, so `block_of`/`block_start` find blocks
as in `layout`). Mutation check: a picture block without its Gap line (spec and code) fails
`layout-pics-gaps`. Tested (`image_blocks`): 3 `Figure` rows for a target listed twice (the first
entry counts), the other image as before, no sizes giving `layout`'s lines.

## Form controls (wave 19, `forms2`)

`Block::Field(key, value)`, written `?> KEY VALUE` on a line of its own (split like a link line;
`?> KEY` when the value is empty): a form control of the page where it stands. `?> ` started no
kind of line before, so the only change to the format is that a paragraph line may not start with
`?> ` (`Normal`'s `Plain` excludes it; html puts a space in front of such a line, as for the other
kinds). Laid out by `layout`, a control is **one link**: its text `field_shown KEY VALUE`
(`specs/Layout.antt`), decoded as UTF-8, as cells with the next link's mark, in the `Body` style,
wrapped like a link line; its target in `links` is empty. So a browser selects, draws and clicks
controls exactly as links, in page order with them. `field_shown` by the key's first byte: `t` a
text field `[VALUE]`, `T` one being edited `[VALUE_]` (the `_` is the caret), `p`/`P` a password
the same with one `*` per byte, `s` a submit button (wave 21: also `x`, a reset button) `<VALUE>`, `c`/`C` a checkbox `[ ]`/`[x]`,
`r`/`R` a radio button `( )`/`(o)`, `o` a select `{VALUE}`; any other key shows its value.

`specs/Fields.antt`, `src/fields.rt`: `fields(d)` (each Field's key and value, in order),
`field_link(d, k)` (`Some(j)` if link `k` is the cells of the `j`-th control, `None` if it is a
link), `set_field(d, i, key, value)` (the document with its `i`-th control replaced), each proved
equal to its spec. Every earlier theorem keeps its statement; `parse`, `print` (round trip),
`layout` (`fits`, `blocks`: a control's lines are faithful to its shown text, like a link line's),
`links`, `layout_pics`, the gaps lemmas gained the new case in their proofs. **Restated**: `Plain`
(a paragraph line may not start with `?> `), so `Normal` is narrower by exactly the lines that now
read as controls, and `parse-normal`/`round_trip` keep their statements. Tested (`field_blocks`):
every kind shown, link numbers and `field_link` across links and controls, the cells' link mark,
print/read back, `set_field` (and out of range).

Wave 21 (forms3): a reset button `x` shows `<VALUE>` like a submit button (`field_shown`;
tested in `tests.rt`). A chosen radio button `R` shows `(o)` (was `(*)`; the brief's form).
`put_fields(d, fs)` (`specs.put_fields`, `put_go`): the document with its i-th control replaced
by `Field fs[i].0 fs[i].1` for each i below `length fs`, everything else kept; code = spec (loop
invariant `fields-put_in`, hand proof `proofs/Fields.antt`). Lemma **`fields-put`**
(`lemmas/Fields.antt`): `length fs ≡ length (fields d) → fields (put_fields d fs) ≡ fs`, so the
shell's new field blocks are exactly what the page then holds. Mutation check: `put_go` keeping
the old value (spec): `fields-put` fails. Tested: `tests.rt` (`(o)`, `put_fields`).

## Colour, lines, alignment and indent (wave 25, `styled2`)

**Commands.** A strict extension of the inline mark-up: `\{CMD}` (a backslash, then `{`) is a
command, read by the same byte machine (`Ink.mode` 3, `cmd_step`, `apply_cmd` in
`specs/Inline.antt`). Before wave 25 `\{` meant the byte `{`; nothing writes that (html escapes
only `\ * _ ` [ ]`, the demo and tests never used it), so every old document lays out as before
(the old pixel tests are unchanged); since wave 25 html writes commands for a page's colours
(`html/README.md`). Commands take no cells.

| Command | Meaning |
|---|---|
| `\{fRRGGBB}` / `\{bRRGGBB}` | the text colour / background of the cells that follow (`\{f}`, `\{b}`, or anything but 6 hex digits: none) |
| `\{u}` / `\{U}` | underline on / off |
| `\{s}` / `\{S}` | line-through on / off |
| `\{o}` / `\{O}` | (wave 47) overline on / off |
| `\{FRRGGBB}` / `\{BRRGGBB}` | the block's text colour / background (its last setting counts) |
| `\{l}` / `\{r}` / `\{c}` | the block's alignment: left (0), right (1), centred (2) |
| `\{iN}` | the block's indent, N cells (decimal, at most 999; anything else 0) |
| `\{}`, any other letter | nothing |

A space inside a command abandons it (the space is text); a command not closed by the end of the
block does nothing. Block attributes (`Ink.bfg bbg align indent`) are the block's final state;
preformatted blocks, link lines, images and controls have none.

**Cells.** `mark = bold + 2·italic + 4·code + 8·(link mod 2^51) + 2^54·paint`, `paint = fg +
2^25·bg + 2^50·underline + 2^51·strike`, each colour 0 (none) or 2^24 + 0xRRGGBB. A link number is
kept modulo 2^51 (a document has fewer links than that; `cell_link` masks). A cell without
commands has paint 0, so it is the same number as before.

**Lines.** `Line` gains `paint: u64`: the block's colours, `bfg + 2^25·bbg` (0 for gaps and
figures). A line's prefix is `line_prefix`: the indent (`indent_at`: at most width - 3), the
item marker (first line) or its two spaces, then the alignment's spaces (`pad`: none, the room
left over, or half of it rounded down). A block is wrapped `indent` columns narrower.

**Drawing.** A line with block colours draws its band and prefix in them; a cell's colour is the
selection's, else its own text colour, else link, code, italic, the line's; its background the
selection's, else its own, else the line's. Underlined if a link or `\{u}`; line-through is
pixel row 8 in the cell's text colour (a `fill_rect` of 8×1).

**Theorems** (`layout`'s new clauses, `lemmas/Wrap.antt`, `lemmas/Colour.antt`, `specs/Colour.antt`):

- `placed` — `Placement (width columns) d result`: block by block, every line of block b (ink a)
  has a prefix `spaces (indent_at w a) ++ r` (its cells start at the indent or right of it); if
  centred, `length prefix = indent + length marker + (room - cells)/2`; if right-aligned,
  `length prefix + length cells = w`. With `fits` (unchanged in statement), a centred or
  right-aligned line still fits the window.
- `uncoloured` — `uncolour_lines result ≡ layout columns (decolour d.now)`: colours change no
  line. `decolour` replaces the letter of each colour command (`f b F B u U s S`) by `x` (a command
  that does nothing), tracked by the machine itself; `uncolour` clears a line's paint and each
  cell's paint bits. Proved by running the machine in lock step on the two texts
  (`step-uc`), then words, wrapping and dressing commute with erasing the paint.
- `fits` is still proved with the narrower room: `segs-fit` now says every segment fits
  `room w b a`, and `dress-fits` that prefix plus cells fit `w`.

**Restated (forced), with the reason:** `mark`, `cell_link` (the paint above the link; link mod
2^51); `Ink` (new fields) and `ink_step` (mode 3; `\{` in mode 1); `ink_of` of a link line or
control (link number mod 2^51, as in marks); `Line` (field `paint`); `segs_of` (indent argument),
`segs` (indent), `dress` (width and ink arguments, `line_prefix`, `paint`), `gap`/`fig_line`
(paint 0); `segs-fit`, `dress-fits`, `dress-rejoin`, `dress-tags`, `gaps-dress` (dress's new
arguments; `segs-fit` with `room`); `cell_fg`, `cell_bg`, `cells_px`, `band_px` (the line's paint
and span colours, the line-through); `push_packs` requires `m < 2^106`. `layout`'s `value`, `fits`,
`blocks`, `layout_pics`, `page_lines`, the field lemmas and the view's clauses keep their
statements.

**Mutation checks** (each made the build fail, then restored): the spec's centring pad off by
one (`dress-placed` fails); `\{f…}` also setting the indent (`apply-colour` fails: colours would
change the layout); the code's centring pad off by one (`layout-line_prefix` fails); the
line-through drawn on pixel row 9 (`view-draw_cell` fails).

## Overline (wave 47, `wirecss` item 4)

**Command.** `\{o}` / `\{O}`: overline on / off (additive: before wave 47 these letters did
nothing, and no writer used them). `Ink` gains `over : Bool` (start false); `apply_cmd` sets it
for `o` (111) and clears it for `O` (79), after the old letters; `colour_letter` (what `decolour`
erases) now includes `o O`, so the overline, like the other paint, changes no line.

**Cells.** `paint = fg + 2^25·bg + 2^50·underline + 2^51·strike + 2^52·overline` (`specs.paint`;
`cell_over c = bit 52 of cell_paint c`). With the bit the paint is below 2^53, the mark below
2^107, and a cell `cp + 2^21·mark` below 2^128, which still fits the `u128` cell (`Ink::paint`'s
`bound` clause: `result < 2^53`, was `< 2^52`; `Ink::mark`'s: `result < 2^107`, was `< 2^106`;
`push_packs` requires `m < 2^107`, was `m < 2^106`).

**Drawing.** The overline is the cell's pixel row 0 in its text colour (`over_at`: an 8×1
`fill_rect`, drawn after the line-through), as the line-through is row 8 and the underline row 15.

**Restated, with the reason:** `Ink`, `ink_start` (the new field), `paint` (bit 52), `apply_cmd`
(the two letters), `colour_letter` (`o`, `O`), `cell_at` (`over_at` around the old drawing), and
the paint lemmas of `lemmas/Colour.antt`: `uc` (the machine with its paint erased) also clears
`over`; `apply-colour` and `apply-plain` take the two new letters (cases `o1`, `o2`); `mark-uc`,
`step-uc`, `uncoloured` keep their statements. `lemmas/View.antt`'s `cells-off-band` and
`cells-right` unfold `over_at` too (same statements). `layout`'s `value`, `fits`, `placed`,
`uncoloured`, the view's `pixels` clauses keep their statements.

Only tested: `overline_paint` (`src/tests.rt`: the bit set, cleared, beside underline and
line-through, and the widest paint packed); the demo (`demo/src/main.rt` has a line with
`\{u}`, `\{s}`, `\{o}` and all three over a colour, drawn and compared with `demo/check.py`,
which reads and draws the overline the same way; browse's `demo/session.py` uses that model).

Mutation checks (each made the proof check fail, then restored): the overline drawn on pixel row
1 (`view-draw_cell` fails); `\{O}` setting the overline (`inline-impl-Ink-apply` fails); the paint
leaving out bit 52 (`inline-impl-Ink-paint` fails).

## Backgrounds that fill (wave 27, `styled3`)

**Span backgrounds cover the spaces between their words.** When a line is drawn (`band_px`,
`specs/Scroll.antt`), its cells are first passed through `filled` (`fill_go`, `gap_fill`): a space
whose neighbours on both sides have the same span background (not none) is drawn with that
background. The line's cells, links and selection are unchanged (`filled` is drawing only; the
cell list `Line.cells` and `layout.uncoloured` are as before).

**A block's background covers its whole lines.** `Line` has a new field `indent` (the cells of
indent the line was placed at: `indent_at w a` for a text line, 0 for gaps, figure lines and
controls), and `band_px` paints the band's left part, from the indent's start to x = 0, in the
line style's background too (`fill_px 0 y (8·indent) 16 (bg_of style)`), so the block background
`\{BRRGGBB}` runs from the left edge through the indent to the right edge of the column. The
right part was already painted by the old band. Pages without `\{B}` look exactly as before: a
line style's background with no block background is the page background (or the code
background, which an indented line never has).

Proved: `view::filled` equals `filled` (invariant `view-filled`, lemmas `fill-mid`, `fill-last`,
`lemmas/View.antt`); `draw_row` equals `band_px` (`row-step` gets the fact that the indent strip
lies left of the band). `layout.uncoloured` and every layout clause keep their statements; the
`Line` records in `lemmas/Colour.antt` (`dress-u`, `dress-same`) gained the `indent` field.
Tested: the demo's pixel check (`demo/check.py`, which models `filled` and the indent strip): 0
pixels differ.

## Controls in the line of text (wave 31, `inline`)

**Joined blocks.** A control stays a `Field` block (so `fields`, `set_field`, `put_fields`,
`field_link` and the numbering of links are unchanged), and the text around it says that it is
joined to it with the mark `\{+}`, an inline command that changes nothing (the inline machine
ignores an unknown command: no cell, no style). A heading's, subheading's, item's or paragraph's
text *joins the next block* when it ends with the word `\{+}` (the text, a paragraph's lines read
as one text each followed by a space, a heading's text followed by a space, ends with
` \{+} `, or is exactly `\{+} `); a paragraph *joins the previous block* when its text starts
with `\{+} `. Block p is joined to the next block b (`joined_to`) when p joins the next block and b
is a control, or p is a control and b joins the previous block. The space before the mark is
required so that a page's own text `\{+}`, which html writes escaped (`\\{+}`), joins nothing.

**Runs.** `runs d` cuts the document into maximal runs of joined blocks (`runs_go`; lemma
`runs-cover`: the runs, put back together, are the document). A run of one block is laid out
exactly as before (`block_lines`). A longer run is one flow: its units (`units`) are the words of
each text block's cells and, for each control, all its cells as **one** word (a control is never
cut at a space); they are wrapped greedily (`wrap`) at the room of the run's first block (the width
less its indent and marker) and dressed with that block's style, marker and attributes; then one
`Gap` line. So a run of `Name \{+}`, `?> t0 Ann Lee`, `\{+} and age \{+}`, `?> t1 42`,
`\{+} please.` is the one line `Name [Ann Lee] and age [42] please.` at 40 columns, and at 16:
`Name [Ann Lee]` / `and age [42]` / `please.`: a control that does not fit in the rest of the line
goes to the next line whole. `layout` is now `lay_runs columns [] (runs d)`, and
`layout_pics` lays out run by run (`pics_runs`: a run of one block as before, an image's figure
rows included; an image is never joined).

**Proved** (clauses of `layout`, lemmas in `lemmas/Runs.antt`, `Place.antt`, `Pics.antt`):

- `whole` (new): `Whole (width columns) d result`: in every run of more than one block, each
  control's cells, if it shows any and they are no wider than the run's room, are a contiguous
  slice of the cells of one line (`OnLine u body`: some line's cells are `a ++ u ++ z`; lemma
  `layout-whole`).
- `layout-no-joins` (new lemma): `NoJoins d → layout c d ≡ layout1 c d`, where `layout1` is the
  layout before wave 31, word for word (`layout1_from`, block by block). A document none of whose
  blocks is joined to the next (no text ending or starting with the mark next to a control) is
  laid out exactly as before.
- `value`, `fits` (every line at most the width), `uncoloured` (layout commutes with removing
  colour) keep their statements.
- `blocks`, `placed`: restated per run (below); for a document with no joins each run is one block
  and they say what they said.
- `layout-gaps`, `layout-pics-gaps`: one `Gap` line per run.
- `layout-pics-nil` (no sizes: `layout_pics` is `layout`) keeps its statement.

**Restated in wave 31** (old → new, with the reason: a run of joined blocks shares its lines and
its one gap line, so "one body and one gap per block" no longer holds when there are joins):

- `Blocks d lines`: was `BlocksFrom [] d lines` (per block: a body `Faithful` to the block, then
  a gap); now `RunsFrom [] (runs d) lines` (per run: a body then a gap; for a run of one block the
  body is `Faithful` to it as before; for a longer run the body's cells joined back with spaces are
  exactly the run's units, `rejoin 32 body ≡ spaced 32 (units ls run)`, and every line has the
  first block's style and target and `text ≡ cps cells`).
- `Placement w d lines`: was `PlacedFrom w [] d lines` (each block's lines `Placed` by its own
  ink); now `PlacedRuns w [] (runs d) lines` (each run's lines `Placed` by its first block's ink).
- `layout-gaps`: was `gaps (layout c d) ≡ length d`; now `gaps (layout c d) ≡ length (runs d)`.
  `block_of`/`block_start` therefore count runs; `browse`'s relayout (`Relay.antt`) keeps its
  statement, since a page and its relayout have the same runs.
- `layout-pics-gaps`: was `gaps (layout_pics c sz d) ≡ length d`; now `≡ length (runs d)`.
- `specs.layout`, `specs.layout_pics`: defined run by run (`lay_runs`, `pics_runs`); the old
  `layout_from`, `layout_pics_from` and their `_from` lemmas are gone, `layout1` keeps the old
  definition for `layout-no-joins`. `lines_of` in `src/layout.rt` is gone: `layout` is
  `layout_pics` with no sizes.

**Tested** (`joined_runs` in `src/tests.rt`): the sentence above at 40, 16 and 10 columns (the
control's cells keep its link mark, the control is still link 0 and field 0), a label and checkbox
row (`[x] I agree`), a page's escaped `\\{+}` joining nothing, an item heading a run (its marker
then two spaces), and a control typed into (`set_field`) relaid in place. `demo/check.py` models
runs (`runs`, `joined`), used by browse's and the network rigs' models.

**Not established**: a control on a line of its own (a run of one block) is wrapped by words as
before (its cells may be cut at a space if the width is too small, and the space between its words
has no link mark), so `whole` speaks of controls in runs; a control wider than the room is cut by
`wrap` into pieces of the width. A `<br>` inside a run is not kept (a run is one flow of words).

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
| `!> TARGET ALT` | image (wave 14): `TARGET` (the picture's address) and `ALT` (its text) split as a link's |
| anything else | a line of a paragraph; consecutive such lines are one paragraph |

Every byte list is a document. The format works on bytes and keeps every byte; layout reads each
block's text as UTF-8 (gfx's `utf8::decode`, wave 11): one code point is one cell, an ill-formed
sequence is one U+FFFD per maximal subpart, and a character the font lacks is drawn as gfx's box.

A document is **normalised** (`specs.Normal`) when each of its blocks could have come from text:
no text holds a newline; a link's or image's target holds no space; a paragraph has at least one line and
each line is non-empty and does not start like another kind of line (```` ``` ````, `# `, `## `,
`- `, `=> `, `!> `); no preformatted line starts with ```` ``` ````. Nothing else is required: empty
headings, items, labels and preformatted blocks, leading spaces, any non-ASCII bytes, and any order
of blocks are all allowed. `parse` only ever gives normalised documents (`parse-normal`), so
`Normal` is exactly as wide as it can be for a printer whose output reads back: the round trip holds
for every document `parse` can give.

`print` writes each block's lines followed by one empty line: `# t`, `## t`, `- t`, `=> target label`
(`=> target` when the label is empty), `!> target alt` (`!> target`), the paragraph's lines, or ```` ``` ```` + the lines + ```` ``` ````.

## API

| Item | What it does |
|---|---|
| `enum Block { Heading(Vec<u8>), Subheading(Vec<u8>), Para(Vec<Vec<u8>>), Item(Vec<u8>), Pre(Vec<Vec<u8>>), Link(Vec<u8>, Vec<u8>), Image(Vec<u8>, Vec<u8>), Field(Vec<u8>, Vec<u8>) }` | A block; `Link(target, label)`, `Image(target, alt)`, `Field(key, value)` (wave 19). |
| `struct Document { blocks: Vec<Block> }` | |
| `parse(&[u8]) -> Document` | Reads text. |
| `print(&Document) -> Vec<u8>` | Writes text. |
| `enum Style { Title, Subtitle, Body, Bullet, Code, Anchor, Gap }` | A line's kind: heading, subheading, paragraph, item, preformatted, link, the empty line after a block. |
| `struct Line { style, prefix: Vec<u32>, text: Vec<u32>, cells: Vec<u128>, joined: bool, target: Vec<u8> }` | A laid-out line; `prefix` and `text` are code points (wave 11: they were bytes); `cells` are the text's cells (code point and mark, wave 12). `prefix` is an item's `"- "` or `"  "`; `joined` says the line continues a word (or preformatted line) the line before had to cut; `target` is a link line's (empty for others). |
| `layout(&Document, columns) -> Vec<Line>` | Greedy word wrap of the visible cells at `max(columns, 3)`; each run's lines then one `Gap` line (wave 31: a run is a block, or blocks joined to controls by `\{+}`, laid out as one flow). A word longer than a line is cut into pieces of the width, one per line; a preformatted line is cut the same way. A link line shows its label, or its target when the label is empty. |
| `layout_pics(&Document, columns, &[(Vec<u8>, usize)]) -> Vec<Line>` | `layout`, an image block with an entry for its target being that many `Figure` rows then its gap (wave 14). |
| `images(&Document) -> Vec<Vec<u8>>` | The targets of the document's image blocks, in order (`specs.images`; wave 14). |
| `links(&Document) -> Vec<Vec<u8>>` | The targets of the document's links (inline links and link lines), in order: link `k`'s cells have link mark `k + 1`. |
| `View::new(lines, rows)` | A view of the lines, `rows` text rows high, top line 0. |
| `v.top()`, `v.rows()`, `v.len()`, `v.max_top()` | Reading it; `max_top = len - rows` (0 if all fit). |
| `v.scroll_down(n)`, `v.scroll_up(n)`, `v.scroll_to(t)`, `v.set_rows(r)` | Move the top line, clamped to `0..=max_top`; `set_rows` moves it up if it has to. |
| `v.draw(&mut Surface)` | Text row `k` is the 16-pixel band from `y = 16k`, filled with the style's background, with the prefix drawn from `x = 0` in the style's colour and then the cells styled (above); rows past the last line are empty bands. Points below the `rows` rows keep their pixel. `draw` is `draw_sel(s, None)`. |
| `v.draw_sel(&mut Surface, Option<usize>)` | The same with link `k`'s cells in the mark colours. |
| `v.link_at(x, y) -> Option<usize>` | The number of the link whose cell is under the point (the prefix and the cells past the text are no link). |
| `block_of(&[Line], i) -> usize` | The block line `i` is in: the number of `Gap` lines before it (wave 9; since wave 31 a run of joined blocks is one such block). |
| `block_start(&[Line], k) -> usize` | The first line of block `k`: 0 for block 0, else the line after the `k`-th `Gap` line (the number of lines if there are fewer gaps). |

Differences from the interface in `docs/STAGE5.md`: `link_at` returns the link's number (its
target is `links(d)[k]`) instead of `Option<&Link>` (no borrow of the view is held; wave 12
replaced `hit` and `target_at`, which found a link *line*). `draw` draws from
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
  cells; lemma `layout-fits`); `blocks` (`Blocks d result`; lemma `layout-blocks`): the lines are,
  block after block, a body faithful to the block followed by one `Gap` line, where *faithful*
  means that joining the body's cells back (each line preceded by a space cell, or a newline for a
  preformatted block, unless it is `joined` to the line before) gives exactly the block's visible
  words (maximal runs of cells other than space, tab, CR among the cells the inline machine makes
  of the block's text: `source ls (Heading t) = words (inline ls t).out`, a paragraph's lines read
  as one text, a link line's label or target in its link's mark), or a preformatted block's
  decoded lines, in order, each preceded by the separator; and every line of the body has the
  block's style and link-line target, and its `text` is the code points of its cells. Links are
  numbered across blocks (`BlocksFrom ls`, `ls` the targets of the links before). An empty layout
  does not satisfy it: `Blocks` asks for one body and one gap per block, and a body joins back to
  its block's words, so it is non-empty when the block has any.
- **links**: `result ≡ specs.links d` (the targets the inline machine and the link lines collect,
  block after block, which are exactly the targets whose numbers the cells carry, by the same
  definitions).
- **View**: the type invariant `in_range` (`top ≤ length lines - rows`) holds after every
  method; each scroll method equals its spec (`scroll_down`, `scroll_up`, `scroll_to`,
  `set_rows` in `Scroll.antt`); `draw` and `draw_sel` have `size` (dimensions unchanged) and
  `pixels`: every pixel equals `specs.view_sel_px v sel px py old` (`view_px v = view_sel_px v
  None`), through `band_px`: the prefix with gfx's `chars_px`, then each cell with gfx's
  `styled_px` (glyph OR glyph shifted one pixel if bold, underline row 15 if a link) in
  `cell_fg`/`cell_bg` (mark colours for the selected link's cells, else link, code, italic or the
  line's colour) (helper lemmas `band-split`, `band-cells`, `cells-right`, `text-off-band`,
  `cells-off-band`, `row-step`, `draw-step` in `lemmas/View.antt`); `link_at` equals
  `specs.link_at` (`link_at-on`, `link_at-prefix`, `link_at-below`, `link_at-past`). `gfx`'s
  `styled_pixel` and `Surface::draw_styled` equal `styled_px` / `styled_at` (additions to gfx).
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

Wave 12 (inline spans) mutation checks, each failing, then restored: the italic bit counted when
italic is off (`inline-impl-Ink-mark`); links underlined only from link 2 on (`view-draw_cells`);
`link_at` giving the mark's link number without the `- 1` (`view-impl-View-link_at`); the space
test on `c % 2097151` instead of the code point (`layout-add_words`); wrapping without the space
between words (`layout-wrap`). Restated in wave 12, with the reason (mark-up takes no cells, and a
link is a span): `source`, `segs`, `Faithful`, `Blocks` (over the inline machine's cells, links
numbered across blocks: `BlocksFrom`), `Fits` (over `cells`), `band_px`/`view_px` (cells styled,
`view_sel_px` with a selected link), `layout-gaps`/`layout-fits`/`layout-blocks` (through their
`_from` forms); `hit`/`target_at` (a link line under a point) are replaced by `link_at` (the link
of the cell under a point) — a link line is now a run of link cells, so `link_at` covers it.

## What is only tested

- `joined_runs` (wave 31): controls in the line of text (above).
- `commands_paint_and_place` (wave 25): each command's paint bits, bad colours, a space abandoning a
  command, centred, right, indented (and capped) blocks, an item's marker after its indent, block
  paint, and a drawn row compared with gfx's drawing plus the line-through row.
- `src/tests.rt` (10 tests, `tools/rbuild test //doc:all`): each kind of line, odd lines, print and
  read back, wrapping, wrapping by character (accented, Greek and a cut-short sequence), narrow widths, scrolling, a drawn view compared with gfx's own drawing
  (a link line underlined; with the link selected, in the mark colours), `link_at` on and off a
  link; spans (bold, italic, code, escapes, links with labels, `[t]` and a blank label showing
  the target, an escaped `[`, an unclosed link, link numbers across blocks) and wrapping by
  visible text.
- `demo/`: `demo/check.py` is a separate Python model of the format, the layout and the drawing
  (from the rules above, Python's UTF-8 decoder and gfx's font sources through
  `gfx/font/table.py`, not from the Rattle code; the demo page has a line of accented, Greek,
  Cyrillic, punctuation, arrow and block characters); it compares every
  pixel of the demo's picture, including a paragraph with bold, italic, code and an inline link
  (its own model of the inline machine, the styled drawing and the underline). On Linux: `tools/rbuild run //doc/demo:demo -- OUT.ppm`, then
  `python3 system/doc/demo/check.py OUT.ppm`. On the nucleus: the `docdemo` test in `tests/all.sh`
  (`make test`) runs the demo with `/fb`, takes a QEMU screendump after `doc: drawn`, and checks
  it and the log (`doc: first link doc://format`, the first row starting with a link cell, found
  with `link_at`) with `check.py`.

## What is not established

- The demo's own I/O (writing `/fb` and the PPM, reading stdin) is proved safe only; its picture
  is tested, not proved.
- One code point is one cell: combining marks, wide (CJK) characters and right-to-left text are
  not shaped; a character outside the font is a box. Words are split only at space, tab and CR
  (not at U+00A0 or other Unicode spaces).
- Nothing about speed: layout is linear in the text, but `draw` redraws every row.
- No inline round-trip theorem: there is no printer of spans, so nothing proves that the inline
  machine reads back what some printer of styled text wrote (the plan named one, `spans_out`; it
  was not done). Nor is it proved that the link marks in the cells are all below
  `length (links d) + 1` (true by construction: both come from the same machine; `browse` checks
  `k < links.len()` at run time instead). Text without mark-up gives the same words as before wave
  12 (each byte goes to `put`), but that is tested, not proved as a theorem.
- Bold over a glyph that touches its cell's right edge loses the shifted copy's last column (it
  stays within the cell).
