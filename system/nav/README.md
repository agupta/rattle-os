# nav: from the browser's loads to pages

The glue of the "webbrowse" item of `docs/STAGE5.md` (wave 5), used by the browser program
`system/browse/web`. It is pure (no I/O) and `#![total]`: every function terminates and never
panics, for every argument.

- `resolve`: a link target against the address of the page it is on (RFC 3986 section 5.2, for
  `http:` and `https:` bases).
- `classify`: what a resolved address names (`about:`, `store:`, `http:`, `https:`, other).
- `render`, `shown_for`: what a page shows for an HTTP response: doc format as it is, HTML as
  `system/html` converts it, other text preformatted.
- `pages`: the built-in `about:` pages, and the pages shown when a load fails.
- `Session`: the browser (`browse::Browser`) and the load under way. It turns each `Load` the browser
  asks for into an answer at once or into a `fetch::Secure` fetch of the resolved address (`http:`
  or `https:`; redirects may cross between them), shows what each step of that fetch returns, and
  marks the page shown by its transport (`secure`: it came over TLS, so the server was
  authenticated).

Builds and tests (from the worktree root):

```
tools/rbuild build //nav/... //browse/...   # the verdict: nav, browse, and the program
tools/rbuild test //nav:all                 # 15 unit tests
make build/web.elf build/nucleus.elf        # the program
python3 tests/web.py                        # the program on QEMU, driven over QMP
```

## API

`src/lib.rt` (types), `src/resolve.rt`, `src/render.rt`, `src/pages.rt`, `src/session.rt`. Specs:
`specs/Resolve.antt`, `specs/Render.antt`, `specs/Session.antt`; lemmas: `lemmas/Done.antt`,
`lemmas/Html.antt`.

```rust
pub fn resolve(base: &[u8], t: &[u8]) -> Vec<u8>
pub fn has_scheme(t: &[u8]) -> bool
pub fn classify(u: &[u8]) -> Kind                    // About, Store, Web, Https, Unknown
pub fn content_type(headers: &[Header]) -> Vec<u8>   // the first Content-Type value, or nothing
pub fn is_html(ct: &[u8], body: &[u8]) -> bool
pub fn render(ct: &[u8], body: &[u8], url: &[u8]) -> Vec<u8>
pub fn shown_for(url: &[u8], r: &HttpResponse) -> Vec<u8>
pub fn title_for(ct: &[u8], body: &[u8], url: &[u8]) -> Vec<u8>   // an HTML page's title (wave 13)

pub struct Session { pub browser: Browser, pub load: Option<Loading>, pub params: Params,
                     pub anchors: Vec<Vec<u8>>, pub now: u64, pub entropy: Vec<[u8; 32]>,
                     pub secure: bool, pub marks: Vec<bool> }
pub struct Loading { pub asked: Vec<u8>, pub url: Vec<u8>, pub fetch: Secure }
impl Session {
    pub fn new(browser: Browser, params: Params) -> Session      // no anchors, time 0, no randomness
    pub fn input(&mut self, input: browse::Input, store: &Store) -> Outcome    // redraw, quit, dropped load
    pub fn begin(&mut self, asked: Vec<u8>, store: &Store) -> Option<Loading>  // returns the load given up
    pub fn cancel(&mut self) -> Option<Loading>
    pub fn resize(&mut self, columns: usize, rows: usize)       // browse's Browser::resize (wave 9)
    pub fn fetch_step(&mut self, stack: &mut Stack, ev: fetch::Event,
                      frames: &mut Vec<Vec<u8>>, told: &mut Vec<Output>) -> Progress  // Idle, Working, Shown, Failed
}
```

**Waiting for a `store:` object (wave 16, additions).** A program whose store is on a disk another
thread owns (`system/desktop`) uses `input_wait(input)` / `begin_wait(asked)` in place of `input` /
`begin`: a `store:` address with a hash starts no load and sets `store_wait` (`StoreWait { asked,
url, hash }`; `Outcome::fetch` is the hash to ask for), any other address loads as `begin` does with
an empty store. When the object comes back, `store_arrived(hash, object)` shows it. Contracts
(proved): `begin_wait`'s `waits`: a wait set is for the address asked, resolved against the page,
of kind `Store`, with no load and the browser unchanged; `store_arrived`'s `arrived`: for the wait
of that hash with the browser's pending load the one asked, the page shown is `fresh_in` of the
browser at the URL with some bytes, history grows by the old page, not secure, no wait left, and
either the object was given with `sha256 o ≡ hash` and the bytes are it, or the object given (if
any) does not hash to `hash` (then the page is "Not in the store"). Tested in
`store_loads_wait_for_their_object` (`src/tests.rt`). `input` and `begin` over a `&Store` are
unchanged (`browse/web` uses them).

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
- **`title_for(ct, body, url)`** (wave 13): the title for a window showing that response: for
  HTML (as `render` decides, a `.doc` path first) `html::page_title(body)`, the first `title`
  element's text with white space collapsed; otherwise empty. Proved equal to `specs.title_for`.
- **`Session::page_title()`** (wave 14): `title_for` of the response the page shown came from (noted
  by `step_load` when it shows a page, through `note_title`, whose `kept` clause says it changes
  nothing else, so `step_load`'s clauses are unchanged), while the browser still shows that page
  (same target and depth); else empty. Not proved and not tested yet: tests/desktop.py serves .doc
  pages only, so its windows keep the first-line title (title_for is empty for them).
  The desktop does not call it yet (it titles a window by the page's first line).
- **`render(ct, body, url)`**:
  - the body as it is, if the media type of `ct` (before `;`, blanks dropped, lower case) is
    `text/x-doc`, or if the URL's path (before `?` and `#`) ends in `.doc`;
  - otherwise, if the body is HTML (`is_html`): `doc::print(&html::page(body, url))`, the
    document `system/html` makes of the page, its links resolved against `url`, printed in the
    doc format. The body is HTML if the media type is `text/html` or `application/xhtml+xml`,
    or if there is no media type and the body starts, after white space (tab, LF, FF, CR,
    space), with `<!doctype html` or `<html`, in any case;
  - otherwise, if the media type starts with `text/` or there is none: a preformatted block
    (a fence line, the text, a fence line). Carriage returns are dropped, a tab is four spaces, and
    a line that starts with a backquote gets a space in front, so no line of the text can close
    the block;
  - otherwise a short notice naming the media type.
- **`shown_for(url, r)`**: `render` of the response's `Content-Type` and body. A status other than
  2xx is put above it as a heading, `# HTTP 404`.
- **The page title.** `html` makes `<title>` (and `<h1>`) a heading block, so an HTML page's
  title is the first line of the page shown. The title bar still shows the address: `html::page`
  returns no separate title, and putting one in the bar would change `browse`'s screen (its
  `Screen.antt` spec and `draw`), which is not this crate's to change.
- **`Session::begin(asked)`** (called by `input` for each `Load` the browser asks for). Any load
  under way is given up and returned, so that the caller can close its connection. `asked` is
  resolved against the address of the page shown, and then:
  - `http:` or `https:`: a `fetch::Secure` of the resolved address is set up, not started, with a
    copy of the session's `anchors`, its `now` and all of its `entropy` (which is left empty: the
    caller refills it before each input). The caller starts it with
    `fetch_step(.., Event::Start, ..)`;
  - `about:NAME`: the built-in page (`home`, `help`, `proofs`, `blank`), or a "no such page" page;
  - `store:` and 64 hex digits: the object of the store with that SHA-256, or a "not in the store"
    page;
  - anything else: an "unknown kind of address" page.

  Every answer is given with `Browser::arrive`, under the resolved address, and marked not
  secure.
- **The mark.** `secure` is the mark of the page shown; `marks` holds the marks of the pages on
  the browser's history, in order. Each arrival pushes the old mark and sets the new one (only
  if the browser took the answer: its history grew). `input` pops one mark for each page the
  browser's history lost (back), and the page shown gets its own mark back.
- **Fields the caller sets.** `anchors` (DER certificates, the only roots an `https:` server is
  checked against), `now` (YYYYMMDDHHMMSS, UTC) and `entropy` (two 32-byte random values per TLS
  connection) are read when a load begins.
- **`Session::fetch_step(stack, ev, ..)`** steps the load's fetch (`Secure::step`, which steps
  the stack). A response is shown as `shown_for` shows it, marked secure if the fetch's transport
  is TLS, and a failure as an error page naming the `fetch::Error` (for `TlsFailed(a)`, by the
  alert's class: certificate not accepted for 42/46/48, expired for 45, wrong host for 112,
  handshake failure for 40/70/71/51 and others, connection failed for 80), marked not secure.
  Both are shown under the fetch's address, which after redirects is the last `Location`. A
  response at an `https:` address whose fetch is not on TLS is not shown ("Not authenticated");
  this cannot happen on a plain step (proved, `plain_url`), and is checked so that an `https:`
  page is never shown unmarked whatever the step. The caller must keep `fetch`'s rule: every output of the stack goes to the fetch, in
  order (`system/fetch/README.md`).
- **`Session::cancel`**: the load under way is given up and returned; the browser no longer waits
  for it (`Browser::cancel`).
