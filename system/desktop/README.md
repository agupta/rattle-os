# desktop: the system as one program

`//desktop:desktop` is a single program for the nucleus: the window system (`desk`) on `/fb`,
`/kbd` and `/mouse`, hosting

- **terminal windows** running the persistent shell of `image` (its journal and commands on
  `/disk`, through `image::host::Shell`, so every command keeps `image`'s disk contracts), each drawn
  through `term::Screen` at 96 × 28 cells at first, and at the window's size after a resize;
- **browser windows**, each a `nav::Session` drawn by `browse::Browser::draw_window` at 1016 × 720
  (with its frame, the desk's full height), all of them on one `stack::Stack` that a network thread
  owns;
- **editor windows** (wave 10): `edit::Editor` at 640 × 448 (80 × 27 cells and its status line),
  drawn at the window's size after a resize; its Save (Ctrl-S) is performed by the main thread
  through the shell's store: the text, then the directory with the name bound, then the root
  (`image::files`);
- **files windows** (wave 10): the root directory's names in order with their sizes, one a row,
  `> ` before the selected one, at 384 × 320 (48 × 20 cells of `term`'s screen);
- **graphical browser windows** (wave 52, F5): a `nav::Session` like a browser window's, with
  the page laid out by `render` at the window's width (fonts: the DejaVu faces of the root
  directory, read by the main thread at start and sent to the network thread) and drawn by
  `nav::Session::gpaint` under `browse::compose`'s chrome (address bar with back button and the
  padlock mark, status line; see `system/browse/README.md`, gweb). `j`/`k` scroll a line,
  Space/`d`/`u` a page; a click on a link or control activates it (`nav::Session::gclick`), on the
  back button goes back, on the address field opens the address line; a click elsewhere on a
  scripted page goes to its listeners. A resize lays the page out again at the new width. Pages
  that are not HTML are drawn in cells inside the viewport. Not done: forward, the pointer-over
  status, scroll memory (gweb has them). Tested by `tests/gweb.py` (its window's contents equal
  `render_demo` at 1016 px plus the chrome model); the bar's key list does not mention F5 (to keep
  `tests/desktop.py`'s dumps unchanged);
- a **top bar** (24 pixel rows): the time of day (UTC) and the keys.

Keys: **F1** opens a terminal, **F2** a browser, **F3** an editor on `notes.txt` (empty if the
root directory has no such name), **F4** a files window, **F5** a graphical browser (wave 52), **F11** maximizes the top window (or restores
it), **Alt-Tab** gives the focus to the next window, **Esc** stops the focused browser's load,
**PageUp** / **PageDown** move the focused terminal's view a screenful back through the lines
that scrolled off its top (`term::History`, the last 1000) or forward again (logged as
`desktop: terminal N view K lines back`); any key typed to that terminal brings the view back to
the bottom; everything else typed goes to the focused window. The pointer raises a window, drags it by its
title bar, resizes it by the grip at its bottom-right corner, maximizes or restores it by a double
click on its title bar, closes it by the red button at the right of its title bar, and clicks go to
the window's program (a click on a browser's link follows it). A browser window's title is its
page's title (the first line of the page, else its address). Closing a terminal ends its line
editor and screen and syncs the shell's disk (`desktop: closed terminal N (disk synced)`); closing
a browser drops its session in the network thread, with any connection its load held. With every
window closed the bar, F1 and F2 still work. The serial console types to the first terminal. `halt`
in any terminal ends the shell (the disk is synced); the windows stay.

In an editor the arrows, Home, End, Backspace, Enter and printable keys edit (`system/edit`), and
Ctrl-S saves: `desktop: saved NAME, root HEX` in the log, the status line's `[+]` gone, and every
files window listed again. In a files window Up/Down select, Enter opens the name selected (a
`.doc` or `.html` name in a new browser at the `store:` address of its object, any other in a new
editor), Delete unbinds it (a new directory and root; the object stays). In a terminal, besides
the shell's commands: `edit NAME` opens an editor on NAME; `ls` prints the root directory's names,
one a line; `cat NAME` prints the file (or `not found`); `save NAME TEXT` stores the rest of the
line as NAME (`saved NAME`).

