# svg: SVG images

The bytes of an SVG document to pixels at a requested size (STAGE5 wave 60). The XML subset
parser and the path-data grammar are proved equal to functions in `specs/`, and so is the
property cascade. The renderer draws through `vector`. It is total, works within a budget,
and does no I/O. The parser never names or fetches a resource. Text goes through `font`, using
fonts the caller passes.

Everything in the crate is `#![total]`: every function is proved to end, and to be free of
panics, overflow and out-of-bounds indexing. No `unsafe`, axioms, `unproved` or
`#[unconfined]` are used.

## API (src/lib.rt)

```rust
pub fn parse(bytes: &[u8]) -> Result<Doc, u32>          // Err(ERR_XML) | Err(ERR_ROOT)
pub fn size(doc: &Doc) -> (usize, usize)                // intrinsic size, each side 1..=4096
pub fn render(doc: &Doc, w: usize, h: usize, fonts: &[font::Face]) -> Image
    ensures { (result.width ≡ min w 4096) × (result.height ≡ min h 4096) }
    ensures fits { length result.pixels ≡ result.width * result.height }

pub fn parse_xml(bytes: &[u8]) -> Option<Vec<Node>>
    ensures { result ≡ specs.parse_xml bytes.now }
pub fn parse_path(bytes: &[u8]) -> Vec<Seg>
    ensures { result ≡ specs.parse_path bytes.now }

pub struct Doc   { pub nodes: Vec<Node>, pub ends: Vec<usize> }
pub struct Node  { pub name: Vec<u8>, pub attrs: Vec<Attr>, pub depth: usize, pub text: Vec<u8> }
pub struct Attr  { pub name: Vec<u8>, pub value: Vec<u8> }
pub struct Seg   { pub cmd: u8, pub args: Vec<u64> }    // args: 1/65536 units biased by 2^48
pub struct Image { pub width: usize, pub height: usize, pub pixels: Vec<u32> }
pub const ERR_XML: u32 = 1; pub const ERR_ROOT: u32 = 2;
pub const MAX_SIDE: usize = 4096; pub const BUDGET: u64 = 4000000;
```

### `parse` and `size`

- `parse` refuses with `ERR_XML` unless `specs.parse_xml` accepts the bytes, and with
  `ERR_ROOT` unless the root element is named `svg`. The name must be exactly `svg`, so a
  prefixed `svg:svg` is refused.
- `Doc.ends[i]` is one past the last node of node i's subtree.
- `size` gives the root's `width` and `height` in whole pixels:
  - a percentage is of 300 × 150;
  - if one of them is missing, it comes from the other and the viewBox's aspect ratio;
  - if both are missing, the viewBox's size is used;
  - if there is no viewBox either, the size is 300 × 150.

### `render`

- **The image.** `render` draws into a `w × h` image. A side larger than 4096 is cut to 4096,
  and a side of 0 gives an empty image.
- **Fitting.** The root's viewBox (or, without one, its intrinsic size) is fitted to the image
  by the root's `preserveAspectRatio`.
- **Pixels.** They are straight-alpha 0xAARRGGBB, as `png::Image` has them, and the background
  is transparent.
- **Fonts.** Text uses `fonts[0]`, and `fonts[1]` for bold (font-weight 600 or more, `bold`,
  `bolder`) if it is given. With no fonts, no text is drawn.
- **Budget.** Rendering stops when the work budget runs out and returns what has been drawn so
  far. The budget is `BUDGET` + w·h units, charged as follows:

  | Work | Cost |
  |---|---|
  | each element | 1 |
  | each path segment or edge | 1 |
  | each fill | the pixels of the rows its edges span, / 16 |
  | each clip mask or opacity layer | the image's pixels / 16 |

  On top of the fixed part, this leaves room for about 16 passes over the full image.
- **Nesting limits.** Recursion through the tree and through `use` is bounded at 64 levels, and
  at most 4 opacity layers can be open at once.

