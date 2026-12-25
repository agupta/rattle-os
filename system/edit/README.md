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
- The cursor's **column** is in characters (wave 11; it was bytes): the characters that start on
  its line before it (`specs.ccol_of`, bytes other than `0x80`–`0xbf`).
- Up/Down go to the same character column of the line before/after (`specs.at_char`: where
  that character starts), or that line's end if it is shorter; on the first/last line they do
  nothing.
- A typed printable byte (0x20–0x7e) or Enter (10) is inserted at the cursor, which goes after it.
  Backspace removes the whole character before the cursor; at the start it does nothing.
- Save changes nothing: `step` returns the name and the text for the caller to store.

The view: its first line `top` and column `left`, and `rows` × `cols` text cells (each kept to
1..1024). After every key the view moves as little as possible to keep the cursor in it
(`specs.follow`, `specs.scroll`).

The picture (`specs.edit_px`): cell `(c, r)` at `(8c, 16r)` shows character `left + c` of line
`top + r` (a space past the end of the line) with gfx's character font (`char_px`, wave 11). A
character is a start byte and the continuations after it (`specs.cchars`), shown as the code point
gfx's `utf8_decode` makes of them, or U+FFFD if they are not exactly one character; continuation
bytes at the start of a line, before any start byte, show nothing (one code point is one cell:
combining marks and wide characters are not shaped, and only ASCII can be typed). Colours `0xd8dee9` on `0x2e3440`; the cursor is an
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
| `e.resize(rows, cols)` (wave 10, for desktop windows) | `e' ≡ specs.resized e rows cols`: rows and columns clamped as `opened` does, then `scroll` (top and left follow the cursor) |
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
  `left-ok`, `right-ok`, `home-ok`, `end-ok`, `up-ok`, `down-ok` (with `at_char-le`,
  `span-at-le`: the character's start is inside the text), `typed-ok`, `backspace-ok`
  (with `erase-ok`: after removing a character the cursor lands on the byte that followed it,
  which starts a character), from `back-boundary`, `snap-ok`, `line_end-ok`.
- **Load/save round trip**: `load-text` (`(load b).0 ≡ b`), `reload-text`, `load-ok`,
  `opened-text`; `step` with Save returns exactly the model's name and text (`save`).
- **The view keeps the cursor visible**: a ghost invariant of `Editor` (`seen`), exposed by
  `view()`; and as lemmas in `lemmas/View.antt`: `follow-shows`, `scroll-visible`, `step-visible`.
- **Drawing**: `draw`'s `pixels` clause, at every pixel of a surface of any size, composed from
  gfx's `fill_rect`, `draw_char` and `draw_text` clauses (the cell loop in `proofs/Draw.antt`,
  using gfx's `render-char-step`; the line's characters by `chars_of` ≡ `specs.cchars`, its loop
  invariant a `foldl` of `cstep`), with the lines of the text (`specs.line`) read by `upto_nl`,
  `after_nl`, `skip_lines` against their specs (`lemmas/Lines.antt`: `upto-step`, `skip-after`,
  `shown-cell`).

Mutation checks (each made the build fail, then was undone): `back` returning `j` for `j - 1`;
`insert` setting the cursor to `i + 1` without `snap`; `cont` accepting `0xc0`; Down's target one
column off; Backspace keeping the wrong tail; `follow` scrolling one too far; the underline one
pixel high; glyphs drawn with the colours swapped; the modified mark `[*]`; a typed character not
marking the text modified; `step` not scrolling horizontally; and the spec `typed` putting the
cursor at `i + 1` (breaks `typed-ok`: inserting before a stray continuation byte would leave the
cursor inside a character).

Wave 11 (characters) mutation checks, each failing, then restored: `count_starts` counting
continuation bytes; `at_char` one past the start; `chars_of` forgetting the last character; cells
drawn a pixel right; the spec `at_char` stepping 2 over a continuation (`at_char-le` fails).
Restated in wave 11, with the reason (columns were bytes): `go_up`, `go_down`, `scroll`,
`in_view`, `cell`, `cells_px`, `cursor_px` now count characters (`ccol_of`, `at_char`, `cchars`).
No theorem dropped.

## Tested only

`src/tests.rt`: moving over a two-byte character and across lines, backspace over it; Up and Down
keeping the character column across lines of accented and Greek text, the view scrolling by
characters, and a cell drawn as one Greek letter; typing,
scrolling (both directions), Save and `saved`; three pixels of a drawn editor; the key decoder
(letters, arrows, Ctrl-S, Enter, Backspace). `KeyDecoder` is tested, not specified.

