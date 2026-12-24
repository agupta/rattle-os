# edit: a text editor's program

A pure crate (no I/O), on `//gfx` and `//term` (for the keyboard's bytes): a byte string with a
cursor (`Buffer`), and an editor (`Editor`) that adds a view, the file's name and a modified mark,
takes keys (`step`) and draws itself on a `gfx::Surface` (`draw`). Every function is `#[total]`
(crate-wide `#![total]`). The I/O (framebuffer, keyboard, disk) is in `demo/`; the editor is a
library so that it can become a desktop window. Definitions: `specs/Buffer.antt` (text and
cursor), `specs/Editor.antt` (keys, view), `specs/Picture.antt` (pixels).

## The model

The text is a byte string; lines end at byte 10. Characters are UTF-8: a byte `0x80`–`0xbf`
continues a character, any other byte starts one. The cursor is an index into the text that is
always a **character boundary**: 0, the end, or an index whose byte starts a character
(`specs.cursor_ok`). For text that is not UTF-8 the same byte rule applies.

- Left goes to the last boundary before the cursor (`specs.back`); Right to the first boundary
  after the next byte (`specs.snap`).
- Home goes to the start of the line, End to its 10 (or the end of the text).
- Up/Down go to the same byte column of the line before/after, or that line's end if it is
  shorter, then to the next boundary; on the first/last line they do nothing.
- A typed printable byte (0x20–0x7e) or Enter (10) is inserted at the cursor, which goes after it.
  Backspace removes the whole character before the cursor; at the start it does nothing.
- Save changes nothing: `step` returns the name and the text for the caller to store.

The view: its first line `top` and column `left`, and `rows` × `cols` text cells (each kept to
1..1024). After every key the view moves as little as possible to keep the cursor in it
(`specs.follow`, `specs.scroll`).

The picture (`specs.edit_px`): cell `(c, r)` at `(8c, 16r)` shows byte `left + c` of line `top + r`
(a space past the end of the line) with gfx's font, `0xd8dee9` on `0x2e3440`; the cursor is an
8 × 2 underline at the bottom of its cell; below the text rows a 16-pixel status band across the
surface (`0x88c0d0`) holds the name and ` [+]` if the text changed, in `0x2e3440`.

## API

| Item | Contract |
|---|---|
| `Buffer::load(bytes)` | `≡ specs.load bytes` = `(bytes, 0)` |
| `b.text()`, `b.cursor()` | the model's parts; `cursor` also ensures `ok`: `specs.cursor_ok text cursor ≡ true` |
| `b.insert(byte)` | `≡ specs.typed t i byte` |
| `b.backspace()` | `≡ specs.backspace t i` |
| `b.left()`, `right()`, `up()`, `down()`, `home()`, `end()` | `(t, specs.go_left t i)` etc. |
| `Editor::new(name, bytes, rows, cols)` | `≡ specs.opened name bytes rows cols` |
| `e.step(key) -> Option<(Vec<u8>, Vec<u8>)>` | `state`: `e' ≡ specs.step e key`; `save`: `result ≡ specs.save_of e key` (`Some (name, text)` for Save, else `None`) |
| `e.saved()` | `e' ≡ record e { modified = false }` |
| `e.text()`, `name()`, `modified()`, `cursor()` | the model's fields |
| `e.view()` | `(top, left, rows, cols)`; `shown`: `specs.visible e ≡ true` |
| `e.draw(&mut s)` | `size` kept; `pixels`: every point of `s` is `specs.edit_px e s.width px py` |
| `Key::{Char(u8), Enter, Backspace, Left, Right, Up, Down, Home, End, Save}` | |
| `KeyDecoder::new()`, `k.feed(scancode) -> Option<Key>` | PS/2 set 1: arrows/Home/End (`e0` codes), Ctrl-S, Enter, Backspace, printable bytes via `term::Keymap` |

## What is proved

Each contract above (except `KeyDecoder`'s, which has none), for every argument, and that nothing
panics or fails to terminate. In particular:

- **The cursor is always on a character boundary inside the text**: a ghost invariant of `Buffer`
  (`ok`), exposed by `cursor()`. Kept by every operation through `lemmas/Moves.antt`:
  `left-ok`, `right-ok`, `home-ok`, `end-ok`, `up-ok`, `down-ok`, `typed-ok`, `backspace-ok`
  (with `erase-ok`: after removing a character the cursor lands on the byte that followed it,
  which starts a character), from `back-boundary`, `snap-ok`, `line_end-ok`.
- **Load/save round trip**: `load-text` (`(load b).0 ≡ b`), `reload-text`, `load-ok`,
  `opened-text`; `step` with Save returns exactly the model's name and text (`save`).
- **The view keeps the cursor visible**: a ghost invariant of `Editor` (`seen`), exposed by
  `view()`; and as lemmas in `lemmas/View.antt`: `follow-shows`, `scroll-visible`, `step-visible`.
- **Drawing**: `draw`'s `pixels` clause, at every pixel of a surface of any size, composed from
  gfx's `fill_rect`, `draw_glyph` and `draw_text` clauses (the cell loop in `proofs/Draw.antt`,
  using gfx's `render-step`), with the lines of the text (`specs.line`) read by `upto_nl`,
  `after_nl`, `skip_lines` against their specs (`lemmas/Lines.antt`: `upto-step`, `skip-after`,
  `shown-cell`).

Mutation checks (each made the build fail, then was undone): `back` returning `j` for `j - 1`;
`insert` setting the cursor to `i + 1` without `snap`; `cont` accepting `0xc0`; Down's target one
column off; Backspace keeping the wrong tail; `follow` scrolling one too far; the underline one
pixel high; glyphs drawn with the colours swapped; the modified mark `[*]`; a typed character not
marking the text modified; `step` not scrolling horizontally; and the spec `typed` putting the
cursor at `i + 1` (breaks `typed-ok`: inserting before a stray continuation byte would leave the
cursor inside a character).

## Tested only

`src/tests.rt`: moving over a two-byte character and across lines, backspace over it; typing,
scrolling (both directions), Save and `saved`; three pixels of a drawn editor; the key decoder
(letters, arrows, Ctrl-S, Enter, Backspace). `KeyDecoder` is tested, not specified.

## Not established

Columns are counted in bytes, so a line with multi-byte characters shows each byte in its own
cell (non-ASCII bytes as gfx's box) and Up/Down keep the byte column. Insertion is ASCII only
(the keyboard gives nothing else). The cost of each step is linear in the text (lines are found by
scanning), which is fine for files of a few hundred kilobytes and not proved to be anything.
