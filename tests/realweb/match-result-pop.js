// realweb (wave 69), from lite.cnn.com's inline consent script, whose cookie reader is
//   function f(e){let t=new RegExp("(^|;) *"+e+" *= *([^;]+)"),o=n.cookie.match(t);return o?o.pop():""}
// (the site sets countryCode/stateCode cookies, so the match succeeds). Expected (node, Chrome):
// "object 3 function", "VA", "push 4", "plain pop 2". rattle-os (script): typeof m.pop is "function"
// but calling it throws "TypeError: not a function" on the array that String.prototype.match
// returned (a plain array's pop works), so the script dies before it sets up its consent link.
// Run: build/scriptdemo < tests/realweb/match-result-pop.js
var m = "countryCode=US; stateCode=VA".match(new RegExp("(^|;) *stateCode *= *([^;]+)"));
console.log(typeof m + " " + m.length + " " + typeof m.pop);
try { console.log(m.pop()); } catch (e) { console.log("pop threw " + e); }
try { console.log("push " + m.push(1)); } catch (e) { console.log("push threw " + e); }
console.log("plain pop " + [1, 2].pop());
