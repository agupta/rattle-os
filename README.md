<h1 align="center">rattle-os</h1>

<p align="center">
  <b>An operating system and a web browser, written from scratch, with the proofs checked by a machine.</b><br>
  No Linux underneath. No Chromium inside. No C above the first 1,500 lines.
</p>

<p align="center">
  <img src="docs/img/desktop-hn.png" width="820" alt="The rattle-os desktop: Hacker News loaded over HTTPS in a browser window with a padlock in its address bar, next to a file list and a terminal">
</p>

<p align="center"><i>
  Hacker News, fetched over HTTPS and drawn by the system's own browser, in a window on its own desktop.<br>
  That padlock is a theorem: it is drawn only when the server was authenticated for the host in the address bar,<br>
  and no page can paint over it.
</i></p>

---

## What is this?

A slightly unreasonable experiment: what if you rebuilt the whole stack — kernel services, network,
TLS, fonts, a JavaScript engine, a browser — and never had to say "it probably works"?

Everything above a small boot nucleus is written in **Rattle**, a Rust-like language with dependent
types and a proof language (AnTT). Each crate carries a `specs/` folder saying what the code is
supposed to do, and a `proofs/` folder a checker accepts before the build goes green. No `unsafe`,
no axioms, no "trust me".

There is no backward compatibility to honour, so there isn't any: no POSIX, no syscalls you have
heard of, one modern machine (x86-64, under QEMU for now).

| | |
|---|---|
| Rattle code | ~213,000 lines across 50 crates |
| Specs and proofs (AnTT) | ~128,000 lines |
| Unverified nucleus (C + assembly) | 1,427 lines |
| Tests | 44 proof-and-unit suites, 100 end-to-end tests that boot the OS in QEMU |

## A quick tour

<table>
<tr>
<td width="50%"><img src="docs/img/desktop.png" alt="The desktop with a terminal, a file list and a browser window"></td>
<td width="50%"><img src="docs/img/desktop-browser.png" alt="A graphical browser window on the desktop"></td>
</tr>
<tr>
<td align="center"><i>The desktop: terminal, files, editor and browser windows over a content-addressed store.</i></td>
<td align="center"><i>A browser window on the desktop, drawn with real TrueType fonts.</i></td>
</tr>
<tr>
<td><img src="docs/img/browser-form.png" alt="A form being filled in"></td>
<td><img src="docs/img/browser-script.png" alt="A page whose script counts key presses"></td>
</tr>
<tr>
<td align="center"><i>Forms: click, type, submit. The bytes that reach the server are checked in the tests.</i></td>
<td align="center"><i>A page script reacting to the keyboard, run by the OS's own JavaScript engine.</i></td>
</tr>
</table>

### How close is the rendering?

Close enough to put next to Chrome. Left is rattle-os, right is headless Chrome on the same local
files (the fonts differ, the boxes should not):

<p align="center"><img src="docs/img/vs-chrome-forms-tables.png" width="900" alt="Forms and tables rendered by rattle-os and by Chrome, side by side"></p>

<details>
<summary><b>More pictures</b>: floats, SVG, vector graphics</summary>
<br>
<p align="center"><img src="docs/img/floats.png" width="700" alt="Text flowing around floated boxes"></p>
<p align="center"><i>Floats. Proved: lines never overlap a float, floats never overlap each other.</i></p>
<p align="center"><img src="docs/img/vs-chrome-svg.png" width="560" alt="SVG files rendered by rattle-os and by Chrome"></p>
<p align="center"><i>SVG, ours on the left. The XML parser provably never asks for an external resource.</i></p>
<p align="center"><img src="docs/img/vector-card.png" width="420" alt="A test card of shapes, strokes, gradients and text"></p>
<p align="center"><i>The 2D vector crate: anti-aliased fills, strokes, gradients, blend modes, text.</i></p>
</details>

## What's in the box

**The system**
- `nucleus/` — the boot code and device shims. The only part that is not verified.
- Scheduler, channels, capabilities, a content-addressed persistent store, a shell, a terminal,
  an editor, a windowing desktop.

**The network**
- TCP/IP, DNS, HTTP/1.1 (chunked, gzip, deflate, Brotli, caching, keep-alive).
- TLS 1.3 with X.509 validation, RSA, P-256 and P-384, against a real root store.

**The browser**
- **HTML** — the standard's tokenizer and tree-construction algorithm (implied tags, misnested
  formatting, foster parenting), all 2,231 named character references, charset sniffing and decoding.
- **CSS** — selectors, the cascade, custom properties, `calc()`, media queries; block and inline
  layout, floats, inline-block, positioning, tables.
- **JavaScript** — an interpreter with classes, closures, destructuring, promises, async/await,
  generators, regular expressions, `Map`/`Set`, `Date`; checked against Node on a corpus.
- **DOM** — events with capture and bubbling, timers, `fetch`, XHR, `localStorage`, the history API.
- **Pixels** — a TrueType rasteriser, PNG/JPEG/GIF/SVG decoders, WOFF and WOFF2, 2D vector graphics.

## What "verified" means here (and what it doesn't)

