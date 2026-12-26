# html: HTML to documents

A reader's view of web pages. `html` turns the bytes of a page into a `doc::Document`: headings,
paragraphs, list items, preformatted text, link lines, inline styles and links, and block elements
(quotes, numbered and nested lists, definition lists, tables as rows, rules, images as doc's image
blocks), and, beside the document, the page's forms (wave 17). It is not a browser engine. Since wave 23
it reads the page's style sheets (with `css`) for what the document can show; it has no scripts; it loads no image
itself (the browser does, from doc's image blocks). A pure crate with no `unsafe` and no axioms, `#![total]`.

## API

```rust
pub fn tokenize(bytes: &[u8]) -> Vec<Token>      // ensures result ≡ specs.tokenize bytes
pub fn decode(text: &[u8]) -> Vec<u8>            // character references; ≡ specs.decode
pub fn ascii(text: &[u8]) -> Vec<u8>             // UTF-8 to ASCII; ≡ specs.ascii
pub fn to_document(toks: &[Token], base: &[u8]) -> Document   // value, normal, links, text, targets, order, images, fields
pub fn page(html: &[u8], base: &[u8]) -> Document             // to_document(&tokenize(html), base)
pub fn title(toks: &[Token]) -> Vec<u8>                       // ≡ specs.title_of toks
pub fn page_title(html: &[u8]) -> Vec<u8>                     // title(&tokenize(html))
pub fn resolve_url(base: &[u8], r: &[u8]) -> Vec<u8>          // RFC 3986 §5.2; ≡ specs.resolve_url
pub fn link_target(base: &[u8], href: &[u8]) -> Vec<u8>       // ≡ specs.link_target
pub fn forms(toks: &[Token], base: &[u8]) -> Vec<Form>       // value, from (wave 17)
pub fn parts / recompose / remove_dots / transform           // the steps of RFC 3986 §5.2
// wave 55: encodings (specs/Encoding.antt); each ≡ its spec
pub fn decode_page(html: &[u8], ct: &[u8]) -> Vec<u8>         // sniff, then decode to UTF-8
pub fn sniff(html: &[u8], ct: &[u8]) -> (usize, usize)        // (encoding, BOM length)
pub fn tokenize_ct(html: &[u8], ct: &[u8]) -> Vec<Token>      // tokenize(decode_page(html, ct))
pub fn tokenize_sc(bytes: &[u8]) -> (Vec<Token>, Vec<bool>)  // (wave 62) tokens, and which start tags were self-closing (`/>`)
pub fn page_ct(html, ct, base, ext, imps, columns) -> Document // page_i of the decoded bytes
pub fn from_utf8 / from_1252 / from_utf16 / decode_as / utf8_ok / label_of / charset_in / ct_enc / prescan
// wave 55: head metadata (specs/Head.antt); each ≡ its spec; nothing resolved or fetched
pub fn base_href(toks: &[Token]) -> Option<Vec<u8>>
pub fn refresh(toks: &[Token]) -> Option<(usize, Vec<u8>)>    // parse_refresh(content)
pub fn icons(toks: &[Token]) -> Vec<Vec<u8>>
pub fn viewport(toks: &[Token]) -> Option<Vec<(Vec<u8>, Vec<u8>)>>  // parse_viewport(content)
pub fn pick_source(srcset, sizes, src: &[u8], vw: usize, dpr: usize) -> Option<Vec<u8>>  // slot(sizes, vw)

pub enum Token { Start(Vec<u8>, Vec<Attr>), End(Vec<u8>), Text(Vec<u8>), Comment(Vec<u8>), Doctype(Vec<u8>) }
pub struct Attr { pub name: Vec<u8>, pub value: Vec<u8> }
pub enum FieldKind { TextField, HiddenField, SubmitField, ShownField }
pub struct Field { pub kind: FieldKind, pub name: Vec<u8>, pub value: Vec<u8> }
pub struct Form { pub action: Vec<u8>, pub post: bool, pub fields: Vec<Field> }
```

To show a page: `doc::print(&html::page(bytes, url))`, or lay it out with `doc`'s view.

### The tokenizer (`specs/Token.antt`, wave 55)

The HTML standard's tokenizer (section 13.2.5) as a byte machine: 53 modes, one per state of the
standard (listed in the spec's header), each a spec function of the state and a byte
(`data_step`, `tag_open`, ..., `double_escape_end`), grouped by `tag_step`, `comment_step`,
`raw_step`, `script_step`; `step` adds the input stream preprocessing (CR LF and a lone CR are
LF); `finish` is the standard's end of file in every state; `tokenize bytes = finish (foldl step
lstart bytes)`. Every method of `src/lex.rt` equals the spec function of its name, and
`tokenize`'s clause is still `result ≡ specs.tokenize bytes` (`specs/Lex.antt` now re-exports
the names other modules import). Total on any bytes: no input is an error.

- Tag and attribute names are ASCII-lowercased; a NUL becomes U+FFFD everywhere but in data-state
  text. Attribute values: double-quoted, single-quoted, unquoted or missing; `/` in a tag only
  matters before `>`; a later attribute of a name the tag already has is dropped (the standard's
  duplicate-attribute rule); `<a =b>` has an attribute named `=b`. Attributes of an end tag are
  read and dropped.
- `<` not followed by a letter, `!`, `/` or `?` is text; `</>` is dropped; `</` and a non-letter,
  and `<?`, start a bogus comment (its data from the byte after `<`/`</`). After `<!`: `--`
  starts a comment, `DOCTYPE` (any case) a DOCTYPE, anything else (`<!x>`, `<![CDATA[`) a bogus
  comment. Comments end at `-->` or `--!>`; `<!-->` and `<!--->` are empty comments.
- DOCTYPE: one state for the standard's eleven: it ends at its first `>`, and its token holds the
  content after `<!` as written (`DOCTYPE html`), as before.
- RCDATA (`title`, `textarea`), RAWTEXT (`style`, `xmp`, `iframe`, `noembed`, `noframes`), script
  data with its escaped and double-escaped states (`<!--`, `<script>` inside, `-->`), PLAINTEXT:
  entered after the start tag by its name (the standard leaves this to the tree builder; there is
  none, so svg/math `title`/`style` are read so too, and `noscript` is markup, as with scripting
  off). The content up to the appropriate end tag (`</` the element's name in any case, then
  white space, `/` or `>`) is one token right after the start tag (`raw_tok`): RCDATA text with
  references replaced; `xmp`, `plaintext` text as written; `style`, `script`, `iframe`,
  `noembed`, `noframes` a `Comment` (a sheet or script is told from a comment by its place, as
  since waves 23 and 29; fallback content is not shown).
- End of input: `<` or `</` is text; a tag not finished is dropped; a comment, bogus comment or
  DOCTYPE is emitted as it is; RCDATA, RAWTEXT, PLAINTEXT content is emitted (a partial end tag
  included); a script not finished is dropped (the tree builder marks such a script "already
  started", so it never runs).
- Character references: in data-state text and RCDATA (`decode`) and in attribute values
  (`decode_refs true`): see below.

Proved: every function of `src/lex.rt` equals its spec function (the default tactic; loop
invariants for `has_name` and `tokenize`'s fold). Tested: `src/toktests.rt`, 373 cases in
html5lib's style (see "Conformance corpus" below), `attribute_refs`, and the page corpus.

**Restated (wave 55):** `specs.tokenize` (a new machine; the old one, `specs/Lex.antt` of waves 1
to 54, is gone). Differences of meaning from the old tokenizer: `title`/`textarea` content is text
(was markup); `xmp`/`plaintext` content is text and `iframe`/`noembed`/`noframes` content a
comment (were markup); `<!x>` is a comment (was a DOCTYPE token); `<?x>`'s comment keeps the `?`;
a tag the input ends in is dropped (was text); CR LF is LF; NUL is U+FFFD outside text; duplicate
attributes are dropped (were kept: `find_attr` read the first, so nothing that reads attributes
changes); a script's `<!-- <script> -->` states; style content at the end of input is a comment
(was dropped). The page corpus changed in one place: `model/pages/inline.html` has markup in its
`title`, which is now shown as written (`# Inline <b>styles</b> and links`): that page relied on
the old tokenizer reading markup in `title`.

### Conformance corpus (`src/toktests.rt`, `model/reftok.py`, `model/gen_toktests.py`, wave 55)

373 tokenizer cases in the style of html5lib's tokenizer tests (an input and the token list it
gives), written here: html5lib is not on this machine and no case is copied from it.

- 100 hand-worked cases (`HAND`): an input and the tokens worked out by hand from the
  standard's tokenizer states, covering data, tag open, end tag open, tag name, the attribute
  states (unquoted, quoted, missing values, `=` first, duplicates, `/`), bogus comments, the
  comment states (`<!-->`, `<!--->`, `--!>`, `--!`, EOF after `-` and `--`), DOCTYPE, RCDATA,
  RAWTEXT, script data with escapes, PLAINTEXT, NUL, CR and CRLF, references, and EOF in each.
- 153 more inputs (`MORE`) whose tokens are those of `model/reftok.py`, and 120 random inputs
  from HTML-like pieces (fixed seed).
- `model/reftok.py` is a separate reference tokenizer, written from the standard's
  tokenization section in another style (lookahead by position instead of a byte machine; its
  character references read Python's `html.entities.html5` directly). The generator stops if a
  hand-worked case disagrees with it. The Rattle test checks html's tokenizer against every
  case (`tools/rbuild test //html:all`).
- Informative only (not a gate): `python3 model/gen_toktests.py --compare` compares the
  reference tokenizer with Python's `html.parser`. They differ on 139 of the 373 cases, all
  where `html.parser` is not the standard's tokenizer: it keeps CR and NUL; keeps duplicate
  attributes; reads markup inside `title`, `textarea`, `xmp`, `iframe`, `noembed`,
  `noframes` and `plaintext`; gives `script`/`style` content as text (html gives a `Comment`
  token by design); has no script escape states (`<!--<script>` inside a script); ends
  comments only at `-->` (not `--!>`, `<!-->`); reads `</ x>` as an end tag and `<a\0b>` as
  text; and treats unfinished markup at the end of the input in its own way.

### Encodings (`specs/Encoding.antt`, `src/encoding.rt`, wave 55)

A page's bytes are decoded to UTF-8 before tokenizing by the new entry points `decode_page`,
`tokenize_ct` and `page_ct`, which take the HTTP Content-Type value the page came with (empty
for none). The old entry points (`tokenize`, `page`, `page_c`, `page_i`, ...) are unchanged:
they read the bytes as they come, as UTF-8 (nav still calls them; switching nav to `page_ct` is
nav's change).

- Sniffing (`sniff`), after the HTML standard's encoding sniffing algorithm: a byte order mark
  wins (EF BB BF UTF-8, FE FF UTF-16BE, FF FE UTF-16LE; it is skipped); then the Content-Type's
  `charset`; then the prescan; then UTF-8.
- The prescan is bounded: the first 1024 bytes, read by html's own tokenizer (not the
  standard's separate prescan algorithm): the first `meta` with a `charset` naming a known
  encoding, or with `http-equiv` "content-type" and a `content` whose charset names one; UTF-16
  found so means UTF-8. Where this differs from the standard's prescan: a `meta` inside
  `script`/`style`/`title`/`textarea` content is not seen; attribute values have their
  references replaced; when a `meta` has both, `charset` is used whatever the attribute order.
- Charset in a Content-Type value or a meta `content` (`charset_in`): the standard's "extract a
  character encoding from a meta element", used for both (so `text/html;xcharset=a` counts).
- Labels (`label_of`): white space trimmed, ASCII case-insensitive; the Encoding standard's
  labels of UTF-8, windows-1252 (incl. ISO-8859-1, US-ASCII), UTF-16LE (incl. "utf-16") and
  UTF-16BE. **Fallback:** the labels of the standard's other encodings that are listed in
  `is_other_label` (ISO-8859-2 to -16, KOI8, the other windows code pages, macintosh,
  x-mac-cyrillic, GBK, gb18030, gb2312, Big5, EUC-JP, ISO-2022-JP, Shift_JIS, EUC-KR,
  x-user-defined, and a few aliases) mean windows-1252: those encodings are not decoded. Other
  labels (the replacement encoding's among them) are ignored, as the standard ignores unknown
  labels.
- Decoders: UTF-8 (`from_utf8`: the Encoding standard's decoder: lower and upper boundaries,
  one U+FFFD per error, the byte that cut a character short read again), windows-1252
  (`from_1252`, the standard's table, 0x80 to 0x9F through the same table as numeric
  references), UTF-16LE/BE (`from_utf16`: the shared UTF-16 decoder: unpaired surrogates and an
  odd last byte are U+FFFD).

Proved: every function equals its spec function, total (no `requires`, no `#[partial]`), so
every input decodes. **The identity theorem** (`proofs/Encoding.antt`): `utf8-identity :
utf8_ok l ≡ true → from_utf8 l ≡ l`: bytes that the decoder reads without an error come out as
they are; `page-identity`: so does `decode_page l ct` when the transport and the prescan name
UTF-8 or nothing and the bytes do not start with EF (a UTF-8 byte order mark, which is
skipped); `utf8-not-fe-ff`: such bytes never start with a UTF-16 byte order mark. That
`utf8_ok` is UTF-8's own well-formedness is tested, not proved (it is the decoder's "no error"):
`src/enctests.rt` compares `utf8_ok` with Python's strict UTF-8 decoder and `from_utf8` with
its `"replace"` decoding on 240 inputs, every byte of windows-1252 with Python's cp1252 (but the
five bytes cp1252 leaves undefined), 228 UTF-16 inputs both ways with Python's, and 60
hand-worked cases of labels, the charset extractor, sniffing and whole pages
(`model/gen_enctests.py`).

### Head metadata (`specs/Head.antt`, `src/head.rt`, wave 55)

Helpers over the tokens for the browser: html itself shows none of this, and nothing here is
resolved or fetched (the caller resolves each URL against the page's address, or against
`base_href`).

- `base_href`: the `href` of the first `base` element that has one.
- `refresh` / `parse_refresh`: the first `meta http-equiv=refresh` (any case) whose content
  parses, as (seconds, URL; empty for the page itself). After the standard's shared
  declarative refresh steps: white space; digits (or a '.') then digits and dots, which are
  skipped (`1.5` is 1 second); then the end, or white space or one ';' or ',' and the URL,
  which may be written `url=` (any case, white space around '='); a URL that starts with a
  quote ends at the next one. Departure: where the standard's steps read part of "url" and then
  fail to find '=' (`2;urlx`), html keeps the whole rest as the URL.
- `icons`: the `href` of every `link` whose `rel` has the word "icon" (so `shortcut icon`
  counts), in order. `sizes` and `type` are not read.
- `viewport` / `parse_viewport`: the first `meta name=viewport` content as key=value pairs,
  split at ',' and ';' (keys in lower case, white space at the ends dropped). Values are not
  interpreted (no `device-width` arithmetic).
- `pick_source(srcset, sizes, src, vw, dpr)`: the URL an `img` shows for a viewport `vw` CSS
  pixels wide and `dpr` hundredths of device pixels per CSS pixel. `srcset` is read after the
  standard's "parse a srcset attribute", simplified: candidates are separated by commas, a URL
  ends at white space (trailing commas end it with no descriptor), at most one descriptor `Nx`
  or `Nw` (a candidate with another one, or two, is dropped). `sizes` (`slot`): the first entry
  whose condition holds and whose length is valid; conditions are only `(max-width: L)` and
  `(min-width: L)`; lengths are px, em (16px) and vw; none: 100vw. The choice (the standard
  leaves it to the user agent): density in hundredths (a width candidate's is its width over
  the slot width), the least density at least `dpr`, or failing that the greatest; the first of
  equals; `src` is a 1x candidate after the srcset's.
- **Missing:** `<picture>` and `<source>` (`media`, `type`, `srcset` on `source`) are not read:
  a `picture` shows its `img` as any `img`. The document builder does not call `pick_source`
  (doc's image blocks still take `src`).

Proved: each function equals its spec function, total. Tested: `src/headtests.rt` (49
hand-worked cases).

### Character references (`specs/Entity.antt`, wave 55)

`decode` is the HTML standard's character reference states as one function, `decode_refs a`
(`a`: inside an attribute value), proved equal to the code (`entity::decode_refs`, total; the
`decode` clause `result ≡ specs.decode text`, with `specs.decode = decode_refs false`).

- Every `&` starts a reference (`ref_at a r`, `r` the bytes after it): what it becomes and how
  many bytes it takes; the bytes after are read on. One that stands for nothing is the `&` alone,
  so the bytes stay as written (the standard's "flush code points consumed" and "ambiguous
  ampersand").
- Numeric: `#` and decimal digits, or `#x`/`#X` and hex digits, as many as there are, then a `;`
  if there is one (taken; missing, the reference still counts). The value saturates at 0x110000;
  `fix`: 0, surrogates and values past U+10FFFF become U+FFFD, 0x80–0x9F go through the
  standard's table (`c1`: `&#128;` is `€`; 0x81, 0x8D, 0x8F, 0x90, 0x9D have no row and stay),
  everything else (noncharacters, other controls) stands for itself. `&#` or `&#x` without a
  digit stands for nothing.
- Named: the longest name of the standard's table that the input starts with (`longest`, a fold
  over the entries). The table is the whole of the standard's list: 2,231 names, the 106 legacy
  ones without `;` included (`&amp`, `&eacute`, `&not`, so `&notit;` is `¬it;`). In an attribute
  value a name without `;` followed by `=` or a letter or digit stands for nothing (`?a=1&copy=2`
  stays as written; in text it is `©=2`).
- The table: `data/entities.txt` (one line per name, sorted: the name, then one or two code points
  in hex) was written by `data/gen_entities.py list` from Python's `html.entities.html5` (the
  standard's table as the Python standard library carries it; nothing was downloaded), sha256
  `814f4a6e3879cf9b6111d38e34c12eb28a969260b71ec726a51557b2539dc745`. `gen_entities.py rt` writes
  `src/enttab.rt` from it (names packed 16 bytes to a `u128`, two per entry; lengths; code
  points) and `gen_entities.py check` checks both the checksum and that the committed files are
  what the script writes. No entry was left out. The specs read the code's constants
  (`enttab-NAMES`, `-LENS`, `-CP1`, `-CP2`), so the spec's table is the generated one by
  definition; that it is the standard's rests on the generator and on the tests below.

Proved (`proofs/Entity.antt`): every function of `src/entity.rt` equals its spec: the table
reads, `ent_starts` (`starts (ent_name i) r`; lemma `starts-step`), `longest` (clauses `value`,
`small`: the entry is below 2231, `hit`: the input starts with its name; lemmas `lm-take`,
`lm-short`, `lm-miss`, `ent_upto-succ`), `num_part`, `named` (clause `fits`: a reference takes no
more bytes than there are; `starts-length`, `length-ent_bytes`), `reference`, `decode_refs` (lemmas
`dr-fuel`: the fuel of `dr` does not matter past the input's length; `decode_refs-amp`,
`decode_refs-other`: one step of the input). Tested: `enttests.rt` (generated by
`gen_entities.py tests`) decodes every one of the 2,231 names followed by a space and compares
with Python's `html.unescape`; `decode_refs_rules` (numeric edge cases, the C1 table, saturation,
leading zeros, legacy names, longest match, nested-looking references, cut-off references) and
`attribute_refs` (the attribute exception through `tokenize`).

**Restated (wave 55):** `specs.decode` (was a byte machine over `Refs` with a 21-name table, `;`
required, references longer than 32 bytes kept); `tokenize`'s spec reads attribute values with
`decode_refs true` (was `decode`). The struct `Refs` is gone. Downstream, no statement changed;
only what `decode` returns on references the old table did not have (see "What changed
downstream" below).

### UTF-8 to ASCII (`specs/Ascii.antt`)

Since wave 11 the page's text is no longer folded: `page`/`to_document` keep its UTF-8 (references
replaced) as it is, and doc lays it out by character. `ascii` stays as a function of its own, for
callers that want ASCII. It maps text to ASCII. Non-breaking and typographic spaces become a space; curly quotes become
`'` or `"`, dashes and minus `-`, `…` `...`, bullets and middle dots `*`, `©` `(c)`, `®` `(R)`,
`™` `(TM)`, `«` `<<`, `»` `>>`, `×` `x`. Zero-width space, BOM and soft hyphen are removed. Any
other character, and any malformed or cut-off sequence, becomes `?`.

### The document (`specs/Doc.antt`)

- `title` and `h1` make a heading, `h2`–`h6` a subheading, `li` an item, `pre` preformatted
  text (tabs become 4 spaces, CR a space, a line feed right after `<pre>` is dropped).
- Every other block tag (`p`, `div`, `table`, `td`, `tr`, `blockquote`, `dl`, `section`, … 46
  names in `is_break`) starts a new paragraph. `<br>` starts a new line of the paragraph.
- Outside `pre`, white space collapses to single spaces. A paragraph line that would read back as
  another kind of doc line (`` ``` ``, `# `, `## `, `- `, `=> `, and since wave 14 `!> `) gets a
  leading space.
- The page's own bytes that doc reads as mark-up (`\`, `*`, `_`, `` ` ``, `[`, `]`) get a `\` in
  front in heading, item and paragraph text (`render`), so the page's text shows as itself.
  Preformatted text and link-line labels hold no mark-up and are not escaped.
- Inline styles (wave 13): `b`, `strong` are bold (`*`); `i`, `em`, `cite`, `var` italic (`_`);
  `code`, `kbd`, `samp`, `tt` code (`` ` ``). A start tag turns its style on and an end tag off
  (no counting: `<b><b>x</b>y` leaves `y` plain). The marks are written only in front of a byte
  of the page that is shown, and a style that ends is closed at the end of the word being read
  if there is one (else in front of the next byte), so no span is empty and spans do not take
  the space after them. Styles end at the end of their block: an unclosed tag styles nothing
  after its block. Overlapping tags close in any order (`<i>a <b>b</i> c</b>` is `_a *b_ c*`).
- `<a href=…>` (wave 13) is a link span `[TARGET LABEL]` inside its block, written in front of
  the link's first shown byte. A link still open at the end of its block has its span opened
  again in the next block (doc ends spans at the block's end). A link that shows no byte in a
  text block (empty, an image, or only in `pre`) still becomes a link line after the block it
  ends in, labelled with its text collapsed. The target is `link_target base href`: tab/LF/CR
  removed, leading and trailing spaces and controls trimmed, resolved against the page's URL
  by RFC 3986 §5.2 (strict), then bytes outside `!`..`~`, and `]`, percent-encoded. So a
  target has no space and no `]` and no page byte can end it; the label's mark-up bytes are
  escaped. An `a` without `href` is ignored. A new `<a>` closes an open one.
- Text in `head` is not shown, except in `title`. `head` ends at `</head>` or `<body>`.
- Block elements (wave 13, part 4). The builder runs beside a block context (`Ctx`): depth in
  `template`/`noscript`, depth in `blockquote`, the open lists, the *lead* (bytes of the
  builder's own waiting for the current block's first text that is not all white space; they are
  written with no style or link mark in front, so a style or link starts after them) and whether
  the table row has a cell.
  - `hr`: a block of its own holding twelve U+2500 (a rule line).
  - `template`, `noscript`: everything inside is dropped (text and tags; nested ones counted);
    an `<a>` inside only ends a link that was open.
  - `blockquote`: a new block; each block inside is led by `> ` per level (at most 16).
  - `ul`, `ol`: a new block and a list. `li` in a top-level `ul` (or in no list) is doc's item
    (`- `); in an `ol` a paragraph led by its number and `. `, counted from `start` (one or
    more digits, the value stopping at 1114112; else 1), one up per item; in a deeper list the
    lead starts with two no-break spaces (U+00A0) per level past the first (at most 16), and a
    deeper `ul` item is a paragraph led by `- `.
  - `dt`: a new block in bold (closed at `</dt>`); `dd`: a new block led by four no-break spaces
    and a space.
  - Tables: `tr` starts a new block (one line per row; its start and end tags end the block);
    `td`, `th` do not: a cell after the row's first is preceded by ` | `; `th` is bold until
    `</th>` (or the block's end). `table`, `caption`, `thead`, `tbody`, `tfoot` end the block.
  - `img` (wave 14): with a `src` attribute (the first one), where text is shown (not in
    `head`, unless in `title`), a new block and then doc's image block `!> TARGET ALT`: the
    target is `link_target base src` (as a link's: resolved, percent-encoded, no space), the alt
    text its first `alt` collapsed (none if missing). So an image ends the paragraph (or item,
    heading, quote line, `pre`) it stands in, and the text after it starts a new paragraph (its
    styles ended, an open link's span opened again; a list item's or `dd`'s lead is not
    repeated, a quote's is). An `img` without `src`, if its `alt` has a byte other than white
    space, is the text `[image: ALT]` where it stands, as before.
- `title`: `title(toks)` is the text of the first `title` element, white space collapsed (empty if
  none). The document still shows it as its first heading, as before.

### Forms (wave 17, `specs/Forms.antt`, `src/forms.rt`)

`forms(toks, base)` reads the page's forms beside the document; `to_document` is unchanged (a
form's text shows as text, as before; in wave 17 its controls showed nothing in the document,
since wave 19 they show as field blocks: see "Controls in the document" below). A fold over the tokens (`fstep`):
- `<form>` opens a form (closing an open one: forms do not nest): its action is `link_target
  base A` for its first `action` attribute A (empty if missing, so the page itself), resolved and
  percent-encoded as a link's href; POST if its first `method` is `post` in any ASCII case, else
  GET. `</form>` closes it; a form open at the end is closed there.
- Inside an open form, `<input>`, `<textarea>` and `<button>` start tags are its fields, in
  order: kind, first `name` and first `value` attribute (empty if missing). `input` of type
  none, `text` or `search` (any case) is a text field, `hidden` hidden, `submit` a submit button,
  any other type only shown (neither edited nor submitted); `textarea` a text field (its text is
  not its initial value: it starts empty unless it has a `value` attribute); `button` of type
  none or `submit` a submit button, else only shown. A control outside every form belongs to no
  form (the `form=` attribute is not read).

Proved: clause `value`, `result ≡ specs.forms_of base toks`; clause **`from`**, `AllForms base
toks result`: every form's action and method are those of a `<form>` start tag of the page
(`FormIn`: `action ≡ link_target base (first action or empty)`, `post ≡ (first method lowered ≡
"post")`), and every field's kind, name and value are those of an `input`/`textarea`/`button`
start tag of the page (`ControlIn`: the name and value are that tag's attribute bytes). Lemma
`forms-from` (`lemmas/Forms.antt`): an invariant over the tokens read so far (`FInv`), kept by each
token (`finv-step`, `finv-fold`). Not proved: that a field comes from inside *its* form's tags
(the statement says "a control of the page"; the fold reads only controls inside an open form,
and the test checks it). Mutation checks: a field's value read from `name` (spec and code) and
an action read from `name` each fail `forms-from`. Tested (`forms_of_a_page`): every kind, case
in type and method, references in values, a control before and after the forms, a form without
action, nested-looking forms, an unclosed form at the end.

### Controls in the document (wave 19, forms2)

Controls now show in the document, where they stand, as doc `Field` blocks (doc README, "Form
controls"). The builder folds the forms reader's count beside it (`fc_step`: whether a form is
open, and how many controls the page's forms have so far, form after form: the same count as
`forms_of`'s). An `input`, `textarea` or `button` start tag, text not hidden (`template`,
`noscript`), ends the block it stands in (as an `img` does) when text is shown; then, if a form is
open, the control is not hidden (`type=hidden`) and it is among the first 10000 controls, the
block `Field KEY VALUE`: KEY is a kind letter (`t` text field, `p` password, `s` submit button,
`v` a control only shown: checkbox, radio, reset, a `button type=button` ...) and the control's
number among the page's controls in four digits (so the i-th control of `forms_of`, counting
hidden ones, is key number i); VALUE its first `value` attribute, line feeds as spaces. A
`<button>`'s text stays text after its field. Controls outside every form show nothing, as
before. `input type=password` is now a text field in `forms_of` (it was "only shown").

Proved: clause **`fields`** of `to_document`: `Each (FieldPair base toks) (fields result)`: for
every field block of the document (doc's `fields`: key and value, in page order), `FieldFrom`:
its key is `l ∷ num4 n` with `n < 10000`, the n-th control of `controls (forms_of base toks)`
is some control `c`, `l` names `c`'s kind (`LetterOk`: `t`/`p` a text field, `s` submit, `v`
only shown), and the value is `oneline c.value`. So the i-th field shown is the control its
key numbers, and what it shows is that control's value. Lemmas (`lemmas/Fields.antt`): the
forms reader only appends controls (`ctl-step`, `ctl-fold`), so a prefix's n-th control is the
page's (`controls-mono`, `fieldfrom-mono`); the count beside the builder is the number of
controls read so far (`FormOk`, `fc-ok`); a control tag in a form is the next control
(`field-from-tag`). In `lemmas/Blocks.antt`: `field-add` (a field block added between blocks
keeps `Inv`), `inv-control`, the new `inv-tok`/`inv-fold` carrying `FormOk`, `document-fields`.
Mutation check: the key numbered `f.1 + 1` (spec) fails `inv-control`. Tested (`page_forms`,
`model/pages/forms.html` against `model/model.py`): every kind, password, hidden (number kept,
no block), a control in `noscript`, outside a form, inside bold and inside a link.

**Restated (wave 19):**
- `targets` was `Each (HrefOf base toks) (links result)`; now `Each (StopOf base toks) (links
  result)`, `StopOf base toks t = HrefOf base toks t ⊎ (t ≡ [])`: a field block is a link stop
  of doc's with the empty target. Every non-empty target is still an href's target. Changed in one place (the clause and `SpanOk`'s first component), lemmas `stops-mono`,
  `hrefs-stops`, `stop-app`.
- `text`: the statement is the same; `visible` changed in that `vstep` reads a control start tag
  (text not hidden) as a block boundary (`vblock`, like `img`), the old step renamed `vstep0`.
- `LinkFrom base toks (Field k v) = FieldFrom base toks k v` (doc's new block kind).
- doc's `Plain` gained "does not start with `?> `" (`bad_start` includes it).

### Controls in the line of text (wave 31, `inline`)

A control with a Field block no longer takes its own line when text stands beside it: the text
before it in its block ends with the join mark `\{+}` (doc README, "Controls in the line of
text"), and the text after it in the same block starts with it, so doc lays the text, the control
and the text after it out as one flow (`Name: [ann] and more`, `[x] I agree`). The rule, in the
builder:

- At a control start tag with a Field block (`jctl`), the block being read is marked `jn` (a
  control follows it) when it has text (`has_text`: lines, words or a word) or follows a control
  itself (`jp`); it is made (`made`, `jtext_block`) and the new block is marked `jp` (it follows a
  control).
- A made text block marked `jn` ends with the word `\{+}` (a heading, subheading or item: the
  items ` ` and the join item after its text; a paragraph: a last line `\{+}`); one marked `jp`
  starts with `\{+} ` (a first line `\{+}`). A block with no text marked both (two controls with
  only white space between them) is the paragraph `\{+}`, which doc reads as joining both.
- A `<br>` in a block marked `jp` with no text yet clears the mark (so `Name: <input><br>Email:
  <input>` keeps two lines); every other block boundary clears both.
- At any control start tag (Field block or not) the block context's lead is dropped (it was the
  quote's lead, `lead_q`), in the builder and in `vstep` alike, so the text after a control in a
  blockquote does not get a second `> ` in the middle of its line.

- (The style pass, `specs/Style.antt`.) A control with `display: block` or `list-item` is put
  between `<p>` start tags: one before its start tag (`sy_vbs`), one after it if it is void
  (`input`, `sy_vbv`), else after its end tag if it is still the innermost open element
  (`sy_vbe`). So it is on a line of its own, as a browser shows a block-level control.

So a control alone in its block (`<form><input name=q></form>`), a hidden input, a control outside
every form, and a control whose block has no text before or after it are laid out on their own
line, as before; a control that is a direct child of a form with text before it (`Query: <input>`)
is in the line of that text, as a browser shows it. The join is a new big item, `jitem = 2^56 - 1`
(just below the paint marks; a block mark's value is below 2^37), which `rnd_big` writes as the
doc command `\{+}`: the marks automaton keeps its state over it (`jcalm`), it shows no byte
(`unmark1`), so every theorem below holds with its statement unchanged.

Proved (lemmas `lemmas/Join.antt`: `jt-afold`, `pj-afold`, `hw-jt`, `hw-pj`, `para-j`,
`jblock-words`, `jtext-words`, `jalone`, `jblockof-links`; `lemmas/Normal.antt`:
`jtext-block-ok`; `lemmas/Links.antt`: `jtext-block-nolink`; `lemmas/Marks.antt`: `big-keeps` and
`big-one` with the join's case): a joined block has exactly the words, link targets and spans of
the block it joins and is in doc's normal form; so `normal`, `links`, `text`, `targets`, `order`,
`images`, `fields` keep their statements and proofs (`made-ok`, `made-words`, `made-spans`,
`made-nolink` now go through `jtext_block`; `inv-control` through `jctl`). The Rattle code
(`jt`, `jlines`, `jblock_of`, `made`, `flush`, `line_break`, `control_start`, `render_big`) equals
the spec.

**Restated (wave 31):** no theorem's statement; these definitions changed: `made` (through
`jtext_block`, with the builder's new `jp`/`jn`), `flush` (clears them), `line_break` (`jp` kept
only if the block has a line), `control_blk` (was `block p` and the Field block; now `jctl` and the
Field block, or `cblock p`, a block with the lead dropped), `rnd_big` (the join item first), and
`vstep`'s control case (was `vblock v`, the quote's lead; now `vblk v (record v.ctx { lead = []
})`). `text`'s visible bytes therefore differ from wave 29's only in a lead not repeated after a
control.

Tested: `page_controls` (`model/pages/controls.html` against `model/model.py`, which models `jp`,
`jn` and the join): a sentence with two controls, a label beside its checkbox, a select and two
buttons side by side, a heading with a control, a blockquote, a control alone, a hidden input, a
`<br>` between two labelled fields, a control outside a form. The pages `forms.html`,
`styled.html`, `table.html` changed (the controls beside their text are now joined).

Proved of the style pass (`lemmas/Style.antt`: `fold-pass`, `href-pass`, `src-pass`,
`targets-pass`, with the new `fbtog`, `hbtog`, `sbtog`, `tbtog`): the `<p>` tags add no link,
picture, target or form, so the document's clauses through the pass keep their statements; the
code (`vb1`, `vv1`, `vbe`, `btog2`, `step`) equals the spec. **Restated:** `sy_out` (the pass's
output for one token) gains the three `<p>` toggles; `fold-pass` takes one more premise (a fold
that leaves `<p>` tags alone), used by `forms-pass` with `fbtog`.

Tested: `page_controls` also has a field with `display: block`, a textarea with `display:
list-item` and a select whose class makes it a block (`model/model.py`'s style pass models the
three toggles, and now reads `display: list-item` as 2, as css does).

Not established: that the joins match a browser's inline formatting in general (only a control's
own `display` is read; a control with text before it is in that text's line whatever its parent
element; an inline element such as `<span>` with `display: block` around a control is not
tested); a hidden input still ends the line of the text before it, as every control
without a Field block ends its block.

### Checkboxes, radio buttons, passwords (wave 21, forms3 step 1)

`FieldKind` gained `PasswordField` (`type=password`, was a text field), `CheckField`
(`type=checkbox`) and `RadioField` (`type=radio`), all in `forms_of` (`input_kind`); `Field`
gained `on: bool`: whether the tag has a `checked` attribute (`has_attr`, first match by name,
any value). Clause `forms`'s `AControl` states it: `f.on ≡ has_attr f_checked attrs`. A
control's field block is now `Field (ctl_key n c) (ctl_value c)` (both exported, code =
spec): `ctl_key n c = letter_of c ∷ num4 n` with `kind_letter`: `t` text, `p` password, `s`
submit, `v` shown only, `c`/`C` a checkbox not checked/checked, `r`/`R` a radio button, `h`
hidden (`has_field` excludes it: no block). Note: html cannot tell a missing `value` from
`value=""` (`attr_or`), so nav sends `on` for both.

**Restated (wave 21):** `FieldFrom base toks k v` was "`k = l ∷ num4 n`, `LetterOk l c`, `v =
oneline c.value`"; now `(n) × (c) × (n < 10000) × (nth_ctl … n ≡ Some c) × (k ≡ ctl_key n c)
× (v ≡ ctl_value c)`: the key is exactly the one the control's kind and checked state give
(stronger: it implies the old `LetterOk`, which allowed `t` or `p` for a text field). Lemma
`field-from-tag` restated the same way; `letter-ok` removed, `letter-target`/`key-target`
over the new letters. Mutation check: `on` from the `value` attribute (spec and code): the
`forms` clause fails (`AControl`, `f_checked` against `f_value`). Tested: `tests.rt` (a
`CHECKED` checkbox: kind and `on`), `model/pages/forms.html` (checkbox, two radios, one
checked) against `model/model.py`.

### Selects; a textarea's and a button's text (wave 21, forms3 steps 2-4)

The content after a control's start tag is read by a pass over the tokens before the forms
reader and the builder, **`merge_toks`** (`specs/Forms.antt`, code `forms::merge`; `mg`, one
token at a time: `mg_out`, `st_inf`, `st_inc`, `st_cn`): inside a form (`<form>` to `</form>`,
as the forms reader counts it), a `select`, `textarea` or `button` start tag gets its content as
extra attributes, and the text tokens up to its end tag are dropped (shown in the control, not
as text). The content (`content_of`: a fold `cstep` over the tokens after the tag, stopping at
its end tag): a select's options (an `option` start tag opens one, closing the open one;
`</option>` closes it; text inside goes to it), each as two attributes, `" v"` its value (its
`value` attribute, else its text) and `" o"` its text (`" O"` if `selected`); a textarea's or
button's text as `" t"`. The names start with a space, which no tokenizer attribute name has.
Every other token is kept as it is. Controls outside every form and tags inside a control are
read as before.

`Field` gained `opts` (text, value) and `pick`; `FieldKind` gained `SelectField` (`field_kind`);
`is_control` includes `select`. `field_of`: a select's options (`opts_state`, a fold `ostep`
over the attributes) and the first `selected` one (else 0; several `selected` choose the first,
where HTML chooses the last); a textarea's value is its text (`value_of`); a button's one option
is (its text, its `value`). A select's block: key `o` + number + its chosen option's number (four
digits each, `sel_tail`), value its chosen option's text (`shown_text`), on one line. A button's
block shows its text alone (no longer its `value`, and its text is no longer page text after it).
Option text and a textarea's text are the bytes as written (character references replaced), not
white-space-collapsed (HTML strips and collapses an option's text); line feeds show as spaces.
`multiple` is ignored: a `multiple` select is single-choice. `optgroup` is ignored (its options
are the select's).

**Restated (wave 21):** the public names now read the tokens through `merge_toks`:
`to_document base toks = build_doc base (merge_toks toks)`, `visible toks = vis_raw (merge_toks
toks)`, `forms_of base toks = forms0 base (merge_toks toks)`, `FieldFrom base toks = FieldFrom0
base (merge_toks toks)`; the old definitions are `build_doc`, `vis_raw`, `forms0`, `FieldFrom0`,
`LinkFrom0`, `FieldPair0`, and every old lemma is kept over any token list (renamed `document-*-0`).
The clauses of `to_document` keep their statements word for word: `normal`, `fields` and
`text` follow from the old lemmas over the merged tokens (`text`: the visible text of the merged
tokens: a control's content inside a form is not page text, by the definition of `visible`);
`links`, `targets`, `images` and `order` are lifted to the page's own tokens by
`lemmas/Merge.antt`: `merge_toks` only drops text and adds attributes to select/textarea/button
tags, which are neither `a` nor `img`, so every href and src of the merged tokens is the page's
(`href-mg`, `src-mg`) and the `<a>` targets are the same list (`targets-mg`). Clause `from` of
`forms` was `AllForms base toks result`; it is now `AllForms base (merge_toks toks) result`: the
fields come from control tags of the merged tokens (whose added attributes are the content), and
`AControl` states the value as `value_of`, the options as `opts_of` and the chosen one as
`pick_of`. Mutation check: `merges` true for every tag in a form (spec and code): `merges-content`
fails (the lifting needs only content controls to change). Tested: `tests.rt` (select: options,
value or text, first selected, key and value; textarea text; button text and value),
`model/pages/forms.html` (a select, a textarea with text on two lines and a reference) against
`model/model.py` (which now replays HTMLParser's events through the same `merge`).

### Hidden inputs (wave 21, forms3 step 5)

**Restated (strengthened) `FieldFrom0`/`FieldFrom`:** the control c a Field block comes from is
also not hidden, `eqb (letter_of c) 104 ≡ false` (from `has_field`): **no block of the document
is ever a hidden input's**. nav sends a hidden input with its own name and value
(`hidden-sent`). Mutation check: `has_field` without its hidden test (spec): `inv-control`
fails. Tested: `tests/forms.py` (`k=2`, `t=7` sent, never shown).

### Buttons and reset (wave 21, forms3 step 4)

A `<button>` shows its own text alone (its one option, step 2). Its kind (`button_kind`): no type
or `submit` a submit button (`s`), `reset` (new `ResetField`, letter `x`, also `input
type=reset`), any other type (`button`) only shown (`v`). Only a submit button is ever sent
(nav's `kind_entry`). Tested: `tests.rt` (`<button type=reset>`: kind 8), `model/pages/forms.html`
(`input type=reset`).

### Scripts kept as tokens (wave 29, `pagescript`)

The tokenizer now keeps a `script` element's content as the `Comment` token right after its start
tag, as wave 23 did for `style` (`specs/Lex.antt` `raw_content`, restated: it was `[Comment body]`
for `style` and `[]` for `script`; now `[Comment body]` for both, the only names that enter mode 18).
`tokenize`'s clause `result ≡ specs.tokenize bytes` keeps its wording; every `to_document` clause
keeps its wording (the builder, the forms reader, `merge_toks` and the style pass ignore a comment;
the style pass takes a comment as a sheet only right after `style`), so a page's document is the
same as before (tested: the whole corpus, `model/pages/edge.html` and `lists.html` have scripts).

`scripts(toks)` / `page_scripts(html)` (`specs.scripts`, `sc_scripts`/`sc_step` in
`specs/Style.antt`; code equals spec, `style::scripts`): for each `script` start tag in document
order, `(true, src)` if it has a `src` attribute (the first one's value), else `(false, text)` with
its text the `Comment` token right after it; a `script` the input ends inside of gives none. Read
from the page's own tokens (not `merge_toks`), as `dom` builds its tree from them. Tested:
`script_text_kept` (`src/tests.rt`).

### Style sheets (wave 23, `styled`, `specs/Style.antt`, `src/style.rt`)

`to_document` now reads the merged tokens through a **style pass** (`styled`) before the builder:
`to_document base toks = build_doc base (styled (merge_toks toks))` (`specs/Page.antt`, where the
page-level definitions moved from `Doc.antt` because the pass uses `Doc`'s names).

- **The sheets** (`sy_sheets`): a built-in sheet first (`sy_ua_text`, CSS text in the crate:
  `b,strong,th,dt{font-weight:bold} i,em,cite,var{font-style:italic}
  code,kbd,samp,tt,pre{white-space:pre}`, which is exactly what the builder's tags showed), then
  the content of each `style` element in document order (the tokenizer's `Comment` after a `style`
  start tag), each read by `css::parse`. A sheet anywhere in the page applies to all of it.
- **The elements** (`Sty`): the open elements, innermost first, each as `css::El` (tag, first
  `id`, the words of its first `class`, all attributes, its index among its parent's element
  children) with a frame (its computed style, the declarations of its first `style` attribute
  read by `css::parse_declarations`, its child count). A start tag opens an element (void
  elements such as `br`, `img`, `input` open none; at most 128 are open), its style
  `css::computed(sheets, path, decls, parent's style)`. The tree is read tag by tag as the builder
  reads it: an end tag closes the innermost open element of its name and opens again the ones that
  were inside it (their styles computed again), so `<i>a <b>b</i> c</b>` leaves `c` bold; where the
  builder ends a block (a block tag other than `td`/`th`, an image with `src`, a control) the
  open elements that are not block elements (and `th`, `dt`, `pre`) close; `p`, `li`, `dd`,
  `tr`, `td`, `option` close an open element of their own name on top. Tags inside
  `template`/`noscript` open nothing.
- **What the builder is given**: every token as it was, and after each tag the builder's own style
  tags for the innermost open element's style: `<b>`/`</b>` (weight 600 and above), `<i>`/`</i>`
  (italic or oblique), `<code>`/`</code>` (`white-space: pre`). So the builder's marks follow the
  sheets.
- **`display: none`** (step 2): after each tag, if an open element has `display: none`
  (`sy_hidden`), the builder is given `<template>` where the content becomes hidden and
  `</template>` where it is shown again (`sy_htog`, `dn` in the state); inside, the builder shows
  nothing (as for a page's own `template`). A void element (`img`, `input`, `br`, ...) whose own
  style (`sy_vstyle`: computed as an open element's would be) has `display: none` is put between
  `<template>` and `</template>` itself (`sy_vh`). A hidden control still counts in the page's
  control numbering (and is still sent with its form, as in HTML). Tested (`display_none`), not
  proved: that the hidden text is missing from the document follows from the builder's `hide`
  handling, which no theorem states.
- **Font-size headings** (step 2): a `p` or `div` whose computed font-size class is 6 or 7
  (`xx-large`, `xxx-large`, 28px and up) is given `<h1>` after its start tag, class 5 (`x-large`)
  `<h2>` (`sy_hs`, `sy_hb`, `sy_hd`): the builder makes it a heading or subheading block (its end
  tag ends the block as before). Other elements and smaller sizes are unchanged. Tested
  (`font_size_headings`).

Proved:
- `styled` (code `style::styled`) equals its spec (every function of `src/style.rt` equals a spec
  function; the default tactic proved them with four loop invariants and two fuel lemmas,
  `strip-next`, `cl-next`).
- **`run-chain`** (`lemmas/Style.antt`): after any tokens, the state satisfies `Styled`/`Chain`:
  every open element's style is `computed` of the sheets in order, its path (it and the open
  elements around it), the declarations of its own `style` attribute, and its parent's style (the
  initial style for the outermost). Steps: `chain-push`, `chain-pop`, `chain-bump`, `chain-strip`,
  `chain-cl`, `chain-next`. The text after a tag is given the innermost element's style
  (`sy_out`, by definition).
- The clauses of `to_document` keep their statements word for word (`normal`, `links`, `text`,
  `targets`, `order`, `images`, `fields`): the pass only adds tags that every reader of them
  leaves alone (`vstep-marks`, `fstep-marks`, `marks-href`, `marks-src`, `marks-targets`), so
  `vis-pass` (the visible text is the same), `forms-pass` (the controls are the same),
  `href-pass`, `src-pass`, `targets-pass`, and the `*-pass` liftings carry the old lemmas over
  (`lemmas/Blocks.antt`). The `template` tags of `display: none` are neither link, image nor
  control either (`ftmp`, `htmp`, `stmp`, `ttmp`; `out-fold`, `out-href`, `out-src`,
  `out-targets` for one token's output).
- **Restated for `display: none`:** `visible toks` is now `vis_raw (styled (merge_toks toks))`
  (was `vis_raw (merge_toks toks)`): text that `display: none` hides is not visible. The `text`
  clause keeps its words (`doc_words (to_document base toks) ≡ hwords (visible toks)`); nav's
  `visible` statements keep their words and read the narrower text.

Mutation checks (each made the build fail, then restored): an element's style computed with the
initial style as parent instead of its parent's (`sy_put`, spec): `chain-push` fails; the style
attribute read from `class` instead (`sy_decls`, spec and code): `chain-add` fails; the code
toggle emitted as `<p>` (`sy_marks`, spec and code): `vstep-marks`, `fstep-marks`, `marks-href`
fail; bold at weight 700 in the code only: `style::marks` unproved; the subheading tag made
`<input>` (`sy_hd`, spec and code): `fhd` fails (it would be a control).

**A page without CSS gives exactly the document it did before**: checked, not proved, on the whole
html test corpus (the 11 pages of `model/pages/` against `model/model.py`, which then had no CSS,
and every other test of `src/tests.rt`), and on the pages of the system rigs (`tests/web.py`,
`tests/desktop.py`, `tests/forms.py` pixel-compare against their models): 0 differences. The first run differed on one page
(`images.html`: an image inside `pre` ends the builder's preformatted block, so the text after it
was given the code mark); `pre` was then added to the elements a block's end closes, and the corpus
has no difference since. Not proved because the builder's style flags (`wb`, `wi`, `wc`, reset at
every block end) and the tree of open elements are different machines; a proof would need an
invariant relating them over every token.

**Restated (wave 23):** `tokenize`'s spec (`raw_reset`, `raw_step`, `put_tag`: a `style` element's
content becomes a `Comment` token; the clause `result ≡ specs.tokenize bytes` is the same);
`to_document`'s spec (through `styled`); `to_document`, `visible`, `FieldFrom`, `LinkFrom`,
`FieldPair` moved from `specs/Doc.antt` to `specs/Page.antt` (same definitions; nav's imports
follow).

**Styled pages against a model:** `model/model.py` gained a small CSS model of its own
(`css_pass`: type, class, id and descendant selectors, specificity and order, style attributes,
the same built-in sheet, a plain stack of open elements; for pages whose elements nest properly),
used for pages that have CSS. `model/pages/styled.html` (classes, an id, a descendant selector
undoing the built-in italic, a later rule undoing bold, `display: none` on a span with a link, a
div and an input, font-size headings, `white-space: pre`, a style attribute) is generated into
`src/pages.rt` like the other pages and passes; the two corpus pages with (irrelevant) CSS are
unchanged. `tests/web.py` opens the same page in the browser and compares the screen (dump `t`).

Differences from CSS: the built-in sheet takes part in the cascade like the page's (no origins), so
a page rule of lower specificity than a built-in one (`* {font-weight: normal}` against `b`) loses
to it; the tree is not HTML's (no implied end tags but the few above, no adoption agency); `media`
attributes of `style` are not read.

### Colour, lines, alignment and indent (wave 25, `styled2`)

The style pass now also gives the builder, after every tag, a **paint tag** for the innermost open
element (`sy_ptok`, `specs/Style.antt`): a start tag whose 10-byte name is `P` (the tokenizer
writes tag names in lower case, so no page tag has it) then two numbers. The builder keeps them as
the paint and block marks it is asked for (`style`: `wp`, `wa`) and, like the bold/italic/code
marks, writes them in front of the next byte it shows if they changed (`pending`, `ptog`;
`emitted`; reset at each block's end). A mark is written as doc commands (`rnd_big`,
`paint_text`, `attr_text`, `specs/Doc.antt`): `\{fRRGGBB}\{bRRGGBB}\{u|U}\{s|S}` for the span
paint (`\{f}`/`\{b}` for none) and `\{l|r|c}\{iNNN}` for the block. Items are now `u64` (marks
from 1024 for the block, from 2^56 for the paint).

**What each piece of text is given** — a function of the computed styles of the open elements,
by definition of `sy_pv` and `sy_av` (and every open element's style is css's computed style, by
`run-chain`):

- text colour: the innermost element's `color` as doc's colour slot, except none (doc's own
  colour) for `transparent` and for the initial black 0xFF000000 (so a page that sets `color:
  black` gets doc's colour). The built-in sheet now has `a{color:transparent}`: **link colour
  stays doc's unless the page sets one** on the link or inside it (a page's `body{color:…}` does
  not reach links; `a.hot{color:red}` does);
- background: the `background-color` of the innermost open element that has one, searching
  outwards but stopping at `html` and `body` (the page background is not drawn); doc draws it
  behind each cell of the text (a span background: the space between two words and the rest of
  the line keep doc's background);
- underline and line-through: bits 1 and 4 of the innermost element's `lines` (decorations
  propagate from ancestors); (wave 47) overline: bit 2, written `\{o}`/`\{O}` (doc's paint bit
  2^52);
- alignment: `text-align` right or center, else left; indent: the sum over the open elements of
  `margin-left` + `padding-left`, in cells of 8 pixels, at most 999. doc applies the last ones
  written in a block to the whole block.

**(Wave 27) Block backgrounds.** The block attributes number also carries, from 4096, the
background slot of the innermost open *block* element (`is_break`) that has a background,
searching outwards past block elements without one and past inline elements, stopping at `html`
and `body` (`sy_bbg`, `sy_bbgstep`). It is written as `\{BRRGGBB}` after `\{iNNN}`
(`attr_text`; `\{B}` for none), so doc fills the block's whole lines. The paint tag's name grew
to 13 bytes (w in 5 bytes); `pname-decode` and `av-small` are restated for the wider w
(`w < 2^40`; reason: the new slot), `bbg-small` proves the slot fits, and `attr-keeps`/`big-one`
cover the extra command. The corpus page `styled2.html` changes only in its slate paragraph's
block mark (`\{B303848}`) and the `\{B}` after each other block mark.

**(Wave 27) Origins and black.** Every element's style is now css's `computed_ua` (two origins)
of the same sheets: the built-in sheet is the user agent's, so it loses to any page rule whatever
the specificity (`* {font-style: normal}` makes `<i>` upright). The outermost element inherits from
`sy_root`, css's initial style with colour 1 (a value no page can write), and `sy_slot` maps 0
(transparent) and 1 to none; so a page's `color: black` is now shown black (`\{f000000}`)
instead of being taken for doc's colour. Restated, with the reason: `sy_open`, `sy_vstyle` and
`Chain` (hence `run-chain`'s meaning) say `computed_ua` for `computed` (the origin rule); `sy_par
[]` is `sy_root` for `initial` and `sy_slot` tests 1 for 0xFF000000 (black). `run-chain`'s proof
is unchanged. The corpus page `colours.html` changes (its black paragraph now shows black; the
text was reworded); `styled3.html` is new. `color: initial` still gives css's initial black.

**(Wave 27) Linked sheets.** `sheet_links(toks)` / `page_sheet_links(html)`: the `href` of each
`<link rel=stylesheet href>` (the `rel` value in any case; `href` present), in document order, of
the merged tokens (`specs.sheet_links`, `sy_slinks`). `to_document_x(toks, base, ext)` /
`page_x(html, base, ext)`: the document with the linked sheets' texts `ext` in that order: each
such link takes the next text, and the page's sheets are its `style` elements' and its links' in
document order (`sy_lsheets`, `sy_xs`, `sy_sheets_x`, `styled_x`). Proved: every clause of
`to_document` for `to_document_x` (`document-*-x`, `lemmas/Blocks.antt`; the text clause with
`visible_x`), and `document-x-nil`: with no texts it is `to_document` (by `lsheets-nil`,
`xs-nil`, `lemmas/Style.antt`), so a page shown before its sheets arrive is exactly the page of
before. Tested: `linked_sheets` (`src/tests.rt`; the model's `page(…, ext)`, `links_of`).

**There is no contrast guard**: a page's colours are shown as they are on doc's dark background
(dark text stays dark).

Proved: the code equals the specs (`style::ptok`, `fg`, `bg`, `ind`, `slot`; builder `pending`,
`ptog`, `render_big`, `style`); **`ptok-builder`** (`lemmas/Style.antt`): the builder reading the
paint tag after a tag asks for exactly `sy_pv`/`sy_av` of the style pass's state and changes
nothing else (`pname-decode`: the 10-byte name carries both numbers exactly; `pv-small`,
`av-small`: they fit). Every clause of `to_document` keeps its statement word for word: the paint
tag is no text, link, image or control (`fptok`, `hptok`, `sptok`, `tptok`, so `fold-pass`,
`href-pass`, `src-pass`, `targets-pass` carry over), and the commands the builder writes change no
byte doc shows, no link and no line (`Marks.antt`: `cmd-keeps`, `apply-keeps`, `big-keeps`,
`step-big`, `big-one`; the automaton keeps a mark from 1024 in states 0 and 1), so `text`,
`links`, `targets`, `order`, `normal` are unchanged. **Restated (forced):** `sy_ua_text` (the
link rule), `sy_out` (the paint tag after the style tags, through `sy_marks2`), `rnd`, `astep`,
`pending`, `emitted`, `flush`, `bstart`, `style` (the new marks), `step-tgt` (a target byte is
below 1024).

Tested: `model/pages/colours.html` (the corpus page with colours, a background, line-through,
underline, centred and right-aligned blocks, an indent, a plain and a coloured link, a child
combinator, `color: black`) against `model/model.py`, which gained the paint marks and reads the
new properties through css's own model (`system/css/model/css_model.py`) and `>` selectors; the
earlier corpus pages are unchanged except `example.html`, whose `div > p { color: red }` now
shows (its first paragraph is red). `model/pages/styled2.html` (readable colours on doc's dark
background, centred, right-aligned and indented paragraphs, a line-through, an underline, a plain
and a coloured link) is in the corpus too, and `tests/web.py` opens it in the browser and compares
every pixel of the screen with the models (dump `u`).

### More CSS properties (wave 37, `css2`)

The style pass (`specs/Style.antt`, section "(Wave 37) More properties"; `src/style.rt`) writes
more of css's computed style into the tokens the builder reads; the builder and doc are
unchanged. For each token (`sy_out`):

- Text goes through `sy_text` in the innermost open element's style: `text-transform`
  (`sy_case`: uppercase, lowercase, capitalize: ASCII letters, capitalize at the token's start
  or after white space), `visibility: hidden` (`sy_hid`: every non-space character becomes one
  U+00A0, a blank cell, so the space is kept and nothing shows), `white-space` (`sy_wsm`:
  `nowrap` joins the words of a token with U+00A0, `pre-wrap` turns each line feed into `<br>`
  and keeps runs of spaces as U+00A0, `pre-line` turns each line feed into `<br>`; `pre` is
  doc's code mark as before).
- Start and end tags of the elements the built-in sheet makes blocks (`sy_rnable`: address ...
  ul, li; not `form`, whose tags the forms reader needs) are renamed by their style
  (`sy_rename`): `display: inline` gives `span` (no block), an `li` with `display: block` or
  `list-style-type: none` gives `p` (no marker), `ul`/`menu`/`dir` with a numbered
  `list-style-type` gives `ol`, `ol` with `disc`/`circle`/`square` gives `ul`. Any element the
  builder makes no block of with `display: block` or `list-item` is put between `<p>` tags as
  controls were in wave 31 (`sy_bctl`, `sy_vb1`, `sy_vbe`, `sy_vv1`).
- Margins (`sy_mt`, `sy_mb`, `sy_space`): an element shown as a block with `margin-top` or
  `margin-bottom` of L = (pixels + 8) / 16 lines (rounded down; doc's line is 16 pixels) has
  L blank lines on that side when L >= 3, written as a paragraph of U+00A0 lines (that
  paragraph's own line plus the Gap line doc puts after every block); L = 2 shows as the one
  Gap line doc already puts between blocks, L <= 1 as nothing extra. Margins do not collapse.
- Generated content (`sy_cb`, `sy_ca`): the text of css's `content_k` for `::before` right after
  the start tag's style tags, for `::after` right before the end tag, through `sy_text`.
- The built-in sheet (`sy_ua_text`) gains `display: block` for the block elements, `display:
  list-item` for `li`, and `list-style-type` disc for `ul, menu, dir` and decimal for `ol`.

Kept: `run-chain` and every clause of `to_document` word for word. The pass lemmas
(`lemmas/Style.antt`: `out-fold`, `fold-pass`, `forms-pass`, `out-href`, `href-pass`, `out-src`,
`src-pass`, `out-targets`, `targets-pass`) were rewritten for the new `sy_out`: the added tokens
are `Plain` (text, and start/end tags without attributes whose names are not `a`, `img`, `form`
or a control: `plain-fstep`, `plain-href`, `plain-src`, `plain-targets`; `plain-text`,
`plain-space`, `plain-lines`, `plain-mt`, `plain-mb`, `plain-cb`, `plain-ca`), and the token
itself keeps its fold, links, images and targets (`tok-fstep`, `tok-href`, `tok-src`,
`tok-targets`, through `rename-ok` and `rnable-safe`). **Restated (forced):** `sy_out` (now
`sy_htog`, `sy_btog`, `sy_mt`, `sy_ca`, `sy_tok`, then `sy_rest`), `sy_vb1`/`sy_vbe`/`sy_vv1`
(`sy_bctl` for `is_control`), `sy_ua_text`, `sy_ext` in the lemma file (with `sy_cb`).

Only tested: the page `model/pages/props.html` against `model/model.py` (which now takes its
cascade from css's model, `computed_ua`, and has the same token rewriting written in Python),
and `tests/web.py` dump `c37p` (pixels). `values.html`, `selectors.html` and `atrules.html`
are in the corpus too (dumps `c37v`, `c37s`, `c37a`). `edge.html`'s `p::before { content:
"<b>" }` now shows `<b>` before each paragraph (it was dropped before).

Not done: (`text-decoration: overline` is done since wave 47, below); `list-style-type`
markers other than doc's `- ` and `1.` (circle and square show as discs, roman and alpha
styles as numbers); `capitalize` of non-ASCII letters; `white-space: pre-wrap` tabs are one
cell; `display: inline` on `form`; sibling selectors (`+`, `~`, `:last-child`,
`:only-child`) do not match here because the pass gives css no sibling kin: html (or dom)
should pass, for each element, its preceding element siblings (nearest first) and its parent's
element child count (`css::Kin`) to `css::computed_k`/`css::content_k`; the text column is
taken as 1008 CSS pixels for @media (`css::parse`; a browser at c columns should pass 8c to
`css::parse_w`); `@import`ed sheets are not fetched (`css::imports` lists them for nav to
fetch).

### What wave 37 left between css and html (wave 42, `csskin`)

**1. Siblings.** The style pass now gives css each element's kin (`css::Kin`: its element
siblings before it, nearest first, and its parent's element child count) beside the path, and
calls `css::computed_k` / `css::content_k` with it (was `computed_ua` / `content_k` with no kin),
so `+`, `~`, `:last-child`, `:only-child` and `:nth-last-child()` match in pages
(`specs/Style.antt`, "(Wave 42)"):

- The state (`Sty`) holds beside the path the kin of each open element (`kins`), and each frame
  holds its element's number (`id`, how many elements were opened before it) and its element
  children so far, the latest first (`sibs`, the latest 33; the root level's in `tsibs`). A
  start tag counts its element as a child of the innermost open element (`sy_bump s e`, for void
  elements and elements past the depth bound too), and an element that opens gets the kin
  `sy_kin_b`: the parent's children before it (at most `sy_cap` = 32, nearest first) and the
  parent's **final** child count. A void element's style (`sy_vstyle`) gets `sy_vkin`, the
  same read after its tag.
- The final count is known only when the parent ends, so the pass runs twice over the tokens
  (`sy_init`, `sy_first_run`): the first run, with no sheets, records every element's child count
  by its number (`fin`) and the root level's (`top`); the second starts from `sy0k fin top`
  (`cnts`, `ctop`) and reads the parent's count there (`sy_pcount`). The tree the pass builds
  (which elements open, close, reopen; their numbers and children) does not depend on the sheets
  or the counts, so both runs number the same elements alike: **this is tested (every page of
  the corpus and the rigs), not proved**; a proof would show that `sy_next`'s structural fields
  are a function of the structural fields before it.

Proved (`lemmas/Style.antt`):

- **`run-chain` (restated)**: `Chain` now says every open element's style is `computed_k sh
  path ks decls parent`, with `ks` the kin the state holds beside the path (was: `computed_ua sh
  path decls parent`, no kin); `run-chain sh toks` for `sy0`, and `run-chain-k sh c t toks` for
  the pass started from any counts (`sy0k c t`, as `styled` starts). Steps restated with the kin:
  `chain-drop`, `chain-pop`, `chain-bump`, `chain-push`, `hd-decls`.
- **`run-kin` (new)**: after any tokens from `sy0k c t`, `KinOk`: the kin beside each open
  element is exactly `record { before = drop 1 (its parent's children); count = its parent's
  count in c (t for the root level) }`, its parent's children being the next frame's `sibs`
  (the root level's `tsibs`), where the element itself is first. Steps `kinc-drop`, `kin-pop`,
  `kinc-bump`, `kin-bump`, `kin-head`, `kin-push`, `kin-strip`, `kin-cl`, `kin-auto`, `kin-add`,
  `kin-open`, `kin-shut`, `kin-move`, `kin-fold`. With `styled toks = sy_pass sh (sy_init toks)
  toks`, the kin css is given is thus a function of the tokens read so far and the first run.
- The code equals the spec (`style::push`, `bump`, `kin_b`, `vkin`, `first_run`, `init`,
  `pass`; `copy_cap`'s one goal by hand in `proofs/Style.antt`).
- Every clause of `to_document`/`to_document_x` keeps its words: the pass lemmas `forms-pass`,
  `stop-pass`, `srcof-pass`, `fieldfrom-pass`, `link-pass`, `fieldpair-pass` now take the
  pass's starting state as an argument (were: `sy0` fixed), and `lemmas/Blocks.antt` gives them
  `sy_init`. **Restated (forced):** `sy_bump` (takes the element), `sy_bump_fs`, `sy_put` (takes
  the kin), `sy_push`, `sy_pop`, `sy_add`, `sy_vstyle`, `sy_cb`, `sy_ca`, `styled`, `styled_x`,
  `Chain`, `Styled`.

Only tested: `model/pages/selectors.html` (siblings now match: `input:checked + span`, `h2 + p`,
`h2 ~ div`, `li:last-child`, `li:nth-last-child(2)`, `em:only-child`, `p.x + p.y`,
`p:nth-last-child(1)`) against `model/model.py`, which now runs its css pass twice the same way
and gives css_model the kin; `tests/web.py` dump `c37s`.

**2. Custom properties per element.** The page's sheets are read in css's per-element mode
(`sy_sheet b = parse_v b`, was `parse b`) and each style attribute with `parse_inline_v` (was
`parse_declarations`; `sy_decls`, `sy_its`). Each open element's frame holds its custom
properties (`env`, a `Vec<css::Var>` beside its `Style`: css's `Style` is a fixed record of
numbers, so the environment is carried beside it, not in it): `env_k` of the element over its
parent's (`sy_penv`), and its style is `computed_v` with them (was `computed_k`); a void element's
likewise (`sy_vstyle`), and `::before`/`::after` read `content_v` with the element's
environment (`sy_cb`, `sy_ca`). So `--x` declared on any element (in a rule or its style
attribute) is inherited by its descendants, `var()` resolves against the element's own
environment, also in style attributes and in `content`; a cycle or an unbound name without
fallback is invalid at computed-value time (`unset`), with substitution at most 8 deep.

- **`run-chain` (restated again)**: `Chain` now says of each open element `f.style ≡
  computed_v sh path ks (sy_ets e) f.decls (sy_par fs) f.env` and `f.env ≡ env_k sh path ks
  (sy_ets e) f.decls (sy_penv fs)` (its parent's environment), and `f.decls ≡ sy_idecls (its
  style attribute)` (was, wave 37: `f.style ≡ computed_ua sh path f.decls (sy_par fs)` and `f.decls
  ≡ parse_declarations (its style attribute)`). Restated with it: `sy_sheet`, `sy_decls`,
  `sy_put`, `sy_vstyle`, `sy_cb`, `sy_ca`, `chain-push`, `hd-decls`.
- Only tested: `model/pages/values.html` gains inherited variables (a custom property on a
  `div` used by a `span` inside, overridden on another span, used in `::before` content, a
  cycle with and without fallback, custom properties and var() in style attributes) against
  `model/model.py` (which now resolves custom properties per element with css's model) and
  the dump `c37v` of `tests/web.py`.

**3. The text column's width.** `to_document_c(toks, base, ext, columns)` and `page_c(html,
base, ext, columns)` (new) read every sheet with `css::parse_vw(bytes, 8 * columns)` (columns
capped at 536870911 so the width fits a `u32`), so @media queries see the browser's real column.
The style functions take the width: `sy_sheet_w`, `sy_ss`, `sy_page_sheets_w`, `sy_sheets_w`,
`sy_first`, `sy_xs`, `sy_lsheets_w`, `sy_sheets_xw`, `styled_w`, `styled_xw`; the old names are
those at `column_px` (1008 = 8 x 126) by definition (`sy_sheet b = sy_sheet_w column_px b`, ...).

- **`document-c-126` (proved, by computation):** `to_document_c 126 base ext toks ≡
  to_document_x base ext toks`; and `to_document_x base [] toks ≡ to_document base toks`
  (`document-x-nil`, kept): every old entry point is the new one at 126 columns.
- Every clause of `to_document_x` holds of `to_document_c` at any width (`document-normal-c`,
  `-links-c`, `-text-c` with `visible_c`, `-targets-c`, `-order-c`, `-images-c`, `-fields-c`).
  Restated (forced, same meaning at 1008): `xs-nil` takes the width; `lsheets-nil-w` new.
- Tested: `column_widths` (src/tests.rt: 126 columns equals `page_x`, 75 columns = 600 px meets
  `max-width: 600px`, 76 does not, 127 meets `min-width: 1009px`, 2^40 columns is capped) and
  `page_atrules_c*` (model/gen_tests.py: the at-rules page at 40, 74, 75, 80, 126, 127, 200
  columns against `model.page(..., columns)`).
- **What browse/desktop should pass** (not changed here): browse lays a page out at
  `browse::COLUMNS` = 126 cells on the screen, and a browser in a window at its own columns
  (`Browser::new_at`/`resize`, `browse::window_columns`, between `MIN_COLUMNS` and
  `MAX_COLUMNS`). nav's conversion (`page_x`) should become `html::page_c(html, base, ext,
  cols)` with that browser's current column count (126 full screen; the desktop's window's
  `window_columns(width)`), and convert again when the window is resized, so a narrow window
  gets the sheet's narrow-screen rules.

**4. @import.** `sheet_imports(toks, ext)` / `page_sheet_imports(html, ext)` (new) list the
addresses of the @import rules of the page's sheets (css's `imports`: those before the first
rule, outside @media), in document order of the sheets (the `style` elements and the linked
sheets with their texts `ext`), each with its source: `0` for a `style` element (resolve it
against the page's address), `k + 1` for the k-th target of `sheet_links` (resolve it against
that sheet's address). `to_document_i(toks, base, ext, imps, columns)` / `page_i(...)` (new)
take their texts `imps` in that order (an empty text for one not fetched): each page sheet takes
as many next texts as it has @import addresses, and those sheets come right before it in the
cascade, before the importing sheet's own rules (`sy_lsheets_i`, `sy_iadd`). One level only:
the imported sheets' own @import rules are neither listed nor followed. Nothing is fetched here.

- **`document-i-nil` (proved):** `to_document_i c base ext [] toks ≡ to_document_c c base ext
  toks` (from `lsheets-i-nil`, `xi-nil`: with no imported texts the assembly is the linked
  sheets' one). Every clause of `to_document_x` is proved of `to_document_i` (`document-*-i`).
  The code equals the spec (`imps_list`, `lsheets_i`, `add_imps`, `styled_xi`).
- Tested: `imported_sheets` (src/tests.rt: sources and order of the addresses, imported sheets
  before the importing sheet and after the sheets before it, fewer texts than addresses) and
  `page_atrules_imports` (generated from the model: the at-rules page's address, the page with
  0 to 2 texts).
- **What nav should call later** (nav is not changed here): after the linked sheets' texts are
  in (`sheet_texts`), call `html::page_sheet_imports(page_html, sheet_texts)`, resolve each
  address against the page (source 0) or against `sheet_targets[k - 1]` resolved against the
  page (source k), fetch them under the same rules as linked sheets (same-origin/secure checks),
  and convert with `html::page_i(page_html, base, sheet_texts, import_texts, columns)`.

**5. `text-decoration: overline` — done in wave 47 (wirecss item 4).** doc has the command pair
`\{o}`/`\{O}` (paint bit 2^52, drawn as the cell's pixel row 0; doc's README "Overline"). html:
`sy_pv` adds `2^52 × (lines / 2 % 2)` (bit 2 of the innermost element's `lines`, which css
computes) and `paint_text` (`rnd_big`) writes `\{o}` or `\{O}` after `\{s}`/`\{S}`, as for
`\{u}`; `ptok` and `render_big` do the same (their `ensures` unchanged in wording); `model.py`
likewise. Restated (forced): `sy_pv`, `paint_text`; lemmas `apply-keeps` (doc's two new
command letters), `paint-keeps`, `big-one` (a fifth command) in `lemmas/Marks.antt`;
`pv-small` keeps its statement (the paint is below 2^53, the token's 2^56 bound holds).
`src/pages.rt` regenerated (`model/gen_tests.py`): every paint now ends `\{O}` (or `\{o}`); the
seven paint strings of `src/tests.rt` likewise. `render_big` now calls `push_paint` (`ensures out.new ≡ out.old ++
specs.paint_text p`; the 8 paths of three on/off commands were too many for the tactic inline).
Mutation checks: `push_paint` writing `O` for a set bit (`build-push_paint` fails); `ptok` taking
bit 8 of `lines` for the overline (`style-ptok` fails). Only tested: `tests/web.py`'s /over.html
(dump over).

**What dom should call later** (dom is not changed here): its `querySelector` calls
`css::matches(sel, path)`, which sees no siblings. It should call `css::matches_k(sel, path, kin)`
with, for each element of `path` (the element, then its ancestors), a `css::Kin { before, count
}`: `before` its element siblings before it, nearest first (each an `El` with its own `index`),
and `count` its parent's number of element children (dom has the whole tree, so it can give all
of them, with no cap). For pseudo-elements `css::matches_e(sel, path, kin, 1 or 2)`.

### Dropped

(Wave 27) Form controls inside a line of text (styled3 step 3: not done; a control is still a
block of its own, as before); a linked sheet's `media` attribute, `@import` (listed by css, not fetched), `<link
rel="alternate stylesheet">` (only a `rel` that is exactly `stylesheet`, in any case, counts);
`color: initial` gives css's initial black, not doc's colour.

CSS beyond bold, italic, `white-space: pre` (wave 23), colour, background, underline, line-through, alignment and left margin/padding (wave 25) and the wave 37 properties above; scripts; images inline in text (an image is a block of its own), `srcset` in the document (wave 55's
`pick_source` chooses a candidate, but the builder still shows `src`), `picture`/`source`, `width`/`height`; table layout
(column widths, `colspan`, `rowspan`: a row is its cells joined by ` | `); `ol`'s `reversed` and
`type`, `li`'s `value`; controls outside forms (a `select`'s options outside a form show as text), `multiple`, `optgroup`, `form=`; `iframe`/`object`
content; HTML5's implied end tags and the adoption agency (tag soup is read tag by tag: an
unclosed `<b>` ends at the end of its block, an unclosed `<p>` ends at the next block tag); encodings other than
UTF-8, windows-1252 and UTF-16 (wave 55: their labels fall back to windows-1252), and any decoding
at all on the old entry points (`tokenize`, `page*`: bytes as UTF-8); `<base href>` in the document
(`base_href` gives it, links still resolve against the page's address); the `hidden` attribute;
resolution of internationalised host names.

## What is proved

The build checks all of this (`tools/rbuild build //html/...`).

- `tokenize`: `result ≡ specs.tokenize bytes`, for every input (no `requires`); since wave 55
  `specs.tokenize` is the standard's tokenizer states as a byte machine (`specs/Token.antt`,
  above), and every method of `src/lex.rt` equals its spec function.
- (Wave 55) Character references: `decode` and `decode_refs` equal `specs/Entity.antt`'s
  `decode`/`decode_refs` over the standard's full table of 2231 names (longest match, the
  attribute exception, numeric references with the C1 table): see "Character references".
- (Wave 55) Encodings: every function of `src/encoding.rt` equals its spec; the identity theorems
  `utf8-identity`, `page-identity`, `utf8-not-fe-ff` (`proofs/Encoding.antt`).
- (Wave 55) Head metadata: every function of `src/head.rt` equals its spec (`specs/Head.antt`).
- `decode`, `ascii`, `resolve_url`, `remove_dots`, `transform`, `parts`, `recompose`,
  `link_target`: each equal to its spec. `resolve_url` is the RFC's §5.2.2 algorithm, with
  §5.2.3 `merge` and §5.2.4 `remove_dot_segments` written as in the RFC (`specs/Url.antt`);
  `parts` is Appendix B's regular expression as a split on `:`, `//`, `?`, `#`.
- `to_document`:
  - `value`: `result ≡ specs.to_document base toks`.
  - `normal`: `specs.Normal result`: the document is in `doc`'s normal form, so `doc::print`
    then `doc::parse` gives it back (`doc`'s `round_trip`). Lemma `document-normal`,
    `lemmas/Normal.antt`.
  - `links`: `Each (LinkFrom base toks) result`: every `Link t _` block has `t ≡ link_target
    base h` for some `h` with `HrefIn h toks`, the value of the first `href` of an `a` start tag
    in the tokens. Lemma `document-links`, `lemmas/Links.antt`. Kept unchanged in wave 13 (nav
    uses it); it speaks of link lines only, and `targets` covers the spans. The clause is word
    for word the same in wave 14; `LinkFrom` gained its case for doc's new `Image t _` block (a
    block that did not exist before, so no earlier meaning changed): `t ≡ link_target base h`
    with `SrcIn h toks`, `h` the first `src` of an `img` start tag.
  - `images` (wave 14): `Each (SrcOf base toks) (images result)`: every image of the document
    (doc's `images`, in order) is `link_target base h` for the first `src` `h` of an `<img>`
    start tag of the page (same shape as `targets`). Lemma `document-images` (from
    `document-links` by `images-from`); the builder's step is `img-add` (`lemmas/Blocks.antt`):
    an image block added between blocks keeps the whole invariant `Inv`.
  - `targets` (wave 13): `Each (HrefOf base toks) (links result)`. `links` is doc's own list of
    the document's links, in the order doc numbers them: the spans of text blocks as doc's
    inline machine reads them, and link lines. Every one is `link_target base h` for an href
    `h` of an `<a>` of the page. Because it is stated through doc's machine, it also says that
    no byte of the page breaks out of a span: a target that a page byte ended early or
    extended would not be a link target. Lemma `document-targets`, `lemmas/Links.antt`.
  - `order` (wave 13): `Stut (span_links result) (a_targets base toks)`. `span_links` are the
    targets of the text blocks' spans in order (doc's `(inline [] t).links`); `a_targets` are
    the targets of the page's `<a href>` start tags in order. `Stut xs ys`: `xs` is `ys` with each
    element repeated zero or more times, in consecutive runs (a link shows once per text block
    in which it shows a byte, and not at all if it shows none). Lemma `document-order`.
  - `text`: `doc_words result ≡ hwords (visible toks)`. The document's words, in order, are the
    words of the page's visible text. `visible toks` is defined apart from the builder: the
    bytes (UTF-8 kept) of every `Text` token that is not inside `head` (unless inside `title`),
    with a space for each block tag and `<br>`. Comments and doctypes add nothing, and
    `script`/`style` contents never become tokens. `doc_words` counts the words of headings,
    items, paragraphs and preformatted lines as doc's inline machine shows them (`hwords (inline
    [] t).raw`; a paragraph's lines read as one text, each followed by a space), and not link
    lines, whose labels repeat text already counted. So mark-up adds no word and changes none:
    style marks and spans (targets included) show nothing. Restated in wave 13 only in that
    `visible` reads text as `bytes` (each `% 256`), which changes nothing for the tokenizer's
    tokens (bytes already) and lets the proof treat the builder's marks (from 256) apart.
    A "word" is a maximal run of bytes other than tab, LF, FF, CR and space (`hwords`).
    So nothing is invented, dropped or reordered. Lemma `document-text`.
    **Restated in wave 13 part 4** (the statement `doc_words result ≡ hwords (visible toks)` is
    the same; `visible` changed): `visible` now folds `vstep` over a record `VS` (head, title,
    the bytes, and the same block context `Ctx` as the builder). Old tags are read by the old
    `vis_step`; besides, its bytes hold exactly what the builder adds: the lead (`qlead`: `> `
    per quote level; `li_mark`: indentation, `- ` or `N. `; `dd_mark`) in front of a block's
    first shown text that is not all white space, `rule` for `hr`, `bar` (` | `) before every
    cell after a row's first, `img_label` for an image with alt text, a space for each new
    block of the new tags; and text and tags inside `template`/`noscript` add nothing. The
    reason: the document now has words the page's text does not have, and the theorem says
    which.
    **Restated in wave 14** (statement unchanged; `visible` changed): for an `img` with a `src`
    where text is shown, `vimg_src` adds a space, the `alt` value and a space (the image block's
    words, `doc_words (Image _ x) = hwords x`, are its alt text's); `img_label` is added only for
    an `img` without `src`.

  All five are proved, since part 4, by `lemmas/Blocks.antt`: one invariant `Inv base d p v`
  (the tokens `d` read so far; `AllOk`: links, `Good`, spans and targets; `TextOk` against the
  visible text so far; the same context) kept by every token (`inv-tok`, `inv-fold`). Each
  block element is a composition of steps proved once (`inv-newblk`, `inv-block`, `inv-say`,
  `inv-bold`, `inv-cell`, `inv-img`; `raw-*` for the lead's bytes written with no marks, through
  the automaton's `calm-byte`), and the tags of before go through the old lemmas
  (`old-start-all`, `on-start-text`, …). The `links` clause is word for word as before; nav
  imports the theorems from `Lemmas.Blocks` now.
- `title`: `result ≡ specs.title_of toks` (a three-state fold: before, inside, after the first
  `title` element; then `collapse`).

  How (wave 13): the builder's words hold items, bytes below 256 and marks (256 `*`, 257 `_`,
  258 `` ` ``, 259 `]`, 260 `[`, 261 the space after a target, 512 + b a target byte), and
  `render` writes them as doc text. `lemmas/Marks.antt` defines a five-state automaton over
  items (`astep`: outside a link, inside a label after a byte, reading a target, just after a
  target, refused) and proves (`sim`, `inline-render`) that doc's `ink_step` over `render xs`
  follows it: if the automaton accepts `xs` and ends outside a target, doc shows exactly
  `unmark xs` (the bytes) and collects exactly the automaton's targets; `one-run`: what it accepts
  renders on one line. `lemmas/Flow.antt` shows the builder keeps the current block accepted,
  in state 1 exactly when a span is open or its close is pending (`MOk`, `pend-run`,
  `add-text-mok`), and that the paragraph's lines (with guards) read like the block's items
  (`block-para`, `sp32`).

## Only tested

`src/tests.rt`, `src/pages.rt` and, since wave 55, `src/enttests.rt` (every name of the
reference table), `src/toktests.rt` (373 tokenizer cases), `src/enctests.rt` (771 decoder and
sniffing cases), `src/headtests.rt` (49 head metadata cases): 231 tests,
`tools/rbuild test //html:all`.

- All 42 normal and abnormal examples of RFC 3986 §5.4.
- Eight pages written for the tests (`model/pages/`: an example.com-shaped page, nested lists
  and references, tag soup, a table with a form, `pre`, UTF-8, tokenizer edge cases, and
  `inline.html`: every inline style, nesting, overlapping and unclosed tags, glued and spaced
  styles, mark-up bytes in text, links with `]` and spaces in the href, back-to-back and nested
  links, a link over a `<br>` and into the next paragraph, links with no text, links in `pre`; and `blocks.html`: rules, `template`/`noscript` in head and
  body (with a link across them), nested quotes with styles, links and a rule, `ol` with
  `start` (valid, invalid, 0), lists nested three deep, a stray `li`, `dl`, a table with a
  caption, `th`, empty and blank cells and a link, a quoted list and table, images with and
  without alt text and inside a link; and `images.html` (wave 14): images with and without `src`
  and `alt`, in `head`, a heading, a paragraph, bold text, a list item, a quote, a link, `pre` and
  a `template`, an empty and an absolute `src`, and a text line starting `!> `).
  The test checks that `doc::print(&page(…))` equals the output of `model/model.py`, an
  independent model on Python's `html.parser` and `urljoin`. `model/gen_tests.py` regenerates
  `src/pages.rt`.
- 26 hrefs through `link_target`, compared with `urljoin`. They differ in one case, and the test
  uses the RFC's answer: `urljoin` keeps the dot segments of a reference with a scheme
  (`https://x.org/a/../b`), and RFC 3986 §5.2.2 removes them.
- `inline_styles`, `inline_links`, `link_across_blocks`: printed text and `doc::links` order.
- `blocks_small`: titles, `ol start`, `hr`, a quote, a table with unclosed `th`, a template, an image.

The model avoids the places where `html.parser` differs from this crate by design: references
without `;`, names outside the table, C1 numeric references, unfinished markup at the end of
the input. Since wave 55 the model also reads `title`/`textarea` as RCDATA and `xmp`, `iframe`,
`noembed`, `noframes` raw, as html's tokenizer does (html.parser reads only `script` and `style`
so).

