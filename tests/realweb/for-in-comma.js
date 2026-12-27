// realweb (wave 69), from jQuery 4.0.0 as www.iana.org serves it (/static/js/jquery.*.js):
//   for(r in i.text=e,m)t&&t[r]&&(i[r]=t[r]);
// ECMAScript: `for ( LeftHandSideExpression in Expression )`, and Expression includes the comma
// operator. Expected (node, Chrome): "for-in comma 1". rattle-os (script's parser): "SyntaxError at
// 41: 7", so all of jQuery 4 fails to parse and every script after it that uses $ throws.
// Run: build/scriptdemo < tests/realweb/for-in-comma.js   (tools/rbuild fetch //script/demo:demo build/scriptdemo)
var o = { a: 1 }, i = {}, r, n = 0;
for (r in i.t = 1, o) n++;
console.log("for-in comma " + n);
