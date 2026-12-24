# html: HTML to documents

A reader's view of web pages. `html` turns the bytes of a page into a `doc::Document`: headings,
paragraphs, list items, preformatted text and link lines. It is not a browser engine. It has no
CSS, no scripts, no images and no forms. A pure crate with no `unsafe` and no axioms, `#![total]`.

## API

```rust
pub fn tokenize(bytes: &[u8]) -> Vec<Token>      // ensures result ≡ specs.tokenize bytes
pub fn decode(text: &[u8]) -> Vec<u8>            // character references; ≡ specs.decode
pub fn ascii(text: &[u8]) -> Vec<u8>             // UTF-8 to ASCII; ≡ specs.ascii
pub fn to_document(toks: &[Token], base: &[u8]) -> Document   // clauses value, normal, links, text
pub fn page(html: &[u8], base: &[u8]) -> Document             // to_document(&tokenize(html), base)
pub fn resolve_url(base: &[u8], r: &[u8]) -> Vec<u8>          // RFC 3986 §5.2; ≡ specs.resolve_url
pub fn link_target(base: &[u8], href: &[u8]) -> Vec<u8>       // ≡ specs.link_target
pub fn parts / recompose / remove_dots / transform           // the steps of RFC 3986 §5.2

pub enum Token { Start(Vec<u8>, Vec<Attr>), End(Vec<u8>), Text(Vec<u8>), Comment(Vec<u8>), Doctype(Vec<u8>) }
pub struct Attr { pub name: Vec<u8>, pub value: Vec<u8> }
```

To show a page: `doc::print(&html::page(bytes, url))`, or lay it out with `doc`'s view.

### The tokenizer (`specs/Lex.antt`)

A byte machine, total on any bytes: no input is an error. Tag and attribute names are
lower-cased. Attribute values may be double-quoted, single-quoted or unquoted, or missing.
Character references are replaced in text and attribute values (`decode`). Comments
(`<!-- -->`), declarations (`<!DOCTYPE …>`, `<!…>`) and bogus comments (`<?…>`, `</ …>`) become
`Comment`/`Doctype` tokens. `script` and `style` contents are dropped up to the matching end tag
(any case). Markup left unfinished at the end of the input is kept as text, except an unfinished
`script`/`style`, which is dropped. A `<` not followed by a letter, `/`, `!` or `?` is text, and `</>` is dropped.

### Character references (`specs/Entity.antt`)

