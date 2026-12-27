# dom: a document scripts can act on

`dom` turns a page into a tree of nodes, lets programs and scripts read and change the tree, and
writes the tree back out as HTML. `run_page` runs a page's inline scripts on the tree, then the
`DOMContentLoaded` and `load` listeners and the timers. The crate is standalone: html, css, doc and
script are used read-only (script got additions, listed under "Additions to script"). No browser
uses it yet. "Browser wiring" says how one would.

There is no browser engine on this machine. The reference for the script tests is a small DOM in
JavaScript run by the local `/usr/bin/node` (`gen/refdom.js`). It works offline and nothing was
installed or fetched.

## API

### The tree (`src/lib.rt`, `src/tree.rt`, `src/build.rt`)

- `Dom` is an arena of nodes. Node 0 is the document. `nodes: Vec<Data>` with
  `Data = DDoc | DEl(tag, attrs) | DText(bytes) | DComment(bytes)`. `shape: Shape` holds each
  node's parent (`ups`) and children (`kids`). `used`, `max_nodes` and `max_bytes` are the
  budgets. `ended` records which elements had no end tag (wave 62: the builder no longer sets
  it, so every element counts as ended). (Wave 62) `ns` holds each element's namespace (0 HTML,
  1 SVG, 2 MathML; missing entries are 0) and `quirks` the document's mode (0 no-quirks,
  1 quirks, 2 limited-quirks), set from the DOCTYPE. A ghost field `ok: DomOk` holds the
  invariant, so every `Dom` value satisfies it.
- (Wave 62) `parse(page, max_nodes, max_bytes) -> Dom` is the HTML standard's tree construction
  (see "The tree: the standard's insertion modes") over html's tokens:
  `build_sc(&toks, &flags, ..)` with `(toks, flags) = html::tokenize_sc(page)` (the flags mark
  start tags written self-closing). `build(&toks, ..)` is `build_sc` with no flags.
  `parse_frag(markup, ctx_tag, ctx_ns, max_nodes, max_bytes)` is the fragment parsing algorithm
  with a context element: the fragment is the children of node 1 (an `html` element).
  `quirks_of(dt)` is the quirks flag of a DOCTYPE token's text. Whatever does not fit the budgets
  is left out. They never fail. Each has a functional spec, proved equal to the code:
  `build_sc ≡ specs.build_sc`, `build ≡ specs.build_s`, `parse ≡ specs.parse_s`,
  `parse_frag ≡ specs.frag_s` (`specs/Build.antt`, generated from `gen/Build.antt.in` by
  `gen/expand.py`: the builder as functions over a `Builder` record).
- `serialize(&Dom) -> Vec<u8>` writes HTML. It leaves out the end tags of elements marked as not
  ended; (wave 62) the builder marks none, so it writes them all, as `serialize_full` does.
- `serialize_full(&Dom) -> Vec<u8>` writes every start and end tag. Void elements with no
  children get no end tag.

### Operations (`src/query.rt`, `src/edit.rt`, `src/host.rt`)

Nodes are `usize` numbers. Every operation is total: a number with no node, or an operation that
does not apply to the node, gives `None`, `false` or the empty value and changes nothing.

- Reading: `below(root)` (the nodes under root, in preorder), `parent`, `is_el`, `tag_name`,
  `get_attribute`, `get_element_by_id`, `classes`, `has_class` (`classList.contains`),
  `children` (element children), `text_content`, `path` (the elements from the top down to n,
  as css sees them), `query_selector_all(root, sel)`, `query_selector`, `body()`, `title()`.
  `selectors(sel)` parses a selector list with `css::parse`. `any_match` uses `css::matches`.
- Changing: `set_attribute`, `remove_attribute`, `add_class`, `remove_class`, `create_element`
  (lower-cases the tag), `create_text_node`, `insert_before(p, c, Option<r>)` (with `r = None`
  this is `appendChild`), `remove_child(p, c)`, `clear(n)`, `set_text_content(n, t)`.
  `inner_html(n)` serializes n's children (omitting implied end tags; no spec).
  (Wave 35) `set_inner_html(n, html) ≡ specs.set_inner_s`: parses `html` with the page's builder
  as a separate tree within the budgets left (`frag_of`), clears n and copies that tree's nodes
  under n (`graft_s`). `inner_full(n) ≡ specs.inner_s` and `outer_full(n) ≡ specs.outer_s`
  (every tag written, as `serialize_full`). `insert_adjacent_html(n, pos, html) ≡ specs.adj_s`
  (the error name for a bad position or a missing parent).
- (Wave 35) `matches(n, sel) ≡ matches_s`, `closest(n, sel) ≡ closest` (n and its ancestors,
  stopping at the document or a non-element), `by_tag(root, t) ≡ by_tag` (`*` is every element,
  names compared in lower case), `by_class(root, names) ≡ by_class` (elements with all the
  white-space-separated names; none for an empty list), all in `specs/Ops.antt`.
- (Wave 35, `src/api.rt`, `specs/Api.antt`) `next_sib`, `prev_sib`, `next_el`, `prev_el`,
  `last_kid`, `first_el`, `last_el`, `parent_el`, `contains`, `node_type`, `remove(n)`,
  `replace_child(p, new, old)`, `clone_node(n, deep)`, `snapshot()` (a copy of the whole Dom),
  and on bytes `kebab`, `ds_name` (`dataset` names), `trim`, `st_get`/`st_put` (the style
  attribute's declarations), each `≡` the spec of the same name. `ins_any(p, c, r)` (edit.rt)
  inserts a fragment's children in its place.
- `value` and `checked` are attributes. `value` is the `value` attribute. `checked` is whether
  the `checked` attribute is present.

### Scripts (`src/host.rt`, `src/page.rt`)

- `DomHost { dom, log, listeners, timers, ev, max_log, max_items }` implements `script::Host`.
  `DomHost::new(dom, max_log, max_items)` makes one.
- `engine_for(limits, host) -> Option<Engine<DomHost>>` makes an engine with the globals
  `document` and `window` bound, and (wave 35) runs a one-line prelude defining
  `__dom_flags(o)`, which reads an `addEventListener` options object. The host functions are
  `NAMES = [console.log, alert, setTimeout, clearTimeout, setInterval, clearInterval]`.
- `dispatch(engine, node, type, errors) -> (prevented, exhausted)` runs the listeners for an
  event at `node`: (wave 35) capture phase from `window` down to the parent, then the target's
  capture listeners and its others, then bubbling up to `window`. `dispatch_window` is the same
  for an event at `window` only.
- (Wave 35) `Listener` has `opts` (the third argument) and `live`; `Timer` has `every`
  (`setInterval`) and `period`; `Ev` has `current` and `immediate`.
- `run_timers(engine, max, errors) -> exhausted` runs the queued timers. (Wave 35) A repeating
  timer stays live after it runs, with its period (at least 1 ms) added to its `delay`; so nav's
  "set time + delay" schedule repeats it unchanged.
- (Wave 29) `run_timer(engine, b, errors) -> exhausted` runs timer `b` alone, if it is live (a
  browser picks which timer is due). A timer's `delay` is the bit pattern of the number given to
  `setTimeout` (a non-negative IEEE double, which orders as its bits do), 0 for anything else.
- (Wave 29) `load_page(PageLimits, page) -> (Option<Engine<DomHost>>, PageOutcome)` is
  `run_page` without the timers and with the engine returned, for a browser that keeps it for
  the page's life (None if the heap budget cannot hold the engine's globals). `run_page_clicks`
  is built on it.
- `run_page(PageLimits, page) -> (DomHost, PageOutcome)` runs a whole page.
  `run_page_clicks(limits, page, ids)` then clicks each id in turn.
  `scripts_of(page)` lists a page's scripts. `clicks_of(page)` reads the ids of its
  `<!--click:ID-->` comments.
- `PageLimits` holds the script engine's `Limits` (steps, heap and depth, shared by everything
  the page runs), `max_nodes`, `max_bytes`, `max_log` (bytes), `max_items` (listeners, and also
  timers), and `max_timers_run`.
- `PageOutcome` holds `ran` (inline scripts run), `external` (each `src`, not run), `errors` (one
  line per script, listener or timer that threw or did not parse) and `exhausted`.

What scripts can use, in ordinary syntax:

- `document.getElementById`, `querySelector`, `querySelectorAll` (on `document` or on an
  element), `createElement`, `createTextNode`; (wave 35) `createDocumentFragment`,
  `createComment`, `getElementsByTagName`, `getElementsByClassName` (arrays, not live).
- `document.body`, `document.title` (get and set), and `window.document`; (wave 35)
  `document.documentElement`, `document.head`.
- On nodes, to read: `tagName`, `nodeName`, `id`, `className`, `textContent`, `parentNode`,
  `children`, `childNodes`, `firstChild`, `value`, `checked`, `classList`; (wave 35)
  `innerHTML`, `outerHTML`, `innerText`, `parentElement`, `lastChild`, `nextSibling`,
  `previousSibling`, `firstElementChild`, `lastElementChild`, `nextElementSibling`,
  `previousElementSibling`, `childElementCount`, `nodeType`, `data`, `nodeValue`, `dataset`,
  `style`, and the reflected attributes `href`, `src`, `name`, `alt`, `placeholder`, `rel`
  (strings) and `disabled`, `hidden`, `required`, `readOnly`, `multiple`, `selected` (booleans).
  To set: `id`, `className`, `textContent`, `value`, `checked`; (wave 35) `innerHTML`,
  `innerText`, `data`, `nodeValue`, the reflected attributes, `dataset.x`, `style.x`,
  `style.cssText`.