- **Images (wave 14, `src/images.rt`, `specs/Images.antt`).** New `Session` fields `images` (image
  targets still to fetch), `image` (the image fetch under way: `asked` the target, `url` the
  resolved address), `images_for`, `images_depth` (the page they are for).
  - `images_begin()`: queues the first 32 of doc's `images` of the page shown (returns the image
    fetch under way, given up). `images_stop()`: drops the queue and the fetch.
  - `image_next()`: if no image fetch is under way, sets up the `Secure` fetch (not started; the
    session's anchors, time and randomness; cap 4 MiB) of the next queued target resolved against
    the page's address, skipping addresses `img_allowed` refuses: only `https:`, or `http:` when the
    page is not `https:` (an `https:` page never loads `http:` images).
  - `image_step(stack, ev, ..)`: one event for the image fetch (the caller drives it like
    `fetch_step`, one fetch at a time). A 2xx response at an allowed address (over TLS if
    `https:`) is given to `take_image`; a fetch that a redirect moves to an address not allowed
    is given up at once (returned for the caller to close), before a request goes there.
  - `take_image(target, body)`: if the page is still shown (same address and depth) and the body
    decodes (`decode_image`: PNG by its signature, composited on the page colour 0x101418, else a
    GIF starting "GIF8" (its first frame, `gif::decode`) composited likewise by `png::to_surface`,
    else a JPEG starting with SOI; at most 4 Mpx), the browser gets the picture (`add_picture`).
  - `pub fn decode_image(body) -> Option<Surface>`, `pub fn img_allowed(page, u) -> bool`.

- **What the browser remembers (wave 36, persist: `src/persist.rt`, `specs/Persist.antt`,
  `lemmas/Persist.antt`, `proofs/Persist.antt`).** `Session` has a new field `persist: Persist`:
  the profile loaded at start (`base`), the visits of this session (`visits`, newest first), the
  bookmark commands of this session (`cmds`, newest first: `MarkAdd(url, title)` /
  `MarkRemove(url)`), the profile as it is now (`now`, for the pages and completion; the ghost
  invariant `specs.Follows base visits cmds now` ties it to the other three), and the bytes last
  written (`written`). The fields are private; the profile file format is system/profile's.
  - `Persist::fresh()`: the empty profile (`base ≡ specs.no_profile`), nothing recorded,
    `written ≡ specs.encoded base` (so with no activity nothing is saved).
  - `Persist::from_file(b) -> (Persist, bool)`: `base ≡ specs.loaded_from b` (`profile::decode`
    of the bytes, or the empty profile if they do not decode), the flag `≡ specs.decodes b`;
    nothing recorded; `written ≡ specs.encoded base`.
  - `profile()`, `cookies_for(now)` (`≡ specs.unexpired now base.cookies`: the loaded cookies
    whose expiry is after `now`, for the session's jar), `visit(url, title, time)`,
    `is_bookmarked(url)`, `toggle_bookmark(url, title) -> bool` (true if it added),
    `complete(prefix)` (`≡ specs.completions now prefix 8`: profile's `complete`, newest first),
    `save_bytes(jar) -> Option<Vec<u8>>` (the file to write, or `None` if it would be the bytes
    last written), `wrote(bytes)`, `session_visits()`.
  - `Session::record_shown(time)`: the page shown goes into the history (its address, the HTML
    title or else its first line, the time in seconds since 1970).
  - `Session::share_with(&mut jar, &mut persist)`: trades the session's jar and profile for the
    caller's (the desktop keeps one of each for all its windows and lends them to the session it
    steps); the fetches under way get copies of the jar the session got.
  - `about:history` and `about:bookmarks` (in `begin`, like the other `about:` pages):
    `history_page(p)` / `bookmarks_page(p)`, the printed `doc` documents `specs.history_doc p` /
    `specs.bookmarks_doc p`: a heading (`History` / `Bookmarks`), then one link line per visit
    (newest first) / bookmark (in order) with its title on one line (LF and CR become spaces);
    an entry whose url has a space or a line break (it could not be a link line) is left out.

### Element state, fragments and the wheel (wave 67, interact)

- `gstate` (`src/gstate.rt`): `Gstate { hover, active, keyboard, frag }` (what gweb knows of the
  pointer and focus), `Session::state_list(dom, html, gs, m)`: the pairs (element, css state
  code) for `:hover` and `:active` (the node and every element above it), `:focus` (the focused
  link or control; `:focus-visible` too when the keyboard moved it; `:focus-within` up the tree),
  `:target` (the URL's fragment, or the one asked for when the load dropped it: the element with
  that `id`, else the first `a` with that `name`) and `:visited`. `gpage_st`, `gpage_from_st`,
  `gpage_fresh_st`, `gpage_fresh_from_st` lay out with the state written as css's
  `state_attr(k)` attributes on the layout copy of the tree (`Gpage::dom`, never the scripts'
  tree) before `render::lay_out`; the old functions are these with no state.
- **Visited rule.** A link is visited iff its address (fragment dropped) is in the profile's
  history and has the page's origin (scheme, host, port: `persist::origin_of`): a page cannot
  learn by style which other sites were visited. `a:visited` gets the colour #551a8b from a rule
  added to the UA sheet (sheets[0]), so a page's own rules win; `:link` stops matching (css).
- **When the state lays out again.** Only the codes some sheet of the page mentions are written
  (`mentions`: the sheets' and imported sheets' texts, the UA's included, read for `:hover`,
  `:active`, `:focus`, `:target`; `:visited`/`:link` always, the UA sheet has `a:link`). A state
  change lays the page out again only if the written list changes (`gpage_fresh_st` compares
  it). Sound over-approximation: a selector can match differently only through a state it names;
  a state no sheet names is never written; the same list gives the same tree and so the same
  styles. Only tested (tests/gweb.py: a move over no element lays nothing out), not proved.
- `Session::fragment_jump(t)` (`src/history.rt`): a link to a fragment of the page shown when its
  scripts do not run: the same bytes under the new address as a new entry (`Browser::arrive`, so
  back returns), no load; gweb then scrolls to the element.
- `Session::script_wheel(n, x, y, up, px)` (`src/events.rt`): `wheel` (WheelEvent, bubbles,
  cancelable) at the node; returns whether it was canceled. `Keys::ctrl_held()`; key names `F1`,
  `F5`.

Only tested, by tests/gweb.py `interact` (pixel for pixel against render_demo with the state's
style written inline): dumps `hover`, `hoverbox`, `active`, `focus`, `visited`, `target`, `frag`.
Nothing here is proved beyond safety (no panics, `#![total]`).

### The graphical browser's page (wave 52, `src/gpage.rt`)

```rust
pub struct Gpage { pub url, pub depth, pub html, pub sheets: usize, pub npics: usize,
                   pub fields, pub vw: u32, pub vh: u32, pub dom: Dom, pub live: bool,
                   pub page: render::Rendered, pub links: Vec<render::Link>, pub pics: Vec<Picture> }
pub struct Gsource { pub url, pub depth, pub html, pub sheets: Vec<Vec<u8>>, pub imports: Vec<Vec<u8>> }
pub enum Gclick { Link(usize), Script(usize), Nothing }
pub struct Gbox { pub x0, pub y0, pub x1, pub y1, pub cx, pub cy0, pub cy1: u32 }
impl Session {
    pub fn gpage_source(&self) -> bool                 // page_html is the page shown's
    pub fn gpage(&self, fonts: &FontSet, vw: u32, vh: u32) -> Option<Gpage>
    pub fn gpage_fresh(&self, g: &Gpage, vw: u32, vh: u32) -> bool
    pub fn gsource(&self) -> Option<Gsource>
    pub fn gpage_from(&self, src: &Gsource, fonts: &FontSet, vw: u32, vh: u32) -> Option<Gpage>
    pub fn gpage_fresh_from(&self, g: &Gpage, src: &Gsource, vw: u32, vh: u32) -> bool
    pub fn keep_picture(&mut self, target: &[u8], body: &[u8])   // only if keep_pics
    pub fn glink_node(&self, g: &Gpage, k: usize) -> Option<(usize, bool)>
    pub fn gfocus(&self, g: &Gpage) -> Option<Gbox>
    pub fn gclick(&self, g: &Gpage, px: u32, py: u32) -> Gclick
    pub fn gpaint(&self, g: &Gpage, fonts: &FontSet, scroll: u32, view: &mut Surface)
    pub fn is_control(&self, k: usize) -> bool
    pub fn script_click(&mut self, n: usize) -> bool  // a click event on node n of the scripts' tree
}
pub fn link_under(g: &Gpage, px: u32, py: u32) -> Option<Vec<u8>>
pub fn node_box(g: &Gpage, n: usize, link: bool) -> Option<Gbox>
pub fn control_of(d: &Dom, n: usize) -> Option<usize>
pub fn empty_input(d: &Dom, n: usize) -> bool  // (wave 74) an input with no value: gpaint's caret at its start
pub fn decode_picture(body: &[u8]) -> Option<Picture>   // png, gif, jpeg by signature, with alpha
```

Beside the cell document the session keeps what `render` needs: `page_html` (the response's HTML,
or the scripts' serialization), the sheet and import texts, and, when `keep_pics` is set (a
graphical browser's session only), the pictures `take_image` decoded, again with alpha
(`rpics`, at most `MAX_KEPT_PIXELS` = 8 Mpx; past it the older ones are dropped). `gpage` lays the
page shown out from those: the scripts' tree (a snapshot) while they run, else `page_html` parsed;
the browser's control values written into the tree (`put_values`); `render::page_sheets`; each
`img` the picture kept for its resolved `src`, else a 1 × 1 grey one (ids stay aligned).

## What is proved

### Images (wave 14)

- **`take_image`, `shown`**: if it returns true there is a picture `q` with `q.target ≡ target`,
  `DecodedAs body q.image` and the new browser is `browse`'s `add_picture` of the old one with `q`.
  `DecodedAs body s`: if `body` starts with PNG's signature, `png`'s spec `decode 4194304 body` is
  `Some img` and `s` is `img` composited on 0x101418 (`blend_upto`, its width and height); else if
  it starts "GIF8", `gif`'s spec `decode 4194304 body` is `Some img` and `s` is `img` composited
  likewise (wave 16); else `body` starts with FF D8, `jpeg`'s `decode 4194304 body` is `Some img` and `s` has its colours
  (`rgb_upto`). With browse's `pic_for` (the first picture for a target is the one drawn), the
  picture shown for a target is the decoded body taken for it. **`kept`**: if it returns false,
  the browser is unchanged.
- **`decode_image`**: `Some s → DecodedAs body s` (proof in `proofs/Images.antt`).
- **`img_allowed`**: equals `specs.img_allowed` (`kind_ok` of the two `classify` kinds).
- **`image_next`, `allowed`**: a fetch it sets up is for `resolve images_for asked` and that
  address is allowed for the page. `browser`, `page`: neither changes.
- **`images_begin`**: at most 32 queued (`queued`), for the page shown (`page`), the browser
  unchanged, no image fetch under way.
- **`image_step`, `kept`**: a step that does not return `Shown` leaves the browser as it was: a
  failed image (not fetched, refused, not decoded, too large) never changes the page.
- Not proved: that the body `image_step` gives `take_image` is the fetch's response (it is
  `Status::Done(r)`'s `r.body`, as the code reads; the fetch clauses for pages, `ShowsResponse`,
  were not repeated for images).
- Mutation checks (built, failing, restored): compositing the PNG on 0 in the code
  (`decode_image`'s proof fails; likewise the GIF arm's colour, its signature and its pixel
  limit, wave 16); the spec letting an `https:` page load `http:` images
  (`img_allowed` fails); a failed image fetch resizing the browser (`image_step`'s `kept` fails).
- Tested (`image_decoding`, `images_of_a_page`): a 4 × 2 PNG, a 2 × 2 GIF with a transparent
  pixel (shown as the page colour) and a 16 × 8 baseline JPEG decoded, a broken GIF and a cut PNG
  refused; the queue of a page (relative target resolved, `http:` skipped on an
  `https:` page, `about:` skipped, 32 of 40); a picture taken, a body that does not decode leaving
  the alt label.

`tools/rbuild build //nav/... //browse/...` passes, with no axioms, no `unsafe` and no
`#[unconfined]`. Every clause below is checked; most are proved by the default tactic
`(auto, with_elements, append-nil, append_assoc)`, the rest in `proofs/` and `lemmas/`.

### Linked sheets (wave 27, styled3 step 4: `specs/Images.antt`, `src/images.rt`)

An HTML page shown from a success has its HTML noted (`note_title`: `page_html`). `images_begin`
then also queues its linked sheets (`sheets_begin`): html's `page_sheet_links` (`<link
rel=stylesheet href>`, document order), the first `MAX_SHEETS` = 16 as `sheet_targets` with empty
`sheet_texts` (aligned), and in `sheets` the indices of those whose address (resolved against the
page's) `img_allowed` allows (an `http:` sheet on an `https:` page is never asked for). They go
through the image slot, before the images (`image_next`, cap `MAX_SHEET_BYTES` = 1 MiB, the
session's jar as for images; `sheet_at` says which sheet is under way), so `JarShared`, `Merged`,
`HeldBy` and every image clause keep their statements. When the last queued sheet's fetch ends (got,
failed, refused on a redirect, or over) and the page is still shown, `sheets_end` converts the
noted HTML again with the texts (`html::page_x`) and the browser shows it (`Browser::restyle`;
the controls get the values they had if there are as many), once; `image_step` then says `Shown`.

Proved (`image_next`, `image_step`, `take_sheet`, `sheets_end`, `sheets_begin`):
- `image_next` `sheet`: a sheet fetch set up for index i asks for `sheet_targets[i]`
  (`get_elem? … ≡ Some l.asked`), and by `allowed` its address is that target resolved against
  the page's and allowed for it; `sheets`: targets, texts and noted HTML unchanged.
- `image_step` `sheet` (`SheetTaken`): on a plain step of the fetch of sheet i that returns a 2xx
  response at an address allowed for the page (not `https:`), the text of sheet i becomes the
  response's body; a plain step that goes on, fails or is over leaves the texts unchanged; with no
  sheet under way they are unchanged.
- `image_step` `restyled`: if a step of a sheet fetch gives `Shown`, the browser is
  `browse.restyle` of the old one with `restyled url texts html` = the print of html's
  `to_document_x url texts (tokenize html)`, the texts being those after the step, for some
  control values `fs`. With `SheetTaken` and html's `to_document_x` (each link takes the next
  text, in document order with the `style` elements): **the sheets used are the responses to the
  page's sheet targets, in document order with its `<style>` blocks** (empty for those not got).
- `take_sheet`: `texts`, `beyond`; `sheets_begin`: `aligned` (as many texts as targets), `idle`.
- `kept`, `merged`, `shared` of `image_step` keep their statements.

Mutation checks (each made the build fail, then restored): `take_sheet` storing an empty text
(`take_sheet` `texts`); taking a text on a failed step (`image_step_in` `sheet`); relaying with no
texts (`sheets_end` `done`); tagging the wrong sheet index (`image_next` `sheet`); browse's
`restyle_apply` skipping `put_fields` (`value`).

Only tested: the whole flow in `tests/web.py` (styled3.html's sheet over http, an https page's
http sheet refused and its https sheet used, each screen pixel-checked) and `sheets_of_a_page`
(`src/tests.rt`). Not established: a TLS step's body is taken the same way but `SheetTaken` is
stated for plain steps only (as `ShowsDone`); sheets are not cached;
going back to a page shows it as it was left (restyled), without fetching its sheets again.
(Wave 47: `@import` is now followed, below.)

### Imported sheets (wave 47, wirecss item 1: `specs/Images.antt`, `src/images.rt`)

When the page's linked sheets have ended (the last queued one got, failed, refused or over:
`sheet_ended`), or at once when it has none to fetch (`sheets_begin`), the session lists the
@import rules of the page's sheets (`imports_begin`): html's `page_sheet_imports(sheet_html,
sheet_texts)` (the `style` elements' and the linked sheets' @imports in document order, one
level, as html supports), the first `MAX_IMPORTS` = 16 as `import_urls`, each address resolved
against the address of the sheet it is in (`specs.imp_url`: the page's for source 0, for source
k + 1 the k-th sheet target resolved against the page's), each with an empty text
(`import_texts`, aligned); `imports` queues the indices of those `import_ok` allows: allowed as
a linked sheet (`img_allowed`: an `http:` one on an `https:` page is refused) and such that
resolving the address against the page gives it back (it always does for an allowed absolute
address; the check makes the fetch's target exactly the listed address). They go through the same
slot after the linked sheets and before the images (`image_next`, cap `MAX_SHEET_BYTES`, the
session's jar; `import_at` says which one is under way). When none is left (`sheets_end`), the
page is converted with both lists (`html::page_i(sheet_html, page, sheet_texts, import_texts,
columns)`, the browser's columns) and restyled, once. `slot_wanted` counts queued imports.

Proved:
- `imports_begin` `listed`: `import_urls ≡ imp_list images_for sheet_targets (sheet_imports
  sheet_texts (tokenize sheet_html))` (the first 16, each `resolve (imp_base page targets src)
  addr`); `aligned` (as many texts as addresses), `idle`, and every other field kept.
- `image_next` `import` (new): a fetch it sets up for import j asks for `import_urls[j]` and its
  address is exactly that (`get_elem? import_urls j ≡ Some l.asked`, `l.url ≡ l.asked`); `allowed`
  (word for word) says that address is allowed for the page; `imports`: the list and the texts
  unchanged.
- `image_step` `import` (new, `SheetTaken` reused): when no linked sheet and no script is under
  way, on a plain step of the fetch of import j that returns a 2xx response at an address allowed
  for the page (not `https:`), the text of import j becomes the response's body; a plain step
  that goes on, fails or is over leaves the texts unchanged; with no import under way (an image,
  a request) they are unchanged.
- `image_step` `imported` (new): if a step of an import fetch gives `Shown`, the browser is
  `browse.restyle` of the old one with `restyled_i columns page sheet_texts import_texts html` =
  the print of html's `to_document_i columns page sheet_texts import_texts (tokenize html)`,
  the texts being those after the step. With `listed`, `import`, `SheetTaken` (sheets and
  imports) and html's `to_document_i` (each page sheet takes the next imported texts, which come
  right before it in the cascade): **the sheets used are the responses to the page's sheet
  targets and to its sheets' @import addresses, resolved against their sheets, in CSS's cascade
  order** (empty for those not got).
- **Restated:** `image_step`/`image_step_in` `restyled` now says `restyled_i old.browser.columns
  images_for new.sheet_texts new.import_texts sheet_html` (was `restyled images_for
  new.sheet_texts sheet_html`, html's `to_document_x` at 126 columns): the imported texts and the
  browser's columns (item 3) are inputs of the conversion. Likewise `sheets_end` `done`,
  `rerender` `shown` (`restyled_i old.browser.columns target sheet_texts import_texts
  serialization`, was `restyled target sheet_texts …`) and `scripts_begin` `shown`
  (`restyled_i old.browser.columns target [] [] …`, was `restyled target [] …`). Additions to
  other clauses: `take_sheet` `kept`, `take_image` `sheets`, `req_status` `texts`, `deliver` and
  `rerender` `sheets` keep `import_texts`; `script_next`/`req_next` `sheet` also give `import_at ≡
  None`, and `imports` (both lists kept).
- New helpers, proved: `take_import` (`texts`, `beyond`), `slot_ended` (`done` by hand in
  `proofs/Images.antt`, with `restyle-cong`), `sheet_fetched` (`restyled` by hand; `sheet`,
  `import`), `imp_url ≡ specs.imp_url`, `is_some`.

Only tested: `imports_of_a_page` (`src/tests.rt`: sources and resolution of the addresses, an
`http:` import on an `https:` page not queued, the fetch's address, texts taken, a page whose only
sheet is a `style` element's import) and `tests/web.py` (dump `imp`: a `style` element's import
and a linked sheet's import of a relative address, fetched in order after the linked sheet,
pixel-checked through html's model, which lists the imports the same way; the at-rules page's
`@import` is now fetched, a 404, and the server's request log checks the order). Not established:
as for linked sheets, a TLS step's body is taken the same way but the `import` clause is stated
for plain steps only; imported sheets' own `@import`s are not followed (html reads one level);
imports are listed once per page, so a script that changes the page's sheets after they were
listed does not change the list.

### The browser's columns (wave 47, wirecss item 3: `specs/Render.antt`, `src/render.rt`, `Session::resize`)

HTML is converted for the browser's text column, so a sheet's `@media (max-width: …)` (and `vw`)
see the window's width (html's `page_c`: 8 CSS pixels a cell): a response is shown with
`shown_for_c(browser.columns(), url, r)` (`render_c`: `html::page_c(body, url, [], columns)`);
the sheets' and the scripts' conversions use `browser.columns()` too (`restyled_i`, above). When
`resize` changes the browser's columns and the page shown is HTML from a response (`page_html`,
same address and depth, and the sheets were got for it), it converts that HTML again at the new
columns with the sheet and import texts (`relay`) and shows it in place (`browse.restyle`), and
returns true; desktop's browser windows log "converted again at N columns". (browse/web's window
is the whole screen: 126 columns, so its pages are unchanged; html's `document-c-126` says
`to_document_c 126 = to_document_x`.)

Proved:
- **Restated:** `ShowsDone` and `ShowsResponse` (`fetch_step`'s `done` and `shown`): the page is
  `fresh_in b url (shown_for_c b.columns url r)` (was `shown_for url r`). `ShowsHtml`
  (`fetch_step`'s `html`): `parse b'.page.bytes ≡ status_doc r.status (html_page_c b.columns
  r.body url)` and its lines that laid out (was `html_page r.body url`); on a success its words
  are `hwords (visible_c b.columns [] (tokenize r.body))` (was `visible`), by html's
  `document-text-c`; the links clause is unchanged (html's `document-links-c`). Lemmas
  `shown-html-c`, `status-links-c`, `done-html` (`lemmas/Html.antt`).
- `render_c ≡ specs.render_c`, `shown_for_c ≡ specs.shown_for_c` (new).
- `resize` (**restated**; it now returns whether it converted again): `browser`: `result ≡ false
  → new.browser ≡ browse.resize old.browser columns rows` (was unconditional); `relaid` (new):
  `result ≡ true →` for some control values `fs`, `new.browser ≡ browse.restyle (browse.resize
  old.browser columns rows) (restyled_i (browse.resize old.browser columns rows).columns
  old.browser.page.target old.sheet_texts old.import_texts old.page_html) fs`; `rest` (new):
  nothing but the browser changes; `kept`, `shared` as before. `relay` has the same `shown`
  statement for the browser as it is.

Only tested: `tests/desktop.py`'s third boot (dumps desktop3-l and -m: /media.html at 125
columns, then its window made narrower by its grip to 62 columns: the `max-width: 700px` rules
apply, pixel-checked against html's model at those columns). Not established: `resize` says
nothing about when it converts again (only what it shows if it does); the pages on the history
are laid out again when they come back (browse) but not converted again; a TLS step's page is
converted at the same columns (`ShowsResponse` covers it) but `ShowsHtml` is stated for plain
steps only, as before.

### Scripts (wave 29, pagescript: `specs/Scripts.antt`, `src/scripts.rt`)

An HTML page with inline scripts runs them. The session keeps one script engine and tree
(`Session.script: Option<Scripted>`) for the page shown, and drops it when the browser shows
another page. Scripts make no requests: the host has no network functions, and external scripts
(`src` set) are not fetched or run.

- `scripts_begin()`, called by the shell when a page has been shown (before `images_begin`): if the
  page is the HTML page last noted from a 2xx response (`page_html`, same address and depth) and
  has a script that runs (wave 38: `specs.scripted html = plan html` not empty; wave 29 had
  `any_inline (html.specs.scripts (tokenize html))`),
  its tree is built and its scripts and `DOMContentLoaded`/`load` listeners run (`dom::load_page`,
  budgets `page_limits`), and the browser shows html's document of the tree's serialization in
  place of the source's (`Browser::restyle`). `page_html` and the page's forms become those of
  the serialization, so the links, images, sheets and forms nav uses are those of the document
  shown. Clauses:
  - `plain`: `result ≡ false → self.new.browser ≡ self.old.browser`;
  - `none`: `specs.scripted self.old.page_html ≡ false → result ≡ false` (a page without inline
    scripts is shown exactly as before: with `plain`, the browser is untouched);
  - `shown`: `result ≡ true →` the engine `sc` kept is `self.new.script`, the browser is
    `browse.restyle old (specs.restyled target [] (specs.ser_full sc.engine.st.host.dom.nodes
    sc.engine.st.host.dom.shape.kids)) []` (html's `page_x` of dom's full serialization of the
    returned tree, `specs.restyled` being `print (to_document_x url texts (tokenize html))`),
    `page_html` is that serialization, and the engine is within the page budgets
    (`steps ≤ specs.page_steps`, `limit ≡ specs.page_heap`);
  - `kept`: the load, image fetch and jar are unchanged (wave 29 also kept the secure mark; since
    wave 38 the clause `padlock` says only `secure` after → `secure` before, since a refused
    mixed script clears it).
  The tree is `DomOk` by dom's type invariant (a tree within its node and byte budgets).
- `rerender()`: if the tree changed since it was last looked at, the browser shows html's
  document of the new serialization (with the sheet texts got so far) in place (`restyle`:
  scroll and selection kept; a text field being typed into stays so, a select keeps its choice).
  `shown`: `result ≡ true → … browser ≡ browse.restyle old (specs.restyled target sheet_texts
  (ser_full …)) fs`; `kept`: `result ≡ false → browser unchanged`.
- Events, through `Session::input`/`input_wait` (`script_note` before the browser's step,
  `script_after` after it): an input that activates link or control `k` (a press of the button
  on it; Enter, or Space on a control, on the selected one while not editing the address or
  typing) first writes the browser's field values into the tree (`value`, `checked`) and
  dispatches `click` at its element: a control's by its number (`dom::Dom::control_node`, the
  number in its field key), a link's by `dom::Dom::link_node` (the first `a` whose resolved
  `href` is the link's target). If a listener called `preventDefault`, a `Load` the step made is
  cancelled (`Browser::cancel`) and a `Submit` is skipped; otherwise a `Submit` first dispatches
  `submit` at the control's `form` element, and is skipped if that is prevented. Typing into a
  text field dispatches `input` when the value changed and `change` when typing stops. After any
  of these, `rerender`.
- `script_tick(now)`: the idle step (web: every tick, the clock is the monotonic clock in ms;
  desktop: 200 ms a tick). Timers due by the page's clock run, soonest first, at most
  `PAGE_TIMERS` (16) a tick, then `rerender`. A timer set by a listener counts from the last
  tick before it. `setInterval` is not provided. (Wave 41) First, if promise jobs wait in the
  page's engine (a budget cut a drain short: `pending_jobs() > 0`), the tick gives `EVENT_STEPS`
  and runs them (`dom::drain`); the timers due then share those steps. This is nav's only wave 41
  change, and it is forced: on an idle tick no other call reaches dom. Tested by
  `promise_jobs_resume_on_ticks`; `script_tick` still has no `ensures`.
- `take_script_log()`: the log lines (`console.log`, `alert: …`) and error lines not yet taken;
  web prints each as `web: console: LINE`, desktop as `desktop: web N: console: LINE`. The last
  `alert` taken is also kept (`script_alert()`) until the next input; web shows it on its status
  line (`alert: TEXT`), desktop only logs it.
- History: when the browser leaves a scripted page, its engine and tree are dropped and its
  source is kept (`kept_scripts`: address, depth, source; the last 8; entries at or below a page
  shown are dropped). Going back to it (`b`) reloads from that kept source: `scripts_begin` runs
  its scripts again from the start, and the page the history kept is shown again from the new
  tree (`restyle`: scroll and selection kept). Nothing is fetched again.

Budgets (`src/scripts.rt`, for 256 MiB test machines): `PAGE_STEPS` 1,000,000 steps for loading;
`EVENT_STEPS` 200,000 more steps for each event or tick that runs a timer; `PAGE_HEAP` 262,144
heap units (script's `Limits`; shared by all a page runs and never given back); depth 200
(script measured under ~400 B a level, so under 80 KiB of the 8 MiB main stack); 20,000 tree
nodes, 1 MiB of tree bytes, 64 KiB of log, 1,000 listeners and 1,000 timers.

What is proved and what is tested is listed below ("Mutation checks", "What is only tested",
"What is not established").

### Scripts in document order, and on the network (wave 38, netscript: `specs/Scripts.antt`, `specs/Images.antt`, `src/scripts.rt`, `src/images.rt`, `src/scriptnet.rt`)

Wave 38 replaces wave 29's "scripts make no requests" and "external scripts are not run".

**External scripts.** A page's script elements that run form its *plan* (`specs.plan html =
runs (ns_scripts (tokenize html))`): every `script` start tag with no `type`, or a JavaScript
one (`text/javascript`, `application/javascript`, `text/ecmascript`, `application/ecmascript`,
`application/x-javascript`, `text/x-javascript`, in any case), in document order; one with
`src` is external (its `src` as written), any other is inline (its text). nav builds the plan
over html's tokens itself because html's script listing (`style::scripts`) has no `type`
(reported). `async` and `defer` are ignored: every script runs in document order.
`specs.scripted html` is now `plan html` not empty (was: `any_inline (scripts (tokenize html))`).

- `scripts_begin()` builds the tree (`dom::load_start`, with `location`'s parts and
  `document.cookie`), queues the external scripts (`js.queue`; at most `MAX_SCRIPTS` (16), later
  ones are logged `script not fetched: URL (too many scripts)` and run empty) and runs what may
  run (`run_ready`). An external script the page may not use (`img_allowed`: an `http:` one on an
  `https:` page) is refused at once (`script refused: URL (not allowed on this page)`), runs empty
  and takes the page's Secure mark away. Images and sheets wait until the scripts have run
  (`images_begin` queues them only once `js.done`); the shell calls `images_begin` again when
  `script_loaded()` says the load ended.
- `run_one`/`run_ready`: the next script runs when the ones before it ran and it is ready (inline,
  or its fetch ended); after the last, `DOMContentLoaded` and `load` (`dom::load_end`), once. A
  budget running out ends the load.
- `image_next` gives the image slot first to the script queue (`script_next`), then to the
  requests (`req_next`), then to sheets and images. A script's fetch has the session's anchors,
  time, randomness and jar and a cap of `MAX_SCRIPT_BYTES` (1 MiB). `image_step` takes the body of
  a 2xx response at an allowed address (`take_got`) as the script's text, or logs why not
  (`script failed: URL (...)`, `script refused: URL (redirected to an address not allowed)`,
  the latter also taking the Secure mark away), and runs what may run (`script_ended`).

Clauses (the ordering theorem, in the style of `SheetTaken`):

- `run_one`, `ran`: `result ≡ true → js.ran' ≡ js.ran ++ [ specs.prog_at js.plan js.texts (length
  js.ran) ]` and that entry was ready: the n-th program given to the engine is
  `prog_at plan texts n` = the n-th plan entry's text if inline, else `texts[n]` (`specs.prog_at`).
  `idle`: nothing ran → `ran` unchanged. So `ran` is always a prefix of the plan's programs, in
  document order.
- `scripts_begin`, `planned`: `result ≡ true → js.plan ≡ specs.plan page_html` (the plan is the
  page's script elements that run, in document order); `fresh`: every text starts empty
  (`get_or js.texts k [] ≡ []`, proof `proofs/Scripts.antt`).
- `script_next`, `script`: when it sets up a fetch for entry k (`js.at ≡ Some k`), its target as
  asked is the entry's `src` (`specs.src_at plan k ≡ Some l.asked`); `allowed`: the fetch's
  address is that target resolved against the page (`images_for`) and allowed.
- `image_step`, `script` (plain steps): `sheet_at ≡ None → SheetTaken image js.at ev images_for
  js.texts js.texts'` (`SheetTaken` reused: a 2xx `Done r` at an allowed non-`https:` address sets
  entry i to `r.body`; anything else leaves the texts).
