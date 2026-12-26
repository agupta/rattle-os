# css: style sheets

A pure crate for CSS: it reads a style sheet's bytes into rules (`parse`, `parse_w`, total), lists
its `@import` addresses (`imports`), reads a style attribute (`parse_declarations`), matches
selectors against an element, its ancestors and (wave 37) its siblings (`matches`, `matches_k`,
`specificity`), runs the cascade for the properties a page here can show (`computed`,
`computed_ua`, `computed_k`), gives a pseudo-element's generated text (`content_k`), and prints a
sheet as text that reads back to the same sheet (`print`). It depends only on `std`. No I/O. The
crate is `#![total]`: every function ends on every input and cannot panic; every index is proved
in bounds. No `unsafe`, axioms or unproved items.

`tools/rbuild build //css/...` proves everything.
`tools/rbuild test //css:all` runs the hand-written tests (`src/tests.rt`) and the tests
generated from the Python model (`src/model_tests.rt`, about 1200 assertions, and since wave 46
64 box cases down random paths: 32 with random user agent and page sheets and style attributes
and 16 after `ua_box()`, each comparing every `BoxStyle` field, and 16 `to_boxes` cases after
`ua_box()` comparing every `boxes::Style` field).

No reference CSS engine is installed on this machine, and none was used. The cross-check is
`model/css_model.py`, a Python model written from `specs/`, function by function; it is as good
as the reading of the specs it was written from, and shares their choices.

## API

```rattle
pub fn parse(bytes: &[u8]) -> Sheet                     // total; = parse_w(bytes, COLUMN_PX)
pub fn parse_w(bytes: &[u8], width: u32) -> Sheet       // (wave 37) @media against a column `width` CSS px wide
pub const COLUMN_PX: u32 = 1008;                        // 126 cells of 8 px: the browser's text column
pub fn imports(bytes: &[u8]) -> Vec<Vec<u8>>            // (wave 37) @import addresses, in order; not fetched
pub fn parse_declarations(bytes: &[u8]) -> Vec<Decl>    // a style attribute's declarations
pub fn matches(sel: &Selector, path: &[El]) -> bool     // path[0] is the element, then its parent, ...
pub fn matches_k(sel: &Selector, path: &[El], kin: &[Kin]) -> bool   // (wave 37) with siblings
pub fn matches_e(sel: &Selector, path: &[El], kin: &[Kin], e: u8) -> bool  // ::before (1), ::after (2)
pub fn specificity(sel: &Selector) -> u32               // a * 2^20 + b * 2^10 + c, each count at most 1023
pub fn computed(sheets: &[Sheet], path: &[El], inline: &[Decl], parent: &Style) -> Style
pub fn computed_o(ua: &[Sheet], au: &[Sheet], path: &[El], inline: &[Decl], parent: &Style) -> Style
pub fn computed_ua(sheets: &[Sheet], path: &[El], inline: &[Decl], parent: &Style) -> Style
pub fn computed_k(sheets: &[Sheet], path: &[El], kin: &[Kin], inline: &[Decl], parent: &Style) -> Style
pub fn content_k(sheets: &[Sheet], path: &[El], kin: &[Kin], e: u8) -> Option<Vec<u8>>
// (wave 42) custom properties per element: sheets and style attributes read in per-element mode
pub fn parse_vw(bytes: &[u8], width: u32) -> Sheet       // custom properties and var() kept for the cascade
pub fn parse_v(bytes: &[u8]) -> Sheet                   // = parse_vw(bytes, COLUMN_PX)
pub fn parse_inline_v(bytes: &[u8]) -> (Vec<Decl>, Vec<Vec<u8>>)  // a style attribute's declarations and texts
pub fn env_k(sheets: &[Sheet], path: &[El], kin: &[Kin], its: &[Vec<u8>], inline: &[Decl], penv: &[Var]) -> Vec<Var>
pub fn computed_v(sheets: &[Sheet], path: &[El], kin: &[Kin], its: &[Vec<u8>], inline: &[Decl], parent: &Style, env: &[Var]) -> Style
pub fn content_v(sheets: &[Sheet], path: &[El], kin: &[Kin], e: u8, env: &[Var]) -> Option<Vec<u8>>
pub struct Var { pub name: Vec<u8>, pub value: Vec<u8> }  // a custom property; the last binding of a name counts
pub fn initial() -> Style                               // the root's parent: every initial value
pub fn print(sheet: &Sheet) -> Vec<u8>

pub struct El { pub tag, pub id: Vec<u8>, pub classes: Vec<Vec<u8>>, pub attrs: Vec<Attr>, pub index: usize }
pub struct Attr { pub name, pub value: Vec<u8> }
pub struct Kin { pub before: Vec<El>, pub count: usize } // siblings before (nearest first), parent's child count
pub struct Sheet { pub rules: Vec<Rule> }
pub struct Rule { pub selectors: Vec<Selector>, pub decls: Vec<Decl>, pub texts: Vec<Vec<u8>> }
pub struct Selector { pub parts: Vec<Part>, pub elt: u8 }  // elt: 0 the element, 1 ::before, 2 ::after
pub struct Part { pub comb: u8, pub simples: Vec<Simple>, pub nots: Vec<Vec<Vec<Simple>>> }
                    // comb: 0 first, 1 descendant, 2 child, 3 next sibling (+), 4 later sibling (~)
pub enum Simple { Tag(n), Universal, Class(n), Id(n), HasAttr(n), AttrIs(n, v), AttrIncludes(n, v),
                  AttrPrefix(n, v), AttrSuffix(n, v), AttrSub(n, v), AttrDash(n, v), Link, FirstChild,
                  LastChild, OnlyChild, Root, Checked, Disabled, Nth(a_neg, a, b_neg, b),
                  NthLast(a_neg, a, b_neg, b) /* wave 42 */, Never }
pub struct Decl { pub prop: u8, pub kind: u8, pub value: u32, pub important: bool }
pub struct Style { pub color, background, weight, italic, decoration, lines, align, display,
                   white_space, margin_left, padding_left, size, transform, visibility, list_style,
                   margin_top, margin_bottom: u32 }
pub const MAX_RULES: usize = 10000; pub const MAX_DECLS: usize = 100;
```

