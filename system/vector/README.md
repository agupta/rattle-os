# vector: 2D vector graphics with exact-area anti-aliasing

`vector` draws paths (lines, quadratic and cubic Béziers, arcs, ellipses, rectangles, rounded
rectangles) under fixed-point affine transforms into a premultiplied ARGB pixmap. It fills them
with exact-area anti-aliasing by the non-zero or even-odd rule, inside a clip rectangle and a clip
mask. Paints are solid colours, linear and radial gradients, and image patterns; there are six
compositing operators. On top sit strokes (width, caps, joins, miter limit, dashes), text through
`font`'s outlines, and a canvas-like state API.

The crate is `#![total]`: every function is proved to terminate and never to panic or overflow,
on every input. The rasteriser, the fill loop, the paints and compositing, the transforms and the
path construction are each proved `≡` a spec function in `specs/*.antt`. There is no `unsafe`, no
axiom, no `#[unconfined]` and nothing unproved. Strokes, text and the canvas glue are proved safe
only and are tested pixel for pixel against the Python models.

## Numbers

Everything is a natural number. There are no floats.

- **Coordinates** (user and device) are 24.8 fixed point (1/256 px), biased by `Z = 2^32` and
  cut to `[0, 2^33]`. `canvas::bz` maps a signed i64 to this form.
- **Matrix entries a..d, angles (radians) and scales** are 16.16, biased by `K = 2^31` and cut to
  `[0, 2^32]`. `canvas::bk` maps a signed i64 to this form.
- **Matrix e, f** are coordinates. A matrix maps `(x, y)` to `(a x + c y + e, b x + d y + f)`
  (`specs.apply`).
- **Pixels** are premultiplied `0xAARRGGBB`.
- **Colours** given by the user (solid fills, gradient stops) are `0xAARRGGBB`, not
  premultiplied.

## API (src/lib.rt)

**Low level, each `≡` its spec.**