### What is drawn

**Structure**
- `svg` (`width`, `height`, `viewBox`, `preserveAspectRatio`), and nested `svg`, which makes a
  new viewport and clips to it.
- `g` and `defs`.
- `use`:
  - `href` or `xlink:href`, with `x` and `y`;
  - a `use` that reaches itself through any chain of references is refused (not drawn);
  - the depth of `use` is bounded.
- `symbol` through `use`: its viewBox is fitted to the `use`'s width and height, and it clips.
- Transform lists: `matrix`, `translate`, `scale`, `rotate` (with an optional centre), `skewX`
  and `skewY`.
- Units: unitless, px, %, pt, pc, in, cm, mm, em and ex. A % is of the viewport's width or
  height, or of their normalised diagonal.

**Shapes**
- `path`, using the full path grammar below. Arcs are converted to cubics by the centre
  conversion of SVG 1.1 F.6.5, with radii scaled up when too small. The reflected control
  points of S and T are handled, and quadratics become cubics.
- `rect` (`rx`/`ry`, each defaulting to the other and capped at half the side), `circle`,
  `ellipse`, `line`, `polyline` and `polygon`.

**Painting**
- `fill` and `stroke`. A paint can be:
  - `none`, `currentColor`, or a colour;
  - `url(#id)` to a gradient, with a fallback colour if one is given.
- Colours: the 148 CSS named colours, `#rgb`, `#rgba`, `#rrggbb`, `#rrggbbaa`, and `rgb()` and
  `rgba()` with numbers or percentages.
- `fill-rule`, plus the stroke properties `stroke-width`, `stroke-linecap`, `stroke-linejoin`,
  `stroke-miterlimit`, `stroke-dasharray` and `stroke-dashoffset`.
- `opacity`, drawn as a layer composited back, and `fill-opacity` and `stroke-opacity`.
- `display:none` and `visibility:hidden`.
- Properties can be set in four ways:
  - presentation attributes;
  - `style=""`;
  - a `<style>` sheet, with simple selectors (type, `.class`, `#id`, `*` and compounds of
    these), ordered by specificity and then by order. Selectors with combinators are dropped;
  - `inherit`.
- Gradients:
  - `linearGradient` and `radialGradient`;
  - `gradientUnits` (objectBoundingBox or userSpaceOnUse) and `gradientTransform`;
  - `stop` with `offset`, `stop-color` and `stop-opacity`;
  - `href` inheritance of attributes and stops, followed up to 8 steps.
- `clipPath`:
  - its children are `rect`, `circle`, `ellipse`, `path`, `line`, `polyline` and `polygon`,
    each with its own transform and `clip-rule`;
  - `clipPathUnits`;
  - the clip path's own `transform`;
  - clips nest by intersection.

**Text**
- `text` with `x`, `y`, `dx`, `dy`, `font-size`, `font-weight` and `text-anchor` (start, middle,
  end).
- One level of `tspan` children. Each child has its own position and properties, and white
  space is collapsed.
- Text is drawn through `vector::text_pts` with the caller's faces, and filled and stroked as a
  path.

## What is proved

The equalities below are the functions' `ensures` clauses. The default tactic proves each
one. The build's goal names are given in brackets.

### XML parser (item 1)

**`parse_xml`** [`xml-parse_xml`]

- **Claim:** for every input, `parse_xml bytes ≡ specs.parse_xml bytes` (`specs/Xml.antt`).
  The spec is a byte machine: `parse_xml bytes = finish (foldl step xstart bytes)`.
- **What the spec reads:**
  - elements, attributes, text, comments and CDATA;
  - the five predefined entities, and numeric references, decimal and hex;
  - `<?…?>`, skipped, and the DOCTYPE with its internal subset, skipped byte by byte;
  - CR/LF normalisation, and attribute white-space normalisation.
