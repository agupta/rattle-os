# realweb: rattle-os against real web sites (wave 69)

The first time `gweb` (system/browse/gweb on the nucleus, in QEMU) was pointed at public sites.
Done on 2026-12-27 from one machine, with `tests/realweb.py`; no crate was changed. Everything
below is what that run saw: one or two loads per page, sites that change daily, so a second run
will differ in detail.

## How it was run

- `tests/realweb.py URL...` boots `build/nucleus.elf` + `build/gweb.elf` once per URL (QEMU TCG,
  `-m 256M`, `-smp 1`, under `timeout` and the machine-wide QEMU lock), with a disk holding only
  the six DejaVu faces; the trust anchors are gweb's built-in root store (146 roots). It types
  the URL into the address line, waits for `gweb: got|failed`, then until nothing is pending (no
  subresource fetch without its got/failed, the frame line not `loading`) and the log has been
  still for 5 s after `images done` (20 s otherwise), or 300 s. It dumps the screen at the first
  layout (`first.png`), when settled (`ours.png`) and one page down (`ours2.png`), then presses
  `q`.
- **Network.** QEMU's plain user network (`-netdev user`, as `make run`), reached through a relay
  in the rig (the dgram/hub topology of `tests/fetch.py`) that changes no byte. It records the DNS
  names asked and answered, every TCP connection (address, port, host name, TLS SNI or the HTTP
  request line) and holds back a connection to a host until 5 s after the previous one (the
  politeness rule; gweb opens one connection per request, so this spaces requests).
- **Chrome** (`--chrome`): headless Chrome 1024 × 768 with `User-Agent: rattle-os`, through a
  proxy in the rig that ends Chrome's TLS (a throwaway certificate, `--ignore-certificate-errors`,
  HTTP/1.1 only) and sends each request on its own verified connection to the real host, 5 s
  apart per host, GET only (POSTs answered 405 locally, never sent), cookies stripped, Chrome's
  own Google services refused locally. One Chrome load per page. `--chrome-offline` renders the
  saved HTML with every request refused, for two pages whose Chrome load failed.
- **Sources** (`--source`): the page's own response once with curl (`User-Agent: rattle-os`), kept
  in the scratch directory; the reproductions under `tests/realweb/` are short excerpts of them.
- Nothing else was sent: no logins, forms, searches, POSTs or cookies across boots.

## Can the browser reach the outside? Yes, with no configuration

Nothing on the QEMU/rig side and nothing in a crate had to change:

- **DNS**: gweb asks QEMU's resolver at 10.0.2.3 (`fetch` `Params.resolver`), which forwards to the
  host's. Every name resolved.
- **Clock**: the nucleus reads the CMOS RTC, which QEMU sets to the host's UTC time
  (`gweb: time 20261227021533`). Certificates were checked against the real date.
