#!/usr/bin/env python3
"""Writes the tree builder's name sets twice, as Rattle (src/words.rt) and as AnTT
(specs/Words.antt), from the lists below (the HTML standard's lists, 13.2.4 and 13.2.6), so the
two cannot differ by a typo. Run from system/dom: python3 gen/words.py."""
import os

def L(s):
    return s.split()

SETS = [
    # (code and spec name, doc, names)
    ("n_special", "The standard's \"special\" category, HTML elements (13.2.4.3).", L(
        "address applet area article aside base basefont bgsound blockquote body br button caption center col "
        "colgroup dd details dir div dl dt embed fieldset figcaption figure footer form frame frameset h1 h2 "
        "h3 h4 h5 h6 head header hgroup hr html iframe img input keygen li link listing main marquee menu "
        "meta nav noembed noframes noscript object ol p param plaintext pre script search section select "
        "source style summary table tbody td template textarea tfoot th thead title tr track ul wbr xmp")),
    ("n_math_ip", "MathML text integration points.", L("mi mo mn ms mtext")),
    ("n_math_special", "MathML elements in \"special\" and in every scope's boundary.", L("mi mo mn ms mtext annotation-xml")),
    ("n_svg_special", "SVG elements in \"special\" and in every scope's boundary (names as adjusted).", L("foreignObject desc title")),
    ("n_heading", "h1 to h6.", L("h1 h2 h3 h4 h5 h6")),
    ("n_implied", "Elements whose end tags are implied (generate implied end tags).", L("dd dt li optgroup option p rb rp rt rtc")),
    ("n_implied_all", "The same, thoroughly (for `template`).", L("dd dt li optgroup option p rb rp rt rtc caption colgroup tbody td tfoot th thead tr")),
    ("n_scope", "HTML elements that bound \"in scope\".", L("applet caption html table td th marquee object template")),
    ("n_blocks", "In-body start tags that close a p in button scope, then insert.", L(
        "address article aside blockquote center details dialog dir div dl fieldset figcaption figure footer "
        "header hgroup main menu nav ol p search section summary ul")),
    ("n_end_blocks", "In-body end tags that close their element if in scope.", L(
        "address article aside blockquote button center details dialog dir div dl fieldset figcaption figure "
        "footer header hgroup listing main menu nav ol pre search section summary ul")),
    ("n_head_start", "Start tags processed by the in-head rules from body and after head.", L(
        "base basefont bgsound link meta noframes script style template title")),
    ("n_head_void", "In-head start tags inserted and popped at once.", L("base basefont bgsound link meta")),
    ("n_head_raw", "In-head start tags whose content is text (the text mode).", L("title noframes style script")),
    ("n_noscript_head", "In-head-noscript start tags processed by the in-head rules.", L("basefont bgsound link meta noframes style")),
    ("n_breakout", "Start tags that leave foreign content.", L(
        "b big blockquote body br center code dd div dl dt em embed h1 h2 h3 h4 h5 h6 head hr i img li "
        "listing menu meta nobr ol p pre ruby s small span strong strike sub sup table tt u ul var")),
    ("n_table_ish", "Current nodes under which insertion is foster-parented, and table text starts.", L("table tbody tfoot thead tr")),
    ("n_cellish", "Start tags that close a caption or a cell.", L("caption col colgroup tbody td tfoot th thead tr")),
    ("n_body_ignore", "In-body start tags that are ignored.", L("caption col colgroup frame head tbody td tfoot th thead tr")),
    ("n_body_void", "In-body void start tags that reconstruct and clear frameset-ok.", L("area br embed img keygen wbr")),
    ("n_table_end_ignore", "In-table end tags that are ignored.", L("body caption col colgroup html tbody td tfoot th thead tr")),
    ("n_caption_end_ignore", "In-caption end tags that are ignored.", L("body col colgroup html tbody td tfoot th thead tr")),
    ("n_tbody_end_ignore", "In-table-body end tags that are ignored.", L("body caption col colgroup html td th tr")),
    ("n_row_end_ignore", "In-row end tags that are ignored.", L("body caption col colgroup html td th")),
    ("n_cell_end_ignore", "In-cell end tags that are ignored.", L("body caption col colgroup html")),
    ("n_cell_end_close", "In-cell end tags that close the cell if their element is in table scope.", L("table tbody tfoot thead tr")),
    ("n_tbody_start_close", "In-table-body start tags that close the section.", L("caption col colgroup tbody tfoot thead")),
    ("n_row_start_close", "In-row start tags that close the row.", L("caption col colgroup tbody tfoot thead tr")),
    ("n_select_table", "Tags that close a select in a table.", L("caption table tbody tfoot thead tr td th")),
    ("n_tmpl_table", "In-template start tags that switch to in table.", L("caption colgroup tbody tfoot thead")),
    ("n_tsections", "Table sections.", L("tbody tfoot thead")),
    ("n_cells", "Table cells.", L("td th")),
    ("n_dddt", "dd and dt.", L("dd dt")),
    ("n_ruby_base", "rb and rtc.", L("rb rtc")),
    ("n_ruby_text", "rp and rt.", L("rp rt")),
    ("n_after_head_end", "End tags after head (and before head, before html) acted on as anything else.", L("body html br")),
    ("n_before_end", "End tags before html and before head acted on as anything else.", L("head body html br")),
    ("n_ctx_table", "The table context (clear the stack back to it).", L("table template html")),
    ("n_ctx_tbody", "The table body context.", L("tbody tfoot thead template html")),
    ("n_ctx_row", "The table row context.", L("tr template html")),
    ("n_aao", "applet, marquee, object.", L("applet marquee object")),
    ("n_li_skip", "Special elements the li/dd/dt walk passes.", L("address div p")),
    ("n_font_attr", "Attributes that make a font tag leave foreign content.", L("color face size")),
    ("n_raw_ctx", "Fragment contexts whose content html's tokenizer cannot read as markup.", L(
        "title textarea style xmp iframe noembed noframes script plaintext")),
    ("n_select_reprocess", "In-select start tags that close the select and are reprocessed.", L("input keygen textarea")),
    ("n_frameset_ok_keep", "In-body void start tags that keep frameset-ok.", L("param source track")),
]

