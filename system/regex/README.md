# regex: JavaScript regular expressions

A pure crate (no I/O, depends only on std) that compiles and runs JavaScript regular expressions
without the `u`/`v` flags: a parser with the Annex B leniencies, a flat program, and a
backtracking machine with a step budget. The crate is `#![total]`: every function ends on every
input and cannot panic, every index is proved in bounds. No `unsafe`, axioms or unproved items.

The main theorem: what `exec` reports is what the matcher spec (`specs/Match.antt`, the
ECMAScript backtracking semantics written as lists of results) says, for every pattern the
compiler accepts and every input. The only other outcome is running out of steps.

`tools/rbuild build //regex/...` proves everything (the crate and the demo).
`tools/rbuild test //regex/...` runs the unit tests and the corpus: 1707 match cases and 26
replacement cases, every expected answer produced by `/usr/bin/node` (`gen/corpus.py`).

## API

```rattle
pub fn compile(pattern: &[u8], flags: &[u8]) -> Result<Regex, Error>        // pattern as UTF-8
pub fn compile_units(pattern: &[u16], flags: &[u8]) -> Result<Regex, Error> // pattern as UTF-16
pub fn exec(re: &Regex, input: &[u16], start: usize, steps: usize) -> Outcome
pub fn exec_steps(re: &Regex, input: &[u16], start: usize, steps: usize)
    -> (Outcome, usize)                            // wave 43: also the steps left
pub enum Outcome { Match(usize, usize, Vec<Option<(usize, usize)>>), NoMatch, OutOfSteps }
pub fn group_names(re: &Regex) -> &[Name]          // Name { name: Vec<u16>, slot: usize }
pub fn replace_template(template: &[u16], input: &[u16], a: usize, e: usize,
                        groups: &[Option<(usize, usize)>], names: &[Name]) -> Vec<u16>
pub fn replace_first(re: &Regex, input: &[u16], template: &[u16], start: usize, steps: usize)
    -> Option<Vec<u16>>                            // None: out of steps
pub fn to_units(b: &[u8]) -> Vec<u16>             // UTF-8 to UTF-16 (bad bytes: U+FFFD)
pub fn from_units(u: &[u16]) -> Vec<u8>           // UTF-16 to UTF-8 (lone surrogates: U+FFFD)
pub fn unit_to_byte(b: &[u8], u: usize) -> usize  // code unit index in to_units(b) to byte offset

pub struct Regex { pub nodes, pub ranges, pub root, pub groups: usize, pub flags: Flags,
                   pub names: Vec<Name>, ghost wf }
pub struct Flags { pub global, pub icase, pub multiline, pub dotall, pub sticky, pub indices: bool }
pub struct Error { pub at: usize, pub code: u8 }  // at: code unit in the pattern (byte in the flags)
pub const E_INTERNAL .. E_FLAG: u8                // 1..14, documented in lib.rt
```

`exec` tries positions `start, start + 1, ...` up to the end of the input (only `start` when the
`y` flag is set) and returns the first match: `Match(start, end, groups)` with `groups[k]` the
span of group `k + 1`, `None` for a group that did not take part. `start` past the end gives
`NoMatch`, as `lastIndex` past the end does in JavaScript. `exec` does not read or update a
`lastIndex`; `g` only matters to the caller (looping, `replace` of every match), as do `d`
(`indices`, the spans are always returned) and the caller's own advance after an empty match.

`steps` counts machine steps: each item the machine takes from its stack is one, a lookahead one
more. `exec_steps` (wave 43, additive) is `exec` also returning the steps left of `steps`, so a
caller can charge what the match used (`script`'s `rx_exec` does). `(a*)*b` against thirty `a`s and a `c` returns `OutOfSteps` for a budget of 100 000.

`replace_template` is GetSubstitution: `$$`, `$&`, `` $` ``, `$'`, `$n`/`$nn` (the two-digit
reading wins when that group exists; a group that did not take part gives nothing; a number with
no group is kept as written, so `$0` stays `$0`), `$<name>` (kept as written when the pattern has
no named groups or the `>` is missing; nothing when no group has that name). `replace_first`
is `String.prototype.replace` with a string template, for one match.