- Node methods: `getAttribute`, `setAttribute`, `removeAttribute`, `hasAttribute`,
  `appendChild`, `insertBefore`, `removeChild`, `addEventListener(type, fn, opts)`; (wave 35)
  `removeEventListener(type, fn)`, `matches`, `closest`, `insertAdjacentHTML`, `replaceChild`,
  `remove`, `cloneNode(deep)`, `contains`, `append`, `prepend`, `before`, `after` (nodes or
  strings, which become text nodes). A fragment inserted puts its children in its place.
- `classList.add`, `remove`, `contains`, `toggle`; (wave 35) `style.getPropertyValue`,
  `setProperty`, `removeProperty`.
- `window.addEventListener`, (wave 35) `window.removeEventListener`.
- The event object: `type`, `target`, `defaultPrevented`, `preventDefault()`,
  `stopPropagation()`; (wave 35) `currentTarget`, `stopImmediatePropagation()`.
- `console.log(...)` adds a log line with the arguments joined by spaces. `alert(x)` adds
  `alert: x`. `setTimeout(fn, ms)` queues a timer and (wave 35) returns its number;
  `setInterval(fn, ms)` queues a repeating one; `clearTimeout(id)` and `clearInterval(id)` stop
  it.

### Network, location and cookies (wave 38, `src/host.rt`, `src/page.rt`, `specs/Host.antt`)

- `DomHost.net: Net { loc, cookie, sets, go, act, out, next }`: what the page's scripts ask of
  the browser. `loc: Vec<Pair { k, v }>` holds `location`'s parts and `cookie` the text
  `document.cookie` reads; both are given by the browser at load. `sets` holds the
  `document.cookie = …` strings, `go` a `location.href = …` target (as written), `act` 1 for
  `location.reload()` and 2 for `history.back()`, and `out: Vec<Req { id, method, url, body,
  headers }>` the requests (`headers` as `Name: value` lines).
- Globals `location` and `history` (and `window.location`, `window.history`,
  `document.location`). `location.href`, `protocol`, `host`, `hostname`, `port`, `origin`,
  `pathname`, `search`, `hash` read `loc` (undefined if not given). Setting `location.href`,
  `location.assign(u)` and `location.replace(u)` set `go`; `location.reload()` and
  `history.back()` set `act`. `document.cookie` reads `cookie`; setting it adds to `sets` (at most
  `max_items`). `ID_NET` (`__net(method, url, body, headers)`) adds a request to `out` and returns
  its number, or throws `TypeError` past `max_items`.
- `load_start(limits, page, loc, cookie)` (was `load_start(limits, page)`) gives the page its
  location and cookie text.
- `take_net(engine) -> Net` takes the requests and asks (and leaves `loc`, `cookie` and `next`).
  `set_cookie_text(engine, text)` updates what `document.cookie` reads.
- `drain(engine, errors) -> exhausted` runs the promise jobs still queued; nav calls it after
  every script, event and timer. (Wave 41: see below; it no longer runs `__drain()`.)
- `net_done(engine, id, status, headers, body, url, why, errors) -> exhausted` answers request
  `id`: status 0 means failed (`why` says why); then the jobs run. (Wave 41: see below.)
- `NET_PRELUDE` (script source run after `PRELUDE` by `engine_for`). Wave 38 had its own job queue,
  `Promise` and `JSON.parse` here; wave 41 removed them (the engine's are used). It has `Headers` (`get`, `has`, case
  insensitive); `Response` (`status`, `ok`, `statusText`, `url`, `headers`, `text()`, `json()`,
  promises); `fetch(url, { method, body, headers })`; `XMLHttpRequest` (`open(method, url)`,
  `setRequestHeader`, `send(body)`, `readyState`, `status`, `responseText`, `onload`, `onerror`,
  `onreadystatechange`, `addEventListener` for those three, `getResponseHeader`,
  `getAllResponseHeaders`, `responseURL`). Asynchronous only; a failed request (status 0) rejects
  `fetch` with `TypeError("Failed to fetch: WHY")` and calls `onerror`.
- Keys added by `gen/keys.py`: `location`, `history`, `cookie`, `reload`, `assign`, `replace`,
  `back`, `TypeError`.

### Engine promises (wave 41, `src/page.rt`, `src/host.rt`, `specs/Host.antt`)

The hand-over of script's README (wave 39): dom keeps no promise machinery of its own.

- `Promise`, the microtask queue, `queueMicrotask`, `JSON.parse`, `async`/`await` are the
  engine's (script's prelude and proved queue). Every entry into the engine that ends normally
  (`run_more`, `call`, `settle`, `run_jobs`) drains the queue, so jobs run after each script,
  each listener (between listeners of one event, as in a browser), each timer and each answer.
- `fetch(url, { method, body, headers })` is JavaScript that computes the method, body and
  header lines (as in wave 38) and returns `__fetch(method, url, body, headers)`. `engine_for`
  binds `__fetch` with `Engine::bind_async(b"__fetch", ID_FETCH)`: a call makes a pending engine
  promise p, calls host function `ID_FETCH` (`DomHost::fetch_send`) with `[p, method, url, body,
  headers]` and returns p. `fetch_send` notes the request as `__net` does (`net_send` on the
  arguments after p) and keeps `Wait { id, p }` on `DomHost::waits` (new field); past
  `max_items` it throws `TypeError`, which rejects p.
- `net_done` for an id on `waits` takes it off and settles p with `Engine::settle`: for a status
  other than 0, with the `Response` made by `__response(status, headers, body, url)` (called
  through `Engine::call`); for status 0, with `__fail(why)`, a promise rejected with
  `TypeError("Failed to fetch: why")`, which p adopts. (`settle` rejects only with an `Error` of a
  message, `Reply::RThrow`; adopting costs two jobs before p's reactions run, and nothing else is
  queued then.) For any other id (an XHR) it calls `__net_done(id, status, headers, body, url,
  why)` through `Engine::call`, which runs the request's handlers. An id that waits for nothing,
  or a second answer, changes nothing. Strings are made with `Engine::string`; no source text is
  built any more (wave 38 ran `run_more` on generated source for each answer).
- `drain` runs `Engine::run_jobs` while jobs wait, at most as many rounds as there were jobs when
  it started. A job that throws (only a `queueMicrotask` callback can: promise reactions catch)
  stops the engine's drain; `drain` logs `promise job: uncaught: …` and goes on with the next.
  When a budget runs out, the jobs not yet started stay queued (`Engine::pending_jobs() > 0`) and
  `drain` returns true. The job that was running when the budget ran out is lost: it left the
  queue when it started, so the promise it would have settled stays pending.
- nav's `script_tick` (one change, forced: no other entry reaches dom on an idle tick) now gives
  the tick's `EVENT_STEPS` and calls `drain` when `pending_jobs() > 0`, before the timers that are
  due (which then share those steps), so a cut drain goes on at the next tick.

### Wave 54 (webapi): the engine hand-over, storage, web globals (`src/page.rt`, `src/host.rt`, `src/store.rt`, `src/webprelude.rt`, `specs/Store.antt`, `specs/Host.antt`)

```
pub fn set_store(e: &mut Engine<DomHost>, local: Vec<Pair>, session: Vec<Pair>)       // ensures spent
pub fn take_store(e: &mut Engine<DomHost>) -> (Option<Vec<Pair>>, Option<Vec<Pair>>)   // ensures spent
pub fn set_seed(e: &mut Engine<DomHost>, seed: u64)                                    // ensures spent
pub fn st_find(ps: &[Pair], k: &[u8]) -> Option<Vec<u8>>        // specs.st_find
pub fn st_set(ps: Vec<Pair>, k: &[u8], v: &[u8]) -> Vec<Pair>   // specs.st_set
pub fn st_drop(ps: Vec<Pair>, k: &[u8]) -> Vec<Pair>            // specs.st_drop
pub fn st_key(ps: &[Pair], v: Value) -> Option<Vec<u8>>         // specs.st_key
pub fn copy_pairs(ps: &[Pair]) -> Vec<Pair>
pub struct Store { pub local: Vec<Pair>, pub session: Vec<Pair>, pub dirty: bool, pub sdirty: bool }
DomHost gains: pub store: Store, pub ready: Vec<u8>, pub seed: u64
pub const LS_REL, SS_REL, STORE_ITEMS (64), STORE_KEY (256), STORE_VALUE (4096), ID_RANDOM (8)
```

