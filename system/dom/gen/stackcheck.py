#!/usr/bin/env python3
"""Checks, on the Python reference builder over the corpus (gen/tree_cases.py), the stack
properties dom's README states as tested: after every token, (a) each entry of the stack of open
elements is an element in the document (its ancestors reach the first entry, the root html), and
(b) the literal "path from the root" form (each entry a descendant of the one before), counting
the cases where (b) fails (foster parenting and the adoption agency break it).
Offline; run from system/dom: python3 gen/stackcheck.py"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import reftree
from tree_cases import CASES

def under(n, top):
    while n is not None:
        if n is top:
            return True
        n = n.parent
    return False

bad_a, bad_b, steps = [], [], 0
for src, ctx in CASES:
    data = src.encode("utf-8") if isinstance(src, str) else src
    if ctx is not None:
        continue
    b = reftree.Builder()
    broke_b = False
    for t in list(reftree.tokenize(data)) + [None]:
        if t is None:
            b.finish()
        else:
            b.token(t)
        steps += 1
        st = b.stack
        if st:
            if any(e.kind != "el" or not under(e, st[0]) for e in st) or st[0].parent is not b.doc:
                bad_a.append(src)
                break
            if not broke_b and any(not under(st[i + 1], st[i]) for i in range(len(st) - 1)):
                broke_b = True
    if broke_b:
        bad_b.append(src)
print("documents:", sum(1 for _, c in CASES if c is None), "steps:", steps)
print("(a) entries in the document under the root: fails in", len(bad_a), bad_a[:5])
print("(b) literal path: fails in", len(bad_b), "documents, e.g.", bad_b[:3])