`El`: tag and attribute names in lower case (html's tokenizer gives them so); `index` is the
element's position among its parent's element children, 0 for the first. Class, id and attribute
values are compared exactly (as in a no-quirks document). The caller computes styles from the
root down: `computed_ua(sheets, &path[k..], inline_k, &parent_style)` with `initial()` (html: with
colour 1) for the root. `matches`/`computed`/`computed_ua` are the `_k` forms with no kin: then
`+`, `~`, `:last-child` and `:only-child` never match (html passes no kin yet; see "Later").

(Wave 42) Custom properties per element. Read the sheets with `parse_v`/`parse_vw` and each
style attribute with `parse_inline_v`; then, from the root down, the element's custom
properties `env = env_k(sheets, path, kin, its, inline, &parent_env)` (an empty `parent_env` at
the root) and its style `computed_v(sheets, path, kin, its, inline, &parent_style, &env)`, its
generated content `content_v(sheets, path, kin, e, &env)`. In this mode a rule keeps a custom
property `--x: v` as declaration 21 (texts i, i+1: name and value) and a declaration whose value
has `var(` as kind 4 for each property its name gives (texts i, i+1: name and value as written),
both resolved per element: `env_k` takes, for each name, the winning custom property declaration
(rank as for other declarations), substitutes var() in it against the element's own declared
values over its parent's (at most 8 levels deep), and drops a name whose substitution fails (a
cycle, an unbound name without fallback): such a name is unbound on the element (invalid at
computed-value time), so a var() of it takes its fallback. Names the element does not declare
keep the parent's value (custom properties inherit). A pending declaration that wins is read with
var()s substituted against `env`; if that fails or is invalid for the property, it is `unset`.
In `content`, a var() is substituted, then the value read as `content` (the empty text if that
fails). The wave 37 forms (`parse`, `parse_w`, `parse_declarations`, `computed_k`, ...) are
unchanged: variables of `:root`/`html` only, substituted as the sheet is read.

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
| 7 | white-space | 0 normal, 1 pre, 2 nowrap, 3 pre-wrap (break-spaces), 4 pre-line (wave 37) | yes | 0 |
| 8 | margin-left | pixels, 0 to 9999 | no | 0 |
| 9 | padding-left | pixels, 0 to 9999 | no | 0 |
| 10 | font-size | size class 0 xx-small .. 3 medium .. 7 xxx-large; 8 smaller, 9 larger | yes | 3 |
| 15 | text-transform (wave 37) | 0 none, 1 uppercase, 2 lowercase, 3 capitalize | yes | 0 |
| 16 | visibility | 0 visible, 1 hidden (collapse) | yes | 0 |
| 17 | list-style-type (and `list-style`) | 0 disc (circle, square), 1 numbered (decimal, roman, alpha, ...), 2 none | yes | 0 |
| 18 | margin-top (and `margin`) | pixels, 0 to 9999 | no | 0 |
| 19 | margin-bottom (and `margin`) | pixels, 0 to 9999 | no | 0 |
| 20 | content (rule blocks only) | the index of its text in `Rule.texts` (strings, `none`/`normal` as no text) | - | - |

Kind 3 (wave 37) is `currentcolor` (the element's own `color`; for `color` itself, the parent's).

`kind` 1 is `inherit`, 2 `initial` (`unset` reads as one of them). `Style.lines` is the
decoration lines in effect: the parent's `lines` with the element's own `decoration` added (CSS
Text Decoration 3, 2: decorations propagate to descendants). `Style.decoration` is the element's
own value.

