# shell: the command language

A line editor, a parser and printer for commands, and `execute`, which runs a command against a
`store::Store`. Everything in this crate is `#[total]` and does no I/O. `demo/` is a binary that runs
the shell on standard input and output.

```rattle
pub const CAPACITY: usize = 1024;
pub enum Command { Put(Vec<u8>), Get([u8; 32]), Root, SetRoot([u8; 32]), Help, Halt }
pub enum ParseError { Empty, Unknown, Arity, BadHash, Unterminated, BadEscape }
pub enum Outcome { Continue, Exit }

pub fn parse(line: &[u8]) -> Result<Command, ParseError>;
pub fn print(cmd: &Command) -> Vec<u8>;
pub fn decode_hash(word: &[u8]) -> Option<[u8; 32]>;
pub fn encode_hash(hash: &[u8; 32]) -> Vec<u8>;
pub fn execute(cmd: Command, store: &mut Store, out: &mut Vec<u8>) -> Outcome;

pub struct LineEditor { /* line: Vec<u8>, at most CAPACITY bytes */ }
impl LineEditor {
    pub fn new() -> LineEditor;
    pub fn line(&self) -> &[u8];
    pub fn feed(&mut self, byte: u8, echo: &mut Vec<u8>) -> Option<Vec<u8>>;
    pub fn feed_all(&mut self, bytes: &[u8], echo: &mut Vec<u8>, lines: &mut Vec<Vec<u8>>);
}
```

`tools/rbuild build //shell/...` proves all of it, with no axioms and nothing unproved except the
I/O loop of the demo's `main`; `tools/rbuild test //shell:all` runs the examples in `src/tests.rt`.

## The language

Words are separated by spaces. Inside double quotes a space is part of the word, and a backslash must
be followed by `"` or `\`, which it stands for. Quotes may open and close anywhere in a word
(`a"b c"d` is `ab cd`, `""` is the empty word). Outside quotes every other byte, a backslash
included, stands for itself. The commands are `put TEXT`, `get HASH`, `root`, `set-root HASH`,
`help` and `halt`; a hash is exactly 64 hexadecimal digits (either case on input, lowercase on
output). `print` writes `put "…"` with `"` and `\` escaped, and hashes in lowercase.

## What is proved

The definitions are in `specs/` (`Text.antt`, `Editor.antt`, `Exec.antt`); the lemmas are in
`lemmas/` and other crates may import them.

- **Parser** (`parse`): `result ≡ specs.parse line.now`. The spec is a lexer written as a fold,
  `words line = lex_end (foldl lex_step lex_start line)`, followed by `command_of` on the list of
  words (`specs/Text.antt`).
- **Round trip** (`print`): clauses `value { result ≡ specs.print cmd.now }` and
  `round_trip { specs.parse result ≡ Ok cmd.now }`, for every `Command` value. The theorem on the
  model is `parse-print : (c : Command) → Valid c → parse (print c) ≡ Ok c` in
  `lemmas/RoundTrip.antt`, where `Valid` asks only that each hash is 32 bytes, each below 256; a
  `put` text may hold any bytes at all, quotes, backslashes, spaces, newlines and NULs included.
  Every value of the Rattle type `Command` is valid, and the clause on `print` derives that from the
  type's facts.
- **Hex**: `decode_hash` is `specs.decode`, `encode_hash` is `specs.hex` with clause
  `inverse { specs.decode result ≡ Some hash.now }`. The lemma is
  `decode-hex : (h : List ℕ) → IsHash h → decode (hex h) ≡ Some h` in `lemmas/Hex.antt`.
- **Line editor** (`specs/Editor.antt`): the model is the line so far. `feed` gives
  `self.new ≡ (specs.edit self.old byte).0`, appends `(specs.edit self.old byte).1` to `echo`, and
  returns `(specs.edit self.old byte).2`, the finished line at a newline (0x0a or 0x0d). Backspace
  (0x08, 0x7f) erases the last byte, a printable byte (0x20 to 0x7e) is added if the line has fewer
  than `CAPACITY` bytes, and anything else is ignored. The type's invariant and the clause `fits`
  say the line never has more than `CAPACITY` bytes. `feed_all` is the fold: `(self.new, echo.new,
  lines.new) ≡ foldl specs.feed_step (self.old, echo.old, lines.old) bytes.now`.
- **Echo**: `feed`'s clause `screen` is
  `(t : Screen) → Shows t self.old → Shows (display t (edit self.old byte).1) self.new`. `Screen`
  models the terminal's current row (its cells and the cursor's column); `display` interprets CR,
  LF, BS and written bytes as a terminal does; `Shows t line` says the row holds `line`, then only
  blanks, with the cursor just after it. So if the terminal showed the old line, after the echo it
  shows exactly the new one (and an empty new row after a newline). Lemma `echo-shows` in
  `lemmas/Screen.antt`.
- **Execute** (`specs/Exec.antt`): `store.new ≡ specs.next_state store.old cmd`,
  `out.new ≡ out.old ++ specs.response store.old cmd`, `result ≡ specs.outcome cmd`, in terms of
  the store's model (`specs.put`, `specs.lookup`, `specs.set_root` of `//store`). `put t` adds `t`
  and prints `hex (sha256 t)` and a newline; `get h` prints the object and a newline exactly when
  `lookup` finds one under `h`, else `not found`; `root` prints the root's digits or `no root`;
  `set-root h` sets the root and prints `ok`; `help` prints the commands; `halt` prints `bye` and
  is the only command whose outcome is `Exit`. Only `put` and `set-root` change the model.
- **Demo** (`demo/`): `handle_line` and `handle_byte` carry contracts in terms of the specs above
  (the store's model after a line or byte, the editor's new line, the outcome). `main` is
  `#[unconfined]`: its read/write loop is proved safe but carries no contract.

## What is not proved, or not covered

- The demo's I/O loop, and anything about running out of memory.
- That the specs say what a user expects: they are short, and `src/tests.rt` checks examples
  against the code, and so against the specs it is proved equal to.
- `set-root` does not check that the store has the object, as `Store::set_root` doesn't.
- Output lines end in LF only. On a raw serial console something must turn it into CR LF; the
  editor's own echo already uses CR LF for a newline.
- CR LF input finishes a line and then an empty one, which parses as `Empty`; the demo prints
  nothing for it.
