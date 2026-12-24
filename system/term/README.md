# term: keyboard and screen terminal

A pure crate (no I/O) with two parts: `Keymap`, which turns the PS/2 set-1 scancodes that `/kbd`
delivers into bytes, and `Screen`, which keeps a `gfx::TextGrid` and says which bytes of `/fb` to
write after it changes. Every function is `#[total]` (crate-wide `#![total]`): proved to terminate
and never to panic, for every argument. `demo/` is a binary that runs the shell of
`system/shell/demo` on `/fb` and `/kbd`.

## API

| Item | What it does |
|---|---|
| `Keymap::new()` | No key held, caps lock off (`specs.start`). |
| `k.feed(code) -> Option<u8>` | One scancode byte; the byte its key gives, if any: printable ASCII, `\n` (Enter, keypad Enter) or 8 (Backspace). |
| `k.feed_all(codes) -> Vec<u8>` | Many scancode bytes; the bytes given, in order. |
| `FB_WIDTH`, `FB_HEIGHT`, `TEXT_COLS`, `TEXT_ROWS` | 1024, 768, 128, 48: `/fb`, and the text cells (8 × 16 pixels) that fit on it. |
| `Screen::new(cols, rows, fg, bg)` | A blank grid of `cols` × `rows` cells (each side at least 1, at most 128 × 48) at the top left, `fg` on `bg`; every text row marked. |
| `s.grid() -> &TextGrid` | The grid. |
| `s.colors() -> (u32, u32)` | The foreground and background colours (clause: exactly `(fg, bg)`). Added for `desktop`, which makes a new screen of the same colours on a resize. |
| `s.feed(bytes)` | `TextGrid::put_all` on the grid, marking the text rows that change. |
| `s.flush() -> Vec<(usize, Vec<u8>)>` | Draws the grid and returns, for each pixel row of each marked text row, top to bottom, its `/fb` byte offset (`y * 4096`) and its 4096 bytes; then nothing is marked. |