## Not established

- That the spec tokenizer (`specs/Token.antt`) is the HTML standard's tokenizer. It is written
  from the standard's states, and checked against 373 cases (100 worked out by hand) and a
  separate reference tokenizer, but not proved equal to the standard's text, which is prose. Known
  departures: the eleven DOCTYPE states are one (a DOCTYPE token keeps its content as written,
  with no name, public or system identifier and no force-quirks flag); with no tree builder, the
  switch into RCDATA/RAWTEXT/script data/PLAINTEXT goes by the start tag's name alone (also in
  svg/math, and `noscript` as with scripting off), and `<![CDATA[` is always a bogus comment
  (the standard's answer outside foreign content); a script the input ends in is dropped; parse
  errors are not reported.
- That `utf8_ok` is UTF-8's well-formedness (it is the decoder's "no error"; tested against
  Python's strict decoder), and that the label lists are the Encoding standard's (copied by
  hand, not generated: there is no local copy of its table).
- That `ascii`'s table is complete for "obvious equivalents". It is a choice (and since wave 11
  pages do not use it).
- That a page's bytes are valid UTF-8 on the old entry points: they are kept as they come, and
  doc's layout shows ill-formed sequences as U+FFFD (the wave 55 entry points decode them).
- Anything about speed or memory. Work is linear in the page apart from `Vec` copies, but this
  is not proved.