```
make build/desktop.elf
make run INIT=build/desktop.elf SCREEN=gtk          # or SCREEN=vnc=:1
```

(`make run` gives it `build/disk.img`, 64 MiB, created blank if missing, and QEMU's user network:
`http://10.0.2.2:PORT/...` reaches a server on the host.)

## How it is put together

| File | What it holds |
|---|---|
| `src/apps.rt` | The table from window ids to programs (`Prog::Terminal(Term)` or `Prog::Browser(session)`), what an event routed to a window does to its program and what it asks of the rest (`Effect::Echo`, `Line`, `ToWeb`), the shell's text put on a terminal, and a terminal's picture. Pure. |
| `src/picture.rt` | The top bar's picture. Pure. |
| `src/worker.rt` | The network thread: every browser session, the shared stack, the trust anchors and the `store:` objects the main thread sends it (since wave 16 it holds no copy of the store), random values and the time given by the main thread. It makes no system call. |
| `src/main.rt` | The threads and the main loop. |

Threads: keyboard (scancodes through `term::Keymap`, `desk::FocusChord`, raw codes for Esc, F1,
F2), mouse (`browse::MouseDecoder`), ticker (200 ms), serial console (`Shell::read_console`), the
`/net` reader (frames straight to the network thread) and the network thread. The **main thread**
is the only one that writes `/fb`, `/net` and `/disk`: it routes each input with `Desk::route`,
gives each event to the program of its window (`Apps::deliver`), runs the lines a terminal finishes
(`Shell::line`), sends the browser inputs, the time, random values, the store's trust anchors (after
each command that changed it) and each object a `store:` load asks for to the network thread, writes the frames the network thread sends back
(`send_frames`), puts its pictures in their windows (`Desk::replace`), and after each batch writes
only the rectangles `desk::repaint` returns (rows shifted 24 down, below the bar) and the bar when
its text changed. It never waits on the network thread: messages to it go through `try_send` and a
queue of its own, so a TLS handshake there never holds up the pointer, the keys or the terminals.

The network thread runs one fetch at a time: a load asked while another is under way waits (its
window says `loading`) and starts, on a new stack, when the other ends. So every output of the stack
belongs to the fetch under way, and each fetch has a fresh stack's connections, as `browse/web`.
Session n's resolver port is 40053 + n.

Sizes: `term::Screen::new` takes the size, so a terminal opens at 96 × 28 cells; on `Resized(w, h)`
it gets a new screen of `w / 8` × `h / 16` cells (1 to 128 × 48) that takes its transcript again (the
text put on its screen, at most the last 8192 bytes once it passed 16384), so the text is laid out
at the new width, and its window gets the picture of that size; `term::Screen::draw` (an
addition, with its contract) draws it on a surface of any size. A browser opens with
`browse::Browser::new_at(window_columns(1016), window_rows(720), …)`, its page laid out at 125
columns by 41 rows: `window_columns w = (w - 16) / 8` and `window_rows h = (h - 56) / 16` are the
cells between the window's left and right margins and between the address bar and the status line.
`browse::Browser::draw_window` draws it for a window of any size, the status line along the bottom.
A resized browser window is told its new size (`ToWeb::Resize`); the network thread calls
`nav::Session::resize(window_columns(w), window_rows(h))` (clamped by `browse` to 3..126 × 1..44),
which lays the page out again at the new width (`browse::Browser::resize`: the top line stays in
the block it was in, the selected link stays selected), logs `desktop: web n: laid out at C x R`,
and draws it again at the new size. Pages in the history are laid out again when `b` brings them
back. (Wave 47, wirecss) Pages are converted from HTML at the window's columns (nav's
`shown_for_c`, `restyled_i`), so a sheet's `@media (max-width: …)` sees the window's width; when
`resize` changes the columns of a window showing an HTML page, nav converts it again at the new
columns (`nav::Session::resize` returns true, its `relaid` clause) and the thread also logs
`desktop: web n: converted again at C columns`. Browser windows open at (0, 0) and fill the desk;
terminals open at (120, 80), each next one 32 pixels further.

## What is proved

The crate builds under `tools/rbuild build //desktop` with no axioms, `unsafe` or unproved items.

