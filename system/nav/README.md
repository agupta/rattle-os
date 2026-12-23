# nav: from the browser's loads to pages

The glue of the "webbrowse" item of `docs/STAGE5.md` (wave 5), used by the browser program
`system/browse/web`. It is pure (no I/O) and `#![total]`: every function terminates and never
panics, for every argument.

- `resolve`: a link target against the address of the page it is on (RFC 3986 section 5.2, for
  `http:` and `https:` bases).
- `classify`: what a resolved address names (`about:`, `store:`, `http:`, `https:`, other).
- `render`, `shown_for`: what a page shows for an HTTP response (the seam where the HTML renderer
  of `system/html` is to go).
- `pages`: the built-in `about:` pages, and the pages shown when a load fails.
- `Session`: the browser (`browse::Browser`) and the load under way. It turns each `Load` the browser
  asks for into an answer at once or into a `fetch::Fetch` of the resolved address, and shows what
  each step of that fetch returns.

Builds and tests (from the worktree root):

```
tools/rbuild build //nav/... //browse/...   # the verdict: nav, browse, and the program
tools/rbuild test //nav:all                 # 7 unit tests
make build/web.elf build/nucleus.elf        # the program
python3 tests/web.py                        # the program on QEMU, driven over QMP
```

## API

`src/lib.rt` (types), `src/resolve.rt`, `src/render.rt`, `src/pages.rt`, `src/session.rt`. Specs:
`specs/Resolve.antt`, `specs/Render.antt`, `specs/Session.antt`; lemmas: `lemmas/Done.antt`.

```rust
pub fn resolve(base: &[u8], t: &[u8]) -> Vec<u8>
pub fn has_scheme(t: &[u8]) -> bool
pub fn classify(u: &[u8]) -> Kind                    // About, Store, Web, Https, Unknown
pub fn content_type(headers: &[Header]) -> Vec<u8>   // the first Content-Type value, or nothing
pub fn render(ct: &[u8], body: &[u8], url: &[u8]) -> Vec<u8>
pub fn shown_for(url: &[u8], r: &HttpResponse) -> Vec<u8>

pub struct Session { pub browser: Browser, pub load: Option<Loading>, pub params: Params }
pub struct Loading { pub asked: Vec<u8>, pub url: Vec<u8>, pub fetch: Fetch }
impl Session {
    pub fn new(browser: Browser, params: Params) -> Session
    pub fn input(&mut self, input: browse::Input, store: &Store) -> Outcome    // redraw, quit, dropped load
    pub fn begin(&mut self, asked: Vec<u8>, store: &Store) -> Option<Loading>  // returns the load given up
    pub fn cancel(&mut self) -> Option<Loading>
    pub fn fetch_step(&mut self, stack: &mut Stack, ev: fetch::Event,
                      frames: &mut Vec<Vec<u8>>, told: &mut Vec<Output>) -> Progress  // Idle, Working, Shown, Failed
}
```

- **`resolve(base, t)`**. The fragment of `t` (from `#`) is dropped: the browser does not scroll to
  fragments. A target with a scheme (a letter, then letters, digits, `+`, `-`, `.`, then `:`) is
  used as it is. Against an `http://` or `https://` base:
  - `//host/...` keeps only the base's scheme;
  - `/path` keeps the base's scheme and authority (its *origin*);
  - an empty target is the base (without its fragment);
  - `?query` keeps the base's path;
  - anything else is merged with the base's directory (up to its last `/`, the query left out).

  Dot segments are removed (section 5.2.4) from the path, not from the query. Against any other
  base (`about:`, `store:`) a target without a scheme is left as it is, and loads as an unknown
  address.
- **`render(ct, body, url)`**:
  - the body as it is, if the media type of `ct` (before `;`, blanks dropped, lower case) is
    `text/x-doc`, or if the URL's path (before `?` and `#`) ends in `.doc`;
  - otherwise, if the media type starts with `text/` or there is none: a preformatted block
    (a fence line, the text, a fence line). Carriage returns are dropped, a tab is four spaces, and
    a line that starts with a backquote gets a space in front, so no line of the text can close
    the block;
  - otherwise a short notice naming the media type.
- **`shown_for(url, r)`**: `render` of the response's `Content-Type` and body. A status other than
  2xx is put above it as a heading, `# HTTP 404`.
- **`Session::begin(asked)`** (called by `input` for each `Load` the browser asks for). Any load
  under way is given up and returned, so that the caller can close its connection. `asked` is
  resolved against the address of the page shown, and then:
  - `http:`: a `Fetch` of the resolved address is set up, not started. The caller starts it with
    `fetch_step(.., Event::Start, ..)`;
  - `https:`: a page saying it is not supported yet (the browser has no TLS);
  - `about:NAME`: the built-in page (`home`, `help`, `proofs`, `blank`), or a "no such page" page;
  - `store:` and 64 hex digits: the object of the store with that SHA-256, or a "not in the store"
    page;
  - anything else: an "unknown kind of address" page.

  Every answer is given with `Browser::arrive`, under the resolved address.
