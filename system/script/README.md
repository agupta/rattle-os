# script: a small script engine

A pure crate (no I/O, depends on std, the float crate and the regex crate) that runs a subset of ECMAScript: lexer, parser,
evaluator with closures and exceptions, a set of built-ins, a host table of named native
functions, and a printer. A run has three budgets (steps, heap, depth); running out of any is an
ordinary `Outcome`. The crate is `#![total]`: every function ends on every input and cannot
panic, every index is proved in bounds. No `unsafe`, axioms or unproved items.

`tools/rbuild build //script/...` proves everything (the crate and the demo).
`tools/rbuild test //script:all` runs 51 tests: lexer and parser cases, budgets, the number
model, embedding callbacks, prototype links, regex literals and budgets, the wave 34 syntax,
and the 40 corpus programs (each also printed, re-parsed, printed again and run again).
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
    // wave 39: promises and the microtask queue
    pub fn run_jobs(&mut self) -> Outcome                                 // drain the queue
    pub fn pending_jobs(&self) -> usize                                   // jobs waiting in it
    pub fn new_promise(&mut self) -> Option<Value>                        // a pending promise
    pub fn settle(&mut self, p: Value, reply: Reply) -> Outcome          // fulfil/reject p, drain
    pub fn bind_async(&mut self, name: &[u8], id: usize) -> bool         // host fn returning a promise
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
and later calls it with `call`, within the budgets left (`add_steps` gives more steps). The
engine collects garbage only when the embedder asks (`Engine::collect`, wave 71, which takes
the values the host keeps as extra roots) or runs it through `run_collected`/`run_scripts`, so
without such a call a value the host keeps stays valid for the engine's life.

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

### Promises, the microtask queue, and the host (wave 39)

The queue of jobs is part of the state: `St::jobs` from `St::head` on, oldest first
(`specs.queue`). `queueMicrotask(f)` (native `N_QUEUE`, spec `queue_task`) and the promise
machinery add jobs (`heap::enqueue`, spec `enqueue`: charges `length args + 1` heap units). After
every normal end of an entry into the engine (`run_main`, `call`, `run_more`, `settle`,
`reject`, `run_jobs`), and since wave 43 after an uncaught exception too, the queue is drained by
`eval::drain`, proved against `specs.drain` (`Agrees`): the oldest job is taken off (`head + 1`)
and called with one step charged, until the queue is empty (then `jobs = []`, `head = 0`) or a
job throws (the drain stops; that job is gone, later jobs stay) or a budget runs out. Since wave
43 a job a budget cuts short is put back (`specs.job_after`, below). An entry that ends with a
budget does not drain. `pending_jobs()` is what is left; after `add_steps`, `run_jobs()` goes on.

`Promise` itself is JavaScript (`gen/prelude.js`, generated into `src/prelude.rt` by
`gen/prelude.py`), run by the proved evaluator the first time a program names `Promise`,
`queueMicrotask`, `Symbol`, `Map`, `Set`, `WeakMap`, `WeakSet` or one of the prelude's hidden
names (async functions and generators use them). A program naming none of them runs exactly as
before (no prelude, the same steps and heap). The prelude has: the constructor (executor run at
once; a throw rejects), `then`/`catch`/`finally`, `Promise.resolve`/`reject`/`withResolvers`/
`all`/`allSettled`/`race`/`any` (rejecting with an `AggregateError`, wave 49), thenable
adoption in a separate job (NewPromiseResolveThenableJob), self-resolution as a TypeError, and
the job ordering of ECMAScript (checked against node by `corpus/promises.js`,
`corpus/microtasks.js`).

**Hand-over for `dom` (fetch).** `dom` can drop its host-side queue: bind fetch with
`engine.bind_async(b"fetch", ID)`. A script call `fetch(url)` creates a pending engine promise
`p`, calls the host function `ID` with `[p, url]` and returns `p` to the script. When the
response is ready (any time later, between other entries) the host calls
`engine.settle(p, Reply::RVal(v))` (or `RStr`, `RNum`, …; `Reply::RThrow(msg)` rejects with an
`Error`), which runs every reaction the script attached, in ECMAScript order. Host objects (a
`Response`) are `Reply::RVal(VHost(k))`. `new_promise()` makes a promise without a call (to hand
to a script function through `call`). Timers stay on the host: a timer's callback is a `call`
(which drains after it). A settle or call cut short by the step budget leaves jobs queued:
`pending_jobs() > 0`; give steps and call `run_jobs()`. Settling a promise twice, or a value that
is not such a promise, changes nothing (the drain still runs).

### Several scripts, rejections, the drain (wave 43)

Additions only: every wave 39 call keeps its signature, and `Outcome` and `Reply` are unchanged.

- **A page's scripts share one global scope as GlobalDeclarationInstantiation says.** `St`
  records the global names scripts declared: `lexs` (`let`/`const`/`class`), `vars` (`var`,
  `function`). Before a script runs, `specs.program_decls` checks its top-level names: a
  lexical name already declared by a script (either kind), or one of `undefined`/`NaN`/
  `Infinity`, or twice in the script, and a `var`/`function` name a script declared lexically,
  is a `SyntaxError` "Identifier 'x' has already been declared" and nothing of the script runs.
  Otherwise the names are noted and the script runs. Built-ins (`setup`, the host's names, the
  prelude: `Map`, `Promise`, …) are in neither list, so a page may redeclare them with any
  kind (`let Map = …`, `function Promise() {}`); the prelude's own code keeps its classes under
  hidden names. A `function` declaration of a name already bound replaces it (`specs.put_bind`
  in `name_decl` and `hoist_one`): the last declaration wins, at top level and in functions.
  `var` of a bound name keeps its value. The prelude runs with `run_program_as(…, false)`
  (no checks, nothing noted). `run_scripts(limits, source)` runs a file of scripts separated
  by `//@script` lines as a page's `<script>` elements (the demo does when it sees one).
- **`take_rejections() -> Vec<Value>` / `take_unhandled() -> Vec<Vec<u8>>`.** `St.rejected` is
  the list of promises rejected while they had no handler and not handled since (the prelude
  calls the natives `@track(p, reason)` / `@untrack(p)`, `specs.track` / `untrack`, where
  ECMAScript calls HostPromiseRejectionTracker "reject" / "handle"). `take_rejections` is HTML's
  "notify about rejected promises": when the queue is empty it returns their reasons, oldest
  first, and empties the list (`specs.unhandled`, `specs.after_take`, proved); while jobs wait
  it returns nothing and keeps them (a waiting job may still attach a handler).
  `take_unhandled` gives each reason's text (`name: message` for an error object), what a
  browser prints as `Uncaught (in promise) TEXT`.
- **`reject(p, v) -> Outcome`.** `settle` for any script value: rejects host promise `p` with
  `v` itself (an error object made with `call`, a string, …), then drains.
- **The drain after an uncaught exception, and jobs reported as jobs.** `run_more`, `run_main`
  and `call` now drain after an uncaught exception too (a browser's microtask checkpoint after
  a script or callback that threw); their outcome stays the exception (`finish`).
  `enter_script(src) -> Outcome` and `enter_call(f, args) -> (Outcome, Value)` are the same
  entries without the drain: the embedder then calls `run_jobs()`, whose `Outcome::Uncaught` is
  a job's, and may call it again (a job that threw is gone; the next one runs).
- **A job cut short by a budget is put back at the head of the queue** (`specs.job_after`,
  `put_back`, `cut_job`; proved: the drain `Agrees` with `specs.drain`, and `heap::put_back`
  and `heap::cut_job` are `≡` their specs). A job has a `cut` handler (`St.jobs`' `Job.cut`):
  the prelude's reaction jobs (`then`, `await`) and thenable adoptions carry one, which replaces
  the job in its slot and, when run, rejects the reaction's promise (an async function's
  promise) with `RangeError: Promise job cut short by the engine's budget`; the reaction is
  not run again. A `queueMicrotask` job has none: it goes back itself and runs again from its
  start when steps are given.