- **The program table** (`specs/Apps.antt`, proofs in `proofs/Apps.antt`):
  - `Apps::deliver(id, ev)`, clause `only`: `OnlyAt old new id`: the table has as many entries, every
    entry of another window is exactly as it was, every entry keeps its id. Clause `delivered`:
    `Delivered`: with no entry for `id` nothing changes and there are no effects; otherwise the entry
    of `id` goes from `e` to `e'` with `ProgSteps e.prog ev e'.prog fx`: a byte typed to a terminal
    steps its line editor exactly as `shell`'s `edit` does, puts the echo on its grid by `gfx`'s
    `put`, keeps its colours, and asks to echo it and run the finished line, if any (`TermKey`); a
    click on a terminal changes nothing; a byte or a click on a browser changes nothing here and
    becomes exactly `ToWeb(n, Key b)` / `ToWeb(n, Mouse x y true)` for its session. Wave 8 adds:
    `Closed` changes nothing in the table (the main loop then removes the entry and ends the
    program); `Resized w h` on a terminal is `TermResized`: its grid is exactly `foldl put
    (blank_grid w h) log` (a blank grid of `cols_for w` × `rows_for h` that took the transcript),
    with its editor, transcript and colours kept; on a browser it changes nothing and becomes
    exactly `WebSize n w h`. `TermKey` and `ProgFed` now also say what the transcript becomes:
    `keep (log ++ bytes)` (`specs.keep`: the last `log_max` bytes once past twice that).
    Wave 9 (scrollback) adds conjuncts, nothing taken away: `TermKey` and `ProgFed` say the
    history takes the lines the bytes scroll off (`(grid, history.lines)` is `term`'s
    `foldl record_step` of the bytes), `TermKey` that the view is at the bottom after a key
    (`history.offset ≡ 0`), `ProgFed` that the shell's output leaves the offset; `TermResized`
    that the history is made again from the transcript, the view at the bottom.
  - `Apps::page(id, up)` (wave 9): `only` as above, and `Paged`: on a terminal (`TermPaged`) the
    view's offset becomes `min (offset + rows) (length history)` for PageUp and `offset - rows`
    for PageDown (rows: its grid's), and nothing else of the terminal changes; a browser does not
    change.
  - `Apps::remove(id)`, clause `gone`: with no entry for `id` nothing changes; otherwise exactly the
    first entry of `id` is taken out, the others kept in order.
  - `Apps::feed(id, bytes)`: `only` as above, and `Fed`: the terminal's grid takes exactly the bytes.
  - `Apps::picture(id)` and `show_terminal(d, apps, id)`: a terminal's picture is a surface of
    8 × cols by 16 × rows pixels, every pixel `term`'s `view_px` of its history and grid
    (`TermPicture`): with the view at the bottom that is `screen_px` of the grid, as before wave 9
    (restated: before, it was `screen_px` always; the view is at the bottom unless PageUp was
    pressed since the terminal's last key or resize); k lines back, the transcript's lines k back
    with no cursor. And
    when `show_terminal` answers true the desk is `desk`'s `replace_win` of window `id` with that
    picture (so the window shows that terminal's screen).
- **Editor and files windows** (wave 10; `specs/Programs.antt`, `specs/Apps.antt`,
  `specs/Pictures.antt`; proofs in `proofs/Programs.antt`, `proofs/Apps.antt`):
  - `ProgSteps` gains two cases. A byte typed to an editor is `EdKey`: the editor becomes exactly
    `edit`'s `step` of `byte_key b` (10 Enter, 8 Backspace, else the character), the window's size
    kept, and the effects are exactly `save_fx (save_of …)`: a `SaveFile(name, text)` when the
    editor's step hands back a save, none otherwise. `Resized w h` on an editor is `EdResized`: the
    editor becomes `edit`'s `resized e (h/16 - 1) (w/8)` (new `Editor::resize`), size `w × h`. A
    byte typed to a files window is `FilesTyped`: Enter (10) is exactly `OpenFile` of the name
    selected (none on an empty list), anything else nothing; a click selects the row under it
    (`FilesClicked`); `Resized` is `files_resized` (the selection kept in view, `follow`).
  - `Apps::special(id, k)` (arrows, Home, End, Ctrl-S, Delete): `only`, and `Specialed`
    (`ProgSpecial`): to an editor, `step` of the key with `save_fx` as above; to a files window,
    Up/Down move the selection (kept in view), Delete is exactly `Unbind` of the name selected;
    terminals and browsers do not change and ask nothing.
  - `Apps::saved(id)` (`SavedAt`, `ProgSaved`): an editor is marked clean (`edit`'s `saved`), nothing
    else changes. `Apps::list(id, l)` (`ListedAt`, `ProgListed`): a files window takes the list,
    its selection clamped and kept in view (`relisted`), nothing else changes. Both with `only`.
  - Pictures: `EdPicture`: an editor's picture is `w × h`, every pixel `edit`'s `edit_px`.
    `FilesPicture`: a files window's picture is `w × h`, every pixel `term`'s `screen_px` of
    `foldl put (blank_grid w h) (files_text f)` in the files colours, where `files_text` is the
    rows shown (from `top`, at most `min(max(h/16, 1), 48)`), each `"> "` or two spaces, the name,
    two spaces, the size in decimal (`image`'s `decimal`), joined by CR LF (`apps-files_text`,
    `piece`, `row_text`, `marker` prove the text, `files_picture` the pixels).
  - The main thread's store changes (`src/main.rt`): `save_file(shell, name, text)`, clause `saved`
    (since wave 16 its `io` clause, `image::files::save_current`'s): when it answers true, for every
    store `s` the index described on the disk (with every read right), the disk after holds the
    journal after with the store `save_store s name text (current_dir s)` (`specs.LazyAfter`; the
    root directory read from the disk, then `image::files::save`: the text put, the directory with
    the name bound put, the root set). `unbind_file(shell, name)`: when true, the same with
    `dir_store s (unbind (current_dir s) name)`. `ls` and `cat NAME` are `image::files::ls` / `cat`
    (`LazyDid` of `Ls` / `Cat name`: the root directory and the file read from the disk, then
    exactly one message of the shell, `ls_text` / `cat_text` of the store or a message if a read
    failed, the journal untouched). Restated in wave 16 because the store is no longer a field of
    the journal; the old clauses are inside the wrappers word for word (`system/image/README.md`,
    "The desktop's store on the disk").
- **The bar** (`specs/Pictures.antt`, `proofs/Pictures.antt`): `bar_picture(text)` is 1024 × 24, every
  pixel `gfx`'s `text_px 8 4 text` on the bar's colour (`BarPicture`).
- **`/net`** (`specs/Io.antt`, as `browse/web`): `send_frames(net, frames)` writes each non-empty
  frame with one `write`, in order, and makes no other call (`SentFrames`, proved in
  `proofs/Lib.antt` with the lemmas of `proofs/Io.antt`). The network thread's frames come from
  `worker::stack_turn` (clause `frames`: exactly the frames `Stack::step` emitted, stack's
  `Emitted`) and `worker::fetch_turn` (exactly the frames of the steps the fetch decided, nav's
  `StackRan`).
- **The shell's commands**: `image::host::Shell::line` (in `image`, built here as `//imagelib:image`)
  carries `image`'s `Handled` contract for each line, since wave 16 as `LazyHandled`: for every store
  the index describes on the disk, every system call it makes, the disk after them holding the
  journal after, and the store as the command says (see `system/image/README.md`).
- **The screen pieces it uses**: `desk`'s contracts (routing, focus, composing, `repaint`), and the
  two sized draws above.
- **The page title**: `worker::page_title(b)`: exactly the first laid-out line's prefix and text
  of the page, else the page's address (`specs.title_of`). Wave 14: a window's title is nav's
  `Session::page_title` (`title_for` of the response the page shown came from: an HTML page's
  `<title>`) when that is not empty, else `page_title(b)`. Not proved; tests/desktop.py covers only
  the fallback (its pages are .doc), the HTML-title case is untested.
- **Images (wave 14, only tested)**: after a page is shown from a response, the worker fetches its
  images (`nav`'s `images_begin`, `image_next`, `image_step`), one fetch at a time across all
  windows (`active` counts image fetches too; a page load waiting goes first, `start_next`), each
  on a new stack; a picture that arrives redraws the window. Leaving the page (a new load, back,
  closing the window) drops the image queue and closes the fetch under way. Log lines
  `desktop: web N: image fetch|got|failed URL`.
- **The request**: `fetch` sends `User-Agent: rattle-os` with each request; `fetch`'s `request` spec
  and its `InputOk` clause name the header, and `wire::write_request`'s theorem is unchanged.

Mutation checks (each made the build fail, then restored): a browser click sent as `Mouse(y, x)`
(`apps-step_prog`); `deliver` stepping the entry before the one found; a terminal's screen fed `x`
instead of the echo (`apps-term_key`); the bar's text one row lower; `stack_turn` dropping its last
frame; `fetch_turn` adding an empty frame; `send_frames` skipping every other frame; the
User-Agent value changed (`fetch`'s `machine-user_agent`); `Screen::draw`'s cursor a row higher;
`draw_window`'s status line a row lower; `run_command_shown` answering `Some(5)` for a full disk.
Wave 10 (`tools/rbuild build //desktop` or `//edit`, each failing, then restored): the selected
row's marker `*` instead of `>` (`apps-marker`); `SaveFile(text, name)` (`apps-save_fx`); Enter in a
files window tested as 13 (`apps-files_typed`); `unbind_file` unbinding another name
(`unbind_file`); `Editor::resize` swapping rows and columns (`editor-impl-Editor-resize`).
Wave 8 (`tools/rbuild run //desktop:desktop.dev`, each reported unproved goals, then restored): a
resized terminal not fed its transcript; columns and rows swapped on a resize; the transcript cut
one byte too many; a browser told `h × w`; `Apps::remove` keeping the entry; `page_title` taking a
one-byte first line for empty. Wave 9 (`tools/rbuild build //desktop`, each failing, then
restored): a key typed to a terminal not bringing its view to the bottom (`term_key`'s `TermKey`);
PageUp moving the view `rows + 1` lines (`page_prog`'s `TermPaged`); a terminal's picture drawn by
`Screen::draw` instead of `History::draw` (`term_picture`'s `TermPicture`).

## What is only tested

`tests/desktop.py` (in `make test`): three boots on one blank disk, driven over QMP, with this
script's DNS answers and `tests/web.py`'s site served on the host. The first boot: `put "hello
desktop"` in the terminal; Alt-Tab; the browser opens `store:` of the new object, then
`http://www.web.test:8092/index.doc` by address, then a link by a click; Alt-Tab; the terminal
dragged by its title bar; F1 and `get` of the object in the new terminal; F2; F11 maximizes the
new browser and a double click on its title bar restores it; the second terminal resized by its
grip (its text laid out again at the new width); the second browser made narrower by its grip (75
x 22 cells: its page laid out again), scrolled six lines and a link selected, then narrower again
(43 x 22: the same block on top, the link still selected); close buttons close the second browser and the
second terminal (`closed … (disk synced)` in the log); the first terminal made small by its grip
(21 x 6 cells, so two lines scroll off), PageUp (its view two lines back, dumped), PageDown,
PageUp again; `halt` (the key brings the view back to the bottom); the first terminal and the first
browser closed, leaving the bar alone; F1, `get`, F2 still work. Browser windows' titles are their
pages' first lines. The second boot: the banner counts the object, and the browser opens it by
`store:` again; F3 opens an editor on `notes.txt` (0 bytes), `hello`, Enter, `world` typed, Ctrl-S
saves it (the root logged is the hash of the directory the model prints; the store has 3 objects);
F4 lists it (`> notes.txt  11`); Enter opens it in a second editor. The third boot: the banner
counts 3 objects and names that root; F4 and Enter open `notes.txt` with its 11 bytes; in the
terminal `ls`, `cat notes.txt`, `save b.txt hi there` (the files window lists both); Down and Delete
in the files window unbind `notes.txt`; `ls` shows `b.txt`, `cat notes.txt` says `not found`.
Twenty-seven screendumps,
every pixel below the bar equal to a model written in the test from the READMEs (desk, browse, term,
shell, edit: the edit demo's model drawn at 640 × 448, names' encoding for the directory), and the bar showing a time near the dump's; a frame line after each step as the model says;
the server's requests exactly `GET … Host: … User-Agent: rattle-os`; only A queries for the test name.

## What is not established

- The main loop, the threads and the channels are proved safe only (no panics, no overflow): that
  the frames written to `/net` are those the network thread computed (they pass through a channel
  with no functional contract), that each window's picture is its program's latest, that the bar's
  text is the time, and that the desk shown is the desk after the batch are tested, not proved.
- The network thread's message handling (one fetch at a time, outputs to the fetch under way, a new
  stack per fetch) is code, not a theorem; `nav`'s and `stack`'s contracts hold for each step.
- The shell's writes to `/disk` and the main thread's writes to `/fb` and `/net` are separate
  system calls: no theorem says they never touch each other's descriptors (`image`'s `Apart` clause
  is stated for its own display, which this program does not use: `Shell` runs with no display).
- A browser window's secure mark and loading line are drawn over `draw_window`'s picture without a
  contract (as `browse/web` does).
- What a close does beyond the table (syncing the disk, telling the network thread) and that a
  resize's picture reaches the window are main-loop code, tested, not proved.
- That the network thread passes `window_columns`/`window_rows` of the size it was told to
  `Session::resize` is code, tested (the log line and the pictures), not a theorem; what
  `Session::resize` does to the browser is `nav`'s and `browse`'s contracts.
- That PageUp/PageDown reach `Apps::page` for the focused window (the keyboard thread's scancode
  test, the main loop) is code, tested in QEMU, not proved. PageUp/PageDown on a browser do nothing.
- A terminal's history is made again from its transcript on a resize, and the transcript keeps
  only its last 8192 to 16384 bytes, so after a resize the history holds only what that text
  scrolls off.
- Wave 10: that the keyboard thread turns E0-prefixed arrows/Home/End/Delete and Ctrl-S into
  `Special` messages, that F3/F4 open the windows, that a `SaveFile` effect reaches `save_file` and
  its success `Apps::saved` and a relist of every files window, that `OpenFile` opens a browser at
  `store:HEX` for `.doc`/`.html` (by typing `g`, the address and Enter to the new session) or an
  editor otherwise, and the parsing of `edit NAME`, `ls`, `cat NAME`, `save NAME TEXT` lines are
  main-loop code, tested in QEMU, not proved. `save` from a terminal and from an editor run the
  same `save_file`. Files windows are not told about a store change made by the serial console's
  terminal lines other than through `store_changed` (every path that changes the store calls it).
- The save is not one disk-level theorem: each of its three commands has `image`'s disk clause
  (`Shell::command`), and `image`'s `save-chain` joins what the four possible stores open, but
  the disk is not carried through the three commands in one statement (see `system/image/README.md`).

## The store on the disk (wave 16, `deskstore`)

The desktop no longer holds the store in memory: `image::host::Shell` is on the lazy journal (only
the index, 48 bytes an object, is in memory) and every object is read from `/disk` when needed.

- Terminals: `Shell::line` (`main.rt`'s `handle_line`, with a window display whose painted bytes go
  to the terminal). `ls`, `cat NAME`, `save NAME TEXT` typed in a terminal still go through the
  desktop's own `names_request` and `image::files` (`ls`, `cat`, `save_current`), as before.
- The files window: the names from the root directory read from the disk (`Shell::current_dir`),
  the sizes from the index (`Shell::size_of`), no object read; a read failure is logged and the
  window not opened (or not relisted).
- The editor: `Shell::open_file` (read from the disk; on a failed read the editor is not opened, so
  an empty buffer can't be saved over the file); Save is `save_current`.
- `store:` pages: the network thread holds no store. A `store:HASH` load (`nav`'s
  `Session::input_wait`) waits for its object; the worker sends `Message::Fetch(session, hash)` to the
  main thread, which reads the object from the disk (`Shell::fetch`, the disk-owning thread) and
  answers `ToWeb::Object(session, hash, object)`; `Session::store_arrived` shows it only if it
  hashes to the hash asked (`nav`'s clause `arrived`, proved), else "Not in the store".
- Trust anchors: the main thread looks at each object of the index once (only those added since,
  after a change), reads those of at most 64 KiB, and sends the certificates of those that start
  with `rattle-os trust anchor` (`ToWeb::Anchors`), so a disk of big files is not read through at
  boot. The log line is the same as before.

Tested by `tests/desktop.py` and `tests/web.py` (unchanged, they pass) and by hand on a disk larger
than memory (`system/image/README.md`, "Measured (wave 16)"). Not proved: the message protocol
between the threads (that every `Fetch` is answered), as the rest of the threads.


## Forms (wave 17)

A browser window's `f` opens nav's forms panel (`nav::formview`) over the lower half of the
window, as in `browse/web`; the worker routes the window's keys to it while it is open, and a
submission becomes the window's load (`nav::Session::submit`), started by `start_next` like any
other. Proved: safe only (no panics, the tab index checked after each call that may change the
tabs). The panel is not tested on QEMU here (`tests/forms.py` drives it in `browse/web`).

Wave 19 (forms2): a page's controls are in the page (browse README, "Form controls in the page");
Enter in a text field or on a submit button submits through `nav::Session::input_wait`
(`Effect::Submit`), logged `desktop: web N: submit METHOD URL` (or `form refused`); `f` while
typing into a control is typed, not the panel; Esc with nothing loading stops typing. Tested by
`tests/desktop.py` (third boot: a text field typed into and submitted, two dumps compared with the
model).

## Scripts (wave 29)

The web worker calls nav's `scripts_begin` when a browser window's page has been shown (logged
`desktop: web N: scripted URL (first line)`), `script_tick` for every window each tick with a
clock of 200 ms a tick (the worker gets the RTC only in seconds), and logs each window's script
lines as `desktop: web N: console: LINE`. tests/desktop.py's third boot opens tests/web.py's
`/script.html` in a browser window and presses its button (dumps desktop3-j, -k, pixel-checked).

## One profile for all browser windows (wave 36, persist)

- **Who owns what.** The network thread (`worker.rt`) owns the browsers' one cookie jar and one
  profile (nav's `Persist`). It lends both to the session it is about to step (an input, a fetch
  or image step, a `store:` object, a script tick, a bookmark): `Web::hold`, which first takes
  them back from the session that had them (`Web::release`), with nav's `Session::share_with`
  (clauses `traded`, `kept`, `shared`: the session's fetches under way then hold copies of the
  jar it got, so `JarShared` holds as for one session, the model being wave 19's one jar for a
  page and an image fetch). So every window's Set-Cookie headers, pages shown and bookmarks go
  into the same jar and profile, and the next step of any window sees them: a cookie at once,
  the history and bookmarks the next time a window opens `about:history`/`about:bookmarks`
  (those pages are built when loaded).
- **The file.** The main thread owns the disk. At start it reads `browser.profile` from the root
  directory (`Shell::open_file`) and sends it to the network thread (`ToWeb::Profile`), which
  decodes it (`desktop: web: profile: V visits, B bookmarks, C cookies`; one that does not
  decode: logged, empty, the file kept). When the profile changed (`Persist::save_bytes`), at
  most every 5 s and when a browser window closes, the network thread sends the new file
  (`Message::Profile`) and the main thread saves it as an editor's Ctrl-S does (`save_file`,
  its `LazyAfter` clause about the journal), logged `desktop: profile saved N bytes` and
  `desktop: saved browser.profile, root …`.
- **Only where the file is.** The desktop saves the profile only if the root directory had
  `browser.profile` at start (from browse/web on the same disk, or made by hand); otherwise the
  profile lives in memory only (`desktop: web: no profile file; the profile is not saved`). The
  browser does not add a file to the user's store on its own; it also keeps tests/desktop.py's
  store contents as they were.
- `m` in a browser window toggles the bookmark (`desktop: web N: bookmark added|removed URL`).
  The address-line completion (Tab) of browse/web is not in the desktop (Tab is not a key the
  desktop passes to windows).

Only tested: tests/deskpersist.py (two windows: the second window's `about:history` lists the
first window's visit and its request carries the first window's cookies; `q` closes it and the
profile is saved; at the next boot it is loaded with 3 visits, 1 bookmark and only the
persistent cookie, which `about:bookmarks`' link then sends; all four requests checked byte for
byte). tests/desktop.py still passes (its disk has no profile file). Not established: that the
network thread lends the jar and profile before every step (the routing carries no clause), the
order of the saves relative to other store changes, and a save lost if the main thread's write
fails (the network thread counts it written).


## The window's columns for pages (wave 47, wirecss item 3)

`Web::resize` keeps `nav::Session::resize`'s result and logs "converted again" when it is true
(the worker's only change; `worker-impl-Web-resize` proved, in bounds). What the page shows
after a resize is nav's `relaid` clause (nav README, "The browser's columns"). Only tested:
tests/desktop.py's third boot ends with /media.html (`@media (max-width: 700px)` rules) at 125
columns, then its window made narrower by its grip to 62 columns: the narrow rules apply (dumps
desktop3-l, -m, pixel-checked against html's model at the window's columns; the five resize steps
of the drag each log "converted again", which the model predicts). Not established: nothing
states that the worker passes the window's real columns (it calls `window_columns(w)` as before).

## The wheel (wave 67, interact)

The desktop's mouse thread reads the nucleus's wheel byte (`MouseDecoder::wheel`) and sends the
focused browser window `ToWeb::Wheel(n, down, steps)`: a graphical window first fires the page's
`wheel` event (`Session::script_wheel`; a canceled one does not scroll), then scrolls 48 px a step
(clamped to the page); a cell window moves three lines a step. Only by reading and building: the
desktop rig (tests/desktop.py) does not turn the wheel. Not done for the desktop's F5 window in
wave 67 (gweb only): element state, the scroll bars and scrolling keys, selection and the
clipboard, find in page, tabs.

## Page scripts' input events (wave 57)

In an F5 graphical browser window, a key byte is first a key event for the page
(`Session::script_key`, keydown then keyup; a canceled keydown is not the browser's), a click is
`script_move`, `script_down`, `script_up` and the click, then `script_clicked`; each tick the view
goes to the page (`script_view`) and a scroll it asked for comes back (`script_take_scroll`); each
layout gives the page its geometry (`script_geometry`); after `script_net`, `script_history`;
`ScriptAsk::Submit(j)` submits the form. Only tested: tests/desktop.py (unchanged, passing).
Not established: the window has no keyup timing of its own (keyup follows keydown at once), no
mousemove without a click (the desk sends clicks to windows).

## Base URL, refresh, icon, SVG, render's paint and hit test (wave 62, tree)

Only tested (the window tests of tests/gweb.py and tests/desktop.py), nothing new proved here:
the graphical window draws the page's icon (`Session::icon`, 16 × 16) at the right end of the
address field after `browse::compose` (whose proved clauses are unchanged: the icon is drawn over
the frame they describe); each tick calls `Session::refresh_due` after the script turn and loads
a due meta refresh with `script_go`, as a script's `location` would. Hit tests and the focus
ring come from render (`node_at_s`, `paint_page_f`) through nav's `node_under`/`gclick`/`gpaint`.
Not established: no pixel check of the icon or of a refresh in the desktop (gweb's step 5d checks
both in gweb).

## Subresources of real pages in a graphical window (wave 72, hn)

Two fixes in the network thread (`src/worker.rt`), found loading https://news.ycombinator.com/ in
an F5 window, where the page came but its script and pictures failed and the page stayed
unstyled until a later layout:

- `start_image` starts a subresource fetch (sheet, script, picture) only when the session and the
  pool have `ENTROPY` random values between them; otherwise it asks the main thread for more
  (`want`) and the fetch starts when they arrive. Before, each fetch took the pool's values and
  nothing asked for more, so every other fetch started with none and failed at once, without a
  single packet.
- Ticks that queued up in a row while the thread was busy (laying out a large page takes the
  guest many seconds) are handled as one (`serve`), so a fetch under way does not see its DNS
  retries and its deadline pass all at once.

Only tested: the saved page served by a local test server (all five subresources requested, the
page styled), then one load of the real page in a 658 px window beside a terminal and a files
window (page, script, sheet and pictures fetched over TLS; padlock shown). Nothing new is proved.