- `image_step`, `got` (plain and TLS steps alike): `sheet_at ≡ None → TextGot image js.at
  images_for js.texts js.texts'`: the texts change only by entry i becoming the body of a 2xx
  response r got by a fetch c (after the step) with the fetch's anchors and time, at an address
  the page may use, an `https:` one only over TLS, and over TLS with `SecureDone c r` (the server
  authenticated for the host of c's address, r parsed from the data it sent). This needs no
  description of the TLS step beyond `Secure::step`'s `done` clause, so it holds of https steps;
  the same lemma does not unblock `SheetTaken` for https (stated with `react`), but `got` is its
  https counterpart for scripts and could be added for sheets the same way.

Together: the program run for the n-th script element is its inline text, or empty, or the body
of a 2xx response to a fetch of its `src` resolved against the page, plain or authenticated TLS.
What is not one theorem: the composition across steps (that `js.at` names the entry whose fetch
`script_next` set up, and that nothing else writes `js.texts`) is by the `js` clauses of the
other functions (`rerender`, `run_ready`, `deliver`, `take_script`'s `beyond`), not by a stated
session invariant.

**`location`, `document.title`, `document.cookie`.** `location.href` (and `protocol`, `host`,
`hostname`, `port`, `origin`, `pathname`, `search`, `hash`) are the page's address's parts,
given to dom at load (`scriptnet::loc_pairs`). Setting `location.href` (or `assign`/`replace`),
`location.reload()` and `history.back()` are taken by `script_net` and returned to the shell
(`ScriptAsk::Go(url resolved)`, `Reload`, `Back`), which loads the address as if a link had been
followed, or presses `b`. A title a script sets (`document.title = …`, dom's wave-35 binding) is
the page's title (`page_title`) after each re-render; the shell logs `web: title T`; the page's
history entry is recorded once its scripts have run, so it carries a title they set while
loading (a later change is not recorded). `document.cookie` reads the jar's cookies for the page
without the HttpOnly ones (`cookie_text`); writing it puts a Set-Cookie value into the session's
jar as a response from the page would (`script_cookie`), except one marked HttpOnly or one with
the name of an HttpOnly cookie sent to the page; the fetches under way get the new jar
(`share_load`/`share_image`). Writes are taken after the task: a read in the same task does not
see them.

**`fetch` and `XMLHttpRequest`.** dom's prelude provides promises (a job queue drained after each
task: script, event, timer, answer; wave 41: the engine's promises and queue, see dom's README), `fetch` with `Response` and `XMLHttpRequest` (asynchronous),
each request going to the browser through dom's `Net::out`. `script_net()` (the shell calls it
after each message) takes them: a request is accepted onto `js.reqs` if it is GET or POST, of the
page's origin (`same_origin`: scheme, host in any case, port with defaults), with only
allow-listed headers (`Accept`, `Accept-Language`, `Content-Language`, `Content-Type`), and at
most `MAX_REQS` (16) wait; otherwise it is refused: answered at once as failed (`dom::net_done`
status 0: the promise rejects with `TypeError`, `onerror` runs), logged `fetch refused: URL
(why)`, and the page loses its Secure mark. Accepted requests are fetched in order through the
image slot with the session's jar (`req_next`: `Secure::new`/`new_post`), and the answer, with
any status, its headers and body, goes to the page (`deliver`); one redirected to an address not
of the page's origin is answered as failed (and the mark goes).

Clauses:

- `script_net`, `padlock`: `self.new.secure ≡ true → self.old.secure ≡ true` (a script request
  never gives the mark); `refused`: `result.refused ≢ 0 → self.new.secure ≡ false`; `marks`
  unchanged.
- `scripts_begin`, `padlock` (the same; was `kept`'s `secure ≡`); `req_status` (the answer to a
  request), `padlock`.
- `image_step`'s other clauses (`merged`, `shared`, `sheet`, `restyled`, `script`, `got`, `kept`)
  hold with the request branch: requests go through the same verified fetch path (`Secure`,
  `JarShared`, `Merged`).

### HTTP requests and the cache (wave 40, http2: `src/scriptnet.rt`, `src/images.rt`)

**Requests.** A script's `fetch` or `XMLHttpRequest` may now use GET, POST, PUT, DELETE and PATCH
(`verb_of`; HEAD is refused, "HEAD is not supported": `wire`'s parser frames a response by its
headers, which a HEAD response's Content-Length does not describe). A body with GET is refused.
Its headers are taken apart (`header_list`, `header_line`: a token name, a colon, a value of
field bytes trimmed; a malformed line refuses the request, "header not allowed"), the
Content-Type is set aside as the body's type, and a name that `fetch::forbidden` names (Host,
Cookie, Content-Length, Connection, `Sec-`/`Proxy-` names, ...) refuses the request. An accepted
request (`NetReq`) carries `verb`, `ctype` (a body with no type gets `text/plain;charset=UTF-8`,
the Fetch standard's type for a string) and `headers`; `req_next` hands them to the fetch
(`Secure::with_request`), whose `sent_request` theorem says what is written (fetch's README).

**The cache.** `Session::cache` is a `fetch::Cache` (memory only, one per session), used for the
page's scripts' GET requests (no body, method GET):
- `script_net` (in `net_round`): a request whose address the cache holds a fresh response for
  (`Cache::lookup` gives `Hit`, under the session's clock `clock_of(now)` and `tls` = the address
  is `https:`) is answered at once with it (`dom::net_done`), without a fetch. By fetch's
  `lookup-hit`, that response is one stored for that address less than its freshness lifetime
  ago, not `no-cache`, and, for an `https:` address, fetched over TLS.
- `req_next`: a request whose entry is stale or `no-cache` and has validators (`Revalidate`) is
  fetched with them (`Secure::with_validators`: `If-None-Match`, `If-Modified-Since`).
- `req_status`: for a GET answered at an address the page may use, a 304 renews the entry
  (`Cache::renew`) and the script gets the stored response (by `renew-ok`: an entry for that
  address, from TLS for an `https:` one); a 304 with no entry is given as is; any other response
  is offered to the cache (`Cache::store`, under the final address after redirects and whether it
  came over TLS).
- `script_net`'s `padlock`, `refused` and `marks` clauses and `req_next`'s and `req_status`'s
  clauses are unchanged in wording and still proved; a hit never gives the Secure mark.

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

`content_type`, `media`, `is_doc`, `is_html` (with `opening`, a byte machine `opening_step` that
keeps the first 14 bytes after leading white space), `is_text`, `pre` (a byte machine,
`pre_step`), `render` and `shown_for` each equal their spec function. In `specs.render`, the HTML
case is `print (html_page body url)`, where `html_page body url` is `html`'s own
`to_document url (tokenize body)`, the spec of `html::page`, and `print` is `doc`'s.

### The session (`specs/Session.antt`)

Below, `l` is the load under way before the step, `m` its fetch machine (`machine l`, which is
`l.fetch.core.fetch`, the `fetch::Fetch` inside the `Secure`), and `g` is `fetch`'s `react m ev`,
the machine's step. A **plain step** (`PlainStep l ev`) is one whose URL is `http:` before and
after the event (`m.transport ≡ Plain` and `g.transport ≡ Plain`): by `Secure::step`'s `plain`
clause it is exactly the machine's step, so the clauses written for `fetch::Fetch` before this
change hold of it unchanged. They now carry `PlainStep` as a premise (see "What is not
established" for what that leaves out).

- **`begin`, `web`** and **`https`**: if the resolved address `u = specs.resolve page.target asked`
  is `http:` (resp. `https:`), then the load under way afterwards is `Started`: for `asked`, at `u`,
  with the machine `fetch`'s `fresh u params` allowed TLS (`tls = true`, what `Secure::new(u)`
  gives), and the session's anchors and time (`l.fetch.core.anchors ≡ self.old.anchors`,
  `l.fetch.core.now ≡ self.old.now`). With fetch's `url` clause (`HoldsUrl`: transport `Tls` and
  port 443 by default exactly for `https:`) and its `inputs` clause, the connection is made to the
  host and port of `u`, and the request written is exactly `wire::write_request "GET" host path`.
  This is **which request a `Load` turns into**.
- **`begin`, `answered`**: any other address is answered at once, under `u`, if the browser was
  waiting for `asked`. The page shown has target `u`, the page before goes on the history, no load
  is under way, and the page is marked not secure (`self.new.secure ≡ false`).
- **`begin`, `trust`**; **`fetch_step`, `trust`**: the session's anchors and time do not change.
- **`fetch_step`, `shown`** (`ShowsResponse`, every step, plain or TLS): if the step returns
  `Shown` and the browser was waiting for `l.asked`, there are the fetch's state `c` after the
  step and a response `r` such that
  - `c`'s anchors and time are the load's (so, by `begin`, the session's when the load began);
  - the page shown is `browse`'s `fresh_in b c.fetch.url (shown_for c.fetch.url r)` (laid out at
    the browser `b`'s columns and rows; `fresh` at 126 × 44), the page before
    goes on the history, and nothing is pending;
  - the mark is `c`'s transport: `secure ≡ true` exactly when it is `Tls`;
  - if the mark is secure, `fetch`'s **`SecureDone c r`**: the TLS session on the connection
    authenticated the server (`trust`'s `Authenticated`: the chain accepted for the session's
    server name under the anchors at the time, CertificateVerify checked under the leaf's key,
    Finished checked), under exactly the load's anchors and time; that name is the host of `c`'s
    URL, which is an `https:` URL (`UrlHost`); and `r` is `wire`'s `parse_http` of the
    application data the session reported, from its start (`D` with `received ≡ D ++ E`), its
    body within the cap.
- **`fetch_step`, `https`** (`HttpsSecure`): a page shown from a response at an `https:` address
  (`classify page.target ≡ Https`) is marked secure, so `shown` gives it `SecureDone`. With
  `shown`, this is **an `https:` page is shown only when the server was authenticated for its
  host under the session's anchors and time, and the mark says secure exactly for pages that
  came over TLS**. The mark comes from the fetch's transport, not from the URL text.
- **`fetch_step`, `error`** (`ShowsError`): a failure is shown under the fetch's address after the
  step, the page before on the history, marked not secure.
- **`fetch_step`, `goes`** (`Goes`): while the step returns `Working` the browser is unchanged and
  the load goes on for the same target and address, with the same anchors and time; otherwise no
  load is under way.
- **`fetch_step`, `done`** (`ShowsDone`, plain steps): if `g` returns `Done r` and the browser was
  waiting for `l.asked`, then the page shown is exactly `browse`'s `fresh_in b g.url (shown_for
  g.url r)` for the browser `b` before the step. With `fetch`'s `answer` clause (r is `wire`'s `parse_http` of exactly the bytes the
  connection delivered, in order), this is **the page shown for an `http:` target is `render` of
  exactly the body `fetch` returned for it**. That the "Not authenticated" check does not fire on
  a plain step is the lemma `plain-done` (`lemmas/Url.antt`): from `Secure`'s invariant
  (`Bound`'s `HoldsUrl`, read in `plain_url`), a machine on the `Plain` transport that holds a
  connection is at a URL that `wire::parse_url` reads as not `https`, and by `wire`'s parser
  (`parse-https`, `after_scheme-https`) such a URL does not start with `https://`.
- **`fetch_step`, `html`** (`ShowsHtml`, plain steps, lemma `done-html` in `lemmas/Html.antt`,
  from the `done` clause): if `g` returns `Done r`, the browser was waiting for `l.asked`, and `r`
  is HTML as `render` decides it, then, with `u = g.url`:
  - `parse b'.page.bytes ≡ status_doc r.status (html_page r.body u)`: the document shown is
    exactly `html`'s document of the body at `u` (under the `HTTP 404` heading if the status is
    not 2xx). From doc's `parse-print` round trip and `html`'s `document-normal` (lemma
    `shown-html`; the heading is one line, `status-one`);
  - the page's lines are `layout b.columns` of that document (the browser's columns before the
    step; 126 for a browser made by `Browser::new`), and its target is `u`;
  - `Each (LinkFrom u (tokenize r.body)) (parse b'.page.bytes)`: every link line's target is
    `html`'s `link_target u h` for an `href` value `h` of an `a` start tag of the body;
  - on a 2xx status, `doc_words (parse b'.page.bytes) ≡ hwords (visible (tokenize r.body))`.
