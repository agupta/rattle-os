#!/usr/bin/env python3
"""The regex corpus: hand-written cases (corpus/cases.txt) and random ones, checked against node.

    gen/corpus.py          write src/corpus.rt from corpus/expected.json
    gen/corpus.py --node   first run every case through /usr/bin/node to remake corpus/expected.json

Run from system/regex. Node is used only here, offline: for each case it compiles the pattern
with `new RegExp`, sets `lastIndex` to the start (adding the `g` flag unless `y` is given) and
calls `exec` with the `d` flag, which gives each group's span. The generated tests ask the same
of `compile` and `exec` and require the same answer: a syntax error, no match, or the same
match start, end and every group's span (in UTF-16 code units).

gen/cases.py holds the hand-written cases: (pattern, flags, input, start) as Python strings.
"""
import json
import os
import random
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
corpus = os.path.join(root, "corpus")

NODE_SCRIPT = r"""
const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const out = cases.map(([p, f, input, start]) => {
  let re;
  let fl = f;
  if (!fl.includes('d')) fl += 'd';
  if (!fl.includes('g') && !fl.includes('y')) fl += 'g';
  try { re = new RegExp(p, fl); } catch (e) { return {err: true}; }
  re.lastIndex = start;
  const m = re.exec(input);
  if (m === null) return {none: true};
  return {a: m.index, e: m.index + m[0].length,
          g: m.indices.slice(1).map(x => x === undefined ? null : x)};
});
process.stdout.write(JSON.stringify(out));
"""


NODE_REPLACE = r"""
const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(cases.map(([p, f, input, t]) => input.replace(new RegExp(p, f), t))));
"""


def run_node(script, data):
    r = subprocess.run(["/usr/bin/node", "-e", script], input=json.dumps(data).encode(),
                       capture_output=True, timeout=600)
    if r.returncode != 0:
        sys.stderr.write(r.stderr.decode())
        sys.exit(1)
    return json.loads(r.stdout)


def literal(data: bytes) -> str:
    out = []
    for b in data:
        c = chr(b)
        if c == "\\":
            out.append("\\\\")
        elif c == '"':
            out.append('\\"')
        elif 32 <= b < 127:
            out.append(c)
        else:
            out.append("\\x%02x" % b)
    return 'b"' + "".join(out) + '"'


def hand_cases():
    sys.path.insert(0, here)
    sys.dont_write_bytecode = True
    import cases
    return [list(c) for c in cases.CASES]


# ---- Random patterns over a small alphabet

def rand_atom(r, depth, groups):
    k = r.random()
    if depth <= 0 or k < 0.35:
        return r.choice(["a", "b", "a", "b", "c", ".", "[ab]", "[^a]", "\\w", "\\s", "[a-c]", "A", "B"])
    if k < 0.55:
        groups[0] += 1
        return "(" + rand_alt(r, depth - 1, groups) + ")"
    if k < 0.65:
        return "(?:" + rand_alt(r, depth - 1, groups) + ")"
    if k < 0.72:
        return "(?=" + rand_alt(r, depth - 1, groups) + ")"
    if k < 0.77:
        return "(?!" + rand_alt(r, depth - 1, groups) + ")"
    if k < 0.85 and groups[0] > 0:
        return "\\%d" % r.randint(1, groups[0])
    if k < 0.9:
        return r.choice(["^", "$", "\\b", "\\B"])
    groups[0] += 1
    return "(" + rand_alt(r, depth - 1, groups) + ")"


def rand_quant(r):
    q = r.choice(["", "", "", "*", "+", "?", "{2}", "{1,2}", "{0,}", "{2,3}"])
    if q and r.random() < 0.35:
        q += "?"
    return q


def rand_seq(r, depth, groups):
    n = r.randint(1, 3)
    out = ""
    for _ in range(n):
        a = rand_atom(r, depth, groups)
        if a not in ("^", "$", "\\b", "\\B"):
            a += rand_quant(r)
        out += a
    return out


def rand_alt(r, depth, groups):
    s = rand_seq(r, depth, groups)
    if r.random() < 0.3:
        s += "|" + rand_seq(r, depth, groups)
    return s


def random_cases(n, seed):
    r = random.Random(seed)
    cases = []
    for _ in range(n):
        p = rand_alt(r, 3, [0])
        fl = r.choice(["", "", "", "i", "m", "s", "y", "im"])
        inp = "".join(r.choice("aabbcAB \n") for _ in range(r.randint(0, 8)))
        start = r.choice([0, 0, 0, 1, 2])
        cases.append([p, fl, inp, start])
    return cases


def all_cases():
    return hand_cases() + random_cases(1500, 32)


def main():
    cases = all_cases()
    exp_path = os.path.join(corpus, "expected.json")
    rep_path = os.path.join(corpus, "replace.json")
    sys.path.insert(0, here)
    import cases as hand
    reps = [list(r) for r in hand.REPLACE]
    if "--node" in sys.argv:
        with open(exp_path, "w") as f:
            json.dump(run_node(NODE_SCRIPT, cases), f)
        with open(rep_path, "w") as f:
            json.dump(run_node(NODE_REPLACE, reps), f)
    expected = json.load(open(exp_path))
    rep_expected = json.load(open(rep_path))
    assert len(rep_expected) == len(reps), "rerun with --node"
    assert len(expected) == len(cases), "rerun with --node"
    lines = [
        "//! The corpus (generated by gen/corpus.py from gen/cases.py, random cases and node's",
        "//! answers in corpus/expected.json): compile and exec give node's result on every case.",
        "",
        "use crate::tests::{is_error, matches, no_match, replaced, U};",
        "",
    ]
    per = 40
    for t in range(0, len(cases), per):
        lines += ["#[test]", "#[partial]", "fn corpus_%03d() {" % (t // per)]
        for (p, fl, inp, start), want in zip(cases[t:t + per], expected[t:t + per]):
            pb = literal(p.encode("utf-8", "surrogatepass"))
            fb = literal(fl.encode())
            ib = literal(inp.encode("utf-8", "surrogatepass"))
            note = "    // %s" % json.dumps([p, fl, inp, start])
            lines.append(note)
            if "err" in want:
                lines.append("    assert!(is_error(%s, %s));" % (pb, fb))
            elif "none" in want:
                lines.append("    assert!(no_match(%s, %s, %s, %d));" % (pb, fb, ib, start))
            else:
                gs = []
                for g in want["g"]:
                    gs += ["U", "U"] if g is None else [str(g[0]), str(g[1])]
                lines.append("    assert!(matches(%s, %s, %s, %d, %d, %d, &[%s]));"
                             % (pb, fb, ib, start, want["a"], want["e"], ", ".join(gs)))
        lines += ["}", ""]
    lines += ["#[test]", "#[partial]", "fn corpus_replace() {"]
    for (p, fl, inp, t), want in zip(reps, rep_expected):
        enc = lambda x: literal(x.encode("utf-8", "surrogatepass"))
        lines.append("    // %s" % json.dumps([p, fl, inp, t]))
        lines.append("    assert!(replaced(%s, %s, %s, %s, %s));" % (enc(p), enc(fl), enc(inp), enc(t), enc(want)))
    lines += ["}", ""]
    with open(os.path.join(root, "src", "corpus.rt"), "w") as f:
        f.write("\n".join(lines))
    print("%d cases, %d tests; %d replace cases" % (len(cases), (len(cases) + per - 1) // per, len(reps)))


if __name__ == "__main__":
    main()
