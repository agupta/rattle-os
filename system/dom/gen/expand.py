#!/usr/bin/env python3
"""Writes specs/Build.antt from gen/Build.antt.in: each «name» becomes the list of the name's
bytes (`«»` the empty list), so the spec's names read as the code's `b"name"`. Run from
system/dom: python3 gen/expand.py."""
import re

def lst(m):
    s = m.group(1).encode()
    return "[]" if not s else "[ " + ", ".join(str(b) for b in s) + " ]"

src = open("gen/Build.antt.in", encoding="utf-8").read()
out = re.sub("«([^»]*)»", lst, src)
out = out.replace("-- This file is written by gen/expand.py from gen/Build.antt.in ([ 110, 97, 109, 101 ] is the list of the\n-- name's bytes); edit that, not this.",
                  "-- This file is written by gen/expand.py from gen/Build.antt.in (where a name in guillemets\n-- stands for the list of its bytes); edit that, not this.")
open("specs/Build.antt", "w", encoding="utf-8").write(out)