**What dom should call.** Per `<script>`: `enter_script(text)`, report its outcome as the
script's; then (unless a budget ran out or it was `Syntax`) `run_jobs()` in a loop while it
returns `Uncaught` (report each as a job's error) and `pending_jobs() > 0`; then
`take_unhandled()` and report each as `Uncaught (in promise) TEXT`. Per timer or event
callback: `enter_call(f, args)` then the same. For a fetch failure that carries a value:
`reject(p, v)`. Calling only the wave 39 entries still works: they now drain after a throw
too, and the rejections stay listed until taken.

What dom's tests see differently: `page_jobs_resume` keeps its log `9` (the cut job is a
reaction: its promise is rejected, the reaction not rerun) and `pending_jobs` counts the cut
handler in place of the cut job. A `<script>` that throws now has its jobs run at once (before:
at the next entry's drain). A page declaring `let`/`const`/`class` of a name that an earlier
script, or dom's own prelude (`fetch`, `Headers`, `Response`, `XMLHttpRequest`, `__response`,
`__fail`, `__net_done`, `__headers_text`, `__pending`, which dom runs with `run_more`, so they
count as a script's `var`/`function` names), declared now gets a SyntaxError for that script:
none of dom's 22 pages or tests does (checked by `tools/rbuild test //dom:all //nav:all`).

What is proved for wave 43: `run_program_as` `Agrees` with `specs.run_program_as` (the
redeclaration checks `program_decls`, `lex_check`, `var_check`, `redeclared`; `name_decl` and
`hoist_one` restated with `put_bind`); `track`/`untrack`/`drop_promise` `≡` their specs;
`take_rejections` `≡ specs.unhandled` and leaves `specs.after_take`; the drain with
`job_after`/`put_back`/`cut_job` `Agrees` with `specs.drain`; `queue_cut` `≡ specs.queue_cut`;
`type_of` and `object_keys` restated for symbols. Only tested: `run_scripts`, `reject`,
`enter_script`/`enter_call`/`finish`, `take_unhandled`'s texts, the prelude's tracking and cut
handlers, and the continuation transform's new cases.

Mutation checks, wave 43 (each made the named function's check fail, then restored):
`hoist_one` with `add_bind` instead of `put_bind`; `lex_check` ignoring restricted names;
`drop_promise` keeping the promise; `take_rejections` taking while jobs wait; `put_back` not
setting `head`; `job_after` dropping the cut job; `cut_job` losing the arguments;
`regex::exec_steps` reporting `start` as the match start, and returning one step more than
given; `type_of` ignoring symbols; `Object.keys` listing symbol keys
(`push_shown`).

### Async functions and generators (wave 39)

The parser rewrites the body of an `async` function (declaration, expression, arrow, object or
class method) and of a generator (`function*`, `*m() {}`) by a **continuation transform**
(`src/cps.rt`), not a state machine: `await e` / `yield e` ends a *region*; what follows in the
block, and after the block, becomes a nested arrow function, so every name in scope stays in
scope by closure. A region returns a *step* array: `[0, v, next]` suspended (`next(mode, x)` goes
on: 0 with the value x, 1 throwing x at the `await`, 2 returning x), `[1, v]` return, `[2]` end
of a try/catch/finally block, `[3, g]` go on with `g()` (a trampoline, so loops take no stack),
`[4, s]` leave the try statement around (running its `finally`), `[5, v, next]` `yield*`.
Expressions holding `await` are first flattened into hidden temporaries left to right (short
circuits and `?:` become `if`s). Loops become functions that return `[3, self]`; `break`/
`continue` of such a loop become `[3, K]` wrapped in one `[4, …]` per try statement crossed. The
prelude's drivers run regions: `@async` (an async function returns a promise; each `await` goes
on in a reaction job of `Promise.resolve(v)`: ECMAScript's Await), `@gen` (generator objects with
`next`/`throw`/`return`, `yield*` delegation, and `[Symbol.iterator]()`), `@try` (try regions).
The evaluator is proved against the transformed tree (as for the parser's other desugarings);
that the tree means the source is tested only (`corpus/async.js` against node).

`for … of` and spread over an object that is not an array (a generator, an object with a
`[Symbol.iterator]` method, a `Map` or `Set`) run the iterator protocol (`eval::for_iter`,
`eval::spread_iter`: `next`, `done`, `value`, and `return()` when the loop ends early): UNSPECIFIED
in the spec (`specs.iter_obj`), tested only. `Symbol.iterator` is the hidden string key
`"\uE000$iterator"` (there are no symbols). `Map` and `Set` (insertion order, SameValueZero),
`WeakMap` and `WeakSet` are prelude classes.

### The demo

`demo < script.js` prints what the script's `console.log` calls print; an uncaught exception
goes to standard error as `Uncaught NAME: MESSAGE` (status 1), a syntax error as `SyntaxError at
BYTE: CODE` (status 1), a budget as `out of steps`/`out of heap`/`too deep` (status 3). Budgets:
10^8 steps, 64 Mi heap units, depth 8000. Get it with `tools/rbuild build //script/demo` and
`tools/rbuild fetch //script/demo:demo OUT`.

## The language

Statements: `var`/`let`/`const` (lists, initializers; `const` needs one), function
declarations, `class` declarations (wave 30, below), `if`/`else`, `switch` (strict matching,
fallthrough, `default` anywhere, `break`), `while`, `do … while`, classic `for` (with `var`,
`let`/`const` or an expression in its head), `for (… of …)` over arrays, strings and (wave 39)
iterable objects, and
`for (… in …)` over keys (wave 34), labelled statements with `break L`/`continue L`,
`return`, `break`, `continue`, `throw`, `try`/`catch` (with or without a binding)/`finally`,
blocks, expression statements, empty statements. Automatic semicolon insertion at newlines, before `}` and at the
end; the restricted productions `return`/`throw`/postfix `++`/`--`.

Expressions: number literals (decimal with fraction and exponent, `.5`, `5.`, `0x`, `0o`, `0b`;
separators `1_000` since wave 49; no BigInts `1n` or legacy octals `012`), whose value is the
nearest double (`float::parse`); strings with every escape (`\n \t \r \b \f \v \0 \xHH
\uHHHH \u{H…}`, line continuations); templates, since wave 49 tagged ones too; `true`, `false`, `null`, `undefined`,
`NaN`, `Infinity`; array and object literals (string, number, identifier and computed `[k]`
keys, shorthand properties, method shorthand, `get`/`set` accessors, `...spread` of arrays in
array literals and of objects in object literals, holes `[a, , b]`); regular expression
literals `/…/flags` (wave 34); function expressions (named or not) and arrows (expression or
block body), with default parameters (`a = e`), a rest parameter (`...r`) and destructuring
parameters; destructuring (array and object patterns with defaults, nesting and rests) in
declarations, parameters, `for … of`/`in` heads and assignments; `this`;
operators with ECMAScript precedence and associativity: `+ - * / %`, `& | ^ << >> >>>`,
`== != === !==`, `< > <= >=`, `in`, `&& || ??` (short-circuit), `?:`, `= += -= *= /= %=
&&= ||= ??= &= |= ^= <<= >>= >>>= **=`, `**` (wave 39: right-associative, tighter than `*`, not
directly after a unary operator; the parser writes `a ** b` as a call of the hidden `@pow`,
Math.pow's native), prefix and postfix `++ --`, `! - + ~ typeof delete void`, `await` (in an async
function) and `yield`/`yield*` (in a generator),
`instanceof`, comma, `.name`, `[i]`, optional chains `?.name`, `?.[i]` and optional calls
`f?.()`/`o.m?.()`, calls (with `...spread` of arrays among the arguments), and `new`
of a named constructor (a script function or class, `Error`, `TypeError`, `RangeError`,
`ReferenceError`, `SyntaxError`, `Object` and `Array`).

Anything else (`await` in the rest of an optional chain, `yield*` in an async
generator (its call rejects with a TypeError), `with`, BigInt literals; class fields since
wave 71) is a syntax error
with its byte offset (`E_UNSUPPORTED`, `E_CHAR`, …). So are `break`/`continue` outside a loop and
`return` outside a function (`E_JUMP`), and nesting deeper than the parser's depth budget of 1600
(`E_DEEP`): 100 000 `(` give `E_DEEP`, never a crash.

Scoping is ECMAScript's in strict mode: `let`/`const` per block with the temporal dead zone,
`var` per function, function declarations hoisted to the top of their block or function, a fresh
`let` binding per iteration of a `for`, closures capture their scope; assigning an undeclared
name or a `const` throws.

Built-ins: `String`, `Number`, `parseInt`, `isNaN`, `isFinite`, `Error`, `TypeError`,
`RangeError`, `RegExp`, `Math.floor/ceil/abs/min/max/round/sqrt/trunc/sign/random`, (wave 39)
`Math.pow/exp/log/log2/log10/sin/cos/tan/atan/atan2/hypot/cbrt` (the float crate's `transc`:
special cases exact, results within one ulp of node, tested only), `Promise`, `queueMicrotask`,
`Symbol.iterator`, `Map`, `Set`, `WeakMap`, `WeakSet` (the prelude) and the
constants `Math.PI/E/LN2/LN10/LOG2E/LOG10E/SQRT2/SQRT1_2`,
`Number.isInteger/isNaN/isFinite/isSafeInteger` and `Number.MAX_SAFE_INTEGER/MIN_SAFE_INTEGER/
EPSILON/MAX_VALUE/MIN_VALUE/POSITIVE_INFINITY/NEGATIVE_INFINITY`, `JSON.stringify` (plain
data), `JSON.parse`, `Object.keys/entries/values/assign/freeze/isFrozen/getOwnPropertyNames`,
`Object.create/getPrototypeOf/setPrototypeOf`, `Array.isArray/from`, `String.fromCharCode`,
the prototypes `Object.prototype`, `Array.prototype`, `String.prototype`, `Number.prototype`
(and each function's own `prototype`); the number methods `toString` (with a radix) and
`toFixed`; string methods `length indexOf lastIndexOf slice substring split toUpperCase
toLowerCase trim trimStart trimEnd trimLeft trimRight charAt charCodeAt codePointAt at
includes concat toString startsWith endsWith repeat padStart padEnd localeCompare match
matchAll replace replaceAll search`; array methods `length push pop shift unshift splice
reverse sort fill flat flatMap map filter forEach find findIndex some every reduce concat join
slice indexOf lastIndexOf includes at entries keys values toString`; regexp properties and
methods `test exec toString lastIndex source flags global ignoreCase multiline sticky`; object
methods `toString hasOwnProperty`; function methods `call apply bind toString`. `Date.now` is
not built in: an embedder provides it as a host function named `Date.now` (the host table
makes `Date` a namespace object, as for any dotted name; the demo binds only `console.log`). Since wave 30 a method
is a value (`const f = s.toUpperCase` is a function; `f.call(s)` runs it). Those with a spec are listed under "What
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

### Wave 30 (scriptobj): objects, `this`, prototypes, classes and more syntax

Everything below is proved the same way as the rest of the evaluator: the clauses of
`ev_expr`/`ev_stmt` (`specs.Agrees (st.new, result) (L.expr …)`/`L.stmt`) are unchanged and
still proved, with the new cases in `expr_node`/`stmt_node` and new helpers, each with its own
`ensures sem` clause against a named spec:

- **`this` and method values** (step 1): `this` is the variable `Ident(A_THIS)`, put first in the
  `var` list of a function that uses it and set by `bind_this` (`specs.bind_this`) on each call;
  arrows see the enclosing one. A method of a built-in prototype is the value
  `VNative(M_X + atom)` (`specs.member_in`, `string_methods`, `array_methods`,
  `number_methods`, `object_methods`, `function_methods`); calling it runs it on its `this`
  (`native_method`, `array_call`, `string_call`, `object_call`). `call`/`apply`/`bind`:
  `fun_method`, `apply_args`, `apply_with`, `bind_fn` (a bound function is a `CBound` cell,
  called through `invoke_bound`), `invoke_this`, `call_index`. `map`/`filter`/`forEach` moved
  from `specs/Builtins.antt` to the evaluator (`array_each`, `each_go`, lemma `each_go-pos`),
  so they now call script callbacks through `L.fn` with a spec.
- **Prototypes, `new`, `instanceof`, classes** (step 2): an object with a prototype is
  `CInst(proto, entries)`, a function with own properties `CCtor`; `F.prototype` is made on
  first read (`make_proto`, `fun_get`). Property reads walk the chain (`obj_lookup`, `chain_go`,
  `chain_link`; `in` through `chain_has`; lemmas `chain-next`, `has-next` in
  `proofs/Heap.antt`). A link is followed only to an *older* cell (`p < c`), so the walk ends
  by construction and a cycle cannot be made (`set_proto_of` refuses one, see departures). `new`:
  `new_expr`, `construct`, `inst_cell`, `new_done`, `new_sem` (lemma `agrees-new`);
  `instanceof`: `instance_of`, `on_chain`, `native_instance`, `error_named`. `Object.create`/
  `getPrototypeOf`/`setPrototypeOf`: `object_create`, `get_proto`, `set_proto_of`
  (`specs/Builtins.antt`); `hasOwnProperty`: `own_has`. `class` is desugared by the parser
  (`class_decl`, `default_ctor`, `super_expr`) into a constructor function, methods set on its
  `prototype` and `Object.setPrototypeOf` for `extends`; the evaluator sees ordinary nodes.
- **Syntax** (step 3): rest parameters (`param_bind`, `param_go`), spread in argument and array
  lists (`list_one`, `spread_vals`, `spread_then`), `switch` (`switch_stmt`, `switch_in`,
  `case_find`, `default_at`, `switch_run`, `switch_done`, lemma `agrees-switch`), optional
  chains (`opt_rest`: the rest of the chain is evaluated with a hidden name, atom `"?."`, which
  no identifier spells, bound to the base's value; null/undefined short-circuits the whole
  chain), computed keys (`prop_go`'s `PropC` case, through `put_key`). Default parameters are
  desugared by the parser into `if (typeof a === "undefined") a = e;` at the top of the body
  (so no spec change).
- **Library** (step 4): `find`/`findIndex`/`some`/`every` (`array_find`, `find_go`,
  `find_stop`, `find_hit`, `find_miss`, lemma `find_go-pos`), `reduce` (`array_reduce`,
  `reduce_go`, lemma `reduce_go-pos`), `startsWith`/`endsWith` (`str_affix`, `occurs_in`,
  `ends_at`).

Hand proofs: `proofs/Ops.antt` (`ops-get_key-returns-in-VStr-clause-sem` and `-2-`, through
`equal_appends`: a key copied out of the string heap is equal to the one in it),
`proofs/Eval.antt` (`binary`, which needs `OP_INSTANCEOF` apart from the other operators).

**Restated spec functions** (each now says what ECMAScript says of the new feature; none was
weakened, and every theorem's statement is unchanged):

- `specs/Heap.antt`: every `Cell` match (`cell_size`, `kind_of`, `parent_of`, `bind_in_cell`,
  `bind_at_cell`, `set_bind_on`, `push_bind_on`, `prop_in_cell`, `prop_at_cell`, `count_of`,
  `elem_of`, `fun_of`, `set_prop_on`, `push_prop_on`, `set_elem_on`, `push_elem_on`,
  `pop_elem_on`) gained the `CBound`/`CInst`/`CCtor` cases; `push_prop_on` of a `CFun` now
  makes a `CCtor` (functions carry properties). For the old cells each is the old definition.
- `specs/Ops.antt`: `get_bytes` (reads go through the prototype chain, `fun_get` for functions,
  method values from the built-in prototypes in place of undefined), `native_member` (the
  `prototype`s, `Object.create`/`getPrototypeOf`/`setPrototypeOf`), `put_key` (functions take
  properties), `has_key` (`in` sees the chain and the built-in methods), `text_with` (a bound
  function's text is the native one).
- `specs/Numbers.antt`: `type_of` (a bound function is "function").
- `specs/Builtins.antt`: `native_fn` (`Object.create`/`getPrototypeOf`/`setPrototypeOf`),
  `string_method` (`startsWith`/`endsWith`).
- `specs/Eval.antt`: `binary` (`instanceof`), `new_expr` (script constructors; moved after
  `invoke`), `is_method` (new methods), `list_go` (spread), `prop_go` (computed keys),
  `param_go` (rest parameters), `call_body`/`call_node`/`call_fun` (they take `this`),
  `invoke_fun`, `invoke`, `call_member`, `call_with` (calls pass `this`; method values,
  bound functions, `call`/`apply`/`bind`), `expr_node` (`this`, `?.`, the new nodes),
  `stmt_node` (`switch`), `Evals`/`mk_lv`/`evals` (the record `Lv` gained `fn`, the
  evaluation of a call of a function value with a `this`, used by the callbacks).

**Programs without the new features**: the semantics is unchanged as far as the corpus shows.
The 24 corpus programs from before this wave, and their node outputs, are byte for byte the
same and pass. It is not a proved reduction: the restated definitions reduce to the old ones
for programs that use none of the new nodes, cells or methods, but that equivalence is not
stated as a theorem. Two observable changes for old programs, both toward ECMAScript: a read of
a built-in method name (`s.toUpperCase`, `o.hasOwnProperty`) gives a function, no longer
undefined; and `"toString" in o` is now true.

Mutation checks, wave 30 (each made the build fail with the named function's goal, then
restored): the prototype walk following a link to a *not older* cell (`ops-chain_get`); `new`
returning the instance when the constructor returns a native function (`eval-new_done`); `this`
bound as a non-constant (`eval-bind_this`); `switch` turning `continue` instead of `break` into
a normal completion (`eval-switch_done`); `some` with `every`'s stop rule (`eval-find_stop`);
`?.` treating null as not nullish (`eval-nullish_value`); `endsWith` comparing at 0
(`builtins-str_affix`); a parameter reading the second argument (`eval-bind_param`); `case`
matching on *not* strictly equal (`eval-case_find`); `reduce` without an initial value
starting at index 0 (`eval-array_reduce`); a computed key storing the key as its value
(`eval-object_lit`); the optional chain's hidden binding not constant (`eval-opt_rest`).

### Wave 34 (scriptlib): regular expressions, destructuring, accessors, the library

What is proved, what the specs leave UNSPECIFIED, and what is only tested:

- **Regular expressions** (`src/rx.rt`, bound to `//regex`). A literal `/…/flags` is lexed by
  the previous-token rule (a `/` starts a regexp unless it follows a number, string, name,
  regexp, `)`, `]`, `}`, `this`/`true`/`false`/`null`/`super`, a template end or `++`/`--`),
  compiled by `regex::compile` at parse time (a bad pattern or flag is `E_REGEX`, 14), and
  becomes a call of a hidden function making a regexp object; `new RegExp(p, f)` and
  `RegExp(p, f)` compile at run time (a SyntaxError if bad). Matching goes through one function,
  `rx::rx_exec`, which runs `regex::run_machine` on the engine's step budget and **is proved**:
  `ensures matched` — if it returns `RHit(a, e, g)` then `regex::specs::exec_spec` (the regex
  crate's spec of a search from `start`, sticky or not) gives `Some (a, e, g)`; `ensures none` —
  if it returns `RMiss` the spec gives `None`; `ensures same` — only `steps` changes; `ensures
  spent`. (`RHalt` means the step budget ran out: the run ends with `OutOfSteps`.) Everything
  built on it (`test`, `exec`, `lastIndex` with `g`/`y`, `match`, `matchAll`, `search`,
  `split`, `replace`/`replaceAll` with string or regexp patterns, `$&`, `$1`, `$<name>`, `$$`
  templates through `regex::replace_template`, function replacements) is UNSPECIFIED in the
  evaluator's spec (`rx_method`, `M_RE`, `N_REGEXP`) and tested against node
  (`corpus/regex.js`, test `regex_literals_and_budget`).
- **Syntax** (parser desugarings; the evaluator's theorem is about the tree they build, and
  that the tree means the source is tested by the corpus: `destructuring.js`, `syntax_more.js`,
  `accessors.js`, test `destructuring_labels_and_accessors_parse`):
  destructuring binds through hidden names (`U+E000 t<n>`): `[a, , ...r] = v` reads `t[0]`,
  `t.slice(2)`; `{k: p = d, ...r}` reads `t.k`, defaults on `=== undefined`, and the rest is
  a hidden call copying the other own keys; `for (k in o)` iterates a hidden array of keys
  (own, then inherited not seen yet, never `constructor`); `L: s` wraps `s` in a `try` that
  catches the hidden text `break L` (a loop body also catches `continue L`), and `break L`/
  `continue L` throw it (a `catch` inside rethrows it unseen); `f?.()` and `o.m?.()` are
  optional chains whose last link is the call (`o.m == null ? undefined : o.m()`); `delete o.k`
  is a hidden call, `void e` is `(e, undefined)`, `a op= b` for `&&= ||= ??=` short-circuits and
  for `&= |= ^= <<= >>=` is `a = a op b`; object spread is a hidden `Object.assign`.
- **Getters and setters** (`get k() {}`/`set k(v) {}` in object literals and classes, static
  ones too): an accessor is an object whose prototype is the marker `VNative(N_ACCESSOR)`,
  holding `get` and `set`. The evaluator's spec now says (`specs/Eval.antt`): a member read
  `o.k`/`o[k]` is `got (key_get …)` — exactly the old read unless it yields an accessor, then
  UNSPECIFIED (`eval-read_got` **proved** against `specs.got`); a plain `=` to a key whose own or
  inherited value is an accessor is UNSPECIFIED (`setter_at`, `eval-setter_hit` **proved**);
  every other read and assignment keeps its proved meaning (hand proofs
  `eval-ev_expr-returns-in-Member/Index-clause-sem` in `proofs/Eval.antt`). Getters run with
  `this` the object read, setters with the value assigned.
- **Library** (`src/library.rt`, `src/methods.rt`): `JSON.parse` (strict JSON, depth 512,
  SyntaxError otherwise), `Array.from` (arrays, strings by character, array-likes, a map
  function), `Object.entries/values/assign/freeze/isFrozen/getOwnPropertyNames`,
  `Number.isSafeInteger`, `String.fromCharCode`, and the array, string and number methods listed
  under "The language" (`sort` is a stable merge sort; `toString(radix)` follows V8's
  `DoubleToRadixCString`, checked on 400 doubles in every radix): UNSPECIFIED in the specs
  (`N_FIRST_LIB`..`N_LAST_LIB` in `native_fn`, `lib_array`, `lib_string`, `radix_call`), proved
  total within the budgets (each loop charges steps for its work), tested against node
  (`library.js`, `library_edges.js`).
- **New specs, proved**: `Object.keys` (`specs.object_keys`, `builtins-keys` `ensures sem`):
  for an object, a new array of its own keys in insertion order (`key_values`); a TypeError for
  null/undefined; an empty array for other non-array values; arrays and strings UNSPECIFIED. The
  Math and Number constants (`specs.native_member`, exact bits). The predicates `is_array_lib`,
  `is_string_lib`, `radix_call`, `is_accessor`, `setter_hit` agree with their specs.
- The printer prints optional method calls and declares the hidden temporaries (`var t;`) of
  destructuring assignments, so printed programs still parse back and run the same.

Mutation checks (each made the build fail, then was undone): `rx_exec` returning `RHit(start,
…)` instead of `RHit(i, …)` (`matched`); `keys` pushing key 0 every time (`loop-i`);
`read_got` returning undefined for a plain value (`sem`); `setter_hit` true for a missing key;
`Math.PI` one ulp off (`native_member`); `is_array_lib` without `values`.

### Wave 49 (scriptprops): property attributes, ToPrimitive, errors, more library

- **Property attributes** (`specs/Heap.antt`, `src/heap.rt`, `src/props.rt`): an `Entry` is
  `{ key, val, writable, enumerable, configurable }`; `St.locks` lists integrity levels
  (1 not extensible, 2 sealed, 3 frozen; a cell's level is the highest listed, `lock_level`).
  Restated specs (`Agrees` kept for the whole evaluator): `mk_prop` (all three true),
  `set_prop_found` (an overwrite keeps the entry's attributes, `keep_prop`), new `def_prop`,
  `lock_level`, `extensible`, `add_lock`; in `specs/Ops.antt` `obj_put` (refused with a
  TypeError when `put_refusal` says so: own non-writable, inherited non-writable data, or a new
  key on a non-extensible object), `put_index`/`put_length` (frozen, sealed, non-extensible
  arrays), `make_proto` (`constructor` not enumerable; `prototype` writable, not enumerable,
  not configurable); in `specs/Builtins.antt` `array_push`/`array_pop` (refused on frozen /
  sealed / non-extensible arrays), `shown_key` (`Object.keys` lists own enumerable string
  keys, of functions too), new `def_method` (the hidden `@defm(o, k, v)` the parser emits for
  class members: non-enumerable, writable, configurable); in `specs/Eval.antt` `update` and
  compound `assign` read the old value through `got` (an accessor there is UNSPECIFIED; the code
  calls the getter, then the setter through `set_through`, a getter-only accessor is a
  TypeError). `Object.defineProperty/defineProperties/getOwnPropertyDescriptor(s)`,
  `seal/preventExtensions/isSealed/isExtensible` (with `freeze`/`isFrozen` now real) are
  library natives (`N_FIRST_LIB2`..`N_LAST_LIB2`, UNSPECIFIED), proved total and tested against
  node (`attributes.js`). `for … in`, `Object.entries/values/assign`, object rest/spread and
  `JSON.stringify` skip non-enumerable properties and call getters (tested only;
  `JSON.stringify` also honours `toJSON(key)`); `delete` of a non-configurable property throws.
  Every program behaves as strict: a refused write or delete throws in sloppy code too (still
  so after wave 71, which added sloppy mode for unbound names and `this`).

- **ToPrimitive through methods** (`src/prim.rt`): `specs.user_prim` says when converting a
  value would call a function of the script (an object whose `@@toPrimitive`, `valueOf` or
  `toString`, own or inherited, is one). Restated specs, each UNSPECIFIED exactly there and
  unchanged elsewhere: `binary` and compound `assign` use `binop_hooked` (`prim_hook`: `===`
  never, `==` an object against a primitive, the others either operand), `unary_value`
  (`+x`, `-x`, `~x`), `update` (`++`, `--`), `template_go`, `index_get` (`o[k]`), `place_of`
  (`o[k] = v`), `native_fn` for `String` (`native_string_call`) and `Number`. The code then
  runs ToPrimitive (`prim_call`: `@@toPrimitive(hint)`, else OrdinaryToPrimitive), proved
  total, tested against node (`to_primitive.js`). Symbols (proved): `plus` and `template_go`
  throw a TypeError for a symbol, `sym.description` (`get_bytes`, `sym_desc`) and
  `String(sym)`/`sym.toString()` (`sym_string`, `sym_text`) give node's text; ToNumber of a
  symbol throws (StringToNumber is UNSPECIFIED, so that is tested only). `Date` gained
  `@@toPrimitive`, `toString`, `toDateString`, `toTimeString`, `toUTCString` in the prelude.

- **Errors**: `St.errs` holds the error prototypes `run::setup` makes. Restated specs:
  `throw_error` (an object whose prototype is its kind's, `err_proto`, with own `message` and
  `stack`, `stack_text`, not enumerable; before, own enumerable `name` and `message`), so every
  error the engine throws changes shape; `make_error` adds `cause` (`cause_on`);
  `native_instance` uses `error_inst` (the prototype on the chain); `native_get` gives
  `E.prototype` and `Error.captureStackTrace`; `text_with` gives an error's `name: message`
  (`error_text`; `is_error`, `error_text` and `stack_text` are `unfoldable` with answers in
  `proofs/Ops.antt`); `native_fn` has `ReferenceError`, `SyntaxError` (now global values) and
  `captureStackTrace`; `invoke_this` of an error constructor with an error as `this` is
  UNSPECIFIED (the code initializes it: `super(m)`). `AggregateError` is a prelude class
  extending `Error`. Tested against node: `errors_wave49.js`.

- **Async iteration** (only tested, as the rest of the continuation transform: the parser and
  `cps` are proved total, the prelude's drivers are not proved): `async function*` and
  `async *m()` (kind 3) are transformed like generators and run by the prelude's `@agen`, whose
  requests (`next`/`throw`/`return`) queue and are each answered by a promise; an `await` in
  one is marked by the hidden `@aw` so the driver tells it from a `yield`; `yield v` awaits v.
  `yield*` in an async generator is missing (the call rejects with a TypeError).
  `for await (p of e)` in an async function is parsed into `const I = @aiter(e); while (true)
  { const R = await I.next(); if (R.done) break; p = R.value; … }` (`@aiter`: the object's
  `Symbol.asyncIterator` method, else its iterator with each value awaited); leaving the loop
  early (break, return, throw) does not call the iterator's `return` (ES does). An `await` in
  a `switch`'s case test: the clause is chosen in a region (`cps::switch_region`), each test
  evaluated only when the ones before it did not match. Array destructuring of a value that
  is not an array takes all of its iterator first (`Array.isArray(t) ? t : [...t]`), so an
  endless iterator never ends (ES takes only what the pattern needs). Tested against node:
  `async_iter.js`.

- **Numbers, strings, arrays** (`src/extras.rt`, only tested; their specs leave them
  UNSPECIFIED: `method_on` for the number methods, `lib_array` for the array methods,
  `N_FIRST_LIB2`..`N_LAST_LIB2` for the functions): `toPrecision` and `toExponential` round the
  exact decimal value of the double (digits on base-10^9 big integers, a tie upwards, as
  ECMAScript says), `toExponential()` uses `float::print`'s shortest digits; `toLocaleString`
  of a number is its `toString` (node writes `1,234.5`); `parseFloat` and `Number.parseFloat`
  (the longest StrDecimalLiteral prefix, then `float::parse`), `Number.parseInt` is
  `parseInt`; `findLast`, `findLastIndex`, `toSorted`, `toReversed`, `with`; `Object.fromEntries`
  (arrays as entries, or `"0"`/`"1"` of other objects; an iterable through the iterator);
  `Array.of`; `String.raw` (also as a function on `{raw: [...]}`); `globalThis`, an object with
  the built-in globals made at the start (not the script's own globals: a departure); static
  blocks `static { … }` (`(function () { … }).call(Name)`); tagged templates call the tag with
  the array of cooked strings and the substitutions (the array has no `raw`, arrays having no
  named properties here, and is a new array at each call; ``String.raw`…` `` is written as a
  template of the raw texts by the parser); numeric separators (`lex::digit_run`). Labelled
  blocks and `catch` without a binding already worked. Tested against node:
  `numbers_wave49.js`.

Mutation checks for wave 49 (each made the check fail, then was undone): `put_refusal`
ignoring `writable` (`ops-put_refusal`); `lock_in` keeping the lower level (`heap-lock_in`);
`push_shown` ignoring `enumerable` (`builtins-push_shown`); `array_pop` allowing a sealed
array (`builtins-array_pop`); `user_prim` ignoring `valueOf` (`prim-user_prim`); `plus` checking
only its left operand for a symbol (`ops-plus`); `sym_desc` misreading the `$for ` prefix
(`ops-sym_desc`); a template's symbol TypeError with another message (`eval-template`);
`err_index` giving RangeError ReferenceError's index (`ops-err_index`); `error_inst` testing
`Error.prototype` for every kind (`ops-error_inst`); `throw_error` making `message` enumerable
(`ops-throw_error`); `cause_on` making `cause` enumerable (`eval-cause_on`); (item 3, only
tested, so checked by the corpus) `@agen` answering a `yield` with `done: true` made
`async_iter.js` differ from node; (item 4) `native_get` giving `Array.of` as
`Object.fromEntries` (`ops-native_member`); `array_member` giving `toReversed` as `toSorted`
(`ops-array_member`); (only tested) `round_to` rounding a 5 down made `numbers_wave49.js`
differ from node.

### Wave 57 (events): ToString through script methods, `call_value`, expandos on host objects

**API (additions).** `Engine::call_done(f, this, args) -> Done` and `Engine::call_value(f, this,
args) -> (Outcome, Value)` call a script function with a given `this`, within the engine's
budgets, without draining jobs (dom's event dispatch calls listeners this way).
`Engine::set_host_proto(v)`: the object host objects' free names are read from. `Reply::RFree`: a
host's answer meaning "not mine": the name is the object's expando (`St::hexp`, one expando object
per host object, made on the first write, with the host prototype `St::hproto` of that moment as
its prototype), else the prototype's.

**Proved / restated** (`specs/Ops.antt`, `specs/Eval.antt`):
- (a) `user_prim` restated (old wording: only an object with a script `@@toPrimitive`/`valueOf`/
  `toString`, `obj_user`; now also an array with such an element: ES's array ToString is `join`).
  `join_hook` (an array's `join`/`toString` with such an element or separator), `host_conv` (a
  host property set to such a value), `any_prim` (a host function given such an argument) and
  `k in o` with such a key are UNSPECIFIED in the semantics, like wave 49's `binop_hooked`: the
  code converts through the script methods (`String(x)`, `join`, templates, `+`, host arguments,
  `in`) and the corpus checks the result against node.
- (c) `call_done`: clause `sem` `Agrees … (invoke_this (ev answer program depth) st f this args)`
  and `spent`; `call_value`: `spent`.
- (b) `key_get`/`key_put` restated (old wording: a host object's read is `host_call ans st
  HOST_GET (o ∷ k ∷ [])` and its write `normal_then (host_call ans st HOST_SET …) …` whatever the
  reply; now `host_got`/`host_put`: the same for every reply but `RFree`, which reads `free_get`
  (the expando, else `hproto`'s property, else undefined) or writes `free_put` (the expando
  object, made with `hx_cell`)). Method calls: `host_meth` (old wording: the reply, `host_call`,
  for every reply; now `RFree` calls `free_call`: the free name read and called with `this` o),
  with a hand proof in `proofs/Eval.antt`.
- `Agrees`, totality (`eval` gives a result for every program within its fuel) and the budget
  theorems are kept: the build checks them unchanged.

**Only tested.** `script_test`: the corpus program `corpus/to_string_wave57.js` (its `.out` is
node's output) and `call_value_with_this`; expandos through dom (`dom_test`'s `27-expando` against
node, nav's and gweb's tests); dom's corpus page `28-tostring` against node.

**Not established.** `in` with a host object on the right throws "not supported"; an expando
object made before `set_host_proto` keeps no prototype; expandos are never enumerated
(`Object.keys` of a host object is empty).

Mutation checks, wave 57 (each made the named function's check fail, then restored):
`user_prim` ignoring arrays (`prim-user_prim`), `free_get` answering undefined for an existing
expando (`eval-free_get`), `call_done` calling with `this` undefined (`run-impl-Engine-H-call_done`).

### Wave 71 (scriptweb): sloppy mode, the global object, grammar corners

**API (additions).** `Engine::set_global_object(v)`: a host object that is the global object
(dom's `window`: `dom/src/page.rt` `engine_for` calls it right after binding `window`). Any other
value makes the global scope itself the global object again (the start). `A_ARGUMENTS`,
`A_H_STRICT`, `A_H_GOBJ` (atoms 195-197).

**The global object.** It is the value of the global scope's hidden first variable
(`A_H_GOBJ`, `specs.gobj`): the global scope as a value, `VRef(0)`, until the host gives its own.
The global scope is an object to scripts: `globalThis.x` reads variable x, `globalThis.y = 1`
assigns y or makes a new global variable y, `"k" in globalThis` asks whether a variable k exists
(`specs/Ops.antt` `scope_get`, `named_put`, `scope_put`, and `has_key`'s `K_SCOPE` case). With dom,
`window`, `self` and `globalThis` are the host object `window` and its free names (those dom
answers `RFree` for) are the global variables (`free_get`/`free_put` of the global object go to
the global scope, `specs.global_free`); a name bound nowhere is first asked of the host
(`HOST_GET` of `window`, so `innerWidth` and `location` read as globals) and then of the host
prototype, and only then a ReferenceError. (St has no new field: an extra field of `St` made
nav's `scripts_begin` proof fail, so the global object lives in the heap.)

**Sloppy mode.** Code is sloppy unless a `"use strict"` directive starts the script or the
function, or it is in a class body. In sloppy code assigning a name bound nowhere makes a global
(`specs.place_of`: `PKey (gobj st) name`), and a function called with `this` undefined or null gets
the global object (`specs.this_for`); in strict code the first throws "x is not defined" and the
second keeps undefined. The parser marks a strict function with the hidden variable
`A_H_STRICT` (`specs.strict_at` looks it up through the scopes). `arguments` is an array of the
arguments, bound in every non-arrow function that uses it (`specs.bind_arguments`). Duplicate
parameter names: the last wins (the earlier ones get hidden names). Legacy octal literals (`010`
is 8, `08` and `019` are decimal) and escapes (`"\101"`, `"\0"`, `"\8"`). `delete name` is false
for a variable and true for a name bound nowhere (`specs.unary`). ReferenceError messages carry
the name ("x is not defined", `specs.not_defined`). `with` is still refused (a SyntaxError).

**Grammar.** `for (x in a, b)` (the object is an Expression); regular expressions after a `}`
that closes a block (`if (a) {} /re/.test(s)`; the lexer keeps a stack of which `{` opened a
block and which an object literal, `opens_block`); HTML-like comments (`<!--` anywhere, `-->`
at the start of a line) and a `#!` first line; names with `\uXXXX`/`\u{…}` escapes; class fields
(`x = e;`, `x;`, static ones, private names `#x`, and since wave 49 static blocks): instance
fields are set by a hidden function the constructor calls first (with a base: after
`super(…)`, and at the end of an implicit constructor), static ones in order with the other
static members; a private name `#x` is the hidden property name U+E000 `#x` (never enumerated).
Already supported before this wave and now in the corpus: the comma operator everywhere, the
ASI corners (restricted productions, `++`/`--` on the next line), labelled `continue`,
`do … while (…)` without a semicolon, keywords as property names and accessor names, `async` as
a name, `\u{…}` in strings, optional catch binding, `??=`, `||=`, `&&=`. `import(…)` and
`import.meta` are refused with a SyntaxError ("not supported").

**Proved / restated** (old wording in parentheses):
- `read_var` (old: a name bound nowhere is a ReferenceError "is not defined" without the name):
  with a host global object, the host's `HOST_GET` reply (`host_ident`), `RFree` falling back to
  the host prototype (`free_ident`), else `not_defined` (the message with the name).
- `place_of` of an unbound name (old: a ReferenceError): strict code throws `not_defined`,
  sloppy code gives the global object's property.
- `bind_this` (old: `this` as given): `this_for` (the global object for undefined/null in a
  function without `A_H_STRICT`); `program_rest` binds top-level `this` to the global object
  (old: undefined).
- `call_body` binds `arguments` (`bind_arguments`, new).
- `unary`: `delete name` (new); `typeof` of an unbound name with a host global object is
  UNSPECIFIED (the code asks the host).
- `free_get`/`free_put` (old: always the expando): the global object's go to the global scope.
- `get_bytes`/`put_key`/`has_key` of the global scope (old: undefined / a TypeError / false):
  its variables (`scope_get`, `scope_put`, `bind_named`).
- `prop_go`'s computed-key case is `prop_c` (same meaning, its own function: the object
  literal's proof was too big for the default tactic once the state grew).
- `Agrees`, totality and the budget theorems are kept: the build checks them unchanged.

**Only tested.** The corpus programs `sloppy_wave71`, `grammar_wave71` and `minified_wave71`
(42 snippets of the shapes minifiers and bundlers emit), each against node; the lexer and parser
changes (total, but not specified).

**Departures (remaining).** Top-level code of a script is never strict (a `"use strict"` script
makes its functions strict, not its top-level statements or top-level arrows); octal literals and
duplicate parameters are accepted in strict code too; `this` is not boxed in sloppy calls
(`f.call(5)` gives the number); a global made by a sloppy assignment is a variable, so `delete`
gives false for it (ES: true); `arguments` is an unmapped array (`Array.isArray(arguments)` is
true, assigning a parameter does not change it); `new.target` is not supported (a SyntaxError);
computed field names (`[k] = v`) are refused; a field is set by assignment (a setter of the
prototype runs; ES defines it); `#x in o` is not supported.

### Wave 71: match results are arrays, array-likes, ES2023 arrays

**Arrays with named properties.** An array may now have properties that are not indices
(`a.foo = 1`, `"foo" in a`): they live in an expando object, an entry `(c, e)` of `St::hexp` with
c the array's cell (host objects' keys are at least `HOST_OBJ`, so the two never meet;
`specs/Ops.antt` `ax_find`, `ax_value`, `ax_has`, `ax_put`). `get_bytes`, `has_key` and `put_key`
of an array consult it (restated: old wording "a named key of an array other than `length` reads
undefined, writes are refused with 'not supported'"). Such properties are not enumerated by
`for … in`/`Object.keys` and not printed by `JSON.stringify` (as in ES for `JSON`, unlike ES for
`for … in`).

**Match results.** `exec`, `match` (non-global) and each element of `matchAll` give a real array
(`Array.isArray` is true, every array method works) with `index`, `input` and `groups` (an object
of the named groups, or undefined) as named properties (`src/rx.rt` `match_result`; UNSPECIFIED in
the spec, tested). `split` and global `match` already gave arrays.

**Array-likes.** Every `Array.prototype` method may be called with any `this` but undefined and
null (`Array.prototype.map.call("abc", f)`, `[].slice.call(arguments)`, `push.call(obj, …)`):
`this[0..length)` is copied to a new array, the method runs on that, and the methods that change
their array (`push`, `pop`, `shift`, `unshift`, `splice`, `reverse`, `sort`, `fill`, `copyWithin`)
write the elements, delete those past the new length and set `length` back (`eval::like_call`).
`specs.array_call` of a value that is not an array was a TypeError (old wording: "a method of
arrays on `this`: a TypeError unless `this` is an array"); it is now UNSPECIFIED for values other
than undefined and null, which keep the TypeError.

**ES2023.** `copyWithin`, `reduceRight`, `toSpliced` and `toLocaleString` (as `toString`) are new
(`src/methods.rt`, `src/extras.rt`; UNSPECIFIED, `specs.lib_array`); with them every method of
ES2023's `Array.prototype` exists. Tested by `corpus/arrays_wave71.js` against node.

### Wave 71: garbage collection, out of heap

**API (additions).** `Engine::collect(&mut self, extra: &[Value]) -> usize`: a collection, with
`extra` the values the embedder holds that may be reachable from nothing else (a handler it
keeps, a promise it will settle); the result is the heap units given back. `run_collected(limits,
source, stress, off) -> (Outcome, Vec<u8>, usize)`: `run` with `console.log` (`Console`) and a
collection before each top-level statement and each round of the microtask drain when the use
passes a threshold (a quarter of the limit, then twice what the last collection left, at least an
eighth of the limit), every time with `stress`, never with `off`; the third result is the heap's
high-water mark. `GcState` holds that schedule. `run_scripts` collects before each script and each
drain the same way. The demo runs programs through `run_collected` (a first line `//@heap`
prints the high-water mark on standard error; `//@heap nogc`, `//@heap stress`).
`heap::free_cell`, `eval::program_start`, `eval::drain_step` support these.

**The collector** (`src/gc.rt`). Roots (`specs.gc_roots`): the global scope (cell 0: every global
variable, the global object, the built-ins and the prelude's hidden globals), every value of the
microtask queue (functions, arguments, cut handlers), the unhandled rejections, the error
prototypes, the expandos of host objects, the host prototype, and `extra`. A cell's references
are its slots (`specs.slot`: a scope's parent and variables, an object's property values, an
array's elements, a closure's scope, a bound function's target, `this` and arguments, an
instance's prototype, a constructor's scope); an array's expando (an entry of `hexp` keyed by
the array's cell) is reached through the array. The mark is a work list (not proved complete);
then the closure check (`closed`, proved: `specs.Closed`) confirms every root is marked and every
slot and expando of a marked cell points to a marked cell; if it fails nothing is freed. The
sweep makes every unmarked cell `CFun(0, 0)` and lowers `used` by its size (`heap::free_cell`).
Collections run only where nothing but the roots can hold a cell: between top-level statements
(each is `run_list` of one statement after `program_start`, the same steps `program_rest`
takes) and between microtask jobs, never inside the evaluator, so no evaluator spec changed.

**Proved.** `gc::collect`'s `kept` (and `Engine::collect`'s, the same clause):

    (c : ℕ) → specs.Reach st.old (specs.gc_roots st.old extra) c
        → specs.cell_at st.new c ≡ specs.cell_at st.old c

with `Reach` an inductive relation (`specs/Gc.antt`: a root; a slot of a reachable cell; the
expando of a reachable array), plus `cells` (no cell moves: the cell count is unchanged) and
`spent`. The proof: `proofs/Gc.antt` `reach-marked` (closed marks hold every reachable cell, by
induction on `Reach`), `slot-past`, `collect-kept`, and the hand answers
`gc-collect-returns-clause-kept` and `heap-free_cell-returns-clause-other`. Every earlier
theorem is unchanged, `Agrees` included: collections are outside every function with a `sem`
clause. Not proved: that unreachable cells are the only ones freed is true by construction
(only unmarked cells are freed) but the mark is not proved to be the least closed set, so a
collection may keep garbage (it never does in the tests); that the program after a collection
behaves as before (that the semantics reads only reachable cells) is tested, not proved: every
corpus program runs with a collection before every top-level statement and every job
(`run_console` uses `run_collected` with `stress`) and must print what node prints.

**Out of heap.** Running out of heap inside a `try` block that has a catch clause throws a
RangeError ("out of heap", made at the start and kept in the hidden global `A_H_OOM`,
`specs.oom_error`) instead of ending the run (`specs.heap_catch`; `try_stmt` restated, old wording
"after_try (L.stmt st env b)": a halt was never caught). Without a catch clause, or outside any
`try`, it is still `Outcome::OutOfHeap`. Departures: no collection runs at that point (the
evaluator's frames hold cells no root reaches), so the handler runs with the heap still nearly
full and may itself run out; `finally` blocks between the failing allocation and the catch do
not run; the same error object is thrown each time.

**Heap high-water marks** (`//@heap` with the demo's 64 Mi-unit heap): the corpus programs never
reach the first threshold (largest 34 709 units, `library.js`), so their marks are unchanged by
the collector; see the wave's report for marks with `stress` and for the allocation benchmarks.

**Not established.** Cells are not reused: a freed cell keeps one unit and its slot in
`St::cells`, so a program that allocates without end still runs out, later (an allocation that
reuses a slot would change `specs.alloc`, which every evaluator spec is built on). Strings are
never freed. dom does not collect yet: it holds script values (listeners, timers, pending
fetches) that it would have to pass as `extra` (or keep reachable from the global scope), which is
a change to dom left for a later wave.

### Wave 71: the rest of the library holes (item 3)

All of these are tested against node (`corpus/library_wave71.js`, `corpus/numbers_wave71.js`);
none has a spec beyond the existing UNSPECIFIED ranges (`lib_string`, `N_FIRST_LIB2`..
`N_LAST_LIB2`) and the prelude.

- `Object.is` (native, SameValue). `Object.getOwnPropertyNames`/`getOwnPropertyDescriptors` and
  `Object.setPrototypeOf` were already there.
- `Reflect` (prelude): `apply`, `construct` (no `newTarget`), `defineProperty`,
  `deleteProperty`, `get`, `getOwnPropertyDescriptor`, `getPrototypeOf`, `has`, `isExtensible`,
  `ownKeys` (string keys only: `getOwnPropertyNames`), `preventExtensions`, `set` (no receiver),
  `setPrototypeOf`; a TypeError for a non-object target.
- `Proxy` (prelude), partial: of a function, a function that calls the `apply` trap; of an object
  (or array), a new object with an accessor per own property the target has when the proxy is
  made, calling the `get` and `set` traps. Not trapped: properties added later, `has`,
  `deleteProperty`, `ownKeys`, `construct`, `defineProperty`; `p === target` is false and a
  proxy of an array is not an array of the target's length. (A full Proxy needs the evaluator to
  call traps on every property access: later.)
- `WeakRef` and `FinalizationRegistry` (prelude): strong. `deref()` always gives the target, and
  the cleanup callback never runs. `WeakMap`/`WeakSet` stay strong (as before).
- `Intl` (prelude), en-US fixed formats: `NumberFormat` (`decimal`, `percent`, `currency` with `$`
  for USD and the code otherwise, `minimumFractionDigits`, `maximumFractionDigits`,
  `useGrouping`; rounding is `toFixed`'s), `DateTimeFormat` (`M/D/YYYY`, with `h:mm[:ss] AM` when
  time fields are asked; always UTC; `resolvedOptions().timeZone` is "UTC"), `Collator`
  (`localeCompare`), `PluralRules` (`one` for 1, else `other`). `Date.prototype.toLocaleString`,
  `toLocaleDateString`, `toLocaleTimeString` use them.
- `JSON.stringify` with a replacer function or key list and an indent; `JSON.parse` with a
  reviver (prelude wrappers around the engine's JSON, which still does all the work when no such
  argument is given). Since `JSON` names the prelude, a program that uses JSON loads it (about
  3 000 heap units, under 10 ms after item 5).
- `String.prototype.normalize` (native): NFC composes a Latin-1 letter and a following combining
  grave, acute, circumflex, tilde, diaeresis, ring or cedilla into the precomposed letter; NFD
  splits those; NFKC/NFKD are taken as NFC/NFD; anything else unchanged; a RangeError (the
  engine's generic message) for another form.
- `localeCompare` (native): an approximation of ICU's root collation for ASCII (white space and
  punctuation, then digits, then letters case-folded; other bytes after by value; then lowercase
  before uppercase). Not ICU: accented letters sort after `z`, and punctuation keeps byte order.
- `BigInt` refused: a literal `10n` is a SyntaxError, and the global `BigInt` stays undefined (so
  feature tests take their fallback; node has it).
- `eval` and `Function` of a string are refused with an EvalError ("Code generation from strings
  is not supported"), as a browser does under a CSP without `unsafe-eval`; `eval` of a
  non-string gives it back, and `eval("this")` / `Function("return this")` (the global-object
  idiom of bundlers) give the global object. Running new source from inside a script needs the
  engine to add a program while evaluating one (programs are kept by `Engine`, outside `St`):
  later. Direct eval's access to local scope is missing too.
- `new` takes a member expression as the constructor (`new a.b.C()`, `new x[k]()`, `new (f())()`;
  before, only a name: `new o.F()` was `(new o).F()`).
- Speed (item 5): number texts with at most 15 digits and a small exponent are read with one
  float operation (`ops::parse_bits`) instead of `float::parse` (about 1 ms each): number
  literals, `Number("12")`, `+s`. Loading the prelude went from 0.37 s to under 10 ms; a page of
  2 000 number literals from 2.4 s to under 10 ms. Not done: number-to-text (`"" + n`, about
  0.1 ms each through `float::print`, which `specs.num_text` pins), slots or shapes.
- Not done: class expressions (`var C = class {}`, `{ K: class {} }`) do not parse;
  `Symbol.iterator` as a readable property of arrays, strings and `arguments`
  (`[][Symbol.iterator]` is undefined; `for…of`, spread and destructuring of them work, as do
  Map, Set, generators and objects with their own `[Symbol.iterator]`); built-in prototypes
  (`Array.prototype`, `String.prototype`, …) still refuse new properties, so polyfills that add
  to them throw.

## What is only tested

- That the spec of the evaluator is ECMAScript's (with the departures below): by reading, and
  by the corpus, which the evaluator (proved to agree with the spec) runs as node does.
- The evaluator's behaviour: the corpus (`corpus/*.js`, 59 programs: arithmetic, strings,
  closures, hoisting and the TDZ, control flow, exceptions with `finally`, arrays, objects, JSON,
  equality, Math and parseInt, recursion, sorting, linked structures, ASI, scope, an uncaught
  error; and from wave 24 `doubles` (fractions, NaN, Infinity, -0, rounding), `bitwise`,
  `math_more` (the new Math and Number functions, `toFixed`) and `formatting` (number to text
  at the edges: exponents, 1e21, 5e-324, shortest digits); and from wave 30 `this_methods`,
`prototypes`, `constructors`, `classes`, `spread_params`, `switch`, `optional`,
`computed_keys`, `array_callbacks`, `string_affix`; and from wave 34 `regex`, `destructuring`,
`syntax_more`, `accessors`, `library`, `library_edges`; and from wave 39 `promises`,
`microtasks`, `async`, `generators` (also iterables, Map/Set/WeakMap) and `exponent` (`**`,
the elementary Math functions); and from wave 43 the multi-script programs `redeclare`,
`unhandled`, `checkpoint` (run by `run_scripts`, node by `gen/multi.js`) and `symbols`,
`class_computed`, `async_switch`, `async_let_loops`, `string_chars`, `dates`; and from wave 49
`attributes`, `to_primitive`, `errors_wave49`, `async_iter`, `numbers_wave49`). Each program's output and its uncaught-or-not equal node's (`gen/corpus.py --node`
  reruns node, offline, and writes `src/corpus.rt`).
- The built-ins without a spec (`split`, `JSON.stringify`, `Object.keys` of arrays and
  strings, `toFixed`, `Math.random`, and wave 34's regexp methods and library functions) and StringToNumber (`str_number`, `float::parse`). (`map`, `filter`,
  `forEach` have a spec since wave 30.)
- The parser's desugarings (classes, default parameters, the optional chain's hidden name):
  the evaluator is proved against the tree the parser builds; that the tree means the source
  is tested by the corpus only.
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
- Not done (wave 34, still in wave 39): specs for `split` and `JSON.stringify` (still
  UNSPECIFIED). The regexp methods and the library functions are specified only through
  `rx_exec` (matching) and not as whole operations.
- Only `regex::exec_spec`'s meaning is relied on. Since wave 43 `rx_exec` calls
  `regex::exec_steps` (added to `regex`: `exec` also returning the steps left, with `exec`'s
  `matched`/`none` clauses and `used { result.1 ≤ steps }`), instead of driving
  `regex::run_machine` itself; its own loop, `init_at` and their invariants are gone.
- Wave 39's prelude (Promise, the async and generator drivers, Map/Set) is JavaScript run by the
  proved evaluator: its *code* is not proved to be ECMAScript's algorithms; the job order and
  results are tested against node only. The continuation transform (`src/cps.rt`) is proved
  total (every function bounded by a depth budget) and nothing more.
- The iterator protocol in the evaluator (`for_iter`, `spread_iter`) and the elementary Math
  functions have no spec (UNSPECIFIED: `Agrees` holds trivially there).
- That programs not using wave 30's features behave as before is shown by the unchanged corpus,
  not by a proved reduction.
- Missing (listed, wave 49): `String.prototype.normalize`; BigInt (`1n` is a syntax error,
  there is no `BigInt`); `with` (a syntax error); `eval` (not defined: a ReferenceError);
  `yield*` in an async generator; class fields (since wave 71: only tested). Specs of `toFixed`, `toPrecision`,
  `toExponential` and of StringToNumber: number formatting and parsing stay tested only
  (`float::fixed` and `float::parse` have no spec in `//float`; `float::print` is proved
  `≡ specs.print_text`, and the engine's number-to-text is stated with `print_text`).
- The stack per depth unit is measured, not proved.
- Time per step is not bounded by the step budget alone: string operations (`indexOf`, `split`,
  `+`) take time linear (or, for `indexOf`, the product of the lengths) in strings that the heap
  budget bounds.

## Departures from ECMAScript

- Numbers are ECMAScript's doubles, with one NaN (no operation of the language tells NaN
  patterns apart). `**`, `Math.pow` and the other elementary functions are correctly rounded
  except within about 2^-110 of a rounding boundary; V8's are not always (node gives
  `10 ** -5` as 0.000009999999999999999, this engine 0.00001; node's `Math.hypot` differs from
  the correctly rounded value on 14% of the tested pairs), so results may differ from node's in
  the last place. `a **= b` evaluates the target's parts twice (as `<<=` already did).
- Several scripts (wave 43): a `function` declaration of `undefined`/`NaN`/`Infinity` at top
  level is not refused (ES: a TypeError, CanDeclareGlobalFunction); names bound by the host
  (`set_global`, e.g. `document`) or the setup may be redeclared lexically (ES: a
  non-configurable global property refuses a lexical declaration only if it is a restricted
  global property: the same for `document`, which is an accessor of the window); a `let` that
  repeats a name in a function's scope is not a SyntaxError there (only at a script's top
  level); a `function` declared after another of the same name in a block wins in the whole
  scope (as at top level).
- Unhandled rejections (wave 43) are taken only when the queue is empty, so after a budget cut
  they wait for a later drain; a promise handled after it was reported is not reported as
  handled (HTML's `rejectionhandled` event does not exist here).
- A job cut short by a budget (wave 43) is not an ECMAScript notion: a reaction's promise is
  rejected with a RangeError and a `queueMicrotask` callback runs again from its start.
- Promises and async (wave 39): a promise's hidden state
  is own properties with hidden names (U+E000 `$…`); since wave 43 `Object.keys`, `for … in`
  and `JSON.stringify` skip them (they are symbols), but `Object.assign` and spreads copy them.
  In an async function or generator: the `let` of a `for (let …)` head
  whose body awaits is (since wave 43) one binding per iteration when the head declares plain
  names (a destructuring `let` head is still one binding for the loop); a function
  declared after an `await` in the same block is hoisted only within its region (it cannot be
  called before the `await`), and a function declared anywhere in it is hoisted to the region
  it is in, so it does not see a `let`/`const` declared after an `await` that comes before
  its declaration (a ReferenceError); `o.m(await x)` reads `o.m` after the arguments; the hidden
  temporaries are `var`s of the function; `arguments` is not available (as everywhere here;
  since wave 71 it is, as an unmapped array).
  Since wave 43 `for … of`, spread and `yield*` run over a string's characters by
  code point (and since wave 49 so does array destructuring of anything but an array) (UTF-8 sequences; UNSPECIFIED in the spec, `iter_obj`). `Map`/`Set` iterators read entries by index,
  so deleting an entry already visited during iteration skips the next one; lookups take linear
  time; weak collections hold keys strongly. Symbols (wave 43) are strings starting with U+E000
  (no source text can write one): `typeof` gives `"symbol"` (`specs.type_of`), `Object.keys`
  (`specs.object_keys`, proved), `for … in`, `Object.entries`/`values` and `JSON.stringify`
  skip properties keyed by one (which also hides promises' and generators' hidden state from
  them); `Object.assign` and object spread copy them (as in ES). Since wave 49 `String(s)` and
  `s.toString()` give `Symbol(d)`, `s.description` is d, and `s + ""`, `${s}`, `+s` and
  `new Symbol()` throw TypeErrors. Departures: `Symbol.for(k)` is the same
  symbol for the same k across the engine's life; the well-known symbols other than
  `iterator` are inert keys.
- `Date` (wave 43, prelude): time values, `Date.UTC`, `Date.parse` of the ISO forms only
  (other formats give NaN; node also reads RFC 2822 and its own forms), `toISOString`,
  `toJSON`, the UTC getters, `getTime`/`setTime`. The clock is the host's
  (`Engine::set_time(ms)`, 0 until set). The local time zone is UTC (the local getters are the
  UTC ones, `getTimezoneOffset()` is 0); no setters but `setTime`; `toString`, `toDateString`,
  `toTimeString`, `toUTCString` (wave 49) print UTC as node does with `TZ=UTC`, and
  `toLocaleString` is `toString`. Since wave 49 `+d`, `d - e`, `d + ""`, `String(d)` go through
  `Date.prototype[Symbol.toPrimitive]`, and `JSON.stringify(d)` through `toJSON`. `structuredClone` copies plain
  objects, arrays, Dates, Maps and Sets (cycles kept); it throws an `Error` named
  `DataCloneError` (node: a DOMException) for functions and symbols, and copies class instances
  as plain objects (node: the same, own enumerable data only).
- Strings are byte strings (UTF-8 as written): `length`, indices, `slice`, `charAt`,
  `charCodeAt` count bytes; `<` compares bytes; `toUpperCase`/`toLowerCase` change ASCII letters
  only; `trim` removes ASCII white space only. So do the wave 34 additions: `padStart`/
  `padEnd`/`at`/`lastIndexOf`/`codePointAt` count bytes, regexp `index`, `lastIndex`,
  `search` results are byte offsets (node: UTF-16 units; the same for ASCII), `sort` without
  a comparator and `localeCompare` compare bytes (code point order; node compares UTF-16 units
  and `localeCompare` uses the locale).
- Objects keep insertion order for every key (ECMAScript puts integer-like keys first).
  Property attributes (wave 49): an object's own properties are writable/enumerable/
  configurable as ECMAScript says, but an array's elements carry no attributes of their own:
  they are all writable, enumerable and configurable unless the array is sealed or frozen
  (`Object.defineProperty` on an element or `length` with other attributes is a TypeError);
  a non-extensible array refuses `a[n] = v` past its end and `push` with arguments but not
  `a.length = n` growth. Integrity levels (`preventExtensions` < `seal` < `freeze`) never go
  back down. A function's `prototype` object is made when first read, so
  `Object.getOwnPropertyNames(f)` lists `prototype` only after that (or after
  `defineProperty`/`getOwnPropertyDescriptor`). A failed write or delete throws a TypeError in
  sloppy code too (every program behaves as strict here). Functions carry the properties
  scripts set, and `prototype`; `f.name` and `f.length` are undefined.
- Prototypes (wave 30): a prototype link may only point to an *older* object (made before), to
  null or to `Object.prototype`. `Object.setPrototypeOf(o, p)` with a newer `p` throws a
  TypeError (ECMAScript allows it unless it makes a cycle), so a cycle can never exist and every
  chain walk ends; objects made by `new`, `Object.create` and `class` always satisfy this.
  `Object.create` takes an object, null or `Object.prototype` (not an array or function). The
  built-in prototypes are fixed values: a script cannot add methods to `Array.prototype` etc.
  (writing a property of one is a TypeError), and `Object.create(null) instanceof Object` is
  true. `x instanceof Error` (and the other error kinds) tests whether the kind's prototype is
  on x's chain (wave 49; before, x's own `name`).
- `class` is sugar the parser expands (methods are defined, not enumerable, by the hidden
  `@defm`, wave 49), a class can be called without `new`, `extends` needs an identifier naming a
  constructor and the global `Object` not shadowed, the default derived constructor passes at
  most 8 arguments to the base, statics are not inherited, and there are no fields (since
  wave 71 there are), getters,
  setters (accessors since wave 34) or private names. Computed method names (wave 43:
  `[k]() {}`, `*[Symbol.iterator]() {}`, static too) are evaluated with the other members. `super(...)` and `super.m(...)` work only in
  a class with `extends`.
- `new` takes a name (`new F(...)`, not `new (expr)(...)` or `new a.b()`); arrows are rejected
  as constructors but still get a `prototype` property when it is read.
- ToPrimitive (wave 49) calls `@@toPrimitive`, `valueOf` and `toString` of plain objects and
  class instances only when one of them is a function of the script (own or inherited); a
  getter in their place is not called, and the built-in methods give the default text. An
  array's text (`join`, `String(a)`, `a + ""`) gives each element's default text (ES: each
  element's own `toString`), and functions' own `toString`/`valueOf` are not called. `o.k(…)`
  with an object key `o[x](…)` uses x's default text.
- Spread (`...x`) takes arrays, (wave 39) iterable objects and (wave 43) strings. Default
  parameter expressions are evaluated at the top of the body, so they can see functions declared
  in the body (ES: a separate parameter scope). `o.k(args)` evaluates the arguments before
  reading `o.k` when `k` names a built-in method (as before this wave).
- `o.m?.()` with `o` null or undefined gives undefined (ES: a TypeError, since only the call is
  optional). Labelled jumps are hidden exceptions: a `finally` between the jump and its label
  runs (as in ES), and a `catch (e)` there rethrows them unseen. `matchAll` returns an array of
  matches (not an iterator); match results are array-like objects (`Array.isArray` is false;
  since wave 71 they are arrays with `index`, `input` and `groups`);
  array `entries`/`keys`/`values` return arrays. `String(re)`/`re + ""` give `[object Object]`
  (a regexp's `toString` is built in; use `re.toString()` or `re.source`). `sort` with a
  comparator that is not consistent may order differently from V8 (ES leaves the order
  implementation-defined). `Array(n)` cannot be called and `new Array(n)` is empty.
- `find`/`some`/`every`/`reduce` with a callback that is not a function throw only when they call
  it (an empty array returns the empty result).
- Writing an array element past the end fills with `undefined` (no holes); `new Array(n)` ignores
  `n`; array keys are decimal numbers of at most 15 digits.
- Errors (wave 49) have the prototypes of their kinds (`Error.prototype`, `TypeError.prototype`,
  …, made when the engine starts, `name` inherited), their own `message` and `stack` (not
  enumerable) and the engine's own messages (not V8's); `stack` is the short text `NAME: MESSAGE`
  then the line `    at <anonymous>` (no frames). `Error.captureStackTrace` does nothing.
  `Error.call(o, m)` with an error o (what `super(m)` in a class extending an error constructor
  becomes) gives o its `message`, `stack` and `cause` (ES: it makes a new error and leaves o
  alone). `Object.prototype.toString.call(e)` is e's text (node: `[object Error]`); an error's
  text uses its `name` and `message` only when they are strings. `new E(...)` of an error
  constructor still goes by the name E (not its value). `String(f)` of a function is
  `function () { [code] }`.
- Strict-mode scoping only (assigning an undeclared name throws). Since wave 71 sloppy code
  makes a global instead (see the wave 71 section for what stays strict).
- `JSON.stringify` takes one argument; a cyclic value runs out of depth (`TooDeep`) instead of
  throwing a TypeError. Converting a deeply nested array to text is bounded by the depth budget.
- Running out of steps, heap or depth ends the run (`OutOfSteps`, `OutOfHeap`, `TooDeep`): it is
  not an exception, `catch` does not see it and `finally` does not run. ECMAScript has no budgets
  (node throws a catchable RangeError for a too-deep stack).
- There is no garbage collector inside the evaluator: collections run only at the points
  wave 71 lists (between top-level statements and microtask jobs in `run_collected`, between
  scripts and drains in `run_scripts`, and when the embedder calls `Engine::collect`); a freed
  cell keeps one heap unit (its slot), cells are never reused, and strings are never freed.
- `console.log` (the demo's host) prints a primitive as ECMAScript's ToString does and any object
  as `[object]` (node's util.inspect prints its contents).

## Layout

`src/`: `lex.rt` (lexer), `parse.rt` (parser), `heap.rt` (state and heap primitives), `ops.rt`
(conversions, operators, the number model), `eval.rt` (evaluator), `builtins.rt`, `rx.rt`
(regular expressions), `library.rt` and `methods.rt` (wave 34's library), `run.rt`
(`run`, `Engine`), `print.rt`, `cps.rt` (wave 39: the continuation transform), `prelude.rt`
(generated from `gen/prelude.js`), `tests.rt`, `corpus.rt` (generated). `specs/`: `Heap.antt`,
`Numbers.antt`, `Text.antt`, `Ops.antt` (conversions, operators, properties), `Builtins.antt`,
`Eval.antt` (the big-step semantics), `Impls.antt`. `proofs/`: `Invariants.antt` (loop
invariants, sizes), `Heap.antt` (lemmas), `Sem.antt` (lemmas for `Agrees` and loops),
`Eval.antt` (hand proofs), `Console.antt`, `Rx.antt` (a lemma for the regexp binding). `corpus/`: programs and node's outputs. `gen/`:
`corpus.py`, `prelude.js` and `prelude.py`. `demo/`: the Linux demo.