- `Path::new()`, `move_to`, `line_to`, `quad_to`, `cubic_to`, `close`, `rect`, `round_rect`,
  `arc`, `ellipse` (`specs/Path.antt`; each method's clause `self.new ≡ specs.…`). Points are
  transformed by the matrix as they are added; curves and arcs are flattened at once.
- `fill_edges(&pts) -> Vec<Edge>` (`specs.fill_edges`): the polygon of a path, every subpath
  closed.
- `nseg` (`specs.nseg`): how many pieces a curve is flattened into.
- `apply`, `compose`, `cossin` (`specs/Geom.antt`): the matrix product, and the cosine and sine
  of a 16.16 angle by Taylor polynomials after range reduction.
- `rowcells`, `cov_cells`, `coverage(es, w, nz, i, j) -> u32` (`specs/Raster.antt`): the coverage
  0..255 of pixel (i, j).
- `fill(pm, es, nz, clip, mask, shade)` (`specs.fill_px`). It has these clauses:
  - `size`: the pixmap keeps its size.
  - `pixels`: every pixel becomes `fill_px`, which is the shade of its coverage (cut by the mask)
    inside the clip rectangle, and the old value outside it.
  - `kept`: every pixel outside the clip rectangle keeps its value.
  - `blank`: every pixel whose (masked) coverage is 0 keeps its value.
- `shade(sh, i, j, c, d)` (`specs.shade`, `specs/Paint.antt`): the new value of a pixel at
  coverage c over the old value d.
- `Shade` (`kind` 0 solid / 1 linear / 2 radial / 3 pattern, colour, global `alpha`, `op`, `inv`
  device-to-paint matrix, gradient points and radii, `stops`, image `img` `iw × ih`, `rx`/`ry`
  repeat, `smooth`), and `Shade::solid(color)`.
- `Pixmap::new(w, h)`: sides cut to 16384, all pixels 0 (clause `zero`).

**Proved safe, tested.**

- `stroke_edges(&pts, half_width, cap, join, miter, &dash, dash_offset)`: edges whose non-zero
  fill is the stroke.
- `text_pts(&face, text, px, &m, x, y)`, `text_width`: glyph outlines placed along the pen.
- `invert(&m)`, `length_scale(&m)`, `shade_of(&style, &m, alpha, op, smooth)`, `stroke_of`.
- `Canvas` (`src/canvas.rt`). The state calls are `save`/`restore`, `translate`, `scale`,
  `rotate`, `transform`, `set_transform`, `reset_transform`, `set_fill(Style)`,
  `set_stroke(Style)`, `set_fill_color`, `set_stroke_color`, `set_alpha`, `set_op` (0
  source-over, 1 copy, 2 destination-over, 3 multiply, 4 screen, 5 lighter), `set_smoothing`,
  `set_line_width`, `set_cap`, `set_join`, `set_miter_limit`, `set_dash`, `set_font_px` and
  `set_align`. The path calls are `begin_path`, `move_to`, `line_to`, `quadratic_curve_to`,
  `bezier_curve_to`, `arc`, `ellipse`, `rect`, `round_rect` and `close_path`. The drawing calls
  are `fill(nz)`, `fill_path`, `stroke`, `clip(nz)`, `fill_rect`, `stroke_rect`, `clear_rect`,
  `draw_image(img, dx, dy, dw, dh)`, `get_image_data`, `put_image_data`, `fill_text`,
  `stroke_text` and `measure_text`. The Canvas uses signed i64 coordinates in 1/256 px.
  `Style::color`, `linear`, `radial`, `pattern` and `add_stop` build styles.

## The rasteriser, and what "exact area" means here

Each edge is cut at the pixel row lines and then at the column lines inside the pixmap. Every
crossing is rounded to the 1/256 grid: this is the *drawn polygon*. For each pixel, the code
sums the doubled signed area between each piece and the pixel's left side, inside the pixel row.
The "up" and "down" pieces are summed separately (`accp`, `accn`). Their difference D is the
integral of the winding number over the pixel. The rule turns D into an area:

- non-zero: `min(|D|, FULL)`;
- even-odd: |D| folded modulo `2·FULL`.

The result is quantised: `covq a = (255 a + 65536) / 131072`. All of this is integer arithmetic
and is the spec itself (`specs/Raster.antt`, with a long header comment). The code is proved
equal to it.

Where the winding number takes only one non-zero value inside the pixel, D is the exact area of
the drawn polygon in the pixel. Like FreeType and the other accumulation rasterisers, at a pixel
where several winding values meet, the rule applies to the pixel's mean winding.

## What is proved

- **code ≡ spec**, for every public low-level function above and the private helpers under them.
  The clauses are `value`/unnamed `ensures` on each function, and the loop invariants are in
  `proofs/Invariants.antt`. This covers:
  - flattening (`push_quad`, `push_cubic` ≡ `quad_pts`, `cubic_pts`) and the arcs (`arcs`,
    `ellipse_with`, `round_rect`);
  - `fill_edges`, `coverage`, `fill` (clause `pixels`), `shade`, and the blend operators
    (`blend`, `put`);
  - gradients (`stops_at`, `lin_t`, `isqrt`, `rad_t`) and patterns (`axis`, `bilk`,
    `sample`).
- **No write outside the clip rectangle**: `fill`'s clause `kept` (and `pixels`, whose
  `fill_px` is the old value outside `inside cl …`). The clip *mask* scales the coverage
  (`clipc`). A pixel whose masked coverage is 0 keeps its value: clause `blank`, from
  `fill_v-zero` (`proofs/Steps.antt`). No write outside the buffer is a safety goal of every
  index, and the pixmap keeps its size: clause `size`.
- **Seam theorems** (`lemmas/Raster.antt`):
  - `rowcells-append`, `accp-append`, `accn-append`: the sums of a pixel are linear in the list
    of edges.
  - `cells_of-rev` (with `cells_go-flip`, `flip-opt`, `rp-flip`): an edge and its reverse give
    the same pieces with opposite directions, so they cancel exactly.
  - `seam-sum`: take two shapes `xs ++ [e]` and `ys ++ [rev e]` that share the edge e, run in
    opposite directions. For every pixel, D(A) + D(B) = D(A ∪ B), the merged shape `xs ++ ys`.
  - `seam`: where the merged shape's D is exactly FULL and both shapes have non-negative D, the
    two coverages add up to 255 or 256, under either rule. 256 happens only when both are
    exactly half. Its ingredients are `covq-full` (a + b = FULL ⇒ 255 ≤ covq a + covq b ≤ 256)
    and `area-small`.
  - `covq-part`: for a + b ≤ FULL, covq(a + b) is within 1 of covq a + covq b. This is the
    general seam bound under any sum.
- **Source-over by the brief's formula**: the spec's `over s a d = (s·a + d·(255−a) + 127)/255`,
  which `blend` uses for op 0. Copy, destination-over, multiply, screen and lighter are written
  out in `specs.blend`.

## What is only tested

`model/` holds the Python references, which use plain integers:

- `vector.py` mirrors the specs function for function.
- `canvas.py`, `stroke.py` and `text.py` mirror the unspecified code. `text.py` sits on top of
  `system/font/model/font.py`.
- `cmds.py` runs the demo's command language.

The tests are these:

