# script: a small script engine

A pure crate (no I/O, depends on std and the float crate) that runs a subset of ECMAScript: lexer, parser,
evaluator with closures and exceptions, a set of built-ins, a host table of named native
functions, and a printer. A run has three budgets (steps, heap, depth); running out of any is an
ordinary `Outcome`. The crate is `#![total]`: every function ends on every input and cannot
panic, every index is proved in bounds. No `unsafe`, axioms or unproved items.

`tools/rbuild build //script/...` proves everything (the crate and the demo).
`tools/rbuild test //script:all` runs 27 tests: lexer and parser cases, budgets, the number
model, embedding callbacks, and the 20 corpus programs (each also printed, re-parsed, printed
again and run again).
`system/script/demo` runs a script from standard input on Linux (below).

## API

```rattle
pub fn run<H: Host>(limits: Limits, source: &[u8], host: H, names: &[&[u8]]) -> (Outcome, H)
pub struct Limits { pub steps: usize, pub heap: usize, pub depth: usize }
pub enum Outcome { Finished, Uncaught(Vec<u8>), OutOfSteps, OutOfHeap, TooDeep, Syntax(SynErr) }
pub struct SynErr { pub at: usize, pub what: usize }   // byte offset, E_* code (lib.rt)

pub fn parse(source: &[u8]) -> Result<Program, SynErr>
pub fn print(p: &Program) -> Vec<u8>

// embedding (event handlers)
pub fn start<H: Host>(limits: Limits, program: Program, host: H, names: &[&[u8]]) -> (Engine<H>, bool)
impl<H: Host> Engine<H> {
    pub fn run_main(&mut self) -> Outcome                                 // the top level
    pub fn global(&self, name: &[u8]) -> Option<Value>                    // a top-level binding
    pub fn call(&mut self, f: Value, args: Vec<Value>) -> (Outcome, Value) // call a script function
    pub fn string(&mut self, b: Vec<u8>) -> Option<Value>                 // a new string, charged
    pub fn bytes(&self, v: Value) -> &[u8]
    pub fn add_steps(&mut self, n: usize)
    pub fn run_more(&mut self, source: &[u8]) -> Outcome                 // another script, same globals
    pub fn set_global(&mut self, name: &[u8], v: Value) -> bool          // bind a global
    pub fn swap_host(&mut self, h: H) -> H                               // change the host between calls
}

pub trait Host {
    ghost answer: { Self → ℕ → List types.Value → List (List ℕ) → Self × types.Reply };
    fn call(&mut self, id: usize, args: &[Value], strs: &[Vec<u8>]) -> Reply
        ensures { (self.new, result) ≡ answer self.old id args.now strs.now };
}
pub enum Reply { RUndef, RBool(bool), RInt(i64), RStr(Vec<u8>), RThrow(Vec<u8>), RNum(float::F64),
                 RVal(Value), RArr(Vec<Value>) }
pub const HOST_OBJ: usize = 1 << 32;  // VHost(k), k >= HOST_OBJ: a host object
pub const HOST_GET: usize = HOST_OBJ - 3; pub const HOST_SET: usize = HOST_OBJ - 2; pub const HOST_METHOD: usize = HOST_OBJ - 1;
pub enum Value { VUndef, VNull, VBool(bool), VNum(u64), VStr(usize), VRef(usize), VNative(usize), VHost(usize) }
pub struct Console { pub out: Vec<u8> }        // a Host: id 0 is console.log
pub fn text_of(v: Value, strs: &[Vec<u8>]) -> Vec<u8>   // a primitive's text, for hosts
```

`run` parses, sets up the heap (the program's atoms as the first strings, the global scope,
the built-ins, then the host functions), and runs the top level. `Uncaught(text)` is
`name: message` for a thrown error object, else the thrown value's text.

### The host table and embedding