- **The hand-over (item 1).** Scripts run with `Engine::enter_script`, listeners and timers with
  `Engine::enter_call`; after each, `after_entry` reports its error line, and unless a budget ran
  out or the script did not parse, `drain` runs the queue with `run_jobs`. A job's error is the
  job's (`promise job: uncaught: …`, `promise job: out of steps`), not the script's or listener's
  that queued it. After a drain that finished, `unhandled` takes `Engine::take_unhandled()` and
  logs each as `Uncaught (in promise) TEXT` (nav shows log lines as `console:` lines). A failed
  `fetch` is rejected with `Engine::reject(p, v)` where v is a real `TypeError("Failed to fetch:
  why")` made by `__type_error` (wave 41's `__fail` adoption is gone); an answer settles p with
  `Engine::settle(p, Reply::RVal(response))`. nav sets the engine clock with `Engine::set_time`:
  the RTC at load (ms) plus the page's clock at each tick, so `Date.now()` and `new Date()` are
  real time. The `spent`/`budget` clauses of `run_script`, `run_at`, `run_timer`, `drain`,
  `net_done`, `load_page` and `engine_for` are kept word for word.
- **Storage (item 3).** `localStorage` (`HOST_OBJ + LS_REL`) and `sessionStorage`
  (`HOST_OBJ + SS_REL`), globals and `window.` properties. `getItem(k)` (null if absent),
  `setItem(k, v)` (throws `QuotaExceededError` and changes nothing past the limits: a key over
  256 bytes, a value over 4096, or a 65th pair), `removeItem(k)`, `clear()`, `key(i)` (null out
  of range), `length`, and named properties (`localStorage.x` reads, `localStorage.x = v` is
  `setItem` except that past the limits nothing happens and nothing is thrown). Pairs keep the
  order they were first set. The browser gives the page its origin's pairs with `set_store`
  (nav: `persist::page_pairs`) and takes the changed ones with `take_store` after each task.
- **Web globals (item 2).** `document.readyState` (`loading` while the scripts run,
  `interactive` from `DOMContentLoaded`, `complete` from `load`: `load_end`, which `load_page` now
  calls) and `document.forms`/`images`/`scripts`/`links` (`specs.doc_get`); `Math.random` (host
  function `ID_RANDOM`: xorshift64 seeded by the browser with `set_seed`, `specs.rand_reply`).
  Script code, `gen/web_prelude.js` (written into `src/webprelude.rt` by `gen/webprelude.py`),
  run by `engine_for` after `NET_PRELUDE`: `self` and `globalThis` (= `window`), `navigator`
  (`userAgent` `rattle-os`, `language` `en-US`, `onLine` true), `performance.now()`,
  `console.info/warn/error/debug/trace/dir/table/assert/group/groupCollapsed/groupEnd` (every
  method is a log line; `group` indents later lines by two spaces), extra arguments of
  `setTimeout`/`setInterval`, `requestAnimationFrame` (a 16 ms timer given `performance.now()`)
  and `cancelAnimationFrame`, `Event` and `CustomEvent` (`type`, `bubbles`, `cancelable`,
  `detail`, `preventDefault`), `encodeURIComponent`/`encodeURI`/`decodeURIComponent`/
  `decodeURI`/`escape`/`unescape`, `atob`/`btoa`, `TextEncoder`/`TextDecoder` (arrays of bytes),
  `crypto.getRandomValues`/`randomUUID` (from `Math.random`), `URL` (absolute or against a base:
  RFC 3986 resolution, `href`, `protocol`, `host`, `hostname`, `port`, `pathname`, `search`,
  `hash`, `origin`, `searchParams`, `toString`, `toJSON`; the scheme's default port dropped) and
  `URLSearchParams` (`get`, `getAll`, `has`, `set`, `append`, `delete`, `sort`, `forEach`,
  `keys`/`values`/`entries` as arrays, `size`, `toString`; changes write back to the `URL`'s
  `search`).

### Demo (`demo/`)

`demo` reads a page on stdin. It prints the page serialized after its scripts ran, then
`--- log`, the log, `--- outcome` and the outcome. Clicks come from `<!--click:ID-->` comments in
the page. An input prefix selects another mode:

- `#full\n`: every tag is written.
- `#parse\n` or `#tree\n`: the tree only, with no scripts (`serialize` or `serialize_full`).
- `#doc\n`: prints `doc::print(html::page(..))`.
- (Wave 29) `#show URL\n`: what nav's browser shows for the page at URL: `load_page` under nav's
  page budgets, then `doc::print(html::page_x(serialize_full(tree), URL, []))`. tests/web.py and
  tests/desktop.py build the demo as `build/domdemo` to give `gen/refdom.js` its tree.

### Serialization (`src/ser.rt`, `specs/Ser.antt`)

`serialize(dom)` omits the end tags HTML implies; `serialize_full(dom)` writes every end tag but a
void element's. (Wave 29) `serialize_full` has a functional spec: `result ≡ specs.ser_full nodes
kids`. `ser_full` is a walk with fuel over a stack of items (node, raw text, end tag): an element
gives its start tag (`start_tag`: name, then each attribute as ` name="value"` with `&`, `"`
escaped, `esc_value`), then its children (text escaped with `&`, `<`, `>`, `esc_text`; raw under
`script`/`style`, `sf_raw`), then its end tag unless it is one of the 14 void elements
(`sf_void`). The fuel `2·nodes + 2` is enough for any tree (each node is pushed once and gives at
most one end item); that it is enough is not proved, only that the code's loop computes the same
walk with the same fuel. Lemma `sf-go-step` (proofs/Ser.antt) unfolds one step.

### Browser wiring (`src/wire.rt`, wave 29)

- `Dom::link_node(base, target)`: the element a followed link is: the first `a` element with an
  `href`, in document order, whose `href` resolved against `base` (html's `link_target`) is
  `target`.
- `Dom::control_node(k)`: the element control number `k` is: the `k`-th (from 0) `input`,
  `textarea`, `button` or `select` inside a `form`, in document order (html numbers a page's form
  controls the same way; a control's field key holds its number).
- `Dom::ancestor(n, tag)`: the nearest element with that tag at or above n.
- `key_number(key)`: the number in a field key (`s0003` gives 3).

## The tree: the standard's insertion modes (wave 62)

`src/build.rt` is the HTML standard's tree construction stage (13.2.6), one function for each
rule, each proved equal to its function in `specs/Build.antt`. It has all 22 insertion modes
(initial through after after frameset, with in table text folded into the table modes), the
stack of open elements with the standard's scopes (default, list item, button, table, select),
implied end tags (plain and thorough), the list of active formatting elements with markers,
reconstruction and the Noah's Ark clause, the adoption agency algorithm (8 outer and the inner
loop with its counter, bookmarks and furthest blocks), foster parenting, the table, caption,
column group, table body, row and cell modes, select (and select in table), template (the stack
of template insertion modes), the text mode with its original mode, the reset of the insertion
mode, attributes merged onto `html` and `body`, text joined to the text node before it, comments
where the standard puts them, the DOCTYPE's quirks flag (no-quirks, quirks, limited-quirks: the
standard's public and system identifier lists) and foreign content (SVG and MathML elements with
their namespace, SVG tag-name case fixes, `definitionURL`, the breakout tags, HTML and MathML
text integration points, self-closing foreign elements). `parse_frag` is the fragment algorithm
(context element, its namespace, the reset of the mode from it, `template` contexts).

A token goes again while a rule says "reprocess", at most 64 times (`TFUEL`): more than any chain
of rules needs (a start tag in "initial" passes five modes before "in body").

Where this differs from the standard (and so from a browser):

- Scripting is off: `noscript` is parsed as markup (in the head, its content other than
  `link`, `meta`, `style` and comments leaves the head, as the standard says for scripting off).
- The DOCTYPE is no node; it sets `Dom.quirks` only.
- A `template`'s contents are its children (no separate document fragment).
- html's tokenizer gives text in runs and switches to raw text, RCDATA or PLAINTEXT by the tag
  name alone, so a tag such as `xmp` inside `select` or in foreign content still makes raw text;
  CDATA sections in foreign content come as comments and are made text (an unterminated one
  differs).
- `select` is the classic one (no customizable select).
- Foreign attributes keep their names (no `xlink:`/`xml:` namespace adjustment, no SVG attribute
  case fixes); the tag-name fixes and `definitionURL` are done.
- A raw-text fragment context (`title`, `textarea`, `style`, `xmp`, `iframe`, `noembed`,
  `noframes`, `script`, `plaintext`): the whole markup is one text node (decoded for `title`
  and `textarea`), since html's tokenizer cannot start in those states. A fragment's form element
  pointer is not set from the context.
- The budgets: an element or text that does not fit is left out (its children then go to the
  nearest element that is in the tree).

The builder is checked against a Python reference written from the standard
(`gen/reftree.py`) on 402 cases (`gen/tree_cases.py`; 365 documents and 37 fragments): see
"Tests". Scripts' text: the tokenizer hands a script's text over as it does a style sheet's, and
the builder keeps it as the element's text child, written back raw.

## The binding: what differs from a browser

- `document.body` is the document itself when the page has no `body` element, because html
  implies none.
- `typeof` of a host object is `"function"`, which is script's typeof for host values.
  `console.log` of an object prints `[object]`.
- A host error, such as `HierarchyRequestError` from `appendChild` when the move would make a
  cycle, reaches the script as an `Error` whose `message` is the name. It is not a DOMException.
- `insertBefore(c, c)` throws (`specs.ins_ok` requires `r ≢ c`).
- (Wave 35) Timer numbers are positions in the timer list, from 1, shared by `setTimeout` and
  `setInterval` (so `clearTimeout` stops an interval too, as in browsers). A repeating timer's
  period is at least 1 ms (browsers clamp to 4 ms after nesting). `run_timers` runs at most
  `max_timers_run` timers, so an interval never cleared stops there.
- Timers run in order of their delay and then of creation, each at most once. A delay is not
  added to the time at which its timer was set, so a timer that a 100 ms timer queues with
  `10` runs before one queued at the start with `105`.
- `setTimeout` without a delay, or with a non-number delay, uses 0. A negative or NaN delay
  sorts as 0.
- Listeners added during a dispatch do not run in that dispatch. `stopPropagation` stops the
  event after the current object's listeners.
- (Wave 35) An options object's `once` and `capture` are read when an event is dispatched, by the
  global `__dom_flags` (a page could redefine it), not when the listener is added. Adding the
  same function for the same type on the same object again is ignored whatever its `capture`,
  and `removeEventListener` removes the first such listener whatever its `capture` (a browser
  keeps capture and bubble registrations apart). `passive` and `signal` are ignored.
- (Wave 35) HTML fragments (`innerHTML`, `outerHTML` reads, `insertAdjacentHTML`) are parsed by
  dom's builder with the nesting rules above, not the standard's fragment parsing algorithm;
  there is no context element (`innerHTML` of a `table` parses like anywhere else). Setting
  `outerHTML` is not supported (ignored). `innerText` is `textContent` (no layout).
- (Wave 35) `getElementsByTagName`/`ClassName` return arrays, not live collections. `dataset`
  and `style` are host objects: `Object.keys`, `in` and enumeration do not see their
  properties. `style` reads and writes the `style` attribute as declarations `name: value`
  (`specs.st_decls`): no CSS parsing of values, no shorthand expansion, written back as
  `a: b; c: d` (a browser writes a trailing `;`). `href` and `src` return the attribute as
  written, not the resolved URL. `nodeName` of a text node is empty, not `#text`.
- (Wave 35) `cloneNode` copies attributes and data, not listeners (as in browsers); a clone of
  the document is a fragment. `append`/`prepend`/`before`/`after` with a string make a text node;
  `after` takes the next sibling when called as its reference, so passing that sibling throws.
- The byte budget charges every new value. Replacing an attribute adds the size of the new data,
  and nothing is given back.
- (Wave 54) `globalThis` and `self` are `window`, the host object: `globalThis.x = 1` is ignored
  and a global `var` is not a property of `window`. `String(x)`, `'' + x` and templates of a
  `URL` or `URLSearchParams` give `[object Object]` (the engine's ToString of an object never
  calls a class's `toString`; script would need ToPrimitive to call it): use `.href` or
  `.toString()`. `TextEncoder.encode` returns an array (no typed arrays). `console.table` logs
  the JSON text. `document.links` lists every `a` element (with or without `href`), no `area`.
  `typeof localStorage.getItem` is `"undefined"` (a property read is a named item; the call
  works). `QuotaExceededError` is an `Error` whose message is that name. `requestAnimationFrame`
  is a 16 ms timer, not tied to painting. `crypto` uses `Math.random`'s generator (xorshift64
  seeded from the session's entropy and clock), not a cryptographic one.

## Browser wiring (wave 29: done in nav)

nav's `Session` keeps one `Engine<DomHost>` per page shown (`nav/src/scripts.rt`): `load_page` on
load, `dispatch` for clicks, `submit`, `input` and `change`, `run_timer` from the idle step, and
html's document of `serialize_full` shown. It maps what the browser shows back to nodes with
`link_node` and `control_node` (the rules above), not with node numbers in html's boxes. See nav's
README, "Scripts".

### Wave 71 (two fixes)

- `insertBefore(c, r)`, `prepend`, `before` with the node as its own reference (`r` = `c`, a
  child of the parent): the reference becomes `c`'s next sibling, as the DOM standard's
  pre-insert says, so `p.insertBefore(c, c)` leaves `c` in place instead of throwing a
  HierarchyRequestError. Proved: `ins_any` is restated through `specs.self_ref`
  (`specs/Build.antt`; old wording `insert_s d p c r`), and `edit::self_ref` meets it.
- `document.currentScript`: the running script's element while a page script runs
  (`run_script` sets the prelude's `__cur_script` to its index among the page's scripts,
  external ones counted, `__next_script`), null afterwards (timers, events). Tested only
  (`self_reference_and_current_script`); not established for scripts nav runs out of order.

## What is proved

The crate is `#![total]`. Every function terminates (each loop has a measure). No function
panics: indexing, arithmetic overflow and slices are proved in range. The proofs check with
`tools/rbuild run //dom:dom.dev` and are part of `tools/rbuild build //dom`.

### The tree invariant

`specs/Dom.antt` `DomOk` and `specs/Tree.antt` `Wf` state the invariant. They require:

- each child's parent is the node that lists it (`down`, `back`);
- no node is listed twice (`uniq`);
- every chain of parents ends, so there are no cycles (`ends`);
- the three lists have the same length;
- the node budget holds (`count`), and the byte budget holds (`held`, `bytes`);
- the document has no parent (`top`);
- only the document and elements have children (`leafy`).

Every `Dom` carries a ghost proof of `DomOk`. So after any operation, any script, any listener
and any timer, the tree is still a tree within its budgets. This is proved by construction: each
change to `nodes` or `shape` has to re-establish the field. The main lemmas, in
`proofs/Tree.antt`, are:

- `attach-ok`: attaching keeps `DomOk`, given `can_attach`, which includes "p is not under c";
- `detach-ok`;
- `add-ok`;
- `replace-ok`.

### Operations

Each operation has an `ensures` equal to a function on the abstract tree in `specs/Ops.antt`:

- `get_element_by_id ≡ by_id` (the first node in preorder whose `id` equals the argument);
- `query_selector_all ≡ qsa` (the nodes below root, in preorder, whose `path` matches some
  selector of `rule_sels`, by `css::matches`), and `query_selector ≡ head_opt qsa`;
- `text_content ≡ text_content`, `children ≡ els (kids_of ..)`, `parent ≡ up_of`,
  `tag_name ≡ tag_of`, `get_attribute ≡ attr_of`, `classes ≡ classes_of`,
  `has_class ≡ any_same`, `path ≡ path`, `below ≡ below`;
- `set_attribute`, `remove_attribute`, `add_class` and `remove_class`: the result is
  `can_edit …` and the new nodes are `set nodes n (set_attr_d / drop_attr_d / class_add_d /
  class_remove_d …)`. The shape does not change.
- `create_element` and `create_text_node`: `add_s`;
- `insert_before`: the result is `ins_ok`, the new shape is `ins_s`, the nodes do not change, and
  the whole Dom is `insert_s`;
- `remove_child`: the result is `is_kid`, the shape is `detach_s`, and the whole Dom is
  `remove_s`;
- `clear ≡ clear_d`, and `set_text_content ≡ set_text_s` (`specs/Host.antt`);
- `body ≡ body_of` and `title ≡ title_of`.
- (Wave 35, selectors) `matches ≡ matches_s` (`any_match` of `css::matches` on the node's
  `path`), `closest ≡ closest` (fuel walk `closest_go`; lemma `closest-step` in
  proofs/Ops.antt), `by_tag ≡ by_tag`, `by_class ≡ by_class`; loop invariants
  `query-impl-Dom-2-closest`, `-by_tag`, `-has_all`, `-by_class`. `querySelectorAll` was already
  `qsa`. So each result is the document-order list of the nodes below root for which
  `css::matches` holds (or the tag / class test), as the brief asks.
- (Wave 47, wirecss item 2: selectors with kin) **Restated:** `qsa`, `matches_s` and `closest`
  now test each node with `any_match_k sels (path ds s n) (kins ds s n)`: css's `matches_k`
  given, for each element of the path, its `Kin` (`kin_at`: its element siblings before it,
  nearest first, each as `sy_el` of its tag and attributes with its index among the parent's
  element children, by `bef_go`; and the parent's number of element children, `length (els ds
  (kids_of s.kids p))`; none and 0 for a node without a parent). Old wording: "`any_match sels
  (path ds s n)`, by `css::matches`" (no siblings, so `+`, `~`, `:last-child`, `:only-child`,
  `:nth-last-child()` never matched). New wording of the three results: `querySelectorAll` is the
  document-order list of the elements below root for which `matches_k` with the node's kin holds
  for a selector of the list; `matches` is that test on the node; `closest` the first node of the
  walk up for which it holds. Code: `kin_at ≡ kin_at`, `kins ≡ kins` (fuel walk parallel to
  `path`; lemma `kins-step`, `proofs/Ops.antt`), `any_match_k ≡ any_match_k`, private
  `before_of ≡ bef_go … []` (invariant `query-impl-Dom-before_of`) and `el_ix`. `closest-step`
  is restated the same way.
- (Wave 62, builder) **The tree builder equals its spec machine and is total.** Every function
  of `src/build.rt` (about 300) has `ensures` equal to its function in `specs/Build.antt`:
  `build_sc ≡ build_sc`, `build ≡ build_s`, `parse ≡ parse_s` (with html's
  `tokenize_sc ≡ tokenize_sc`), `parse_frag ≡ frag_s`, each mode handler (`t_mode_start`,
  `t_mode_end`, `t_text_go`, `t_eof_go`, ...), the adoption agency algorithm (`t_adoption`,
  `t_aaa_round`, `t_inner_step`, `t_aaa_fb`), foster parenting (`t_foster_place`), the reset of
  the mode, the quirks flag (`dt_quirks`). The crate is `#![total]`: every loop is bounded (by
  fuel or by a list's length), so the builder terminates on every input and never panics. Step
  lemmas `scan-step`, `afe-step`, `clear-step`, `rewind-step`, `rc-step`, `special-step`,
  `inner-step`, `aaa-step`, `rsel-step`, `reset-step`, `start-step`, `end-step`, `text-step`,
  `eof-step`, `noah-step` (`proofs/Build.antt`); loop invariants `build-impl-Builder-*` and
  `build-run` (`proofs/Invariants.antt`); three answers in `proofs/BuildGoals.antt` (the shut
  `t_mode_start`, `t_mode_end` and `TFUEL`). The result is a tree within the budgets: it is a
  `Dom`, whose ghost field `ok` holds `DomOk` for its nodes, shape and budgets (the struct
  invariant, checked at every change the builder makes), for `build_sc`, `parse` and `parse_frag`
  alike.
- (Wave 62) What changed in the statements: `build ≡ specs.build_s toks mn mb` and
  `parse ≡ specs.parse_s page mn mb` keep their wording; the functions they name are now the
  standard's machine (old: html's nesting rules). `graft ≡ graft_s` gained the namespace list
  (`gr_add`/`gr_k`/`gr_step`/`gr_list` take `f.ns`); `set_inner_html` and
  `insert_adjacent_html` are stated with `frag_of` (the fragment algorithm with the context
  element) in place of `parse_s`.
- (Wave 35, HTML) `set_inner_html ≡ set_inner_s`, `inner_full ≡ inner_s`,
  `outer_full ≡ outer_s`, `insert_adjacent_html ≡ adj_s`, `graft ≡ graft_s` (invariant
  `edit-impl-Dom-2-graft`), `ins_any` (a fragment's children moved, else `insert_s`).
- (Wave 35, tree API) every function of `src/api.rt` `≡` its namesake in `specs/Api.antt`
  (`next_sib`, `prev_sib`, `next_el`, `prev_el`, `last_kid`, `first_el`, `last_el`,
  `parent_el`, `contains_s`, `type_of`, `rm_s`, `repl_s`, `clone_s`, `kebab`, `ds_name`,
  `trim`, `st_get`, `st_put`), and `snapshot` returns the Dom itself (`result ≡ self.now`).

### The binding

`DomHost`'s `Host::call` is proved to meet script's contract
`(self.new, result) ≡ answer self.old id args strs`, with
`answer = host-impl-Host-for-DomHost-answer` (`specs/Host.antt`, exported by `specs/Impls.antt`).
That answer is written with the abstract operations above:

- property reads: `h_get` (`node_get`, `ev_get`);
- property writes: `h_set` (`node_set`);
- method calls: `h_method` (`node_method`, `class_method`, `ev_method`);
- `console.log`: `put_log` of script's `log_line`;
- `alert`;
- `setTimeout`: `add_timer`;
- `addEventListener`: `listen`.
- (Wave 35) property reads `node_get2` (HTML, siblings, `nodeType`, `data`, `dataset`/`style`
  objects, `refl_get`) and `get_rel2` (`dataset.x`, `style.x`); writes `node_set2`
  (`set_inner_s`, `set_text_s`, `refl_set`) and `set_rel3`; methods `node_method2`/`3`
  (`matches_s`, `closest`, `by_tag`, `by_class`, `adj_s`, `repl_s`, `clone_s`, `rm_s`,
  `put_all` for `append`/`prepend`/`before`/`after`) and `method_rel2` (`style` methods);
  `setInterval`: `add_timer` with `every`; `clearTimeout`/`clearInterval`: `clear_timer`;
  `removeEventListener`: `unlisten`; `listen` now skips duplicates (`l_any`);
  `currentTarget` and `stopImmediatePropagation` in `ev_get`/`ev_method`.
- (Wave 54) Storage: reads `get_rel2` gained `LS_REL`/`SS_REL` (`store_get`) and `get_rel`'s
  window branch `win_get` (`localStorage`, `sessionStorage`); writes `set_rel3` gained
  `store_set`; methods `method_rel3` gained `store_method` (`st_find`, `st_set`, `st_drop`,
  `st_key`, `store_fits`, `with_area`). The document: `get_rel` for node 0 goes through `doc_get`
  (`readyState`, `forms`, `images`, `scripts`, `links`, then `node_get` as before). The contract
  gained `eqb id ID_RANDOM` (`rand_reply`) before its last case. Each is a restatement by
  addition: every key and id that answered before answers as before (the new cases only replace
  `RUndef`/unchanged-host fall-throughs for keys and objects that had none).
- (Wave 41) `__fetch` (`ID_FETCH`): `fetch_send` (`host-impl-DomHost-fetch_send`): the request
  is exactly `net_send`'s on the arguments after the promise, and the promise is kept with the
  id the request got (`h.net.next`); past the budget a `TypeError` and nothing kept. The
  contract `host-impl-Host-for-DomHost-answer` gained one case, `eqb id ID_FETCH`, in front of
  its last (`RUndef`); every earlier case is word for word the same, so every id that answered
  before answers as before (a restatement by addition: listed).

So the effect of each DOM call a script makes is proved, both on the tree and on the log,
listener and timer lists. Combined with script's own `Agrees` theorems (still all proved), a
script's run follows script's specs, with these host answers at each call.

### Additions to script (additions only; script's build and tests pass)

New items:

- the `Reply` cases `RVal(Value)` and `RArr(Vec<Value>)`;
- the constants `HOST_OBJ` (2^32), `HOST_GET`, `HOST_SET` and `HOST_METHOD` (just below it);
- `Engine::run_more(source)`: runs another script in the same globals and heap;
- `Engine::set_global(name, v)`;
- `Engine::swap_host(h)`.

`VHost(k)` with `k ≥ HOST_OBJ` is a host object. Reading a property, writing one, `++`/`--` and
calling a method on it go to `Host::call` with `HOST_GET (o, key)`, `HOST_SET (o, key, v)` or
`HOST_METHOD (o, name, args…)`.

Restated statements in `specs/Eval.antt`:

- `bump` now takes the host's `answer` as an argument.
- `update`, `assign` and `call_member` have a new first case, for host objects.
- `expr_node`'s `Member` and `Index` cases use `key_get`.
- `reply_done` has cases for `RVal` and `RArr`.
- The `Answer`, `reply_done`, `host_reply` and `host_call` block moved above `bump`, so that
  `bump` can use it.

The new spec functions are `is_hobj`, `key_get`, `key_put`, `get_at` and `put_at`.

The reason for the restatements is that a property access on a host object must reach the host.
For any value that is not a host object (`is_hobj` false), each restated function reduces to its
old definition. Every `Agrees` theorem is still proved, unchanged in statement.

`run_more` has the `Spent` invariant (`run-impl-Engine-H-run_more` in script's
`proofs/Invariants.antt`): it never adds steps or heap.

(Wave 29) One more addition to script, a clause only: `start` (and so `Engine` creation)
`ensures budget { (result.0.st.steps ≤ limits.steps) × (result.0.st.limit ≡ limits.heap) }`.

### Wave 29 (pagescript) statements

- `serialize_full`: `result ≡ specs.ser_full dom.now.nodes dom.now.shape.kids` (above), with
  `put_text` (`esc_text`), `put_value` (`esc_value`), `put_start` (`start_tag`), `put_end`
  (`end_tag`) and the invariants `ser-push_items`, `ser-impl-Dom-2-put_full` and the answer
  `ser-impl-Dom-2-put_full-loop-fuel-preserved` (proofs/Ser.antt).
- `spent` clauses (`specs.Spent e.old.st e.new.st`: steps never grow, the heap limit never
  changes) on `set_event`, `end_timer`, `dispatch`, `dispatch_window`, `run_timers` and
  `run_timer`.
- `engine_for` `budget`: an engine made has at most `limits.steps` steps and heap limit
  `limits.heap`. `load_page` `budget`: the engine returned has at most `limits.script.steps`
  steps left and heap limit `limits.script.heap` (loop invariant `page-load_page`).
- (Wave 41) `engine_for` keeps its `budget` clause with `bind_async` added; `spent` on the
  rewritten `drain` (loop invariant `page-drain`), `net_done`, and the new `take_wait`,
  `push_str`, `call_global`. Every clause of dom keeps its wording; nav's (`spent`, `budget`,
  `script_net`'s `padlock`/`refused`/`marks`, `run_one`'s `ran`, …) are untouched and still
  proved.

### Wave 67 (interact): the wheel

The prelude's kind 9 (`WheelEvent`) now carries the wheel: `deltaY` (pixels, positive towards the
end of the page: the browser passes the distance and whether the wheel turned up), `deltaX` 0,
`button`/`buttons` 0, besides the mouse coordinates (`more` = x, y, px, up). nav fires it as
`wheel` (bubbles, cancelable: `Session::script_wheel`); a canceled one does not scroll. Only
tested (tests/gweb.py `interact`: a page's listener logs `wheel 1 48` and `wheel 2 -48` and its
`preventDefault` keeps the page still). No selection surface for scripts (`getSelection`,
`selectionStart`/`End`, `select()`): not done in wave 67.

