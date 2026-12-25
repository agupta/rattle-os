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
  budgets. `ended` records which elements had an end tag in the page. A ghost field `ok: DomOk`
  holds the invariant, so every `Dom` value satisfies it.
- `parse(page, max_nodes, max_bytes) -> Dom` is the same as
  `build(&html::tokenize(page), max_nodes, max_bytes)`. Whatever does not fit the budgets is left
  out. It never fails.
- `serialize(&Dom) -> Vec<u8>` writes HTML. It leaves out the end tags the page left out wherever
  the tree comes back the same without them.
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
  `inner_html(n)` serializes n's children. `set_inner_html(n, html)` parses `html` as a fragment
  within the budgets that are left and puts the result in place of n's children.
- `value` and `checked` are attributes. `value` is the `value` attribute. `checked` is whether
  the `checked` attribute is present.

### Scripts (`src/host.rt`, `src/page.rt`)

- `DomHost { dom, log, listeners, timers, ev, max_log, max_items }` implements `script::Host`.
  `DomHost::new(dom, max_log, max_items)` makes one.
- `engine_for(limits, host) -> Option<Engine<DomHost>>` makes an engine with the globals
  `document` and `window` bound. The host functions are `NAMES = [console.log, alert,
  setTimeout, clearTimeout]`.
- `dispatch(engine, node, type, errors) -> (prevented, exhausted)` runs the listeners for an
  event at `node`, bubbling up to `window`. `dispatch_window` is the same for an event at
  `window` only.
- `run_timers(engine, max, errors) -> exhausted` runs the queued timers.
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
  element), `createElement`, `createTextNode`.
- `document.body`, `document.title` (get and set), and `window.document`.
- On elements, to read: `tagName`, `nodeName`, `id`, `className`, `textContent`, `parentNode`,
  `children`, `childNodes`, `firstChild`, `value`, `checked`, `classList`. To set: `id`,
  `className`, `textContent`, `value`, `checked`.
- Element methods: `getAttribute`, `setAttribute`, `removeAttribute`, `hasAttribute`,
  `appendChild`, `insertBefore`, `removeChild`, `addEventListener(type, fn)`.
- `classList.add`, `remove`, `contains`, `toggle`.
- `window.addEventListener`.
- The event object: `type`, `target`, `defaultPrevented`, `preventDefault()`,
  `stopPropagation()`.
- `console.log(...)` adds a log line with the arguments joined by spaces. `alert(x)` adds
  `alert: x`. `setTimeout(fn, ms)` queues a timer.

### Demo (`demo/`)

`demo` reads a page on stdin. It prints the page serialized after its scripts ran, then
`--- log`, the log, `--- outcome` and the outcome. Clicks come from `<!--click:ID-->` comments in
the page. An input prefix selects another mode:

- `#full\n`: every tag is written.
- `#parse\n` or `#tree\n`: the tree only, with no scripts (`serialize` or `serialize_full`).
- `#doc\n`: prints `doc::print(html::page(..))`.

## The tree: nesting rules

The builder follows html's own nesting rules, the ones html's builder and style pass use
(`src/names.rt` copies them from html, where they are `pub(crate)`; html was not edited):

- A start tag that ends a block closes the open elements that end with it. `p`, `li`, `dd`, `tr`,
  `td` and `option` close an open element of the same name on top.
