# desk: windows on one screen

A pure crate (no I/O), on `//gfx`: an ordered list of windows, each with an id, a corner, a title
and a `gfx::Surface` of contents that its client owns and replaces; the pointer; the screen
composed from them; input routed to the windows; and the rectangles of the screen that a change
touches, with a repaint of only those. Every function is `#[total]` (crate-wide `#![total]`): it
is proved to terminate and never to panic, for every argument. `demo/` runs it on the nucleus.

## The model

The windows are kept bottom to top. **The top window has the focus**: there is no separate focus
field, so "the focused window exists, or there are no windows" holds by construction
(`specs.focus_of`). A window with corner `(x, y)` and contents `w` × `h` covers the
`(w + 4)` × `(h + 24)` rectangle at `(x, y)`: a 2-pixel border, a 20-pixel title bar at
`(x + 2, y + 2)`, `w` wide, and the contents at `(x + 2, y + 22)`. The bar and the border are one
colour (`0x5e81ac` for the focused window, `0x3b4252` for the others); the title is drawn on the bar
from `(x + 6, y + 4)` in `0xeceff4`, cut to the bytes that fit left of the close button
(`specs.label`: `(w - 28) / 8` bytes). A window at least 16 wide (`specs.buttons`; every window
that `Fits` is) has two buttons: the **close button**, a 16 × 16 square at `(x + w - 16, y + 4)` in
`0xbf616a` with an `x` glyph at `(x + w - 12, y + 4)` (`specs.on_close`), and the **resize grip**, a
10 × 10 square in the frame colour at `(x + w - 6, y + h + 14)`, the frame's bottom-right corner
over the contents' (`specs.on_grip`). The background is
`0x2e3440`; the pointer is a 6 × 10 black box with a 4 × 8 white inside, its corner at the pointer.

## API

| Item | What it does |
|---|---|
| `Desk::new()` | No windows, the pointer at (512, 384), button up (`specs.start`): `Desk::sized(768)`. |
| `Desk::sized(h)` | The same for a desk area `h` rows high (kept to 64..=768; `specs.start_in`): a maximized window's contents are `MAX_W` (1020) × `h - 24`. |
| `d.retitle(id, title) -> bool` | A new title for window `id` (`specs.retitle_win`); `false` if there is none. |
| `d.open(title, x, y, contents) -> Option<usize>` | A new window on top (so focused), corner kept to its range: `x ≤ MAX_X` (960), `y ≤ MAX_Y` (746). `None` if the contents are narrower than `MIN_W` (60) or the ids ran out. Ids are never reused. |
| `d.close(id) -> bool`, `d.raise(id) -> bool`, `d.move_to(id, x, y) -> bool` | `false` if there is no window `id`. A move keeps the corner to its range. |
| `d.replace(id, contents) -> bool` | New contents (any size from `MIN_W` wide): how a client shows a new picture and how it resizes its window. |
| `d.cycle()` | The bottom window goes on top: the focus chord. |
| `d.tile() -> Vec<(usize, usize, usize)>` | With two windows or more, the top two or three side by side across the screen at `y = 0`; returns `(id, w, h)` for each, the contents size that would fill its column, for its client to answer with `replace`. |
| `d.route(input) -> Vec<(usize, Event)>` | One input; the events for the windows with their ids (below). |
| `d.compose(&mut surface)` | Draws the whole screen on a 1024 × 768 (or any) surface. |
| `d.focus() -> Option<usize>`, `d.focus_id()`, `d.stack()`, `d.pointer_at()` | Reading: the focused id; the windows bottom to top as `(id, x, y)`; the pointer. |
| `changed(&old, &new) -> Vec<Rect>` | Rectangles outside which the screens of `old` and `new` are the same. |
| `repaint(&mut shown, &old, &new) -> Vec<Rect>` | Brings a picture of `old`'s screen up to `new`'s, writing only inside `changed(old, new)`, which it returns (so `/fb` needs only those rectangles written). |
| `patch(&mut dst, &src, &rects)` | Copies `src`'s pixels inside the rectangles onto `dst` (same size). |
| `d.snapshot() -> Desk` | A copy, to compare a later state with. |
| `FocusChord::new()`, `c.feed(scancode) -> bool` | Watches `/kbd`'s scancodes for Alt-Tab (left or right Alt held, Tab pressed; `e0`-prefixed codes are not Tab). |
| `Input::{Key(u8), Cycle, Pointer(x, y, left), Maximize, Tick}`, `Event::{Typed(u8), Clicked(x, y), Closed, Resized(w, h)}`, `Rect { x, y, w, h }`, `Drag`, `Click { id, age }` | |