- **`fetch_step`, `requested`** (`FromRequest`, plain steps, lemmas `done-url` and `done-held`):
  on the step that returns a response, the machine's address is the one it held before the step
  (`g.url ≡ m.url`), and it held a connection then.
- **`fetch_step`, `failed`** (`ShowsFailed`, plain steps): a failure is shown under `g.url`, and
  the page before goes on the history.
- **`fetch_step`, `kept`** (`Kept`, plain steps): while `g` is pending, the browser is unchanged
  and the load goes on with the machine `settled g` (same target and address). When the fetch is
  over, no load is under way.
- **`fetch_step`, `stack`** (`StackRan`, plain steps): the stack was stepped on exactly the inputs
  `g` decided, in order (`fetch`'s `Ran`). With no load, the stack is not stepped at all. The
  program's `/net` contract rests on this clause.
- **`cancel`**: no load under way, and the browser waits for nothing (`pending ≡ None`).
- **`resize`** (wave 9): `browser ≡ browse`'s `resize self.old.browser columns rows` (`browse`'s
  `top` and `selection` clauses say what that keeps), and the load under way, the parameters,
  anchors, time, mark and marks are unchanged (`kept`).

Restated in wave 9: `ShowsResponse`, `ShowsDone` and `ShowsHtml` say `fresh_in b` / `layout
b.columns` instead of `fresh` / `layout view_columns`, since the browser now has a size; for a
browser of 126 × 44 (`Browser::new`) they say the same as before. Mutation check: `Session::resize`
passing the rows as columns and the columns as rows: its `browser` clause fails.

What `browse` adds for this (additions only; every earlier clause stays): `Browser::arrive`
(`value` against `specs.arrive`; `arrived`: the answer for the pending target shows `fresh shown
bytes` under `shown`; and the invariants), `Browser::cancel`, `Browser::pending`, and the lemma
`arrive-pending`.

### Cookies (wave 18, `specs/Session.antt`, `lemmas/Cookies.antt`)

`Session` has a `jar` (`jar::Jar`, memory only, empty at `new`).
- **Starting fetches**: every fetch the session starts gets a copy of the jar and the clock
  `clock_of(now)` (`Secure::with_cookies`). That covers a page (`start`), a form's submission
  (`submit`) and an image (`image_next`).
- **Taking the jar back**: after each step of the page's or the image's fetch, the session's jar
  becomes that fetch's jar (`Secure::jar`). So cookies set by a response, a redirect included,
  reach the next fetch.