### Wave 57 (events): events proper, input, history, geometry

**API (additions).** `fire_event(e, x, kind, typ, bubbles, cancelable, ..)` makes an event in the
page (the prelude's `__mk`: kind 0 `Event`, 1 `MouseEvent`, 2 `KeyboardEvent`, 3 `FocusEvent`,
4 `InputEvent`, 5 `UIEvent`, 6 `SubmitEvent`, 7 `PopStateEvent`, 8 `HashChangeEvent`, 9
`WheelEvent`) and dispatches it at host object x with `dispatch_ev`: the handler attributes on the
path compiled (`compile_all` at load, before the scripts), `__begin`, then each entry of
`DomHost::order(x, typ, bubbles)` in turn (`__fire_one`: `once`, `passive`, a handler's `return
false`, `stopPropagation`, `stopImmediatePropagation`), `__done` gives whether it was canceled.
`dispatch(e, n, typ, ..)` (clicks, submit) is `fire_event` (old and new wording on its doc
comment). Also `js_entry`, `focus_target`, `focus_node`, `set_view` (scroll, size; the width is
`DomHost::vw`, what `matchMedia` evaluates at), `take_submit`, `take_text` (`__hist_take`,
`__scroll_take`), `set_loc`, `call_entry` (`__hmove`, `__geo`), `num_value`.

In scripts: `addEventListener(type, f, capture | {once, capture, passive, signal})` and
`removeEventListener` on every node, the document and window (the host prototype `__ET`, set with
script's `Engine::set_host_proto`), `dispatchEvent`, `Event`/`CustomEvent`/`UIEvent`/`MouseEvent`/
`KeyboardEvent`/`FocusEvent`/`InputEvent`/`SubmitEvent`/`PopStateEvent`/`HashChangeEvent`/
`WheelEvent`, `document.createEvent` + `initEvent`, `target`, `currentTarget`, `type`, `bubbles`,
`cancelable`, `eventPhase`, `defaultPrevented`, `composedPath()`; `onT` properties and attributes
(one handler per object and type, kept in its place when replaced); `el.click()`, `focus()`,
`blur()`, `form.submit()`, `requestSubmit()`, `reset()`; `document.activeElement`; expandos on
nodes, the document, window and `history` (script's `RFree`); `history.pushState`, `replaceState`,
`back`, `forward`, `go`, `state`, `length`; `location.hash`/`search`/`pathname` setters;
`getBoundingClientRect`, `getClientRects`, `scrollIntoView`, `offsetWidth/Height/Left/Top`,
`clientWidth/Height`, `scrollWidth/Height`, `scrollTop/Left` (getters on `__ET`, from the layout the
browser gives with `__geo`), `innerWidth`, `innerHeight`, `scrollX/Y`, `scrollTo`, `scrollBy`,
`matchMedia(q).matches`.

**Proved** (clause `ensures` of each function named, `specs/Events.antt`, `specs/Host.antt`):
- `DomHost::order` ≡ `specs.ev_order h x t b` = `dispatch_order h.listeners x (ev_ups h x) t b`:
  the capturing listeners from the window down to the parent (phase 1), at the target the
  capturing then the other listeners (phase 2), then, if the event bubbles, the non-capturing
  ones from the parent up to the window (phase 3), on each object in the order added
  (`events-cap_phase`, `events-bub_phase`, `events-on_obj`, `events-impl-DomHost-ev_ups`,
  `events-dispatch_order`). The script part (`__fire_one`, `__dispatch`) follows that list; it is
  tested, not proved.
- Restated: `l_is`/`l_any` (old: no capture argument; now a listener is one per object, type,
  function *and capture*, handlers apart), `listen h x t f fl` (old: `listen h x t f o`, keeping
  `opts`, refusing a duplicate whatever its capture), `unlisten h x t f c` (old: no `c`),
  `method_rel` (old: nodes' and window's `addEventListener`/`removeEventListener` were `listen`/
  `unlisten` and a name window lacks gave undefined; now nodes and window answer `ev_call`'s names
  first and other names are free), `h_get` (new first case: `onT` gives the handler), `h_set` (new
  first case: `on_set`), `set_reply` (old: undefined for every write; now `RFree` for window's
  names, nodes' names outside `node_sets`, and every name of `history`), HOST_GET's reply
  `free_or` (undefined becomes free), `method_rel2` (old: `history`'s other methods undefined; now
  free), `set_rel3` (old: `location.href` only; now `loc_sets`/`loc_ref`: `hash` is `#t`, `search`
  `?t`, `pathname` t).