- **What the spec refuses:**
  - any other entity reference;
  - unmatched end tags and duplicate attributes;
  - references to code points that are not XML Chars;
  - text outside the root element, and a second root;
  - truncated input;
  - more than `MAXDEPTH` = 128 levels of nesting, or more than `MAXNODES` = 65536 nodes.
- **Totality:** the parse is total and its depth is bounded.

**Each step**

- Every method of the machine `Xp` (`flush_text`, `open_el`, `close_el`, `push_attr`,
  `put_ref`, `put_cp`, `st_*`, `step`, `finish`) is proved equal to its spec twin
  (`ensures { self.new ≡ specs.F self.old b }`).
- The loop invariant is `foldl step s rest ≡ foldl step xstart bytes`.

**`xml-maxdepth` and `xml-maxnodes`**

- The code's constants equal the spec's bounds. These are answered by hand with `unfolding`.

**No DTD processing, no resources**

- The parser never processes a DTD or asks for a resource. This is a property of the spec as a
  pure function of the bytes: no entity declared in a DOCTYPE is ever known, and a reference to
  one is an error.
- Because the code equals the spec, and the crate has no `io` clauses or I/O calls anywhere,
  the parser cannot ask for a resource. `corpus/bad-12-external-entity.svg` is refused.

### Path grammar (item 3)

**`parse_path`** [`pathdata-parse_path`]

- **Claim:** `parse_path bytes ≡ specs.parse_path bytes` (`specs/PathData.antt`), where
  `parse_path = p_finish (foldl p_step pstart bytes)`.
- **Commands:** all of them — M, L, H, V, C, S, Q, T, A and Z — in absolute and relative forms,
  with implicit repeats (after M come L's, after m come l's).
- **Separators:** comma-or-whitespace (comma_wsp) rules.
- **Arc flags** are single `0` or `1` bytes and need no separator.
- **Errors:** the result keeps the segments read before the first error, as SVG 2's error
  handling requires.
- **Numbers:**
  - forms such as `1e-3`, `.5.5`, `-1-2` and `12.`;
  - values are fixed-point 1/65536 units, rounded to nearest and saturated at 2^47 units;
  - exact below the 18-digit and exponent cuts. `scale_up` and `scale_down` are proved against
    the spec, with lemmas `scale_up-big` and `scale_down-big` in `lemmas/Num.antt`.

### Cascade (item 4)

**`cascade`** [`style-cascade`]

- **Claim:** `cascade parent decls ≡ specs.cascade parent decls` (`specs/Style.antt`), where
  `cascade parent decls = foldl (apply parent) (base parent 22) decls`.
- **The base:**
  - keeps the parent's inherited properties: fill … visibility, which are indices 0–16 and are
    SVG 1.1's "Inherited: yes";
  - leaves display, opacity, stop-color, stop-opacity and clip-path unset.
- **`apply`:**
  - sets a named property, so a later declaration wins;
  - `inherit` takes the parent's value, whether or not the property is inherited;
  - unknown names are ignored.
- **Proved alongside:** `prop_index`, `inherited`, `base_entry`, `is_inherit` and `apply`
  each equal their spec.

**`computed`** [`style-computed`]

- **Claim:** `computed chain ≡ specs.computed chain = foldl cascade (base [] 22) chain`. This is
  the computed properties of a node as a function of its ancestors' declaration lists, root
  first.

### API (item 6)

- **`render`'s clauses:**
  - the image's size is `min w 4096 × min h 4096`;
  - `fits`: `length pixels ≡ width * height`, so a caller can index any in-range pixel.
- **No writes outside the pixmap.** All drawing goes through `vector::fill`, whose own
  contract (`size`, `pixels` and `kept`) is about in-range pixels only. Every index in this
  crate is checked by the build.
- **Totality:** every function is proved to end, including the recursive walk `draw_el` and
  `draw_symbol`. Their measure is `2*fuel+1` and `2*fuel` in `proofs/Invariants.antt`.
- **No panics** on any input. The build proves every overflow and index goal.

### Building blocks

