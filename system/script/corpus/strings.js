const s = "Hello, World";
console.log(s.length, s.indexOf("o"), s.indexOf("o", 5), s.indexOf("z"), s.includes("World"));
console.log(s.slice(0, 5), s.slice(-5), s.slice(3, -3), s.substring(5, 0), s.substring(7));
console.log(s.toUpperCase(), s.toLowerCase(), s.charAt(4), s.charCodeAt(0), s.charAt(99) === "");
console.log("  pad  ".trim() + "|", "a-b-c".split("-").length, "abc".split("").join("+"));
console.log("x".concat("y", 1, true), s[0], s[100], "abc"[1]);
console.log("a" + 1 + 2, 1 + 2 + "a", "5" - 2, "5" + 2);
console.log('single \'quoted\'', "tab\tsep", "uni\u0041\x42\u{43}", "back\\slash");
const name = "you";
console.log(`hi ${name}, ${1 + 2} ${[1, 2]} ${null} ${undefined}`);
console.log(`multi
line`);
console.log(JSON.stringify("a,b,,c".split(",")), "abc".split("b").join("|"));
console.log("abc" < "abd", "B" < "a", "10" < "9", 10 < 9, "10" < 9);
console.log(String(123), String(true), String(null), String([1, [2, 3]]), String({}));
console.log("abc".split().length, "a b c".split(" ", 2).length);
