# browse: the browser shell

The system's document browser, as a pure state machine (`Browser`), a drawing of its state on a
`gfx::Surface`, and a decoder for `/mouse` packets (`MouseDecoder`). No I/O: the shell asks for
pages with `Effect::Load` and is told the answer with `Input::Loaded`. Everything in `src/` is
`#![total]`: proved to terminate and never to panic, for every argument. `demo/` is the browser on
the nucleus (`/fb`, `/kbd`, `/mouse`), with built-in `about:` pages and `store:` objects.

## API

```rust
pub enum Input { Key(u8), Mouse(usize, usize, bool), Loaded(Vec<u8>, Option<Vec<u8>>) }
pub enum Effect { Load(Vec<u8>), Redraw, Quit }

impl Browser {
    pub fn new(target: Vec<u8>, bytes: Vec<u8>) -> Browser      // showing `bytes` as `target`, 126 × 44
    pub fn new_at(columns: usize, rows: usize, target: Vec<u8>, bytes: Vec<u8>) -> Browser
                                                    // the same, laid out at columns × rows (clamped)
    pub fn resize(&mut self, columns: usize, rows: usize)  // lay the page out again (see below)
    pub fn columns(&self) -> usize                  // the layout width (3 to 126)
    pub fn rows(&self) -> usize                     // the view's rows (1 to 44)
    pub fn step(&mut self, input: Input) -> Vec<Effect>
    pub fn draw(&self, s: &mut Surface)                         // the whole 1024 × 768 screen
    pub fn status(&self) -> Vec<u8>                             // the status line's text
    pub fn arrive(&mut self, asked: &[u8], shown: Vec<u8>, bytes: Vec<u8>) -> Vec<Effect>
                                                    // the answer for `asked`, shown as `shown`
    pub fn cancel(&mut self)                        // stop waiting for the pending target
    pub fn add_picture(&mut self, pic: Pic)         // wave 14: a picture for an image of the page shown
    pub fn pictures(&self) -> &[Pic]                // the pictures the page shown has
    pub fn bytes(&self) -> &[u8]                    // the page shown's bytes
    pub fn pending(&self) -> Option<&[u8]>
    // readers: target, view (a doc::View), selected (a link number), link(k) (its target),
    // link_count, editing, address, missing, line_target(i) (a link line's target),
    // line_chars(i) (code points), line_bytes(i) (the same in UTF-8), pointer, depth
}
pub fn window_columns(w: usize) -> usize           // (w - 16) / 8: the columns of a window w wide
pub fn window_rows(h: usize) -> usize              // (h - 56) / 16: the rows of a window h high
impl MouseDecoder {
    pub fn new() -> MouseDecoder                                // pointer at (512, 384)
    pub fn feed(&mut self, byte: u8) -> Option<(usize, usize, bool)>
    pub fn position(&self) -> (usize, usize)
    pub fn left(&self) -> bool                                  // left button down in the last packet (≡ self.now.left)
}
```

- `Key(c)`: a byte from `term::Keymap`. While browsing: `j`/`k` scroll a line, `d`/`u` a page
  (the browser's rows, 44 for `new`), `n`/`p` select the next/previous link in document order
  (wave 12: links are spans, doc's `links`, inline links and link lines alike, several to a line;
  with none selected, the first link with a cell on the view's top line or below / the last above
  its bottom) and scroll the link's first line into view, Enter (10) follows the selected link,
  `b` goes back, `g` opens the address line, `q` gives `[Quit]`; other bytes do nothing. While
  editing the address line: printable ASCII is appended (up to 120 bytes), Backspace (8) removes
  the last byte (or, on an empty line, stops editing), Enter loads the address (or, on an empty
  line, stops editing).
- `Mouse(x, y, click)`: the pointer moved to `(x, y)` (kept on the screen); `click` is a fresh
  press of the left button. A click on a cell of a link (doc's `View::link_at`) selects and
  follows that link; the space between two words of a link, the prefix and the cells past the
  text are no link.
- Following a link or loading the address gives `[Load(target), Redraw]` and records `target` as
  pending. `Loaded(target, Some(bytes))` for the pending target shows `bytes` laid out at the
  browser's columns and rows and pushes the page shown before (with its scroll position and selection) on the
  history; `Loaded(target, None)` shows "not found: TARGET" in the status line. An answer for
  any other target is ignored.
- `arrive(asked, shown, bytes)` is `Loaded(asked, Some(bytes))`, except that the page shown gets
  the target `shown`. The network browser uses it to show a page under the address it resolved
  to, or under the last address of a chain of redirects. `cancel()` forgets the pending target,
  so a late answer is ignored; it gives `[Redraw]` if a target was pending.
- Size (wave 9): a browser has a width in columns (3 to 126) and a height in rows (1 to 44); `new`
  is `new_at(126, 44, …)`. `resize(c, r)` clamps `c`, `r` into those ranges and fits the page shown
  to them (`specs.fit`): if its columns are already `c`, only the view's rows change (doc's
  `set_rows`: the top line kept unless the view must move up); otherwise the page's bytes are laid
  out again at `c` columns, the new top line is the first line of the block (paragraph, heading,
  list item, …; doc's `block_of`, `block_start`) that held the old top line, scrolled back if that
  is past the last screenful; the selection (a link number, the links depending on the bytes only)
  is kept. Pages in the history keep the size they had and are fitted the
  same way when `b` brings one back. Pages loaded are laid out at the browser's size.
- The screen (`specs/Screen.antt`): a 24-pixel title bar with the target; doc's view of the page,
  columns × rows cells from (8, 32) (126 × 44 for `new`), the selected link's cells, exactly, in
  the mark colours (doc's `draw_sel`); a
  24-pixel status line ("go: ADDRESS_" while editing, else "not found: TARGET" after a failed
  load, else "link: TARGET" with a link selected, else the keys); the pointer, a 6 × 10 box.
- `MouseDecoder::feed` takes `/mouse` bytes (PS/2 3-byte packets): a byte without bit 3 where a
  packet should start is dropped (resync); a packet with an overflow bit leaves that axis alone;
  the 9-bit signed moves are applied with `dy` upward, clamped to 0 ≤ x ≤ 1023, 0 ≤ y ≤ 767. At
  the end of each packet it gives the new position and whether the left button went down.

The demo draws the whole screen after each batch of inputs (a full-frame redraw, not damage
tracking) and writes to `/fb` only the pixel rows that changed.

Differences from the interface in `docs/STAGE5.md`: the page holds its bytes and its `doc::View`
(whose lines are the layout), not a `doc::Document`; `Loaded` carries an `Option` (no error
detail); `Effect::Quit` is added for `q`; a mouse event's flag is "pressed now", decoded from the
button state; the crate depends on `//doc` and `//gfx` only (`term`, `store` and `chan` are used by
the demo). The page shown is kept apart from the history of earlier pages.

`b.draw_window(&mut s)` (added in wave 7 for `system/desktop`) draws the browser for a window of
`s`'s size: no pointer of its own, the status line along the bottom 24 rows of `s`
(`specs.window_px b h`, `specs.status_at`); the page is drawn at its columns × rows, cut by the
surface and the status line. On 1024 × 768 it is `draw`'s picture without the pointer.

## What is proved

Specs: `specs/State.antt` (the state and the transition function `specs.step`), `specs/Mouse.antt`
(`mouse_step`), `specs/Screen.antt` (`screen_px`, the screen layer by layer). Lemmas about them:
`lemmas/Links.antt`, `lemmas/Steps.antt`.

- `Browser::step`:
  - `value`: `(self.new, result) ≡ specs.step self.old input`: the code is the spec function.
  - `loads`: `Each (specs.Allowed self.old) (specs.loads result)`: every `Load` is of the target
    of a link of the page shown before the step (`IsLinkOf p t`: `t` is `p.links[k]` for some
    `k < length p.links`, and `p.links` is doc's `links` of the page's bytes by the `Page`
    invariant `linked`: the targets of its inline links and link lines, whose cells carry link
    mark `k + 1`), or of the address line while it was being edited. From lemma `step-loads`.
  - `loaded`: the answer for the pending target shows `specs.fresh_in self.old t bytes` (the
    bytes parsed and laid out at the browser's columns and rows; `specs.fresh t bytes` when they
    are 126 × 44) and pushes the page before on the history (lemma `step-loaded`).
  - `back`: `b` with history `h ++ [p]` shows `specs.fit self.old.columns self.old.rows p` and
    leaves `h` (lemma `step-back`); `fit` of a page already of that size is the page itself
    (lemma `fit-same`), so with no resize between, `p` comes back exactly (target, layout, scroll
    position, selection). Lemma `follow-then-back`: after a load answered and then `b`, the page
    and the history are the ones before, given that the page shown had the browser's size (which
    the `shown` clause gives for every reachable state).
  - `size`: a step keeps the browser's columns and rows, and the page shown has those columns.
  - `shown`, `in_range`, `chosen`, `on_screen`: the page's lines are always
    `doc.layout p.columns (doc.parse bytes)`, and the page shown has the browser's columns and
    rows (`sized`), which are within 3..126 × 1..44 (`bounds`); `top ≤ length lines - rows`; the
    page's links are `doc.links (doc.parse bytes)` (`linked`, a clause of `facts`); the selection
    is none or a link of the page (`specs.SelOk`: `k < length links`); the pointer is on the
    screen. These are the struct invariants of `Page` and `Browser` (`laid`, `linked`,
    `in_range`, `chosen`, `sized`, `bounds`, `on_screen`).
- `Browser::add_picture` (wave 14, `specs.add_picture`): `value`: the page shown gets the picture
  after those it has and is `relaid` at the browser's size (so the top line goes to the first line
  of its block or the last screenful; target, bytes, links, selection, history unchanged);
  `shown`, `in_range`, `chosen`.
- `Browser::resize` (`specs.resize`, `specs.fit`, `specs.relaid`; lemmas in `lemmas/Relay.antt`):
  - `value`: `self.new ≡ specs.resize self.old columns rows`.
  - `top` (`specs.TopKept`, lemma `fit-top`): if the columns are unchanged, the lines are the same
    and the top line is the same or the view's last screenful starts there (`max_top`); if they
    changed, either the new top line starts a block (`StartsBlock`) and is in the same block as
    the old top line (`block_of`), or the view is at its last screenful and that block is not
    past the old one.
  - `selection` (`specs.SelKept`, lemma `fit-sel`): the selection is unchanged (wave 12; it is a
    link number, and the links depend on the bytes only).
  - `shown`, `in_range`, `chosen` and the struct invariants as for `step`.
- `Browser::arrive` (additions in `specs/State.antt`: `arrive`, `cancel`): `value` against
  `specs.arrive`. `arrived`: if `asked` is the pending target, the page shown is
  `specs.fresh shown bytes`, the page before is pushed on the history, and nothing is pending
  (lemma `arrive-pending`). Plus the struct invariants. `Browser::cancel`: `value`, and `none`
  (nothing is pending). `Browser::pending`: the field.
- `Browser::new`: `result ≡ specs.start target bytes`. `Browser::new_at`:
  `result ≡ specs.start_at columns rows target bytes` (the clamped size). `window_columns`,
  `window_rows`: `specs.window_columns`, `specs.window_rows`. `columns`, `rows`: the fields.
- `Browser::draw`: `size`, and `pixels`: every pixel of the surface is
  `specs.screen_px self.now px py`, stated with doc's `view_sel_px` (the page with the selected
  link's cells in the mark colours; wave 12, was `view_px` plus a mark layer redrawing the
  selected link line) and gfx's `fill_px`, `text_px`, `blit_px`. (On a 1024 × 768 surface that is
  the screen; on another size, the same picture clipped.) `Browser::status`: `result ≡
  specs.status_text self.now` ("link: " and `links[k]` with link `k` selected).