Host function `i` is bound under `names[i]`: `"f"` binds a global `f`, `"a.b"` a property `b` of a
global object `a` (made if missing). A call of it calls `Host::call(i, args, strs)`, where
`args` are the script values and `strs` the string heap (a `VStr(s)` argument's bytes are
`strs[s]`; `text_of` gives any primitive's text). The reply becomes a value: `RStr` a new string
(charged), `RInt(n)` the number n (rounded to the nearest double past 2^53), `RNum(x)` the
double x, `RThrow(m)` throws an `Error` with message
`m`. `answer` is the host's contract, so a host's behaviour is part of what its users can prove;
`Console`'s is `specs/Impls.antt` (`log_line`).

For event handlers the embedder keeps the `Engine`: it runs the top level with `run_main`, takes
a handler with `global` (or from a host function's arguments: a closure is a `Value::VRef`),
and later calls it with `call`, within the budgets left (`add_steps` gives more steps). There is
no garbage collector, so a value the host keeps stays valid for the engine's life.

Host objects (added in wave 26, for `dom`): `Value::VHost(k)` with `k ≥ HOST_OBJ` is an object
the host interprets. Reading a property of one is `Host::call(HOST_GET, [o, key])`, writing one is
`Host::call(HOST_SET, [o, key, v])`, and `o.m(args…)` is `Host::call(HOST_METHOD, [o, "m",
args…])`. `++`/`--` read and write the same way. The reply `RVal(v)` returns a value (a handle, a
closure the script passed in), and `RArr(vs)` returns a new array. The specs are `is_hobj`,
`key_get`, `key_put`, `get_at` and `put_at` in `specs/Eval.antt`.

Four statements there were restated for this: `bump` (it now takes the host's `answer`), and
`update`, `assign` and `call_member` (each gained a first case for host objects). Also,
`expr_node`'s `Member`/`Index` now use `key_get`, `reply_done` gained `RVal`/`RArr`, and the host
block moved above `bump`. For values that are not host objects each reduces to the old
definition, and every `Agrees` theorem holds unchanged.

`run_more` runs another source in the same engine (its atoms are mapped to the engine's, its
nodes are relocated after the program's), under the `Spent` invariant. `set_global` binds a
global such as `document`.

### The demo

`demo < script.js` prints what the script's `console.log` calls print; an uncaught exception
goes to standard error as `Uncaught NAME: MESSAGE` (status 1), a syntax error as `SyntaxError at
BYTE: CODE` (status 1), a budget as `out of steps`/`out of heap`/`too deep` (status 3). Budgets:
10^8 steps, 64 Mi heap units, depth 8000. Get it with `tools/rbuild build //script/demo` and
`tools/rbuild fetch //script/demo:demo OUT`.

## The language

Statements: `var`/`let`/`const` (lists, initializers; `const` needs one), function
declarations, `if`/`else`, `while`, `do … while`, classic `for` (with `var`, `let`/`const` or an
expression in its head) and `for (… of …)` over arrays and strings, `return`, `break`,
`continue`, `throw`, `try`/`catch` (with or without a binding)/`finally`, blocks, expression
statements, empty statements. Automatic semicolon insertion at newlines, before `}` and at the
end; the restricted productions `return`/`throw`/postfix `++`/`--`.

Expressions: number literals (decimal with fraction and exponent, `.5`, `5.`, `0x`, `0o`, `0b`;
no separators `1_000`, BigInts `1n` or legacy octals `012`), whose value is the nearest double
(`float::parse`); strings with every escape (`\n \t \r \b \f \v \0 \xHH
\uHHHH \u{H…}`, line continuations); untagged templates; `true`, `false`, `null`, `undefined`,
`NaN`, `Infinity`; array and object literals (string, number and identifier keys, shorthand properties,
method shorthand); function expressions (named or not) and arrows (expression or block body);
operators with ECMAScript precedence and associativity: `+ - * / %`, `& | ^ << >> >>>`,
`== != === !==`, `< > <= >=`, `in`, `&& || ??` (short-circuit), `?:`, `= += -= *= /= %=`,
prefix and postfix `++ --`, `! - + ~ typeof`, comma, `.name`, `[i]`, calls, and `new` of `Error`, `TypeError`,
`RangeError`, `ReferenceError`, `SyntaxError`, `Object` and `Array`.

Anything else (classes, `this`, regexps, spread and destructuring, default parameters, `switch`,
labels, `delete`, `void`, `**`, the bitwise compound assignments `&= |= ^= <<= >>= >>>=`,
getters, generators, `async`) is a syntax error
with its byte offset (`E_UNSUPPORTED`, `E_CHAR`, …). So are `break`/`continue` outside a loop and
`return` outside a function (`E_JUMP`), and nesting deeper than the parser's depth budget of 1600
(`E_DEEP`): 100 000 `(` give `E_DEEP`, never a crash.

Scoping is ECMAScript's in strict mode: `let`/`const` per block with the temporal dead zone,
`var` per function, function declarations hoisted to the top of their block or function, a fresh
`let` binding per iteration of a `for`, closures capture their scope; assigning an undeclared
name or a `const` throws.

Built-ins: `String`, `Number`, `parseInt`, `isNaN`, `isFinite`, `Error`, `TypeError`,
`RangeError`, `Math.floor/ceil/abs/min/max/round/sqrt/trunc/sign/random`,
`Number.isInteger/isNaN/isFinite`, `JSON.stringify` (plain data), `Object.keys`,
`Array.isArray`; the number methods `toString` and `toFixed`; string methods `length indexOf slice substring split toUpperCase toLowerCase
trim charAt charCodeAt includes concat toString`; array methods `length push pop map filter
forEach concat join slice indexOf includes toString`. Those with a spec are listed under "What
is proved"; all are tested against node.

### Numbers

A number is a double: `Value::VNum(b)` holds the 64 bits of a `float::F64`, the IEEE 754
binary64 value an ECMAScript Number is. Every operation on numbers is the float crate's, whose
public functions are proved equal to its specification of IEEE 754 (`float/specs/Ieee.antt`):
`+ - * / %` are `add`, `sub`, `mul`, `div`, `rem` (Number::add ... ::remainder: correctly
rounded, NaN, the infinities and -0 as ECMAScript says), comparisons are `lt`/`eq` (NaN
unordered, -0 equal to +0), the bitwise operators go through `to_int32`/`to_uint32`, unary `-`
is `neg` (so `-0` exists and `1 / -0` is `-Infinity`), `Math.floor/ceil/round/abs` are float's
`floor`, `ceil`, `round_half_up`, `abs`. ToString of a number is `float::print`
(`specs.print_text`; that it is Number::toString is tested, see float's README), StringToNumber
is `float::parse` (tested, not specified). Where a number is used as an index or a count
(`charAt`, `slice`, `substring`, `indexOf`, `parseInt`'s radix, ...) it goes through
ToIntegerOrInfinity (`specs.int_of`: toward zero, NaN as 0, saturated to ±(2^63 - 1)) or, for the
radix, ToInt32, both specified; a number key reads an array element or string byte directly
when it is a whole number at least 0 (`specs.num_index`), else by its text, as ECMAScript does.
`toFixed` is `float::fixed` (exact, on big integers; tested against node, not specified).
`Math.random` calls the host function bound under the name `Math.random` (`names`), if any
(a TypeError otherwise); the engine has no randomness of its own. The rounding is IEEE's because the code calls float's
proved functions, not Rattle's `f64` (whose relational model could not state an evaluator's
results as functions).

## What is proved

### The evaluator agrees with a big-step semantics

`specs/Eval.antt` is a big-step semantics of the syntax tree over the heap model, with the three
budgets as outcomes: expressions, variables and scopes (the dead zone of `let`/`const`, `var`
hoisting, function declarations hoisted, closures), assignment, `if`, `while`, `do … while`,
`for` (a fresh scope per round for `let`/`const`), `for … of`, `break`/`continue`/`return`,
calls (closures, the host's functions through `Host::answer`, built-ins through
`specs/Builtins.antt`), `throw`, `try`/`catch`/`finally`. `specs/Ops.antt` specifies the
conversions (ToString, ToPrimitive, ToNumber), the operators (`+`, `==`, `<`, …) and property
reads and writes. The spec is written against ECMAScript (with the departures below), not in
terms of the code: an evaluation with `d` levels of depth left (`ev ans p d : Lv H`, a record of
the program, the host's contract and the evaluation of an expression and of a statement) takes a
level and a step, then evaluates the node; completions (`Done`) propagate with `then`.

A spec result is `Sem H A = Option (St H × A)`: `Some (state, result)`, or `None` where the spec
says nothing (UNSPECIFIED, marked so in the specs). The theorems are
`Agrees (st.new, result) spec`, where `Agrees _ None = ⊤` and `Agrees x (Some y) = (x ≡ y)`:
same result, same final heap and host state, same steps left, whenever the spec specifies the
outcome. What is UNSPECIFIED is exactly: ToNumber of a string (StringToNumber, `specs/Ops.antt`
`prim_number`, and the string cases of `==`), `parseInt` of digits whose value passes 2^53 - 1,
`toFixed`, `Math.random` (the host's), and the built-ins without a spec (below). Every
other outcome is specified, so the theorems are `≡` for every program that converts no string to
a number and calls none of those built-ins (the step, depth and heap budgets included).

The clauses (all `ensures sem`, `src/eval.rt`), with `L = specs.ev H-Host.answer p.now d`:

- `ev_expr`: `specs.Agrees (st.new, result) (L.expr st.old env e)`; `ev_stmt`: the same with
  `L.stmt`. Stage 1 (expressions without calls) is the helpers `read_var`, `template`,
  `ev_list`, `array_lit`, `object_lit`, `closure`, `unary`, `place`, `get_place`, `put_place`,
  `update` (with `bump`), `binary`, `logic`, `assign`, `new_expr`, `make_error`.
- Stage 2 (statements): `decl`, `declarator`, `block`, `run_list`, `hoist`, `hoist_decl`,
  `has_lexical`, `while_loop`/`while_round`, `for_loop`/`for_init`/`for_rounds`/`for_round`/
  `for_body`/`for_upd`, `copy_scope`, `for_of`/`for_of_rounds`/`of_round`/`of_scope`.
- Stage 3 (calls and closures): `call`, `invoke`, `call_fun`, `bind_params`, `bind_vars`,
  `host_call`, `run_program`.
- Stage 4 (exceptions): `try_stmt`, `caught`, `catch_part`, `finally_part`.
- The operators and conversions are `≡` their specs outright where the spec has no `None`
  (`to_prim`, `to_text`, `put_text`, `arith`, `get_key`, `put_key`, `has_key`, …) and `Agrees`
  for `to_number`, `loose_eq`, `less`, `plus`, `binop`.

Loops are counted against the steps left when they start, plus one; each round takes a step, so
the steps run out first and the count never decides an outcome. The lemmas for the loops and for
`Agrees` through `then`, `with_ok`, rounds and `try` are in `proofs/Sem.antt` (`agrees-then`,
`follows-then`, `follows-round`, `follows-ok`, `while_go-eq`, `while_next-pos`, …, in the default
tactic); the hand proofs in `proofs/Eval.antt` (`ev-expr-at` unfolds a depth level).

The `≡` reaches `ev_expr`, `ev_stmt`, `invoke`, `call_fun` and `run_program`; it does not reach
`run`, `start` or `Engine` (their setup of the heap, the built-ins and the host table has no
spec).

### The built-ins with a spec

`specs/Builtins.antt`, each proved (`ensures sem`, `src/builtins.rt`): `String` (`native_string`),
`Number` (`native_number`), `parseInt` (`parse_int`, `parse_text`, `digit_run`, `radix_of`),
`Error`/`TypeError`/`RangeError` (`make_error`), `Array.isArray` (`is_array`),
`Math.floor`/`ceil`/`round`/`abs` (`math_round`), `Math.min`/`max` (`math_extremum`),
`Math.sqrt`/`trunc`/`sign` (`math_round`, `round_num`, `sign_num`), `Number.isInteger`/`isNaN`/
`isFinite` and `isNaN`/`isFinite` (`num_predicate`, `num_test`, `test_value`),
`toString` (`call_method`), and on strings `indexOf`/`includes` (`str_search`, `find`,
`matches_at`), `slice`/`substring` (`str_slice`), `charAt` (`str_char_at`), `toUpperCase`/
`toLowerCase` (`case_map`, `case_byte`), `trim` (`trim_text`), `charCodeAt` (`str_char_code`),
`concat` (`concat_texts`), on arrays `join` (`array_join`, `join`), `push` (`array_push`), `pop`,
`concat` (`array_concat`, `spread_into`), `slice` (`array_slice`, `cut_vals`), `indexOf`/
`includes` (`array_search`, `val_search`, `same_value_zero`; lemma `val_search-step` in
`proofs/Builtins.antt`); `native`, `call_method`, `string_method`, `array_method` agree with
`specs.native_fn`/`method` and so with what the evaluator's spec calls. They read their numeric
arguments with ToNumber, so they too are `Agrees` (exact unless an argument is a string that must
become a number). `trimmed` (`specs.trim_bounds`) also has a spec.

### The rest

(Wave 29, an addition for dom's `load_page`) `start` `ensures budget { (result.0.st.steps ≤
limits.steps) × (result.0.st.limit ≡ limits.heap) }`: an engine starts within the budgets given.

- **Totality** (`#![total]`): the lexer, parser, evaluator, built-ins, printer and entry points
  end on every input and never panic. Recursion is bounded by explicit depth budgets (sizes in
  `proofs/Invariants.antt`): the parser's (1600) and the evaluator's `Limits::depth`, which every
  nested evaluation takes one smaller. So the machine stack holds at most `depth` evaluator
  levels; measured on the Linux build, a level takes under about 400 bytes (depth 8000 runs in a
  3 MiB stack).
- **The heap never exceeds its budget**: `St`'s invariant `fits`
  (`specs.Fits strs cells used limit`, `specs/Heap.antt`): the units the heap holds —
  `heap_size_of strs cells`, each string its length plus one, each cell its entries plus one —
  are at most the units charged (`used`), and `used ≤ limit`. Every value of `St` satisfies it,
  so it holds after every operation, whatever the outcome. Lemmas `strs_size-append`,
  `cells_size-append`, `cells_size-set` (`proofs/Heap.antt`).
- **Steps never exceed their budget, and the budgets don't move**: every function that takes the
  state (`&mut St`) and `Engine::run_main`/`call`/`string` ensure `spent`
  (`specs.Spent st.old st.new`: `st.new.steps ≤ st.old.steps` and `st.new.limit ≡ st.old.limit`).
  A step is taken only by `tick` (`≡ specs.tick`: one less, refused at 0), once per expression
  and statement evaluated and once per array element or JSON value turned into text; so the steps
  taken are at most `Limits::steps`.
- **The heap primitives equal their specs** (`specs/Heap.antt`): `tick`, `charge`, `new_str`,
  `alloc`, `str_of`, `kind`, `parent`, `bind_in`, `bind_at`, `lookup` (scope chain walk),
  `set_bind`, `add_bind`, `bytes_eq`, `prop_in`, `prop_at`, `count`, `elem_at`, `fun_at`, `set_prop`
  (insertion ordered), `set_elem`, `push_elem`, `pop_elem`.
- **The numbers** (`specs/Numbers.antt`): `num_op` (`- * / %`, then `bit_op` for
  `& | ^ << >> >>>` and `+`) `≡ specs.num_op`, `bit_not ≡ specs.bit_not`, `sar32`, `int32_num`,
  `two_pow`; `arith ≡ specs.arith`; `truthy`, `type_of`, `strict_eq` (`===`), `less_nums`,
  `count_value`, `num_index` equal their specs.
- **Texts**: `put_digits`, `num_text` (`unfoldable` wrapper of float's `print_text`, answer
  `ops-num_text-returns` in `proofs/Numbers.antt`), `text_of` equal `specs.digits`,
  `specs.num_text`, `specs.text_of` (`specs/Text.antt`); `Console`'s `call` equals its `answer`
  (`log_line`).
- **The demo** is proved like any crate (its `main` with `always io { ⊤ }`).

Mutation checks, this wave (each made the check of the named function fail, then restored):
`null` evaluating to undefined (`eval-ev_expr`); `break` completing as `continue`
(`eval-ev_stmt`); `finally` keeping its own normal completion (`eval-finally_part`); a `while`
loop going back to its first-round form (`eval-while_loop`); `parseInt` dropping the sign
(`builtins-parse_text`); no ToInt32 for the radix (`builtins-radix_of`); a call's normal end
giving `null` (`eval-call_fun`); `find` skipping its last position (`builtins-find`).

Earlier mutation checks (each made the build fail, then restored): charging nothing in `charge`
(`heap-charge`); `new_str` charging one unit less, in code and spec together (`heap-new_str`:
the `fits` invariant); `tick` taking no step (`heap-tick`); a `while` loop adding a step
(`eval-while_loop`: `spent`); `global` raising the heap limit (`run-global`: `spent`); no depth
check in `ev_expr` (`eval-ev_expr`) or in the parser's `stmt` (`parse-impl-Parser-stmt`);
`%` computed as `/` (`ops-int_op`); a `+` for the minus sign (`ops-put_int`); a comma between
`console.log`'s arguments (`impl-Host-for-Console-call`). (`int_op` and `put_int` were the
integer-model functions of waves 20-22; wave 24 replaced them by `num_op`/`bit_op` and
`num_text`.)

Wave 24 mutation checks (doubles; each made the build fail with the named goal, then restored
and compared byte for byte): `*` computed as `+` (`ops-num_op`); `^` computed as `|`
(`ops-bit_op`); `>>`'s sign bound 2^31 - 1 for 2^31 (`ops-sar32`); NaN truthy (`ops-truthy`);
`<` as `<=` on numbers (`ops-less_nums`); `Math.min`'s choice between +0 and -0 reversed
(`builtins-extremum_of`); unary minus as `0 - x`, which loses -0 (`eval-num_unary`);
`Number.isInteger` without the finiteness test (`builtins-num_test`); `Math.sign(-0)` as +0
(`builtins-sign_num`); `toLowerCase` changing `[` (`builtins-case_byte`); `includes` with `===`
in place of SameValueZero (`builtins-val_search`); array `concat` spreading plain objects
(`builtins-spread_into`). In float, `print`'s tie rule changed (`show-choose`).

Restated in wave 24 (the number model changed from exact integers to doubles, as the brief
asks; each statement now says what ECMAScript says of doubles, none was weakened to make a
proof go through): `prim_number` (was integers, now doubles; strings stay UNSPECIFIED),
`arith`/`arith_value` (was exact integer arithmetic with RangeError past 2^53, now IEEE `+ - *
/ %`, total), `truthy` (NaN false), `strict_eq`/`loose_eq` on numbers (IEEE equality: NaN not
equal to itself, +0 = -0), `less_nums` (NaN gives undefined), `count_value`,
`get_key`/`array_put`/`length_put` (number keys through `num_index`), `text_with`/`text_of`
(`num_text` = float's `print_text`), `unary_value` (`num_unary`), `bump`, `reply_done` (`RNum`
added), `int_of`/`count_num`/`found_value`/`native_number`, `round_num`/`math_round` (doubles;
sqrt/trunc/sign added), `math_extremum` (no RangeError; NaN and ±0 rules), `radix_of` (ToInt32
of the argument), `digits_done`/`parse_text` (UNSPECIFIED past 2^53 in place of RangeError),
`is_method`, `native_member`. The `Agrees` clauses of the four stages (`ev_expr`, `ev_stmt`,
calls, `run_program`) keep their statements; only the specs they refer to changed as listed.

## What is only tested

- That the spec of the evaluator is ECMAScript's (with the departures below): by reading, and
  by the corpus, which the evaluator (proved to agree with the spec) runs as node does.
- The evaluator's behaviour: the corpus (`corpus/*.js`, 24 programs: arithmetic, strings,
  closures, hoisting and the TDZ, control flow, exceptions with `finally`, arrays, objects, JSON,
  equality, Math and parseInt, recursion, sorting, linked structures, ASI, scope, an uncaught
  error; and from wave 24 `doubles` (fractions, NaN, Infinity, -0, rounding), `bitwise`,
  `math_more` (the new Math and Number functions, `toFixed`) and `formatting` (number to text
  at the edges: exponents, 1e21, 5e-324, shortest digits)). Each program's output and its uncaught-or-not equal node's (`gen/corpus.py --node`
  reruns node, offline, and writes `src/corpus.rt`).
- The built-ins without a spec (`split`, `map`, `filter`, `forEach`, `JSON.stringify`,
  `Object.keys`, `toFixed`, `Math.random`) and StringToNumber (`str_number`, `float::parse`).
- The printer's round trip: for every corpus program, `print(parse(s))` parses, prints to the
  same text again, and runs with the same output. Not proved.
- Budgets as outcomes (`budgets_are_outcomes`), doubles end to end (`double_numbers`),
  callbacks through `Engine` (`embedding_calls_back`), syntax errors and depth (`rejects`,
  `deep_nesting_is_an_error`, `jumps_need_loops_and_functions`).

## What is not established

- StringToNumber has no spec, so the evaluator's theorem is `Agrees`, not `≡`, wherever a
  string becomes a number (`float::parse` is tested against node, not specified).
- The built-ins listed under "only tested" have no spec (UNSPECIFIED in `specs/Builtins.antt`).
- **The printer round trip is not proved, in either form.** Wave 24 asked for the
  arena-independent form `denote(parse(print(a))) ≡ denote(a)`, where `denote` reads the tree
  an arena means from its root (forgetting node numbers, list placement and atom order). That
  statement is true as far as the tests go, but its proof needs exactly the parser spec
  described below, so neither `denote` nor the theorem was written (a definition with no
  theorem about it would establish nothing). The first form, `parse(print(a)) ≡ Some a`, fails
  in the statement: `Program` is an arena (`nodes`, `lists`, `atoms`, `root`), and `a` ranges over
  every arena, including ones with unreachable nodes, another numbering of nodes or another
  order of atoms, for which `parse(print(a))` (the parser's own numbering and interning) differs
  from `a`; so as written it is false. A true statement is up to the tree denoted (or for `a` in
  the image of `parse`), and proving that needs a spec of the parser as a grammar: precedence
  climbing, automatic semicolon insertion (which depends on the lexer's newline tracking), the
  order in which it allocates nodes, lists and atoms, and that the printer's parentheses and
  separators re-parse to the same tree. None of that exists yet (the parser is proved total and
  in bounds only); it is a project of its own, not attempted here.
- `run`, `start` and `Engine` are not connected to the evaluator's spec (no spec of the setup).
- The stack per depth unit is measured, not proved.
- Time per step is not bounded by the step budget alone: string operations (`indexOf`, `split`,
  `+`) take time linear (or, for `indexOf`, the product of the lengths) in strings that the heap
  budget bounds.

## Departures from ECMAScript

- Numbers are ECMAScript's doubles, with one NaN (no operation of the language tells NaN
  patterns apart). `**` is not supported.
- Strings are byte strings (UTF-8 as written): `length`, indices, `slice`, `charAt`,
  `charCodeAt` count bytes; `<` compares bytes; `toUpperCase`/`toLowerCase` change ASCII letters
  only; `trim` removes ASCII white space only.
- Objects keep insertion order for every key (ECMAScript puts integer-like keys first), have no
  prototype (no inherited properties; `toString` of a plain object is dispatched by the engine),
  and functions carry no properties (`f.name`, `f.length` are undefined).
- Methods of strings and arrays exist only in call position (`s.toUpperCase()`;
  `const f = s.toUpperCase` gives undefined). No `this`, so `obj.method()` of a script function
  does not see `obj`.
- Writing an array element past the end fills with `undefined` (no holes); `new Array(n)` ignores
  `n`; array keys are decimal numbers of at most 15 digits.
- Errors are plain objects `{ name, message }` with the engine's own messages (not V8's), no
  `stack`; `String(f)` of a function is `function () { [code] }`.
- Strict-mode scoping only (assigning an undeclared name throws).
- `JSON.stringify` takes one argument; a cyclic value runs out of depth (`TooDeep`) instead of
  throwing a TypeError. Converting a deeply nested array to text is bounded by the depth budget.
- Running out of steps, heap or depth ends the run (`OutOfSteps`, `OutOfHeap`, `TooDeep`): it is
  not an exception, `catch` does not see it and `finally` does not run. ECMAScript has no budgets
  (node throws a catchable RangeError for a too-deep stack).
- There is no garbage collector: the heap budget bounds everything allocated during a run.
- `console.log` (the demo's host) prints a primitive as ECMAScript's ToString does and any object
  as `[object]` (node's util.inspect prints its contents).

## Layout

`src/`: `lex.rt` (lexer), `parse.rt` (parser), `heap.rt` (state and heap primitives), `ops.rt`
(conversions, operators, the number model), `eval.rt` (evaluator), `builtins.rt`, `run.rt`
(`run`, `Engine`), `print.rt`, `tests.rt`, `corpus.rt` (generated). `specs/`: `Heap.antt`,
`Numbers.antt`, `Text.antt`, `Ops.antt` (conversions, operators, properties), `Builtins.antt`,
`Eval.antt` (the big-step semantics), `Impls.antt`. `proofs/`: `Invariants.antt` (loop
invariants, sizes), `Heap.antt` (lemmas), `Sem.antt` (lemmas for `Agrees` and loops),
`Eval.antt` (hand proofs), `Console.antt`. `corpus/`: programs and node's outputs. `gen/`:
`corpus.py`. `demo/`: the Linux demo.