- That link-line labels are the text of their link. Labels are excluded from `text`, and
  `links` speaks only of targets.
- That a link span's label is the link's text (it is in the tests); `order` speaks of targets.
  Link lines of links with no shown text come after their block, so they may come after spans
  of later links in doc's numbering; `order` covers spans only.
- That the lead, numbers, bars and labels land where the README says (in front of the right
  block, the right number): the text theorem says which bytes the visible text holds, in order,
  and that the document shows exactly those words; that they match the HTML's meaning is only
  tested. Likewise `th`/`dt` bold.
- That the page's title is shown anywhere but in the document's first heading: `nav::title_for`
  gives it, but the desktop still titles a browser window by the page's first line (which, for a
  page whose `title` comes first, is that heading).
- That the styles shown are those of the page's tags (tested only; the theorems say mark-up adds
  and drops no word and that spans come from hrefs in order).

## What changed downstream (wave 55)

Every public function keeps its signature and its `ensures`. These spec functions give other
results now:

- `specs.tokenize` (now `specs/Token.antt`; `specs/Lex.antt` re-exports it with `step`, `lstart`,
  `w_style`, `w_script`). dom (`specs/Build.antt`, `specs/Lib.antt`) and nav (`lemmas/Html.antt`)
  use it only as an opaque function, and their proofs go through unchanged. What it gives
  differently is listed under the tokenizer above.