- `MouseDecoder::feed`: `state` and `event` against `specs.mouse_step`; `on_screen` for the
  events. `new`: `specs.pointer_start`.
- The readers: each its field (`target`, `view`, `selected`, `link`, `link_count`, `editing`,
  `address`, `missing`, `line_target`, `line_chars`, `pointer`, `depth`); `line_bytes` is
  `specs.utf8_encode` of `line_chars`'s value (gfx's `utf8::encode`, wave 11).

Mutation checks (each change built with `tools/rbuild build //browse`, which failed, then
restored): see the session report; they cover `loads` (an Enter in the address line that loads
the address with a byte added, in both spec and code: lemmas `edit-loads`/`step-loads` fail),
`follow-then-back` (the page pushed on the history with its selection dropped, in both spec and
code), `value` (the address line allowed one byte too many), the mouse decoder (a left move off by
one) and `draw` (the pointer's inner box a row taller; the page blitted a row low).

Wave 9 (relayout) mutation checks, each built and failing, then restored:
- the top line after a relayout one block further on, in both `specs.relaid` and the code: lemma
  `relaid-top` (`fit-top`) fails;
- the selection kept at its old index after a relayout (only checked to be a link line), in both
  spec and code: lemma `relaid-sel` (`fit-sel`) fails;
- the page surface one column wider than the browser's columns in `draw_page`: the `draw` proof
  (`proofs/Draw.antt`) fails;
- the column clamp raised to 127 in both `specs.clamp_columns` and the code: the `bounds`
  invariant fails in `new_at` and `resize_apply`.

Wave 11 (UTF-8): the selected line is drawn with `chars_px`/`draw_chars` (its prefix and text are
code points now); `line_bytes` is restated as `utf8_encode` of the line (was the bytes themselves),
and `line_chars` added. Mutation checks: the mark row drawn 8 pixels right (`draw_mark` fails);
`line_chars` copying the text where the prefix goes (its value fails).

Wave 12 (links are spans). The state changes: `Page` gains `links` (doc's `links` of its bytes);
`selected` is a link number. Restated, with the reason (a link is a span of cells, several to a
line, and a link line is one such span): `SelOk` (`k < length links`, was "a link line");
`next_link`/`prev_link` (the next/previous link number, or the first/last link with a cell from
the view's top / above its bottom: `scan_next`/`scan_prev` over `first_link`/`last_link` of the
lines' cells); `select` (only a link the page has; the view shows the link's first line,
`reveal_link`); `follow`, `on_hit`, `click` (the link under the pointer by doc's `link_at`, the
target `links[k]`); `IsLinkOf` (over `links`, see `loads`); `relaid` keeps the selection;
`SelKept` (strengthened to "unchanged", was "in the same block or dropped"); `Screen`'s
`page_px` (with `view_sel_px`) and `selected_text`; the mark layer `mark_px`/`mark_at`/`mark_row`
is gone (`screen_px` and `window_px` lost that layer; its picture is in `page_px`). Lemmas gone
with what they were about: `hit-anchor`, `anchor-in`, `scan_*-anchor`, `relaid-sel`,
`sel_at-ok`. Mutation checks, each built (`tools/rbuild build //browse:browse`), failing, then
restored: a click accepting `k = length links` (`browser-impl-Browser-click`); `p` giving `k`
instead of `k - 1` (`prev_link`); `first_in` stopping at the first cell with no link
(`first_in`); a relayout dropping the selection (`relaid`); the page drawn with no selection
(`draw_page`'s pixel proof); Enter loading link `k + 1` (`follow`).

### Form controls in the page (wave 19, forms2)

A control is a doc `Field` block of the page's bytes (html shows the controls of a page's forms
that way; doc lays one out as one link whose target is empty, its text `field_shown`). So `n`/`p`
visit links and controls alike, in page order, and a click selects either. `Effect::Submit(j)`
(new) asks the shell to submit the form of the page's control `j` (doc's `fields` of the bytes,
in order).
- Enter on a selected control, or a click on it (`specs.activate`): a text field (key letter
  `t`) or password (`p`) starts being typed into: its key letter becomes `T`/`P` (doc draws its
  value with a caret `_` after it; a password's value as `*`s); a submit button (`s`) gives
  `[Submit(j)]`; any other control does nothing.
- While typing into control `j` (`specs.typing_in`: the selected link is a control whose key says
  so) every key goes to it (`specs.type_key`): printable ASCII is appended to its value (up to
  120 bytes), Backspace erases the last byte, Esc (27) stops typing, Enter stops typing and gives
  `[Submit(j), Redraw]` (implicit submission, no button pressed). The value is changed in the
  page's bytes (`specs.with_field`: doc's `set_field`, printed again) and the page is laid out
  again as `relaid` lays it out (top line in its block; selection kept if still a link).
- Values live in the page's bytes: they stay through scrolling, resizing and the history.
- The status line: "typing: Enter submit  Esc stop  Backspace erase" while typing, "control:
  Enter type or press" with another control selected (`Screen`'s `selected_text`).
- Readers: `field(j)` (key and value, `specs.field_of`), `typing()` (`specs.typing_in`).

Proved (new clauses and lemmas, `lemmas/Steps.antt`):
- `loads` (statement unchanged): controls ask for no load (`activate-loads`, `type-loads`,
  `follow_at-loads`, `keys-loads`); `loads` reads `Submit` as no load.
- **`values`** of `resize` (`specs.ValuesKept old.page new.page`: the same bytes, so doc's
  `fields` of them, the controls' keys and values, are the same; lemma `fit-values`), and
  **`scrolled`** of `step`: `j`, `k`, `d`, `u` while browsing and typing into no control keep
  them (`scroll-values`).
- `size` (statement unchanged): now from lemma `step-size` (the tactic no longer finds it alone).
- The caret: it is drawn by doc's layout of the page's bytes (`field_shown` of a `T`/`P` key), so
  it is in the page's cells by construction; there is no caret position to keep in bounds (it is
  always after the value; editing is at the end only).
- Code against spec (`value` of `step`, through `keys`, `follow_at`, `activate`, `type_key`,
  `set_value`, `with_field`, `field_of`: hand proof `browser-impl-Page-field_of-returns`).

Wave 21 (forms3 step 1): checkboxes and radio buttons. Space (`Command::Press`, `specs.press`)
on a selected control, or Enter/click on one that is not a text field, password or submit button
(`activate`'s last branch), is `specs.toggle`: a checkbox's key letter flips `c` ↔ `C` (in the
page's bytes, `set_value`, `[Redraw]`); a radio button (`r`/`R`) or select (`o`) gives
`[Choose(j)]` (new `Effect`): only the shell knows which radio buttons are one group (form and
name) and a select's options. The shell answers with `Browser::put_fields(fs)` (new; `self.new ≡
specs.put_value self.old fs`: doc's `put_fields` on the bytes, printed, laid out again as
`with_field` does). Space on a link or nothing does nothing. Proved: `loads` (a `Choose` asks
for no load; `toggle-loads`, `press-loads`), `size` (`toggle-size`, `press-size`), `value` of
`step`/`put_fields`. Tested: `tests.rt` `checks_and_radios`; `tests/forms.py` (and session.py's
model: `toggle`, Space).

Wave 21 (forms3 step 3): a textarea is a text field (`t`) whose value is its text (html), with
its line feeds shown as spaces (`ctl_value`); it is typed into like any text field, on one line,
at the end of its value: Enter submits, so a line feed cannot be typed, and the value submitted
is the one shown, line feeds of the initial text included as spaces.

Wave 21 (forms3 step 4): Enter or Space on a reset button (`x`) also gives `[Choose(j)]`; the
shell puts back the form's initial blocks (nav's `choose`). A `button type=button` (`v`) does
nothing; neither submits. Lemmas `toggle-loads`, `toggle-size` cover the new letter.

Wave 21 (forms3 step 5): a click on a control while another is typed into stops the typing
first (`on_hit` through `before_hit`, `stop_typing`: the typed control's letter back to `t`/`p`,
as Esc), then selects and activates the control clicked; so only that control can show a caret.
The click's link is checked again after the page is laid out again (`hit`). A click on a link
while typing leaves the typing as it is (the link loads). `click`'s contract is unchanged
(`(self.new, result) ≡ specs.click self.old`); `on_hit-loads`, `on_hit-size` cover it (helpers
`hit-loads`, `hit-size`, `stop-size`). Proved: the code is the spec. Tested, not proved: "at
most one caret" itself (that `with_field` keeps the other controls' keys is not stated):
`tests.rt` `click_moves_the_caret`; `demo/session.py` follows the same rule.

**Restated (wave 19):** `step`'s **`back`** gained the hypothesis `specs.typing_in self.old.page
≡ None` (while typing into a control, `b` is typed); lemma `step-back` likewise. In the old case
(no control being typed into, which is every page without controls and every page freshly
loaded) it is the old statement; `follow-then-back` is unchanged (a fresh page types into
nothing). `follow` and `on_hit` now go through `follow_at` (a control is activated, a link
followed as before).

Mutation checks (each built, failing, restored): `scroll-values` claimed for Enter too (fails:
Enter changes the bytes); `relaid` keeping `drop 1` of the bytes (`fit-bytes` fails).

Tested: `src/tests.rt` `fields_typed_in_place` (n/p order, typing, n and b typed, Backspace, a
resize while typing, Enter's `Submit`, the password, Esc, the button, a link still loading);
`tests/forms.py` on the network (below).

### Controls in the line of text (wave 31, inline)

No code changed here. doc now lays a control joined to the text around it (`\{+}`, doc README
"Controls in the line of text") in that text's line, so a page from html shows `Name: [ann]` on one
line. Focus order (n/p: link numbers), typing, toggling, cycling, reset and submit work on the
Field blocks and link numbers, which are unchanged; a line can now hold a control's cells among
text, and `link_at`, the selection's colours and `reveal_link` already work cell by cell. A
"block" of `block_of`/`block_start` (the relayout that keeps a page's place, `Relay.antt`, and the
figure rows of `Screen.antt`) is now a run of joined blocks: doc's `layout-gaps` and
`layout-pics-gaps` say `length (runs d)` gaps, the same for a page and its relayout (typing changes
a Field's value, never which blocks are joined), so `block-fits`, `relaid-top`, `fit-top` and the other theorems keep
their statements and proofs. Tested: tests/forms.py's `/sentence.html` (dumps forms-i before and
forms-j after typing into a field in a sentence, cycling a select and checking a label's checkbox)
and tests/web.py's `/controls.html` (dump web-ctl), each pixel-checked against session.py's model
(doc's check.py with runs). The dumps forms-d, -e, -f (Name: and Password: beside their fields),
forms-g, -h (each row of /checks.html on one line) and web-t (the styled page's Name: field and
Go button beside their label) changed with it.

### Colours, alignment and indent (wave 25, styled2)

The page's lines come from `doc::layout`, which since wave 25 reads colour, underline,
line-through, alignment and indent commands (`doc/README.md`); browse draws them through
`doc::View` with no change of its own beyond the link number in a cell, now `cell_mark / 8 mod
2^51` (`link_of_cell`, `has_link`; the paint bits sit above it). Every browse theorem keeps its
statement. The rigs `tests/web.py`, `tests/forms.py`, `tests/desktop.py` check that pages without commands draw exactly as before.

### Restyling (wave 27, styled3)

`Browser::restyle(bytes, fs)`: the page shown gets new bytes (the same page converted again once
its linked sheets arrived), its controls then `fs` in order (doc's `put_fields`, printed), and is
laid out again as `with_fields` lays a page out (`specs.restyle`, `restyle_bytes`). Proved:
`value` (equal to the spec), `shown`, `in_range`, `chosen` (as for `add_picture`). Target,
pictures, history, size stay; the top line stays in its block (by `relaid`).

### Pictures (wave 14)

`pub struct Pic` (model `specs.Pic`: `target`, `image`, a `gfx::Surface` already composited on
the page's colour; invariant: each side at most 16384). `Pic::new(target, image)` gives `None`
exactly when a side is over 16384. A page (`specs.Page`) has a new field `pics`, the pictures for
its images, earliest first; `fresh_at` gives none, `relaid` keeps them, `add_picture` adds one.
A page's lines are `specs.page_lines c pics bytes` = doc's `layout_pics c (sizes c pics) (parse
bytes)`: an image block whose target has a picture (the first for it) is `pic_rows c q` rows of
style `Figure`, `pic_rows = ceil(pic_h / 16)`; `pic_w c q = min width (8c)`, `pic_h` the height,
scaled by `8c / width` when the image is wider than the page. With no pictures `page_lines` is
`layout c (parse bytes)` (doc's lemma `layout-pics-nil`), so a fresh page is as before.

What is proved:
- Drawing (`draw`, `draw_window`: their `pixels` clauses, statements unchanged): `page_px`
  now draws `fig_px` over the view: each point of a picture's row shows the image's point
  `(x · width / pic_w, yy · height / pic_h)` (nearest neighbour), `yy` the picture's pixel row
  (`16 · k + r` on the k-th line of the block, pixel row r of it). The code is proved equal to it
  (`Browser::draw_pics`, `draw_pic_row`, loop proofs in `proofs/Pics.antt`).
- Bounds: `nearest-lt` (the scaled point read is a point of the image: `x < n → n ≤ m → x · m / n
  < m`; `pixel` is only asked for points inside), `pic-w-le` (a picture is never wider than its
  image nor than the page's 8 · c pixels), `pic-h-le` (never taller than its image), `fig-px-width`
  (right of the page's width a picture changes no point), `page-outside` (outside the page's
  rectangle `page_px` changes no point: nothing of a page, pictures included, is drawn outside
  the window's content rectangle).
- `TopKept`, `SelKept` (resize): statements unchanged; `fit-top`'s premise is now
  `p.view.lines ≡ page_lines p.columns p.pics p.bytes` and `block-fits` uses doc's
  `layout-pics-gaps` (one Gap line per block with any pictures).
- Mutation checks (each built, failing, restored): a picture block without its Gap line (spec and
  code: `layout-pics-gaps` fails); nearest neighbour reading `(x + 1) · width / pic_w` (spec and
  code: `draw_pic_row`'s proof fails, the point may be outside the image); pictures allowed 8
  pixels wider than the page (spec and code: `pic-w-le`, hence `fig-px-width`, fail).

Restated in wave 14 (one statement, the same for a page without pictures): the `shown` clause of
`step`, `resize`, `arrive`, `add_picture` and `facts` (and the `Page` invariant `laid`) says
`page_lines self.new.columns self.new.page.pics self.new.page.bytes` instead of `doc.layout
self.new.columns (doc.parse self.new.page.bytes)`, because a page with pictures is laid out with
them. For a page with no pictures (every page `step` or `arrive` loads, `fresh_in`) the two are
equal (`layout-pics-nil`); nav's clauses about loaded pages, which go through `fresh_in`, are
unchanged.

Only tested (`tests.rs`, `pictures`): the alt labels without pictures; a 20 × 40 picture taking
3 rows; a 2000 × 100 picture scaled to 1008 × 50 (4 rows), its left and right halves where they
should be; a picture for no image changing nothing; pixels of the screen around the pictures;
resizing to 20 columns (the wide picture one row).

Restated in wave 9 (strengthened, or the same at 126 × 44): `loaded` and `arrived` now say
`fresh_in self.old` (equal to the old `fresh` when the browser is 126 × 44, as `new` makes it);
`back` says `fit self.old.columns self.old.rows p` (equal to `p` when `p` has the browser's size,
lemma `fit-same`); `shown` says `layout p.columns` and adds `sized`, `bounds` (was `layout 126`,
44 rows); `follow-then-back` has the premise that the page shown has the browser's size (true
of every reachable state); the `Page` invariant `tall` (rows ≡ 44) is gone, replaced by
`Browser`'s `sized` and `bounds`; `d`/`u` scroll by the browser's rows; `Screen`'s `page_px` and
`mark_px` use the browser's columns and rows. A new clause `size` on `step` and `arrive`.

## web: the browser on the network

Wave 14: after a page is shown from a response, `web` fetches its images (nav's `images_begin`,
`image_next`, `image_step`; one at a time, each on a new stack, a page load first) and logs
`web: image fetch|got|failed URL`, then `web: images done N` (N pictures). Leaving the page (a new
load, back) stops them; Esc stops a page load only. Only tested (`tests/web.py`).

`web/` is a second program, the one meant for use. It is `demo/`'s browser plus `http:` pages,
fetched with `fetch` over `stack`, and its targets are resolved by `nav` (`system/nav/README.md`).
To use it by hand:

```
make build/web.elf build/nucleus.elf
make run INIT=build/web.elf SCREEN=gtk          # a window; or SCREEN=vnc=:1
```

QEMU's user network gives the guest 10.0.2.15, and the DNS server is 10.0.2.3. In the window, `g`
opens the address line. Type, for example, `http://example.com/` and press Enter. `n`/`p` and
Enter follow links, and so does a click. `b` goes back, Esc stops a load, and `q` quits. The
start page is `about:home`, and `about:help` lists the keys. A store on `/disk` (the `put` records
of `system/store`'s log, read at start-up, up to 16 MiB) gives `store:` pages. Without one, the
store is empty. To drive the window from a script, `make run` also takes `QARGS`, for example
`QARGS="-qmp unix:build/run.qmp,server=on,wait=off"`, for `tests/qmp.py`.

- **One event loop.** Threads read `/kbd`, `/mouse` and `/net`, and a ticker sends a tick every
  200 ms. Each sends its events to one channel, so the screen stays live while a page loads,
  **except while a TLS handshake verifies signatures**: `Secure::step` runs the RSA and ECDSA
  checks on the loop's thread, and keys pressed meanwhile are queued and applied when it returns
  (measured below: the screen does not answer for up to about 3 s per handshake under TCG).
  While a load is under way, the status line reads `loading URL   (Esc stops)` (on 0x5e81ac).
  Keys still scroll and select, and a new load replaces the one under way. Esc (the raw scancode
  0x01, since `term::Keymap` has no Esc) gives the load up and closes its connection.
- **Targets.** A link or address is resolved against the page's address (`nav::resolve`). An
  `http:` or `https:` address is fetched (`fetch::Secure`: TLS 1.3 with
  TLS_CHACHA20_POLY1305_SHA256 and X25519 only; certificates with RSA keys, PKCS#1 v1.5 or PSS,
  and P-256 keys, all with SHA-256 only; redirects may cross between `http:` and `https:`). The page is shown under the fetch's last address, so after a
  redirect the title bar shows where the page came from. A 404 or other non-2xx status shows
  the body under a `# HTTP 404` heading. Doc pages (`text/x-doc`, or a path ending `.doc`) are
  shown as documents, other text preformatted, and anything else as a notice. HTML is shown as
  text for now: `nav::render` is the seam for `system/html`'s renderer.
- **The secure mark.** A box at the right of the title bar says `secure` (on 0x2e7d32) for a
  page that came over TLS, so its server was authenticated for its host under the anchors and
  the time (nav's `shown` and `https` clauses), and `not secure` (on 0xbf616a) for any other
  `http:`/`https:` page, error pages included. Built-in pages have no box. The mark comes from
  the fetch's transport, not from the address text, and going back restores the mark of the
  page shown. The frame line in the serial log ends ` mark secure|not-secure|local`.
- **Trust anchors, time and randomness.** The anchors are the 99 roots of `system/roots`
  (Debian's CA bundle, those `trust` can use) plus every store object that starts with the line
  `rattle-os trust anchor` (then a newline, then one DER certificate) and parses; the log says
  `web: N trust anchors (M built in)`. The time is CLOCK_REALTIME read before each input, as
  YYYYMMDDHHMMSS UTC. Each TLS connection takes two 32-byte values from `/random` (the program
  stops if `/random` cannot be opened).
- **Errors are pages.** No such host, connection refused, no answer within 60 s, a page over
  1 MiB, a bad address, too many redirects, a TLS failure (by alert: "Certificate not
  accepted", "Certificate expired", "Wrong host", "TLS handshake failure", "TLS connection
  failed") and an unknown scheme each give a page. It names the address, says what went wrong, and links to "Try again" and
  `about:home`.
- **Known limits, shown and not hidden.** `stack` gives eight TCP connections per `Stack`
  lifetime (not per moment). The program makes a new `Stack` for each fetch, so the limit never
  bites in use. If it did, the error page would say "No free connection". DNS answers are not
  authenticated, and plain HTTP is not either. Anyone on the path can change an `http:` page.
  `about:proofs` says what is proved.
- **The `/net` contract** (`web/specs/Lib.antt`, as in `fetch`'s demo): on a plain step (the
  fetch's address `http:` before and after), every frame written to `/net` is one the stack
  produced, in order, when it was stepped exactly as the fetch's machine decided (nav's `stack`
  clause, `StackRan`). Every output of the stack goes to the fetch, in order, through a queue.
  **Frames written during a TLS connection are not described** (as in `fetch`'s https demo):
  `fetch::Secure` gives no description of its machine's step when TLS is involved.

What is proved about `web/` itself: that contract, and safety. The program builds under
`tools/rbuild build //browse/...` with no `unsafe`, no axioms and no `#[unconfined]`. Its threads,
the channel, `/fb` and `/disk` carry no functional contract.

### Scripts (wave 29)

When a page has been shown, `web` calls nav's `scripts_begin` (before `images_begin`): an HTML
page with inline scripts is shown from its tree after them (nav's README, "Scripts"; logged
`web: scripted URL (first line)`). Each tick calls `script_tick` with the milliseconds since the
program started (`Instant`), which runs the page's timers that are due. After each input and
tick the scripts' log lines are written to the serial log as `web: console: LINE` (`console.log`,
`alert: …`, and `error: …` for a script, listener or timer that threw). The last `alert` is
also shown on the status line (`alert: TEXT`, the loading line's colours) until the next input.
Going back to a scripted page runs its scripts again from its kept source (nav). Scripts make
no requests.

### Forms (wave 17)

Wave 19: the controls are also in the page (above): Enter in a text field or on a submit button
gives `Effect::Submit`, which `nav::Session::input` turns into the form's submission with the
values shown (`web: submit ...` is logged the same way, `web: form refused` if refused); Esc with
nothing loading stops typing (the keyboard reader sends Esc as `Stop`); `f` while typing is typed.
The panel stays as it was.

`f` (outside the address line) opens nav's forms panel over the lower half of the page when the
page has a form (`web: no form on this page` otherwise); while it is open it takes every key: `n`/`p`
select, Enter types into a text field or submits by a button, Enter again submits, Backspace,
`f` closes. A submission logs `web: submit METHOD URL [body BODY]`, gives up any load, and
starts `Session::submit`'s load; a refused one shows why in the panel (`web: form refused`). The
frame line gains ` form K.I [TEXT]` (and ` typing`) while the panel is open. `Browser::expect`
(new; clause: only `pending` changes) is the browser's side. Tested by `tests/forms.py`; the
routing in `main.rt` carries no clause of its own (as the rest of the loop).

### What it remembers (wave 36, persist)

`web` keeps a profile (system/profile's file; nav's `Persist`, system/nav/README.md) as the file
`browser.profile` in the root directory of the store on `/disk`:

- **At start** the store's log is read (`Store::recover_end`, which also says where the log
  ends) and the root directory's `browser.profile` decoded: its history, bookmarks and the
  cookies not yet expired (by the RTC) go into the session. The log says
  `web: profile: V visits, B bookmarks, C cookies`. No file: `web: no profile on the disk;
  starting empty`. A file that does not decode: `web: the profile on the disk does not decode;
  starting empty (the file is kept)`; it stays on the disk until the next save replaces it.
  Nothing on the disk is written at start.
- **Saves** happen when `Persist::save_bytes` says the file changed: at most every 5 s (on a
  tick) and at quit (`q`, before `web: bye`). A save is `profile::save_plan(log end, file,
  directory)`: the file's `put` record, the root directory with `browser.profile` bound to the
  file's hash, the `root` record, each written and synced in that order with `pwrite64` and
  `fsync` on `/disk`; logged `web: profile saved N bytes, V visits, B bookmarks (WHY)`. Saves
  are made only if the whole log was read (it is under the 16 MiB read limit) and the root is a
  directory (or there is none); after a failed write no more saves are made this run.
- **History.** Each page shown from a response is recorded (address, HTML title or first line,
  RTC time). `about:history` lists the visits as links, newest first.
- **Bookmarks.** `m` (outside the address line and the controls) bookmarks the page shown, or
  removes its bookmark (`web: bookmark added|removed URL`). `about:bookmarks` lists them as links.
- **Completion.** While the address line is edited and not empty, the newest url of the history
  that starts with what is typed (and is longer) is shown at the right of the status line as
  `Tab: URL` (on 0x5e81ac, at most 60 characters); Tab (the raw scancode 0x0f) puts it in the
  address line (`Browser::set_address`, new: clause `value`, only the address changes, and only
  while editing; cut at `max_address`). Enter then loads it.
- **Cookies.** Session cookies (no expiry) are not saved; persistent ones are.

What is proved: nav's theorems about which bytes are written and how the pages are built
(system/nav/README.md, "What the browser remembers"); profile's about the disk operations of
`save_plan`. That `main.rt` calls them as described, when it saves, and the log end it passes
are only tested (tests/persist.py).

## gweb: the graphical browser (wave 52)

`gweb/` is a third program: `web/`'s session (`nav::Session`, the same cell browser driven
invisibly, the same fetches, jar, profile, scripts and padlock state) with the page drawn in pixels
by `system/render`. The cell browser and its tests are unchanged; `gweb` is a second front end.

```
make build/gweb.elf build/nucleus.elf
make run INIT=build/gweb.elf SCREEN=gtk     # fonts: the DejaVu faces in the disk store's root directory
```

The screen (1024 × 768): an **address bar** (rows 0–31: back and forward buttons, the mark, the
address field), the **viewport** (rows 32–743, 1024 × 712: the page laid out at 1024 px with
`vh` = 712, painted scrolled), and a **status line** (rows 744–767). Pages that are not HTML (doc
pages, text, built-in `about:` pages, error pages) are shown in the cell browser's view
(`doc::View::draw_sel`) at (8, 0) of the viewport.

Keys: `j`/`k` scroll 40 px, Space/`d` and `u` a page (672 px; Space on a focused control presses
it), Tab/`n`/`p` move the focus over links and controls in the cell browser's order (the view
scrolls to the focused one; Tab in the address line takes the completion), Enter follows or
activates, `b` back, `f` forward, `g` the address line (history completion as in `web/`), `m`
bookmark, Esc stops a load or typing, `q` quits. While a control is typed into or the address
line is edited every key goes to the browser. The mouse: a click on a link's words or image
follows it, on a control activates it (a text field starts typing, a checkbox toggles, a radio
or select is chosen, a submit button submits), on the back/forward buttons goes back/forward, on
the address field opens the address line; a click elsewhere on a page whose scripts run is a
`click` event on the tree node under the pointer (`render::node_at`). The status line shows, in
order of precedence: the address line being typed (and its completion), `loading URL`, a script's
`alert`, the typing help, the link under the pointer, the focused link or control, `not found`,
the help line. The pointer is a 6 × 10 box drawn last.

How a rendered control maps to the browser's field: nav numbers the controls inside forms in
document order (`Dom::control_node(k)`); the cell document's field keys carry that number
(`dom::key_number`), and doc's `field_link` gives the browser's link number of the field. So a
click goes node under the pointer → enclosing `input`/`select`/`textarea`/`button` element → its
control number → field → link k, and then exactly the cell browser's steps run
(`Browser::choose_link(k)`, then Enter: `Session::input`), so nav's proved form and submission
theorems apply unchanged. That this mapping picks the field of the clicked element is tested
(`tests/gweb.py`), not proved. The controls' values the browser holds are written into the tree
render reads (`value`, `checked`, `selected`, a textarea's text: `nav::gpage::put_values`).

Laying out: the page is laid out again only when its inputs change (`Session::gpage_fresh`: the
address and depth, the HTML or scripts' tree, the sheets that arrived, the pictures kept, the
controls' values, the viewport size), at most once per batch of inputs; scrolling only paints.
Going back shows the page from the cell browser's history, which has no HTML: gweb keeps the
sources (HTML and sheet texts, `nav::gpage::Gsource`) of the last 8 pages laid out and lays out
from those (`Session::gpage_from`). Scroll positions of the last 32 pages are remembered.

### API (`src/chrome.rt`, `specs/Chrome.antt`, `lemmas/Chrome.antt`, `proofs/Chrome.antt`)

- `pub struct Chrome { secure, web, back, fwd, addr: Vec<u8>, status: Vec<u8>, busy }` and
  `BAR_H = 32`, `STATUS_H = 24`.
- `draw_chrome(&mut Surface, &Chrome)`: pixels ≡ `specs.chrome_px` (the status line over the bar:
  bar fill, two buttons, the mark, the address field and its text; the status fill and text).
- `compose(&mut Surface, page: &Surface, &Chrome)` (requires a frame at least 56 rows high): the
  page blitted at (0, 32), then the chrome.
- `Browser::choose_link(k)`: `select(Some k)` (the spec step of choosing link k).

### What is proved (gweb)

The padlock statement of `web/` is: *a box says `secure` for a page that came over TLS, so its
server was authenticated for its host under the anchors and the time (nav's `shown` and `https`
clauses), and `not secure` for any other `http:`/`https:` page.* For gweb's chrome it reads:
*the padlock (the pixels `specs.in_lock`: the shackle 12 × 9 at (66, 7) without its 6 × 6 hole,
the body 16 × 11 at (64, 15) without its 2 × 4 keyhole, colour `specs.lock` = 0xfdd835) appears
in the frame outside the viewport only when the session's `secure` is true (the same nav state
as `web/`'s mark), and always then; and no page content can paint over the chrome.* Clauses of
`compose` (frame `s`, page `page`, chrome `c`):

- `chrome`: every pixel of a row outside the viewport (`specs.in_view h py ≡ false`: py < 32 or
  py ≥ h − 24) is `specs.chrome_px c w h px py 0`, which does not depend on the page or on what
  the frame held: the page cannot paint over the chrome (lemmas `chrome-clear`, `bar-clear`,
  `status-clear`: the chrome leaves viewport rows as they were; `blit`'s own clauses keep the
  page inside its rectangle).
- `page`: a viewport pixel inside the page's rectangle at (0, 32) is the page's pixel
  (px, py − 32).
- `padlock`: `c.secure ≡ false` → no pixel outside the viewport has the colour `specs.lock` (lemma
  `chrome-no-lock`: every colour the bar and status line draw differs from it).
- `locked`: `c.secure ≡ true` → every `in_lock` pixel is `specs.lock` (lemma `chrome-lock`).

`Chrome.secure` is `Session::secure` in `gweb` (`chrome_of`) and in the desktop's graphical
window: that this field is the session's is by reading the code, not proved.

### Only tested (gweb)

`tests/gweb.py` boots `gweb.elf` (fonts and test anchors in the disk store) with the http and
TLS test servers serving `system/render/corpus` and pages of its own, and compares each screen
dump pixel for pixel (tolerance zero) with `render_demo PAGE OUT 1024 --vh 712 --scroll Y` composed
with a Python model of the chrome (from `specs/Chrome.antt`), the focus ring and caret, and the
pointer: a styled page over http; a long page scrolled by `j` and Space/`k`; Tab focus, Tab/Enter
following, the back button and `f` (with the scroll position restored), the pointer over a link
(status), a click on a link, the address field opened by a click and typed into; the same styled
page over https with the padlock; a form: a click on a checkbox, a click on a text field and typing,
Enter submitting (the server gets `n=Ada&news=on&plan=Basic`); a scripted page: a click on a box
with a listener and on a button whose listener prevents the submit, each change laid out again.
Then it boots `desktop.elf`, opens a graphical window with F5, loads a page and follows a link
by a click: the window's contents equal render_demo at 1016 px plus the chrome, except the desk's
pointer and resize grip. The page height logged equals render_demo's.

### Input events for page scripts (wave 57, gweb)

gweb reads raw scancodes (`Message::Scan`): each goes to `nav::events::Keys`, and a key event to
`Session::script_key` first; a canceled keydown is not given to the browser (Esc, Tab and the
key bytes otherwise as before). Pointer messages carry the left button: movement over a laid-out
page whose scripts run is `script_move`, a press in the viewport `script_down`, a release
`script_up` and, on the same node, the click (`page_click`, then `script_clicked`). Each frame
the view (`script_view`) and, once per layout, the geometry (`script_geometry`) go to the page;
after `script_net`, `script_history` (pushState, fragments) and `script_take_scroll`. Forward
(`f`, the button) first tries `script_forward`. `ScriptAsk::Submit(j)` submits control j's form.
`Browser::retarget(t)` (addition, clause `value`: only the page's target changes; mutation: also
clearing the selection fails `browser-impl-Browser-retarget`). browse/web takes
`ScriptAsk::Submit` and `script_history` too.

Only tested: tests/gweb.py (dumps `keys`, `mouse1`, `mouse2`, `spa3`, `spa2`, `spa3b`, `rect`,
pixel-equal to render_demo's frame of the expected page).

### Base URL, refresh, icon, SVG and misnested markup (wave 62, gweb)

Only tested, by tests/gweb.py step 5d (pixel for pixel against render_demo): a page of
misnested markup drawn as the tree the HTML standard builds (written out well nested), a
windows-1252 page (`meta charset`) and a UTF-16 page (byte order mark) drawn as their UTF-8
versions, a link followed from a page with `<base href=/c/>`, a `meta http-equiv=refresh` followed
after its second (logged `gweb: refresh URL`; the tick calls `Session::refresh_due`), the page's
icon drawn 16 × 16 at the right end of the address field (`draw_icon`, after `browse::compose`,
whose clauses are unchanged), an SVG image and an inline SVG drawn as the same pictures in PNG.
Clicks and the pointer's node use render's `node_at_s` (`node_under`, `gclick`), painting
render's `paint_page_f`.

### Interact (wave 67, gweb)

**API added.** `MouseDecoder::wheel(b) -> Option<(bool, usize)>` (≡ `specs.wheel_step`: the
nucleus's wheel byte, `0xC0 | dz bits 0–2 | sign in bit 4`, read where a packet would start;
`(down, steps)`), `MouseDecoder::middle()` (≡ bit 2 of the last packet's first byte). The chrome
(`src/chrome.rt`) gains a tab strip and scroll bars: `Chrome { …, tabbed, tab_a, tab_cur, tab_b,
vbar, vthumb, vlen, hbar, hthumb, hlen }`, `TAB_H = 24`, `SB_W = 12`, `view_top`, `view_bottom`,
`view_right` (≡ the specs). The selection and find (`src/select.rt`, `specs/Select.antt`,
`lemmas/Select.antt`): `Word { off, len, sep }`, `visible(t, ws)` (≡ `specs.vis`), `copy_range(t,
ws, a, b)` (≡ `specs.copied`), `lowered`, `find_all(q, v)` (≡ `specs.finds`).

**The chrome's geometry, restated.** The tab strip is drawn under the address bar (rows 32–55,
only with more than one tab), the vertical scroll bar at the right edge of the viewport (12
columns, only when the page is taller than the viewport), the horizontal one above the status line
(12 rows, only when the page is wider). Old and new wording of `compose`'s clauses:

- `in_view` — old: `in_view h py = 32 ≤ py && py < h − 24` (rows between the address bar and the
  status line). New: `in_view c w h px py = view_top c ≤ py && py < view_bottom c h && px <
  view_right c w`, with `view_top c = 32` (56 with the tab strip), `view_bottom c h = h − 24` (h −
  36 with the horizontal bar), `view_right c w = w` (w − 12 with the vertical bar).
- `chrome` — old: *every pixel of a row outside the viewport (`in_view h py ≡ false`) is
  `chrome_px c w h px py 0`*. New: *every pixel outside the viewport rectangle (`in_view c w h px
  py ≡ false`: the address bar, the tab strip, the scroll bars, the status line) is `chrome_px c
  w h px py 0`*, which does not depend on the page or on what the frame held. `chrome_px` is now
  the status line over the horizontal bar over the vertical bar over the tab strip over the
  address bar.
- `page` — old: *a viewport pixel inside the page's rectangle at (0, 32) is the page's (px, py −
  32)*. New: *a viewport pixel inside the page's rectangle at (0, view_top c) is the page's (px,
  py − view_top c)*.
- `padlock` — old and new wording the same: *`c.secure ≡ false` → no pixel outside the viewport
  has the colour `specs.lock`*; "outside the viewport" now includes the tab strip and the scroll
  bars (lemma `chrome-no-lock`, restated over the new `in_view`, with `tabs-cover`, `vbar-cover`,
  `hbar-cover`, `status-cover`: none of their colours is the padlock's).
- `locked` — unchanged: *`c.secure ≡ true` → every `in_lock` pixel is `specs.lock`* (lemma
  `chrome-lock`; the padlock stays in the address bar, which nothing is drawn over: `tabs-above`,
  `vbar-above`, `hbar-above`).

New lemmas (lemmas/Chrome.antt): `tabs-clear`, `vbar-clear`, `hbar-clear` (each leaves viewport
pixels as they were), `top-ge`, `bottom-le`, `tabs-keep`, `vbar-keep`, `hbar-keep`,
`after-bar-keep`.

**Selection and find, proved.** The visible text is the page's word frags in layout order (the
order of the layout's text, which is boxes' `visible_full`: render's `covered`), each word's bytes
after its separator (a space for a soft wrap opportunity on the same line, a line break for a word
on a lower line, nothing otherwise): `specs.vis t ws`; without the separators it is `words_text`
(by construction of `vstep`; not stated as a lemma). The selection is a range [a, b) of offsets
into it. Theorem (`copy_range`'s contract, `specs.copied`): *the bytes Ctrl+C copies are exactly
bytes a .. b of the visible text* (`drop a (take b (vis t ws))`), and nothing if the range is not
in it. Find: `occurs q v i` — the length(q) bytes of v at i equal q with ASCII letters A–Z
compared as a–z (every other byte as itself; no Unicode case folding). Theorem (`find_all`'s
contract with lemma `finds-hits`): *the offsets found are exactly `hits q v 0 v`, every i (in
increasing order, each once) at which q occurs in v; none for an empty query*: every highlighted
match is an occurrence and none is missed. gweb highlights each found range with the same
word-to-frag mapping as the selection (only tested).

**Only tested** (tests/gweb.py `interact`, `--interact-only` for just these steps; every dump
pixel for pixel against render_demo plus the chrome model): the wheel (2 steps down 96 px, one up;
a page's `wheel` listener gets deltaY ±48 and its `preventDefault` stops the scroll; dumps
`wheel`, `wheel2`); the long page laid out 1012 wide beside the scroll bar, End/Home/Page
Down/Down/Page Up/Up, a click on the track (a page), the thumb dragged 100 px, the pointer as a
hand on a link with the thumb at the bottom (dump `hoverbar`); a link to `#part3` on a page
without scripts scrolls to it with no load (dump `frag`), back returns to the top, an address
with `#old` (an `a name`) scrolls to it; a 2000 px page scrolled sideways by Right/Left (the
horizontal bar; not pixel-checked: render_demo paints at one width); Ctrl+A selects the visible
text and Ctrl+C copies exactly it (logged; its bytes less separators equal render_demo's words;
dump `selall`), a drag selects "beta gamma." (dump `selection`), a double click a word; a field:
typing at the caret after Left Left, Shift+Home, Ctrl+X, End, Ctrl+V (logged values and caret);
Ctrl+F incremental find of "cat" (2 matches, case ignored), Enter to the second (scrolls),
Shift+Enter back (dump `find`); tabs: Ctrl+T, a middle click opens a link in a third tab,
Ctrl+Tab round, find in the first with the strip (dump `findtabs`), F5 reload, F1's shortcut help
(dump `help`), Ctrl+W twice; element state (nav's `gstate`): `a:hover` with the hand and the
link in the status line (dump `hover`), `.b:hover` with its `title` in the status line
(`hoverbox`), `:active` (`active`), `input:focus` after a click (`focus`), `:visited` for the
same origin only (`visited`), `:target` (`target`). Existing dumps that changed: those of pages
taller than the viewport now show the scroll bar and are laid out 1012 wide (session dumps `b`,
`c`, `keys` and any other long page; the model draws the bar from the frame line's `vw`); the
reference of `misnest` gained a rule colouring its link as visited (its target was visited
earlier in the session, so gweb draws it `:visited`). Fixed on the way: gweb's profile save now
loops over short writes (`write_all_at`): the nucleus cuts a disk write at a 64 KiB window, and
the longer session's log crossed one, which stopped every later save.

**Not established / limits (gweb).** The caret inside a field is kept by gweb (edits are replayed
to the browser as Backspaces and keys, so browse's typing contracts still describe the field)
but it is not drawn at its place: render draws the caret at the field's end. `selectionStart`,
`selectionEnd` and `select()` for scripts: not done. The highlight is by each word's share of
its frag's width (not glyph advances), so a partly selected word's highlight is approximate;
gaps between selected words are not highlighted. A hidden tab does not load (switching stops
the shown tab's load); the cookie jar and the profile are one, held by the shown tab's session
and handed over on each switch. Reload makes a new history entry (browse's arrival always
appends). The tab title shows only with two or more tabs (one tab: no strip, as before). The
`cursor` property is read from `style` attributes only (render keeps no computed `cursor`).

### Not established (gweb)

- The I/O loop (`gweb/src/main.rt`): proved safe only, as `web/` (the `/net` contract is the same
  code). The mapping from rendered controls and links to the browser's numbers, the status line,
  the focus ring and caret, scrolling, forward and the kept sources are tested, not proved.
- (Before wave 67: no wheel, selection, horizontal scroll or `:hover`/`:focus` styles; see
  "Interact" above for what wave 67 added and its limits.)
- Empty controls with no placeholder show nothing in render (boxes has no inline boxes for
  controls), so they cannot be clicked; Tab reaches them. Controls draw only their text.
- Pictures of doc pages are not drawn (the cell view's pictures are), and a page's pictures are
  kept decoded twice (once for the cell browser, once with alpha for render) up to 8 Mpx.
- Workarounds for crates not touched (`boxes`, `script`, `css`, `font`): no inline control boxes
  (above); a script's DOM snapshot is laid out whole after each round (no incremental layout).
- (Wave 74) Since wave 70, render shows an empty single-line text field as one U+00A0, so it is a
  line high and can be clicked. Two places now handle it. The caret of a focused empty field is
  drawn at the field's start, as browsers draw it, not after the filler (nav's `gpaint`, so gweb
  and the desktop's F5 window agree; `tests/gweb.py`'s "dump focus" draws it so). The filler is
  not page text: gweb's `page_words` leaves it out, so Ctrl+A, the copy and the highlight end
  at the last real word (`tests/gweb.py`'s "selall"). Both checks are made with nav's
  `empty_input`: an `input` whose `value` is missing or empty. A field holding a placeholder also
  gets its caret at its start. Tested only.

## Only tested

- (Wave 36) **What the browser remembers.** tests/persist.py: two boots of build/web.elf on one
  disk image. The first opens four pages, bookmarks two with `m`, gets a persistent and a
  session cookie, and quits (the profile saved: 4 visits, 2 bookmarks). The second finds the
  profile (4 visits, 2 bookmarks, 1 cookie); `about:history`, `about:bookmarks`, the address line
  with the completion box and after Tab are dumped (build/persist-history.ppm,
  build/persist-bookmarks.ppm, build/persist-complete.ppm, build/persist-completed.ppm) and
  every pixel compared with tests/web.py's model given the pages built as `history_doc` and
  `bookmarks_doc` specify; Enter loads the completed address and `/check` is opened: both
  requests carry `Cookie: keep=yes` and not the session cookie (all six requests checked byte
  for byte). `tests/persist.py --corrupt`: a disk whose profile file has one byte changed (a
  valid store record): logged, started empty (`about:history` empty, pixel-checked), no write at
  quit (the disk image byte for byte unchanged), still undecodable at the next boot, replaced by
  the save after a visit, and loaded at the boot after.
- `src/tests.rt` (`tools/rbuild test //browse:all`): following and going back, scrolling, the
  address line, clicks on and off links, QEMU's mouse packets with resync, clamping and overflow,
  a few pixels of a drawing (the selected link's cells marked, the other link's not); a page with
  three inline links on one line and a link line: `n`/`p` in document order, the status text,
  Enter, clicks on a link's cells, on the space before it and on plain text, a bold link showing
  its target.
- `demo/`: `make test` (tests/all.sh, `browse`): a QEMU session over QMP
  (`demo/session.py feed`) that scrolls, selects links, follows one with Enter, moves the pointer
  onto a link and clicks it, goes back, types a `store:` address with a slip corrected by
  Backspace and loads it, and quits. `demo/session.py check` compares three screendumps, every
  pixel, with a separate Python model of the browser and the screen, and checks the loads and
  the frame lines in the serial log.
- `web/`: `tests/web.py` (in `make test`). The script serves a small site of linked `.doc` pages
  from the host (as `www.web.test:8092`) and answers DNS itself. It boots the program with a
  disk holding one store object and drives it over QMP. It opens the index by typing its address
  and follows a relative link by keyboard, then a link of the next page by a mouse click (one
  with `..` in it). It goes back twice and opens a 404. It opens a host that does not exist ("No
  such host") and a port nobody listens on ("Connection refused"). It opens a page that never
  arrives: it checks the `loading` status line, moves the selection while it loads, and stops it
  with Esc. It then opens a plain-text page with CR, a tab and a backquote line, a redirect
  (shown under its final address), and the store object. It checks the following:
  - six screendumps match the script's own model, every pixel. Links are resolved there with
    Python's `urllib.parse.urljoin`; only the texts of the error pages are read from
    `system/nav/src/pages.rt`;
  - the frame lines of every step appear;
  - the server got exactly the eight requests expected, in order, each with `Host: www.web.test`;
  - DNS was asked only for the two test names;
  - the program quits with status 0.
  Then https (servers and certificates from `tests/https.py`, the two test roots put in the disk
  store as anchors): an RSA-chain page (secure), a link on it redirecting to `http:` (not
  secure), an `http:` address redirecting to `https:` (secure), an HTML page from a P-256-chain
  server (secure), the RSA server under a name its certificate does not have, an expired leaf, a
  chain to an untrusted root (each "Certificate not accepted", not secure: `trust` sends alert 42
  in all three cases), and back three times. Sixteen screendumps match the model (with the mark
  box); the frame lines carry the mark; each TLS server decrypted exactly the requests expected
  and saw one failed handshake for each refused case; DNS was asked for the test names only.
  Times in that run (TCG, `web: took`): RSA-2048 chain about 0.8 to 1.0 s, P-256 chain 5.6 s,
  refused chains 0.2 to 0.6 s.
- `web/` by hand: `make run INIT=build/web.elf` with QEMU's own user network loaded
  `http://example.com/`. That host serves HTML, so the page was shown as preformatted text.

### Real https sites (by hand, 2026-12-24)

`build/web.elf` under QEMU TCG (`-m 256M`, user networking, its DNS), one `GET /` per site
typed into the address line, a screendump after each. Why a chain failed was found on the host
by fetching the same page with curl restricted to TLS 1.3, ChaCha20-Poly1305, X25519 and the two
signature schemes the browser offers, and reading the chain it got; the browser's alert (42)
does not say which check failed. Every site completed a handshake with those parameters, so no
failure was for ChaCha20 or X25519.

| Site | Result | Time | Chain, and why |
|---|---|---|---|
| www.debian.org | loaded, secure | 2.6 s | RSA-4096 leaf, Let's Encrypt YR1 (RSA), Root YR, ISRG Root X1; all SHA-256 |
| www.gnu.org | secure, but the page is the server's 403 | 1.9 s | RSA chain to ISRG Root X1. The server refuses a request with no User-Agent (curl with no User-Agent and no Accept also gets 403) |
| www.python.org | loaded, secure | 0.8 s | RSA-2048, GlobalSign Atlas R3, GlobalSign Root R3; SHA-256 |
| www.google.com | loaded, secure | 3.3 s | P-256 leaf signed with RSA by GTS WR2, GTS Root R1, cross-signed by GlobalSign Root CA |
| www.rust-lang.org | redirected to https://rust-lang.org/, loaded, secure | 3.6 s (both) | RSA, Let's Encrypt YR2, ISRG Root X1 |
| www.mozilla.org | loaded, secure | 2.3 s | RSA, Let's Encrypt YR1, ISRG Root X1 |
| example.com | Certificate not accepted | 2.1 s | intermediate signed ecdsa-with-SHA384 by a P-384 CA (SSL.com Transit ECC CA R2) |
| github.com | Certificate not accepted | 2.2 s | Sectigo DV E36 signed ecdsa-with-SHA384 by the P-384 root Sectigo E46 |
| www.wikipedia.org | Certificate not accepted | 0.3 s | the leaf itself is signed ecdsa-with-SHA384 by Let's Encrypt YE1 (P-384) |
| www.kernel.org | Certificate not accepted | 1.0 s | intermediate GlobalSign Atlas R46 signed sha384WithRSAEncryption |
| www.cloudflare.com | Certificate not accepted | 2.1 s | intermediate GTS WE1 signed ecdsa-with-SHA384 by GTS Root R4 (P-384) |

So: RSA chains with SHA-256 load; Let's Encrypt's ECDSA chains, Sectigo's and Cloudflare's do
not (SHA-384 and P-384). While each handshake verified, the screen did not answer: keys sent
every 0.4 s during a load were applied only after it (the longest gap between frame lines
during a load was 1.8 to 3.2 s on the sites that loaded). The screendumps were kept outside the
repository.

## Not established

- The demo's I/O (`demo/src/main.rt`): proved safe only (no panics, no overflow); its threads,
  the channel, the store look-up and the `/fb` writes carry no functional contract. It answers a
  load at once, so a pending load is never overtaken by input in practice.
- That `term::Keymap` and the PS/2 device give the bytes the session assumes, except as tested.
- `web/`: TLS signature checks run on the event loop's thread, so the screen freezes during
  each handshake's verification (up to about 3 s for real RSA chains, 5.6 s for a P-256 chain,
  under TCG). Moving the fetch to its own thread was not done.
- `web/`: no revocation, Certificate Transparency, HSTS or SNI-less fallback; P-384 and SHA-384
  are not supported, so many real sites are refused (see the table above). The request has no
  User-Agent, which some servers refuse.
- `web/`: whether the program's loop does what the README says (live input during a load, Esc,
  the status line, one fetch at a time, the error page chosen). This is tested by `tests/web.py`,
  not proved. Lossy networks and the timeout page are covered by `fetch`'s own tests, not this one.
- Wave 19: select/option controls (`select`/`option` not shown; checkboxes and radios have
  state since wave 21); a `<button>` shows its value
  (`<VALUE>`) then its text; editing anywhere but at the end of a value; a click on another
  control while typing leaves the first one's caret drawn (its key stays `T`/`P` until it is
  selected and Enter/Esc pressed); submitting from a page brought back with `b` (nav keeps only
  the last response's forms).
- The history is unbounded; there is no forward, no history of addresses, no horizontal scroll.
- Performance: a full redraw is about 800 k pixel writes per input batch.
