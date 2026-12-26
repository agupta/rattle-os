#!/usr/bin/env python3
"""Informative only: the trees local Chrome builds for a list of inputs, in reftree.py's format.

One headless Chrome run (file://, every host name mapped to nothing, no network) loads a page
whose script parses each input with DOMParser (scripting off, as dom's builder) or, for a
fragment case, with a context element (`Range.createContextualFragment` on an element of that
name in a document of its own), and writes the trees into the page; `--dump-dom` prints it.
Nothing is installed or fetched.

    python3 chrome_tree.py CASES.json OUT.json   (CASES: [[input, context or null], ...])
"""
import json, os, subprocess, sys, tempfile

JS = r"""
function esc(s){return s;}
function dump(node, depth, out){
  for (const c of node.childNodes) {
    const pad = '| ' + '  '.repeat(depth);
    if (c.nodeType === 1) {
      let pre = '';
      if (c.namespaceURI === 'http://www.w3.org/2000/svg') pre = 'svg ';
      else if (c.namespaceURI === 'http://www.w3.org/1998/Math/MathML') pre = 'math ';
      out.push(pad + '<' + pre + c.localName + '>');
      const as = [];
      for (const a of c.attributes) as.push([a.name, a.value]);
      as.sort((x, y) => x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : 0);
      for (const [k, v] of as) out.push(pad + '  ' + k + '="' + v + '"');
      dump(c.localName === 'template' && c.content ? c.content : c, depth + 1, out);
    } else if (c.nodeType === 3) {
      out.push(pad + '"' + c.data + '"');
    } else if (c.nodeType === 8) {
      out.push(pad + '<!-- ' + c.data + ' -->');
    }
  }
  return out;
}
const res = [];
for (const [src, ctx] of CASES) {
  let out;
  try {
    if (ctx === null) {
      const d = new DOMParser().parseFromString(src, 'text/html');
      out = dump(d, 0, []).join('\n');
    } else {
      const d = document.implementation.createHTMLDocument('');
      const el = ctx === 'svg' ? d.createElementNS('http://www.w3.org/2000/svg', 'svg') : ctx === 'math' ? d.createElementNS('http://www.w3.org/1998/Math/MathML', 'math') : d.createElement(ctx);
      d.body.appendChild(el);
      el.innerHTML = src;
      out = dump(ctx === 'template' ? el.content : el, 0, []).join('\n');
    }
  } catch (e) { out = 'ERROR ' + e; }
  res.push(out);
}
document.getElementById('out').textContent = JSON.stringify(res);
"""


def run(cases):
    with tempfile.TemporaryDirectory(dir="/tmp/claude-1000/s/640752285673/scratchpad/tree") as tmp:
        page = os.path.join(tmp, "p.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write("<!doctype html><meta charset=utf-8><pre id=out></pre><script>const CASES = "
                    + json.dumps(cases).replace("</", "<\\/") + ";\n" + JS + "</script>")
        out = subprocess.run(
            ["timeout", "120", "google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox",
             "--no-first-run", "--disable-extensions", "--no-proxy-server",
             "--host-resolver-rules=MAP * ~NOTFOUND", "--user-data-dir=" + os.path.join(tmp, "u"),
             "--dump-dom", "file://" + page],
            capture_output=True, timeout=150).stdout.decode("utf-8")
    a = out.index('<pre id="out">') + len('<pre id="out">')
    b = out.index("</pre>", a)
    import html
    return json.loads(html.unescape(out[a:b]))


if __name__ == "__main__":
    cases = json.load(open(sys.argv[1]))
    json.dump(run(cases), open(sys.argv[2], "w"), indent=0)