SVG_TAGS = L("altGlyph altGlyphDef altGlyphItem animateColor animateMotion animateTransform clipPath feBlend "
             "feColorMatrix feComponentTransfer feComposite feConvolveMatrix feDiffuseLighting "
             "feDisplacementMap feDistantLight feDropShadow feFlood feFuncA feFuncB feFuncG feFuncR "
             "feGaussianBlur feImage feMerge feMergeNode feMorphology feOffset fePointLight "
             "feSpecularLighting feSpotLight feTile feTurbulence foreignObject glyphRef linearGradient "
             "radialGradient textPath")
SVG_ATTRS = L("attributeName attributeType baseFrequency baseProfile calcMode clipPathUnits diffuseConstant "
              "edgeMode filterUnits glyphRef gradientTransform gradientUnits kernelMatrix kernelUnitLength "
              "keyPoints keySplines keyTimes lengthAdjust limitingConeAngle markerHeight markerUnits "
              "markerWidth maskContentUnits maskUnits numOctaves pathLength patternContentUnits "
              "patternTransform patternUnits pointsAtX pointsAtY pointsAtZ preserveAlpha "
              "preserveAspectRatio primitiveUnits refX refY repeatCount repeatDur requiredExtensions "
              "requiredFeatures specularConstant specularExponent spreadMethod startOffset stdDeviation "
              "stitchTiles surfaceScale systemLanguage tableValues targetX targetY textLength viewBox "
              "viewTarget xChannelSelector yChannelSelector zoomAndPan")