Values read (`specs/Value.antt`): colours `#rgb`, `#rgba`, `#rrggbb`, `#rrggbbaa` (wave 37),
`rgb()`/`rgba()`/`hsl()`/`hsla()` with commas or spaces and an optional alpha (`/ a`, a number or
a percentage), the 148 named colours of CSS Color 4 (`specs/Named.antt`, generated from
`model/colours.py`), `transparent` and `currentcolor`. A colour with alpha below 1 is composited
over doc's page background 0x101418 when it is read (`over`, `mixc`: `(c * a + p * (255 - a) +
127) / 255` per channel, exact integers; `hsl` by the CSS Color 4 algorithm in integer
arithmetic, `hsl_rgb`). Lengths: `px`, `em`/`rem` (as 16px), `pt`, and unitless 0; a negative
margin reads as 0, a negative padding is invalid. `inherit`, `initial`, `unset` for every
property; `!important`. `font-size`: keywords; lengths to the nearest class (thresholds 9, 11,
14, 17, 21, 28, 40 px); `em` and `%` relative: at least 1.2em/120% is `larger`, at most
0.85em/85% `smaller`, else `inherit`. display: flex, grid, table, flow-root read as block;
inline-block, inline-flex, inline-grid, inline-table, contents as inline. Shorthands:
`background`, `margin` (left, top, bottom), `padding` (left), `font`, `list-style`.

Custom properties (wave 37, `specs/Sheet.antt` `sub`): a custom property (`--name: value`)
declared in a rule whose prelude is `:root` or `html` is a global variable for the rest of the
sheet; every declaration's `var(--name)` / `var(--name, fallback)` is replaced when the
declaration is read, at most `var_depth` (8) levels deep; a cycle, an unbound name without
fallback, or a var( never closed makes the declaration `unset`.

Selectors (wave 37, `specs/Select.antt`, `specs/Match.antt`): type, `*`, class, id; `[a]`,
`[a=v]`, `[a~=v]`, `[a^=v]`, `[a$=v]`, `[a*=v]`, `[a|=v]` (quoted or not); `:not(list)` of
compound selectors; `:first-child`, `:last-child`, `:only-child`, `:nth-child(an+b)` (and `odd`,
`even`), (wave 42) `:nth-last-child(an+b)` (the position counted from the parent's last child,
`count - index`; like `:last-child` it needs the kin's count and matches nothing when it is 0);
`:root`; `:link`; `:checked` (an `input` with `checked`, an `option` with `selected`);
`:disabled` (the `disabled` attribute on a form control); descendant, `>`, `+`, `~`; selector
lists; `::before`/`::after` (and `:before`/`:after`) last. `:hover`, `:focus`, `:visited`,
`:active` and every other pseudo-class parse and never match.

At-rules (wave 37): `@media` query lists (Media Queries 4): `screen`, `all`, `only`, `not`,
`and`, conditions `min-width`, `max-width`, `width` (px, em, rem, pt) compared with the text
column (`parse_w`'s width; `parse`: 1008 px), `prefers-color-scheme: dark` true (`light` false),
`color` true; `print`, other types and other features false. `@import "x"` / `@import url(x)`
before any rule: listed by `imports`. Any other at-rule is skipped with brace matching.

### What doc can show (for the wave that maps `Style` onto doc)

doc already shows: bold (`weight >= 600`), italic (`italic != 0`), links (underlined by doc
itself), code/pre (`white_space == 1` maps onto pre), and block kinds heading, paragraph, item,
pre (`display`: block, list-item; `display == 3` can drop the element; font-size classes 5 to 7
could map onto heading levels).

doc needs changes for: `color` and `background`, decoration lines other than the link underline
(`lines`, overline, line-through), `align`, `margin_left`/`padding_left` as an indent, and
font-size beyond the heading levels (`size` 0 to 4).

## Box layout (wave 46)

The box properties, for `boxes`, are read only in **box mode**: `parse_bw` and `parse_inline_b`
are `parse_vw` and `parse_inline_v` (per-element custom properties, wave 42) with the reader's
flag `bx` set. In box mode each declaration is read by `decl_b = decl_of ++ box_of`, so it gives
the old declarations (props 0..21, as before) and then the box ones (props 32..78); every other
reader, and every old result, is unchanged (`decl_x false = decl_of`).

```rattle
pub fn parse_bw(bytes: &[u8], width: u32) -> Sheet               // box mode, @media at `width`
pub fn parse_inline_b(bytes: &[u8]) -> (Vec<Decl>, Vec<Vec<u8>>) // a style attribute, box mode
pub fn initial_box(vw: u32, vh: u32) -> BoxStyle                 // the root's parent; viewport in px
pub fn ua_box() -> Sheet                                         // the user agent's box sheet
pub fn ua_box_text() -> Vec<u8>                                  // its text
pub fn to_boxes(b: &BoxStyle, list_number: u32) -> boxes::Style  // the plain data boxes lays out
pub fn computed_box(sheets: &[Sheet], path: &[El], kin: &[Kin], its: &[Vec<u8>], inline: &[Decl],
                    parent: &BoxStyle, env: &[Var]) -> BoxStyle  // sheets[0] the user agent's
pub struct Len { pub kind: u32, pub neg: bool, pub v: u32 }      // 0 auto, 1 px, 2 %, 7 none, 8 number,
                                                                 // 9 normal, 10 integer, 13 keyword