- **One jar for both fetches (wave 19, `specs.JarShared`, `specs.Merged`)**: after each step of
  one fetch, the *other* fetch under way is given a copy of the session's new jar
  (`Secure::set_jar`, an addition to `fetch`; `share_image`, `share_load`). So every fetch under
  way always holds the session's jar, and each step starts from it: a cookie set on the image's
  fetch is no longer lost when the page's fetch steps next, or the other way round. Clauses:
  - `fetch_step` and `image_step`, **`shared`**: `JarShared self.new.jar self.new.load
    self.new.image`: the page's fetch and the image's fetch (each if under way) hold exactly the
    session's jar (`HeldBy j l`: `(machine l).jar ≡ j`).
  - `fetch_step`, **`merged`**: `Merged self.old.load ev self.old.jar self.new.jar`: with no load
    the jar is unchanged; on a plain step the new jar is `(settled (react (machine l) ev)).jar`,
    the jar of the machine after the step, into which `fetch`'s `conclude_with` puts every
    response's Set-Cookie headers (`jar_take`, redirects included). `image_step`, **`merged`**:
    the same for the image's fetch (`self.old.image`).
  - `begin`, `submit`, `cancel`, `resize`, `image_next`, `images_begin`, `images_stop`,
    **`shared`**: `JarShared` before implies `JarShared` after (a fetch they start gets a copy of
    the session's jar, and they change neither the jar nor the other fetch).
  Together: from `Session::new` (no fetch: `JarShared` holds) through these methods, the machine
  a step starts from holds the session's jar, so by `merged` the session's jar after the step is
  the session's jar before it with the step's Set-Cookie headers applied. `input` (which calls
  `begin`), `begin_wait` and `store_arrived` carry no `shared` clause (they start a fetch with a
  copy of the jar, as `begin`, or none; not stated). On a TLS step `merged` says nothing (as for
  the other clauses, `Secure` describes no TLS step of its machine), but `shared` still holds.
  Mutation checks (built, failing, restored): `fetch_step` not sharing the jar with the image's
  fetch (`shared` fails); `image_step` not taking the jar back from its fetch (`merged`/`held`
  of `image_step_in` fail).
- **`clock_of t`** reads t as YYYYMMDDHHMMSS and gives seconds since 1970, through wire's
  `civil_seconds`. It is 0 if a field is out of range. Proved `≡` the spec `clock_of`.
- **Restated: `Started` and `Posted`**. Both gain the jar j:
  - the fetch is `record (fresh u p) { tls = true; jar = j; clock = clock_of t }`, with
    `post`/`body` too for `Posted`;
  - `begin` (`web`, `https`), `start` and `submit` state them with `self.old.jar`.
- **Lemmas for the no-cookie case**: `started-no-cookies` and `posted-no-cookies`. With j empty,
  the fetch's request is `sent_request_plain`, the wave-17 request, byte for byte.
- **Mutation**: `start` giving the fetch `Jar::new()` instead of the session's jar fails
  `session-impl-Session-start`.

### Forms (wave 17, `specs/Form.antt`, `src/form.rt`, `src/formview.rt`)

API: `form::submission(page, form, values, pressed) -> Result<Submission, SubmitError>` (with
`urlencode`, `serialize`, `form_data`); `Session::page_forms()` (html's `forms` of the page shown,
kept by `note_title` through `render::forms_for`, which is empty unless the page is HTML);
`Session::submit(sub) -> Option<Loading>`; `formview::FormView` (the panel the programs open with
`f`: `new`, `key`, `request`, `lines`, `draw`, `set_message`, `selected`, `value`, `editing`).

Proved (each the default tactic on the code against the spec, or the lemma named):
- `submission`, `value`: the request is exactly `specs.submission page form values pressed`. The
  spec: an action that is not `http:`/`https:` is refused (`NotWeb`); an `https:` page whose form
  goes to an address that is not `https:` is refused (`Insecure`); a POST goes to the action
  without its fragment with the body `serialize (form_data …)`; a GET goes to the action without
  its fragment and query, then `?` and the same serialization, with no body. `form_data` lists in
  page order the text and hidden fields (name, the value typed or the field's own) and the submit
  button pressed (no other button, no unnamed control, no shown-only control); `serialize` is the
  URL Standard's `application/x-www-form-urlencoded` serializer (`name=value` joined by `&`; space
  as `+`; `*-._`, digits and letters kept; any other byte `%XX`, upper-case hex).
- `decode-encode` (`lemmas/Form.antt`): for any bytes `b`, `urldecode (urlencode b) ≡ b`, where
  `urldecode` (spec only) reads `+` as space and `%XX` as its byte.
- `Session::submit`: `started` (`Posted`): the new load is for the submission's address, its
  fetch is the unstarted secure fetch of that address with `post` and the body (empty for a GET),
  with the session's anchors and time; `pending`: the browser now waits for exactly that address
  (`Browser::expect`), nothing else of it changes; `params`, `trust`.
- `FormView::draw`, `outside`: no pixel of the surface outside the panel's rectangle changes
  (from `gfx`'s `blit` clause); `size`.

Mutation checks (each applied, built, restored): `+` added to the kept bytes (spec and code):
`decode-encode` fails. The load made by `Session::submit` with `Secure::new` instead of
`new_post` (a GET): `started` fails. The panel copied at `(y, x)`: `outside` fails.

Only tested: the panel's keys and lines (`FormView::key`, `lines`: n/p round the controls, Enter
edits a text field or submits by a button, typing and Backspace, Enter while typing submits with no
button) and the programs' routing, by `tests/forms.py` (GET typed, GET by button, POST typed, POST
by button, an https page's form to http refused) and `src/tests.rt` (`form_submissions`). The
dumps `build/forms-{a,b,c}.ppm` are not compared with a model.

Not established (wave 17; wave 19 adds the in-page path, above, whose values are proved to be
those shown): that the values a submission sends are the ones the panel showed is by
construction (`request` passes the panel's values to `submission`), not a clause; the panel
replaces the brief's "n/p selection inside the page": fields are listed in a panel, not drawn in
the page's text (html's document has no field blocks, so a field's label text is in the page and
its box only in the panel). Not supported: `multipart/form-data`, `enctype`, checkboxes, radios,
selects, files, a textarea's text content (its initial value is its `value` attribute), the
button's own label text (a `<button>` shows its value), `formaction`, character sets other than
the page's bytes.

### Forms in the page (wave 19, forms2: `specs/Form.antt`, `lemmas/Shown.antt`, `src/form.rt`)

The browser shows a page's controls in the page (html's field blocks, keys `l` + four-digit
control number) and asks for a submission with `browse::Effect::Submit(j)` (Enter in a text field
or on a submit button). `Session::input`/`input_wait` hand it to `Session::submit_field(j)`:
`form::field_submission(page address, page_forms(), doc::fields of the bytes shown, key of control
j)`; the request goes to `Session::submit` (so `Posted`, `pending`, the jar as for the panel), and
`Outcome::submitted` (new field) carries a copy of the request, or the refusal, for the program's
log.

`field_submission page fms fs k` (spec): `key_num k` (the key's bytes 1-4 as digits) is the
control number; `form_at fms n` walks the forms (control numbers form after form, as html's
`controls (forms_of …)` counts them) to the form holding it and its place `r` there; the values
are `vals_go`: for field `i` of that form, the value of the first field block whose number is
`n - r + i` (`shown_of`), else the field's own value; the button pressed is `r` if the key's
letter is `s`, else none. Then wave 17's `submission` (unchanged, so all its clauses apply: GET/
POST, `NotWeb`, `Insecure`, `form_data`: checked boxes/hidden/... as before).

Proved: `field_submission`, `value` (code = spec) and **`shown`**: `ShownSub page fms fs k res`:
the result is `submission page fm vs p` for the form `fm` that `form_at` finds, `length vs ≡ length
fm.fields`, and for every field `i` of the form shown in the page (`shown_of fs (n + i) r ≡ Some
w`), `get_or vs i [] ≡ w`: **the value submitted for it is the value shown**. Lemmas `vals-len`,
`vals-get`, `field-sub-shown`. With html's `fields` clause (a field block numbered `m` is the
`m`-th control of `forms_of`, its value that control's at load) and browse's (only typing changes
a value, in the bytes shown), this is "submitted = shown" from the page's HTML to the request.
Mutation check: `vals_go` taking the field's own value even when one is shown: `vals-get` fails.

The wave-17 statements are kept as they were (`submission`, `form_data`, `Posted`): the in-page
path calls them unchanged, so for forms of text, hidden and submit controls only, the request is
the wave-17 one with the values shown.

Kept: the `f` panel (`formview`), as before (a second way to fill and submit a form).

Tested: `src/tests.rt` `field_submissions` (two forms, a hidden field never shown, Enter in a
text field, a button, a control of no form); `tests/forms.py` on the network.

Not established: that `page_forms()` are the forms of the bytes shown (nav keeps the last
response's forms; a page brought back by `b` has none, so its controls do not submit); checkboxes,
radios, selects (html shows checkboxes/radios as controls only shown, with no state).

### Checkboxes and radio buttons (wave 21, forms3 step 1)

`form_data` (`kind_entry`): a `PasswordField` is sent like a text field; a `CheckField` or
`RadioField` is sent only when `on`, as `(name, or_on value)` (`or_on`: an empty value is `on`;
html cannot tell it from a missing one). `field_submission` now submits `shown_form fm fs n r`:
the form with each checkbox/radio's `on` as its field block shows it (`key_on`: letter `C` or
`R`), else as loaded (`ons_go`, code `shown_form`).

