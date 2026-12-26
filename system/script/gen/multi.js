// The node reference for a page of several scripts (wave 43): the scripts of the file named on the
// command line (or standard input), separated by lines `//@script`, run one after another in one
// realm, as a browser runs a page's <script> elements, each in a task of its own. Printed (as
// `script::run_scripts` prints them): console.log lines; `Uncaught TEXT` for a script that throws;
// `Uncaught (in promise) TEXT` for a rejection no handler took when the microtask queue emptied.
// TEXT is `name: message` for an error object (`name` alone if the message is empty), else String(v).
// Run by gen/corpus.py --node; never contacts anything.
'use strict';
const vm = require('vm');
const fs = require('fs');
const src = fs.readFileSync(process.argv[2] || 0, 'utf8');
const parts = src.split(/^\/\/@script\n/m);
function text(e) {
  if (e !== null && typeof e === 'object' && 'name' in e && 'message' in e) {
    const m = String(e.message);
    return String(e.name) + (m.length > 0 ? ': ' + m : '');
  }
  try { return String(e); } catch (x) { return '[object]'; }
}
const out = (s) => process.stdout.write(s + '\n');
const show = (x) => (typeof x === 'object' && x !== null) || typeof x === 'symbol' ? (typeof x === 'symbol' ? x.toString() : '[object]') : String(x);
// The context drains its own microtask queue after each script (as a browser's microtask
// checkpoint after a script); `queueMicrotask` is the context's.
const ctx = vm.createContext({ console: { log: (...a) => out(a.map(show).join(' ')) } }, { microtaskMode: 'afterEvaluate' });
// A microtask that throws is reported at once, as a browser reports an exception in a callback
// (`Uncaught TEXT`), and the next job runs.
ctx.__uncaught = (e) => out('Uncaught ' + text(e));
vm.runInContext('globalThis.queueMicrotask = (r => f => { Promise.resolve().then(() => { try { f(); } catch (e) { r(e); } }); })(__uncaught); delete globalThis.__uncaught;', ctx);
process.on('unhandledRejection', (r) => out('Uncaught (in promise) ' + text(r)));
(async () => {
  for (const p of parts) {
    try { vm.runInContext(p, ctx); } catch (e) {
      out('Uncaught ' + text(e));
      // A browser performs the microtask checkpoint after a script that threw, too.
      vm.runInContext('', ctx);
    }
    await new Promise(r => setImmediate(r));
  }
})();