- `python3 -I model/check.py DEMO N SEED [FONT]` runs N random scenes through
  `vector_demo` and through the models and compares every pixel. Half the scenes are low-level
  (paths under random transforms, off-pixmap coordinates, both rules, every paint and operator,
  clip rectangles). The other half are canvas scripts (state stack, transforms, clips,
  fill/stroke/clear rects, images, image data, strokes with every cap, join and dash, and text).
  Run with DejaVu Sans, 4000 scenes over 6 seeds, about 2.3 M pixels: 0 mismatches.
- `python3 -I model/exact.py N SEED`: an independent exact-rational reference. It computes the
  exact area of the region the rule paints inside each pixel, by slabs between the critical
  heights, with `Fraction`s. It then compares `covq` of that area with the spec's coverage, on
  random self-intersecting polygons. On 150 scenes (15,383 pixels):
  - every pixel the rule paints wholly gets 255 (1712 of 1712);
  - every pixel it leaves wholly unpainted gets 0 (8917 of 8917);
  - every pixel with a single winding level is within ±1 of the exact area (14,466 pixels, 96%
    exact; the ±1 comes from rounding the crossings to 1/256);
  - pixels where several winding values meet differ by up to 191: the mean-winding rule above.
- The unit tests in `src/tests.rt` cover half-pixel rectangles, the seam between two triangles
  (255 exactly), both rules, clip and shade values, trig, every operator, gradients, patterns,
  canvas save/restore and clip, the image data round trip, matrix inversion and stroke caps.
- The flattening bound. `nseg` picks the least n in 1..1024 with D ≤ 128 n², where D is the
  curve's second difference. The chord error is then ≤ D / (8 n²) ≤ 1/8 px per coordinate, < 1/4
  px. This is argued in `specs/Path.antt`, not formalised. Curves needing more than 1024 pieces
  (control points over 2^15 px apart) exceed it.

## What is not established

- **Exact-area equivalence**: that the integer D equals the real area of the drawn polygon in
  the pixel (for one winding level) is not proved. It is the mathematical identity behind the
  spec, tested above. The missing lemma is the shoelace identity per cell: the sum over a
  pixel's cell pieces of `mag` equals twice the area of polygon ∩ pixel.
- **Fully inside → 255, fully outside → 0** is not proved; it is tested above (all such pixels
  agree). The statement needs "D is a multiple of FULL at a pixel no piece touches". That would
  be proved by telescoping over closed contours, using the linearity and cancellation lemmas
  above, but it is not done.
- **Seam under compositing**: the theorems are about coverage. Two shapes filled one after the
  other with source-over still show the usual conflation seam (a + b(1 − a) < 1). Filled as one
  path, the shared edge cancels exactly (`cells_of-rev`) and there is no seam. The test card
  shows both.
- **Strokes** are a union of convex pieces filled by the non-zero rule. Where pieces overlap
  inside one pixel, the summed coverage can exceed the true union's (it is cut at full).
  Widths and dash lengths scale by √|det| of the matrix, which is exact for rotations and uniform
  scales only; strokes are not transformed as true user-space outlines. Round joins and caps are
  discs of 8..128 sides.
- **Canvas differences**:
  - The radial gradient has one centre (concentric circles), not two-point conical.
  - Gradients interpolate straight (not premultiplied) colours, and pad outside [0, 1].
  - `copy` and the other operators act only where the shape covers. Canvas would also clear
    outside it for `copy`.
  - Text aligns by start, center or end only, on the alphabetic baseline.
  - There is no `arcTo`, `isPointInPath`, shadows, filters, `lineDashOffset` animation API, or
    font fallback.
  - `draw_image` takes a whole image; there is no source rectangle.
- **font**: `zero64` (where font unit 0 lands in `glyph_edges`' biased coordinates) is not
  exported by `font`, so `text.rt` recomputes it from `Face`'s public `upem`. Nothing else was
  missing.

## Files

- `specs/` holds Raster, Paint, Fill, Geom, Path and Lemmas.
- `lemmas/Raster.antt` holds the seam theorems.
- `proofs/` holds the loop invariants and hand proofs.
- `src/` holds the code.
- `demo/` is `vector_demo`, a Linux binary:
  - `run CMDS OUT` takes low-level commands;
  - `canvas CMDS OUT [FONT]` takes canvas commands;
  - an OUT ending in `.ppm` writes a PPM.
- `model/` holds the Python models, the checkers, `card.txt` (the test card) and `topng.py`.

To draw the test card:

    tools/rbuild fetch //vector/demo:vector_demo /tmp/.../vector_demo
    /tmp/.../vector_demo canvas system/vector/model/card.txt card.ppm /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
    python3 -I system/vector/model/topng.py card.ppm card.png