`&#NN;` and `&#xHH;` (0, surrogates and values past U+10FFFF become U+FFFD; huge numbers saturate),
and a table of 21 names: `amp lt gt quot apos nbsp copy reg trade mdash ndash hellip lsquo rsquo
ldquo rdquo laquo raquo middot bull times`. The `;` is required, and a reference longer than 32
bytes, or not in the table, is kept as written.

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
  another kind of doc line (`` ``` ``, `# `, `## `, `- `, `=> `) gets a leading space.
- Since wave 12 (doc's inline mark-up), the bytes doc reads as mark-up in heading, item and
  paragraph text (`\`, `*`, `_`, `` ` ``, `[`, `]`) get a `\` in front (`esc`), so the page's text
  shows as itself, with no styles and no inline links. Preformatted text and link labels hold no
  mark-up and are not escaped.
- `<a href=…>` makes a link line after the block it ends in, labelled with the link's text
  collapsed. Its target is `link_target base href`: tab/LF/CR removed, leading and trailing
  spaces and controls trimmed, resolved against the page's URL by RFC 3986 §5.2 (strict), then
  bytes outside `!`..`~` percent-encoded. An `a` without `href` is ignored. A new `<a>` closes an
  open one.
- Text in `head` is not shown, except in `title`. `head` ends at `</head>` or `<body>`.

### Dropped

CSS and `style` attributes; scripts; images (and their `alt` text); `table` layout (each cell is a
paragraph); forms and their controls (any text inside them shows as text); `iframe`/`object`
content; HTML5's implied end tags and the adoption agency (tag soup is read tag by tag: an
unclosed `<b>` changes nothing, an unclosed `<p>` ends at the next block tag); character encodings
other than UTF-8 and `<meta charset>`; named references outside the table, references without `;`,
and the Windows-1252 mapping of `&#128;`–`&#159;`; `<base href>`; `<noscript>` (shown); the
`hidden` attribute; `textarea`/`title` RCDATA (markup inside `<title>` is parsed as tags);
resolution of internationalised host names.

## What is proved

The build checks all of this (`tools/rbuild build //html/...`).

- `tokenize`: `result ≡ specs.tokenize bytes`, for every input (no `requires`).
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
    in the tokens. Lemma `document-links`, `lemmas/Links.antt`.
  - `text`: `doc_words result ≡ hwords (visible toks)`. The document's words, in order, are the
    words of the page's visible text. `visible toks` is defined apart from the builder: the
    bytes (UTF-8 kept; `ascii` until wave 11) of every `Text` token that is not inside `head` (unless inside `title`), with a space
    for each block tag and `<br>`. Comments and doctypes add nothing, and `script`/`style`
    contents never become tokens. `doc_words` counts the words of headings, items, paragraphs
    and preformatted lines, and not link lines, whose labels repeat text already counted.
    Restated in wave 12, because doc now reads mark-up in text blocks: a heading's,
    subheading's, item's or paragraph's words are those of the bytes doc's inline machine shows
    (`hwords (inline [] t).raw`; a paragraph's lines read as one text, each followed by a space,
    as doc reads them), not of its stored bytes, which hold escapes. The lemmas `esc-ink`,
    `para-ink` (`lemmas/Text.antt`) show that escaped text read by doc's machine stays outside
    links and styles and shows exactly the unescaped bytes.
    A "word" is a maximal run of bytes other than tab, LF, FF, CR and space (`hwords`).
    So nothing is invented, dropped or reordered, and an empty document cannot satisfy it for a
    page with visible text. Lemma `document-text`, `lemmas/Text.antt`.

## Only tested

`src/tests.rt` and `src/pages.rt` (38 tests, `tools/rbuild test //html:all`).

- All 42 normal and abnormal examples of RFC 3986 §5.4.
- Seven pages written for the tests (`model/pages/`: an example.com-shaped page, nested lists
  and references, tag soup, a table with a form, `pre`, UTF-8, tokenizer edge cases). The test
  checks that `doc::print(&page(…))` equals the output of `model/model.py`, an independent
  model on Python's `html.parser` and `urljoin`. `model/gen_tests.py` regenerates `src/pages.rt`.
- 26 hrefs through `link_target`, compared with `urljoin`. They differ in one case, and the test
  uses the RFC's answer: `urljoin` keeps the dot segments of a reference with a scheme
  (`https://x.org/a/../b`), and RFC 3986 §5.2.2 removes them.

The model avoids the places where `html.parser` differs from this crate by design: references
without `;`, names outside the table, C1 numeric references, unfinished markup at the end of
the input.

## Not established

- That the spec tokenizer agrees with the HTML standard's tokenizer. It is simpler, and the
  tests compare it with `html.parser` on the pages above only.
- That `ascii`'s table is complete for "obvious equivalents". It is a choice (and since wave 11
  pages do not use it).
- That a page's bytes are valid UTF-8: they are kept as they come, and doc's layout shows
  ill-formed sequences as U+FFFD.
- Anything about speed or memory. Work is linear in the page apart from `Vec` copies, but this
  is not proved.
- That link labels are the text of their link. Labels are excluded from `text`, and `links`
  speaks only of targets.
- Wave 12 ("rich", `docs/STAGE5.md`) is **not done** for this crate beyond escaping. The
  converter still writes links as link lines and treats b/strong/i/em/code, the block elements
  (h1..h6, lists, blockquote, hr, dl, tables, img) and the page title as before. The planned design:
  builder words become marked words (bytes < 256; marks 256 `*`, 257 `_`, 258 `` ` ``, 259 `]`,
  260 `[`, 261 the space after a target, 512 + b a target byte), marks put lazily in front of the
  next byte of the page (so no span is empty and styles never cross a block), special bytes
  escaped by `render`, `]` added to the bytes `pct` encodes; the text theorem read through
  doc's `(inline [] t).raw`, and `LinkFrom` over `(inline [] t).links` for text blocks. The
  proof's core is a simulation of doc's `ink_step` over `render` by a four-state automaton
  (outside a link, reading a target, just after a target, inside a label).