## The demo: `demo/` (`make build/edit.elf`, `tests/editdemo.sh`)

A full-screen editor on the nucleus for the file `notes.txt` of the persistent store on `/disk`
(`image::host::Shell` through `//imagelib:image`), on `/fb` and `/kbd`. Since wave 16 the shell is on the lazy journal: the
file and the root directory are read from the disk at start (`Shell::open_file`,
`Shell::current_dir`; a failed read ends the demo with status 1), and no object is kept in memory.
`save`'s clauses were restated then (`system/image/README.md`, "The desktop's store on the disk"):
its `io` clause is `LazySaves`, and `saved`'s part about the store is `LazyAfter … (λ s s'. s' ≡
save_store s name text d)`, for every store the index described on the disk; `Shell::command`'s
clauses are inside `LazyRanThen` word for word. Ctrl-S saves, Esc syncs and
ends. A thread turns scancodes into keys (`KeyDecoder`); the main thread steps the editor, draws it
and writes to `/fb` only the pixel rows that changed.

**Where the root is.** The store's own root (its last `set-root` record, which the journal recovers
at boot) is the hash of a directory object (`names`' encoding), which binds `notes.txt` to the hash
of the file's bytes (`specs.open_file`, now in `image/specs/Files.antt`). There is no other slot.

**A save** is three commands through the journal, in order (`save`, moved in wave 10 from
`demo/src/main.rt` to `image::files` so the desktop's editor windows share it, using the
`Shell::command` added to `image`): `put` the text; `put` the directory with the name bound to the
text's hash; `set-root` to the new directory's hash. Each is one append with `image`'s two-write
commit; only the third changes the root.

What is proved about it:

- `save`'s clause `saved`: if it returns true, the journal's store is
  `specs.save_store s name text d` (the store before with the text put, the new directory put, and
  the root set to the directory's hash) and the directory is `specs.saved_dir d name text`. It
  checks the store after each command (the object is held under its hash; the root is the new
  hash), which with `Shell::command`'s `state` clause (the store is the one before or the command's
  next state) pins the state.
- `Shell::command`'s `io` clause (proved in `image/proofs/Host.antt` from `image`'s `ran-disk`):
  from any disk that holds the journal (`OnDisk`), the command's calls lead to a disk that holds
  the store after (or, after a failed commit with status 3, the command's next state). With
  `image`'s `on_disk-recovers`, a boot recovers exactly that store.
- In `image/proofs/Files.antt` (moved from `demo/proofs/Save.antt`, unchanged): `save-root` (after the save the root is the new directory's hash);
  `open-save`: `open_file (save_store s name text d) name ≡ Some text`, for a valid directory and
  name, given that no other stored object has the text's or the new directory's hash (`NoClash`,
  stated as a hypothesis: the hash is assumed collision-free, not proved so); `open-put`: a `put`
  keeps whatever file the root opened (`put-keeps`, `put-root`), so the stores a crash can leave
  between the commands (after the first or the second `put`) still open the old file, under the old
  root. A crash inside one command is `image`'s crash clause (`Journal::plan`'s `crash`, the torn
  record's recovery): the store before that command or after it.

So: after a successful save the journal's store, which is what the disk holds and what a boot
recovers, opens the new text; after a crash, a boot finds the old root and old text or the new.
The store-level part of that chain is one theorem since wave 10, `image`'s `save-chain`: the four
stores a boot can find (before, after each `put`, after the save) keep the root and open every
old file as before, or (the last) have the new root and open the new text. The disk-level part is
not: each `Shell::command` call's disk clause needs the disk's length to equal the journal's size,
which is not carried from one call to the next, so the three disk clauses are not joined into one
statement about the save's calls.

`tests/editdemo.sh` (in `make test`): three boots on one disk. 1: a new file, `hello`, Enter,
`world`, Ctrl-S; 2: the saved file shown, changed and saved again; then the host tears the log's
last record (the second `set-root`), as a crash in its commit would leave it; 3: the first save's
text is shown. Every screendump matches `demo/session.py`'s model pixel for pixel, and the store's
log is checked from the host after each boot (objects, root). The demo's I/O (threads, `/fb`
writes, the main loop) has `always io { ⊤ }`: proved safe, not specified.

## Not established

Columns are counted in bytes, so a line with multi-byte characters shows each byte in its own
cell (non-ASCII bytes as gfx's box) and Up/Down keep the byte column. Insertion is ASCII only
(the keyboard gives nothing else). The cost of each step is linear in the text (lines are found by
scanning), which is fine for files of a few hundred kilobytes and not proved to be anything.
