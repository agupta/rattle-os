#!/usr/bin/env python3
"""Mutation checks: each mutation breaks the engine or compiler in one place; the build must fail.
Run from anywhere: gen/mutate.py [NAME ...]. Each file is restored after its build."""
import subprocess, shutil, sys, os
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
M = [
 ("empty-iteration-allowed", "system/regex/src/engine.rt", "if mn == 0 && s.pos == p {", "if mn == 0 && s.pos == p && false {"),
 ("parser-loop-fuel", "system/regex/src/parse.rt", "        fuel -= 1;\n", "", 2),
 ("seq-order", "system/regex/src/engine.rt", "            k.push(Item::Run(j2));\n            k.push(Item::Run(j1));", "            k.push(Item::Run(j1));\n            k.push(Item::Run(j2));"),
 ("greedy-order", "system/regex/src/engine.rt", "    if q.greedy {\n        let saved", "    if !q.greedy {\n        let saved"),
 ("neg-lookahead", "system/regex/src/engine.rt", "        Res::Failed => {\n            if neg {\n                (Next::Go(s), left)", "        Res::Failed => {\n            if !neg {\n                (Next::Go(s), left)"),
 ("lookahead-keeps-pos", "system/regex/src/engine.rt", "                t.pos = s.pos;\n", ""),
 ("budget-reports-failed", "system/regex/src/engine.rt", "            return (Res::Exhausted, 0);", "            return (Res::Failed, 0);"),
 ("sticky-ignored", "system/regex/src/engine.rt", "if re.flags.sticky || i >= input.len() {", "if i >= input.len() {"),
 ("capture-end", "system/regex/src/engine.rt", "        s.caps[k] = Some((p, e));", "        s.caps[k] = Some((p, p));"),
 ("case-fold-dropped", "system/regex/src/engine.rt", "    let ok = canon(fl, c) == canon(fl, unit(w, s.pos));", "    let ok = c == unit(w, s.pos);"),
 ("class-negation", "system/regex/src/engine.rt", "    let ok = if neg { !inside } else { inside };", "    let ok = inside;"),
 ("clear-skipped", "system/regex/src/engine.rt", "        s.caps[lo] = None;\n", ""),
 ("wf-check-weak", "system/regex/src/compile.rt", "        FNode::FAlt(j, k) => j < i && k < i,", "        FNode::FAlt(j, k) => j < i,"),
]
names = sys.argv[1:] or [m[0] for m in M]
for m in M:
    name, f, old, new = m[:4]
    nth = m[4] if len(m) > 4 else None
    if name not in names: continue
    p = os.path.join(root, f)
    orig = open(p).read()
    if nth is None:
        assert orig.count(old) == 1, name
        mutated = orig.replace(old, new)
    else:
        idx = -1
        for _ in range(nth + 1):
            idx = orig.index(old, idx + 1)
        mutated = orig[:idx] + new + orig[idx + len(old):]
    open(p, "w").write(mutated)
    try:
        r = subprocess.run(["tools/rbuild", "build", "//regex"], cwd=root, capture_output=True, text=True)
        out = r.stdout + r.stderr
        goals = [l.strip()[:110] for l in out.splitlines() if l.startswith("    goal") or l.startswith("error")]
        print(name, "BUILD FAILS" if r.returncode != 0 else "BUILD PASSES (mutation survived)", "|", goals[:2], flush=True)
    finally:
        open(p, "w").write(orig)
