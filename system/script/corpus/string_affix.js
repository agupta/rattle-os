"use strict";
// startsWith / endsWith with positions, empty needles and conversions.
const s = "hello world";
console.log(s.startsWith("hello"), s.startsWith("world"), s.startsWith("world", 6), s.startsWith("o", 4), s.startsWith(""));
console.log(s.startsWith("h", -5), s.startsWith("d", 100), s.startsWith("", 100), s.startsWith("hello world!"));
console.log(s.endsWith("world"), s.endsWith("hello"), s.endsWith("hello", 5), s.endsWith("o", 5), s.endsWith(""));
console.log(s.endsWith("h", 1), s.endsWith("h", 0), s.endsWith("", 0), s.endsWith("x", -1), s.endsWith("d", 99));
console.log("123".startsWith(1), "a,b".endsWith(["b"]), "null".startsWith(null), "undefined".endsWith(undefined));
const files = ["a.js", "b.ts", "c.js", "README"];
console.log(files.filter((f) => f.endsWith(".js")).join(), files.some((f) => f.startsWith("R")));
console.log("abc".startsWith("abcd"), "".startsWith(""), "".endsWith("a"), "aaa".endsWith("aa", 2));