Worth being precise, because "formally verified" gets stretched a lot.

**Proved, for every input**
- The code equals a mathematical spec function for: the HTML tokenizer and tree builder, the CSS
  cascade, the regex engine, the font rasteriser, DEFLATE and Brotli, the XML and SVG path parsers.
- Nothing panics, overflows, indexes out of range or loops forever in total crates.
- The padlock appears only for a server authenticated for that host, and page content cannot
  paint over the browser's own chrome.
- The words on screen are exactly the page's visible text: every byte once.
- An HTTP response is attributed to a request only if it arrived on that request's connection,
  after it, with nothing unread before it (no response smuggling).
- A page reads only its own origin's `localStorage`.

**Tested, not proved**
- That those specs agree with the real standards. The HTML, CSS and ECMAScript specifications are
  prose, so agreement is checked against Chrome, Node and independent reference implementations.
- Parts of layout placement for the newer features, most of the JavaScript library, and the
  glue between crates. Each crate's README lists what is proved, what is only tested and what is
  missing.

**Not verified at all**
- The nucleus, the hardware, QEMU, and the Rattle toolchain itself.

So: not "bug free". Rather, a system where a large and growing set of specific bad things is
ruled out by proof, and the rest says honestly that it is only tested.

## What it can't do yet

Plenty. No real hardware. No CSS grid or transforms, `<canvas>`, audio or video. Web fonts decode
but pages don't use them yet, and the browser does not fetch CSS background images yet (which is
why the vote arrows are missing from Hacker News above). The JavaScript engine is an interpreter,
and it is not fast; `eval`, class expressions and BigInt are missing. The browser opens a new
connection for every request. The bundled fonts are wider than most pages expect, so text wraps
earlier than in other browsers.

On the real web it is early. Pointed at 18 well-known public pages, the browser reached and
validated every HTTPS site that answered, but few of them looked right, and a page the size of
a Wikipedia article ran it out of memory. [`docs/REALWEB.md`](docs/REALWEB.md) has the full
account: what each site did, and the defects ranked by how many pages they break, each with a
small local reproduction. That list is the best place to find something to fix.

## Running it

You need Linux on x86-64 with QEMU, `make`, `gcc`, Python 3 and `curl`. No Rattle toolchain:

```sh
make prebuilt              # download the latest verified system image into build/
make desktop               # build the nucleus, boot to the desktop in a window
```

**F1** opens a terminal, **F3** an editor, **F4** the file list, **F5** the graphical browser
(press `g` there to type an address), **Alt-Tab** switches windows. Anything you save lives in
`build/desktop-disk.img` and is there on the next boot. `make desktop SCREEN=vnc=:1` serves the
screen over VNC instead of opening a window.

## Building it

Building the system is checking it: the build fails if any proof does.

1. Get the Rattle toolchain, a research preview from Anthropic, at the commit in
   [`tools/rattle-version`](tools/rattle-version), and build its compiler as
   [its README](https://github.com/anthropics/rattle/tree/main/rattle#readme) says. That
   bootstrap is the slow part: its authors give four to six hours and 32 GiB of memory.
2. Install [Bazelisk](https://bazel.build/install/bazelisk) as `bazel`.
3. Point this tree at the toolchain and build:

```sh
export RATTLE_HOME=~/rattle          # the checkout from step 1
make build/desktop.elf               # compile and check everything the desktop is made of
make desktop                         # boot it
make test                            # boot the OS in QEMU and run every end-to-end test
```

Every Bazel command goes through [`tools/rbuild`](tools/rbuild), which adds the toolchain's
location; `tools/rbuild build //html/...` builds and checks one crate, `tools/rbuild test //html:all`
runs its unit tests. It can also send the build to another machine over ssh (`RBUILD_HOST`), which
is how this tree is developed. [`CONTRIBUTING.md`](CONTRIBUTING.md) has the working loop.

## How it was built

By a person with a ridiculous idea and a lot of AI agents. One Claude session planned the system,
wrote the interface for each component, and reviewed and merged the results; other Claude agents
each implemented one component in its own worktree, proofs included, and reported what they had
proved, what they had only tested and what they had left out. `docs/STAGE5.md` is the whole
running plan, wave by wave, and `docs/RATTLE_NOTES.md` is the notebook of proof tricks the agents
left for each other.

The proof checker is what makes this workable: an agent cannot talk its way past it.

## Where to look

| Path | What |
|---|---|
| `nucleus/` | the unverified boot nucleus |
| `system/<crate>/` | one crate each: `src/` code, `specs/`, `lemmas/`, `proofs/`, a README |
| `tests/` | the QEMU rigs and local test servers |
| `docs/ARCHITECTURE.md` | how the pieces fit |
| `CONTRIBUTING.md` | how to change something and get it merged |
| `docs/STAGE5.md` | the plan, as it was written and followed |

## Licence

Copyright 2026 Anish Gupta. The code is under the [Apache License 2.0](LICENSE). Bundled data
keeps its own terms: the DejaVu fonts (`system/font/data/LICENSE`) and the Brotli static
dictionary (`system/brotli/LICENSE-dictionary`).