- **`Session::fetch_step(stack, ev, ..)`** steps the load's fetch (`Fetch::step`, which steps the
  stack). A response is shown as `shown_for` shows it, and a failure as an error page naming the
  `fetch::Error`. Both are shown under the fetch's address, which after redirects is the last
  `Location`. The caller must keep `fetch`'s rule: every output of the stack goes to the fetch, in
  order (`system/fetch/README.md`).
- **`Session::cancel`**: the load under way is given up and returned; the browser no longer waits
  for it (`Browser::cancel`).

## What is proved

`tools/rbuild build //nav/... //browse/...` passes, with no axioms, no `unsafe` and no
`#[unconfined]`. Every clause below is checked; most are proved by the default tactic
`(auto, with_elements, append-nil, append_assoc)`, the rest in `proofs/` and `lemmas/`.

### Resolution (`specs/Resolve.antt`)

- **`resolve`, `value`**: `result ≡ specs.resolve base t`. Every helper (`scan`, `has_scheme`,
  `web_base`, `origin_len`, `base_path`, `cut`, `remove_dots` and its byte machine `dot_step` /
  `apply_seg` / `join`, `dotted`, `merge`, `relative`) equals its spec function. The loops are
  proved by their invariants (`proofs/Invariants.antt`); `scan` and `cut` by hand
  (`proofs/Resolve.antt`, lemma `cut_from-step`).
- **`resolve`, `absolute`**: a target with a scheme (after its fragment is dropped) is used as it
  is.
- **`resolve`, `same_origin`**: against a web base, a target without a scheme that does not start
  with `//` resolves to an address that starts with the base's origin (`specs.origin`, the base's
  scheme and authority, a prefix of the base). So a relative link stays on the site of the page it
  is on.
- **`classify`**: `result ≡ specs.classify u`.

### Rendering (`specs/Render.antt`)

`content_type`, `media`, `is_doc`, `is_text`, `pre` (a byte machine, `pre_step`), `render` and
`shown_for` each equal their spec function.

### The session (`specs/Session.antt`)

Below, `l` is the load under way before the step, and `g` is `fetch`'s `react l.fetch ev`, the
fetch machine's step.

- **`begin`, `web`**: if the resolved address `u = specs.resolve page.target asked` is `http:`, then
  the load under way afterwards is `Started`: for `asked`, at `u`, with the fetch `fetch`'s
  `fresh u params` (what `Fetch::new(u)` gives). With fetch's `url` clause (`HoldsUrl`) and its
  `inputs` clause, this means the connection is made to the host and port of `u`, and the request
  written is exactly `wire::write_request "GET" host path` for `u`'s host and path. This is **which
  request a `Load` turns into**.
- **`begin`, `answered`**: any other address is answered at once, under `u`, if the browser was
  waiting for `asked`. The page shown has target `u`, the page before goes on the history, and no
  load is under way.
- **`fetch_step`, `done`** (`ShowsDone`): if `g` returns `Done r` and the browser was waiting for
  `l.asked`, then the page shown is exactly `browse`'s `fresh g.url (shown_for g.url r)`. That is the
  bytes `shown_for` makes of r, parsed and laid out, under the fetch's address. The page before goes
  on the history, and nothing is pending. With `fetch`'s `answer` clause (r is `wire`'s
  `parse_http` of exactly the bytes the connection delivered, in order), this is **the page shown for
  an `http:` target is `render` of exactly the body `fetch` returned for it**.
- **`fetch_step`, `requested`** (`FromRequest`, lemmas `done-url` and `done-held` in
  `lemmas/Done.antt`): on the step that returns a response, the fetch's address is the one it held
  before the step (`g.url ≡ l.fetch.url`), and it held a connection then (`conn l.fetch ≡ Some k`).
  A redirect never returns a response on the step that follows it: it begins a new request.
  `fetch`'s `HoldsUrl` ties that address to the host, port and path of the connection and the
  request. So **the address shown is the address fetched; after redirects, the last one**.
- **`fetch_step`, `failed`** (`ShowsFailed`): a failure is shown under `g.url`, and the page before
  goes on the history.
- **`fetch_step`, `kept`** (`Kept`): while `g` is pending, the browser is unchanged and the load
  goes on with the fetch `settled g`. When the fetch is over, no load is under way.
