// A tiny reference DOM for the corpus test (README: "Tests"): run with local node, offline.
//
//   node refdom.js TREE PAGE
//
// TREE is the page's tree before any script, as the demo writes it with every tag (`#tree`
// mode); PAGE is the page. It parses TREE (canonical HTML: every tag written), runs the page's
// inline scripts in order in one node `vm` context, then DOMContentLoaded and load listeners,
// the timers, and a click at the element of each `<!--click:ID-->` comment, each followed by the
// timers; it prints the tree with every tag, `--- log` and the log. The DOM here is written
// from the DOM standard's behaviour for the members dom binds, with dom's documented
// deviations (README: "Binding to scripts") copied where a page could see them.
// (Wave 41) Promise jobs run as a browser runs them: the context has its own microtask queue
// (`microtaskMode: 'afterEvaluate'`), drained after each script and, by `checkpoint`, after each
// listener and each timer, as dom's engine drains its queue after each entry.
'use strict';
const fs = require('fs');
const vm = require('vm');
const { execFileSync } = require('child_process');
// (Wave 35) A fragment set by innerHTML or insertAdjacentHTML is parsed by dom's own tree builder
// (the demo's `#tree` mode; wave 62: `#frag TAG`, the fragment algorithm with the context
// element), as the page itself is: this reference checks the binding, not the builder (README: "Tests").
const DEMO = process.env.DOMDEMO || 'build/domdemo';

const VOID = new Set(['br', 'img', 'input', 'hr', 'meta', 'link', 'wbr', 'area', 'base', 'col', 'embed',
  'param', 'source', 'track']);
const RAW = new Set(['script', 'style']);

class N {
  constructor(kind, tag, data) {
    this.kind = kind; // 'doc' | 'el' | 'text' | 'comment'
    this.tag = tag || '';
    this.attrs = [];
    this.data = data || '';
    this.parent = null;
    this.kids = [];
  }
}

function unescape(s) {
  return s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&amp;/g, '&');
}

function parseTree(src) {
  const doc = new N('doc');
  let cur = doc;
  let i = 0;
  while (i < src.length) {
    if (src.startsWith('<!--', i)) {
      const e = src.indexOf('-->', i + 4);
      const c = new N('comment', '', src.slice(i + 4, e));
      c.parent = cur; cur.kids.push(c);
      i = e + 3;
    } else if (src.startsWith('</', i)) {
      const e = src.indexOf('>', i);
      cur = cur.parent;
      i = e + 1;
    } else if (src[i] === '<') {
      const m = /^<([^\s>]+)((?:\s[^\s=]+="[^"]*")*)>/.exec(src.slice(i));
      const el = new N('el', m[1]);
      const re = /\s([^\s=]+)="([^"]*)"/g;
      let a;
      while ((a = re.exec(m[2]))) el.attrs.push([a[1], unescape(a[2])]);
      el.parent = cur; cur.kids.push(el);
      i += m[0].length;
      if (RAW.has(el.tag)) {
        const e = src.indexOf('</' + el.tag + '>', i);
        if (e > i) { const t = new N('text', '', src.slice(i, e)); t.parent = el; el.kids.push(t); }
        i = e + el.tag.length + 3;
      } else if (!VOID.has(el.tag)) {
        cur = el;
      }
    } else {
      let e = src.indexOf('<', i);
      if (e < 0) e = src.length;
      const t = new N('text', '', unescape(src.slice(i, e)));
      t.parent = cur; cur.kids.push(t);
      i = e;
    }
  }
  return doc;
}