- New: `ev_call` (`__listen`, `__unlisten`, `__order`, `__alive`, `__end`, `__path`, `__id`,
  `__media`), `media_m q w = 0 < length (parse_w w ("@media " ++ q ++ " {a{b:c}}"))` (css's
  `parse_w`, called, not changed), `loc_sets`, `loc_ref`, `on_set`, `h_put`, `h_drop`, `hit_vals`.
- Budgets: `fire_event`, `dispatch_ev`, `compile_all`, `js_entry`, `set_view`, `take_text`,
  `set_loc`, `call_entry` keep `spent` (loop invariants `page-dispatch_ev`, `page-compile_all`,
  `page-compile_path`, `page-call_entry`).

**Only tested.** The JS side of dispatch, the event classes, handlers' compilation and `return
false`, focus, `click()`, `submit()`/`reset()`, history and geometry in the prelude:
`dom_test` (the corpus against node, 28 pages: wave 57 adds `26-dispatch` (capture, target,
bubble, `eventPhase`, `once`, a duplicate refused, capture-keyed removal, an attribute handler with
`this`, a property handler, `stopImmediatePropagation`), `27-expando` (expandos on nodes, a moved
id, window, a new node, read from a listener), `28-tostring` (class `toString`/`valueOf` in
`String`, templates, `+`, `join`, keys, `textContent`, `setAttribute`, `className`, host
arguments)); `gen/refdom.js` given handlers, `eventPhase` and capture-keyed listeners. nav's and
gweb's tests drive the rest.

**Not established.** `in` on a host object throws "not supported"; a name the host answers (a
node's `id`, window's `document`) is never an expando; window's and history's expandos made
before `set_host_proto` have no prototype (the prelude sets them up in `__init_page`);
`offsetLeft`/`offsetTop` are page coordinates (no offsetParent); `clientWidth`/`clientHeight` of an
element are its border box; `scrollTop` of an element is 0; `matchMedia` gives no change events;
`history.go(n)` for n < -1 goes one step back; `location.replace` adds an entry as `assign` does;
`URL` is still the prelude's own (the theorem that `new URL(r, b).href` is nav's `resolve b r` is
not done: dom cannot call nav's `resolve`, and moving `resolve` into dom was not done).

### Mutation checks

Each check broke the code, confirmed that the proof check fails, and restored the code (wave 35's
with `tools/rbuild run //dom:dom.dev -- --only MODULE`, the same checker as the build):

