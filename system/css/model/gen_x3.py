"""(Wave 61) Writes specs/X3.antt and src/x3.rt: box3 mode's properties beyond BoxVal's (flexbox,
grid lines and alignment, tables, outline, logical properties, text and UI keywords, and the
properties kept as text). The keyword tables are written once here for both."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))

def L(s): return "[ " + ", ".join(str(c) for c in s.encode()) + " ]"

# ---- Keyword tables: name -> list of words (code = index unless given).
TABLES = {
    "fdir": ["row", "row-reverse", "column", "column-reverse"],
    "fwrap": ["nowrap", "wrap", "wrap-reverse"],
    "jc": ["normal", "flex-start", "flex-end", "center", "space-between", "space-around", "space-evenly", "start",
           "end", "left", "right", "stretch"],
    "ai": ["normal", "stretch", "flex-start", "flex-end", "center", "baseline", "start", "end", "self-start",
           "self-end", "auto"],
    "ac": ["normal", "flex-start", "flex-end", "center", "space-between", "space-around", "space-evenly", "stretch",
           "start", "end", "baseline"],
    "bcollapse": ["separate", "collapse"],
    "tlayout": ["auto", "fixed"],
    "caption": ["top", "bottom"],
    "ofit": ["fill", "contain", "cover", "none", "scale-down"],
    "cursor": ["auto", "default", "none", "pointer", "text", "move", "wait", "help", "progress", "crosshair",
               "not-allowed", "grab", "grabbing", "context-menu", "cell", "copy", "alias", "no-drop", "vertical-text",
               "all-scroll", "col-resize", "row-resize", "n-resize", "e-resize", "s-resize", "w-resize", "ne-resize",
               "nw-resize", "se-resize", "sw-resize", "ew-resize", "ns-resize", "nesw-resize", "nwse-resize",
               "zoom-in", "zoom-out"],
    "pevents": ["auto", "none", "visiblepainted", "visiblefill", "visiblestroke", "visible", "painted", "fill",
                "stroke", "all"],
    "uselect": ["auto", "none", "text", "all", "contain"],
    "wscollapse": ["collapse", "preserve", "preserve-breaks", "preserve-spaces", "break-spaces"],
    "twrap": ["wrap", "nowrap"],
    "toverflow": ["clip", "ellipsis"],
    "wbreak": ["normal", "break-all", "keep-all", "break-word"],
    "owrap": ["normal", "break-word", "anywhere"],
    "gflow": ["row", "column", "dense"],
    "ji": ["normal", "stretch", "start", "end", "center", "left", "right", "flex-start", "flex-end", "self-start",
           "self-end", "baseline", "legacy", "auto"],
}
# white-space as (collapse, wrap) packed collapse * 10 + wrap.
WS = [("normal", 0), ("pre", 11), ("nowrap", 1), ("pre-wrap", 10), ("pre-line", 20), ("break-spaces", 40)]

# ---- Longhands: code -> (name(s), reader, inherited, comment)
# readers: ("k", table) keyword; "n" number >= 0 in hundredths; "i" integer; ("l", c) a length of
# BoxVal class c; "basis"; "gapw"; "sp" (a length >= 0, no %); "ostyle"; "colour"; "ar"
# (aspect-ratio); "clamp" (line-clamp); "line" (a grid line); "t" kept as text.
LONG = [
    (79, ["flex-direction"], ("k", "fdir"), False),
    (80, ["flex-wrap"], ("k", "fwrap"), False),
    (81, ["justify-content"], ("k", "jc"), False),
    (82, ["align-items"], ("k", "ai"), False),
    (83, ["align-self"], ("k", "ai"), False),
    (84, ["align-content"], ("k", "ac"), False),
    (85, ["flex-grow"], "n", False),
    (86, ["flex-shrink"], "n", False),
    (87, ["flex-basis"], "basis", False),
    (88, ["order"], "i", False),
    (89, ["row-gap", "grid-row-gap"], "gapw", False),
    (90, ["column-gap", "grid-column-gap"], "gapw", False),
    (91, [], ("l", 3), False), (92, [], ("l", 3), False), (93, [], ("l", 3), False), (94, [], ("l", 3), False),
    (95, [], "sp", True), (96, [], "sp", True),
    (97, ["border-collapse"], ("k", "bcollapse"), True),
    (98, ["table-layout"], ("k", "tlayout"), False),
    (99, ["caption-side"], ("k", "caption"), True),
    (120, ["aspect-ratio"], "ar", False),
    (121, ["object-fit"], ("k", "ofit"), False),
    (122, ["outline-style"], "ostyle", False),
    (123, ["outline-width"], ("l", 4), False),
    (124, ["outline-color"], "colour", False),
    (125, ["outline-offset"], ("l", 5), False),
    (126, ["cursor"], ("k", "cursor"), True),
    (127, ["pointer-events"], ("k", "pevents"), True),
    (128, ["user-select", "-webkit-user-select"], ("k", "uselect"), False),
    (129, ["white-space-collapse"], ("k", "wscollapse"), True),
    (130, ["text-wrap-mode"], ("k", "twrap"), True),
    (131, ["text-overflow"], ("k", "toverflow"), False),
    (132, ["word-break"], ("k", "wbreak"), True),
    (133, ["overflow-wrap", "word-wrap"], ("k", "owrap"), True),
    (134, ["line-clamp", "-webkit-line-clamp"], "clamp", False),
    (135, ["box-shadow"], "t", False),
    (136, ["background"], "t", False),
    (137, ["background-image"], "t", False),
    (138, ["transform"], "t", False),
    (139, ["transform-origin"], "t", False),
    (140, ["transition"], "t", False),
    (141, ["animation"], "t", False),
    (142, ["grid-template-columns"], "t", False),
    (143, ["grid-template-rows"], "t", False),
    (144, ["grid-auto-flow"], ("k", "gflow"), False),
    (145, ["grid-auto-columns"], "t", False),
    (146, ["grid-auto-rows"], "t", False),
    (147, ["grid-column-start"], "line", False),
    (148, ["grid-column-end"], "line", False),
    (149, ["grid-row-start"], "line", False),
    (150, ["grid-row-end"], "line", False),
    (151, ["justify-items"], ("k", "ji"), False),
    (152, ["justify-self"], ("k", "ji"), False),
    (153, ["grid-template-areas"], "t", False),
]
# Names read as an existing BoxVal longhand (logical properties, horizontal-tb and ltr).
LOGICAL = [("margin-block-start", 38), ("margin-block-end", 40), ("margin-inline-start", 41),
           ("margin-inline-end", 39), ("padding-block-start", 42), ("padding-block-end", 44),
           ("padding-inline-start", 45), ("padding-inline-end", 43), ("inset-block-start", 68),
           ("inset-block-end", 70), ("inset-inline-start", 71), ("inset-inline-end", 69), ("inline-size", 32),
           ("block-size", 33), ("min-inline-size", 34), ("max-inline-size", 35), ("min-block-size", 36),
           ("max-block-size", 37)]
# Shorthands (code >= 200). Pairs: code -> (reader r, a, b): one or two values, a gets the first,
# b the second (or the first).
PAIRS = {202: ("gap", 2, 89, 90), 203: ("border-spacing", 3, 95, 96), 205: ("inset-block", 0, 68, 70),
         206: ("inset-inline", 0, 71, 69), 207: ("margin-block", 0, 38, 40), 208: ("margin-inline", 0, 41, 39),
         209: ("padding-block", 1, 42, 44), 210: ("padding-inline", 1, 45, 43),
         223: ("place-content", 4, 84, 81), 224: ("place-items", 7, 82, 151), 225: ("place-self", 5, 83, 152),
         220: ("grid-column", 6, 147, 148), 221: ("grid-row", 6, 149, 150), 226: ("grid-gap", 2, 89, 90)}
OTHER = [("flex-flow", 200), ("flex", 201), ("inset", 204), ("border-radius", 211),
         ("border-top-left-radius", 212), ("border-top-right-radius", 213), ("border-bottom-right-radius", 214),
         ("border-bottom-left-radius", 215), ("outline", 216), ("white-space", 217), ("grid-area", 222)]

TPROPS = [c for c, _, r, _ in LONG if r == "t"]
GROUPS = [("x3la", 0, 99), ("x3lb", 100, 134), ("x3lc", 135, 199)]
INH = [c for c, _, _, i in LONG if i]
MPROPS3 = [87, 89, 90, 91, 92, 93, 94, 95, 96, 123, 125]

def names_table():
    out = []
    for c, ns, _, _ in LONG:
        for n in ns: out.append((n, c))
    out += LOGICAL
    for c, (n, *_rest) in PAIRS.items(): out.append((n, c))
    out += OTHER
    return out

# ---- Spec

def spec():
    o = []
    o.append("""-- (Wave 61) Box3 mode's other properties (generated by model/gen_x3.py: do not edit).