pub struct BoxStyle { pub base: Style, pub display: u32, pub width: Len, ... }   // src/lib.rt
```

From a page to `boxes` input, per element, root first: `env = env_k(sheets, path, kin, its, d,
parent_env)` and `b = computed_box(sheets, path, kin, its, d, &parent_box, &env)`, where
`sheets = [ua_box(), parse_bw(page sheet, w), ...]`, `(d, its) = parse_inline_b(style
attribute)` and `parent_box` is the parent's `b` (`initial_box(vw, vh)` for the root); then
`boxes::Item::Open(to_boxes(&b, n))` with `n` the item's number in its `<ol>` (counted by the
walk). Elements with `b.display == 3` (none) are skipped with their subtree by the caller.

Values (`specs/BoxVal.antt`). A declared length is `neg << 31 | kind << 24 | magnitude`, the
magnitude in hundredths (two fraction digits read, more ignored; saturating at 99999.99).
Units: px, em, rem, %, vw, vh; pt, pc, in, cm, mm, Q converted to px; ex and ch are 0.5em; a
unitless 0 is 0px. Properties: width, height, min-/max-width, min-/max-height (auto, none for
max; no negatives), margin-* (auto, negatives), padding-* (no negatives), border-*-width (thin
1px, medium 3px, thick 5px; no %), border-*-style (none hidden solid dotted dashed double groove
ridge inset outset), border-*-color (a colour or currentcolor), box-sizing, display (21 values,
`BoxStyle.display`), with the shorthands margin, padding, border-width, -style, -color (1 to 4
values), border and border-top/right/bottom/left (a width, style and colour in any order, each at
most once; missing parts reset to medium, none, currentcolor). `inherit`, `initial`, `unset` and
var() as for the old properties.

Fonts (item 2): `font-size` (props 59; the old prop 10 as before) in every unit above and the
keywords xx-small 9.6px, x-small 12px, small 14.22px, medium 16px, large 19.2px, x-large 24px,
xx-large 32px, xxx-large 48px, larger, smaller; `line-height` (60: normal, a number, a length,
a %); `font-family` (61: the class of the first family in the list that is generic or known,
quotes dropped: 0 none known, 1 serif, 2 sans-serif, 3 monospace, 4 cursive, 5 fantasy; known:
the generics, system-ui, ui-*, Times, Georgia, Garamond, Cambria, Palatino, Arial, Helvetica,
Verdana, Tahoma, Segoe, Roboto, -apple-system, BlinkMacSystemFont, Courier, Consolas, Menlo,
Monaco); `font` (`[style variant weight] size[/line-height] family...`, setting all three; the
old 2, 3, 10 as before). All three are inherited.

Other properties (item 5), read and computed, not used by `to_boxes`: `text-indent` (62,
inherited; a length or %, signed), `vertical-align` (63; baseline, sub, super, text-top,
text-bottom, middle, top, bottom as kind 13 with the keyword's code, or a signed length or %),
`overflow` (64; one value: visible, hidden, auto, scroll, clip), `float` (65; none, left,
right), `clear` (66; none, left, right, both), `position` (67; static, relative, absolute,
fixed, sticky) with `top`, `right`, `bottom`, `left` (68–71; auto, signed lengths, %),
`z-index` (72; auto or an integer, kind 10), `opacity` (73; a number or %, in hundredths clamped
to 0..100), `border-*-radius` (74–77; one non-negative length or % each) and the
`border-radius` shorthand (1 to 4 values, as margin; the `/` form is not read). `cursor` is
recognised and gives no declaration. The `background` shorthand's colour and the `list-style`
shorthand are the old props 1 and 17 (unchanged).

Computed values (`specs/BoxCascade.antt`, `resolve_bx`): lengths in hundredths of a px (em of the
element's font size, rem of the root's, vw/vh of `initial_box`'s viewport; % kept as %); a border
width is 0 when its style is none or hidden; a border colour defaults to the element's `color`.
Font size (`bfs`): px as is; % and em of the parent's size; rem of the root's (16px for the root
itself); vw, vh; larger and smaller the parent's times 6/5 and 5/6. line-height: % of the
element's own font size in px; em in px; a number kept as a number (and inherited as one).
Only the font properties and text-indent are inherited; a computed value is inherited as
computed (an em text-indent in px of the element it was declared on).

User agent sheet (item 3): `ua_box()` is `parse_bw(ua_box_text(), 1008)`, the text in
`model/ua_box.css` (spec `specs/BoxUa.antt`, both written by `model/gen_ua.py`): HTML's
rendering defaults (WHATWG HTML 15.3) that the properties here can say — display block, none
(`head`, `script`, `style`, `[hidden]`, `dialog:not([open])` ...), list-item, table and its
parts, inline-block form controls; body margin 8px; p, blockquote, figure, pre, lists 1em
vertical margins (0 for nested lists); blockquote and figure 40px side margins, dd 40px left;
ol, ul, menu, dir padding-left 40px; h1–h6 font sizes 2, 1.5, 1.17, 1, 0.83, 0.67em with their
margins, bold; b, strong, th bold; i, em, cite, var, dfn, address italic; pre, code, kbd, samp,
tt monospace; pre white-space pre; small, sub, sup smaller, big larger; u, ins underline, s,
strike, del line-through; center and th centred; `a:link` blue and underlined; mark yellow; hr
gray 1px inset border with margin 0.5em auto; fieldset 2px groove. It is a separate sheet from
the cell browser's (html's `sy_ua_text`), which is unchanged.

To boxes (item 4): `to_boxes(&b, list_number)` is exactly `boxes::Style` (`specs/ToBoxes.antt`;
css depends on `//boxes`, read only). Lengths are rounded from hundredths to whole px (halves
up); a negative px or % (margins) becomes 0, as boxes' `Len` has no sign; auto, none (max-*)
and the other kinds become boxes' auto (kind 0). Paddings: px rounded, a % becomes 0 (boxes
takes px only). display: 0..4 as they are, inline-flex, inline-grid, inline-table as
inline-block (2), contents as inline (0), flex, grid, table, the table parts and flow-root as
block (1). line-height: px rounded, a number times the font size, normal as 0. `bold` is
weight 600 and up; text_align and white_space are the cell style's (0 if out of range);
border_color is the colour of the first side (top, right, bottom, left) with a width, else the
top's; list_style 0 disc, 1 numbered, 2 none become 1, 2, 0; `list_number` is the caller's.
**`visibility: hidden` is not represented**: boxes' `Style` has no field for it and draws text
whatever its colour's alpha; the caller has `b.base.visibility` (1 hidden) and must keep the
element's space and skip its painting itself (or a later boxes adds a flag). Font family,
italic, decoration lines, text-transform, border styles and the item-5 properties have no
boxes counterpart and are dropped by `to_boxes` (they stay in `BoxStyle`).

## Box3 (wave 61)

Box3 mode is box mode plus what modern sheets use. Sheets are read by `parse_b3w(bytes, width)`,
the style attribute by `parse_inline_b3(bytes)`, and the style of an element is
`computed_box3(sheets, path, kin, its, inline, parent, env) -> BoxStyle3` (the first sheet the
user agent's, e.g. `ua_box3()`; the root's parent `initial_box3(vw, vh)`). `computed_box` on a
box3 sheet is not meaningful: use `computed_box3`.

**Math functions (item 1).** In box3 mode a value of a length property that uses `calc()`,
`min()`, `max()`, `clamp()`, `vmin` or `vmax` (anywhere, var() included) is kept pending and
evaluated per element by `specs/Math.antt` `mval`: mixed units (px, %, em, rem, ex, ch, vw, vh,
vmin, vmax, pt, pc, in, cm, mm, q), nesting, var() inside. A result that is only px (or only %) is
a plain Len; one mixing % and px is Len kind 14 (`pc` % + `v` px, hundredths of a percent and of a
pixel, signs `pc_neg`, `neg`); `min()`/`max()` of a % and a px that cannot be decided without the
containing block are kinds 15 and 16. An invalid result is `unset` (CSS Values 4, 10.9).

**Fields render should read.** `BoxStyle3.base` is the box style (`BoxStyle`, wave 46) with lengths
possibly of kinds 14 .. 16. The rest:

- `flex: Flex3`: `direction` (row, row-reverse, column, column-reverse), `wrap` (nowrap, wrap,
  wrap-reverse), `justify_content`, `align_items`, `align_self` (10 auto), `align_content`
  (indices in the keyword tables below), `grow`, `shrink` (hundredths), `basis` (Len: kind 0
  auto, 20 content, px, %, 14 .. 16), `order` (Len kind 10), `row_gap`, `column_gap` (Len kind 9
  normal, px, %). `display: flex` / `inline-flex` are BoxStyle's display codes 5 and 6 (distinct).