**Restated (wave 21): `ShownSub page fms fs k res`** was "res is `submission page q.0 vs p`, `vs`
the values shown"; now `res` is `submission page fm2 vs p` for a form `fm2` with `SameBut q.0
fm2` (same action, method, and fields' kind, name, value; only `on` may differ) and, for every
field `i` shown (`shown_key fs (n + i) r ≡ Some kk`), `(get_or fm2.fields i no_field).on ≡ key_on
kk`, besides the old value clause: **the values and checked states submitted are those shown**.
The wave-19 statement is kept as a proved reduction, lemma **`field-sub-plain`**: for a form with
no checkbox or radio button (`plain_fields`), `res ≡ submission page q.0 vals p` exactly as
before (`shown-plain`: `shown_form` changes nothing). Lemmas `ons-len`/`-kind`/`-name`/`-value`/
`-on`, `shown-same`, `field-sub-shown`.

Choosing a radio button: `Effect::Choose(j)` goes to `Session::choose_field(j)`: the field
blocks of the bytes shown become `form::choose(page_forms(), fs, key of j)` and the browser
shows them (`put_fields`). `choose` (`specs.choose`, `pick_one`, `in_group`): if the key is a
radio button's (`r`/`R`) and `form_at` finds its form with a radio field there, the block
numbered as the key becomes `R`, every other radio block of the same form (number within its
range) whose field is a radio button with the same non-empty name becomes `r`, all else (and
every value) unchanged; otherwise nothing changes. Proved: `value` and **`chosen`**
(`ChooseOk`: as many blocks; each block as `PickOk` says; unchanged when the key is not a radio
button's or no form holds it), lemmas `pick-ok`, `choose-ok`. Mutation checks: `on_of` ignoring
the shown key (spec and code): `field-sub-shown`'s on-clause fails; the chosen block retagged `r`
(spec and code): `pick-ok` fails. Tested: `tests.rt` `checks_and_radios_submitted`;
`tests/forms.py` (`/checks.html`: the server got exactly the states shown, and as loaded).

Not established: that the blocks shown are only ever changed by typing, toggling and `choose`
(browse's and nav's steps are proved one by one, not as one statement over a session); `choose`
assumes `page_forms()` are the forms of the bytes shown (see wave 19 above).

### Selects (wave 21, forms3 step 2)

html's `SelectField` has its options (text, value) and the one chosen (`pick`); its block's key is
`o` + number + chosen option's number. `form_data` sends a select as `(name, value of the option
chosen)` (`kind_entry`; nothing if it has no options). `shown_form` also sets a select's `pick`
from its block's key (`sel_key`, `key_pick`: bytes 5-8; `pick_from`). `ShownSub` (restated above
in this wave) gained `opts` in `SameBut` and the clause: for every field shown with a select's key `kk` (`sel_key kk`),
`fm2`'s pick is `key_pick kk` — **the option submitted is the one shown** (lemma `ons-pick`). Enter or Space on a select gives `Choose(j)`; `form::choose` then replaces the
select's block by html's block of the same control with its next option (`next_field`: `(p + 1)
% length opts`; `cyc_one`, `cyc_all`; html's exported `ctl_key`/`ctl_value`). `ChooseOk` gained
the clause `CycOk` (that block becomes `(ctl_key n c2, ctl_value c2)`, every other block stays),
and its "nothing changes" clause the hypothesis `sel_key k ≡ false`. Lemmas `cyc-ok`, `choose-ok`.
`plain_fields` excludes selects (so `field-sub-plain`, the wave-19 statement, covers forms with
text, password, hidden, submit and shown controls only). Mutation checks: `pick_from` ignoring the
key (spec and code): `ons-pick` fails; `cyc_one` keeping the block (spec and code): `cyc-ok`
fails. Tested: `tests.rt` `selects_submitted_and_cycled`; `tests/forms.py` (`/checks.html`'s
select, cycled once, submitted as shown, and as loaded). The `f` panel shows a select as shown
only and submits its option chosen at load.

### Textareas (wave 21, forms3 step 3)

Nothing new in nav: a textarea is a `TextField` whose value is its text (html); `field_submission`
sends the value shown (`vals_go`), so the initial text is submitted with its line feeds as spaces
(as shown), and typed text is added on the same line. Tested: `tests/forms.py` (`/checks.html`'s
note, two lines at load, " ok" typed: `note=no+sugar+ok`; as loaded `note=no+sugar`).

### Reset (wave 21, forms3 step 4)

html's `ResetField` (key `x`) is never sent (`kind_entry … = []`). Enter or Space on it gives
`Choose(j)`; `form::choose` then resets its form: every block whose control is one of that form's
(`in_form`: its number is within the form's range, by `form_at`) becomes html's block of that
control as loaded, `(ctl_key m c, ctl_value c)` with `c` the form's field as `page_forms()` has it
(`fresh_of`; `reset_one`, `reset_all`); blocks of other forms stay. `ChooseOk` gained the clause
`RstOk` and its "nothing changes" clause the hypothesis `reset_key k ≡ false`. **`reset-fresh`**
(`lemmas/Shown.antt`): if `form_at fms n` finds the form, a block `(k, v)` is a freshly loaded
page's block (`FreshBlock fms k v`: `k = ctl_key m c`, `v = ctl_value c`, `c` the m-th control of
`controls fms`, `m < 10000`, which is exactly html's `fields` clause (`FieldFrom`) when `fms =
forms_of base toks`), and the block `kv` shown has the same number (`key_num kv.0 ≡ key_num k`)
in that form, then `reset_one … kv ≡ (k, v)`: **after a reset, the form's blocks are the freshly
loaded page's**. Lemmas `key-num-ctl` (html's key reads back as its number), `form-at-ctl` (field
i of the form `form_at` finds is control `n - r + i` of `controls fms`), `form-at-le`,
`choose-ok`, `rst-ok`. Mutation checks: `fresh_of` one field off (spec): `reset-fresh` fails;
`reset_one` keeping the block (spec and code): `rst-ok` and `reset-fresh` fail. Tested: `tests.rt`
`reset_restores_loaded_blocks` (typed, cleared, cycled, another form's block kept);
`tests/forms.py` (`/checks.html`: changes, reset, dump `forms-h`, then the button sends the values
as loaded).

Not established: that the blocks shown keep their numbers (browse only retags a key's letter and
nav's `choose` keeps numbers, step by step; not stated over a session), and that `page_forms()`
are the forms of the page shown (wave 19).

### Forms kept with the history (wave 21, forms3 step 5)

When the page shown is left for a new one (`show`, the history grows), its forms (`forms`, with
the address and depth they belong to, `forms_at.page`, `forms_at.depth`) go on `forms_at.noted`
(`note_left`), beside its mark on `marks`; going back pops them (`restore_one`, clause `popped`)
as it pops marks. So a page brought back with `b` submits and resets again. **`page_forms`**'s new
clause `shown`: the forms given are none, or `forms` with `forms_at.page` the address of the page
shown and `forms_at.depth` its history depth. Not established: that `noted` stays as long as
the history and in step with it (`input` pops one for each page the history loses, as for
`marks`; tested). `take_image`'s `shown` clause is now proved by hand (`proofs/Images.antt`): the
tactic stopped finding it once `Session` had the new field. Tested: `tests.rt`
`forms_come_back_with_the_page`; mutation checks: `restore_one` dropping the forms fails its
`popped` clause; `page_forms` ignoring the depth fails its `shown` clause; `tests/forms.py` (the sign-in page, back with b, submitted
again: `user=bob&pw=s3cret&t=7&go=Sign+in`). Hidden inputs: `hidden-sent`
(`lemmas/Shown.antt`): a hidden input's entry is its own name and value, whatever block is shown.

### What the browser remembers (wave 36, persist)

All in `src/persist.rt` and `src/session.rt`, proved by the build (`specs/Persist.antt`):

- **What is written** (`Persist::save_bytes`, clause **`value`**): `result ≡ specs.save_due
  (specs.saved_bytes base visits cmds jar) written`, where `saved_bytes` is `profile.encode` of
  `specs.saved_profile`: the profile whose cookies are `profile.keep_cookies` (the newest 1000
  that fit) of `specs.persistent jar` (the jar's cookies with an expiry: session cookies are not
  saved), whose history is `specs.hist_after base.history visits` (the old history with this
  session's visits recorded oldest first, profile's `record`), and whose bookmarks are
  `specs.marks_after base.bookmarks cmds` (the old bookmarks edited by this session's commands in
  the order given, profile's `add_bookmark`/`remove_bookmark`); `save_due` is `None` when those
  bytes equal the bytes last written. The caller writes the bytes with
  `profile::save_plan` (system/profile's theorems about the disk operations).
- **Load then save with no activity writes nothing** (`save_bytes`, clause **`idle`**): with no
  visits, no commands, the jar's persistent cookies kept equal to the loaded ones and `written`
  the encoding of the loaded profile (as `fresh` and `from_file` leave it, clauses `start`), the
  result is `None` (lemmas `saved-idle`, `save-idle`, proof `bytes_eq-refl`).
- **What is loaded** (`from_file`, clauses **`base`**, **`ok`**, **`start`**): the profile is
  `profile.decode` of the bytes read (`specs.loaded_from`), the empty profile if they do not
  decode, and the flag says which.
- **Recording** (`visit`, clause **`visits`**: `visits ≡ a_visit url title time ∷ old`;
  `toggle_bookmark`, clause **`cmds`**: `cmds ≡ specs.toggle_cmd old.now.bookmarks url title ∷
  old` (remove if the url is bookmarked, else add); both with **`kept`**: base, written and the
  other list unchanged; `Session::record_shown`, clause **`recorded`**: the visit is the page's
  address at `time`, with **`kept`**: browser, jar, load and mark unchanged).
- **The pages** (`history_page`, `bookmarks_page`): clause **`value`**, the bytes are
  `specs.doc_print (specs.history_doc p)` (`bookmarks_doc`); clause **`links`**:
  `specs.page_links result ≡ specs.visit_urls p.history` (`mark_urls p.bookmarks`): parsing the
  page back gives exactly the urls of the entries shown, in order (lemmas `history-normal`,
  `history-links`, `bookmarks-normal`, `bookmarks-links`, `visit-blocks-links`,
  `mark-blocks-links`, `one-line-ok`, `target-ok`).
- **Cookies loaded** (`cookies_for`, clause unnamed): `≡ specs.unexpired now base.cookies`.
- **Completion** (`complete`): `≡ specs.completions now prefix 8` (profile's `complete`).
- **Sharing** (`Session::share_with`, clauses **`traded`**: the session has the caller's jar and
  profile and the caller the session's; **`kept`**: browser and mark unchanged; **`shared`**:
  `specs.JarShared self.new.jar self.new.load self.new.image`, so the session's fetches hold the
  jar it got, and every later step keeps `JarShared` as before).

No earlier clause changed wording: `Session` gained a field, and the clauses that say what a
method keeps are stated with `record self.old { .. }` or list the fields they keep.

### Storage by origin and the engine clock (wave 54, webapi)

In `src/persist.rt`, `src/scripts.rt`, `src/scriptnet.rt` (`specs/Persist.antt`,
`lemmas/Persist.antt`):

- **The origin** (`persist::origin_of`, clause unnamed: `≡ specs.origin_of page`): for an address
  `wire::parse_url` reads (`http:`, `https:`), `specs.origin_key` of it: `[1]` for `https:` (`[0]`
  for `http:`), the port (written, else 443/80) as two bytes low first, the host; none for any
  other address (no storage is given or kept for it).
- **A page reads only its own origin's storage.** The pairs a page is given are
  `pairs_of (page_items storage page)` (`page_pairs`, clause unnamed; `session_pairs` the same
  over the session's `sstore`), and `page-own-origin`: `parse_url b ≡ Some u → page_items s b ≡
  items_of s (origin_key u)`; `page-no-origin`: no parse, no pairs. The key is exactly the origin:
  `origin-key-inj` (ports below 65536: `origin_key u ≡ origin_key v → u.https ≡ v.https ×
  port_or u.port u.https ≡ port_or v.port v.https × u.host ≡ v.host`), `parse-port-small`
  (`parse_url b ≡ Some u → port_or u.port u.https < 65536`, by unfolding `parse_url`,
  `after_host`, `with_port`, `with_path`, `parse_port`, `port_of`) and `same-origin-key` (both
  together for any two parsed addresses). So two pages share storage only if they share scheme,
  host and port.
- **What is saved is the encoding of exactly the stored pairs.** `Persist::put_store` (clauses
  `value`: `self.new.now ≡ specs.set_area self.old.now o its`; `kept`: base, visits, commands and
  written unchanged) is how scripts' `localStorage` changes reach the profile (`script_net`, after
  each task: `dom::take_store`, `items_of_pairs`); `store_of` (clause `value`: `items_of`).
  `save_bytes` clause `value` is restated: old `specs.save_due (specs.saved_bytes self.now.base
  self.now.visits self.now.cmds jar.now) self.now.written`; new `specs.save_due
  (specs.saved_bytes self.now.base self.now.visits self.now.cmds jar.now self.now.now.storage)
  self.now.written`, with `saved_profile b vs cs jar st = profile_of (keep_cookies (persistent
  jar)) (hist_after b.history vs) (marks_after b.bookmarks cs) st` (old: no `st`, three lists).
  Clause `idle` gained one hypothesis, `self.now.now.storage ≡ self.now.base.storage` (storage is
  new state a session can change; with it unchanged the old conclusion holds); `saved-idle` and
  `save-idle` are restated with `b.storage`. Profile's round trip then gives back exactly the
  stored areas.
- **sessionStorage** (`Session::sstore`): per origin for the session, never saved
  (`session_put`, clause: as profile's `set_area` on a profile holding only those areas).
- **The engine clock**: `Scripted::wall` (the RTC at load, ms); `scripts_begin` calls
  `Engine::set_time(wall)` and `script_tick` `set_time(wall + clock)`. `Math.random`'s seed
  (`seed_of`): the clock mixed with the first 8 bytes of the session's entropy.
- Mutation checks (each built, failed, restored): `origin_key` keying `https:` without a port
  as port 80 (`persist-origin_key` fails); `page_pairs` reading the area of `""`
  (`persist-page_pairs` fails); `save_bytes` leaving the storage out (`save_bytes` and
  `saved-idle` fail); the spec `origin_key` without the port bytes (`origin-key-inj` fails).
- Only tested: `storage_by_origin` (keys of http/https/explicit ports, a page given only its
  origin's pairs, the save decoding to them); tests/gweb.py's `store1`/`store2` (a page's
  `localStorage` count surviving a reboot, pixel-checked).

### The graphical browser's pictures (wave 52)

- `keep_picture`, `rest`: `self.new ≡ record self.old { rpics = self.new.rpics }`: keeping a
  picture changes nothing else of the session; so `take_image`'s clauses (which now call it) are
  proved as before (its proof gains the step through `rest`).

### Input events, history and geometry for scripts (wave 57)

**API (additions).**
- `events`: `Keys` (PS/2 set-1 scancodes to `KeyEv { down, key, code, mods, repeat }`, with
  `key_of_byte` for a shell that has bytes), `PointerState`; `Session::script_key(&KeyEv) -> bool`
  (keydown/keyup at `document.activeElement`, keypress for a character or Enter; true: canceled,
  the shell skips its own handling of the key), `script_move(n, x, y)` (mouseout/mouseover when
  the node under the pointer changes, mousemove), `script_down` (mousedown; default: the focus),
  `script_up -> bool` (mouseup; true: a click follows), `script_clicked` (dblclick within 500 ms),
  `script_focus`, `script_view(sx, sy, w, h)` (scroll at the document, resize at window, when they
  change), `script_form_ask` (a form a script submitted, `ScriptAsk::Submit(j)`; clause `kept`:
  only `script` changes).
- `history`: `Session::script_history(ask) -> (Option<ScriptAsk>, bool)` (after `script_net`:
  `pushState`/`replaceState` to the page's origin, `history.forward()`/`go(n)`, and a fragment
  navigation asked as `Go`); `fragment_nav(t) -> bool` (also used by `input` for a link to a
  fragment of a page whose scripts run); `script_forward() -> bool`; `script_take_scroll()`;
  `script_geometry(&Rendered, w, h)` (each node's box: the union of its own frags and those below
  it, from `render::Rendered` (public fields only); dom does not depend on render); `url_join`
  (`resolve` with the target's fragment kept), `frag`, `unfrag`, `frag_move`, `hist_req`.
- A same-document entry is an entry of the browser's history: `Browser::arrive` of the page's
  bytes under the new address (so `marks` and the noted forms grow with it as for any page), or
  `Browser::retarget` (browse, added) for `replaceState`. `Scripted::entries`/`ahead`/`hid` say
  which entries below and ahead are of the document. Going back to one (`script_after` →
  `doc_back`) keeps the scripts and fires `popstate` (and `hashchange` if only the fragment
  changed); forward (`script_forward`, the shell's forward) brings the next one back. `location`
  follows (`dom::set_loc`), `history.length` is the depth plus one plus the entries ahead.
- `gpage::node_under(g, x, y)` (`render::node_at`).

**Restated theorems.** None of the session's history clauses changed wording: a same-document
entry is made with `show` (clause `arrived`: the browser's history grows by the page shown, the
page is `fresh_in` the browser at the new address with the same bytes, nothing pending) or with
`Browser::retarget` (clause `value`: only the page's target changes), so `marks`, `restore_one`'s
`popped` and `input`'s popping of marks hold for same-document entries as stated.
`script_net`'s `marks` clause (`self.new.marks ≡ self.old.marks`) still holds because the history
requests are taken by `script_history`, after it.

**Only tested** (`nav_test`): `input_events_for_scripts` (scancodes, modifiers, auto-repeat, a
canceled keydown, mousedown and its focus, scroll, a form submitted by a script),
`history_within_a_document` (requests parsed, `url_join`, two pushes, back with `popstate` and the
entry's state, forward, a fragment with `hashchange` and a scroll asked, `replaceState`,
`location.hash`); gweb's pages (tests/gweb.py: a key-driven counter, a mouse-tracking box, a
pushState page with back and forward, a page reading `getBoundingClientRect` and `matchMedia`).

**Not established.** History requests are taken in order after the scripts' turn, and a
`location` assignment in the same turn is resolved against the address the turn began at;
`go(n)` for n < -1 goes one step back; a fragment navigation on a page without scripts loads the
page again (as before); forward after leaving the document reloads the address (as before); the
geometry is the box of the frags (an inline element's box is that of its text; margins are not in
it); no scroll restoration beyond the shells' own.

### Encodings (wave 62, tree item 2: `specs/Render.antt`, `src/render.rt`, `src/session.rt`)

A page is decoded to UTF-8 before anything reads it, by html's `decode_page` (byte order mark,
the Content-Type's charset, the `meta` prescan, else UTF-8): `page_text ≡ specs.page_text`
(`decode_page body ct`), `page_enc ≡ specs.page_enc` (html's `sniff`), `enc_name ≡
specs.enc_name` (`UTF-8`, `windows-1252`, `UTF-16LE`, `UTF-16BE`). Fetched scripts and sheets:
`sub_text ≡ specs.sub_text` (byte order mark; else the Content-Type's charset; else, for a sheet,
its `@charset "LABEL";` rule, UTF-16 meaning UTF-8; else the page's encoding), `got_text ≡
specs.got_text` (`sub_text` of a response), with `cs_scan ≡ specs.cs_scan` (invariant
`render-cs_scan`), `cs_rule`, `cs_label`, `cs_fix`, `sub_enc`. Wiring: `note_title` keeps the
decoded page as `page_html` (so the text browser's title and forms, the graphical browser's tree,
the scripts' tree and the sheets' links all see UTF-8) and its encoding as `Session::page_enc`;
`scripts_begin` sets `document.characterSet` from it (`dom::set_charset`); `take_got` and the
sheet and import fetches store `got_text` of the response.

Restated clauses (old wording, then new):

- `specs.render_c`'s HTML branch: `print (html_page_c cols body url)` became
  `print (html_page_c cols (page_text ct body) url)`.
- `ShowsHtml` (the `html` clause of `fetch_step`) and `shown-html-c`, `done-html`
  (`lemmas/Html.antt`): "the document shown is `html_page_c b.columns r.body url`", its links
  `LinkFrom url (tokenize r.body)` and words `visible_c … (tokenize r.body)` now say
  `page_text (content_type r.headers) r.body` for `r.body`.
- `SheetTaken l i ev page ts ts'` became `SheetTaken l i enc css ev page ts ts'`: the entry
  becomes `got_text enc css r` (was `r.body`); stated with `self.old.page_enc` and `css` true
  for linked and imported sheets, false for scripts. `Got anchors now i page ts ts'` and
  `TextGot` gained `enc` the same way (`set ts i (got_text enc false r)`, was `set ts i r.body`);
  `take_got`'s `taken` clause likewise.