QUIRKS_PREFIXES = [p.lower() for p in (
    "+//Silmaril//dtd html Pro v0r11 19970101//", "-//AS//DTD HTML 3.0 asWedit + extensions//",
    "-//AdvaSoft Ltd//DTD HTML 3.0 asWedit + extensions//", "-//IETF//DTD HTML 2.0 Level 1//",
    "-//IETF//DTD HTML 2.0 Level 2//", "-//IETF//DTD HTML 2.0 Strict Level 1//",
    "-//IETF//DTD HTML 2.0 Strict Level 2//", "-//IETF//DTD HTML 2.0 Strict//",
    "-//IETF//DTD HTML 2.0//", "-//IETF//DTD HTML 2.1E//", "-//IETF//DTD HTML 3.0//",
    "-//IETF//DTD HTML 3.2 Final//", "-//IETF//DTD HTML 3.2//", "-//IETF//DTD HTML 3//",
    "-//IETF//DTD HTML Level 0//", "-//IETF//DTD HTML Level 1//", "-//IETF//DTD HTML Level 2//",
    "-//IETF//DTD HTML Level 3//", "-//IETF//DTD HTML Strict Level 0//",
    "-//IETF//DTD HTML Strict Level 1//", "-//IETF//DTD HTML Strict Level 2//",
    "-//IETF//DTD HTML Strict Level 3//", "-//IETF//DTD HTML Strict//", "-//IETF//DTD HTML//",
    "-//Metrius//DTD Metrius Presentational//",
    "-//Microsoft//DTD Internet Explorer 2.0 HTML Strict//",
    "-//Microsoft//DTD Internet Explorer 2.0 HTML//",
    "-//Microsoft//DTD Internet Explorer 2.0 Tables//",
    "-//Microsoft//DTD Internet Explorer 3.0 HTML Strict//",
    "-//Microsoft//DTD Internet Explorer 3.0 HTML//",
    "-//Microsoft//DTD Internet Explorer 3.0 Tables//", "-//Netscape Comm. Corp.//DTD HTML//",
    "-//Netscape Comm. Corp.//DTD Strict HTML//", "-//O'Reilly and Associates//DTD HTML 2.0//",
    "-//O'Reilly and Associates//DTD HTML Extended 1.0//",
    "-//O'Reilly and Associates//DTD HTML Extended Relaxed 1.0//",
    "-//SQ//DTD HTML 2.0 HoTMetaL + extensions//",
    "-//SoftQuad Software//DTD HoTMetaL PRO 6.0::19990601::extensions to HTML 4.0//",
    "-//SoftQuad//DTD HoTMetaL PRO 4.0::19971010::extensions to HTML 4.0//",
    "-//Spyglass//DTD HTML 2.0 Extended//", "-//Sun Microsystems Corp.//DTD HotJava HTML//",
    "-//Sun Microsystems Corp.//DTD HotJava Strict HTML//", "-//W3C//DTD HTML 3 1995-03-24//",
    "-//W3C//DTD HTML 3.2 Draft//", "-//W3C//DTD HTML 3.2 Final//", "-//W3C//DTD HTML 3.2//",
    "-//W3C//DTD HTML 3.2S Draft//", "-//W3C//DTD HTML 4.0 Frameset//",
    "-//W3C//DTD HTML 4.0 Transitional//", "-//W3C//DTD HTML Experimental 19960712//",
    "-//W3C//DTD HTML Experimental 970421//", "-//W3C//DTD W3 HTML//",
    "-//W3O//DTD W3 HTML 3.0//", "-//WebTechs//DTD Mozilla HTML 2.0//",
    "-//WebTechs//DTD Mozilla HTML//")]

# Single words the builder's code compares with (beside those in the sets).
WORDS = L("a b html head body p li dd dt form button nobr table caption colgroup col tbody tfoot thead tr "
          "td th select option optgroup hr input image img textarea xmp iframe noembed noscript plaintext "
          "pre listing math svg template frameset frame noframes style script title ruby rtc type hidden "
          "br font mglyph malignmark annotation-xml encoding foreignObject desc keygen applet marquee object "
          "definitionurl definitionURL area wbr embed param source track public system")
EXTRA = ["text/html", "application/xhtml+xml", "-//w3o//dtd w3 html strict 3.0//en//",
         "-/w3c/dtd html 4.0 transitional/en", "http://www.ibm.com/data/dtd/v11/ibmxhtml1-transitional.dtd",
         "-//w3c//dtd html 4.01 frameset//", "-//w3c//dtd html 4.01 transitional//",
         "-//w3c//dtd xhtml 1.0 frameset//", "-//w3c//dtd xhtml 1.0 transitional//", "[CDATA[", "]]"]


def wname(w):
    """The spec name of a word."""
    if all(c.isalnum() or c == "-" for c in w) and w[0].isalpha():
        return ("w_" if w == w.lower() else "v_") + w
    return None


def lit(w):
    return "b\"" + w.replace("\\", "\\\\").replace("\"", "\\\"") + "\""


def nums(w):
    return "[ " + ", ".join(str(b) for b in w.encode()) + " ]"


