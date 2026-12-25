# script: a small script engine

A pure crate (no I/O, depends only on std) that runs a subset of ECMAScript: lexer, parser,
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
}

pub trait Host {
    ghost answer: { Self → ℕ → List types.Value → List (List ℕ) → Self × types.Reply };
    fn call(&mut self, id: usize, args: &[Value], strs: &[Vec<u8>]) -> Reply
        ensures { (self.new, result) ≡ answer self.old id args.now strs.now };
}
pub enum Reply { RUndef, RBool(bool), RInt(i64), RStr(Vec<u8>), RThrow(Vec<u8>) }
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
(charged), `RInt` a number (out of range: RangeError), `RThrow(m)` throws an `Error` with message
`m`. `answer` is the host's contract, so a host's behaviour is part of what its users can prove;
`Console`'s is `specs/Impls.antt` (`log_line`).

For event handlers the embedder keeps the `Engine`: it runs the top level with `run_main`, takes
a handler with `global` (or from a host function's arguments: a closure is a `Value::VRef`),
and later calls it with `call`, within the budgets left (`add_steps` gives more steps). There is
no garbage collector, so a value the host keeps stays valid for the engine's life.

The value representation leaves room for host objects (the next wave): `Value::VHost(id)` is an
opaque handle the host interprets (today: a host function). Member reads and writes on it and
host replies carrying values (`Reply` with a `Value`, e.g. a script closure or a handle) are the
planned additions; nothing in the evaluator assumes host handles are functions beyond `typeof`
and calls.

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

Expressions: number literals (decimal, `0x`, `0o`, `0b`, exponents) whose value is an exact
integer of magnitude at most 2^53 - 1; strings with every escape (`\n \t \r \b \f \v \0 \xHH
\uHHHH \u{H…}`, line continuations); untagged templates; `true`, `false`, `null`, `undefined`,
`NaN`; array and object literals (string, number and identifier keys, shorthand properties,
method shorthand); function expressions (named or not) and arrows (expression or block body);
operators with ECMAScript precedence and associativity: `+ - * / %`, `== != === !==`,
`< > <= >=`, `in`, `&& || ??` (short-circuit), `?:`, `= += -= *= /= %=`, prefix and postfix
`++ --`, `! - + typeof`, comma, `.name`, `[i]`, calls, and `new` of `Error`, `TypeError`,
`RangeError`, `ReferenceError`, `SyntaxError`, `Object` and `Array`.

Anything else (classes, `this`, regexps, spread and destructuring, default parameters, `switch`,
labels, `delete`, `void`, bitwise operators, `**`, getters, generators, `async`) is a syntax error
with its byte offset (`E_UNSUPPORTED`, `E_CHAR`, …). So are `break`/`continue` outside a loop and
`return` outside a function (`E_JUMP`), and nesting deeper than the parser's depth budget of 1600
(`E_DEEP`): 100 000 `(` give `E_DEEP`, never a crash.

Scoping is ECMAScript's in strict mode: `let`/`const` per block with the temporal dead zone,
`var` per function, function declarations hoisted to the top of their block or function, a fresh
`let` binding per iteration of a `for`, closures capture their scope; assigning an undeclared
name or a `const` throws.

Built-ins (tested against node, not specified): `String`, `Number`, `parseInt`, `Error`,
`TypeError`, `RangeError`, `Math.floor/ceil/abs/min/max/round`, `JSON.stringify` (plain data),
`Object.keys`, `Array.isArray`; string methods `length indexOf slice substring split join`
(arrays) `toUpperCase toLowerCase trim charAt charCodeAt includes concat toString`; array
methods `length push pop map filter forEach concat join slice indexOf includes toString`.

### Numbers

Rattle's `f64` is IEEE with a relational model (results are `IsSum`… relations, NaN payloads
nondeterministic), with which an evaluator's results could not be stated as functions; so the
engine uses an exact model instead (`specs/Numbers.antt`). A number is an integer of magnitude at
most 2^53 - 1 or NaN: exactly the ECMAScript numbers that are integers in the safe range, plus NaN.
Every operation whose ECMAScript result is such a number gives exactly that result; one whose
result is NaN gives NaN (`0/0`, `x % 0`, `undefined + 1`, `Number("x")`); one whose result is any
other number (a fraction such as `1/3`, an infinity such as `1/0`, an integer past 2^53 - 1)
throws a `RangeError` ("number out of the exact range") instead of approximating. Literals
outside the model (`1.5`, `1e400`, `9007199254740992`) are syntax errors (`E_NUMBER`); `1.0`,
`1.5e1` are fine. -0 is not represented (it reads as 0): no operation here tells them apart,
since `1 / -0` throws (node's `console.log` shows `-0`, but ECMAScript's ToString gives "0").
The corpus stays inside the range where this agrees with node.