function serialize(n, out, raw) {
  for (const k of n.kids) {
    if (k.kind === 'text') {
      out.push(raw ? k.data : k.data.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'));
    } else if (k.kind === 'comment') {
      out.push('<!--' + k.data + '-->');
    } else {
      out.push('<' + k.tag + k.attrs.map(([a, v]) => ' ' + a + '="' + v.replace(/&/g, '&amp;').replace(/"/g, '&quot;') + '"').join('') + '>');
      if (VOID.has(k.tag) && k.kids.length === 0) continue;
      serialize(k, out, RAW.has(k.tag));
      out.push('</' + k.tag + '>');
    }
  }
  return out;
}

// ---- Tree helpers

function below(n) {
  const out = [];
  const walk = (m) => { for (const k of m.kids) { out.push(k); walk(k); } };
  walk(n);
  return out;
}
function textContent(n) {
  if (n.kind === 'text' || n.kind === 'comment') return n.data;
  return below(n).filter((k) => k.kind === 'text').map((k) => k.data).join('');
}
function getAttr(n, a) {
  if (n.kind !== 'el') return null;
  for (const [k, v] of n.attrs) if (k === a) return v;
  return null;
}
function setAttr(n, a, v) {
  if (n.kind !== 'el') return;
  for (const p of n.attrs) if (p[0] === a) { p[1] = v; return; }
  n.attrs.push([a, v]);
}
function removeAttr(n, a) {
  if (n.kind !== 'el') return;
  n.attrs = n.attrs.filter(([k]) => k !== a);
}
function classes(n) {
  const c = getAttr(n, 'class');
  return c === null ? [] : c.split(/[ \t\n\f\r]+/).filter((w) => w.length > 0);
}
function detach(c) {
  if (c.parent) { c.parent.kids.splice(c.parent.kids.indexOf(c), 1); c.parent = null; }
}
function isAncestorOrSelf(a, n) {
  for (let m = n; m; m = m.parent) if (m === a) return true;
  return false;
}
function insert(p, c, r) {
  // (Wave 35) A fragment's children go in its place, in order, until one cannot.
  if (c.kind === 'frag') {
    for (const k of c.kids.slice()) if (!insert(p, k, r)) return false;
    return true;
  }
  // dom's rules (specs.ins_ok): p is an element or the document; c is not the document and not p
  // or above it; r, when given, is one of p's children and not c.
  if (p.kind !== 'el' && p.kind !== 'doc' && p.kind !== 'frag') return false;
  if (c.kind === 'doc' || isAncestorOrSelf(c, p)) return false;
  if (r !== null && (r.parent !== p || r === c)) return false;
  detach(c);
  const i = r === null ? p.kids.length : p.kids.indexOf(r);
  p.kids.splice(i, 0, c);
  c.parent = p;
  return true;
}

// (Wave 35) Fragments of HTML, innerHTML and outerHTML.
function ctxTag(n) {
  return n.kind === 'el' && n.tag !== 'html' ? n.tag : 'body';
}
function parseFragment(s, ctx) {
  const out = execFileSync(DEMO, { input: Buffer.from('#frag ' + ctx + '\n' + s, 'latin1') });
  const f = parseTree(out.toString('latin1'));
  f.kind = 'frag';
  return f;
}
function container(n) { return n.kind === 'el' || n.kind === 'doc' || n.kind === 'frag'; }
function innerHTML(n) { return serialize(n, [], RAW.has(n.tag)).join(''); }
function outerHTML(n) { return serialize({ kids: [n] }, [], false).join(''); }
function setInner(n, s) {
  if (!container(n)) return;
  for (const k of n.kids.slice()) detach(k);
  insert(n, parseFragment(s, ctxTag(n)), null);
}
function adjacent(n, pos, s) {
  const p = pos.toLowerCase();
  let parent, ref;
  if (p === 'beforebegin' || p === 'afterend') {
    if (!n.parent) throw new Error('NoModificationAllowedError');
    parent = n.parent;
    ref = p === 'beforebegin' ? n : (parent.kids[parent.kids.indexOf(n) + 1] || null);
  } else if (p === 'afterbegin') { parent = n; ref = n.kids[0] || null; }
  else if (p === 'beforeend') { parent = n; ref = null; }
  else throw new Error('SyntaxError');
  insert(parent, parseFragment(s, ctxTag(parent)), ref);
}

// ---- Selectors: type, *, #id, .class, [a], [a=v], compound, descendant, child, comma; (wave 47)
// the sibling combinators + and ~, and :first-child, :last-child, :only-child, :nth-child(N),
// :nth-last-child(N) (N a number), which look at the element children of the parent.

function parseSelectors(s) {
  return s.split(',').map((one) => {
    const parts = one.trim().replace(/\s*([>+~])\s*/g, ' $1 ').split(/\s+/);
    const steps = [];
    let comb = ' ';
    for (const p of parts) {
      if (p === '>' || p === '+' || p === '~') { comb = p; continue; }
      const simple = [];
      const re = /:(first-child|last-child|only-child)|:(nth-child|nth-last-child)\((\d+)\)|([a-zA-Z][a-zA-Z0-9-]*|\*)|#([\w-]+)|\.([\w-]+)|\[([\w-]+)(?:="?([^"\]]*)"?)?\]/g;
      let m;
      while ((m = re.exec(p))) simple.push(m);
      steps.push({ comb, simple });
      comb = ' ';
    }
    return steps;
  });
}
function elSibs(n) { return n.parent ? n.parent.kids.filter((k) => k.kind === 'el') : [n]; }
function prevEls(n) { const s = elSibs(n); return s.slice(0, s.indexOf(n)).reverse(); }
function matchesSimple(n, simple) {
  if (n.kind !== 'el') return false;
  for (const m of simple) {
    if (m[1] || m[2]) {
      const s = elSibs(n), i = s.indexOf(n);
      if (m[1] === 'first-child' && i !== 0) return false;
      if (m[1] === 'last-child' && i !== s.length - 1) return false;
      if (m[1] === 'only-child' && s.length !== 1) return false;
      if (m[2] === 'nth-child' && i + 1 !== Number(m[3])) return false;
      if (m[2] === 'nth-last-child' && s.length - i !== Number(m[3])) return false;
      continue;
    }
    if (m[4] && m[4] !== '*' && m[4].toLowerCase() !== n.tag) return false;
    if (m[5] && getAttr(n, 'id') !== m[5]) return false;
    if (m[6] && !classes(n).includes(m[6])) return false;
    if (m[7] && (getAttr(n, m[7]) === null || (m[8] !== undefined && getAttr(n, m[7]) !== m[8]))) return false;
  }
  return true;
}
function matchesSteps(n, steps, i) {
  if (!matchesSimple(n, steps[i].simple)) return false;
  if (i === 0) return true;
  const c = steps[i].comb;
  if (c === '>') return n.parent !== null && matchesSteps(n.parent, steps, i - 1);
  if (c === '+') { const b = prevEls(n); return b.length > 0 && matchesSteps(b[0], steps, i - 1); }
  if (c === '~') return prevEls(n).some((b) => matchesSteps(b, steps, i - 1));
  for (let a = n.parent; a; a = a.parent) if (matchesSteps(a, steps, i - 1)) return true;
  return false;
}
function qsa(n, s) {
  const sels = parseSelectors(s);
  return below(n).filter((k) => sels.some((st) => matchesSteps(k, st, st.length - 1)));
}

// ---- The page

const [treeFile, pageFile] = process.argv.slice(2);
const doc = parseTree(fs.readFileSync(treeFile, 'latin1'));
const page = fs.readFileSync(pageFile, 'latin1');
let log = '';
let readyState = 'loading';
const listeners = [];
const timers = [];
const ev = { target: null, type: '', prevented: false, stopped: false, current: null, immediate: false, phase: 0 };

const wrappers = new Map();
function W(n) {
  if (n === null) return null;
  if (!wrappers.has(n)) wrappers.set(n, makeNode(n));
  return wrappers.get(n);
}
function U(v) {
  for (const [n, w] of wrappers) if (w === v) return n;
  return null;
}
// A host error reaches the script as an Error object whose message is the host's text (script's
// host_call), so this throws the same.
function hierarchy() { throw new Error('HierarchyRequestError'); }
function body() { return below(doc).find((k) => k.kind === 'el' && k.tag === 'body') || doc; }
function titleEl() { return below(doc).find((k) => k.kind === 'el' && k.tag === 'title') || null; }
function setText(n, t) {
  if (n.kind === 'text' || n.kind === 'comment') { n.data = t; return; }
  for (const k of n.kids.slice()) detach(k);
  if (t.length > 0) insert(n, new N('text', '', t), null);
}
function str(v) { return String(v); }

function makeNode(n) {
  const o = {};
  const prop = (name, get, set) => Object.defineProperty(o, name, { get, set: set || (() => {}), enumerable: true });
  prop('tagName', () => n.tag.toUpperCase());
  prop('nodeName', () => n.tag.toUpperCase());
  prop('id', () => getAttr(n, 'id') || '', (v) => setAttr(n, 'id', str(v)));
  prop('className', () => getAttr(n, 'class') || '', (v) => setAttr(n, 'class', str(v)));
  prop('textContent', () => textContent(n), (v) => setText(n, str(v)));
  prop('parentNode', () => W(n.parent));
  prop('children', () => n.kids.filter((k) => k.kind === 'el').map(W));
  prop('childNodes', () => n.kids.map(W));
  prop('firstChild', () => W(n.kids[0] || null));
  prop('value', () => getAttr(n, 'value') || '', (v) => setAttr(n, 'value', str(v)));
  prop('checked', () => getAttr(n, 'checked') !== null, (v) => (v ? setAttr(n, 'checked', '') : removeAttr(n, 'checked')));
  const cl = {
    add: (c) => { const ws = classes(n); if (!ws.includes(str(c))) ws.push(str(c)); setAttr(n, 'class', ws.join(' ')); },
    remove: (c) => setAttr(n, 'class', classes(n).filter((w) => w !== str(c)).join(' ')),
    contains: (c) => classes(n).includes(str(c)),
    toggle: (c) => { if (cl.contains(c)) { cl.remove(c); return false; } cl.add(c); return true; },
  };
  prop('classList', () => cl);
  prop('body', () => W(body()));
  // (Wave 54) The document's readyState and collections (dom's deviation: links are every a).
  if (n === doc) {
    prop('readyState', () => readyState);
    const byTag = (t) => below(doc).filter((k) => k.kind === 'el' && k.tag === t).map(W);
    prop('forms', () => byTag('form'));
    prop('images', () => byTag('img'));
    prop('scripts', () => byTag('script'));
    prop('links', () => byTag('a'));
  }
  prop('title', () => (titleEl() ? textContent(titleEl()) : ''), (v) => { if (titleEl()) setText(titleEl(), str(v)); });
  o.getElementById = (i) => W(below(doc).find((k) => getAttr(k, 'id') === str(i)) || null);
  o.querySelector = (s) => W(qsa(n, str(s))[0] || null);
  o.querySelectorAll = (s) => qsa(n, str(s)).map(W);
  o.createElement = (t) => W(new N('el', str(t).toLowerCase()));
  o.createTextNode = (t) => W(new N('text', '', str(t)));
  o.getAttribute = (a) => getAttr(n, str(a));
  o.setAttribute = (a, v) => setAttr(n, str(a), str(v));
  o.removeAttribute = (a) => removeAttr(n, str(a));
  o.hasAttribute = (a) => getAttr(n, str(a)) !== null;
  o.appendChild = (c) => { const m = U(c); if (m === null || !insert(n, m, null)) hierarchy(); return c; };
  o.insertBefore = (c, r) => {
    const m = U(c);
    const rr = r === null || r === undefined ? null : U(r);
    if (m === null || (r !== null && r !== undefined && rr === null) || !insert(n, m, rr)) hierarchy();
    return c;
  };
  o.removeChild = (c) => { const m = U(c); if (m === null || m.parent !== n) hierarchy(); detach(m); return c; };
  o.addEventListener = (t, f, opts) => listen(o, t, f, opts);
  o.removeEventListener = (t, f, opts) => unlisten(o, t, f, opts);
  // (Wave 57) Event handler properties: one listener per object and type, kept in its place
  // when replaced, removed by a value that is not a function.
  for (const t of HANDLED) prop('on' + t, () => handlerGet(o, t), (v) => handlerSet(o, t, v));
  // wave 35: HTML
  prop('innerHTML', () => innerHTML(n), (v) => setInner(n, str(v)));
  prop('outerHTML', () => outerHTML(n));
  prop('innerText', () => textContent(n), (v) => setText(n, str(v)));
  o.insertAdjacentHTML = (p, s) => adjacent(n, str(p), str(s));
  // wave 35: selectors
  const hit = (m, sels) => sels.some((st) => matchesSteps(m, st, st.length - 1));
  o.matches = (s) => n.kind === 'el' && hit(n, parseSelectors(str(s)));
  o.closest = (s) => {
    const sels = parseSelectors(str(s));
    for (let m = n; m && m.kind === 'el'; m = m.parent) if (hit(m, sels)) return W(m);
    return null;
  };
  o.getElementsByTagName = (t) => {
    const lt = str(t).toLowerCase();
    return below(n).filter((k) => k.kind === 'el' && (lt === '*' || k.tag === lt)).map(W);
  };
  o.getElementsByClassName = (c) => {
    const ws = str(c).split(/[ \t\n\f\r]+/).filter((w) => w.length > 0);
    return below(n).filter((k) => k.kind === 'el' && ws.length > 0 && ws.every((w) => classes(k).includes(w))).map(W);
  };
  // wave 35: tree and attributes
  const sibs = () => (n.parent ? n.parent.kids : []);
  const after = () => { const s = sibs(); const i = s.indexOf(n); return i < 0 ? [] : s.slice(i + 1); };
  const before = () => { const s = sibs(); const i = s.indexOf(n); return i < 0 ? [] : s.slice(0, i); };
  const els = (l) => l.filter((k) => k.kind === 'el');
  const last = (l) => (l.length ? l[l.length - 1] : null);
  const chars = () => n.kind === 'text' || n.kind === 'comment';
  prop('parentElement', () => W(n.parent && n.parent.kind === 'el' ? n.parent : null));
  prop('lastChild', () => W(last(n.kids)));
  prop('nextSibling', () => W(after()[0] || null));
  prop('previousSibling', () => W(last(before())));
  prop('firstElementChild', () => W(els(n.kids)[0] || null));
  prop('lastElementChild', () => W(last(els(n.kids))));
  prop('nextElementSibling', () => W(els(after())[0] || null));
  prop('previousElementSibling', () => W(last(els(before()))));
  prop('childElementCount', () => els(n.kids).length);
  prop('nodeType', () => ({ el: 1, text: 3, comment: 8, frag: 11 }[n.kind] || (n === doc ? 9 : 11)));
  prop('data', () => (chars() ? n.data : undefined), (v) => { if (chars()) n.data = str(v); });
  prop('nodeValue', () => (chars() ? n.data : null), (v) => { if (chars()) n.data = str(v); });
  prop('documentElement', () => W(els(doc.kids)[0] || null));
  prop('head', () => W(below(doc).find((k) => k.kind === 'el' && k.tag === 'head') || null));
  for (const a of ['href', 'src', 'name', 'alt', 'placeholder', 'rel']) {
    prop(a, () => getAttr(n, a) || '', (v) => setAttr(n, a, str(v)));
  }
  for (const [p, a] of [['disabled', 'disabled'], ['hidden', 'hidden'], ['required', 'required'],
    ['readOnly', 'readonly'], ['multiple', 'multiple'], ['selected', 'selected']]) {
    prop(p, () => getAttr(n, a) !== null, (v) => (v ? setAttr(n, a, '') : removeAttr(n, a)));
  }
  const kebab = (k) => k.replace(/[A-Z]/g, (c) => '-' + c.toLowerCase());
  const dataset = new Proxy({}, {
    get: (t, k) => { const v = getAttr(n, 'data-' + kebab(String(k))); return v === null ? undefined : v; },
    set: (t, k, v) => { setAttr(n, 'data-' + kebab(String(k)), str(v)); return true; },
  });
  prop('dataset', () => dataset);
  const style = new Proxy({}, {
    get: (t, k) => {
      const st = getAttr(n, 'style') || '';
      if (k === 'cssText') return st;
      if (k === 'getPropertyValue') return (x) => stGet(st, str(x));
      if (k === 'setProperty') return (x, v) => setAttr(n, 'style', stPut(getAttr(n, 'style') || '', str(x), str(v)));
      if (k === 'removeProperty') return (x) => setAttr(n, 'style', stPut(getAttr(n, 'style') || '', str(x), ''));
      return stGet(st, kebab(String(k)));
    },
    set: (t, k, v) => {
      if (k === 'cssText') setAttr(n, 'style', str(v));
      else setAttr(n, 'style', stPut(getAttr(n, 'style') || '', kebab(String(k)), str(v)));
      return true;
    },
  });
  prop('style', () => style);
  o.createDocumentFragment = () => W(new N('frag'));
  o.createComment = (t) => W(new N('comment', '', str(t)));
  o.remove = () => detach(n);
  o.contains = (x) => { const m = U(x); return m !== null && isAncestorOrSelf(n, m); };
  o.cloneNode = (deep) => W(cloneOf(n, !!deep));
  o.replaceChild = (c, old) => {
    const m = U(c); const r = U(old);
    if (m === null || r === null) hierarchy();
    if (r.parent !== n) throw new Error('NotFoundError');
    if (m === r) return old;
    if (!insert(n, m, r)) hierarchy();
    detach(r);
    return old;
  };
  const putAll = (p, r, args) => {
    for (const a of args) {
      const m = U(a);
      if (!insert(p, m === null ? new N('text', '', str(a)) : m, r)) hierarchy();
    }
  };
  o.append = (...a) => putAll(n, null, a);
  o.prepend = (...a) => putAll(n, n.kids[0] || null, a);
  o.before = (...a) => { if (n.parent) putAll(n.parent, n, a); };
  o.after = (...a) => { if (n.parent) putAll(n.parent, after()[0] || null, a); };
  return o;
}

// (Wave 35) cloneNode: a copy with no parent; with deep, copies of what is under it.
function cloneOf(n, deep) {
  const c = new N(n === doc ? 'frag' : n.kind, n.tag, n.data);
  c.attrs = n.attrs.map(([k, v]) => [k, v]);
  if (deep) for (const k of n.kids) { const x = cloneOf(k, true); x.parent = c; c.kids.push(x); }
  return c;
}
// (Wave 35) The style attribute's declarations, as dom reads and writes them (specs.st_decls,
// specs.st_put): `a: b; c: d`, names in lower case.
const WS = /^[ \t\n\f\r]+|[ \t\n\f\r]+$/g;
function stDecls(s) {
  const out = [];
  for (const part of s.split(';')) {
    const i = part.indexOf(':');
    const l = i < 0 ? part : part.slice(0, i);
    const r = i < 0 ? '' : part.slice(i + 1);
    const name = l.replace(WS, '').replace(/[A-Z]/g, (c) => c.toLowerCase());
    const value = r.replace(WS, '');
    if (name.length > 0 && value.length > 0) out.push([name, value]);
  }
  return out;
}
function stGet(s, k) { const d = stDecls(s).find(([a]) => a === k); return d ? d[1] : ''; }
function stPut(s, k, v) {
  const ds = stDecls(s);
  const tv = v.replace(WS, '');
  const i = ds.findIndex(([a]) => a === k);
  if (i >= 0) { if (tv.length) ds[i] = [k, tv]; else ds.splice(i, 1); } else if (tv.length) ds.push([k, tv]);
  return ds.map(([a, b]) => a + ': ' + b).join('; ');
}

// (Wave 35) Listeners: one per object, type and function; `capture` (true or an options object,
// read as it is added here and as the event is dispatched by dom: the same unless changed in
// between) and `once`; removing ignores `capture` (dom's deviation).
function listen(o, t, f, opts) {
  if (f === null || f === undefined) return;
  let once = false, capture = false;
  if (opts === true) capture = true;
  else if (typeof opts === 'object' && opts !== null) { once = !!opts.once; capture = !!opts.capture; }
  // (Wave 57) One per object, type, function and capture (the DOM standard's rule).
  if (listeners.some((l) => l.live && !l.handler && l.target === o && l.type === str(t) && l.f === f && l.capture === capture)) return;
  listeners.push({ target: o, type: str(t), f, once, capture, live: true, handler: false });
}
function unlisten(o, t, f, opts) {
  const capture = opts === true || (typeof opts === 'object' && opts !== null && !!opts.capture);
  const l = listeners.find((l) => l.live && !l.handler && l.target === o && l.type === str(t) && l.f === f && l.capture === capture);
  if (l) l.live = false;
}
// (Wave 57) Event handlers (`onclick` properties and attributes).
const HANDLED = ['click', 'dblclick', 'mousedown', 'mouseup', 'keydown', 'keyup', 'input', 'change', 'submit', 'load', 'focus', 'blur'];
function handlerGet(o, t) {
  const l = listeners.find((l) => l.live && l.handler && l.target === o && l.type === t);
  return l ? l.f : null;
}
function handlerSet(o, t, v) {
  const l = listeners.find((l) => l.live && l.handler && l.target === o && l.type === t);
  if (typeof v !== 'function') { if (l) l.live = false; return; }
  if (l) l.f = v; else listeners.push({ target: o, type: t, f: v, once: false, capture: false, live: true, handler: true });
}
const windowObj = {
  addEventListener: (t, f, opts) => listen(windowObj, t, f, opts),
  removeEventListener: (t, f) => unlisten(windowObj, t, f),
};
Object.defineProperty(windowObj, 'document', { get: () => W(doc) });

// (Wave 54) The console as dom's prelude makes it: every method a log line, `group` indenting
// by two spaces, `table` the JSON text (dom's deviation), `assert` as node words it.
let indent = '';
const logLine = (...a) => { log += indent + a.map(str).join(' ') + '\n'; };
const consoleObj = {
  log: logLine, info: logLine, debug: logLine, warn: logLine, error: logLine, trace: logLine,
  dir: (x) => logLine(x),
  table: (d) => logLine(JSON.stringify(d)),
  assert: (c, ...a) => { if (!c) { if (a.length === 0) logLine('Assertion failed'); else logLine('Assertion failed:', ...a); } },
  group: (...a) => { if (a.length > 0) logLine(...a); indent += '  '; },
  groupCollapsed: (...a) => { if (a.length > 0) logLine(...a); indent += '  '; },
  groupEnd: () => { indent = indent.slice(2); },
};
// (Wave 54) localStorage and sessionStorage as dom's: pairs in the order first set, named
// properties, limits (64 pairs, keys 256 and values 4096 bytes: past them setItem throws).
function makeStorage() {
  const pairs = [];
  const find = (k) => pairs.findIndex((p) => p[0] === k);
  const api = {
    getItem: (k) => { const i = find(str(k)); return i < 0 ? null : pairs[i][1]; },
    setItem: (k, v) => {
      const a = str(k), b = str(v), i = find(a);
      if (a.length > 256 || b.length > 4096 || (i < 0 && pairs.length >= 64)) throw new Error('QuotaExceededError');
      if (i < 0) pairs.push([a, b]); else pairs[i][1] = b;
    },
    removeItem: (k) => { const i = find(str(k)); if (i >= 0) pairs.splice(i, 1); },
    clear: () => { pairs.length = 0; },
    key: (n) => (typeof n === 'number' && Number.isInteger(n) && n >= 0 && n < pairs.length ? pairs[n][0] : null),
  };
  return new Proxy(api, {
    get: (t, k) => {
      if (k === 'length') return pairs.length;
      if (typeof k === 'string' && k in api) return api[k];
      const i = typeof k === 'string' ? find(k) : -1;
      return i < 0 ? undefined : pairs[i][1];
    },
    set: (t, k, v) => { if (k !== 'length') { try { api.setItem(k, v); } catch (e) { /* as dom: nothing */ } } return true; },
  });
}
const localStore = makeStorage();
const sessionStore = makeStorage();
Object.defineProperty(windowObj, 'localStorage', { get: () => localStore });
Object.defineProperty(windowObj, 'sessionStorage', { get: () => sessionStore });
// (Wave 54) TextDecoder over arrays of bytes (dom has no typed arrays).
class ArrayTextDecoder { constructor() { this.encoding = 'utf-8'; } decode(b) { return new (require('util').TextDecoder)().decode(Uint8Array.from(b || [])); } }
class ArrayTextEncoder { constructor() { this.encoding = 'utf-8'; } encode(s) { return Array.from(new (require('util').TextEncoder)().encode(s === undefined ? '' : String(s))); } }
const event = {
  get type() { return ev.type; },
  get target() { return ev.target; },
  get currentTarget() { return ev.current; },
  get eventPhase() { return ev.phase; },
  get bubbles() { return true; },
  stopImmediatePropagation() { ev.stopped = true; ev.immediate = true; },
  get defaultPrevented() { return ev.prevented; },
  preventDefault() { ev.prevented = true; },
  stopPropagation() { ev.stopped = true; },
};

const ctx = vm.createContext({
  document: W(doc),
  window: windowObj,
  console: consoleObj,
  alert: (m) => { log += 'alert: ' + str(m) + '\n'; },
  setTimeout: (f, ms, ...a) => addTimer(a.length ? () => f(...a) : f, ms, false),
  setInterval: (f, ms, ...a) => addTimer(a.length ? () => f(...a) : f, ms, true),
  // (Wave 54) The web globals, node's own where node has them (the reference).
  self: windowObj,
  localStorage: localStore,
  sessionStorage: sessionStore,
  navigator: { userAgent: 'rattle-os', language: 'en-US', languages: ['en-US'], onLine: true, platform: 'rattle-os',
    cookieEnabled: true, hardwareConcurrency: 1 },
  performance: { timeOrigin: 0, now: () => 0 },
  requestAnimationFrame: (f) => addTimer(() => f(0), 16, false),
  cancelAnimationFrame: (id) => clearTimer(id),
  Event, CustomEvent, URL, URLSearchParams, atob, btoa,
  TextEncoder: ArrayTextEncoder, TextDecoder: ArrayTextDecoder,
  crypto: { getRandomValues: (a) => { for (let i = 0; i < a.length; i++) a[i] = Math.floor(Math.random() * 256); return a; },
    randomUUID: () => require('crypto').randomUUID() },
  clearTimeout: (id) => clearTimer(id),
  clearInterval: (id) => clearTimer(id),
}, { microtaskMode: 'afterEvaluate' });
// queueMicrotask is node's, not the language's: one job in the context's own queue.
vm.runInContext('globalThis.queueMicrotask = function (f) { Promise.resolve().then(function () { f(); }); };', ctx);
// The microtask checkpoint after a callback: an evaluation in the context drains its queue.
function checkpoint() { vm.runInContext('', ctx); }

function call(f, l) {
  try {
    const r = typeof f === 'function' ? f.call(ev.current, event) : f.handleEvent(event);
    if (l && l.handler && r === false) ev.prevented = true;
  } catch (e) { /* reported by dom as an error line; not compared */ }
  checkpoint();
}
// (Wave 35) Capture phase from window down to the parent, then the target's capture and other
// listeners, then bubbling; the listeners of this type when it starts.
function dispatch(path, type) {
  ev.target = path[0]; ev.type = type; ev.prevented = false; ev.stopped = false; ev.immediate = false;
  const ls = listeners.filter((l) => l.live && l.type === type);
  const runAt = (o, capture, phase) => {
    ev.current = o; ev.phase = phase;
    for (const l of ls) {
      if (l.live && l.target === o && l.capture === capture) {
        if (l.once) l.live = false;
        call(l.f, l);
        if (ev.immediate) return;
      }
    }
  };
  const end = () => { ev.phase = 0; ev.current = null; };
  for (let k = path.length - 1; k > 0; k--) { runAt(path[k], true, 1); if (ev.stopped) return end(); }
  runAt(path[0], true, 2);
  if (ev.stopped || ev.immediate) return end();
  runAt(path[0], false, 2);
  if (ev.stopped) return end();
  for (const o of path.slice(1)) { runAt(o, false, 3); if (ev.stopped) return end(); }
  end();
}
function pathOf(n) {
  const p = [];
  for (let m = n; m; m = m.parent) p.push(W(m));
  p.push(windowObj);
  return p;
}
// (Wave 35) Timers have numbers from 1; a repeating one stays with its period (at least 1)
// added to its delay; at most MAX_TIMERS rounds a time (the demo's `max_timers_run`).
const MAX_TIMERS = 10000;
function addTimer(f, ms, every) {
  const d = typeof ms === 'number' && ms > 0 ? ms : 0;
  timers.push({ f, delay: d, live: true, every, period: d });
  return timers.length;
}
function clearTimer(id) {
  if (typeof id === 'number' && id >= 1 && id <= timers.length && Number.isInteger(id)) timers[id - 1].live = false;
}
function runTimers() {
  for (let r = 0; r < MAX_TIMERS; r++) {
    let best = -1;
    timers.forEach((t, i) => { if (t.live && (best < 0 || t.delay < timers[best].delay)) best = i; });
    if (best < 0) return;
    const t = timers[best];
    if (t.every) t.delay += Math.max(t.period, 1); else t.live = false;
    try { t.f(); } catch (e) { /* as above */ }
    checkpoint();
  }
}

// (Wave 57) The handler attributes, compiled before the scripts run (dom's `compile_all`).
for (const k of below(doc)) {
  if (k.kind !== 'el') continue;
  for (const t of HANDLED) {
    const a = getAttr(k, 'on' + t);
    if (a === null) continue;
    try { handlerSet(W(k), t, vm.runInContext('(function (event) {' + a + '\n})', ctx)); } catch (e) { /* a syntax error: none */ }
  }
}
// The page's scripts, found as dom's `scripts_of` finds them.
const re = /<!--[\s\S]*?(?:-->|$)|<style[\s\S]*?(?:<\/style|$)|<script(?=[\s>\/])([^>]*)>([\s\S]*?)(?:<\/script|$)/gi;
let m;
while ((m = re.exec(page))) {
  if (m[0].startsWith('<!--') || /^<style/i.test(m[0])) continue;
  if (/(^|\s)src(\s|=|$|\/)/i.test(m[1])) continue;
  try { vm.runInContext(m[2], ctx); } catch (e) { /* as above */ }
}
readyState = 'interactive';
dispatch(pathOf(doc), 'DOMContentLoaded');
readyState = 'complete';
dispatch([windowObj], 'load');
runTimers();
for (const c of page.matchAll(/<!--click:([^-]*)/g)) {
  const t = below(doc).find((k) => getAttr(k, 'id') === c[1]);
  if (!t) continue;
  dispatch(pathOf(t), 'click');
  runTimers();
}
process.stdout.write(serialize(doc, [], false).join('') + '\n--- log\n' + log);