**The UTF-8 identity** (`lemmas/Html.antt`, `render-c-utf8`): on bytes `body` that decode
without an error (`utf8_ok body ≡ true`), where neither the Content-Type nor the prescan names an
encoding (`after_bom (ct_enc ct) (prescan body) ≡ (0, 0)`) and that do not start with EF (a
UTF-8 byte order mark), `render_c cols ct body url` is the definition before wave 62 with the
base URL for `url` (`doc_base url body`, which is `url` when the page has no `base` element):
such pages show exactly as before. It uses html's `page-identity`, which html now also
offers to other crates as `Rattle.html.specs.Lemmas.Encoding` (a copy of `proofs/Encoding.antt`,
additive). Tested: `pages_are_decoded` (`src/tests.rt`): windows-1252 by Content-Type and by
`meta`, UTF-16 by byte order mark, UTF-8 unchanged, the text browser's page, and each fallback of
`sub_text`.

Not done: the encoding of a page shown again from history or the cache is not kept beside it (a
page shown from `page_html` is already UTF-8); `document.characterSet` for a page without scripts
is never read.

### Base URL, refresh, icon, srcset, SVG, render's paint and hit test (wave 62, tree items 3–5)

**Proved.** `doc_base ≡ specs.doc_base` (`src/render.rt`): `nav_base url (base_href (tokenize
text))`, where `nav_base url None = url` and `nav_base url (Some h) = resolve url h` (nav's own
resolver, `specs/Resolve.antt`; html's `base_href` is the first `base` element's `href`). The
text browser converts links against it, and `ShowsHtml` says so. Restated clauses (old wording,
then new):

- `specs.render_c`'s HTML branch: `print (html_page_c cols (page_text ct body) url)` became
  `print (html_page_c cols (page_text ct body) (doc_base url (page_text ct body)))`.
- `ShowsHtml` (`specs/Session.antt`, the `html` clause of `fetch_step`) and `shown-html-c`,
  `done-html` (`lemmas/Html.antt`): "the document shown is `html_page_c b.columns P U`, its links
  `LinkFrom U (tokenize P)`" became "… `html_page_c b.columns P (doc_base U P)`, its links
  `LinkFrom (doc_base U P) (tokenize P)`" (P the decoded page, U its address).
- `render-c-utf8` (`lemmas/Html.antt`): its conclusion `render_c cols ct body url ≡ print
  (html_page_c cols body url)` became `… (html_page_c cols body (doc_base url body))`: a UTF-8
  page with no `base` element shows exactly as before wave 62.

**Only tested** (`src/tests.rt`: `base_refresh_srcset_svg`, `w62_base_render`, `w62_refresh`,
`w62_srcset`, `w62_svg`; `tests/gweb.py` step 5d on the nucleus):

- The base also resolves the graphical browser's links (`Session::link_base`, used by `gclick`
  and gweb's status line), images (`Gpage` lay-out, `extra_targets`),
  external scripts (`scripts.rt`) and the refresh target. Sheets keep resolving against the page
  address (`images.rt`'s proved sheet clauses are unchanged).
- Meta refresh: `refresh_of(url, text, depth)` (`src/pages.rt`) is html's `refresh` of the
  page; the target (empty: the page itself) resolved against the base; refused unless `http://`
  or `https://` (ASCII case ignored); a wait over `MAX_REFRESH` (86400 s) refused, one under
  `MIN_REFRESH` (1 s) raised to it. `note_title` keeps at most one (`Session::refresh`, replacing
  any before it; none when the new page has none). `Session::refresh_due(ms)` arms it on its
  first call (due = ms + wait), forgets it when the page shown is no longer the page that set it
  (any navigation cancels it), and hands its address over once when due. gweb and the desktop
  call it each tick and load the address as a link (gweb logs `gweb: refresh URL`).
- The icon: `icon_url` is the first of html's `icons` resolved against the base, fetched with the
  page's images (`image_targets(bytes, extra)`, deduplicated, at most `MAX_IMAGES`), kept as a
  picture, and `icon()` scales it to 16 × 16 by nearest neighbour (`scale16`). gweb and the
  desktop draw it after `browse::compose`, at the right end of the address field (x = width −
  24, y = 8), pixels at least half opaque. `browse::compose`'s proved clauses are not changed:
  the icon is drawn over the frame they describe.
- srcset/sizes: `img_src` is html's `pick_source` (viewport `SRCSET_VW` = 1024, 1x) of the
  `img`'s `srcset`, `sizes` and `src`; inside `<picture>`, of the first `source` (before the
  `img`) with a `srcset`, no `media`, and no `type` or a PNG/JPEG/GIF type. `loading=lazy` is
  ignored: every image is fetched.
- SVG images: `decode_picture` draws a body that starts (after white space) with `<svg` or
  `<?xml` with `svg::parse`/`svg::render` at `svg::size` (no fonts: text in an SVG image is not
  drawn), at most `MAX_PIXELS`.
- Inline SVG: before lay-out, `inline_svgs` replaces each outermost element in the SVG
  namespace named `svg` (at most 64) by an `img` (`src` `about:inline-svg/N`, with the element's
  `width`, `height`, `class`, `id`, `style`) whose picture is the element serialized by dom's
  `outer_full`, the mixed-case SVG attribute names restored (`viewBox` and 13 more), and drawn
  by `svg` with the page's fonts; render lays it out as a replaced element.
- Item 5: gweb and the desktop paint with render's `paint_page_f` (the focused control's ring is
  render's) and hit-test with render's `node_at_s` (`node_under`, `gclick`); nav's own ring is
  kept only for a focused link (render's `paint_page_f` rings controls, not links).

**Not established.** No proof of the refresh timing, the icon, srcset choice in the graphical
browser, or inline SVG. The page's scripts see the `svg` element (the replacement is made on
the lay-out copy only). `media` on `source` is not evaluated (such sources are skipped);
`image/svg+xml` and WebP types are skipped. An SVG image's `<text>` is not drawn. A refresh on
a page restored from history is not re-armed.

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
| `render`, `value` | HTML converted against the content type instead of the URL (code only) | fails: `render-render` |
| `is_html`, `value` | the sniffed prefix `<htm` (4 bytes) instead of `<html` | fails: `render-is_html` |
| `fetch_step`, `html` | HTML converted against the content type instead of the URL, spec and code | fails: `shown-html` (the statement is false: links resolve against another base) |
| `fetch_step`, `html` | a byte `x` printed after the HTML document, spec and code | fails: `shown-html` (the bytes no longer parse back to the document) |
| `fetch_step`, `html` | the words part claimed for every status, not just 2xx (spec), with the proof's `rw` on the success test removed | fails: `status_doc` does not reduce without the 2xx test (a 404's heading adds words) |
| `browse`: `arrive`, `arrived` | the page shown under the target asked, spec and code | fails: `arrived` |
| `requested` (`FromRequest`) | the spec says the connection is held after the step | fails: the proof does not fit |
| `requested` (`FromRequest`) | the spec says the address is the one first asked | fails: the proof does not fit |
| `done-url` | `fetch`'s `done` clears the address, in fetch's spec and code | fails, but on a `grind_qf` step limit. It may be fetch's own proofs failing, so this is **not a clean check** of `done-url` |
| `fetch_step`, `shown` | every response marked secure (`show(.., true)` for `show(.., tls)`) | fails: the proof of `returns-clause-shown` (the mark is no longer the transport) |
| `fetch_step`, `https` | the "Not authenticated" check removed (`if false`) | fails: `returns-clause-https` |
| `fetch_step`, `error` | error pages marked secure | fails: `returns-clause-error` |
| `begin`, `https` | an `https:` target answered at once with a page instead of a fetch | fails: `begin`'s `returns-clause-https` |
| `begin`, `https` (via `start`) | the fetch given no anchors (`Vec::new()` for the session's) | fails: `start`'s `clause-started` |
| `show`, `arrived` (the mark) | the mark not set on arrival | fails: `show`'s `clause-arrived` |
| `is_https`, `no` | `is_https` answers false for `https:` | fails: `is_https`'s own clause |

| `scripts_begin`, `none` (wave 29) | the `scripted` test removed | fails: `returns-clause-none` |
| `scripts_begin`, `shown` (wave 29) | the page converted with the sheet texts instead of none | fails: `returns-clause-shown` |
| `rerender`, `shown` (wave 29) | the last serialization converted instead of the new one | fails: `returns-clause-shown` |
| `scripted` (`has_inline`, wave 29) | an external script counted as inline | fails: `scripts-has_inline` |
| `persistent` (wave 36) | session cookies kept too | fails: `persist-persistent` |
| `save_bytes`, `value`/`idle` (wave 36) | the history left out of the file | fails: `persist-impl-Persist-save_bytes` |
| `save_bytes`, `value`/`idle` (wave 36) | the bytes returned even when they equal the bytes written | fails: `persist-impl-Persist-save_bytes` |
| `toggle_bookmark`, `cmds` (wave 36) | a removal recorded as an add | fails: `persist-impl-Persist-toggle_bookmark` |
| `history_doc` (wave 36) | the titles left out of the link lines | fails: `persist-history_doc` |
| `bookmarks_doc` (wave 36) | the heading `Marks` | fails: `persist-bookmarks_doc` |
| `record_shown`, `recorded` (wave 36) | the visit recorded a second later | fails: `session-impl-Session-record_shown` |
| `share_with`, `shared` (wave 36) | the image fetch not given the new jar | fails: `session-impl-Session-share_with` |
| `run_one`, `ran` (wave 38) | the program recorded as run is empty instead of `prog_at` | fails: `returns-clause-ran` |
| `prog_at`, `value` (wave 38) | the external test negated (inline text for external entries) | fails: `scripts-prog_at` `returns` |
| `take_got`, `got`/`taken` (wave 38) | the 2xx test loses its lower bound (`status < 300` only) | fails: `returns-clause-got`, `returns-clause-taken` |
| `script_next`, `allowed` (wave 38) | a script's address fetched without `img_allowed` | fails: `returns-then-clause-allowed` |
| `script_net`, `refused` (wave 38) | the mark cleared only past 1000 refusals | fails: `returns-clause-refused` |
| `req_status`, `padlock` (wave 38) | a request redirected off the origin marks the page secure | fails: `returns-then-not-fine-clause-padlock` |
| `take_import`, `texts` (wave 47) | the body stored as an empty text | fails: `images-impl-Session-take_import` |
| `imp_url` (wave 47) | a linked sheet's @import resolved against the page, not the sheet | fails: `images-imp_url` |
| `image_next`, `import` (wave 47) | the fetch tagged with import j + 1 | fails: `images-impl-Session-image_next` |
| `sheets_end`, `done` (wave 47) | the sheet texts passed as the imported texts | fails: `images-impl-Session-sheets_end` |
| `render_c` (wave 47) | HTML converted at 126 columns whatever the browser's | fails: `render-render_c` |
| `fetch_step` `done`/`shown` (wave 47) | `step_load` shows the response at 126 columns | fails: `session-impl-Session-step_load` |
| `relay`, `shown` (wave 47) | the import texts passed as the sheet texts | fails: `scripts-impl-Session-relay` |
| `resize`, `relaid` (wave 47) | true returned whether or not `relay` converted | fails: `session-impl-Session-resize` |
| `resize`, `browser` (wave 47) | `relay` called before the browser is resized | fails: `session-impl-Session-resize` |
| (wave 62) `enc_name` names encoding 3 `UTF-16LE`; `sub_text` decodes a FE FF byte order mark as UTF-16LE | `render-enc_name` and `render-sub_text` fail (`--only render`) |
| (wave 62) `doc_base` resolves the address against the base href (arguments swapped) | `render-doc_base` fails (`--only render`) |

The two `FromRequest` spec changes show only that the clause is the one proved, not that a code
bug would be caught.

## What is only tested

- (Wave 40) **Requests and the cache.** No clause states which method, type or headers a
  `NetReq` carries (`header_list` and `verb_of` have no `ensures`), nor that `req_next` passes
  them to the fetch; nor that a cache hit is delivered to the right request, or that `req_status`
  stores and renews under the right address. Tested by tests/http.py on the nucleus (each
  request byte for byte; the cache's hit with no request, revalidation with `If-None-Match` and
  `If-Modified-Since` answered by a 304, `no-store` and `Vary: Cookie` fetched twice).
- (Wave 40) **Not done.** Page loads, images, sheets and external scripts do not use the cache
  (back and forward show the pages kept in the history, without a request, as before). The cache
  key is the address alone: two GETs with different request headers share an entry.

- (Wave 38) **Scripts in order and on the network.** Unit tests: `external_scripts_in_order`
  (inline and external scripts interleaved, answers arriving out of order, a failed fetch running
  empty), `scripts_on_the_network` (a same-origin fetch queued and answered, a cross-origin one
  refused with the mark cleared and the line logged, `document.cookie` with an HttpOnly write
  ignored, `location`'s parts, `document.title`, `location.href` from a timer), and dom's
  `page_network`. tests/web.py: `/ext.html` (dump `ext`: inline and external scripts in document
  order, the requests for the scripts after the page and in order), `/mixed.html` on https (dump
  `mixed`: the http script refused and logged, the page not secure), `/net/page.html` (dump `net`:
  JSON fetched and rendered, status, ok and a header, an XHR, a POST, a refused cross-origin fetch
  showing `TypeError`, `document.cookie` showing `seen=yes; js=1` and not the HttpOnly cookie,
  which is still sent; `document.title` as the window title and logged), `/netx.html` on https
  (dump `netx`: a refused fetch takes the mark away), `/net/go.html` (dump `go`: `location.href`
  set from a timer loads the about page). Every request is checked byte for byte, in order,
  with the Cookie header only under `/net`. All dumps are pixel-compared with the model.
  Only tested: `same_origin`, the header allow-list, `cookie_text`'s HttpOnly filter,
  `script_cookie`'s refusals, `loc_pairs`, the prelude's promises, JSON, `fetch` and XHR, and
  the shells' handling of `ScriptAsk`. A request redirected off the origin (`req_status`) is
  answered as failed by the code but no test redirects one.
- (Wave 36) **What the browser remembers.** `remembered_between_boots` (`src/tests.rt`): a save
  after visits and bookmark toggles decodes to the expected profile (session cookie dropped,
  visits kept newest first though the clock went back), the same bytes are not written twice,
  a reload with no activity writes nothing, expired cookies are not loaded, the pages' exact
  bytes and links, a file with one byte changed decodes to nothing. On the nucleus:
  tests/persist.py and tests/deskpersist.py (system/browse/README.md, system/desktop/README.md).
- (Wave 29) **Scripts.** The mapping from a link or control to its element (`link_node`,
  `control_node`), the events dispatched and their order, `preventDefault` cancelling a load or a
  submission, the timers' clock and `rerender`'s field merge are tested: `scripts_of_a_page` and
  `timer_delays` (`src/tests.rt`), and tests/web.py's `/script.html` (the script builds part of
  the page, a submit button's click listener changes the heading and sets a timer, a link's
  listener prevents following it; dumps x, y, z pixel-checked against the model, whose tree comes
  from dom's `gen/refdom.js` under node; then another page and back: dump `back`, the scripts run
  again from the source), and tests/desktop.py (dumps desktop3-j, -k). The `alert` status line is
  tested only by `scripts_of_a_page` (`script_alert`), not drawn in a rig.

- **The mark of a page on the history.** `marks` is kept by the code (`show` pushes, `input` pops
  one for each page the browser's history lost) and checked by the unit tests and by
  `tests/web.py` (back three times over an https page, a plain page and error pages). Only the
  mark of the page just shown is proved (`shown`, `https`, `answered`, `error`).
- **Unit tests** (`src/tests.rt`, `tools/rbuild test //nav:all`, 15 tests):
  - every normal and abnormal example of RFC 3986 section 5.4 (the fragment dropped);
  - bases with a port, with no path, `https:`, and bases that are not web addresses;
  - `has_scheme`, `classify`;
  - `render`: doc by media type and by path, plain text with a fence, CR and a tab, an image
    notice; `content_type` takes the first header (any case); `shown_for` with a 404;
  - `render` of HTML: a page with a title, headings, a paragraph with `<br>`, a list, references
    and links, as `text/html` with a charset, ` Text/HTML`, `application/XHTML+xml`, compared with
    the output of `html`'s Python model; sniffing (leading white space, `<!DOCTYPE HTML`,
    `<HTML>`; not `<htm`, not text after other bytes, not under `text/plain`, `text/htmlx` or
    `text/xml`); a `.doc` path wins over `text/html`; a 410 HTML response under its heading;
    following `html`'s link targets (`resolve` leaves an absolute one as it is, but for the
    fragment) and an `https:` one classified `Https`;
  - `store_hash`;
  - a session through a real `Stack`: a relative link followed by key, its fetch stepped with the
    peer's outputs given by hand, the page shown under the resolved address and marked not secure;
    back (the marks); an `https:` link starts a `Secure` fetch (not on TLS before it starts); a
    fetch cancelled; an `about:` page;
  - the error page for each class of TLS alert (`tls_error_pages`);
  - an `https:` load with no randomness fails as "TLS connection failed" and is not secure.