--
-- Each longhand has a number (79 .. 99, 120 .. 153; see the README for the table) and reads one
-- word (aspect-ratio and a grid line up to three), as BoxVal.antt `blong1` does; the shorthands
-- (200 ..) expand to them. Logical properties are read as the physical ones of a horizontal
-- left-to-right writing mode (CSS Logical 1, 4). The properties kept as text (`tprop`) read as
-- kind 5: a declaration of one is always pending (like one with var(), Box3.antt `tname`), and
-- Cascade3.antt keeps its winner's text.
""")
    o.append(open(os.path.join(HERE, "..", "specs", "Box3.antt")).read().split("\n\n")[0].split("-- (Wave 61)")[0] if False else "")
    for name, words in TABLES.items():
        o.append("abbrev pub %s_table : List (List ℕ × ℕ)" % name)
        o.append("%s_table = [ %s ]\n" % (name, ", ".join("(%s, %d)" % (L(w), i) for i, w in enumerate(words))))
    o.append("abbrev pub wsp_table : List (List ℕ × ℕ)")
    o.append("wsp_table = [ %s ]\n" % ", ".join("(%s, %d)" % (L(w), v) for w, v in WS))
    o.append("abbrev pub x3_table : List (List ℕ × ℕ)")
    o.append("x3_table = [ %s ]\n" % ",\n    ".join("(%s, %d)" % (L(n), c) for n, c in names_table()))
    o.append("""-- A number not below 0, in hundredths.
abbrev pub nnum : List ℕ → Option ℕ
nnum w = cond (bn_ok (bnum w) && eqb (length (bnum w).unit) 0 && not (bnum w).neg) (Some (bmag (bnum w))) None