- `specs.decode` and `specs.decode_refs` (the full reference table, the C1 table, the attribute
  exception). `specs.tokenize` uses them, so text and attribute values with references
  outside the old 21 names, or without `;`, decode differently.
- Through `specs.tokenize`: `specs.to_document*`, `page*`, `title_of`, `forms`, `sheet_links`,
  `scripts`, and the rest that read tokens, for pages that hit any of these differences.
- Removed: the old tokenizer's spec functions in `specs/Lex.antt` and the `Refs` machine and
  21-name table in `specs/Entity.antt` (no other crate imported them).

Test outputs that moved: one, html's `pages::page_inline` (`model/pages/inline.html` has `<b>`
inside its `title`, which is now RCDATA, so the first heading reads `# Inline <b>styles</b> and
links`; `model/model.py` was taught RCDATA/RAWTEXT and `src/pages.rt` regenerated). dom, nav,
render and desktop tests pass unchanged (`tools/rbuild test //...`), and so does `make test`
(below).

## Mutation checks (wave 55)

Each was applied, checked, and undone (all caught):

| # | Mutation | Kind | Caught by |
|---|----------|------|-----------|
| M1 | `c1`: 0x80 → U+20AD (code only) | code ≢ spec | `entity-c1` goals |
| M2 | `longest`: `<` → `<=` (code only) | code ≢ spec | `entity-longest` loop goal |
| M3 | `is_rcdata` without `textarea` (code only) | code ≢ spec | `lex-is_rcdata` goals |
| M4 | UTF-8 lower boundary after E0: 0xA0 → 0x80 (code only) | code ≢ spec | `encoding-impl-U8-lead` goals |
| M5 | `dens` ignores the slot width (code only) | code ≢ spec | `head-dens` goals |
| M6 | UTF-8 error does not set `bad` (spec and code) | theorem | `proofs/Encoding.antt` (`lead-ok`/`step-ok` no longer type) |
| M7 | `textarea` not RCDATA (spec and code) | meaning | `toktests::tokens_009` |
| M8 | windows-1252 without the C1 table (spec and code) | meaning | `enctests::w1252_00`, `page_00` |
| M9 | refresh URL: single quotes kept (spec and code) | meaning | `headtests::refresh_contents` |
| M10 | duplicate attributes kept (spec and code) | meaning | `toktests::tokens_003` |

