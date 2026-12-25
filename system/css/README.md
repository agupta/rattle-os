# css: style sheets

A pure crate for CSS: it reads a style sheet's bytes into rules (`parse`, total), reads a style
attribute (`parse_declarations`), matches selectors against an element and its ancestors
(`matches`, `specificity`), runs the cascade for the properties a page here can show
(`computed`), and prints a sheet as text that reads back to the same sheet (`print`). It depends
only on `std`. No I/O. The crate is `#![total]`: every function ends on every input and cannot
panic; every index is proved in bounds. No `unsafe`, axioms or unproved items.

`tools/rbuild build //css/...` proves everything.
`tools/rbuild test //css:all` runs 22 tests: 12 written by hand (`src/tests.rt`) and 10 generated
from the Python model (`src/model_tests.rt`, about 590 assertions).

No reference CSS engine is installed on this machine, and none was used. The cross-check is
`model/css_model.py`, a Python model written from `specs/`, function by function; it is as good
as the reading of the specs it was written from, and shares their choices.

## API

```rattle
pub fn parse(bytes: &[u8]) -> Sheet                     // total; never panics
pub fn parse_declarations(bytes: &[u8]) -> Vec<Decl>    // a style attribute's declarations
pub fn matches(sel: &Selector, path: &[El]) -> bool     // path[0] is the element, then its parent, ...
pub fn specificity(sel: &Selector) -> u32               // a * 2^20 + b * 2^10 + c, each count at most 1023
pub fn computed(sheets: &[Sheet], path: &[El], inline: &[Decl], parent: &Style) -> Style
pub fn computed_o(ua: &[Sheet], au: &[Sheet], path: &[El], inline: &[Decl], parent: &Style) -> Style
                                                        // (wave 27) two origins: user agent, page
pub fn computed_ua(sheets: &[Sheet], path: &[El], inline: &[Decl], parent: &Style) -> Style
                                                        // computed_o (sheets[..1]) (sheets[1..])
pub fn initial() -> Style                               // the root's parent: every initial value
pub fn print(sheet: &Sheet) -> Vec<u8>

pub struct El { pub tag, pub id: Vec<u8>, pub classes: Vec<Vec<u8>>, pub attrs: Vec<Attr>, pub index: usize }
pub struct Attr { pub name, pub value: Vec<u8> }
pub struct Sheet { pub rules: Vec<Rule> }
pub struct Rule { pub selectors: Vec<Selector>, pub decls: Vec<Decl> }
pub struct Selector { pub parts: Vec<Part> }           // compounds, left to right
pub struct Part { pub comb: u8, pub simples: Vec<Simple> }  // comb: 0 first, 1 descendant, 2 child
pub enum Simple { Tag(n), Universal, Class(n), Id(n), HasAttr(n), AttrIs(n, v), AttrIncludes(n, v),
                  Link, FirstChild, Never }
pub struct Decl { pub prop: u8, pub kind: u8, pub value: u32, pub important: bool }
pub struct Style { pub color, background, weight, italic, decoration, lines, align, display,
                   white_space, margin_left, padding_left, size: u32 }
pub const P_COLOR .. P_SIZE: u8                         // 0 ..= 10, the properties of Decl
pub const MAX_RULES: usize = 10000; pub const MAX_DECLS: usize = 100;
```

