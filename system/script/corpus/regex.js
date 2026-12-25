var re = /a(b+)c/g;
console.log(re.source, re.flags, re.global, re.lastIndex);
console.log(re.test("xxabbbc"), re.lastIndex);
console.log(re.test("xxabbbc"), re.lastIndex);
var m = /(\d+)-(\d+)/.exec("tel 12-345 ok");
console.log(m[0], m[1], m[2], m.index, m.length, m.input);
console.log("a1b22c333".match(/\d+/g).join(","));
console.log("a1b22c333".match(/\d+/)[0]);
console.log("none".match(/\d/));
console.log("2024-01-05".replace(/(\d+)-(\d+)-(\d+)/, "$3/$2/$1"));
console.log("aaa".replace(/a/g, "b"), "aaa".replace("a", "b"), "aaa".replaceAll("a", "c"));
console.log("hello world".replace(/o/g, function (m, i) { return "[" + m + i + "]"; }));
console.log("a, b,c ,d".split(/\s*,\s*/).join("|"));
console.log("abc".split(/(b)/).join("|"));
console.log("x".split(/y/).length, "".split(/x/).length, "".split(/(?:)/).length);
console.log("Hello".search(/l/), "Hello".search(/z/));
var all = "a1b2c3".matchAll(/([a-z])(\d)/g);
var out = [];
for (const x of all) { out.push(x[1] + "=" + x[2] + "@" + x.index); }
console.log(out.join(" "));
var n = /(?<y>\d{4})-(?<m>\d\d)/.exec("on 2023-07");
console.log(n.groups.y, n.groups.m);
console.log(/^\s+$/.test("   "), /[A-Z]/i.flags);
var s = /o/y; s.lastIndex = 4; console.log(s.test("hello"), s.lastIndex);
var x = 10, y = 2, g = 5;
console.log(x / y / g);
console.log("aXbXc".replace(/x/gi, (m) => m.toLowerCase()));
console.log("price: 3.50 USD".replace(/(?<n>\d+\.\d+)/, "[$<n>]"));
console.log("tab\tsep".split(/\t/).length);
try { new RegExp("("); } catch (e) { console.log(e.name); }
console.log(/a/.toString(), /x/gi.toString());
console.log(String(/a\/b/.source));
// A slash after a name, a number or a closing bracket divides; elsewhere it starts a literal.
var arr = [8]; var q = arr[0] / 2 / 2; console.log(q, (6) / 3);
var tests = [/^[\w.+-]+@\w+\.\w{2,}$/, /colou?r/i];
console.log(tests[0].test("a.b@site.org"), tests[0].test("bad@"), tests[1].test("COLOR"));
console.log("one  two   three".split(/ +/).length, "a-b_c".replace(/[-_]/g, " "));
console.log("CamelCaseWords".replace(/([A-Z])/g, " $1").trim());
console.log("x=1&y=2".replace(/(\w+)=(\w+)/g, "$2=$1"), "abc".replace(/b/, "$&$&"), "abc".replace(/b/, "$`$'"));
var r = /\d/g, found = [], mm;
while ((mm = r.exec("a1b2c3")) !== null) { found.push(mm[0] + "@" + mm.index + ":" + r.lastIndex); }
console.log(found.join(" "));
console.log("aaa".lastIndexOf === undefined, "a.b.c".split(".").length);
console.log(/(a)|(b)/.exec("b")[1], /(a)|(b)/.exec("b")[2]);
console.log("  trim me ".replace(/^\s+|\s+$/g, "") + "!");