## What dom's tree builder should do next

html now gives the standard's tokens; dom's builder (dom `specs/Build.antt`) is still html's
simple nesting rules (`sy_keep`, `sy_autoclose`, `sy_void`), not the standard's tree
construction. Next, in order of what pages need:

1. The implied `html`, `head` and `body` elements (the "initial", "before html", "before head",
   "in head", "after head" modes): text and body elements before `<body>` open `body`; `meta`,
   `link`, `title`, `style`, `script`, `base` go to `head`; a second `html`/`body` start tag
   merges its attributes.
2. The tokenizer switch driven by the tree builder: then RCDATA/RAWTEXT apply only in HTML
   content (`svg`/`math` `title` and `style` are markup), `noscript` follows the scripting flag,
   and `<![CDATA[` is CDATA in foreign content. This needs html's tokenizer to take the
   builder's "adjusted current node" (a new entry point, e.g. a tokenizer step that takes the
   switch from the caller).
3. "in body": implied end tags (`p` closed by block starts, `li`/`dd`/`dt`/`option` closed by
   their siblings), the list of active formatting elements and the adoption agency algorithm
   (`<b><i></b></i>`), `isindex`/`image` oddities, foster parenting.
4. "in table", "in table body", "in row", "in cell", "in caption", "in column group",
   "in select", "in select in table", "in template", "in frameset", "after body",
   "after after body": the insertion modes it lacks entirely.
5. Quirks mode from the DOCTYPE (needs the DOCTYPE's name and identifiers, which html's single
   DOCTYPE state does not split out yet).

## Wave 62 (tree) addition

`tokenize_sc(bytes)` gives `tokenize`'s tokens with a flag for each: `true` for a start tag written
with `/>` (dom's tree builder needs it for foreign elements). The tokens are `tokenize`'s:
`ScLexer` wraps the same `Lexer` steps and only notes the flag. Proved: `tokenize_sc ≡
specs.tokenize_sc` (`specs/Token.antt`: `scl_step` folds `Lexer`'s step and marks the flag;
invariant `lex-tokenize_sc`). Not proved: that the first list equals `tokenize bytes` (tested by
dom's corpus, whose 402 cases parse through it). No existing signature or `ensures` changed.
