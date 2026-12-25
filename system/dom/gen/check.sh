#!/bin/sh
# Compares dom's demo with the node reference DOM on each page of corpus/script (README: "Tests").
#   gen/check.sh DEMO [PAGES...]
# Offline: node and the demo binary only. Writes corpus/script/NAME.expected from node.
set -e
demo=$1; shift
dir=$(dirname "$0")/../corpus/script
[ $# -gt 0 ] || set -- "$dir"/*.html
tmp=$(mktemp -d)
diffs=0
for p in "$@"; do
  { printf '#tree\n'; cat "$p"; } | "$demo" > "$tmp/tree"
  DOMDEMO=$demo node "$(dirname "$0")/refdom.js" "$tmp/tree" "$p" > "$tmp/ref"
  { printf '#full\n'; cat "$p"; } | "$demo" | sed '/^--- outcome$/,$d' > "$tmp/dom"
  cp "$tmp/ref" "${p%.html}.expected"
  if cmp -s "$tmp/ref" "$tmp/dom"; then echo "same: $p"; else echo "DIFFERENT: $p"; diff "$tmp/ref" "$tmp/dom" || true; diffs=$((diffs+1)); fi
done
rm -r "$tmp"
echo "$diffs differences"