`s.draw(&mut surface)` (added in wave 7 for `system/desktop`) draws the grid and its cursor on a
surface of any size, every point `specs.screen_px` of the grid (cut at the surface's edges); the
screen's marks do not change.

The keyboard (`specs/Keyboard.antt`): US layout, make codes 0x01 to 0x39 by a table (digits and
their shifted symbols, letters, `-=[];'`\,./`, Backspace, Enter, space, keypad `*`); the shift keys
(0x2a, 0x36) and caps lock (0x3a, which toggles on a press but not again on a repeat while held);
caps lock reverses shift for letters only. 0xE0 starts an extended code: keypad Enter (0xE0 0x1C)
gives `\n`, keypad `/` (0xE0 0x35) gives `/`, and every other extended code, including the fake
shifts 0xE0 0x2A and 0xE0 0xAA that some keyboards send around arrows, gives nothing and changes no
modifier. Releases (make + 0x80), Esc, Tab, Ctrl, Alt, function keys, the keypad (but `*`) and
unknown codes give nothing. Ctrl and Alt are not tracked, so Ctrl-C types a `c`.

The screen (`specs/Display.antt`): `screen_px t fg bg px py` is what pixel `(px, py)` shows for the
grid `t`: gfx's `render_px t fg bg px py bg` (the cell's glyph inside the grid, the background
outside), with the cursor drawn as an underline, the bottom two pixel rows of its cell, in `fg`
(gfx's `fill_px (8 * t.col) (16 * t.row + 14) 8 2 fg`).

## What is proved

`tools/rbuild build //term/...` checks every clause below with no axioms, nothing unproved and no
`unsafe`.

- **Never panics, terminates**: every function in `src/` (crate `#![total]`).
- **`Keymap`**: the model is the record `specs.Keys` (`lshift`, `rshift`, `caps`, `caps_held`,
  `ext`). `new`: `result ≡ specs.start`. `feed`: clauses `state` (`self.new ≡ (specs.key_step
  self.old code).0`), `byte` (`result ≡ (specs.key_step self.old code).1`) and `alphabet` (a byte
  returned is in `specs.in_alphabet`: printable ASCII, 10 or 8, what `LineEditor` takes; the
  spec-level form for every state is `key_step-alphabet` in `lemmas/Keys.antt`). `feed_all`:
  `(self.new, result) ≡ foldl specs.keys_step (self.old, []) codes.now`, the fold of `key_step`.
  `key_step` is the modifier state machine; the bytes come from `specs.plain_table` and
  `specs.shift_table`, written in the spec apart from the code's `PLAIN` and `SHIFTED` arrays; the
  proof (`proofs/Keys.antt`) shows the code's arrays equal the spec's tables by computation.
- **`Screen`**: the model is `specs.ScreenState` (`grid`, `fg`, `bg`, `pixels`: the 1024 × 768
  picture last drawn, `dirty`: one mark per text row of the screen). The type's invariant keeps
  the picture 1024 × 768, 48 marks, the grid within 128 × 48 with the cursor on it (`GridOk`), and
  `kept`: every pixel whose text row is not marked, or which lies outside the grid, equals
  `screen_px` of the current grid.
  - `new`: clause `grid` (the grid is `TextGrid::new`'s blank grid of the clamped sizes), `colors`,
    `all` (`dirty ≡ replicate 48 true`), and `any_fb`: every byte list of /fb's size is in
    `SyncsClean` with the new screen (there is nothing it must match yet).
  - `feed`: `grid` (`self.new.grid ≡ foldl put self.old.grid bytes.now`, so it equals
    `TextGrid::put_all`), `same` (colours and picture unchanged) and `still`
    (`SyncsClean fb self.old → SyncsClean fb self.new`: marks only grow).
  - `flush`: `same` (grid and colours), `clean` (no marks), `writes`
    (`result ≡ specs.writes self.new.pixels self.old.dirty 768`: for each pixel row `y < 768`, in
    order, `(y * 4096, row_bgrx 1024 768 pixels y)` exactly when text row `y / 16` was marked), and
    the flush theorem `shows`:
    `(fb : List ℕ) → specs.SyncsClean fb self.old → specs.Shows (specs.apply fb result) self.new`.
    `apply` does the writes in order (`write_at fb off bytes = take off fb ++ (bytes ++ drop (off +
    length bytes) fb)`, which is what `pwrite64` does to `/fb`). `SyncsClean fb s`: `fb` has /fb's
    size and every pixel row whose text row is not marked holds `row_bgrx 1024 768 s.pixels py`
    (the framebuffer matched the screen as last drawn on every row that has not changed since).
    `Shows fb s`: every pixel row of `fb` is `row_bgrx 1024 768 s.pixels py`, and
    `Agrees 1024 768 s.pixels (screen_px s.grid s.fg s.bg)` (gfx's `Agrees`: every pixel of the
    picture is `screen_px` of the grid now). So after the writes the framebuffer is, byte for byte,
    gfx's `/fb` encoding of `render` of the grid now (plus the cursor) over the background.
  - Lemmas (`lemmas/`, importable as `Rattle.term.specs.Lemmas.*`): `Fb.antt` (`get_or-write_at-*`,
    `write-row-same`, `write-row-other`: a 4096-byte write at `y * 4096` replaces pixel row `y` and
    keeps the others; `row-ext`; `apply-writes`; `writes-sync`: the writes for the marked rows bring
    a framebuffer that matches on the unmarked rows to one that matches everywhere) and `Rows.antt`
    (`put-shape`: `put` keeps the grid's shape; `put-keeps`: when nothing scrolls, `put` changes no
    line but the cursor's; `outside-bg`; `same-px`; `put-kept`: marking the cursor's row before and
    after, or every row when the byte scrolls, keeps `kept`; `flush-px`; `start-kept`; `marks-*`).
    The answers to the goals are in `proofs/Screen.antt` and `proofs/Keys.antt`.
- **`demo`**: `handle_byte` and `handle_line` carry the contracts of `system/shell/demo` (in terms
  of the shell's specs), and the `Keymap` and `Screen` calls carry theirs. `main`, `show`, `open`
  and `say` are `always io { ⊤ }`: proved safe (no panic, no out-of-bounds access, the paths are C
  strings, the `openat` flags pass std's checks) but with no functional contract.

### Mutation checks

Each was applied alone; `tools/rbuild build //term` then failed (exit 1); the code was restored:
the shift table giving `@` for shift-1; caps lock ignored for letters; a release (code + 0x80)
treated as a press; the 0xE0 prefix not consumed before 0x2A (a fake shift then shifts); the new
cursor row not marked (the old one marked twice); the old cursor row not marked; scrolling detected
one column early; the `/fb` offset 4 bytes off; the bytes of the row below; the cursor drawn one
pixel row higher; the marks not cleared after `flush`; pixel rows written for text row `y/16 + 1`.
The two marking mutations fail in the hand-written proof steps that connect the marks to the
cursor's rows (the claims those steps prove are false for the mutated code).

## What is only tested

- `src/tests.rt` (5 tests, `tools/rbuild test //term:all`): typing with shift, caps lock (and its
  repeat), keypad Enter and `/`, fake shifts, releases and ignored keys; which pixel rows `flush`
  writes after a byte, a newline and a scroll; the bytes of the cursor row.
- QEMU (`tests/all.sh`, run by `make test`):
  - `gfxdemo`: `//gfx/demo:demo` on the nucleus draws on `/fb` and exits; `tests/hold.c` keeps the
    machine up until the host has taken a QMP screendump; `system/gfx/demo/check.py` then finds
    0 of 786,432 pixels different.
  - `term`: `//term/demo:demo` on the nucleus; keys pressed over QMP (`tests/qmp.py keys`, which now
    takes chords such as `shift-h`): `put "Hellp`, Backspace, `o, World!"`, Enter (shifted quote,
    capitals, `!`, a backspace), `help`, Enter. The serial log must show the echo, the SHA-256 of
    `Hello, World!`, the help text; then the screen is dumped and `tests/termcheck.py` (a model in
    Python of the keyboard, the line editor, the commands, the grid with gfx's `check.py` font and
    grid, and the underline cursor) must match all 786,432 pixels; then `halt` and `bye`, exit 0.
- That the font looks right, and that the shell does what its README says (`system/gfx`,
  `system/shell`).

## Not established

- The demo's I/O: that `main` writes exactly `flush`'s writes to `/fb` (it does, by reading the
  code, and the screendump test checks the result), that `/kbd` gives what `Keymap` assumes, or
  that `pwrite64` on the nucleus does what `apply` says (the nucleus is unverified).
- Speed: `flush` re-renders the whole grid (gfx's `render`, pixel by pixel) and converts the marked
  rows; a keystroke on a 128 × 48 grid redraws 786,432 pixels. Fast enough under QEMU here; a
  row-at-a-time render would need its own proof.
- No key repeat handling beyond what the keyboard sends, no Ctrl/Alt, no arrows, no tabs, no ANSI
  escapes; output lines end in LF only (the grid's LF already returns to column 0).
- Only one screen size is modelled (`/fb` at 1024 × 768, as in `docs/STAGE5.md`).

## Running the demo

```sh
tools/rbuild build //term/... && tools/rbuild fetch //term/demo:demo build/term.elf
make run INIT=build/term.elf SCREEN=gtk     # type in the window; the serial console echoes too
```