| Check | Change | Result |
| --- | --- | --- |
| M1 | Removed `attach`'s cycle check, in the code and in `can_attach` alike | `attach-ok` fails: tree invariant |
| M2 | `get_element_by_id` skips node 1 | `by_id` loop goal fails |
| M3 | `remove_child` accepts any parent | `is_kid` / `remove_s` goals fail |
| M4 | `node_get "id"` reads `class` | `node_get` fails |
| M5 | `classList.add` adds duplicates | `class_add` fails |
| M6 | `preventDefault` sets `stopped` | `ev_method` fails |
| M7 | script's `key_get` sends `HOST_SET` | script's `key_get` fails |
| M8 | `clicks_of` loses its bound | index goal fails |
| M9 | the `alert` line loses its newline | `Host::call` against `answer` fails |
| M10 | `querySelectorAll` searches from the document | `node_method` fails |
| M11 (wave 29) | `put_end` writes `<t>` without the `/` | `ser-put_end` fails (`end_tag`) |
| M12 (wave 29) | `load_page` adds a step before `DOMContentLoaded` | `page-load_page` `budget` fails |
| M13 (wave 29) | `run_timer` adds a step before the call | `page-run_timer` `spent` fails |
| M14 (wave 35) | `closest` starts at the parent | `query-impl-Dom-2-closest` fails |
| M15 (wave 35) | `has_all` (class test) negated | `query-impl-Dom-2-has_all` fails |
| M16 (wave 35) | builder `strip_one` forgets the link to reopen | `build-impl-Builder-strip_one` fails |
| M17 (wave 35) | `graft_one` attaches under the node's own copy, not its parent's | `edit-impl-Dom-2-graft_one` fails |
| M18 (wave 35) | style declarations joined with `,` | `api-join_decls` fails |
| M19 (wave 35) | `clearTimeout` stops every timer | `host-impl-DomHost-clear_timer` fails |
| M20 (wave 35) | `removeEventListener` removes every match | `host-impl-DomHost-unlisten` fails |
| M21 (wave 35) | a fragment inserted as itself | `edit-impl-Dom-2-ins_any` fails |
| M22 (wave 35) | `replaceChild` skips its NotFoundError check | `api-impl-Dom-replace_child` fails |
| M23 (wave 35) | `innerHTML` read gives `outer_full` | `host-impl-DomHost-node_get2` fails |
| M24 (wave 38) | `document.cookie = …` kept past `max_items` | `host-impl-DomHost-cookie_set` fails |
| M25 (wave 41) | `fetch_send` keeps the promise under id + 1 | `host-impl-DomHost-fetch_send` fails |
| M26 (wave 41) | `fetch_send` passes the promise on to `net_send` (`args`, not the rest) | `host-impl-DomHost-fetch_send` fails |
| M27 (wave 41) | `Host::call` answers `ID_FETCH` with `net_send` | `host-impl-Host-for-DomHost-call` fails |
| M28 (wave 41) | `drain` adds a step before each `run_jobs` | `page-drain` (`spent`) fails |
| M29 (wave 41) | `net_done` adds a step before `settle` | `page-net_done` (`spent`) fails |
| M30 (wave 41) | `engine_for` adds a step after `bind_async` | `page-engine_for` (`budget`) fails |
| M31 (wave 47) | `before_of` appends each sibling instead of putting it in front (`acc.push(e)`) | `query-impl-Dom-before_of` invariant fails |
| M32 (wave 47) | `kin_at` counts all the parent's children (`kids_of(p).len()`) | `query-impl-Dom-kin_at` fails |
| M33 (wave 47) | `query_selector_all` tests with no kin (`any_match_k(.., &[])`) | `query_selector_all` invariant fails |
| W1 (wave 54) | `after_entry` adds a step before `drain` | `page-after_entry` (`spent`) fails |
| W2 (wave 54) | `st_set` never marks the key found (so it appends a second pair) | `store-st_set` fails |
| W3 (wave 54) | `store_fits` allows a 65th pair (`<=`) | `host-impl-DomHost-store_fits` fails |
| W4 (wave 54) | `document.forms` lists `img` elements | `host-impl-DomHost-doc_get` fails |
| W5 (wave 54) | `rand_next` shifts by 12, not 13 | `host-rand_next` fails |
| V1 (wave 57) | `cap_phase` gives phase 3 | `events-cap_phase` fails |
| V2 (wave 57) | `l_on` ignores capture | `events-l_on` fails |
| V3 (wave 57) | `DomHost::order` always bubbles | `events-impl-DomHost-order` fails |
| V4 (wave 57) | `ev_ups` gives the next node up, not the parent | `events-impl-DomHost-ev_ups` fails |
| V5 (wave 57) | `unlisten` matches capturing listeners only | `host-impl-DomHost-unlisten` fails |
| V6 (wave 57) | `set_reply` without `history`'s names | `host-set_reply` fails |
| V7 (wave 57) | `location.hash = t` goes to `?t` | `host-loc_ref` fails |
| V8 (wave 57) | `matchMedia` needs two rules | `host-media_m` fails |
| T1 (wave 41, not a proof) | `take_wait` takes the first promise whatever the id | the build passes; `page_network` and `page_async_network` fail |
| T2 (wave 41, not a proof) | nav's `script_tick` never resumes waiting jobs | the build passes; nav's `promise_jobs_resume_on_ticks` fails |
| M19 (wave 62) | the adoption agency algorithm's outer loop runs 7 times in the code (8 in the spec) | `build-impl-Builder-aaa_loop` fails (`loop-f-init`) |
| M20 (wave 62) | `fuel()` returns 63 (`TFUEL` is 64) | the answer `build-fuel-returns` (`proofs/BuildGoals.antt`) no longer checks |
| T3 (wave 62, not a proof) | foster parenting appends to the table's parent instead of inserting before the table, in the code and the spec alike | the build passes; 30 of the 402 `treetests` cases fail |