- **`fetch_step`, `stack`** (`StackRan`): the stack was stepped on exactly the inputs `g` decided,
  in order (`fetch`'s `Ran`, with each step as `Stack::step` promises). With no load, the stack is
  not stepped at all. The program's `/net` contract rests on this clause.
- **`cancel`**: no load under way, and the browser waits for nothing (`pending ≡ None`).

What `browse` adds for this (additions only; every earlier clause stays): `Browser::arrive`
(`value` against `specs.arrive`; `arrived`: the answer for the pending target shows `fresh shown
bytes` under `shown`; and the invariants), `Browser::cancel`, `Browser::pending`, and the lemma
`arrive-pending`.

### Mutation checks

Each mutation was applied, built with `tools/rbuild build` (`//nav`, or `//browse` for browse's
own), and then restored. "Spec and code" means both were changed the same way, so the `value`
clauses still held and only the property clauses could catch it.

| Clause or lemma | Mutation | Result |
|---|---|---|
| `resolve`, `same_origin` | `/path` treated as `//host/path` (the base's scheme only), spec and code | fails: `returns-then-web_base-clause-same_origin` |
| `resolve`, `absolute` | the web base tested before the scheme, spec and code | fails: `returns-then-web_base-clause-absolute` |
| `resolve`, `value` | `..` no longer drops the segment before it (`remove_dots`) | fails: `resolve-apply_seg` |
| `begin`, `web` | the fetch made for the target as asked, not as resolved | fails: `returns-clause-web` |
| `begin`, `answered` | an `about:` page shown under the target as asked | fails: `returns-clause-answered` |
| `fetch_step`, `done` | the page shown with the response's first byte dropped | fails: `returns-clause-done` |
| `fetch_step`, `done` | the page shown under the address first asked, not the fetch's (`l.url` for `l.fetch.url`) | fails: `returns-clause-done` |
| `fetch_step`, `failed` | the error page under the address first asked | fails: `returns-clause-failed` |
| `fetch_step`, `kept` | a pending fetch dropped | fails: `returns-clause-kept` |
| `shown_for`, `value` | a 299 status treated as not a success | fails: `render-shown_for` |
| `browse`: `arrive`, `arrived` | the page shown under the target asked, spec and code | fails: `arrived` |
| `requested` (`FromRequest`) | the spec says the connection is held after the step | fails: the proof does not fit |
| `requested` (`FromRequest`) | the spec says the address is the one first asked | fails: the proof does not fit |
| `done-url` | `fetch`'s `done` clears the address, in fetch's spec and code | fails, but on a `grind_qf` step limit. It may be fetch's own proofs failing, so this is **not a clean check** of `done-url` |

The two `FromRequest` spec changes show only that the clause is the one proved, not that a code
bug would be caught.

## What is only tested

- **Unit tests** (`src/tests.rt`, `tools/rbuild test //nav:all`, 7 tests):
  - every normal and abnormal example of RFC 3986 section 5.4 (the fragment dropped);
  - bases with a port, with no path, `https:`, and bases that are not web addresses;
  - `has_scheme`, `classify`;
  - `render`: doc by media type and by path, plain text with a fence, CR and a tab, an image
    notice; `content_type` takes the first header (any case); `shown_for` with a 404;
  - `store_hash`;
  - a session through a real `Stack`: a relative link followed by key, its fetch stepped with the
    peer's outputs given by hand, the page shown under the resolved address; back; an `https:`
    link; a fetch cancelled; an `about:` page.
- **QEMU** (`tests/web.py`; see `system/browse/README.md`): the program, by keyboard and mouse,
  against a site served by the test.

## What is not established

- **The texts of the built-in and error pages** are not specified (`src/pages.rt`). Only that an
  answer is shown under the resolved address is proved. Which error page goes with which `Error`
  is tested by `tests/web.py` (no such host, connection refused).
- **`render` against intent.** The theorems say the page shown is `specs.shown_for` of the
  response. Whether `specs/Render.antt` says what the README says is checked by reading it and by
  the tests.
- **`input`** carries no clause of its own. It steps the browser, and calls `begin` for each `Load`,
  and the browser's `issue` makes that target the pending one. That composition is not one
  theorem; `begin`'s `answered` clause states it under the premise `pending ≡ Some asked`.
- **The composition with `fetch` and `stack`** (for example "the bytes are the peer's stream") is
  `fetch`'s own, under its assumptions: the caller gives every stack output to the fetch in order,
  and the peer is honest. Nothing authenticates the server (plain HTTP), and DNS answers are not
  authenticated (`system/fetch/README.md`).
- **Resolution, not done**: percent-encoding is not normalised; a fragment is dropped, not kept;
  `//host/path` keeps its dot segments; schemes are compared in lower case only (`HTTP://` is an
  unknown address); a target with spaces cannot be a link (doc's link lines end the target at a
  space). Redirects to a relative `Location` are refused by `fetch` (`BadUrl`).