### Strings: UTF-8 bytes to UTF-16 code units

Matching is over UTF-16 code units, as JavaScript does, so that `.` and `[^x]` match one unit
of an astral character, `\ud83d` matches the high half of 😀, and the indices a script sees
(`m.index`, `lastIndex`, `m[1].length`) are the JavaScript ones. A script string is UTF-8 bytes;
the binding (a later wave, in `system/script`) is to:

- convert the subject with `to_units` before `exec` (and the pattern, if it is a string, is
  passed to `compile` as UTF-8, which converts it the same way);
- give script code the unit indices as they are (they are the JavaScript values: `index`,
  `lastIndex`, `indices`), and when it needs bytes (to slice its UTF-8 string for `m[0]`, a group,
  or `replace`), map a unit index with `unit_to_byte`; or take the text from the units with
  `from_units(&units[a..e])`, which is the same text whenever `a` and `e` do not split a
  surrogate pair;
- for `replace`, build the result in units with `replace_template` / `replace_first` and turn
  it back into UTF-8 with `from_units`.

`unit_to_byte` maps the second unit of a surrogate pair to the byte after the character (a
4-byte character holds 2 units); bytes that are not well-formed UTF-8 become one U+FFFD each,
and `from_units` writes U+FFFD for a lone surrogate, so `from_units(to_units(b)) == b` exactly
for well-formed b.

## Syntax supported

Literals; escapes `\t \n \v \f \r \0`, `\cX`, `\xHH`, `\uHHHH`, legacy octal (`\101`), identity
escapes; `.`; classes with ranges, negation, `\b` (backspace) and the class escapes inside;
`\d \D \w \W \s \S` (the full `\s` set: Unicode white space and line terminators); `^ $` (with
`m`); `\b \B`; groups `( )`, `(?: )`, `(?<name> )`; alternation; `* + ? {n} {n,} {n,m}` and
their lazy forms; backreferences `\1`..`\N` and `\k<name>` (forward and self references match
empty, as in JavaScript); lookahead `(?= )` and `(?! )`, which may be quantified (Annex B);
flags `d g i m s y`. Annex B leniencies are kept: `]`, `{`, `}` as literals when they cannot
start a quantifier, `\8`, `\c` as literals, `\k` without named groups, `[\d-z]`, out-of-range
`\N` read as octal.

## What is proved, tested and missing, feature by feature

**Proved** (the build fails otherwise):

- Totality and safety of everything: parser, compiler, engine, templates, UTF-8/UTF-16 code.
- `exec` agrees with the spec for **every** feature the parser builds (literals, classes,
  `.`, `\d\w\s` and complements, anchors with and without `m`, `\b \B`, concatenation,
  alternation, greedy and lazy quantifiers with every bound, capturing / non-capturing / named
  groups, captures reset at each iteration, the empty-iteration check, backreferences with and
  without `i`, positive and negative lookahead with their captures, flags `i m s y`):
  - `Match(a, e, g)` ⇒ `exec_spec … start ≡ Some (a, e, g)` (`engine.rt`, `exec`);
  - `NoMatch` ⇒ `exec_spec … start ≡ None`;
  - the same two for `exec_steps`' outcome, and its steps left are at most `steps` (`used`, from
    `run_machine`'s `used` clause; that the count is the machine's exact use is tested, not
    stated);
  - and what `exec_spec` means (`proofs/Exec.antt`): `exec-some` — `start ≤ a ≤ length input`
    (`a = start` with `y`), the first element of the spec's result list at `a` ends at `e` with
    captures `g`, and no position in `[start, a)` has any result; `exec-none` — no position
    in `[start, length input]` has a result.
  The machine's invariant is an exact list equality: the results of the current items, then of
  every saved frame, are the spec's results, in priority order (`specs/Machine.antt`).
- `compile` only returns programs that are well formed (children before parents, class ranges
  inside the range table: `check_wf` ⇒ `WF`), which is what gives the decoded tree its meaning.

**Tested only** (against node, `gen/corpus.py --node`):