`route`: `Key(b)` gives `Typed(b)` to the focused window only, and to nothing if there are no
windows. `Cycle` is `cycle()`. `Pointer(x, y, left)` moves the pointer (kept on the 1024 × 768
screen) with the left button's state: a press (down now, up before) raises the topmost window
covering the point, unless the press is on its **close button**: then the window leaves the desk
and gets `Closed` (its client ends; the focus passes to the window below). Otherwise the window is
raised (so focused). On its title bar the press starts a drag, held at the offset where the bar was
grabbed, and is remembered (`Click`); a second press on the same window's bar before two `Tick`s
have passed (`specs.recent`, `tick_click`) is a **double click**: it maximizes or restores the
window, as `Maximize` does, instead of dragging. On the **grip** the press starts a resize; on the
contents the window gets `Clicked` in its own coordinates (from the contents' top-left corner); on
its border nothing more. A move with the button held moves the dragged window (its corner kept to
its range), or, while resizing, gives the window `Resized(w, h)`: the contents size that puts the
frame's corner under the pointer at the offset it was grabbed, kept to `MIN_W..=MAX_W` (60..1020)
wide and `MIN_H..=area - 24` (40..) high (`specs.fit_w`, `fit_h`). The desk does not change the
window's size itself: the client answers with `replace` at the size it can draw. The button up ends
a drag or a resize. `Maximize` acts on the top window: if it is not maximized, its corner goes to
(0, 0), it remembers its corner and size (`restore`) and gets `Resized(MAX_W, area - 24)`; if it is,
its corner goes back and it gets `Resized` to the size it had (`specs.toggle_at`). `Tick` (the
caller's clock, about 200 ms) ages the remembered press. Nothing else gives events: releases and
moves are not delivered to windows.

Differences from the interface in `docs/STAGE5.md`: `compose` and `route` are methods; the focus is
the top window rather than a field; a resize, by the grip or a maximize, is a `Resized` request
that the client answers with `replace` (the client owns the contents' size);
"focus by key" is `Input::Cycle`, which the caller makes from `FocusChord`; the window ids are
`usize`. "A minimum visible area" is `specs.Fits`: `x ≤ 960`, `y ≤ 746` and contents at least 60
wide, so at least the left 64 columns of the frame and the whole title bar (22 rows from the top)
are always on the screen.

## What is proved

The specs are in `specs/` and are meant to be read on their own: `Windows.antt` (geometry, lists of
windows, the invariants' predicates), `Desk.antt` (the state, every operation, `route`, the chord),
`Picture.antt` (the screen) and `Damage.antt`. Lemmas are in `lemmas/`, answers in `proofs/`.
`build //desk:desk` checks every clause with no axioms and nothing unproved.

- **Never panics, terminates**: every function in `src/` (crate `#![total]`).
- **Invariants of `Desk`**, after every operation (including `route` and `snapshot`): `unique` (ids
  unique: `specs.Unique`), `fresh` (every id below `next`, so a new window's id is new: `specs.Every
  (specs.IdBelow next)`), `fit` (every window satisfies `specs.Fits`: the minimum visible area),
  `on_screen` (the pointer is on the screen).
- **Operations against their specs**, each as `(self.new, result) ≡ specs.X self.old …` (clause
  `value`): `new` (`start`), `open` (`open_win`), `close` (`close_win`), `raise` (`raise_win`),
  `move_to` (`move_win`), `replace` (`replace_win`), `cycle` (`cycle_win`), `tile` (`tile_win`),
  `route` (`route`, with `pointer_step`, `press`, `drag_move`, `key_events`), `focus`
  (`focus_of`), `focus_id`, `stack` (`stack_of`), `pointer_at`, `snapshot` (`result ≡ self.now`),
  `FocusChord::new`/`feed` (`chord_start`, `chord_step`: clauses `state`, `chord`).
- **`compose`, pixel by pixel** (clauses `size`, `pixels`): for every point of the surface,
  `at s.new.width s.new.pixels px py ≡ specs.screen_px self.now px py`, where `screen_px` is the
  pointer over `scene_px`: "the topmost window that covers the point decides it (its contents'
  pixel, or the frame colour with the title's glyph, or the close button's or the grip's pixel),
  else the background" (`specs.top_index`, `specs.own_px`: the close button's face where
  `on_close`, the frame colour where `on_grip`, else `body_px`, the frame, title and contents). The
  drawing goes window by window with gfx's operations (`draw_base`, then `draw_buttons`, clauses
  `pixels` against `specs.base_px` and `specs.deco_px`); the lemma `Lemmas.Picture.layers-top` shows
  that painting bottom to top equals the topmost-window rule, and `win-own` that one window's
  drawing is `own_px` where it covers and leaves the rest (from `base-own`, `deco-off`, `deco-on`,
  `deco-grip`, `close-covers`, `grip-covers`).
- **Damage** (`changed`, clause `outside`): for every point not in any returned rectangle,
  `specs.screen_px old.now px py ≡ specs.screen_px new.now px py`. `changed` adds the pointer's box
  at both places if it moved, and compares the windows index by index: none if both are there, show
  the same (`specs.SameWin`, compared byte by byte) and have the focus in both or in neither, else
  the frame rectangle of each. Lemmas `Lemmas.Damage.quiet-screen`, `layers-congr`,
  `layers-beyond`, `win-same`, `off-frame`. This covers a **close**: the closed window's index is
  in `old` and not at that index in `new` (or a window shifted down into it), so its whole frame
  rectangle is returned; outside the returned rectangles, the area the window uncovered shows in
  `new` exactly what `old` showed there, and inside it `repaint` draws what is now on top (the
  window below, or the background).
- **Repaint** (`repaint`): `size`; `kept`: every pixel outside the returned rectangles is unchanged;
  `shows`: if `shown` showed `old`'s screen (`specs.ShowsPx`, every pixel equal to `screen_px`),
  it now shows `new`'s. That is: composing only those rectangles onto the old screen gives the new
  screen. `patch` and `copy_rect` are proved pixel by pixel (`pixels`).

Mutation checks (each made the build fail, then was undone): contents blitted one pixel right; the
title drawn on another background; `focus` returning the bottom window; click coordinates not
translated past the border; a press on a title bar not starting a drag; Alt-Tab accepted after an
`e0` prefix; `clamp_y` (code and spec) keeping any `y` (the `fit` invariant fails); the old pointer
box left out of `changed`; the old window's rectangle pushed twice instead of the new one's; a focus
change treated as no change; one index fewer compared; `repaint` patching nothing; `patch` copying
half of each rectangle; `snapshot` not copying the title. Wave 8 (`tools/rbuild run //desk:desk.dev`, each
reported unproved goals, then restored): a close press giving `Clicked`; a close press keeping the
window, or removing the bottom one; the close button one pixel right; the grip one row short; the
label cut at `(w - 20) / 8`; a restore asking for `h × w`; a maximize forgetting its restore
rectangle; `fit_w`'s minimum 59; `retitle` clearing the title.

### Restated in wave 8 (close button, resize, maximize)

Strengthened or restated, with the reason; every earlier theorem keeps its meaning for windows
without the new state:
- `specs.own_px` and `specs.win_px` now include the close button and the grip (they are drawn);
  the old `own_px` is `body_px`, the old `win_px` body `base_px`, and the old lemma `win-own` is
  `base-own`; `win-own` is now the same statement for the new `own_px`. `win_px` is `unfoldable`
  (not an `abbrev`) so goals stay small; lemmas that need it say `unfolding win_px`.
- `specs.label` cuts the title at `(w - 28) / 8` bytes (was `(w - 8) / 8`), so it never runs under
  the close button; `label-fits` states `≤ w - 28`.
- `specs.press` (and so `route`) has the close, grip and double-click cases; `pointer_step` ends a
  resize on release; `route` has `Maximize` and `Tick`. `DeskState` has `sizing`, `click`,
  `area_h`; windows have `restore`. `specs.start` is `start_in 768` (same values as before for the
  old fields). The invariants are unchanged and proved for every new path (`toggle-every`,
  `toggle-unique`, `every-remove`, `unique-remove`, `title-every`, `title-unique`).
- New clauses: `retitle` (`retitle_win`, invariants), `sized` (`start_in`), `size_move`,
  `toggle_index` (`toggle_at`), `damage::quiet`'s same-focus case.

## What is only tested

- `src/tests.rt` (`build //desk:all` / `test //desk:all`): opening and closing, keys to the focus,
  click raise and coordinates, a title-bar drag, the chord, frame and contents pixels, and
  `repaint` against a full `compose` over a sequence of changes (pointer, press, drag, cycle,
  replace, close, tile); `close_button` (its pixels, a close by press, the focus passing on,
  repaint, the last window closed); `resize_by_the_grip` (the grip's pixel, the sizes asked for,
  the smallest size); `maximize_and_restore`; `double_click_on_the_bar` (two presses a tick apart
  maximize; three ticks apart they don't).
- The demo (`demo/`, proved safe only): its threads, its `/fb` writes of the rectangles, the
  clock, the toys' contents. `tests/all.sh` runs a QEMU session (`demo/session.py`) of keys, a
  click, Alt-Tab, a title-bar drag, a click on the colour pattern, a press on the key echo's close
  button, a resize of the pattern by its grip, F11 (maximize) and a double click on its title bar
  (restore) over QMP, and checks seven screendumps, every pixel, against a separate Python model written from this description (the
  clock against the times the log shows), and the log's frame lines.

## What is not established

- That `/fb` shows `repaint`'s picture: the demo writes the returned rectangles, row by row, from
  the repainted surface; this I/O is tested, not proved.
- How small the rectangles are: a changed window gives its whole frame rectangle (old and new), and
  `repaint` composes the whole screen into a scratch surface each time; only the `/fb` writes are
  partial.
- Window contents are opaque `Surface`s: nothing about what a client draws.
- No keyboard focus other than the chord; releases and pointer moves are not delivered to windows.
- A resize is only asked for: nothing proves that a client answers `Resized` (the window keeps its
  old contents until it does). A double click is timed by the caller's `Tick`s, not by the desk.
- Damage is the general theorem: no smaller rectangle is proved for a close (the whole frame of
  each window at and above the closed index is returned).
