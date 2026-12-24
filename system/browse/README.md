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
    pub fn new(target: Vec<u8>, bytes: Vec<u8>) -> Browser      // showing `bytes` as `target`
    pub fn step(&mut self, input: Input) -> Vec<Effect>
    pub fn draw(&self, s: &mut Surface)                         // the whole 1024 × 768 screen
    pub fn status(&self) -> Vec<u8>                             // the status line's text
    pub fn arrive(&mut self, asked: &[u8], shown: Vec<u8>, bytes: Vec<u8>) -> Vec<Effect>
                                                    // the answer for `asked`, shown as `shown`
    pub fn cancel(&mut self)                        // stop waiting for the pending target
    pub fn pending(&self) -> Option<&[u8]>
    // readers: target, view (a doc::View), selected, editing, address, missing,
    // line_target(i), line_bytes(i), pointer, depth (the history's length)
}
impl MouseDecoder {
    pub fn new() -> MouseDecoder                                // pointer at (512, 384)
    pub fn feed(&mut self, byte: u8) -> Option<(usize, usize, bool)>
    pub fn position(&self) -> (usize, usize)
    pub fn left(&self) -> bool                                  // left button down in the last packet (≡ self.now.left)
}
```

- `Key(c)`: a byte from `term::Keymap`. While browsing: `j`/`k` scroll a line, `d`/`u` a page
  (44 rows), `n`/`p` select the next/previous link line (from the selection, or from the view's
  top / bottom when there is none) and scroll it into view, Enter (10) follows the selected link,
  `b` goes back, `g` opens the address line, `q` gives `[Quit]`; other bytes do nothing. While
  editing the address line: printable ASCII is appended (up to 120 bytes), Backspace (8) removes
  the last byte (or, on an empty line, stops editing), Enter loads the address (or, on an empty
  line, stops editing).
- `Mouse(x, y, click)`: the pointer moved to `(x, y)` (kept on the screen); `click` is a fresh
  press of the left button. A click on a link's text (doc's `View::hit`) selects and follows it.
- Following a link or loading the address gives `[Load(target), Redraw]` and records `target` as
  pending. `Loaded(target, Some(bytes))` for the pending target shows `bytes` laid out at 126
  columns and pushes the page shown before (with its scroll position and selection) on the
  history; `Loaded(target, None)` shows "not found: TARGET" in the status line. An answer for
  any other target is ignored.
- `arrive(asked, shown, bytes)` is `Loaded(asked, Some(bytes))`, except that the page shown gets
  the target `shown`. The network browser uses it to show a page under the address it resolved
  to, or under the last address of a chain of redirects. `cancel()` forgets the pending target,
  so a late answer is ignored; it gives `[Redraw]` if a target was pending.
- The screen (`specs/Screen.antt`): a 24-pixel title bar with the target; doc's view of the page,
  126 × 44 cells from (8, 32); the selected link's row drawn again in the mark colours; a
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

## What is proved

Specs: `specs/State.antt` (the state and the transition function `specs.step`), `specs/Mouse.antt`
(`mouse_step`), `specs/Screen.antt` (`screen_px`, the screen layer by layer). Lemmas about them:
`lemmas/Links.antt`, `lemmas/Steps.antt`.

- `Browser::step`:
  - `value`: `(self.new, result) ≡ specs.step self.old input`: the code is the spec function.
  - `loads`: `Each (specs.Allowed self.old) (specs.loads result)`: every `Load` is of the target
    of a link line of the page shown before the step (`IsLinkOf`), or of the address line while
    it was being edited. From lemma `step-loads`.
  - `loaded`: the answer for the pending target shows `specs.fresh t bytes` (the bytes parsed
    and laid out) and pushes the page before on the history (lemma `step-loaded`).
  - `back`: `b` with history `h ++ [p]` shows `p` exactly (target, layout, scroll position,
    selection) and leaves `h` (lemma `step-back`). Lemma `follow-then-back`: after a load answered
    and then `b`, the page and the history are the ones before.
  - `shown`, `in_range`, `chosen`, `on_screen`: the page's lines are always
    `doc.layout 126 (doc.parse bytes)` with 44 rows; `top ≤ length lines - rows`; the selection
    is none or a link line (`specs.SelOk`); the pointer is on the screen. These are the struct
    invariants of `Page` and `Browser` (`laid`, `tall`, `in_range`, `chosen`, `on_screen`).
- `Browser::arrive` (additions in `specs/State.antt`: `arrive`, `cancel`): `value` against
  `specs.arrive`. `arrived`: if `asked` is the pending target, the page shown is
  `specs.fresh shown bytes`, the page before is pushed on the history, and nothing is pending
  (lemma `arrive-pending`). Plus the struct invariants. `Browser::cancel`: `value`, and `none`
  (nothing is pending). `Browser::pending`: the field.
- `Browser::new`: `result ≡ specs.start target bytes`.
- `Browser::draw`: `size`, and `pixels`: every pixel of the surface is
  `specs.screen_px self.now px py`, stated with doc's `view_px` and gfx's `fill_px`, `text_px`,
  `blit_px`. (On a 1024 × 768 surface that is the screen; on another size, the same picture
  clipped.) `Browser::status`: `result ≡ specs.status_text self.now`.
- `MouseDecoder::feed`: `state` and `event` against `specs.mouse_step`; `on_screen` for the
  events. `new`: `specs.pointer_start`.
- The readers: each its field (`target`, `view`, `selected`, `editing`, `address`, `missing`,
  `line_target`, `line_bytes`, `pointer`, `depth`).

Mutation checks (each change built with `tools/rbuild build //browse`, which failed, then
restored): see the session report; they cover `loads` (an Enter in the address line that loads
the address with a byte added, in both spec and code: lemmas `edit-loads`/`step-loads` fail),
`follow-then-back` (the page pushed on the history with its selection dropped, in both spec and
code), `value` (the address line allowed one byte too many), the mouse decoder (a left move off by
one) and `draw` (the pointer's inner box a row taller; the page blitted a row low).

## web: the browser on the network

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
  200 ms. Each sends its events to one channel, so the screen stays live while a page loads.
  While a load is under way, the status line reads `loading URL   (Esc stops)` (on 0x5e81ac).
  Keys still scroll and select, and a new load replaces the one under way. Esc (the raw scancode
  0x01, since `term::Keymap` has no Esc) gives the load up and closes its connection.
- **Targets.** A link or address is resolved against the page's address (`nav::resolve`). An
  `http:` address is fetched. The page is shown under the fetch's last address, so after a
  redirect the title bar shows where the page came from. A 404 or other non-2xx status shows
  the body under a `# HTTP 404` heading. Doc pages (`text/x-doc`, or a path ending `.doc`) are
  shown as documents, other text preformatted, and anything else as a notice. HTML is shown as
  text for now: `nav::render` is the seam for `system/html`'s renderer.
- **Errors are pages.** No such host, connection refused, no answer within 20 s, a page over
  1 MiB, a bad address, too many redirects, `https:` (no TLS yet) and an unknown scheme each
  give a page. It names the address, says what went wrong, and links to "Try again" and
  `about:home`.
- **Known limits, shown and not hidden.** `stack` gives eight TCP connections per `Stack`
  lifetime (not per moment). The program makes a new `Stack` for each fetch, so the limit never
  bites in use. If it did, the error page would say "No free connection". DNS answers are not
  authenticated, and plain HTTP is not either. Anyone on the path can change a page. `about:proofs`
  says what is proved.
- **The `/net` contract** (`web/specs/Lib.antt`, as in `fetch`'s demo): every frame written to
  `/net` is one the stack produced, in order, when it was stepped exactly as the fetch's machine
  decided (nav's `stack` clause, `StackRan`). Every output of the stack goes to the fetch, in
  order, through a queue.

What is proved about `web/` itself: that contract, and safety. The program builds under
`tools/rbuild build //browse/...` with no `unsafe`, no axioms and no `#[unconfined]`. Its threads,
the channel, `/fb` and `/disk` carry no functional contract.

## Only tested

- `src/tests.rt` (`tools/rbuild test //browse:all`): following and going back, scrolling, the
  address line, clicks on and off links, QEMU's mouse packets with resync, clamping and overflow,
  a few pixels of a drawing.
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
- `web/` by hand: `make run INIT=build/web.elf` with QEMU's own user network loaded
  `http://example.com/`. That host serves HTML, so the page was shown as preformatted text.

## Not established

- The demo's I/O (`demo/src/main.rt`): proved safe only (no panics, no overflow); its threads,
  the channel, the store look-up and the `/fb` writes carry no functional contract. It answers a
  load at once, so a pending load is never overtaken by input in practice.
- That `term::Keymap` and the PS/2 device give the bytes the session assumes, except as tested.
- `web/`: whether the program's loop does what the README says (live input during a load, Esc,
  the status line, one fetch at a time, the error page chosen). This is tested by `tests/web.py`,
  not proved. Lossy networks and the timeout page are covered by `fetch`'s own tests, not this one.
- The history is unbounded; there is no forward, no history of addresses, no horizontal scroll.
- Performance: a full redraw is about 800 k pixel writes per input batch.