- **QEMU** (`tests/web.py`; see `system/browse/README.md`): the program, by keyboard and mouse,
  against a site served by the test. Three HTML pages written for the test: one sent as
  `text/html; charset=UTF-8` (head with `style` and `script`, headings, a paragraph, a list,
  character references, a comment, a relative link with a fragment, an `https:` link, a relative
  link to the third page), one as `TEXT/HTML` (tag soup: upper-case tags, unclosed `<p>` and
  `<b>`, `<br/>`, `<h3>` starting with `- `, `<pre>` with a fence line, a table, an unquoted
  `href`) reached by following the relative link with the keyboard, and one with no
  `Content-Type` (sniffed). Each dump is compared pixel by pixel with a model whose HTML pages
  come from `system/html/model/model.py`; the `https:` link (to a name that does not exist) shows
  "No such host". Then `https:` (TLS servers on the host, Python's `ssl`, certificates made by
  openssl under two test roots that the program adds to its anchors from the disk store): a
  `text/x-doc` page from a server with an RSA-2048 chain, a link on it redirecting to `http:`
  (not secure), an `http:` address redirecting back to `https:` (secure), an HTML page from a
  server with an ECDSA P-256 chain, then the RSA server under a name its certificate lacks, a
  server with an expired leaf, and a chain to an untrusted root ("Certificate not accepted" each,
  not secure, no request decrypted), and back three times. Every screen, including the title
  bar's mark, is compared pixel by pixel; each TLS server's decrypted requests are checked.
- **By hand**: `http://example.com/` loaded through QEMU's user networking (real DNS and HTTP)
  shows its title as a heading and its paragraph, as `html`'s model gives them. Real `https:`
  sites: see `system/browse/README.md` ("Real https sites").

- **Cookies on the network** (wave 18, `tests/cookies.py`, the web rig):
  1. `/secret` without a cookie says "Please log in".
  2. The login form's POST to `/login` is answered by a 303 to `/secret` with four Set-Cookie
     headers.
  3. The redirect's GET carries exactly `Cookie: sid=abc123; par=1`, and so does `/secret` opened
     again later. The Secure cookie never goes over http, and `Domain=other.test` is refused.
  4. All five requests are checked byte for byte.
- **The jar taken back after each step** is stated since wave 19 (`merged`, `shared`).

- (Wave 52) **The graphical page** (`src/gpage.rt`): that `gpage` lays out what the cell
  browser shows (same page, sheets, control values), that `gclick` picks the clicked link or
  control's number, `gfocus` the focused one's rectangle and `gpaint` the ring and caret: tested by
  `tests/gweb.py` (pixel-equal to `render_demo` of the same page with the values written in).

## What is not established

- (Wave 38) **Scripts on the network.**
  - The padlock: `padlock` (a script's request never gives the mark) is proved for
    `scripts_begin`, `script_net` and `req_status`; that a refused request takes it away is
    proved for `script_net` (`refused`). That a **refused mixed script** takes it away
    (`scripts_begin`, `image_step`'s refusal of a redirected script) is done by the code and
    tested (`web-mixed`), not stated.
  - `req_next` states that the fetch's address is the request's resolved and allowed, not the
    method or the body sent; `deliver` states only what it leaves unchanged. Which answer goes to
    which promise is the prelude's (`__pending` by number), tested only.
  - No ordering clause for requests (they are fetched one at a time in the order made, through the
    image slot after the script queue; tested by the request log).
  - Not done: `async`/`await` (need the script wave); synchronous XHR; CORS (cross-origin is
    refused outright, never sent); (wave 40: request headers other than
    the forbidden ones are sent, with the body's own type; PUT, DELETE and PATCH are accepted;
    HEAD is refused); `async`
    and `defer` are ignored (document order for all); scripts run after the whole page is parsed
    (they see elements after them; no `document.write`); a `document.cookie` write is seen by a
    read only in a later task; the history records the title once, after the scripts that ran
    while loading (later titles reach the window title only); unhandled rejections are silent;
    `JSON.parse` turns a `\u` escape of 128 or more into `?`; response bodies are bytes, not
    decoded text.
  - The ordering theorem is per step (`run_one`'s `ran`, `image_step`'s `script`/`got`); no
    session-wide invariant ties `js.at` to the entry whose fetch is under way.

- (Wave 36) **What the browser remembers.** The title recorded for a page (`page_title` or its
  first line) is not specified. `save_bytes` says which bytes are written, not that the program
  calls it after every change: when to save (browse/web: every 5 s if changed and at quit;
  desktop: every 5 s and when a window closes) is tested. `share_with` makes one jar and one
  profile per program possible; that the desktop lends them before every step is tested
  (tests/deskpersist.py), not proved. The time recorded comes from the RTC and is trusted.
  A page shown from the history (back) or an `about:`/`store:`/error page is not recorded.

- (Wave 29) **Scripts.** `input` has no clause about events; `script_note`, `script_after`,
  `script_tick`, `script_submit` and `script_typed` carry no `ensures`. The link rule picks the
  first of several links with the same target. `control_node`'s numbering is not proved to agree
  with html's. Going back to a scripted page shows the document as it was left (the browser's
  history keeps the shown bytes) only for an instant: `script_back` then re-runs its scripts from
  the kept source and shows the new tree (tested: `scripts_of_a_page`, tests/web.py dump
  `back`); `script_back`, `leave_script` and `drop_kept` have only `kept` clauses (the browser,
  load, image fetch, jar and mark untouched by the bookkeeping). (Wave 38: a title a script sets is the page's title, and external scripts run.)

- **The texts of the built-in and error pages** are not specified (`src/pages.rt`). Only that an
  answer is shown under the resolved address is proved. Which error page goes with which `Error`
  is tested by `tests/web.py` (no such host, connection refused).
- **Cookies when two fetches run at once**: fixed in wave 19 (`JarShared`, above): both fetches
  hold the session's one jar between steps. Since wave 36 the persistent cookies are saved with
  the profile (above).
- **Following an HTML page's links leaves them as they are.** `html`'s targets are resolved
  against the page's address, so they have a scheme, and `resolve`'s `absolute` clause then
  gives them back unchanged, without their fragment. That they have a scheme in nav's sense
  (`has_scheme`: a letter, then letters, digits, `+ - .`) is tested, not proved: an `href` whose
  "scheme" is not of that form (`1x:y`) is taken by RFC 3986's parser in `html` as a scheme and
  by `nav` as a relative path.
- **The title bar** shows the address, not the page's title (see above).
- **`render` against intent.** The theorems say the page shown is `specs.shown_for` of the
  response. Whether `specs/Render.antt` says what the README says is checked by reading it and by
  the tests.
- **`input`** carries no clause of its own. It steps the browser, and calls `begin` for each `Load`,
  and the browser's `issue` makes that target the pending one. That composition is not one
  theorem; `begin`'s `answered` clause states it under the premise `pending ≡ Some asked`.
- **The composition with `fetch` and `stack`** (for example "the bytes are the peer's stream") is
  `fetch`'s own, under its assumptions: the caller gives every stack output to the fetch in order,
  and the peer is honest. For `http:` nothing authenticates the server, and DNS answers are not
  authenticated (`system/fetch/README.md`). For `https:` the server is authenticated as `trust`
  says (`SecureDone`), under the anchors the caller put in the session: the built-in roots and
  whatever the store adds. Nothing checks revocation, Certificate Transparency or HSTS.
- **TLS steps of the fetch** are described only by `shown`, `https`, `error`, `goes` and `trust`.
  The clauses carried over from the `http:`-only session (`done`, `html`, `requested`, `failed`,
  `kept`, `stack`) now hold only of plain steps (`PlainStep`): `fetch::Secure` exports no
  description of the machine's step when TLS is involved (its `plain` clause is the only one that
  ties it to `react`), so in particular **which bytes go to the stack during a TLS connection is
  not stated** (the program's `/net` contract holds only of plain steps; the same as `fetch`'s
  https demo). This is weaker than the old `stack` clause, which held of every step.
- **The page of an `https:` response against its body** (that the page shown is `render` of the
  decrypted body) is stated by `shown` (`shown_for c.fetch.url r` with `r` from `SecureDone`'s
  `parse_http` of the decrypted stream), not by `html`, which is for plain steps only.
- **Resolution, not done**: percent-encoding is not normalised; a fragment is dropped, not kept;
  `//host/path` keeps its dot segments; schemes are compared in lower case only (`HTTP://` is an
  unknown address); a target with spaces cannot be a link (doc's link lines end the target at a
  space). Redirects to a relative `Location` are refused by `fetch` (`BadUrl`).

### `:focus` and `:hover` (wave 47, wirecss item 5): not done (done in wave 67 for gweb: see "Element state")

css parses `:focus` and `:hover` (and `:link`, `:active`) as `:never`: its `El` has no state and
`matches`/`matches_k` take none, so no element can match them whatever nav passes; html's
conversion (`to_document_*`, `page_*`) takes no focused element either. nav knows the focused
element (the browser's selected link or control, `Page.selected`, which html's controls number
in document order), so the wiring would be: css keeps `:focus`/`:hover` as their own simple
selectors (not `:never`) and gives `El` a state (e.g. `focus : Bool`, `hover : Bool`) that
`matches_k` tests; html's style pass sets that state on the element whose control or link number
is the one given, through new entry points `page_f(html, base, ext, imps, columns, focused:
Option<usize>)` (and its spec `to_document_f`, equal to `to_document_i` for `None`); nav would
then convert with the browser's selection and restyle on each selection change. None of this is
in css or html, which this wave does not change.