- Void elements never have children.
- Raw text (`script`, `style`) comes as the tokenizer gives it: (wave 29) html's tokenizer now
  hands over a script's text as it does a style sheet's (the `Comment` token right after the start
  tag), and the builder keeps it as the element's text child, written back raw by `serialize`, so
  a page with scripts round-trips. `run_page` takes the scripts from html's tokens
  (`scripts_of` = html's `page_scripts`).
- An end tag closes the innermost open element of its name. The formatting elements open inside
  it are opened again, as copies.
- A link (`a`) that a block's end closed is opened again before the next text or inline element.
- At most 128 elements can be open (html's `sy_depth`).

Where these rules differ from the HTML standard (and so from a browser):

- No `html`, `head` or `body` element is implied.
- There is no foster parenting and no table insertion modes: tables nest like any other element.
- A block start tag (for example `div`) does not close an open `p`.
- Formatting elements are opened again with html's simple rule. This is not the standard's
  adoption agency algorithm or its "list of active formatting elements" (no Noah's Ark clause).
- `template` and `noscript` are kept open the way block elements are. html's style pass does not
  do this, because it hides their content.

## The binding: what differs from a browser

- `document.body` is the document itself when the page has no `body` element, because html
  implies none.
- `typeof` of a host object is `"function"`, which is script's typeof for host values.
  `console.log` of an object prints `[object]`.
- A host error, such as `HierarchyRequestError` from `appendChild` when the move would make a
  cycle, reaches the script as an `Error` whose `message` is the name. It is not a DOMException.
- `insertBefore(c, c)` throws (`specs.ins_ok` requires `r ≢ c`).
- `setTimeout` returns 0 and `clearTimeout` does nothing.
- Timers run in order of their delay and then of creation, each at most once. A delay is not
  added to the time at which its timer was set, so a timer that a 100 ms timer queues with
  `10` runs before one queued at the start with `105`.
- `setTimeout` without a delay, or with a non-number delay, uses 0. A negative or NaN delay
  sorts as 0.
- Listeners added during a dispatch do not run in that dispatch. There is no capture phase.
  `stopPropagation` stops the event after the current object's listeners.
- `innerHTML` is not bound for scripts. It exists on `Dom` (`inner_html` and `set_inner_html`,
  only tested). The host's `answer` must be a function on the abstract tree, and html's tokenizer
  and the builder have no functional spec to put in it.
- The byte budget charges every new value. Replacing an attribute adds the size of the new data,
  and nothing is given back.

## Browser wiring (not done; the crate is standalone)

A browser would do the following:

- On load, call `run_page(limits, bytes)` and render `html::page(&serialize(&host.dom), url)` in
  place of `html::page(bytes, url)`.
- On a click on a box, map the box to its node and call `dispatch(engine, node, "click", ..)`,
  then `run_timers`. If `prevented` is false, do the default action (follow the link). Then
  render `html::page(serialize(dom))` again.
- On a form submit, dispatch `submit` at the form the same way. Submit only when `prevented` is
  false.

For this the browser would keep the `Engine<DomHost>` (from `engine_for`) for the page's life,
and keep a map from render boxes back to node numbers. html's boxes do not carry node numbers
today.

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

### Mutation checks

Each check broke the code, confirmed that the proof check fails, and restored the code:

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

## Only tested

These are tested in `src/tests.rt` (`tools/rbuild test //dom:all`) or with `gen/check.sh`:

- **Round trip**: `build(tokenize(serialize(d)))` gives the same tree as `d`. The test is
  `round_trip_corpus`: serialize is a fixpoint on html's 12 model pages (`html/model/pages`), plus
  structural checks. `nesting_rules` and `builds_a_tree` cover the rules above.
- **Same page**: `html::page(serialize(build(tokenize(p)))) == html::page(p)`. The test is
  `page_unchanged_corpus`, comparing `doc::print` text. There are 0 differences on the 12 pages.
- **Scripts against node**: `script_corpus_matches_node` checks 16 script pages in
  `corpus/script/` (text, attributes, classList, create/insert/remove, selectors, events with
  bubbling, preventDefault and stopPropagation, timer order, DOMContentLoaded and load, errors and
  external scripts, the tree rules, forms, children, a counter, a todo list, alert). Each page,
  with its clicks, gives the same tree and log as `gen/refdom.js` under local node. There are 0
  differences. `gen/check.sh DEMO` runs that comparison with the demo and regenerates the
  `.expected` files. `python3 gen/pages.py` then embeds them.
- **Hand cases**: `page_scripts`, `page_events_and_errors` and `page_budgets` (an endless loop
  runs out of steps and stops later scripts; the node budget holds; external scripts are listed),
  plus `queries`, `edits`, `edit_budgets` and `budgets_hold`.
- **innerHTML**: `inner_html` and `set_inner_html`.

## Not established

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
- **`set_inner_html` and `inner_html`** have no specs.
- **No browser comparison.** No browser engine is on this machine. The JS reference DOM was
  written for this crate. It agrees with dom by construction on the deviations listed above, so
  it checks the binding and the script engine against node's JavaScript, not against a browser.