-- An integer (packed as BoxVal's kind 10).
abbrev pub iword : List ℕ → Option ℕ
iword w = cond (eqb (bnum w).stage 2) (Some (lenv (bnum w).neg 10 (bnum w).int)) None

-- flex-basis: `content` (kind 20), else as width.
abbrev pub basis_w : List ℕ → Option ℕ
basis_w w = cond (eq_bytes w %(content)s) (Some 335544320) (bword 1 w)

-- A gap: `normal` (kind 9), else a length or percentage not below 0.
abbrev pub gap_w : List ℕ → Option ℕ
gap_w w = cond (eq_bytes w kb_normal) (Some 150994944) (bword 3 w)

-- border-spacing: a length not below 0 (no percentage).
abbrev pub sp_w : List ℕ → Option ℕ
sp_w w = lval 4 (bnum w)

-- outline-style: border-style's keywords and `auto` (10).
abbrev pub ostyle_w : List ℕ → Option ℕ
ostyle_w w = cond (eq_bytes w kb_auto) (Some 10) (lookup w bstyle_table)

-- line-clamp: `none` (0) or an integer above 0.
abbrev pub clamp_w : List ℕ → Option ℕ
clamp_w w = cond (eq_bytes w kb_none) (Some 0)
    (cond (eqb (bnum w).stage 2 && not (bnum w).neg && ltb 0 (bnum w).int) (Some (bnum w).int) None)

-- A keyword o of the word w for property p: align-items and justify-items do not take `auto`
-- (align-self and justify-self, sharing their tables, do).
abbrev pub kwf : ℕ → List ℕ → Option ℕ → Option ℕ
kwf p w None = None
kwf p w (Some v) = cond (eq_bytes w kb_auto && (eqb p 82 || eqb p 151)) None (Some v)

-- grid-auto-flow: row (0), column (1), with dense (2, 3); dense alone is row dense.
abbrev pub gflow_ws : List (List ℕ) → Option ℕ
gflow_ws ws =
    cond (eqb (length ws) 1) (elim (lookup (word0 ws) gflow_table) [ None ↦ None | Some v ↦ Some (cond (eqb v 2) 2 v) ])
    (cond (eqb (length ws) 2)
        (elim (lookup (get_or ws 0 []) gflow_table) [
          | None ↦ None
          | Some a ↦ elim (lookup (get_or ws 1 []) gflow_table) [
              | None ↦ None
              | Some b ↦ cond (eqb a 2 && ltb b 2) (Some (b + 2)) (cond (eqb b 2 && ltb a 2) (Some (a + 2)) None) ] ])
        None)

-- aspect-ratio (CSS Box Sizing 4, 5.1): `auto` (0), a number r, or a / b, as r (or a/b) times
-- 10000 (at most 9999999); r, a and b above 0.
abbrev pub ratio : ℕ → ℕ → Option ℕ
ratio a b = cond (ltb 0 a && ltb 0 b) (Some (capm (a * 10000 / b))) None

abbrev pub ar_ws : List (List ℕ) → Option ℕ
ar_ws ws =
    cond (eqb (length ws) 1)
        (cond (eq_bytes (word0 ws) kb_auto) (Some 0) (elim (nnum (word0 ws)) [ None ↦ None | Some a ↦ ratio a 100 ]))
    (cond (eqb (length ws) 3 && eq_bytes (get_or ws 1 []) kb_slash)
        (elim (nnum (get_or ws 0 [])) [ None ↦ None | Some a ↦ elim (nnum (get_or ws 2 [])) [ None ↦ None | Some b ↦ ratio a b ] ])
        None)

-- A grid line (CSS Grid 2, 8.3, numeric forms): `auto` (0), an integer n other than 0 (n + 1000
-- for n > 0, 1000 - |n| below, at most 999 lines either way), or `span` with an integer above 0
-- (2000 + n).
abbrev pub gl_n : Bool → ℕ → Option ℕ
gl_n neg n = cond (eqb n 0 || leb 1000 n) None (Some (cond neg (1000 - n) (1000 + n)))

abbrev pub line1 : List ℕ → Option ℕ
line1 w = cond (eq_bytes w kb_auto) (Some 0) (cond (eqb (bnum w).stage 2) (gl_n (bnum w).neg (bnum w).int) None)

abbrev pub line_ws : List (List ℕ) → Option ℕ
line_ws ws =
    cond (eqb (length ws) 1) (line1 (word0 ws))
    (cond (eqb (length ws) 2 && eq_bytes (get_or ws 0 []) %(span)s && eqb (bnum (get_or ws 1 [])).stage 2
            && not (bnum (get_or ws 1 [])).neg && ltb 0 (bnum (get_or ws 1 [])).int && ltb (bnum (get_or ws 1 [])).int 1000)
        (Some (2000 + (bnum (get_or ws 1 [])).int)) None)
""" % dict(content=L("content"), span=L("span")))
    # x3long1
    def reader(c, r):
        if isinstance(r, tuple) and r[0] == "k": return "val0 (kwf %d w (lookup w %s_table))" % (c, r[1])
        if isinstance(r, tuple) and r[0] == "l": return "val0 (bword %d w)" % r[1]
        return {"n": "val0 (nnum w)", "i": "val0 (iword w)", "basis": "val0 (basis_w w)", "gapw": "val0 (gap_w w)",
                "sp": "val0 (sp_w w)", "ostyle": "val0 (ostyle_w w)", "colour": "bcolour w", "clamp": "val0 (clamp_w w)",
                "t": "Some (5, 0)", "ar": "None", "line": "None"}[r]
    o.append("-- A longhand's value of one word (aspect-ratio and grid lines: x3long), in three parts.")
    for nm, lo, hi in GROUPS:
        o.append("abbrev pub %s : ℕ → List ℕ → Option (ℕ × ℕ)" % nm)
        e = "None"
        for c, _, r, _ in reversed([x for x in LONG if lo <= x[0] <= hi]):
            e = "cond (eqb p %d) (%s)\n    (%s)" % (c, reader(c, r), e)
        o.append("%s p w =\n    " % nm + e.replace("\n    (None)", " None") + "\n")
    o.append("abbrev pub x3long1 : ℕ → List ℕ → Option (ℕ × ℕ)")
    o.append("x3long1 p w = cond (leb p 99) (x3la p w) (cond (leb p 134) (x3lb p w) (x3lc p w))\n")
    o.append("""abbrev pub x3long : ℕ → List (List ℕ) → Option (ℕ × ℕ)
x3long p ws =
    cond (eqb p 120) (val0 (ar_ws ws))
    (cond (leb 147 p && leb p 150) (val0 (line_ws ws))
    (cond (eqb p 144) (val0 (gflow_ws ws))
    (cond (eqb (length ws) 1) (x3long1 p (word0 ws)) None)))

-- The inherited ones.
abbrev pub binh3 : ℕ → Bool
binh3 p = binherited p || %s

-- The CSS-wide keywords.
abbrev pub bwide3 : ℕ → List (List ℕ) → Option (ℕ × ℕ)
bwide3 p ws =
    cond (eqb (length ws) 1)
        (cond (eq_bytes (word0 ws) k_inherit) (Some (1, 0))
        (cond (eq_bytes (word0 ws) k_initial) (Some (2, 0))
        (cond (eq_bytes (word0 ws) k_unset) (Some (cond (binh3 p) 1 2, 0)) None)))
        None

abbrev pub tprop : ℕ → Bool
tprop p = %s

-- The length class (BoxVal.antt `bclass`) a math result of property p is read with.
abbrev pub bclass3 : ℕ → ℕ
bclass3 p = cond (ltb p 79) (bclass p) (cond (eqb p 87) 1 (cond (eqb p 95 || eqb p 96 || eqb p 123) 4 (cond (eqb p 125) 5 3)))

abbrev pub mprop3 : ℕ → Bool
mprop3 p = %s
""" % (" || ".join("eqb p %d" % c for c in INH), " || ".join("eqb p %d" % c for c in TPROPS),
       " || ".join("eqb p %d" % c for c in MPROPS3)))
    o.append("""-- ---- Shorthands

-- What a pair's value is: 0 a margin, 1 a padding, 2 a gap, 3 a border spacing, 4 align-content
-- then justify-content, 5 align-self then justify-self, 7 align-items then justify-items (6, the
-- grid lines, are read by `gline`).
abbrev pub rword : ℕ → ℕ → List ℕ → Option ℕ
rword r i w =
    cond (eqb r 0) (bword 0 w) (cond (eqb r 1) (bword 3 w) (cond (eqb r 2) (gap_w w) (cond (eqb r 3) (sp_w w)
    (cond (eqb r 4) (cond (eqb i 0) (lookup w ac_table) (lookup w jc_table))
    (cond (eqb r 5) (cond (eqb i 0) (kwf 83 w (lookup w ai_table)) (kwf 152 w (lookup w ji_table)))
    (cond (eqb i 0) (kwf 82 w (lookup w ai_table)) (kwf 151 w (lookup w ji_table))))))))

abbrev pub pr_ok : ℕ → List (List ℕ) → Bool
pr_ok r ws = (eqb (length ws) 1 && is_some (rword r 0 (get_or ws 0 [])) && is_some (rword r 1 (get_or ws 0 [])))
    || (eqb (length ws) 2 && is_some (rword r 0 (get_or ws 0 [])) && is_some (rword r 1 (get_or ws 1 [])))

abbrev pub pr_at : ℕ → List (List ℕ) → ℕ → ℕ → Option (ℕ × ℕ)
pr_at r ws i j = cond (pr_ok r ws) (val0 (rword r i (get_or ws j []))) None

abbrev pub pair : ℕ → ℕ → ℕ → List (List ℕ) → Bool → List Decl
pair r a b ws imp = one a imp (opt_or (bwide3 a ws) (pr_at r ws 0 0)) ++ one b imp (opt_or (bwide3 b ws) (pr_at r ws 1 (ri (length ws))))

-- The position of the first '/' word (the length if none).
abbrev pub slash_at : List (List ℕ) → ℕ
slash_at [] = 0
slash_at (w ∷ r) = cond (eq_bytes w kb_slash) 0 (suc (slash_at r))

-- grid-column, grid-row: start [/ end]; a missing end is `auto` (CSS Grid 2, 8.4, numeric
-- forms only).
abbrev pub gline : ℕ → ℕ → List (List ℕ) → Bool → List Decl
gline a b ws imp =
    elim (bwide3 a ws) [
      | Some kv ↦ one a imp (Some kv) ++ one b imp (Some kv)
      | None ↦ elim (line_ws (take (slash_at ws) ws)) [
          | None ↦ []
          | Some s ↦ cond (eqb (slash_at ws) (length ws)) (one a imp (Some (0, s)) ++ one b imp (Some (0, 0)))
              (elim (line_ws (drop (slash_at ws + 1) ws)) [
                | None ↦ []
                | Some e ↦ one a imp (Some (0, s)) ++ one b imp (Some (0, e)) ]) ] ]

-- grid-area: row-start / column-start / row-end / column-end, one integer word each (missing
-- ones `auto`).
abbrev pub ga_ok : List (List ℕ) → Bool
ga_ok [] = true
ga_ok (w ∷ r) = (eq_bytes w kb_slash || is_some (line1 w)) && ga_ok r

abbrev pub ga_at : List (List ℕ) → ℕ → Option (ℕ × ℕ)
ga_at ws i = cond (ltb (2 * i) (length ws)) (val0 (line1 (get_or ws (2 * i) []))) (Some (0, 0))

abbrev pub ga_shape : List (List ℕ) → Bool
ga_shape ws = ga_ok ws && eqb (length ws % 2) 1 && leb (length ws) 7
    && not (eq_bytes (get_or ws 0 []) kb_slash) && (leb (length ws) 1 || eq_bytes (get_or ws 1 []) kb_slash)
    && (leb (length ws) 3 || eq_bytes (get_or ws 3 []) kb_slash) && (leb (length ws) 5 || eq_bytes (get_or ws 5 []) kb_slash)

abbrev pub garea : List (List ℕ) → Bool → List Decl
garea ws imp =
    elim (bwide3 149 ws) [
      | Some kv ↦ one 149 imp (Some kv) ++ (one 147 imp (Some kv) ++ (one 150 imp (Some kv) ++ one 148 imp (Some kv)))
      | None ↦ cond (ga_shape ws)
          (one 149 imp (ga_at ws 0) ++ (one 147 imp (ga_at ws 1) ++ (one 150 imp (ga_at ws 2) ++ one 148 imp (ga_at ws 3))))
          [] ]

-- flex-flow: a direction and a wrap, in either order, each at most once.
abbrev pub isk : List (List ℕ × ℕ) → List ℕ → Bool
isk t w = is_some (lookup w t)

abbrev pub ff_ok : List (List ℕ) → Bool
ff_ok ws = (eqb (length ws) 1 && (isk fdir_table (get_or ws 0 []) || isk fwrap_table (get_or ws 0 [])))
    || (eqb (length ws) 2 && ((isk fdir_table (get_or ws 0 []) && isk fwrap_table (get_or ws 1 []))
        || (isk fwrap_table (get_or ws 0 []) && isk fdir_table (get_or ws 1 []))))

abbrev pub ff_get : List (List ℕ × ℕ) → List (List ℕ) → ℕ
ff_get t ws = elim (lookup (get_or ws 0 []) t) [ Some v ↦ v | None ↦ elim (lookup (get_or ws 1 []) t) [ Some v ↦ v | None ↦ 0 ] ]

abbrev pub fflow : List (List ℕ) → Bool → List Decl
fflow ws imp =
    elim (bwide3 79 ws) [
      | Some kv ↦ one 79 imp (Some kv) ++ one 80 imp (Some kv)
      | None ↦ cond (ff_ok ws) (one 79 imp (Some (0, ff_get fdir_table ws)) ++ one 80 imp (Some (0, ff_get fwrap_table ws))) [] ]

-- flex (CSS Flexbox 1, 7.1): `none` (0 0 auto), `auto` (1 1 auto), or a grow number with an
-- optional shrink number right after it and a basis, before or after them, at least one of the
-- two; a missing grow or shrink is 1, a missing basis 0%. Each word is a number (1), a basis
-- (2) or neither (0).
abbrev pub fcls : List ℕ → ℕ
fcls w = cond (is_some (nnum w)) 1 (cond (is_some (basis_w w)) 2 0)

abbrev pub fpat : List (List ℕ) → ℕ
fpat ws = cond (eqb (length ws) 1) (fcls (get_or ws 0 []))
    (cond (eqb (length ws) 2) (10 + fcls (get_or ws 0 []) * 3 + fcls (get_or ws 1 []))
    (cond (eqb (length ws) 3) (30 + fcls (get_or ws 0 []) * 9 + fcls (get_or ws 1 []) * 3 + fcls (get_or ws 2 [])) 0))

abbrev pub nn : List ℕ → ℕ
nn w = elim (nnum w) [ None ↦ 0 | Some v ↦ v ]

abbrev pub bb : List ℕ → ℕ
bb w = elim (basis_w w) [ None ↦ 0 | Some v ↦ v ]

abbrev pub flex3 : ℕ → ℕ → ℕ → Bool → List Decl
flex3 g s b imp = one 85 imp (Some (0, g)) ++ (one 86 imp (Some (0, s)) ++ one 87 imp (Some (0, b)))

abbrev pub flex_of : List (List ℕ) → Bool → List Decl
flex_of ws imp =
    let w0 = get_or ws 0 [] in
    let w1 = get_or ws 1 [] in
    let w2 = get_or ws 2 [] in
    cond (eqb (length ws) 1 && eq_bytes w0 kb_none) (flex3 0 0 0 imp)
    (cond (eqb (length ws) 1 && eq_bytes w0 kb_auto) (flex3 100 100 0 imp)
    (cond (eqb (fpat ws) 1) (flex3 (nn w0) 100 33554432 imp)
    (cond (eqb (fpat ws) 2) (flex3 100 100 (bb w0) imp)
    (cond (eqb (fpat ws) 14) (flex3 (nn w0) (nn w1) 33554432 imp)
    (cond (eqb (fpat ws) 15) (flex3 (nn w0) 100 (bb w1) imp)
    (cond (eqb (fpat ws) 17) (flex3 (nn w1) 100 (bb w0) imp)
    (cond (eqb (fpat ws) 44) (flex3 (nn w0) (nn w1) (bb w2) imp)
    (cond (eqb (fpat ws) 52) (flex3 (nn w1) (nn w2) (bb w0) imp) []))))))))

abbrev pub flexd : List (List ℕ) → Bool → List Decl
flexd ws imp = elim (bwide3 85 ws) [ Some kv ↦ one 85 imp (Some kv) ++ (one 86 imp (Some kv) ++ one 87 imp (Some kv)) | None ↦ flex_of ws imp ]

-- Four values (top, right, bottom, left) from p, read as BoxVal.antt `quad` with q.
abbrev pub quad3 : ℕ → ℕ → List (List ℕ) → Bool → List Decl
quad3 q p ws imp =
    one p imp (opt_or (bwide3 p ws) (quad_at q ws 0))
    ++ (one (p + 1) imp (opt_or (bwide3 (p + 1) ws) (quad_at q ws (ri (length ws))))
    ++ (one (p + 2) imp (opt_or (bwide3 (p + 2) ws) (quad_at q ws (bottom_i (length ws))))
    ++ one (p + 3) imp (opt_or (bwide3 (p + 3) ws) (quad_at q ws (side (length ws))))))

-- border-radius (CSS Backgrounds 3, 5.1): BoxVal reads the horizontal radii without '/'; here the
-- vertical radii (91 .. 94), the same; with ' / ', the horizontal radii before and the vertical
-- after.
abbrev pub radius3 : List (List ℕ) → Bool → List Decl
radius3 ws imp =
    cond (ltb (slash_at ws) (length ws))
        (cond (ltb 0 (slash_at ws) && ltb (slash_at ws + 1) (length ws))
            (quad3 1 74 (take (slash_at ws) ws) imp ++ quad3 1 91 (drop (slash_at ws + 1) ws) imp) [])
        (quad3 1 91 ws imp)

-- A corner (k: 0 top left, 1 top right, 2 bottom right, 3 bottom left): one radius (BoxVal reads
-- the horizontal), or a horizontal and a vertical.
abbrev pub corner3 : ℕ → List (List ℕ) → Bool → List Decl
corner3 k ws imp =
    cond (eqb (length ws) 2 && is_some (bword 3 (get_or ws 0 [])) && is_some (bword 3 (get_or ws 1 [])))
        (one (74 + k) imp (val0 (bword 3 (get_or ws 0 []))) ++ one (91 + k) imp (val0 (bword 3 (get_or ws 1 []))))
        (one (91 + k) imp (opt_or (bwide3 (91 + k) ws) (cond (eqb (length ws) 1) (val0 (bword 3 (get_or ws 0 []))) None)))

-- outline (CSS UI 4, 3.1): a width, a style and a colour, as border's.
abbrev pub outline3 : List (List ℕ) → Bool → List Decl
outline3 ws imp =
    one 123 imp (opt_or (bwide3 123 ws) (bd_wr ws (foldl bd_step bd0 ws)))
    ++ (one 122 imp (opt_or (bwide3 122 ws) (bd_sr ws (foldl bd_step bd0 ws)))
    ++ one 124 imp (opt_or (bwide3 124 ws) (bd_cr ws (foldl bd_step bd0 ws))))

-- white-space (CSS Text 4, 3): its longhands white-space-collapse and text-wrap-mode.
abbrev pub wspace3 : List (List ℕ) → Bool → List Decl
wspace3 ws imp =
    elim (bwide3 129 ws) [
      | Some kv ↦ one 129 imp (Some kv) ++ one 130 imp (Some kv)
      | None ↦ cond (eqb (length ws) 1)
          (elim (lookup (word0 ws) wsp_table) [
            | None ↦ []
            | Some v ↦ one 129 imp (Some (0, v / 10)) ++ one 130 imp (Some (0, v % 10)) ]) [] ]

@@X3PAIR@@
abbrev pub x3short : ℕ → List (List ℕ) → Bool → List Decl
x3short c ws imp =
    cond (eqb c 200) (fflow ws imp)
    (cond (eqb c 201) (flexd ws imp)
    (cond (eqb c 204) (quad3 0 68 ws imp)
    (cond (eqb c 211) (radius3 ws imp)
    (cond (leb 212 c && leb c 215) (corner3 (c - 212) ws imp)
    (cond (eqb c 216) (outline3 ws imp)
    (cond (eqb c 217) (wspace3 ws imp)
    (cond (eqb c 220) (gline 147 148 ws imp)
    (cond (eqb c 221) (gline 149 150 ws imp)
    (cond (eqb c 222) (garea ws imp) (x3pair c ws imp))))))))))

abbrev pub x3expand : ℕ → List (List ℕ) → Bool → List Decl
x3expand c ws imp =
    cond (ltb c 79) (bexpand c ws imp)
    (cond (ltb c 200) (one c imp (opt_or (bwide3 c ws) (x3long c ws))) (x3short c ws imp))
""")
    ps = [(c, r, a, b) for c, (n, r, a, b) in sorted(PAIRS.items()) if r != 6]
    o[-1] = o[-1].replace("@@X3PAIR@@", "abbrev pub x3pair : ℕ → List (List ℕ) → Bool → List Decl\nx3pair c ws imp =\n" + "".join("    (cond (eqb c %d) (pair %d %d %d ws imp)\n" % x for x in ps) + "    []" + ")" * len(ps) + "\n")
    MP = [(c, a, b) for c, (n, r, a, b) in sorted(PAIRS.items()) if r <= 3]
    e = "None"
    for c, a, b in reversed(MP):
        e = "cond (eqb c %d) (Some (%d, %d)) (%s)" % (c, a, b, e)
    o.append("""-- The pairs whose values may be math functions: their two longhands.
abbrev pub pair_ab : ℕ → Option (ℕ × ℕ)
pair_ab c = """ + e + """

-- The word of longhand p in a value ws of the shorthand (or longhand) c, for math functions
-- (Box3.antt `lword`): a longhand's one word, inset's as BoxVal's quads, a pair's, border-radius
-- without '/' its vertical radii, a corner's radii.
abbrev pub lword_p : ℕ → ℕ → List (List ℕ) → Option (List ℕ)
lword_p p c ws = elim (pair_ab c) [
  | None ↦ None
  | Some ab ↦ cond (leb 1 (length ws) && leb (length ws) 2)
      (cond (eqb p ab.0) (Some (get_or ws 0 [])) (cond (eqb p ab.1) (Some (get_or ws (ri (length ws)) [])) None)) None ]

abbrev pub q4 : ℕ → ℕ → List (List ℕ) → Option (List ℕ)
q4 b p ws = cond (leb b p && ltb p (b + 4) && leb 1 (length ws) && leb (length ws) 4)
    (Some (get_or ws (cond (eqb (p - b) 0) 0 (cond (eqb (p - b) 1) (ri (length ws)) (cond (eqb (p - b) 2) (bottom_i (length ws)) (side (length ws))))) [])) None

abbrev pub lword_x3 : ℕ → ℕ → List (List ℕ) → Option (List ℕ)
lword_x3 c p ws =
    cond (eqb c p && eqb (length ws) 1) (Some (word0 ws))
    (cond (eqb c 204) (q4 68 p ws)
    (cond (eqb c 211) (cond (eqb (slash_at ws) (length ws)) (q4 91 p ws) None)
    (cond (leb 212 c && leb c 215)
        (cond (eqb p (c - 121)) (cond (eqb (length ws) 1) (Some (word0 ws)) (cond (eqb (length ws) 2) (Some (get_or ws 1 [])) None))
        (cond (eqb p (c - 138) && eqb (length ws) 2) (Some (get_or ws 0 [])) None))
    (lword_p p c ws))))

abbrev pub x3_code : List (List ℕ) → Option ℕ
x3_code nws = cond (eqb (length nws) 1) (lookup (word0 nws) x3_table) None

-- The box3 declarations of a name and value beyond BoxVal's.
abbrev pub x3decls_for : ℕ → List (List ℕ) → List Decl
x3decls_for c ws = cond (has_word k_bang (body ws)) [] (x3expand c (body ws) (imp_of ws))

abbrev pub x3_of : List ℕ → List ℕ → List Decl
x3_of name val = elim (x3_code (words name)) [ None ↦ [] | Some c ↦ x3decls_for c (words val) ]
""")
    return "\n".join(o)

# ---- Code

def rs(s): return 'b"' + s + '"'

def code():
    o = ['''//! (Wave 61) Box3 mode's other properties (`specs/X3.antt`; generated by model/gen_x3.py: do
//! not edit). Each function equals the spec function of the same name.

use crate::boxval::{bclass, bcolour, bd_fold, bd_cr, bd_sr, bd_wr, bexpand, binherited, bmag, bn_ok, bnum, bstyle_kw, bword, capm, lenv, lval, quad_at, ri};
use crate::bytes::{copy, has_word, same, words};
use crate::value::{bottom_i, firsts, imp_of, is_some, one, opt_or, side, val0, word, word0};
use crate::Decl;

ghost { from native.List use get_or };
ghost { from std.List use foldl };
''']
    def kwfn(fname, spec_t, pairs):
        o.append("pub(crate) fn %s(w: &[u8]) -> Option<u32>\n    ensures { result ≡ specs.lookup w.now specs.%s }\n{" % (fname, spec_t))
        for w, v in pairs:
            o.append("    if same(w, %s) {\n        return Some(%d);\n    }" % (rs(w), v))
        o.append("    None\n}\n")
    for name, words in TABLES.items():
        kwfn(name + "_kw", name + "_table", [(w, i) for i, w in enumerate(words)])
    kwfn("ws_kw", "wsp_table", WS)
    kwfn("x3_kw", "x3_table", names_table())
    o.append('''fn nnum(w: &[u8]) -> Option<u32>
    ensures { result ≡ specs.nnum w.now }
{
    let n = bnum(w);
    if bn_ok(&n) && n.unit.len() == 0 && !n.neg { Some(bmag(&n)) } else { None }
}

fn iword(w: &[u8]) -> Option<u32>
    ensures { result ≡ specs.iword w.now }
{
    let n = bnum(w);
    if n.stage == 2 { Some(lenv(n.neg, 10, n.int)) } else { None }
}

fn basis_w(w: &[u8]) -> Option<u32>
    ensures { result ≡ specs.basis_w w.now }
{
    if same(w, b"content") { Some(335544320) } else { bword(1, w) }
}

fn gap_w(w: &[u8]) -> Option<u32>
    ensures { result ≡ specs.gap_w w.now }
{
    if same(w, b"normal") { Some(150994944) } else { bword(3, w) }
}

fn sp_w(w: &[u8]) -> Option<u32>
    ensures { result ≡ specs.sp_w w.now }
{
    let n = bnum(w);
    lval(4, &n)
}

fn ostyle_w(w: &[u8]) -> Option<u32>
    ensures { result ≡ specs.ostyle_w w.now }
{
    if same(w, b"auto") { Some(10) } else { bstyle_kw(w) }
}

fn clamp_w(w: &[u8]) -> Option<u32>
    ensures { result ≡ specs.clamp_w w.now }
{
    if same(w, b"none") {
        return Some(0);
    }
    let n = bnum(w);
    if n.stage == 2 && !n.neg && 0 < n.int { Some(n.int) } else { None }
}

fn kwf(p: u8, w: &[u8], o: Option<u32>) -> Option<u32>
    ensures { result ≡ specs.kwf p w.now o }
{
    match o {
        None => None,
        Some(v) => if same(w, b"auto") && (p == 82 || p == 151) { None } else { Some(v) },
    }
}

fn ratio(a: u32, b: u32) -> Option<u32>
    ensures { result ≡ specs.ratio a b }
{
    if 0 < a && 0 < b { Some(capm((a as u64) * 10000 / (b as u64))) } else { None }
}

fn ar_ws(ws: &[Vec<u8>]) -> Option<u32>
    ensures { result ≡ specs.ar_ws ws.now }
{
    if ws.len() == 1 {
        if same(word0(ws), b"auto") {
            return Some(0);
        }
        return match nnum(word0(ws)) {
            None => None,
            Some(a) => ratio(a, 100),
        };
    }
    if ws.len() == 3 && same(word(ws, 1), b"/") {
        return match nnum(word(ws, 0)) {
            None => None,
            Some(a) => match nnum(word(ws, 2)) {
                None => None,
                Some(b) => ratio(a, b),
            },
        };
    }
    None
}

fn gl_n(neg: bool, n: u32) -> Option<u32>
    ensures { result ≡ specs.gl_n neg n }
{
    if n == 0 || 1000 <= n { None } else { Some(if neg { 1000 - n } else { 1000 + n }) }
}

fn line1(w: &[u8]) -> Option<u32>
    ensures { result ≡ specs.line1 w.now }
{
    if same(w, b"auto") {
        return Some(0);
    }
    let n = bnum(w);
    if n.stage == 2 { gl_n(n.neg, n.int) } else { None }
}

fn line_ws(ws: &[Vec<u8>]) -> Option<u32>
    ensures { result ≡ specs.line_ws ws.now }
{
    if ws.len() == 1 {
        return line1(word0(ws));
    }
    if ws.len() == 2 && same(word(ws, 0), b"span") {
        let n = bnum(word(ws, 1));
        if n.stage == 2 && !n.neg && 0 < n.int && n.int < 1000 {
            return Some(2000 + n.int);
        }
    }
    None
}
''')
    def creader(c, r):
        if isinstance(r, tuple) and r[0] == "k": return "val0(kwf(%d, w, %s_kw(w)))" % (c, r[1])
        if isinstance(r, tuple) and r[0] == "l": return "val0(bword(%d, w))" % r[1]
        return {"n": "val0(nnum(w))", "i": "val0(iword(w))", "basis": "val0(basis_w(w))", "gapw": "val0(gap_w(w))",
                "sp": "val0(sp_w(w))", "ostyle": "val0(ostyle_w(w))", "colour": "bcolour(w)", "clamp": "val0(clamp_w(w))",
                "t": "Some((5, 0))", "ar": "None", "line": "None"}[r]
    for nm, lo, hi in GROUPS:
        o.append("fn %s(p: u8, w: &[u8]) -> Option<(u8, u32)>\n    ensures { result ≡ specs.%s p w.now }\n{" % (nm, nm))
        for c, _, r, _ in [x for x in LONG if lo <= x[0] <= hi]:
            o.append("    if p == %d {\n        return %s;\n    }" % (c, creader(c, r)))
        o.append("    None\n}\n")
    o.append("fn x3long1(p: u8, w: &[u8]) -> Option<(u8, u32)>\n    ensures { result ≡ specs.x3long1 p w.now }\n{\n    if p <= 99 {\n        x3la(p, w)\n    } else if p <= 134 {\n        x3lb(p, w)\n    } else {\n        x3lc(p, w)\n    }\n}\n")
    o.append('''fn x3long(p: u8, ws: &[Vec<u8>]) -> Option<(u8, u32)>
    ensures { result ≡ specs.x3long p ws.now }
{
    if p == 120 {
        val0(ar_ws(ws))
    } else if 147 <= p && p <= 150 {
        val0(line_ws(ws))
    } else if p == 144 {
        val0(gflow_ws(ws))
    } else if ws.len() == 1 {
        x3long1(p, word0(ws))
    } else {
        None
    }
}

fn binh3(p: u8) -> bool
    ensures { result ≡ specs.binh3 p }
{
    binherited(p) || %s
}

fn bwide3(p: u8, ws: &[Vec<u8>]) -> Option<(u8, u32)>
    ensures { result ≡ specs.bwide3 p ws.now }
{
    if ws.len() != 1 {
        None
    } else if same(word0(ws), b"inherit") {
        Some((1, 0))
    } else if same(word0(ws), b"initial") {
        Some((2, 0))
    } else if same(word0(ws), b"unset") {
        Some((if binh3(p) { 1 } else { 2 }, 0))
    } else {
        None
    }
}

/// Whether property p is kept as text (`specs.tprop`).
pub(crate) fn tprop(p: u32) -> bool
    ensures { result ≡ specs.tprop p }
{
    %s
}

/// The length class a math result of property p is read with (`specs.bclass3`).
pub(crate) fn bclass3(p: u8) -> u32
    ensures { result ≡ specs.bclass3 p }
{
    if p < 79 {
        bclass(p)
    } else if p == 87 {
        1
    } else if p == 95 || p == 96 || p == 123 {
        4
    } else if p == 125 {
        5
    } else {
        3
    }
}

pub(crate) fn mprop3(p: u8) -> bool
    ensures { result ≡ specs.mprop3 p }
{
    %s
}
''' % (" || ".join("p == %d" % c for c in INH), " || ".join("p == %d" % c for c in TPROPS),
       " || ".join("p == %d" % c for c in MPROPS3)))
    o.append('''fn rword(r: u32, i: usize, w: &[u8]) -> Option<u32>
    ensures { result ≡ specs.rword r i w.now }
{
    if r == 0 {
        bword(0, w)
    } else if r == 1 {
        bword(3, w)
    } else if r == 2 {
        gap_w(w)
    } else if r == 3 {
        sp_w(w)
    } else if r == 4 {
        if i == 0 { ac_kw(w) } else { jc_kw(w) }
    } else if r == 5 {
        if i == 0 { kwf(83, w, ai_kw(w)) } else { kwf(152, w, ji_kw(w)) }
    } else if i == 0 {
        kwf(82, w, ai_kw(w))
    } else {
        kwf(151, w, ji_kw(w))
    }
}

fn gflow_ws(ws: &[Vec<u8>]) -> Option<u32>
    ensures { result ≡ specs.gflow_ws ws.now }
{
    if ws.len() == 1 {
        return match gflow_kw(word0(ws)) {
            None => None,
            Some(v) => Some(if v == 2 { 2 } else { v }),
        };
    }
    if ws.len() == 2 {
        return match gflow_kw(word(ws, 0)) {
            None => None,
            Some(a) => match gflow_kw(word(ws, 1)) {
                None => None,
                Some(b) => {
                    if a == 2 && b < 2 {
                        Some(b + 2)
                    } else if b == 2 && a < 2 {
                        Some(a + 2)
                    } else {
                        None
                    }
                }
            },
        };
    }
    None
}

fn pr_ok(r: u32, ws: &[Vec<u8>]) -> bool
    ensures { result ≡ specs.pr_ok r ws.now }
{
    (ws.len() == 1 && is_some(rword(r, 0, word(ws, 0))) && is_some(rword(r, 1, word(ws, 0))))
        || (ws.len() == 2 && is_some(rword(r, 0, word(ws, 0))) && is_some(rword(r, 1, word(ws, 1))))
}

fn pr_at(r: u32, ws: &[Vec<u8>], i: usize, j: usize) -> Option<(u8, u32)>
    ensures { result ≡ specs.pr_at r ws.now i j }
{
    if pr_ok(r, ws) { val0(rword(r, i, word(ws, j))) } else { None }
}

fn pair(out: &mut Vec<Decl>, r: u32, a: u8, b: u8, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.pair r a b ws.now imp }
{
    one(out, a, imp, opt_or(bwide3(a, ws), pr_at(r, ws, 0, 0)));
    one(out, b, imp, opt_or(bwide3(b, ws), pr_at(r, ws, 1, ri(ws.len()))));
}

fn slash_at(ws: &[Vec<u8>]) -> usize
    ensures { result ≡ specs.slash_at ws.now }
    ensures bound { result ≤ length ws.now }
{
    let mut i = 0;
    while i < ws.len() {
        if same(ws[i].as_slice(), b"/") {
            return i;
        }
        i += 1;
    }
    i
}

fn rest(ws: &[Vec<u8>], n: usize) -> &[Vec<u8>]
    requires { n ≤ length ws.now }
    ensures { result.now ≡ drop n ws.now }
{
    &ws[n..]
}

fn gline(out: &mut Vec<Decl>, a: u8, b: u8, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.gline a b ws.now imp }
{
    match bwide3(a, ws) {
        Some(kv) => {
            one(out, a, imp, Some(kv));
            one(out, b, imp, Some(kv));
        }
        None => {
            let i = slash_at(ws);
            match line_ws(firsts(ws, i)) {
                None => {}
                Some(s) => {
                    if i == ws.len() {
                        one(out, a, imp, Some((0, s)));
                        one(out, b, imp, Some((0, 0)));
                    } else {
                        match line_ws(rest(ws, i + 1)) {
                            None => {}
                            Some(e) => {
                                one(out, a, imp, Some((0, s)));
                                one(out, b, imp, Some((0, e)));
                            }
                        }
                    }
                }
            }
        }
    }
}

fn ga_ok(ws: &[Vec<u8>]) -> bool
    ensures { result ≡ specs.ga_ok ws.now }
{
    for w in ws {
        if !(same(w.as_slice(), b"/") || is_some(line1(w.as_slice()))) {
            return false;
        }
    }
    true
}

fn ga_at(ws: &[Vec<u8>], i: usize) -> Option<(u8, u32)>
    requires { i ≤ 3 }
    ensures { result ≡ specs.ga_at ws.now i }
{
    if 2 * i < ws.len() { val0(line1(word(ws, 2 * i))) } else { Some((0, 0)) }
}

fn ga_shape(ws: &[Vec<u8>]) -> bool
    ensures { result ≡ specs.ga_shape ws.now }
{
    let n = ws.len();
    ga_ok(ws) && n % 2 == 1 && n <= 7 && !same(word(ws, 0), b"/") && (n <= 1 || same(word(ws, 1), b"/"))
        && (n <= 3 || same(word(ws, 3), b"/")) && (n <= 5 || same(word(ws, 5), b"/"))
}

fn garea(out: &mut Vec<Decl>, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.garea ws.now imp }
{
    match bwide3(149, ws) {
        Some(kv) => {
            one(out, 149, imp, Some(kv));
            one(out, 147, imp, Some(kv));
            one(out, 150, imp, Some(kv));
            one(out, 148, imp, Some(kv));
        }
        None => {
            if ga_shape(ws) {
                one(out, 149, imp, ga_at(ws, 0));
                one(out, 147, imp, ga_at(ws, 1));
                one(out, 150, imp, ga_at(ws, 2));
                one(out, 148, imp, ga_at(ws, 3));
            }
        }
    }
}

fn ff_ok(ws: &[Vec<u8>]) -> bool
    ensures { result ≡ specs.ff_ok ws.now }
{
    let a = word(ws, 0);
    let b = word(ws, 1);
    (ws.len() == 1 && (is_some(fdir_kw(a)) || is_some(fwrap_kw(a))))
        || (ws.len() == 2 && ((is_some(fdir_kw(a)) && is_some(fwrap_kw(b))) || (is_some(fwrap_kw(a)) && is_some(fdir_kw(b)))))
}

fn ff_dir(ws: &[Vec<u8>]) -> u32
    ensures { result ≡ specs.ff_get specs.fdir_table ws.now }
{
    match fdir_kw(word(ws, 0)) {
        Some(v) => v,
        None => match fdir_kw(word(ws, 1)) {
            Some(v) => v,
            None => 0,
        },
    }
}

fn ff_wrap(ws: &[Vec<u8>]) -> u32
    ensures { result ≡ specs.ff_get specs.fwrap_table ws.now }
{
    match fwrap_kw(word(ws, 0)) {
        Some(v) => v,
        None => match fwrap_kw(word(ws, 1)) {
            Some(v) => v,
            None => 0,
        },
    }
}

fn fflow(out: &mut Vec<Decl>, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.fflow ws.now imp }
{
    match bwide3(79, ws) {
        Some(kv) => {
            one(out, 79, imp, Some(kv));
            one(out, 80, imp, Some(kv));
        }
        None => {
            if ff_ok(ws) {
                one(out, 79, imp, Some((0, ff_dir(ws))));
                one(out, 80, imp, Some((0, ff_wrap(ws))));
            }
        }
    }
}

fn fcls(w: &[u8]) -> usize
    ensures { result ≡ specs.fcls w.now }
    ensures bound { result ≤ 2 }
{
    if is_some(nnum(w)) { 1 } else if is_some(basis_w(w)) { 2 } else { 0 }
}

fn fpat(ws: &[Vec<u8>]) -> usize
    ensures { result ≡ specs.fpat ws.now }
{
    if ws.len() == 1 {
        fcls(word(ws, 0))
    } else if ws.len() == 2 {
        10 + fcls(word(ws, 0)) * 3 + fcls(word(ws, 1))
    } else if ws.len() == 3 {
        30 + fcls(word(ws, 0)) * 9 + fcls(word(ws, 1)) * 3 + fcls(word(ws, 2))
    } else {
        0
    }
}

fn nn(w: &[u8]) -> u32
    ensures { result ≡ specs.nn w.now }
{
    match nnum(w) {
        None => 0,
        Some(v) => v,
    }
}

fn bb(w: &[u8]) -> u32
    ensures { result ≡ specs.bb w.now }
{
    match basis_w(w) {
        None => 0,
        Some(v) => v,
    }
}

fn flex3(out: &mut Vec<Decl>, g: u32, s: u32, b: u32, imp: bool)
    ensures { out.new ≡ out.old ++ specs.flex3 g s b imp }
{
    one(out, 85, imp, Some((0, g)));
    one(out, 86, imp, Some((0, s)));
    one(out, 87, imp, Some((0, b)));
}

fn flex_of(out: &mut Vec<Decl>, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.flex_of ws.now imp }
{
    let w0 = word(ws, 0);
    let w1 = word(ws, 1);
    let w2 = word(ws, 2);
    let f = fpat(ws);
    if ws.len() == 1 && same(w0, b"none") {
        flex3(out, 0, 0, 0, imp);
    } else if ws.len() == 1 && same(w0, b"auto") {
        flex3(out, 100, 100, 0, imp);
    } else if f == 1 {
        flex3(out, nn(w0), 100, 33554432, imp);
    } else if f == 2 {
        flex3(out, 100, 100, bb(w0), imp);
    } else if f == 14 {
        flex3(out, nn(w0), nn(w1), 33554432, imp);
    } else if f == 15 {
        flex3(out, nn(w0), 100, bb(w1), imp);
    } else if f == 17 {
        flex3(out, nn(w1), 100, bb(w0), imp);
    } else if f == 44 {
        flex3(out, nn(w0), nn(w1), bb(w2), imp);
    } else if f == 52 {
        flex3(out, nn(w1), nn(w2), bb(w0), imp);
    }
}

fn flexd(out: &mut Vec<Decl>, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.flexd ws.now imp }
{
    match bwide3(85, ws) {
        Some(kv) => {
            one(out, 85, imp, Some(kv));
            one(out, 86, imp, Some(kv));
            one(out, 87, imp, Some(kv));
        }
        None => flex_of(out, ws, imp),
    }
}

fn quad3(out: &mut Vec<Decl>, q: u32, p: u8, ws: &[Vec<u8>], imp: bool)
    requires { p ≤ 200 }
    ensures { out.new ≡ out.old ++ specs.quad3 q p ws.now imp }
{
    one(out, p, imp, opt_or(bwide3(p, ws), quad_at(q, ws, 0)));
    one(out, p + 1, imp, opt_or(bwide3(p + 1, ws), quad_at(q, ws, ri(ws.len()))));
    one(out, p + 2, imp, opt_or(bwide3(p + 2, ws), quad_at(q, ws, bottom_i(ws.len()))));
    one(out, p + 3, imp, opt_or(bwide3(p + 3, ws), quad_at(q, ws, side(ws.len()))));
}

fn radius3(out: &mut Vec<Decl>, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.radius3 ws.now imp }
{
    let i = slash_at(ws);
    if i < ws.len() {
        if 0 < i && i + 1 < ws.len() {
            quad3(out, 1, 74, firsts(ws, i), imp);
            quad3(out, 1, 91, rest(ws, i + 1), imp);
        }
    } else {
        quad3(out, 1, 91, ws, imp);
    }
}

fn corner3(out: &mut Vec<Decl>, k: u8, ws: &[Vec<u8>], imp: bool)
    requires { k ≤ 3 }
    ensures { out.new ≡ out.old ++ specs.corner3 k ws.now imp }
{
    if ws.len() == 2 && is_some(bword(3, word(ws, 0))) && is_some(bword(3, word(ws, 1))) {
        one(out, 74 + k, imp, val0(bword(3, word(ws, 0))));
        one(out, 91 + k, imp, val0(bword(3, word(ws, 1))));
    } else {
        let v = if ws.len() == 1 { val0(bword(3, word(ws, 0))) } else { None };
        one(out, 91 + k, imp, opt_or(bwide3(91 + k, ws), v));
    }
}

fn outline3(out: &mut Vec<Decl>, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.outline3 ws.now imp }
{
    let r = bd_fold(ws);
    one(out, 123, imp, opt_or(bwide3(123, ws), bd_wr(ws, r)));
    one(out, 122, imp, opt_or(bwide3(122, ws), bd_sr(ws, r)));
    one(out, 124, imp, opt_or(bwide3(124, ws), bd_cr(ws, r)));
}

fn wspace3(out: &mut Vec<Decl>, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.wspace3 ws.now imp }
{
    match bwide3(129, ws) {
        Some(kv) => {
            one(out, 129, imp, Some(kv));
            one(out, 130, imp, Some(kv));
        }
        None => {
            if ws.len() == 1 {
                match ws_kw(word0(ws)) {
                    None => {}
                    Some(v) => {
                        one(out, 129, imp, Some((0, v / 10)));
                        one(out, 130, imp, Some((0, v % 10)));
                    }
                }
            }
        }
    }
}

fn x3expand(out: &mut Vec<Decl>, c: u32, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.x3expand c ws.now imp }
{
    if c < 79 {
        bexpand(out, c, ws, imp);
    } else if c < 200 {
        let p = c as u8;
        one(out, p, imp, opt_or(bwide3(p, ws), x3long(p, ws)));
    } else {
        x3short(out, c, ws, imp);
    }
}

fn x3short(out: &mut Vec<Decl>, c: u32, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.x3short c ws.now imp }
{
    if c == 0 {
    } else if c == 200 {
        fflow(out, ws, imp);
    } else if c == 201 {
        flexd(out, ws, imp);
    } else if c == 204 {
        quad3(out, 0, 68, ws, imp);
    } else if c == 211 {
        radius3(out, ws, imp);
    } else if 212 <= c && c <= 215 {
        corner3(out, (c - 212) as u8, ws, imp);
    } else if c == 216 {
        outline3(out, ws, imp);
    } else if c == 217 {
        wspace3(out, ws, imp);
    } else if c == 220 {
        gline(out, 147, 148, ws, imp);
    } else if c == 221 {
        gline(out, 149, 150, ws, imp);
    } else if c == 222 {
        garea(out, ws, imp);
    } else {
        x3pair(out, c, ws, imp);
    }
}

fn x3pair(out: &mut Vec<Decl>, c: u32, ws: &[Vec<u8>], imp: bool)
    ensures { out.new ≡ out.old ++ specs.x3pair c ws.now imp }
{
    if c == 0 {
''')
    for c, (n, r, a, b) in sorted(PAIRS.items()):
        if r == 6: continue
        o.append("    } else if c == %d {\n        pair(out, %d, %d, %d, ws, imp);" % (c, r, a, b))
    o.append('''    }
}

fn pair_ab(c: u32) -> Option<(u8, u8)>
    ensures { result ≡ specs.pair_ab c }
{
PAIRAB}

fn lword_p(p: u32, c: u32, ws: &[Vec<u8>]) -> Option<Vec<u8>>
    ensures { result ≡ specs.lword_p p c ws.now }
{
    match pair_ab(c) {
        None => None,
        Some(ab) => {
            if 1 <= ws.len() && ws.len() <= 2 {
                if p == ab.0 as u32 {
                    Some(copy(word(ws, 0)))
                } else if p == ab.1 as u32 {
                    Some(copy(word(ws, ri(ws.len()))))
                } else {
                    None
                }
            } else {
                None
            }
        }
    }
}

fn q4(b: u32, p: u32, ws: &[Vec<u8>]) -> Option<Vec<u8>>
    requires { b ≤ 200 }
    ensures { result ≡ specs.q4 b p ws.now }
{
    if b <= p && p < b + 4 && 1 <= ws.len() && ws.len() <= 4 {
        let n = ws.len();
        let i = if p - b == 0 { 0 } else if p - b == 1 { ri(n) } else if p - b == 2 { bottom_i(n) } else { side(n) };
        Some(copy(word(ws, i)))
    } else {
        None
    }
}

/// The word of longhand p in the value of the box3 property c (`specs.lword_x3`).
pub(crate) fn lword_x3(c: u32, p: u32, ws: &[Vec<u8>]) -> Option<Vec<u8>>
    ensures { result ≡ specs.lword_x3 c p ws.now }
{
    if c == p && ws.len() == 1 {
        Some(copy(word0(ws)))
    } else if c == 204 {
        q4(68, p, ws)
    } else if c == 211 {
        if slash_at(ws) == ws.len() { q4(91, p, ws) } else { None }
    } else if 212 <= c && c <= 215 {
        if p == c - 121 {
            if ws.len() == 1 { Some(copy(word0(ws))) } else if ws.len() == 2 { Some(copy(word(ws, 1))) } else { None }
        } else if p == c - 138 && ws.len() == 2 {
            Some(copy(word(ws, 0)))
        } else {
            None
        }
    } else {
        lword_p(p, c, ws)
    }
}

/// The number of a box3 property's name (`specs.x3_code`).
pub(crate) fn x3_code(nws: &[Vec<u8>]) -> Option<u32>
    ensures { result ≡ specs.x3_code nws.now }
{
    if nws.len() == 1 { x3_kw(word0(nws)) } else { None }
}

/// Adds the box3 declarations of a name and value beyond BoxVal's (`specs.x3_of`) to `out`.
pub(crate) fn x3_of(out: &mut Vec<Decl>, name: &[u8], val: &[u8])
    ensures { out.new ≡ out.old ++ specs.x3_of name.now val.now }
{
    let nws = words(name);
    match x3_code(nws.as_slice()) {
        None => {}
        Some(c) => {
            let ws = words(val);
            let imp = imp_of(ws.as_slice());
            let b = if imp { firsts(ws.as_slice(), ws.len() - 2) } else { ws.as_slice() };
            if has_word(b"!", b) {
                return;
            }
            x3expand(out, c, b, imp);
        }
    }
}
''')
    MP = [(c, a, b) for c, (n, r, a, b) in sorted(PAIRS.items()) if r <= 3]
    pa = "".join("    if c == %d {\n        return Some((%d, %d));\n    }\n" % (c, a, b) for c, a, b in MP) + "    None\n"
    return "\n".join(o).replace("PAIRAB", pa)

# ---- Resolution (spliced into Cascade3.antt and cascade3.rt between the gen_x3 markers)
# struct -> [(field, prop, how, inh, ini_spec, ini_code)]; how: "v" value_of, "l" len3, "w" outline width,
# "c" outline colour.
LZ = ("lpx 0", "lpx(0)")
FIELDS = {
    "Flex3": [("direction", 79, "v", False, "0"), ("wrap", 80, "v", False, "0"),
              ("justify_content", 81, "v", False, "0"), ("align_items", 82, "v", False, "0"),
              ("align_self", 83, "v", False, "10"), ("align_content", 84, "v", False, "0"),
              ("grow", 85, "v", False, "0"), ("shrink", 86, "v", False, "100"),
              ("basis", 87, "l", False, ("lauto", "lauto()")), ("order", 88, "l", False, ("mk_len 10 false 0", "mk_len(10, false, 0)")),
              ("row_gap", 89, "l", False, ("lnormal", "lnormal()")), ("column_gap", 90, "l", False, ("lnormal", "lnormal()"))],
    "Grid3": [("auto_flow", 144, "v", False, "0"), ("column_start", 147, "v", False, "0"),
              ("column_end", 148, "v", False, "0"), ("row_start", 149, "v", False, "0"),
              ("row_end", 150, "v", False, "0"), ("justify_items", 151, "v", False, "12"),
              ("justify_self", 152, "v", False, "13")],
    "Deco3": [("radius_v_tl", 91, "l", False, LZ), ("radius_v_tr", 92, "l", False, LZ),
              ("radius_v_br", 93, "l", False, LZ), ("radius_v_bl", 94, "l", False, LZ),
              ("spacing_h", 95, "l", True, LZ), ("spacing_v", 96, "l", True, LZ),
              ("border_collapse", 97, "v", True, "0"), ("table_layout", 98, "v", False, "0"),
              ("caption_side", 99, "v", True, "0"), ("aspect_ratio", 120, "v", False, "0"),
              ("object_fit", 121, "v", False, "0"), ("outline_style", 122, "v", False, "0"),
              ("outline_width", 123, "w", False, "0"), ("outline_color", 124, "c", False, "0"),
              ("outline_offset", 125, "l", False, LZ)],
    "Ui3": [("cursor", 126, "v", True, "0"), ("pointer_events", 127, "v", True, "0"),
            ("user_select", 128, "v", False, "0"), ("ws_collapse", 129, "v", True, "0"),
            ("text_wrap", 130, "v", True, "0"), ("text_overflow", 131, "v", False, "0"),
            ("word_break", 132, "v", True, "0"), ("overflow_wrap", 133, "v", True, "0"),
            ("line_clamp", 134, "v", False, "0")],
}
LOW = {"Flex3": "flex", "Grid3": "grid", "Deco3": "deco", "Ui3": "ui"}
NWIN = 154

def tb(b): return "true" if b else "false"

def res_spec():
    o = ["-- BEGIN gen_x3 tables (model/gen_x3.py writes this part)",
         "-- The winners and texts to start box3 from: one per property 0 .. %d." % (NWIN - 1),
         "abbrev pub wins0b3 : List Win",
         "wins0b3 = replicate %d win0" % NWIN, "",
         "abbrev pub txs3 : List Var",
         "txs3 = replicate %d var0" % NWIN, "-- END gen_x3 tables"]
    o.append("-- BEGIN gen_x3 resolve")
    for st, fs in FIELDS.items():
        lo = LOW[st]
        o.append("abbrev pub %sr : List Win → List Var → %s → BoxStyle → %s" % (lo, st, st))
        parts = []
        for f, p, how, inh, ini in fs:
            if how == "v": e = "value_of ws %d %s %s par.%s" % (p, tb(inh), ini, f)
            elif how == "l": e = "len3 ws xs %d %s (%s) par.%s b.font_size b.root_size b.vw b.vh" % (p, tb(inh), ini[0], f)
            elif how == "w": e = "bwid3 ws xs 123 (value_of ws 122 false 0 par.outline_style) par.outline_width b.font_size b.root_size b.vw b.vh"
            else: e = "bcol ws 124 par.outline_color b.base.color"
            parts.append("    %s = %s" % (f, e))
        o.append("%sr ws xs par b = record {\n%s }\n" % (lo, ";\n".join(parts)))
        o.append("abbrev pub %s0 : %s" % (lo, st))
        o.append("%s0 = record { %s }\n" % (lo, "; ".join("%s = %s" % (f, ini[0] if isinstance(ini, tuple) else ini) for f, p, how, inh, ini in fs)))
    o.append("-- END gen_x3 resolve")
    t = "\n".join(o)
    i = t.index("-- END gen_x3 tables") + len("-- END gen_x3 tables")
    return t[:i], t[i + 1:]

def res_code():
    o = ["// BEGIN gen_x3 (model/gen_x3.py writes this part)",
         "fn wins0b3() -> Vec<Win>\n    ensures { result ≡ specs.wins0b3 }\n{\n    let mut v = Vec::new();\n    let mut i: usize = 0;\n    while i < %d {\n        v.push(win0());\n        i += 1;\n    }\n    v\n}\n" % NWIN]
    o.append("fn txs3() -> Vec<Var>\n    ensures { result ≡ specs.txs3 }\n{\n    let mut v = Vec::new();\n    let mut i: usize = 0;\n    while i < %d {\n        v.push(var0());\n        i += 1;\n    }\n    v\n}\n" % NWIN)
    for st, fs in FIELDS.items():
        lo = LOW[st]
        o.append("fn %sr(ws: &[Win], xs: &[Var], par: &%s, b: &BoxStyle) -> %s\n    ensures { result ≡ specs.%sr ws.now xs.now par.now b.now }\n{" % (lo, st, st, lo))
        o.append("    %s {" % st)
        for f, p, how, inh, ini in fs:
            if how == "v": e = "value(ws, %d, %s, %s, par.%s)" % (p, tb(inh), ini, f)
            elif how == "l": e = "len3(ws, xs, %d, %s, %s, par.%s, b.font_size, b.root_size, b.vw, b.vh)" % (p, tb(inh), ini[1], f)
            elif how == "w": e = "bwid3(ws, xs, 123, value(ws, 122, false, 0, par.outline_style), par.outline_width, b.font_size, b.root_size, b.vw, b.vh)"
            else: e = "bcol(ws, 124, par.outline_color, b.base.color)"
            o.append("        %s: %s," % (f, e))
        o.append("    }\n}\n")
        o.append("fn %s0() -> %s\n    ensures { result ≡ specs.%s0 }\n{" % (lo, st, lo))
        o.append("    %s { %s }\n}\n" % (st, ", ".join("%s: %s" % (f, ini[1] if isinstance(ini, tuple) else ini) for f, p, how, inh, ini in fs)))
    o.append("// END gen_x3")
    return "\n".join(o)

def res_struct():
    o = []
    docs = {"Flex3": "(Wave 61) The flexbox properties of a box3 style (README: \"Box3\").",
            "Grid3": "(Wave 61) The grid placement and alignment properties of a box3 style.",
            "Deco3": "(Wave 61) Vertical radii, table, aspect, object-fit and outline properties of a box3 style.",
            "Ui3": "(Wave 61) The text and user interface keywords of a box3 style."}
    for st, fs in FIELDS.items():
        o.append("/// %s\n#[derive(Clone, Copy)]\npub struct %s {" % (docs[st], st))
        for f, p, how, inh, ini in fs:
            o.append("    pub %s: %s," % (f, "Len" if how == "l" else "u32"))
        o.append("}\n")
    return "\n".join(o)

def splice(path, text, begin, end):
    s = open(path).read()
    if begin in s:
        a = s.index(begin); b = s.index(end) + len(end)
        s = s[:a] + text + s[b:]
    else:
        s = s.rstrip("\n") + "\n\n" + text + "\n"
    open(path, "w").write(s)

if __name__ == "__main__":
    hdr = open(os.path.join(HERE, "x3_hdr.txt")).read()
    import sys
    sd, cd = (sys.argv[1], sys.argv[1]) if len(sys.argv) > 1 else (os.path.join(HERE, "..", "specs"), os.path.join(HERE, "..", "src"))
    open(os.path.join(sd, "X3.antt"), "w").write(hdr + spec())
    open(os.path.join(cd, "x3.rt"), "w").write(code())
    if len(sys.argv) == 1:
        ta, tb_ = res_spec()
        splice(os.path.join(sd, "Cascade3.antt"), ta, "-- BEGIN gen_x3 tables", "-- END gen_x3 tables")
        splice(os.path.join(sd, "Cascade3.antt"), tb_, "-- BEGIN gen_x3 resolve", "-- END gen_x3 resolve")
        splice(os.path.join(cd, "cascade3.rt"), res_code(), "// BEGIN gen_x3", "// END gen_x3")
        splice(os.path.join(cd, "lib.rt"), "// BEGIN gen_x3 structs\n" + res_struct() + "// END gen_x3 structs", "// BEGIN gen_x3 structs", "// END gen_x3 structs")