- `grid: Grid3`: `auto_flow` (0 row, 1 column, 2 row dense, 3 column dense), `column_start`,
  `column_end`, `row_start`, `row_end` (0 auto, n + 1000 for line n > 0, 1000 - |n| for n < 0,
  2000 + n for `span n`), `justify_items` (12 legacy initial), `justify_self` (13 auto).
- `deco: Deco3`: `radius_v_tl` .. `radius_v_bl` (the vertical radii; BoxStyle's radius_* are the
  horizontal ones; `border-radius: a` sets both), `spacing_h`, `spacing_v` (border-spacing),
  `border_collapse` (separate, collapse), `table_layout` (auto, fixed), `caption_side` (top,
  bottom), `aspect_ratio` (0 auto, else ratio x 10000), `object_fit` (fill, contain, cover, none,
  scale-down), `outline_style` (border-style codes, 10 auto), `outline_width` (hundredths of a px,
  0 when the style is none), `outline_color` (RGBA, currentcolor resolved), `outline_offset`.
- `ui: Ui3`: `cursor`, `pointer_events`, `user_select`, `ws_collapse`, `text_wrap` (white-space's
  longhands; `white-space: pre` etc. set both, and the cell Style's `white_space` as before),
  `text_overflow` (clip, ellipsis), `word_break`, `overflow_wrap` (word-wrap too), `line_clamp`
  (0 none).
- Properties kept as text: `computed_text3(sheets, path, kin, its, inline, env, p, par)` gives the
  winning value text of property p (135 box-shadow, 136 background, 137 background-image, 138
  transform, 139 transform-origin, 140 transition, 141 animation, 142 grid-template-columns, 143
  grid-template-rows, 145 grid-auto-columns, 146 grid-auto-rows, 153 grid-template-areas), the
  parent's text `par` for inherit, empty for the initial value. `shadows(text)` reads a
  box-shadow value into `Shadow { inset, x, y, blur, spread, colour_kind, colour }` (lengths
  packed; `len_px(v, fs, rfs, vw, vh)` computes one), `bg_layers(text)` a background value into
  `Layer { kind (0 none, 1 url, 2 linear, 3 radial, 4/5 repeating), url, dir, stops: Stop { ck,
  col, hp, pos }, repeat, attach, origin, clip, ck, col, rest }`.

Logical properties (margin/padding/inset-block/inline and their -start/-end, inline-size,
block-size, min-/max-) are read as the physical ones of horizontal-tb, ltr. Shorthands: `flex`
(none, auto, and every one-, two- and three-value form; a missing basis is 0%), `flex-flow`,
`gap` (and `grid-gap`), `border-spacing`, `inset`, `margin-block`/`-inline`, `padding-block`/
`-inline`, `place-content`/`-items`/`-self`, `grid-column`/`-row` (start [/ end]), `grid-area`
(numeric), `border-radius` with `/`, the corner radii with two values, `outline`,
`white-space`.

Property numbers (X3.antt, generated from `model/gen_x3.py` with `src/x3.rt`):

  - 79 flex-direction (keywords row/row-reverse/column/column-reverse)
  - 80 flex-wrap (keywords nowrap/wrap/wrap-reverse)
  - 81 justify-content (keywords normal/flex-start/flex-end/center/space-between/space-around/space-evenly/start/end/left/right/stretch)
  - 82 align-items (keywords normal/stretch/flex-start/flex-end/center/baseline/start/end/self-start/self-end/auto)
  - 83 align-self (keywords normal/stretch/flex-start/flex-end/center/baseline/start/end/self-start/self-end/auto)
  - 84 align-content (keywords normal/flex-start/flex-end/center/space-between/space-around/space-evenly/stretch/start/end/baseline)
  - 85 flex-grow (number >= 0, hundredths)
  - 86 flex-shrink (number >= 0, hundredths)
  - 87 flex-basis (auto, content (Len kind 20), length or %)
  - 88 order (integer (Len kind 10))
  - 89 row-gap, grid-row-gap (normal (Len kind 9), length or % >= 0)
  - 90 column-gap, grid-column-gap (normal (Len kind 9), length or % >= 0)
  - 91 vertical radius, top left (length class 3)
  - 92 vertical radius, top right (length class 3)
  - 93 vertical radius, bottom right (length class 3)
  - 94 vertical radius, bottom left (length class 3)
  - 95 border-spacing, horizontal (length >= 0, inherited)
  - 96 border-spacing, vertical (length >= 0, inherited)
  - 97 border-collapse (keywords separate/collapse, inherited)
  - 98 table-layout (keywords auto/fixed)
  - 99 caption-side (keywords top/bottom, inherited)
  - 120 aspect-ratio (auto 0, r or a / b times 10000)
  - 121 object-fit (keywords fill/contain/cover/none/scale-down)
  - 122 outline-style (border-style keywords, auto 10)
  - 123 outline-width (length class 4)
  - 124 outline-color (colour, currentcolor)
  - 125 outline-offset (length class 5)
  - 126 cursor (keywords auto/default/none/pointer/text/move/wait/help/progress/crosshair/not-allowed/grab/grabbing/context-menu/cell/copy/alias/no-drop/vertical-text/all-scroll/col-resize/row-resize/n-resize/e-resize/s-resize/w-resize/ne-resize/nw-resize/se-resize/sw-resize/ew-resize/ns-resize/nesw-resize/nwse-resize/zoom-in/zoom-out, inherited)
  - 127 pointer-events (keywords auto/none/visiblepainted/visiblefill/visiblestroke/visible/painted/fill/stroke/all, inherited)
  - 128 user-select, -webkit-user-select (keywords auto/none/text/all/contain)
  - 129 white-space-collapse (keywords collapse/preserve/preserve-breaks/preserve-spaces/break-spaces, inherited)
  - 130 text-wrap-mode (keywords wrap/nowrap, inherited)
  - 131 text-overflow (keywords clip/ellipsis)
  - 132 word-break (keywords normal/break-all/keep-all/break-word, inherited)
  - 133 overflow-wrap, word-wrap (keywords normal/break-word/anywhere, inherited)
  - 134 line-clamp, -webkit-line-clamp (none 0 or an integer > 0)
  - 135 box-shadow (kept as text)
  - 136 background (kept as text)
  - 137 background-image (kept as text)
  - 138 transform (kept as text)
  - 139 transform-origin (kept as text)
  - 140 transition (kept as text)
  - 141 animation (kept as text)
  - 142 grid-template-columns (kept as text)
  - 143 grid-template-rows (kept as text)
  - 144 grid-auto-flow (keywords row/column/dense)
  - 145 grid-auto-columns (kept as text)
  - 146 grid-auto-rows (kept as text)
  - 147 grid-column-start (auto 0, n + 1000, 1000 - |n|, span n 2000 + n)
  - 148 grid-column-end (auto 0, n + 1000, 1000 - |n|, span n 2000 + n)
  - 149 grid-row-start (auto 0, n + 1000, 1000 - |n|, span n 2000 + n)
  - 150 grid-row-end (auto 0, n + 1000, 1000 - |n|, span n 2000 + n)
  - 151 justify-items (keywords normal/stretch/start/end/center/left/right/flex-start/flex-end/self-start/self-end/baseline/legacy/auto)
  - 152 justify-self (keywords normal/stretch/start/end/center/left/right/flex-start/flex-end/self-start/self-end/baseline/legacy/auto)
  - 153 grid-template-areas (kept as text)

**Selectors (item 5).** Element state is given by reserved attributes `state_attr(k)` (name `[0,
k]`, which no HTML tokenizer produces) on an `El`: `ST_HOVER` 0, `ST_FOCUS` 1, `ST_FOCUS_VISIBLE`
2, `ST_FOCUS_WITHIN` 3, `ST_ACTIVE` 4, `ST_TARGET` 5, `ST_VISITED` 6, `ST_EMPTY` 7. `:hover`,
`:focus`, `:focus-visible`, `:focus-within`, `:active`, `:target`, `:visited`, `:empty` test
them; `:link` and `:any-link` need `href` and not visited; `:enabled`, `:disabled`, `:required`,
`:optional`, `:placeholder-shown` read the element's attributes. `:is()` and `:where()` take
selector lists (forgiving), with specificity the most specific argument and zero; `:not()`
takes a list; `:nth-child(An+B of S)` counts the earlier siblings matching S (from `Kin`); `[a=v
i]` compares ASCII case-insensitively (the `s` flag is accepted); `::before`, `::after`,
`::placeholder`, `::selection`, `::marker` are pseudo-elements (`elt` 1 .. 5) that match no
element.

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

- (Wave 37) `matches_k`: `≡ specs.matches_k`; `matches ≡ specs.matches`, and `specs.matches sel
  path = matches_k sel path []` (**restated**: `matches` was a function of its own; now the kin
  form with no kin, `sk`, `any_up`, `any_bef` read compounds right to left with siblings);
  `specificity` adds `:not()`'s most specific argument (Selectors 4). `matches_e`, `content_k`:
  `≡` their specs. `computed_k`, `computed_ua`, `computed_o`: `≡` their specs; `computed_ua
  sheets = computed_k sheets [] ...` (**restated** through `computed_k`).
- **Restated theorems (wave 37)**: `wins-inline` and `wins-rule` (proofs/Cascade.antt) are now
  over `wins_k sheets path ks inline` with the kin `ks` and `rule_match_k ... path ks` (were:
  `wins sheets path inline`, `rule_match ... path`), and cover properties `< 20` (were `< 11`);
  `wins = wins_k [] ` so the old statements are the case `ks = []`. Their steps `offer-le`,
  `offer-has`, `fold-has`, `rule-le`, `sheet-le` take `ks` too.
- (Wave 37) `parse_w`: `result.rules ≡ specs.parse_w width bytes.now`; `parse ≡ specs.parse`
  (**restated**: `specs.parse b = parse_w column_px b`; @media queries are now evaluated:
  `media_ok w buf`, `mq_step`, `feat_ok`); `imports`: `≡ specs.imports`.
- (Wave 37) Unknown at-rules are skipped and change nothing (`proofs/Skip.antt`): `skip-rule`:
  from a reader state between rules (`Rest`: mode 0, nothing pending, no open block), the bytes
  `@`, a prelude `p` (bytes none of `" ' \ / ( ) [ ] { } ;`, `all_pb`, not `@media`) and a block
  `{ b` whose brackets match and close at its last byte (`body_ok [125] b`; no `" ' \ /`) leave
  the state exactly as it was. `skip-sheet`: inserting such a rule anywhere the reader is
  between rules gives the same `finish` state, so the same rules, declarations and imports.
  Steps: `at-byte`, `pre-byte`, `brace-byte`, `body-byte`, `pre-run`, `body-run`, `norm-eq`.
  Totality of `parse`, `parse_w`, `imports`: each is a fold of the total `step` (and `#![total]`
  for the code). `sub` (var()) is total by recursion on its fuel (`sub-suc`, proofs/Vars.antt).
- (Wave 42) `parse_vw`, `parse_v`, `parse_inline_v`, `env_k`, `computed_v`, `content_v` equal
  their specs (`specs/Sheet.antt` `end_decl_v`, `specs/Cascade.antt` "(Wave 42)"); each is total
  (folds of total steps, `sub` bounded by its fuel 8). The reader's old mode is untouched:
  `end_decl s = cond s.pv (end_decl_v s) (end_decl_0 s)` with `end_decl_0` the wave 37 body, and
  `lx0`, `lx_inline` have `pv = false`, so `parse`, `parse_w`, `parse_declarations`, `imports`
  keep their results. Bounded: substitution depth 8 (`var_depth`); a cycle fails at that depth,
  so is unbound, never a loop.

- (Wave 46) `parse_bw`: `result.rules ≡ specs.parse_bw width bytes.now`; `parse_inline_b`,
  `computed_box`, `initial_box`: `≡` their specs (`specs/Sheet.antt`, `specs/BoxVal.antt`,
  `specs/BoxCascade.antt`); `ua_box_text`: `result ≡ specs.ua_box_text`, `ua_box`:
  `result.rules ≡ specs.parse_bw 1008 specs.ua_box_text` (`specs/BoxUa.antt`); `to_boxes`:
  `result ≡ specs.to_boxes b.now list_number` (`specs/ToBoxes.antt`), total (no loops, every
  cast proved in range). Totality as for wave 42 (folds of total steps). The old modes are
  untouched: the reader calls `decl_x s.bx` where it called `decl_of`, `decl_x false n v =
  decl_of n v`, and `lx0`, `lx_inline` have `bx = false`. **No theorem restated.** New theorems
  in `proofs/BoxCascade.antt`: `wins-inline-b` and `wins-rule-b`, the maximum theorems for
  the box cascade's winners table `wins_b` (79 properties), each declaration offered as read for
  the element (`eff_b`), which keeps its property and its importance (`eff_b-same`), so its rank
  (`eff_b-rank`).

- (Wave 46) Mutation checks, each made alone and restored (`css.dev --only`, and a build for the
  last): `blen_u` pt as 3/4 (`boxval-blen_u` goal fails); `lcomp` em of the root size
  (`boxcascade-lcomp`); `fsv` larger as 5/4 (`boxcascade-fsv`); `rpx` with +49
  (`toboxes-rpx`); `Lx::new` with `bx: true`, the old reader in box mode (`sheet-impl-Lx-new`);
  the UA text with `body{margin:9px}` (`ua-ua_box_text`); `to_boxes` bold from 500
  (`toboxes-to_boxes`); spec and code of `eff_b` both dropping a pending declaration's
  importance (code ≡ spec still holds; `eff_b-same`, the step of `wins-inline-b` and
  `wins-rule-b`, fails to check). All were caught.

- (Wave 61) Box3: `parse_b3w` (`≡ specs.parse_b3w`), `parse_inline_b3`, `computed_box3`
  (`≡ specs.computed_box3`, `specs/Cascade3.antt`: `wins3` the winners and the pending texts,
  `resolve3` the fields, `len3` math results through `specs/Math.antt` `mval`), `initial_box3`,
  `ua_box3`, `computed_text3` (`≡ specs.computed_text3`), `shadows` (`≡ specs.shadows`,
  `specs/Shadow.antt`), `bg_layers` (`≡ specs.bg_layers`, `specs/Bg.antt`: `gradient`, `stop_of`,
  `l_word`), `len_px`. The declarations of a box3 name and value are `specs/Box3.antt` `decl_3` =
  `decl_b` ++ `specs/X3.antt` `x3_of` (each longhand reader, `flex_of`, `radius3`, `gline`,
  `garea`, `pair`); every function of `src/x3.rt` equals its spec function. The math evaluator:
  `mval` (`specs/Math.antt`: `mtoks`, `mexpr`, the unit table) for every input, total.
- (Wave 61) Selectors: `selectors`, `matches_k`, `specificity` and `print` with the new
  `Simple::State`, `Simple::AttrI` and `Part.fns` (`Pf`): `specs/Select.antt` `fin_is`,
  `fin_nof`, `attr12`; `specs/Match.antt` `state_ok`, `attr_i`, `pf_ok`, `fns_ok`, `part_ok`
  (with the earlier siblings), `pf_sp`; `specs/Print.antt` `pf_text`. The specificity bound
  `result < 2^30` is kept.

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
- (Wave 37) Hand tests `wave37_selectors`, `wave37_properties`, `wave37_at_rules`, `wave37_vars`
  and the colour tests; generated tests for selectors with kin (`kin_selectors_*`), media queries
  at several widths (`media_widths`), import lists (`import_lists`), generated content
  (`content_is` in `cascade_*`), var() in generated sheets. Skipped at-rules with strings,
  comments or parentheses in their prelude (outside `skip-rule`'s hypotheses) are only tested.
- (Wave 42) `wave42_vars` (inheritance of a computed custom property, an override on a child, a
  cycle unbound so its fallback is used, a cycle with no fallback making the declaration `unset`,
  var() in a style attribute with `!important`, custom properties declared in a style attribute,
  var() in `content` and an unbound one giving the empty text), `env_cascade_*` (30 generated
  sheets of custom properties and var() down generated paths, styles and generated content,
  against the model's `env_k`/`computed_v`/`content_v`), `:nth-last-child` in `wave37_selectors`
  and the generated selectors.
- Hand cases from the standards' examples (`src/tests.rt`): Selectors 4 section 17's
  specificity examples, child and descendant combinators, attribute selectors, `:link`,
  `:first-child`, unsupported pseudo-classes, the cascade's order (importance, style attribute,
  specificity, order of appearance), inheritance, `inherit`, `initial`, `unset`, `smaller`,
  `larger`, shorthands, error recovery.

- (Wave 46) That the box specs say what CSS says (units, keyword sizes, shorthand expansion,
  the font-size chain, the UA sheet's values, the `to_boxes` mapping) is checked only by the hand
  tests (`box_values`, `box_cascade`, `box_fonts`, `ua_box_sheet`, `to_boxes_examples`,
  `box_others`) and by the model, which was written from the specs.

- (Wave 61) Against the Python model (`model/css_model.py`, generated `src/model_tests.rt`):
  `box3_math_*`, `ua_box3_math_*` (math lengths down paths), `box3_x3_*` (flexbox, grid, tables,
  outline, logical and other new properties, with var() and math), `selectors5_*` (state,
  :is/:where, nth-child of S, i flag, pseudo-elements: matching, specificity, print, round
  trip), `deco3_*` (shadows, background layers, computed_text3). Hand tests `box3_math`,
  `selectors_wave61`, `deco3_hand`. The model's agreement with the CSS standards is only tested.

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
- @media: the width is the text column's, given to `parse_w` (`parse` uses 1008); no height,
  orientation, resolution, hover or range syntax (`width >= 600px`); nested conditions in
  parentheses (`((a) or (b))`, `not (a)` inside parentheses) do not hold.
- @import: the media list after the address is not evaluated; escapes in the address are kept as
  written; an @import after a rule is skipped (not listed).
- Custom properties: with `parse`/`parse_w` (wave 37) they are global variables of
  `:root`/`html` rules; per element only through the wave 42 functions. There, a custom
  property's value is kept as written (white space included, not tokenized), names compare
  byte for byte, no `@property`, no `initial`/`inherit` keywords for custom properties (taken
  as text), and `!important` inside a substituted value counts as the importance of the
  declaration it is substituted into only where `decl_of` reads it. A pending declaration's
  importance is read from the value as written. A failed substitution of a shorthand makes each
  of its longhands `unset`.
- Sibling selectors need the caller's `Kin`: html passes it since wave 42 (its siblings before
  an element are at most the 32 nearest, so `~` does not see further back there); dom's
  `querySelector` (`css::matches`) passes none yet.
- `bolder`/`lighter` are invalid. `em` font sizes are approximate (one class up or down).
- text-decoration: style and colour words are accepted and ignored; `blink` is invalid.
- Declarations past `MAX_DECLS` in one rule and rules past `MAX_RULES` are dropped.
- The style of an element whose ancestor has `display: none` is computed as usual; the caller
  decides not to show it.

- (Wave 46) Not read: `calc()` and other functions; `font` with the line height as a separate
  word (`12px / 1.5`: only `12px/1.5` glued); `overflow` with two values; the elliptical
  `border-radius` (`a / b`); `font-size` and `line-height` keywords beyond those listed
  (`math`, `-webkit-*`); `font-stretch` words in `font` (the declaration is dropped); system
  fonts (`font: caption`); `ex`/`ch` are taken as 0.5em, not measured. Font families other than
  the listed names are class 0. Border styles other than none/hidden are kept as their codes;
  the caller decides how to draw them (boxes draws every border solid).
- (Wave 46) `to_boxes` loses: negative margins (0), % paddings (0), `max-*: none` vs `auto`
  (both boxes' auto), per-side border colours (one colour), border styles, line-height `normal`
  (0), `visibility: hidden` (see above), and everything boxes has no field for.
- (Wave 46) Box mode: `MAX_DECLS` (100) counts the old and the box declarations together, so a
  rule with many shorthands keeps fewer properties in box mode than it has. `calc()`, `min()`,
  `max()`, `clamp()` and other functions are not lengths (the declaration is dropped).
  Percentages are kept as % for the caller (of the containing block). The box properties do not
  read `@supports`, `!important` inside a substituted var(), or logical properties
  (`margin-inline` and the like).

- (Wave 61) Not done: grid track lists (`grid-template-*`, `repeat()`, `minmax()`, fr) are kept as
  text, not read; `transform` is kept as text, not reduced to a matrix; transition and animation
  are stored as text only; `:has()` and `:nth-last-child(of S)` are not supported (an `El` has
  neither descendants nor following siblings), so they make the selector invalid; nesting
  `:is()`/`:where()` inside `:not()`/`:is()` gives a selector that never matches. Item 6 (@media
  range syntax, prefers-*, @supports, @layer, @font-face, @keyframes, nesting, revert) is not
  done.
- (Wave 61) Element state comes through reserved attributes, not through `Kin`.
- (Wave 61) Math functions are read in the box lengths (and the new length properties), not in
  `flex` shorthands' basis, colours or text properties. A url in `bg_layers` is lower-cased (the
  word splitter lower-cases), so render should take the url's text from the value itself. A
  radial gradient's shape, size and position are not read. `grid-area` takes integers and auto,
  not `span`. `outline-offset` accepts a percentage.
- (Wave 61) Changes on existing inputs: see "Selectors (item 5)": `:hover`, `:focus`, `:active`,
  `:visited`, `:target`, `:focus-within`, `:focus-visible`, `:empty` were never-matching and now
  test state attributes (none is set by html or dom, so no page changes); `:enabled`,
  `:required`, `:optional`, `:placeholder-shown`, `:any-link` now match by attributes;
  `::placeholder`, `::selection`, `::marker` were invalid selectors and are now pseudo-elements;
  `[a=v i]` was invalid; `:link` excludes visited elements; `print` names the state
  pseudo-classes.

## Layout

`src/`: `bytes.rt` (byte helpers), `value.rt` (declaration values), `select.rt` (selector lists),
`sheet.rt` (the reader, @media, @import, var()), `matching.rt`, `cascade.rt`, `print.rt`, `tests.rt`, `model_tests.rt`
(generated); wave 46: `boxval.rt` (box values), `boxcascade.rt` (`computed_box`), `ua.rt`
(generated from `model/ua_box.css`), `toboxes.rt`. `specs/`: one module per source file, plus `Words.antt` (the keywords as bytes).
`proofs/`: loop invariants (`Invariants.antt`), the lemmas the default tactic uses, and
`Cascade.antt` (the maximum theorems), `Skip.antt` (skipped at-rules), `Vars.antt`,
`BoxVal.antt` (answers for `bwide`, `blong`, `qword`, `decl_b`), `BoxCascade.antt`
(`wins-inline-b`, `wins-rule-b`). Specs added in wave 46: `BoxWords` (generated by
`model/gen_boxwords.py`), `BoxVal`, `BoxCascade`, `BoxUa` (generated by `model/gen_ua.py`),
`ToBoxes`. `model/`: `css_model.py` and `gen_tests.py`
(`python3 model/gen_tests.py` rewrites `src/model_tests.rt`).