## What is proved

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
- **The number model** (`specs/Numbers.antt`): `int_op` (ECMAScript's `- * / % +` on integers:
  exact, NaN, or not representable) `≡ specs.int_op`, `exact ≡ specs.exact`; `arith` gives
  `specs.arith_value`'s value whenever there is one (clause `exact`); `truthy`, `type_of`,
  `strict_eq` (`===`) equal their specs.
- **Texts**: `put_digits`, `put_int`, `text_of` equal `specs.digits`, `specs.int_text`,
  `specs.text_of` (`specs/Text.antt`); `Console`'s `call` equals its `answer` (`log_line`).
- **The demo** is proved like any crate (its `main` with `always io { ⊤ }`).

Mutation checks (each made the build fail, then restored): charging nothing in `charge`
(`heap-charge`); `new_str` charging one unit less, in code and spec together (`heap-new_str`:
the `fits` invariant); `tick` taking no step (`heap-tick`); a `while` loop adding a step
(`eval-while_loop`: `spent`); `global` raising the heap limit (`run-global`: `spent`); no depth
check in `ev_expr` (`eval-ev_expr`) or in the parser's `stmt` (`parse-impl-Parser-stmt`);
`%` computed as `/` (`ops-int_op`); a `+` for the minus sign (`ops-put_int`); a comma between
`console.log`'s arguments (`impl-Host-for-Console-call`).

## What is only tested

- The evaluator's semantics: the corpus (`corpus/*.js`, 20 programs: arithmetic, strings,
  closures, hoisting and the TDZ, control flow, exceptions with `finally`, arrays, objects, JSON,
  equality, Math and parseInt, recursion, sorting, linked structures, ASI, scope, an uncaught
  error). Each program's output and its uncaught-or-not equal node's (`gen/corpus.py --node`
  reruns node, offline, and writes `src/corpus.rt`).
- The built-ins (all of them).
- The printer's round trip: for every corpus program, `print(parse(s))` parses, prints to the
  same text again, and runs with the same output. Not proved.
- Budgets as outcomes (`budgets_are_outcomes`), the number model end to end (`exact_numbers`),
  callbacks through `Engine` (`embedding_calls_back`), syntax errors and depth (`rejects`,
  `deep_nesting_is_an_error`, `jumps_need_loops_and_functions`).

## What is not established

- **No big-step spec of the evaluator, and so no proof that the evaluator equals one.** The
  brief asked for specs of expressions, variables, control flow and calls with the evaluator
  proved equal; what is proved of the evaluator is totality, the bounds above, and that the
  primitives it is built from (heap, numbers, truthiness, `typeof`, `===`) equal their specs.
- The printer round trip is tested, not proved (`parse(print(a)) ≡ Some a` is not a theorem
  here).
- The built-ins and string-to-number conversion (`str_number`, `parseInt`, `Number`) have no
  specs.
- The stack per depth unit is measured, not proved.
- Time per step is not bounded by the step budget alone: string operations (`indexOf`, `split`,
  `+`) take time linear (or, for `indexOf`, the product of the lengths) in strings that the heap
  budget bounds.

## Departures from ECMAScript

- Numbers: the exact model above (RangeError instead of fractions, infinities and unsafe
  integers; no -0; `parseInt` past 2^53 - 1 throws; `==` with a numeric string outside the model
  is false, `<` with one throws).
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
`Numbers.antt`, `Text.antt`, `Impls.antt`. `proofs/`: `Invariants.antt` (loop invariants,
sizes), `Heap.antt` (lemmas), `Console.antt`. `corpus/`: programs and node's outputs. `gen/`:
`corpus.py`. `demo/`: the Linux demo.