def main():
    words = {}
    order = []

    def need(w):
        if w not in words:
            words[w] = wname(w) or ("x_%d" % len(order))
            order.append(w)
        return words[w]

    for _, _, ns in SETS:
        for w in ns:
            need(w)
    for w in WORDS + EXTRA:
        need(w)
    for w in SVG_TAGS + SVG_ATTRS:
        need(w)
        need(w.lower())
    for w in QUIRKS_PREFIXES:
        need(w)

    rt = ["//! The tree builder's name sets (generated by gen/words.py from the HTML standard's lists;",
          "//! do not edit by hand). Each function equals its namesake in specs/Words.antt.", "",
          "use crate::names::same;", "use crate::attrs::starts;", "use crate::names::copy;", ""]
    an = ["-- The tree builder's name sets (generated by gen/words.py from the HTML standard's lists;",
          "-- do not edit by hand): words, sets of words, and the SVG/MathML name fixes.", "",
          "from RattleGenerated.Prelude use Bool, List, false, true, ℕ, cond, ◌||◌, ◌∷◌, []",
          "from Rattle.html.specs.Bytes use same",
          "from Rattle.doc.specs.Format use starts", ""]
    for w in order:
        an.append("-- %s" % w)
        an.append("abbrev pub %s : List ℕ" % words[w])
        an.append("%s = %s" % (words[w], nums(w)))
    an.append("")

    def chain(name, doc, ns, arg="n"):
        rt.append("/// %s" % doc)
        rt.append("pub fn %s(%s: &[u8]) -> bool" % (name, arg))
        rt.append("    ensures { result ≡ specs.%s %s.now }" % (name, arg))
        rt.append("{")
        rt.append("    " + "\n        || ".join("same(%s, %s)" % (arg, lit(w)) for w in ns))
        rt.append("}")
        rt.append("")
        an.append("-- %s" % doc)
        an.append("abbrev pub %s : List ℕ → Bool" % name)
        an.append("%s %s = %s" % (name, arg, "\n    || ".join("same %s %s" % (arg, words[w]) for w in ns)))
        an.append("")

    for name, doc, ns in SETS:
        chain(name, doc, ns)

    def fix(name, doc, pairs):
        rt.append("/// %s" % doc)
        rt.append("pub fn %s(n: &[u8]) -> Vec<u8>" % name)
        rt.append("    ensures { result ≡ specs.%s n.now }" % name)
        rt.append("{")
        for lo, up in pairs:
            rt.append("    if same(n, %s) {" % lit(lo))
            rt.append("        return copy(%s);" % lit(up))
            rt.append("    }")
        rt.append("    copy(n)")
        rt.append("}")
        rt.append("")
        an.append("-- %s" % doc)
        an.append("abbrev pub %s : List ℕ → List ℕ" % name)
        body = "n"
        for lo, up in reversed(pairs):
            body = "cond (same n %s) %s (%s)" % (words[lo], words[up], body)
        an.append("%s n = %s" % (name, body))
        an.append("")

    fix("fix_svg_tag", "An SVG element's name with the standard's case (lower-case names otherwise kept).",
        [(w.lower(), w) for w in SVG_TAGS])
    fix("fix_svg_attr", "An SVG attribute's name with the standard's case.", [(w.lower(), w) for w in SVG_ATTRS])

    rt.append("/// A lower-cased public identifier that starts with one of the standard's quirky prefixes.")
    rt.append("pub fn quirky_prefix(p: &[u8]) -> bool")
    rt.append("    ensures { result ≡ specs.quirky_prefix p.now }")
    rt.append("{")
    rt.append("    " + "\n        || ".join("starts(%s, p)" % lit(w) for w in QUIRKS_PREFIXES))
    rt.append("}")
    an.append("-- A lower-cased public identifier that starts with one of the standard's quirky prefixes.")
    an.append("abbrev pub quirky_prefix : List ℕ → Bool")
    an.append("quirky_prefix p = %s" % "\n    || ".join("starts %s p" % words[w] for w in QUIRKS_PREFIXES))
    an.append("")

    here = os.path.dirname(os.path.abspath(__file__))
    open(os.path.join(here, "..", "src", "words.rt"), "w").write("\n".join(rt))
    open(os.path.join(here, "..", "specs", "Words.antt"), "w").write("\n".join(an))
    # the word table for writing other specs by hand
    open(os.path.join(here, "words.txt"), "w").write("\n".join("%s %s" % (words[w], w) for w in order) + "\n")


if __name__ == "__main__":
    main()