## Only tested

These are tested in `src/tests.rt` (`tools/rbuild test //dom:all`) or with `gen/check.sh`:

- (Wave 62) **Tree construction conformance**: `src/treetests.rt` (generated by
  `gen/treetests.py`, with `src/treedata.rt` and `corpus/tree/tests.dat` in html5lib's format)
  runs the builder on each of 402 cases (`gen/tree_cases.py`: 365 documents, 37 fragments, by
  insertion mode, misnesting, tables, select, template, foreign content, DOCTYPEs) and compares
  its tree (html5lib's dump, namespaces shown) and quirks flag with the Python reference
  `gen/reftree.py`, written from the standard: 402 of 402 equal. The reference was compared
  with Chrome (`/usr/bin/google-chrome --headless`, offline, `gen/chrome_tree.py`): 398 of 402
  equal; 3 differ because Chrome has the customizable `select` (we and the reference do the
  classic one), 1 because Chrome's dump shows a template's contents apart.
- (Wave 62) **The stack of open elements** (`gen/stackcheck.py`, on the reference over the 365
  documents, after every token): every entry is an element in the document under the first
  entry, the root `html` (0 failures). The literal "each entry is a child of the one before"
  fails in 10 documents (foster parenting and the adoption agency algorithm), as the standard
  says it does. Neither is proved in the logic.
- (Wave 62) **Text is kept**: that each byte of a text token is in exactly one text node except
  where the standard drops it (U+0000 in body, select, table text and foreign content becomes
  U+FFFD or is dropped as the standard says; white space in the modes before body, after body,
  in frameset modes and in tables outside table text; the first LF after `pre`, `listing` and
  `textarea`; non-white-space text in the frameset modes) is tested only, through the corpus
  equality with the reference.

- **Round trip**: `build(tokenize(serialize(d)))` gives the same tree as `d`. The test is
  `round_trip_corpus`: serialize is a fixpoint on html's 12 model pages (`html/model/pages`), plus
  structural checks. `nesting_rules` and `builds_a_tree` cover the rules above.
- **Same page**: `html::page(serialize(build(tokenize(p)))) == html::page(p)`. The test is
  `page_unchanged_corpus`, comparing `doc::print` text. There are 0 differences on the 12 pages.
- (Wave 54) **Corpus pages 24-25**: `24-globals` (readyState through the load, the
  collections, every console method and `group` indentation, `self`, `navigator`,
  `performance`, `URL` resolution and parts, `searchParams` written back, `URLSearchParams`, an
  invalid URL's `TypeError`, the `encodeURI` family, `atob`/`btoa`, `TextEncoder`/`TextDecoder`,
  `crypto`, `CustomEvent`, a timer's extra arguments, `requestAnimationFrame`) and `25-storage`
  (setItem, named properties, length, key, removeItem, the 4096-byte limit, sessionStorage,
  clear) against `gen/refdom.js`, which now gives node's own `URL`, `URLSearchParams`, `atob`,
  `btoa`, `Event`, `CustomEvent` and a `Storage` with dom's limits: 25 pages, 0 differences.
  Hand cases: `page_engine_handover` (a job's error, `Uncaught (in promise)`, the `TypeError` of a
  failed fetch, `set_time`, a throwing listener's job), `page_storage` (the given pairs, methods
  and properties, what `take_store` gives, the quota), `page_random_ready` (`Math.random` in
  [0, 1) and the same for the same seed, `readyState`).
- **Scripts against node**: `script_corpus_matches_node` checks 25 script pages (wave 54: 24-25; wave 41: 21-22 added; wave 47: 23-kin, sibling selectors in querySelectorAll, matches and closest, refdom.js given `+`, `~`, :first-child, :last-child, :only-child, :nth-child(N), :nth-last-child(N)) in
  `corpus/script/` (text, attributes, classList, create/insert/remove, selectors, events with
  bubbling, preventDefault and stopPropagation, timer order, DOMContentLoaded and load, errors and
  external scripts, the tree rules, forms, children, a counter, a todo list, alert). Each page,
  with its clicks, gives the same tree and log as `gen/refdom.js` under local node. There are 0
  differences. `gen/check.sh DEMO` runs that comparison with the demo and regenerates the
  `.expected` files. `python3 gen/pages.py` then embeds them.
- **Hand cases**: `page_scripts`, `page_events_and_errors` and `page_budgets` (an endless loop
  runs out of steps and stops later scripts; the node budget holds; external scripts are listed),
  plus `queries`, `edits`, `edit_budgets` and `budgets_hold`.
- **innerHTML**: `inner_html` and `set_inner_html`; (wave 35) `edits` checks `inner_full`,
  `outer_full`, `insert_adjacent_html` and fragment insertion; `tree_api` checks siblings,
  `contains`, `cloneNode`, `replaceChild`, `remove`, the style declarations and `ds_name`.
- (Wave 35) **Corpus pages 17-20** (`17-select`, `18-html`, `19-tree`, `20-events`) cover every
  item of the wave against `gen/refdom.js` (now 20 pages, 0 differences): selectors; innerHTML
  get/set, outerHTML, insertAdjacentHTML at the four positions, innerText; the tree and
  attribute API, dataset, style, reflection, fragments, cloneNode, replaceChild; capture and
  bubble order, once, removeEventListener, duplicates ignored, stopImmediatePropagation,
  currentTarget, DOMContentLoaded and load after the scripts, setInterval with clearInterval,
  clearTimeout, timer numbers. refdom parses HTML fragments with the demo's builder
  (`DOMDEMO`, default `build/domdemo`), since that is dom's documented behaviour.
- (Wave 35) **The order of listeners and timers** (capture phase, once, stopImmediatePropagation,
  intervals re-armed) is only tested: `dispatch` and the timer runs have no functional spec.
- (Wave 29) **Full serialization, same page**: `page_full_corpus`: `html::page(serialize_full(..))`
  equals `html::page(p)` on 9 of html's 12 model pages; on `blocks`, `inline` and `soup` the
  bold/italic marks close at other places (misnested inline elements are closed where the
  tree has them), which shows the same text. `load_keeps_engine` covers `load_page`.
- (Wave 38) **The network prelude**: `page_network` (promise order: synchronous code, then
  `then` handlers, `Promise.all`, `catch` of a rejection returned from a handler, `finally`;
  `fetch` POST with body and header lines, `Response.json`, an XHR's `readyState`, `status`,
  `responseText`, a failed request rejecting with `TypeError`; `document.cookie` written and
  read; `location.pathname`; `location.href` set and `history.back()` noted), and nav's
  `scripts_on_the_network` and tests/web.py's `/net/` pages. The host side (`location`, `history`,
  `document.cookie`, `__net`) is within `Host`'s proved contract (`answer`, `h_set`: `net_send`,
  `cookie_set`, `go_to`, `loc_get`), like every other binding; what the prelude's script code
  does is only tested.
- (Wave 41) **Engine promises**: `page_network` (wave 38's test, unchanged, passes again);
  `page_async_network` (`async`/`await` with `fetch` and `json()`, a refused fetch caught in an
  async function, `waits` filled and emptied, an answer twice or to an unknown id ignored, a 404
  answer); `page_jobs_resume` (a budget cut leaves jobs queued; a drain without steps keeps them;
  after `add_steps` they run; the cut job is lost: 9 of 10 finish); nav's
  `promise_jobs_resume_on_ticks` (the queue left by the load shrinks at the next tick and is empty
  after more). The promise order against node: corpus pages `21-promises` (then/catch/finally,
  all/race/allSettled, thenables, `queueMicrotask`, jobs after a script, after
  `DOMContentLoaded`, after each timer and between two click listeners) and `22-async` (async
  functions and methods, `await` in a loop and in try/catch/finally, a timer awaited, a class, a
  `Map`, a regular expression): 0 differences (22 pages). `gen/refdom.js` now runs its context
  with its own microtask queue (`microtaskMode: 'afterEvaluate'`) and drains it after each
  listener and timer (`checkpoint`), as a browser does; the 20 older pages are unchanged by that.
  tests/web.py's `/net/async.html` (an async function awaiting `fetch` and `json()`, with a class,
  a `Map`, regular expressions and spread), pixel-checked (dump `async`).
- (Wave 29) **The wiring rules**: `link_node`, `control_node` and `key_number` are tested through
  nav's `scripts_of_a_page` and tests/web.py's scripted page (pixel-checked).

## Not established

- (Wave 62) **The text and stack properties as theorems.** The builder is proved equal to its
  machine and total, but no theorem says the text of the tokens is kept or that the stack holds
  elements of the document: both are tested only (above). "Each stack entry is a child of the one
  before" is false in the standard itself (foster parenting).
- (Wave 62) **That the machine is the standard.** `specs/Build.antt` is written from the
  standard and checked against Python and Chrome on the corpus; no formal statement of the
  standard exists to prove it against.

- **The round trip as a theorem.** It would need the tokenizer and the tree builder as functions
  in the logic, with theorems relating them to `serialize`. They have no functional spec. Trees
  made by the mutation operations can also break the builder's rules, so for them the round trip
  is false: for example a `div` appended into a `p`, children of a void element, adjacent text
  nodes, or more than 128 levels of nesting. Their serialization reads back as a different tree.
  This is tested only on parsed pages.
- **"Same page" as a theorem.** It is corpus-tested only, with 0 differences.
- **`run_page`, `dispatch` and `run_timers` have no functional `ensures`.** What is proved for
  them:
  - they are total and do not panic;
  - every loop is bounded: by the number of scripts, by the listeners present when the dispatch
    began, by `max_timers_run` and by the nodes;
  - each script, listener and timer runs through script's `Engine` under one shared `Limits`
    budget, which script proves is never exceeded (`Spent`);
  - the tree keeps `DomOk` throughout.

  Neither the order of runs nor the bubbling path is stated as a theorem. Both are tested only.
- **`clicks_of`** is only tested. (Wave 29) `scripts_of` is html's `page_scripts` (proved equal to
  html's `specs.scripts`), so it agrees with html's tokenizer by construction; that the text a
  script element holds in the tree is that same text is tested (`script_text_in_tree`).
- **`inner_html`** (implied end tags omitted) has no spec. (Wave 35) `set_inner_html` has one
  (`set_inner_s`), but **the round-trip theorem the brief asks for is not proved**: that after
  `innerHTML = s`, reading `innerHTML` gives `ser_full`'s serialization of the parse of `s`, and
  that the rest of the tree is unchanged. Both are stated by the specs (`set_inner_s` is
  `graft_s` of `frag_of` after `clear_d`; `inner_s` is the `sf_go` walk), but the proof needs an
  isomorphism lemma between the grafted copy and the fragment's tree (node numbers differ) and
  that `sf_go`'s fuel suffices, neither of which exists. It is tested on corpus page 18 and in
  `edits`.
- (Wave 35) `outerHTML` set, `innerText` with layout, live collections, `passive`/`signal`
  listener options, `MutationObserver`, `event.eventPhase`: not done (wave 54 added
  `requestAnimationFrame` as a timer).
- (Wave 29) **`serialize` (implied end tags omitted)** has no spec; the browser uses
  `serialize_full`, which has one. That `ser_full`'s fuel suffices for every tree is not proved
  (if it ran out, the walk would stop early: the spec states the code's output exactly either
  way). `link_node`, `control_node`, `ancestor` and `key_number` are only tested; `control_node`
  agreeing with html's numbering of controls (`forms_of`) is not proved (html counts controls
  in the token stream, `control_node` in the tree, which the tree builder can reorder in
  misnested markup).