- The parser: that it builds the tree a JavaScript engine would (the corpus compares match
  results and syntax errors on 1707 patterns: 939 matches, 744 no-matches, 24 syntax errors). The
  parser has no functional spec, and there is no printer and no round trip.
- That the spec is JavaScript's semantics: the spec is written from ECMAScript 22.2.2 and the
  corpus compares the proved engine with node; the spec itself is not proved equal to anything.
- `replace_template`, `replace_first`, `group_names`, `to_units` / `from_units` /
  `unit_to_byte`: only safe and total; tested by 26 replacement cases against node and unit
  tests.
- The random part of the corpus (1500 patterns over `a b c . [ab] [^a] \w \s` with groups,
  lookaheads, backreferences, quantifiers and flags `i m s y`) is fixed by its seed; the 207
  hand-written cases are in `gen/cases.py`.

**Mutation checks** (`gen/mutate.py`; each breaks one thing, the build must fail, the file is
restored): greedy/lazy order swapped in `expand`; empty iterations no longer rejected; a
negative lookahead's sense flipped; a lookahead that keeps its end position; budget exhaustion
reported as no match; `y` ignored; a capture's end recorded wrongly; case folding dropped from
character comparison; class negation ignored; captures not cleared per iteration; the
well-formedness check missing a child; a parser loop that no longer counts down its fuel; and
the order of a concatenation's items swapped. All 13 make the build fail.

**Missing / different from JavaScript** (listed):

- Lookbehind `(?<= )` `(?<! )`: refused (`E_LOOKBEHIND`). The `u` and `v` flags and so Unicode
  property escapes `\p{…}`, `\u{…}` and code point matching: refused (`E_FLAG`).
- Case folding under `i`: only ASCII and Latin-1 letters (a-z, U+00E0..U+00FE but U+00F7);
  JavaScript also folds U+00FF, U+00B5, Greek, Cyrillic and the rest.
- Group names: ASCII identifiers (`$`, `_`, letters, digits after the first); no `\u` escapes
  or non-ASCII letters in names.
- Limits: groups nested deeper than 256 (`E_TOO_DEEP`), more than 65 535 capturing groups
  (`E_TOO_MANY_GROUPS`); quantifier bounds above 2^32 − 1 are read as 2^32 − 1.
- No memoising or Pike-style engine: patterns are run by backtracking only, so the step budget
  is what bounds a run. The budget counts machine items, not the cost of copying the item stack
  and captures when a frame is saved (a frame copy is proportional to their length).

## Demo

`system/regex/demo` (Linux): `demo PATTERN [FLAGS [TEMPLATE]] < text`. Without a template it
prints each match as `matchAll` would, with byte offsets of the input; with one it prints the
input after `replace`.

```
$ printf 'on 2024-05-17 and 1999-12-31, café ok\n' | demo '(?<y>\d{4})-(?<m>\d\d)-(\d\d)' g
3-13 "2024-05-17" 1:3-7 2:8-10 3:11-13
18-28 "1999-12-31" 1:18-22 2:23-25 3:26-28
$ ... | demo '(?<y>\d{4})-(?<m>\d\d)-(\d\d)' g '$<m>/$3/$<y>'
on 05/17/2024 and 12/31/1999, café ok
$ echo aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaac | demo '(a*)*b'
out of steps
```

## Layout

- `src/lib.rt` types; `src/parse.rt` parser; `src/compile.rt` flags, well-formedness check;
  `src/engine.rt` the machine and `exec`; `src/template.rt` names and replacement;
  `src/units.rt` UTF-8/UTF-16; `src/tests.rt` unit tests; `src/corpus.rt` generated.
- `specs/Match.antt` the matcher spec; `specs/Prog.antt` flat program to tree; `specs/Machine.antt`
  what the machine's items and frames mean; `specs/Exec.antt` the search over start positions.
- `proofs/` lemmas (list-of-successes algebra, decoding, capture state, `exec_spec` meaning),
  loop invariants, and the hand proofs of the machine loop (`Engine.antt`).
- `gen/corpus.py` (`--node` remakes `corpus/*.json` with `/usr/bin/node`), `gen/cases.py`,
  `gen/mutate.py`.