- **Root store**: `system/roots` (Debian's bundle, 146 roots, generated 2026-12-23) is compiled
  in; the log says `gweb: 146 trust anchors (146 built in)`. No anchor on the disk was needed.
- **TLS**: every https site completed TLS 1.3 (ChaCha20-Poly1305, X25519) and every chain was
  accepted, including example.com, en.wikipedia.org and www.kernel.org, which
  `system/browse/README.md` ("Real https sites, 2026-12-24", from `web.elf` before P-384 and
  SHA-384 were wired in) lists as "Certificate not accepted" (www.wikipedia.org there): that
  table is out of date. No certificate failure in 15 https pages that answered.
- SNI is sent (the relay read it in every ClientHello).

## The sites

18 pages on 17 hosts. "TLS+HTTP" is `gweb: took` (the main document, from Enter to the
response, TCG). Scripts: the errors as logged (`gweb: console: error: ...`). Layout times are under
"Time and memory", request counts under "Requests made".

| Page | Reached | TLS | HTTP | TLS+HTTP | Scripts | Subresources (got/asked) | Rendered vs Chrome |
|---|---|---|---|---|---|---|---|
| http://example.com/ | yes | — | 200 | 0.27 s | s.js: `HierarchyRequestError` | script 1/1 | text right, no icon, white instead of #eee, Arabic not RTL, Chinese as boxes |
| https://example.com/ | yes | ok | 200 | 1.9 s | same | script 1/1 | same as http |
| https://example.org/ | yes | ok | 200 | 1.9 s | same | script 1/1 | same |
| http://info.cern.ch/ | yes | — | 200 | 0.43 s | none | — | **good** (square bullets, sans instead of serif) |
| https://httpbin.org/html | yes | ok | 200 | 2.2 s | none | — | **good** (sans instead of serif) |
| https://motherfuckingwebsite.com/ | yes | ok | 200 | 2.2 s | analytics: `ReferenceError` | — | **good** (sans instead of serif) |
| https://lite.cnn.com/ | yes | ok | 200 | 3.1 s | consent script: `TypeError: not a function` | favicon.ico failed | **good** (vs Chrome offline); underline gaps |
| https://www.kernel.org/ | yes | ok | 200 | 1.7 s | none | sheets 2/2 (one @import), images 8/9 | **fair**: right colours, fonts, table; narrower column, no grey canvas, no penguin (CSS background) |
| https://www.sqlite.org/ | yes | ok | 200 | 2.4 s | none | sheet 1/1, images 4/5 (+1 SVG drawn) | **fair**: logo and sponsor logos right; menu bar not a flex row, floats misplaced |
| https://news.ycombinator.com/ | yes | ok | 200 | 2.6–2.8 s | hn.js ran; later `listener/event: out of heap` | sheet 1/1, image 1/1 + y18.svg drawn | **poor**: no orange bar, table not 85 %, every row centred |
| https://www.w3.org/ | yes | ok | 200 | 1.5 s | `ReferenceError` (inline) | sheets 3/3 (one is media=print), images 10 (4 raster got, SVGs drawn) | **poor**: no grid, print sheet applied, member logos as alt text |
| https://www.iana.org/ | yes | ok | 200 | 1.4 s | jQuery 4: syntax error | scripts 3/3, sheet 1/1 | **poor**: cards stacked full width, no logo (CSS background) |
| https://www.debian.org/ | yes | ok | 200 | 2.1 s | none | sheets 6/6, images 8 raster got (+9 SVG fetches) | **poor**: every photo grey, two columns stacked, no banner |
| https://www.python.org/ | yes | ok | 200 | 1.0 s | 8 external scripts, 7 with errors: syntax error (Modernizr), `ReferenceError` (jQuery 1.8 globals), `TypeError`s; then `out of heap` | sheets 4/4, image 1/2 | **poor**: the site's own "scripts did not run" notice, nav as stacked boxes |
| https://en.wikipedia.org/wiki/HTML | yes | ok | 200 | 5.7–5.8 s | inline: `ReferenceError` ×2; startup module: `out of heap` or a listener `TypeError` | sheets 2/2; then **out of memory** | **failed**: never on screen; the process was killed by the nucleus (OOM) at its first image, in both full loads; see below |
| https://developer.mozilla.org/ | yes | ok | 302 `Location: /en-US/` | — | — | — | **failed**: "Not an address the browser can fetch" (relative redirect) |
| https://text.npr.org/ | yes | ok | **403** (Akamai "Access Denied") | 1.7 s | — | — | **refused**: Chrome with the same User-Agent got 200; site stopped here |
| https://www.gnu.org/ | no (DNS yes, TCP never opened) | — | — | 60 s | — | — | **failed**: "No answer in time", twice, 20 min apart; Chrome's request also got no answer |

Side-by-side PNGs (ours | Chrome) for each page: `/tmp/claude-1000/s/640752285673/scratchpad/realweb/pair-SLUG.png`
(kept out of the repository; the scratch directory is not durable). For lite.cnn.com and
info.cern.ch the right half is Chrome on the saved HTML (`--chrome-offline`), because their one
Chrome load produced no screenshot (CNN: Chrome still waiting after 300 s; CERN: Chrome exited at
once through the proxy's plain-HTTP path, not investigated); www.gnu.org has none.

- Best: `pair-info_cern_ch.png`, `pair-motherfuckingwebsite_com_s.png`, `pair-www_kernel_org_s.png`
  (a styled page: colours, fonts, the release table and the download badge right; the column
  narrower and no grey canvas or penguin).
- Most instructive failures: `pair-news_ycombinator_com_s.png` (presentational table attributes),
  `pair-www_debian_org_s.png` (every photo fetched, all drawn grey; no grid; no CSS banner),
  `pair-www_iana_org_s.png` (grid cards stacked, logo missing, jQuery 4 unparsed). Wikipedia (out
  of memory) and MDN (relative redirect) have no page to compare.

## Defects, ranked by how many of these pages they break

Each has the crate it belongs to and a local reproduction under `tests/realweb/` (run lines are
in each file). "Pages" counts the pages above where it was seen or is the cause of a visible
difference.

1. **No flexbox or grid layout** — boxes (`system/boxes/README.md`: "no ... flex or grid"; wave 65
   "flex" is under way, not merged). `display:flex/grid` containers are laid out as blocks: menu
   items run together, rows of cards stack full width. The pages whose differences look like this
   (rows stacked, menus run together): iana, w3, debian, python, sqlite's menu bar; their sheets
   were not read to confirm which property each uses. Reproduction: `flex-grid-cards.html`.
2. **Script globals are strict-mode only** — script (a documented departure, "strict-mode scoping
   only"). Assigning an undeclared name throws, and a property set on `window` is not a global
   name, so MediaWiki's page setup, `RLCONF={...}; RLSTATE={...}; (RLQ=window.RLQ||[]).push(...)`,
   throws (that this is what Wikipedia's two inline scripts do is from MediaWiki's known page
   template; the page source was not saved in this run). The same nameless error comes from
   jQuery 1.8 and the scripts after it on python.org, an inline script on
   w3.org and motherfuckingwebsite.com's analytics snippet (their sources were not read; the
   message is the same). The message loses the name: `ReferenceError:  is not defined` (two
   spaces). Pages: Wikipedia, python, w3, mfw; 4. Reproduction: `implicit-global.html`.
3. **No CSS background images** — render/nav (css computes `bg_layers` since wave 61; nothing in
   render or nav reads them). Logos and icons drawn by CSS are missing: iana's logo (checked: the
   h1 has no `img`, its text is hidden), and by their look kernel.org's penguin and debian's
   banner. Reproduction: `background-image.html` (with `blue16.png`).
4. **Memory and script heap on big pages** — nav/gweb (memory), script (heap budget, no garbage
   collector). Wikipedia (22,550 layout items, 3,733 links) was laid out three times (6.6 s,
   6.0 s, 9.9 s guest) and then `[nucleus] out of memory: process 1 (build/gweb.elf) killed` in
   256 MiB. HN, python and Wikipedia ran out of script heap (`listener: out of heap`, `event: out
   of heap`, `script: out of heap`) during the image phase. Pages: 3. Reproduction: none small
   (the page is the reproduction; see "Wikipedia" below).
5. **`for (x in a, b)` does not parse** — script's parser takes an AssignmentExpression where
   ECMAScript has Expression. jQuery 4.0 (iana) and Modernizr 2.6 (python) both use it, so each
   whole file is a syntax error. Pages: 2 (and every site on jQuery 4). Reproduction:
   `for-in-comma.js`.
6. **Relative `Location` refused** — fetch (documented: "Relative references fail with
   `BadUrl`"). RFC 9110 §10.2.2 allows a relative reference; MDN answers `/` with
   `302 Location: /en-US/`, so the site cannot be opened at all. Pages: 1 here, but common.
   Reproduction: `relative-location.http` (the response as captured, served to any fetch).
7. **HTML presentational attributes on tables ignored** — css/render (the presentational hints
   of HTML §15) and boxes (tables): `bgcolor`, `width="85%"`, `<center>` around a table, quirks
   mode's text-align reset for tables. Hacker News loses its orange bar and every row is centred.
   Pages: HN (and most old-style pages). Reproduction: `hn-table-attrs.html`.
   **Fixed in wave 72 (hn)**: render's presentational hints (`system/render/README.md`) and boxes'
   fixed-width columns; the reproduction now matches Chrome up to fonts.
8. **`media` attribute of `<link>`/`<style>` ignored** — render (`page_sheets`, `sheet_links`) and
   nav (it fetches the sheet). w3.org's `media="print"` sheet restyles the screen. Pages: 1.
   Reproduction: `media-print.html`.
9. **`ParentNode.prepend`/`insertBefore` of a node before itself throws** — dom. DOM's
   pre-insert says that when the reference child is the node itself the next sibling is used;
   rattle-os throws `HierarchyRequestError`. example.com's own script does `B.prepend(p)` with `p`
   already first, so it stops before adding its icon and `<style>`. Pages: example.com,
   example.org (3 page loads). Reproduction: `prepend-first-child.html`.
10. **Array methods on `String.prototype.match` results** — script. `typeof m.pop` is
    `"function"` but `m.pop()` and `m.push()` throw `TypeError: not a function` on the array
    `match` returns. lite.cnn.com's cookie reader dies on it. Pages: 1. Reproduction:
    `match-result-pop.js`.
11. **Link underline broken at spaces** — render/boxes. A link's or span's `text-decoration` is
    drawn under each word, not under the spaces between them, so a multi-word link looks like
    several. Every page with links (cosmetic). Reproduction: `link-underline-gaps.html`.
    **Fixed in wave 72 (hn)**: boxes' painter draws the lines across the gaps of a run
    (`system/boxes/README.md`).
12. **No bidi and no font fallback** — boxes/render/font. `dir=rtl` Arabic is laid out left to
    right and left-aligned; Chinese is a row of empty boxes (no face covers CJK). example.com/org.
    Reproduction: `rtl-cjk.html`.
13. **`light-dark()`** — css: the colour function is not understood, the declaration is dropped
    (example.com/org's grey canvas is white). Reproduction: `light-dark.html`.
14. **Pictures dropped all at once over 8 Mpx** — nav (`Session::keep_picture`: when the kept
    total would pass `MAX_KEPT_PIXELS`, `rpics` is emptied). debian.org fetched every photo but
    drew them grey. Likely cause from the code and the log, not confirmed in QEMU. Reproduction:
    `many-pictures.py` (writes a page of nine 1024 × 1024 pictures).
15. **No `Accept` header** (likely) — fetch. text.npr.org's Akamai front answered our browser 403
    and Chrome, with the same `User-Agent: rattle-os` but its usual `Accept`,
    `Accept-Language` and `Sec-*` headers, 200. Which header Akamai wants was not tested (the
    site was not asked again). fetch sends only `Host`, `User-Agent`, `Accept-Encoding`.
16. Smaller: favicon `.ico` files never decode (iana, CNN, debian, python; nav has no ICO
    decoder); an SVG picture is logged `image failed` though gweb draws it (nav's `take_image`
    decodes with the cell browser's `decode_image`, which has no SVG, after `keep_picture` kept
    it); the same image is fetched twice when two `img` elements name it (debian's `list.svg`); a
    DNS query and a new TCP+TLS connection for every request (24 for debian.org; wave 68 is on
    connection reuse); the default font is sans-serif where Chrome's is serif; list bullets are
    squares, Chrome's discs.

## Wikipedia

Three loads (the page's limit). The first was dumped too early by the first version of the rig
(still "loading", about:home on screen). The second and third went the same way:

```
gweb: took 5829 ms secure
gweb: console: error: script: uncaught: ReferenceError: is not defined      (the two inline scripts)
gweb: script fetch https://en.wikipedia.org/w/load.php?lang=en&modules=startup&only=scripts&raw=1&skin=vector-2022
gweb: laid out https://en.wikipedia.org/wiki/HTML height 30940 items 22550 links 3733 pics 30 in 6628 ms
gweb: script got .../load.php?...modules=startup...
gweb: console: error: script: out of heap                                   (second load)
gweb: sheet fetch .../load.php?...only=styles...  then  laid out ... in 5966 ms
gweb: sheet fetch .../load.php?modules=site.styles...  then  laid out ... height 29632 items 18331 ... in 9872 ms
gweb: image fetch https://en.wikipedia.org/static/images/icons/enwiki-25.svg
[nucleus] out of memory: process 1 (build/gweb.elf) killed
```

In the third load the startup module's fetch failed instead (`script failed: ... (the fetch
failed)`; the guest was busy with the first layout while that connection was open; the cause was
not determined), and two listeners threw `TypeError: cannot read or set properties of undefined
or null`; the rest was the same. Each layout of the 22,550-item page took 6–10 s of guest time,
and the whole sequence about 230 s of wall time under TCG; the process was killed at the first
image in both loads. The frame lines
say the page was shown after each layout (`gweb: shown ... target https://en.wikipedia.org/wiki/HTML
... layouts 1`), but a screen dump 2 s after the first layout still showed about:home with
"loading", so no picture of Wikipedia exists from this run (the rig now waits for the frame
line). What to look at first: memory kept per layout (three complete layouts of a 30,000 px page,
the cell browser's document beside the pixel one, the kept sources of the last 8 pages), and
whether one layout's structures are freed before the next.

## Time and memory

- TLS+HTTP for the main document: 0.3–0.4 s over plain HTTP, 1.0–3.1 s over TLS for ordinary
  pages, 5.7 s for Wikipedia's article (TCG; RSA and ECDSA checks on the event loop).
- Whole page with subresources, 5 s apart per host: 18–40 s for single-file pages, 70 s (kernel,
  12 requests), 118–130 s (python, debian: 15–24 requests).
- Layout (guest): 28–150 ms for most pages, 750 ms HN, 860 ms python, 6–10 s Wikipedia.
- Memory: the nucleus reports only the free memory at boot (247 of 255 MiB); there is no
  counter of use. Only Wikipedia ran out (killed). No other process died; every other boot ended
  with `gweb: bye` and status 0.

## Requests made

Counted by the rig's relay (our browser: one connection = one request), curl (`--source`) and
the Chrome proxy (requests forwarded). Every host had at least 5 s between our browser's
requests and between Chrome's, except Chrome's first load (www.sqlite.org), made before the
spacing proxy existed: about six requests to www.sqlite.org within a second, plus one request
Chrome made on its own to clients2.google.com (its clock check).

| Host | Our browser + curl | Chrome |
|---|---|---|
| developer.mozilla.org | 2 | 62 (its scripts' requests, 5 s apart, over 5 min until Chrome's timeout) |
| www.debian.org | 25 | 25 |
| www.w3.org | 18 | 25 |
| en.wikipedia.org | 12 | 27 |
| www.python.org | 11 | 25 |
| www.kernel.org | 12 | 14 |
| thumb.wikimedia.org | 0 | 20 |
| www.iana.org | 8 | 7 |
| news.ycombinator.com | 8 | 7 |
| www.sqlite.org | 8 | about 6 (the unspaced first load) |
| example.com | 6 | 2 |
| lite.cnn.com | 3 | 6 |
| ajax.googleapis.com | 3 | 0 |
| upload.wikimedia.org | 0 | 3 |
| donate.python.org | 1 | 3 |
| example.org, info.cern.ch, www.gnu.org | 2 each | 2, 1, 1 |
| httpbin.org, motherfuckingwebsite.com | 1 each | 2 each |
| text.npr.org, analytics.python.org | 1 each | 1 each |
| auth.wikimedia.org, console.python.org, 2p66nmmycsj3.statuspage.io | 0 | 1 each |
| clients2.google.com | 0 | 1 (Chrome's own clock check, first load only) |

One more boot (motherfuckingwebsite.com's first) was stopped by me as it started, when the rig's
settling rule was changed; its relay record was lost, so it may have made one request that is
not in the table. The page-load counts (at most 3 per page) are in the ledger: Wikipedia and HN
3 each, every other page 1 or 2; Chrome 1 per page.

## Did any site object?

- **text.npr.org**: 403 "Access Denied" (Akamai) to our browser's first and only load. Not asked
  again; Chrome's one load (the same User-Agent, its own other headers) got the page.
- **www.gnu.org**: no answer. DNS answered (209.51.188.116); the guest's SYN to port 443 went
  out and the connection never opened (no TLS byte left the guest) before fetch's 60 s timeout;
  Chrome's request through the proxy also got no answer in 40 s. A second load 20 minutes later
  went the same way. Not asked a third time. This may be GNU's servers refusing this network
  (they have been throttling automated clients), but it is not an explicit refusal.
- No 429, no captcha, no challenge page anywhere else.

## Reproductions (tests/realweb/)

| File | Crate | Run |
|---|---|---|
| `flex-grid-cards.html` | boxes | `build/render_demo FILE OUT.ppm 1024 --fonts system/font/data` |
| `implicit-global.html` | script | `build/domdemo < FILE` |
| `background-image.html`, `blue16.png` | render, nav | `render_demo` as above |
| `for-in-comma.js` | script | `build/scriptdemo < FILE` (`tools/rbuild fetch //script/demo:demo build/scriptdemo`) |
| `relative-location.http` | fetch | serve it as the answer to any GET (e.g. tests/fetch.py's server) and fetch `/` |
| `hn-table-attrs.html` | css, render, boxes | `render_demo` |
| `media-print.html` | render, nav | `render_demo` |
| `prepend-first-child.html` | dom | `build/domdemo < FILE` |
| `match-result-pop.js` | script | `build/scriptdemo < FILE` |
| `link-underline-gaps.html` | render, boxes | `render_demo` |
| `rtl-cjk.html` | boxes, render, font | `render_demo` |
| `light-dark.html` | css | `render_demo` |
| `many-pictures.py` | nav | writes a page to serve; load it in gweb |

Each was run on Linux as stated (render_demo, domdemo, scriptdemo built from this tree) and
shows the defect, except `relative-location.http` (taken from the MDN response, the failure
seen in QEMU) and `many-pictures.py` (not run in QEMU).