- (Wave 38) **The prelude** (`fetch`, `Response`, `XMLHttpRequest`) is script source with no
  spec: its results are tested only. Synchronous XHR is not done. (Wave 41: promises, their order
  and `JSON.parse` are now the engine's, with script's specs and proofs.)
- (Wave 41, done in wave 54) Unhandled rejections are reported (`Uncaught (in promise) …`) and a
  failed fetch rejects by value (`Engine::reject`).
- (Wave 54) **Not done from the brief's item 2**: `history.pushState`/`replaceState`/`state`,
  `popstate`/`hashchange`, `location` setters other than `href`, `document.createEvent` and
  `dispatchEvent`, and the theorem that `new URL(r, b).href` is nav's `resolve b r`. The
  obstacles: a host call cannot call back into the engine (script's `Host::call` returns a
  `Reply`), so `dispatchEvent` cannot run listeners inside the call; methods cannot be added to
  host objects (`history`, `location`, nodes) from script code; dom cannot depend on nav, so
  `URL` is the prelude's own JavaScript (tested against node's `URL` on corpus page 24, not
  proved equal to `resolve`); same-document navigation would need nav to change the address
  without a load. The prelude's JavaScript has no spec: its results are tested only.
- (Wave 54) **Item 4 (input events and geometry) is not done**: keyboard/mouse/focus/input/
  submit/scroll/resize events from gweb, `focus`/`blur`/`click`/`submit`/`reset`,
  `getBoundingClientRect` and the size properties, `innerWidth`/`scrollTo`/`scrollY`,
  `matchMedia`.
- (Wave 41) **No theorem about `net_done` and `drain`** beyond `spent`: that the promise settled
  is the one `fetch` returned for that id is by construction (`waits` filled by the proved
  `fetch_send`, taken by `take_wait`), not stated. A job that throws inside the drain that ends a
  `run_more` makes that `run_more` end `Uncaught`, so it is logged as `script: uncaught: …`
  (attributed to the script) and the jobs after it run at the next `drain`. A listener or timer
  that throws leaves its jobs queued until the next entry (a browser runs them at once); the
  corpus pages do not throw.
- **No browser comparison.** No browser engine is on this machine. The JS reference DOM was
  written for this crate. It agrees with dom by construction on the deviations listed above, so
  it checks the binding and the script engine against node's JavaScript, not against a browser.