- The byte classes in `specs/Bytes.antt` (`starts`, `same`, `all_ws`, `lower`, …) are each
  proved equal to their spec.

## What is only tested

**Cross-checks against the Python reference**
- `model/xmlref.py` and `model/pathref.py` reimplement the specs function for function.
- `python3 -I model/check.py DEMO xml|path N SEED` compares them with `svg_demo` on generated
  inputs:

  | Check | Inputs | Accepted | Mismatches |
  |---|---|---|---|
  | XML, seed 1 | 3000 | 807 | 0 |
  | XML, seed 2 | 3000 | 719 | 0 |
  | XML, seed 7 | 3000 | 799 | 0 |
  | paths, seed 1 | 5000 | 4009 | 0 |
  | paths, seed 7 | 5000 | 3991 | 0 |
  | all 45 corpus files and their 34 `d` attributes | — | — | 0 |

**Rendering**
- Everything the renderer draws (geometry, colours, gradients, clipping, text, units and
  fitting) is tested only, not proved.
- `model/sheet.py` draws the 32 drawable corpus files with `svg_demo` and, beside them, with
  local headless Chrome:
  - Chrome loads `file://` pages only, with networking disabled;
  - the result is a contact sheet;
  - the mean absolute channel difference is printed for each file.
- 31 of the 32 files differ by at most 1.64 on a 0–255 scale: anti-aliasing and glyph hinting.
  The text files 19, 23, 24 and 26 name `font-family="DejaVu Sans"` so that Chrome uses the
  same face. The one real difference is `11-use-cycle` (14.1): Chrome draws one level of the
  cycle, and this crate refuses each `use` that is part of a reference cycle.
- That the computed properties of a drawn node are the `computed` of its ancestor chain is
  true by construction: `draw_el` calls `cascade` with its parent's properties at each level.
  It is not proved.

**Unit tests, fuzzing and the budget**
- The unit tests are in `src/tests.rt`: the XML basics and refusals, path grammar cases,
  cascade inheritance, pixels of a drawn rect at two sizes, the size cut, the error codes and a
  `use` cycle.
- Fuzzing uses `model/fuzz.py` with `svg_demo render` at 96 × 96:

  | Run | Cases | Drawn | Refused | Crashes | Hangs | Wrong-size images | Slowest |
  |---|---|---|---|---|---|---|---|
  | Seed 1 (byte mutations and random bytes) | 3000 | 138 | 2862 | 0 | 0 | 0 | 0.03 s |
  | Seed 2 (adds attribute-value mutations that keep the XML well formed) | 4000 | 1501 | 2499 | 0 | 0 | 0 | 0.06 s |

- The budget bounds the time on hostile input. An exponential `use` tree of 2^11 full-image
  rects with opacity takes 10.5 s at 4096 × 4096. Ordinary files take 0.5–1.8 s at that size.

## Mutation checks

Each change below was made by `tools/rbuild build //svg/...`, then reverted with `git
checkout`. All of them made the build fail.

| Theorem | Change | Build error in |
|---|---|---|
| XML, code | `&lt;` decodes to 61 | `xml-named` |
| XML, code | a CDATA section ends at `]>` (`dash >= 1`) | `xml-impl-Xp-st_cdata` |
| XML, spec only | `MAXDEPTH = 129` | `xml-maxdepth` (hand proof) |
| XML, invariant | the `parse_xml` loop invariant made trivial | `xml-parse_xml` |
| path, code | the implicit repeat after M is M | `pathdata-next_cmd` |
| path, code | the rounding constant in `scale_down` | `pathdata-scale_down` |
| path, spec only | m repeats as m | `pathdata-next_cmd` |
| cascade, code | display inherited (`k <= DISPLAY`) | `style-inherited` |
| cascade, code | `inherit` misspelt | `style-is_inherit` |
| cascade, spec only | 18 inherited properties | `style-inherited` |
| render `fits` | one extra pixel | `to_image` |

