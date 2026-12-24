# desktop: the system as one program

`//desktop:desktop` is a single program for the nucleus: the window system (`desk`) on `/fb`,
`/kbd` and `/mouse`, hosting

- **terminal windows** running the persistent shell of `image` (its journal and commands on
  `/disk`, through `image::host::Shell`, so every command keeps `image`'s disk contracts), each drawn
  through `term::Screen` at 96 × 28 cells;
- **browser windows**, each a `nav::Session` drawn by `browse::Browser::draw_window` at 1016 × 720
  (with its frame, the desk's full height), all of them on one `stack::Stack` that a network thread
  owns;
- a **top bar** (24 pixel rows): the time of day (UTC) and the keys.

Keys: **F1** opens a terminal, **F2** a browser, **Alt-Tab** gives the focus to the next window,
**Esc** stops the focused browser's load; everything else typed goes to the focused window. The
pointer raises a window, drags it by its title bar, and clicks go to the window's program (a click
on a browser's link follows it). The serial console types to the first terminal. `halt` in any
terminal ends the shell (the disk is synced); the windows stay.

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
| `src/worker.rt` | The network thread: every browser session, the shared stack, a copy of the store (for `store:` addresses and trust anchors), random values and the time given by the main thread. It makes no system call. |
| `src/main.rt` | The threads and the main loop. |

Threads: keyboard (scancodes through `term::Keymap`, `desk::FocusChord`, raw codes for Esc, F1,
F2), mouse (`browse::MouseDecoder`), ticker (200 ms), serial console (`Shell::read_console`), the
`/net` reader (frames straight to the network thread) and the network thread. The **main thread**
is the only one that writes `/fb`, `/net` and `/disk`: it routes each input with `Desk::route`,
gives each event to the program of its window (`Apps::deliver`), runs the lines a terminal finishes
(`Shell::line`), sends the browser inputs, the time, random values and the store's log (after each
command that changed it) to the network thread, writes the frames the network thread sends back
(`send_frames`), puts its pictures in their windows (`Desk::replace`), and after each batch writes
only the rectangles `desk::repaint` returns (rows shifted 24 down, below the bar) and the bar when
its text changed. It never waits on the network thread: messages to it go through `try_send` and a
queue of its own, so a TLS handshake there never holds up the pointer, the keys or the terminals.

The network thread runs one fetch at a time: a load asked while another is under way waits (its
window says `loading`) and starts, on a new stack, when the other ends. So every output of the stack
belongs to the fetch under way, and each fetch has a fresh stack's connections, as `browse/web`.
Session n's resolver port is 40053 + n.

Sizes: `term::Screen::new` takes the size, so a terminal is 96 × 28 cells; `term::Screen::draw` (an
addition, with its contract) draws it on a surface of any size. The browser's layout is 126 columns
by 44 rows; `browse::Browser::draw_window` (an addition, with its contract) draws it for a window of
any height, the status line along the bottom: in the 720-row window the last three rows of the page
are behind the status line (j/d scroll to them). Browser windows open at (0, 0) and fill the desk;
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
    becomes exactly `ToWeb(n, Key b)` / `ToWeb(n, Mouse x y true)` for its session.
  - `Apps::feed(id, bytes)`: `only` as above, and `Fed`: the terminal's grid takes exactly the bytes.
  - `Apps::picture(id)` and `show_terminal(d, apps, id)`: a terminal's picture is a surface of
    8 × cols by 16 × rows pixels, every pixel `term`'s `screen_px` of its grid (`TermPicture`), and
    when `show_terminal` answers true the desk is `desk`'s `replace_win` of window `id` with that
    picture (so the window shows that terminal's screen).
- **The bar** (`specs/Pictures.antt`, `proofs/Pictures.antt`): `bar_picture(text)` is 1024 × 24, every
  pixel `gfx`'s `text_px 8 4 text` on the bar's colour (`BarPicture`).
- **`/net`** (`specs/Io.antt`, as `browse/web`): `send_frames(net, frames)` writes each non-empty
  frame with one `write`, in order, and makes no other call (`SentFrames`, proved in
  `proofs/Lib.antt` with the lemmas of `proofs/Io.antt`). The network thread's frames come from
  `worker::stack_turn` (clause `frames`: exactly the frames `Stack::step` emitted, stack's
  `Emitted`) and `worker::fetch_turn` (exactly the frames of the steps the fetch decided, nav's
  `StackRan`).
- **The shell's commands**: `image::host::Shell::line` (in `image`, built here as `//imagelib:image`)
  carries `image`'s `Handled` contract for each line: every system call it makes, the disk after
  them as the journal says, and the store as the command says (see `system/image/README.md`).
- **The screen pieces it uses**: `desk`'s contracts (routing, focus, composing, `repaint`), and the
  two sized draws above.
- **The request**: `fetch` sends `User-Agent: rattle-os` with each request; `fetch`'s `request` spec
  and its `InputOk` clause name the header, and `wire::write_request`'s theorem is unchanged.

Mutation checks (each made the build fail, then restored): a browser click sent as `Mouse(y, x)`
(`apps-step_prog`); `deliver` stepping the entry before the one found; a terminal's screen fed `x`
instead of the echo (`apps-term_key`); the bar's text one row lower; `stack_turn` dropping its last
frame; `fetch_turn` adding an empty frame; `send_frames` skipping every other frame; the
User-Agent value changed (`fetch`'s `machine-user_agent`); `Screen::draw`'s cursor a row higher;
`draw_window`'s status line a row lower; `run_command_shown` answering `Some(5)` for a full disk.

## What is only tested

`tests/desktop.py` (in `make test`): two boots on one blank disk, driven over QMP, with this
script's DNS answers and `tests/web.py`'s site served on the host. The first boot: `put "hello
desktop"` in the terminal; Alt-Tab; the browser opens `store:` of the new object, then
`http://www.web.test:8092/index.doc` by address, then a link by a click; Alt-Tab; the terminal
dragged by its title bar; F1 and `get` of the object in the new terminal; F2; `halt`. The second
boot: the banner counts the object, and the browser opens it by `store:` again. Eight screendumps,
every pixel below the bar equal to a model written in the test from the READMEs (desk, browse, term,
shell), and the bar showing a time near the dump's; a frame line after each step as the model says;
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
- Closing a window (other than a browser's `q`), resizing, and scrolling a terminal's history are
  not there.