`El`: tag and attribute names in lower case (html's tokenizer gives them so); `index` is the
element's position among its parent's element children, 0 for the first. Class, id and attribute
values are compared exactly (as in a no-quirks document). The caller computes styles from the
root down: `computed(sheets, &path[k..], inline_k, &parent_style)` with `initial()` for the root.

### The declarations and the style

| prop | property | value (`kind` 0) | inherited | initial |
|---|---|---|---|---|
| 0 | color | 0xAARRGGBB: 0 for `transparent`, else alpha 0xFF | yes | 0xFF000000 |
| 1 | background-color | the same | no | 0 (transparent) |
| 2 | font-weight | 100, 200, ..., 900 (`normal` 400, `bold` 700) | yes | 400 |
| 3 | font-style | 0 normal, 1 italic, 2 oblique (`Style.italic`) | yes | 0 |
| 4 | text-decoration (line) | bits: 1 underline, 2 overline, 4 line-through | no | 0 |
| 5 | text-align | 0 left/start, 1 right/end, 2 center, 3 justify | yes | 0 |
| 6 | display | 0 inline, 1 block, 2 list-item, 3 none | no | 0 |
| 7 | white-space | 0 normal (nowrap, pre-line), 1 pre (pre-wrap, break-spaces) | yes | 0 |
| 8 | margin-left | pixels, 0 to 9999 | no | 0 |
| 9 | padding-left | pixels, 0 to 9999 | no | 0 |
| 10 | font-size | size class 0 xx-small .. 3 medium .. 7 xxx-large; 8 smaller, 9 larger | yes | 3 |

`kind` 1 is `inherit`, 2 `initial` (`unset` reads as one of them). `Style.lines` is the
decoration lines in effect: the parent's `lines` with the element's own `decoration` added (CSS
Text Decoration 3, 2: decorations propagate to descendants). `Style.decoration` is the element's
own value.

Values read (`specs/Value.antt`): colours `#rgb`, `#rrggbb`, `rgb(r, g, b)` and `rgb(r g b)` with
integers (clamped to 255) or percentages, `transparent`, and 20 names (CSS2.1's 17 plus grey,
magenta, cyan; not all 148: the others are dropped as invalid). Lengths: `px`, `em`/`rem` (as
16px), `pt`, and unitless 0; a negative margin reads as 0, a negative padding is invalid.
`font-size`: keywords; lengths to the nearest class (thresholds 9, 11, 14, 17, 21, 28, 40 px);
`em` and `%` relative: at least 1.2em/120% is `larger`, at most 0.85em/85% `smaller`, else
`inherit`. display: flex, grid, table, flow-root read as block; inline-block, inline-flex,
inline-grid, inline-table, contents as inline; anything else is invalid. Shorthands: `background`
(its one colour, else transparent; other words are not checked), `margin` and `padding` (the left
of 1 to 4 lengths), `font` (style, weight, size; small-caps and `normal` skipped; the family must
follow; system fonts are dropped).

### What doc can show (for the wave that maps `Style` onto doc)

doc already shows: bold (`weight >= 600`), italic (`italic != 0`), links (underlined by doc
itself), code/pre (`white_space == 1` maps onto pre), and block kinds heading, paragraph, item,
pre (`display`: block, list-item; `display == 3` can drop the element; font-size classes 5 to 7
could map onto heading levels).

doc needs changes for: `color` and `background`, decoration lines other than the link underline
(`lines`, overline, line-through), `align`, `margin_left`/`padding_left` as an indent, and
font-size beyond the heading levels (`size` 0 to 4).

## Proved

Each public function's `ensures` says the result equals a spec function, and each private
function mirrors one spec function (`ensures { result ≡ specs.f … }`):

- `parse`: `result.rules ≡ specs.parse bytes.now` (`specs/Sheet.antt`; the reader `step`,
  `finish`, with `specs/Select.antt` `selectors` for preludes and `specs/Value.antt` `decl_of` for
  declarations). `parse_declarations`: `result ≡ specs.parse_declarations bytes.now`.
  Totality and no panics: `#![total]` (every loop has a measure, every index is proved in range,
  no arithmetic overflows). The bounds are in the spec: `add_rule` keeps at most `MAX_RULES`
  rules, `rule_of` at most `MAX_DECLS` declarations, `at_open` at most 1000 nested kept @media
  blocks; numbers saturate (`digit_in` at 99999, lengths at 9999 px).
- `matches`: `result ≡ specs.matches sel.now path.now` (`specs/Match.antt`: `sel_k` reads the
  compounds right to left; `any_tail` is the descendant combinator). `specificity`: `result ≡
  specs.specificity sel.now` and `result < 2^30`. `rule_match` (the specificity of the most
  specific matching selector of a list, Selectors 4, 17): `≡ specs.rule_match`.
- `computed`: `result ≡ specs.computed sheets.now path.now inline.now parent.now`
  (`specs/Cascade.antt`); `initial`: `≡ specs.initial`. In the spec each declaration is offered in
  order of appearance with rank `important * 2^31 + in-style-attribute * 2^30 + specificity` and
  replaces the winner so far if that winner's rank is at most its own, so the winner is the last
  of greatest rank. Theorems in `proofs/Cascade.antt` that this is the maximum:
  `wins-inline` (every declaration of the style attribute) and `wins-rule` (every declaration of
  every rule of every sheet whose selector list matches, at the specificity `rule_match` gives)
  is outranked or equalled by the final winner for its property, which is set (`has_at`). Their
  steps: `offer-le`, `offer-has`, `fold-has`, `rule-le`, `sheet-le`.
- `print`: `result ≡ specs.print sheet.now` (`specs/Print.antt`).
- (Wave 27, additions) `computed_o`: `result ≡ specs.computed_o ua.now au.now path.now
  inline.now parent.now`; `computed_ua`: `≡ specs.computed_ua` (the first sheet the user agent's,
  the rest the page's). In the spec (`pick_o`, `picks`, `wins_o`) each property's winner is
  found in each origin with `wins` (the user agent's without the style attribute), and the user
  agent's winner counts only if it is important (rank from 2^31) or the page declares nothing
  for the property (Cascading 4, 6.2: origin before specificity). So a page rule of any
  specificity beats every normal user agent declaration. `computed`, `wins` and their theorems
  are unchanged; the maximality theorems hold within each origin by `wins-rule`/`wins-inline`
  applied to each `wins` call (not restated as a combined theorem).

## Tested only

- **The round trip `parse(print(s)) ≡ s` is tested, not proved.** The brief asked for it for
  every sheet `parse` can return. It holds on: every generated sheet in `src/model_tests.rt` (160
  sheets, checked by `round_trips`, which compares the sheets field by field); the hand cases in
  `print_examples`; and, in the model, on 20000 grammar-generated sheets
  (`model/gen_tests.py --check 20000`) and 100000 byte-level fuzzed inputs. A proof would go
  through the reader states for `print`'s output (a well-formedness predicate on what `parse`
  returns: names that are identifiers in lower case where parse lowers them, attribute values
  without '\\', line feed or both quotes, values in the ranges of the table above; then the
  reader, selector and value machines on printed text); it was not written.
- Agreement with the Python model: `print(parse(text))` for 160 generated sheets (comments,
  strings, nested blocks, @media, @import, CDO/CDC, cut-off input, invalid selectors and values);
  40 style attributes; `matches` and `specificity` of 200 generated selectors against 36
  generated paths; 30 computed styles down generated paths. The model shares the specs' reading
  of the standards, so this checks the code and the specs agree with a second implementation
  of the same reading, not with the standards.
- Origins (`src/tests.rt` `origins`): `* {…}` of the page beats `b#x.k {…}` of the user agent; an
  important user agent declaration beats an important page one; with nothing from the page the
  user agent's counts; `computed` on the same list lets the more specific rule win.
- Hand cases from the standards' examples (`src/tests.rt`): Selectors 4 section 17's
  specificity examples, child and descendant combinators, attribute selectors, `:link`,
  `:first-child`, unsupported pseudo-classes, the cascade's order (importance, style attribute,
  specificity, order of appearance), inheritance, `inherit`, `initial`, `unset`, `smaller`,
  `larger`, shorthands, error recovery.

## Not established, and differences from the standards

- Not compared with any browser or reference engine (none is installed).
- Origins: only two (user agent, author); no user origin, no cascade layers. An important page
  declaration does not beat an important user agent one (Cascading 4 reverses importance across
  origins only for the user origin's sake; for user agent vs author, user agent important wins,
  which is what `pick_o` does).
- Comments are removed rather than replaced by white space (so `a/**/b` reads as `ab`).
- CSS nesting is not supported: a block inside a declaration block is skipped as part of the
  declaration it is in.
- An invalid selector in a list becomes `:never` and the rest of the list counts (the brief's
  choice; Selectors 4 would drop the whole rule for a syntax error outside forgiving lists).
  Escapes in selectors make the selector invalid.
- @media: media features are not evaluated (a condition in parentheses holds); `not` queries
  and media types other than `screen` and `all` do not apply. Other at-rules are skipped whole.
- 20 named colours, not 148; no `rgba`, `hsl`, `currentcolor` or 4/8-digit hex.
- `bolder`/`lighter` are invalid. `em` font sizes are approximate (one class up or down).
- text-decoration: style and colour words are accepted and ignored; `blink` is invalid.
- Declarations past `MAX_DECLS` in one rule and rules past `MAX_RULES` are dropped.
- The style of an element whose ancestor has `display: none` is computed as usual; the caller
  decides not to show it.

## Layout

`src/`: `bytes.rt` (byte helpers), `value.rt` (declaration values), `select.rt` (selector lists),
`sheet.rt` (the reader), `matching.rt`, `cascade.rt`, `print.rt`, `tests.rt`, `model_tests.rt`
(generated). `specs/`: one module per source file, plus `Words.antt` (the keywords as bytes).
`proofs/`: loop invariants (`Invariants.antt`), the lemmas the default tactic uses, and
`Cascade.antt` (the maximum theorems). `model/`: `css_model.py` and `gen_tests.py`
(`python3 model/gen_tests.py` rewrites `src/model_tests.rt`).