## What is not established, and what is missing

**Not drawn.** These elements are skipped, with their subtrees:
- filters, masks, patterns and markers;
- animation (SMIL);
- `foreignObject`, `script` and `switch` semantics (a `switch` is drawn as a group);
- text on a path (`textPath`).

**Not supported**
- CSS: `@media` and other at-rules, combinators, attribute selectors, pseudo-classes and
  `!important` ordering. A trailing `!important` is dropped.
- `font-family` is ignored: the caller's faces are used.
- Text: `letter-spacing`, `textLength`, vertical text, bidi, and nested tspans beyond one
  level.
- Paint: `paint-order`, `vector-effect`, `context-fill`, `hsl()` colours and the
  `transparent` keyword.
- Gradients: `spreadMethod` (always pad), and the radial focal point `fx`/`fy`.
- Clipping: `clip-path` on a clipPath, and the `clip` property.
- Images: the `<image>` element.
- No external references: `href` must be local (`#id`).

**Not proved**
- That rendering matches SVG's painting model (only compared with Chrome).
- That the budget bounds wall time by a stated constant.
- That `Doc.ends` equals the subtree structure that `specs/Xml.antt` describes.
- That `size` stays within 1..4096. This is true by `to_int`'s clamp, but it is not stated as
  an `ensures`.

**Geometry**
- It is in software doubles from `float`.
- Strokes are made by `vector::stroke_edges` in device space, with the width scaled by the
  matrix's mean scale. A non-uniform scale or skew therefore strokes with a uniform width,
  not the true transformed outline.

**Missing from other crates.** These were left unedited, as the brief requires:
- `css`:
  - the named-colour table is not public, so `color.rt` carries its own copy, generated from
    `css/model/colours.py`;
  - the colour parser composites alpha over the document background rather than returning
    straight alpha;
  - the sheet parser knows only its own CSS properties, so it cannot carry SVG properties.
- `vector`:
  - the radial gradient has a single centre (no focal point) and only pads (no reflect or
    repeat);
  - there is no user-space stroker for non-uniform transforms;
  - there is no layer or group-opacity primitive, so this crate composites layers itself
    through a pattern shade.
- `font`: there is no font-family lookup.

## Files

- `src/`:
  - `lib.rt`: the API;
  - `xml.rt`, `pathdata.rt`, `bytes.rt`: proved;
  - `style.rt`: the cascade (proved) and the selectors;
  - `fx.rt`: doubles and matrices;
  - `num.rt`: numbers and lengths;
  - `color.rt`;
  - `shape.rt`: shapes to path commands, and arcs;
  - `draw.rt`: the walk, paint, gradients, clipping and text;
  - `tests.rt`.
- `specs/`: `Xml.antt`, `PathData.antt`, `Style.antt` and `Bytes.antt`. `lemmas/` holds
  `Num.antt` and `Bytes.antt`. `proofs/` holds `Invariants.antt` (loop invariants and
  recursion sizes) and `Xml.antt`.
- `demo/`: `svg_demo`, run as `svg_demo xml IN OUT`, `svg_demo path IN OUT`, or `svg_demo
  render IN OUT [W H [FONT [BOLD]]]`. Output is PPM over white if OUT ends in `.ppm`, else raw
  (two LE u32s, then LE 0xAARRGGBB per pixel). The exit status is 3 if IN is refused.
- `model/`:
  - `xmlref.py` and `pathref.py`, the references;
  - `check.py`, the cross-check;
  - `fuzz.py`;
  - `sheet.py`, the contact sheet against Chrome;
  - `topng.py`.
- `corpus/`: 45 hand-written files. `01`–`33` are drawable, and `bad-01`–`bad-13` are
  malformed or refused: mismatched tags, duplicate attributes, unknown entities, unclosed
  input, a non-svg root, an empty file, two roots, text before the root, unquoted values, a NUL
  reference, 200 levels of nesting, an external entity, and a prefixed root.
