// (Wave 54) dom's web globals in JavaScript, run by the page's engine after NET_PRELUDE
// (gen/webprelude.py writes src/webprelude.rt from this file). README: "Binding to scripts".
var self = window;
var globalThis = window;
var navigator = { userAgent: "rattle-os", language: "en-US", languages: ["en-US"], onLine: true,
  platform: "rattle-os", cookieEnabled: true, hardwareConcurrency: 1 };
var __t0 = Date.now();
var performance = { timeOrigin: __t0, now: function () { return Date.now() - __t0; } };
(function () {
  var log = console.log;
  var ind = "";
  console.log = function (...a) { if (ind === "") { log(...a); } else { log(ind.slice(1), ...a); } };
  console.info = console.log;
  console.debug = console.log;
  console.warn = console.log;
  console.error = console.log;
  console.trace = console.log;
  console.dir = function (x) { console.log(x); };
  console.table = function (d) { console.log(JSON.stringify(d)); };
  console.assert = function (c, ...a) { if (!c) { if (a.length === 0) { console.log("Assertion failed"); } else { console.log("Assertion failed:", ...a); } } };
  console.group = function (...a) { if (a.length > 0) { console.log(...a); } ind = ind + "  "; };
  console.groupCollapsed = console.group;
  console.groupEnd = function () { ind = ind.slice(2); };
  var st = setTimeout;
  var si = setInterval;
  setTimeout = function (f, ms, ...a) { return st(a.length === 0 ? f : function () { f(...a); }, ms); };
  setInterval = function (f, ms, ...a) { return si(a.length === 0 ? f : function () { f(...a); }, ms); };
})();
function requestAnimationFrame(f) { return setTimeout(function () { f(performance.now()); }, 16); }
function cancelAnimationFrame(id) { clearTimeout(id); }
// ---- (Wave 57) Events: the classes, EventTarget's methods (the engine's host prototype, so
// every node, the document and window have them) and dispatch. The order of listeners is the
// host's (`__order`, proved equal to `dispatch_order`); this code runs it.
function __opt(init) { return (init === undefined || init === null) ? {} : init; }
function Event(type, init) {
  var o = __opt(init);
  this.type = String(type);
  this.bubbles = !!o.bubbles;
  this.cancelable = !!o.cancelable;
  this.composed = !!o.composed;
  this.defaultPrevented = false;
  this.isTrusted = false;
  this.target = null;
  this.currentTarget = null;
  this.srcElement = null;
  this.eventPhase = 0;
  this.returnValue = true;
  this.cancelBubble = false;
  this.timeStamp = performance.now();
  this.__stop = false;
  this.__imm = false;
  this.__passive = false;
  this.__last = null;
  this.__in = false;
}
Event.NONE = 0; Event.CAPTURING_PHASE = 1; Event.AT_TARGET = 2; Event.BUBBLING_PHASE = 3;
Event.prototype.preventDefault = function () { if (this.cancelable && !this.__passive) { this.defaultPrevented = true; this.returnValue = false; } };
Event.prototype.stopPropagation = function () { this.__stop = true; this.cancelBubble = true; };
Event.prototype.stopImmediatePropagation = function () { this.__stop = true; this.__imm = true; this.cancelBubble = true; };
Event.prototype.composedPath = function () { return this.__in && this.target !== null ? this.target.__path() : []; };
Event.prototype.initEvent = function (type, bubbles, cancelable) {
  if (this.__in) { return; }
  this.type = String(type); this.bubbles = !!bubbles; this.cancelable = !!cancelable; this.defaultPrevented = false;
};
function __sub(C, P) { C.prototype = Object.create(P.prototype); C.prototype.constructor = C; }
function CustomEvent(type, init) {
  Event.call(this, type, init);
  var o = __opt(init);
  this.detail = o.detail !== undefined ? o.detail : null;
}
__sub(CustomEvent, Event);
CustomEvent.prototype.initCustomEvent = function (type, bubbles, cancelable, detail) {
  this.initEvent(type, bubbles, cancelable); this.detail = detail === undefined ? null : detail;
};
function UIEvent(type, init) {
  Event.call(this, type, init);
  var o = __opt(init);
  this.detail = o.detail !== undefined ? o.detail : 0;
  this.view = o.view !== undefined ? o.view : null;
}
__sub(UIEvent, Event);
function __mods(e, o) {
  e.ctrlKey = !!o.ctrlKey; e.shiftKey = !!o.shiftKey; e.altKey = !!o.altKey; e.metaKey = !!o.metaKey;
}
function MouseEvent(type, init) {
  UIEvent.call(this, type, init);
  var o = __opt(init);
  this.screenX = o.screenX !== undefined ? +o.screenX : 0;
  this.screenY = o.screenY !== undefined ? +o.screenY : 0;
  this.clientX = o.clientX !== undefined ? +o.clientX : 0;
  this.clientY = o.clientY !== undefined ? +o.clientY : 0;
  this.pageX = this.clientX + (o.__sx !== undefined ? o.__sx : 0);
  this.pageY = this.clientY + (o.__sy !== undefined ? o.__sy : 0);
  this.x = this.clientX; this.y = this.clientY;
  this.offsetX = o.__ox !== undefined ? o.__ox : 0;
  this.offsetY = o.__oy !== undefined ? o.__oy : 0;
  this.movementX = 0; this.movementY = 0;
  this.button = o.button !== undefined ? o.button : 0;
  this.buttons = o.buttons !== undefined ? o.buttons : 0;
  this.relatedTarget = o.relatedTarget !== undefined ? o.relatedTarget : null;
  __mods(this, o);
}
__sub(MouseEvent, UIEvent);
MouseEvent.prototype.getModifierState = function (k) {
  return k === "Control" ? this.ctrlKey : k === "Shift" ? this.shiftKey : k === "Alt" ? this.altKey : k === "Meta" ? this.metaKey : false;
};
function WheelEvent(type, init) {
  MouseEvent.call(this, type, init);
  var o = __opt(init);
  this.deltaX = o.deltaX !== undefined ? o.deltaX : 0;
  this.deltaY = o.deltaY !== undefined ? o.deltaY : 0;
  this.deltaZ = 0;
  this.deltaMode = 0;
}
__sub(WheelEvent, MouseEvent);
function __key_code(k) {
  if (k.length === 1) { var c = k.toUpperCase().charCodeAt(0); return c; }
  var t = { Enter: 13, Tab: 9, Backspace: 8, Escape: 27, " ": 32, ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40,
            Delete: 46, Home: 36, End: 35, PageUp: 33, PageDown: 34, Shift: 16, Control: 17, Alt: 18 };
  return t[k] !== undefined ? t[k] : 0;
}
function KeyboardEvent(type, init) {
  UIEvent.call(this, type, init);
  var o = __opt(init);
  this.key = o.key !== undefined ? String(o.key) : "";
  this.code = o.code !== undefined ? String(o.code) : "";
  this.location = o.location !== undefined ? o.location : 0;
  this.repeat = !!o.repeat;
  this.isComposing = false;
  this.keyCode = o.keyCode !== undefined ? o.keyCode : __key_code(this.key);
  this.which = this.keyCode;
  this.charCode = (type === "keypress" && this.key.length === 1) ? this.key.charCodeAt(0) : 0;
  __mods(this, o);
}
__sub(KeyboardEvent, UIEvent);
KeyboardEvent.prototype.getModifierState = MouseEvent.prototype.getModifierState;
KeyboardEvent.DOM_KEY_LOCATION_STANDARD = 0;
function FocusEvent(type, init) {
  UIEvent.call(this, type, init);
  this.relatedTarget = __opt(init).relatedTarget !== undefined ? __opt(init).relatedTarget : null;
}
__sub(FocusEvent, UIEvent);
function InputEvent(type, init) {
  UIEvent.call(this, type, init);
  var o = __opt(init);
  this.data = o.data !== undefined ? o.data : null;
  this.inputType = o.inputType !== undefined ? o.inputType : "";
  this.isComposing = false;
}
__sub(InputEvent, UIEvent);
function SubmitEvent(type, init) {
  Event.call(this, type, init);
  this.submitter = __opt(init).submitter !== undefined ? __opt(init).submitter : null;
}
__sub(SubmitEvent, Event);
function PopStateEvent(type, init) {
  Event.call(this, type, init);
  this.state = __opt(init).state !== undefined ? __opt(init).state : null;
}
__sub(PopStateEvent, Event);
function HashChangeEvent(type, init) {
  Event.call(this, type, init);
  var o = __opt(init);
  this.oldURL = o.oldURL !== undefined ? String(o.oldURL) : "";
  this.newURL = o.newURL !== undefined ? String(o.newURL) : "";
}
__sub(HashChangeEvent, Event);
var __ev_kinds = { event: Event, events: Event, htmlevents: Event, customevent: CustomEvent, uievent: UIEvent, uievents: UIEvent,
                   mouseevent: MouseEvent, mouseevents: MouseEvent, keyboardevent: KeyboardEvent, focusevent: FocusEvent };
// One listener of a dispatch (hit: the object cur, the function f, the phase ph, the listener's
// number id): 0 if the event was stopped (nothing more runs), else 1. A listener removed since
// the order was taken does not run; a `once` one stops listening as it runs.
function __fire_one(ev, t, cur, f, ph, id) {
  if (ev.__imm || (ev.__stop && ev.__last !== cur)) { return 0; }
  var fl = cur.__alive(id);
  if (fl === 0) { return 1; }
  if (fl % 2 === 1) { cur.__end(id); }
  ev.__last = cur;
  ev.currentTarget = cur;
  ev.eventPhase = cur === t ? 2 : ph;
  ev.__passive = Math.floor(fl / 4) % 2 === 1;
  var r;
  if (typeof f === "function") { r = f.call(cur, ev); }
  else if (f !== null && typeof f === "object" && typeof f.handleEvent === "function") { r = f.handleEvent(ev); }
  ev.__passive = false;
  if (Math.floor(fl / 8) % 2 === 1 && r === false) { ev.preventDefault(); }
  return 1;
}
function __begin(ev, t) {
  if (ev.__in) { throw new Error("InvalidStateError"); }
  ev.__in = true; ev.target = t; ev.srcElement = t; ev.__stop = false; ev.__imm = false; ev.__last = null;
  ev.defaultPrevented = false; ev.returnValue = true; ev.cancelBubble = false;
  return t.__order(ev.type, ev.bubbles);
}
function __done(ev) { ev.__in = false; ev.currentTarget = null; ev.eventPhase = 0; ev.__stop = false; ev.__imm = false; return ev.defaultPrevented; }
// `target.dispatchEvent(ev)` from a script: every listener in this one call; an exception in a
// listener is reported (`Uncaught …` on the console line) and the next runs, as in browsers.
function __dispatch(t, ev) {
  if (ev === null || typeof ev !== "object" || typeof ev.type !== "string") { throw new TypeError("parameter 1 is not of type 'Event'."); }
  var o = __begin(ev, t);
  for (var i = 0; i + 3 < o.length; i += 4) {
    var r = 1;
    try { r = __fire_one(ev, t, o[i], o[i + 1], o[i + 2], o[i + 3]); }
    catch (e) { console.error("Uncaught " + (e instanceof Error ? e.name + ": " + e.message : String(e))); }
    if (r === 0) { break; }
  }
  return !__done(ev);
}
// An event the browser makes (`dom::dispatch_ev`): kind 0 Event, 1 MouseEvent, 2 KeyboardEvent,
// 3 FocusEvent, 4 InputEvent, 5 UIEvent, 6 SubmitEvent, 7 PopStateEvent, 8 HashChangeEvent,
// 9 WheelEvent (wave 67: c the wheel's distance in pixels, d 1 when it turned up: deltaY is -c); the rest by position.
function __mk(kind, type, bubbles, cancelable, a, b, c, d, e, f, g) {
  var i = { bubbles: bubbles, cancelable: cancelable };
  var m = typeof e === "number" ? e : 0;
  if (kind === 1 || kind === 9) {
    i.clientX = a; i.clientY = b; i.button = c; i.buttons = d; i.detail = f; i.relatedTarget = g === undefined ? null : g;
    i.ctrlKey = m % 2 === 1; i.shiftKey = Math.floor(m / 2) % 2 === 1; i.altKey = Math.floor(m / 4) % 2 === 1; i.metaKey = Math.floor(m / 8) % 2 === 1;
    i.__sx = window.scrollX || 0; i.__sy = window.scrollY || 0;
    if (kind === 9) { i.deltaY = d === 1 ? -c : c; i.button = 0; i.buttons = 0; i.deltaX = 0; return new WheelEvent(type, i); }
    return new MouseEvent(type, i);
  }
  if (kind === 2) {
    i.key = a; i.code = b; i.repeat = !!c;
    i.ctrlKey = m % 2 === 1; i.shiftKey = Math.floor(m / 2) % 2 === 1; i.altKey = Math.floor(m / 4) % 2 === 1; i.metaKey = Math.floor(m / 8) % 2 === 1;
    return new KeyboardEvent(type, i);
  }
  if (kind === 3) { i.relatedTarget = g === undefined ? null : g; return new FocusEvent(type, i); }
  if (kind === 4) { i.data = a; i.inputType = b; return new InputEvent(type, i); }
  if (kind === 5) { return new UIEvent(type, i); }
  if (kind === 6) { i.submitter = g === undefined ? null : g; return new SubmitEvent(type, i); }
  if (kind === 7) { i.state = a; return new PopStateEvent(type, i); }
  if (kind === 8) { i.oldURL = a; i.newURL = b; return new HashChangeEvent(type, i); }
  return new Event(type, i);
}
// EventTarget, and the methods of nodes whose work is a dispatch (the engine's host prototype:
// a node's, the document's and window's names the host does not have are read here).
// (Wave 71) `document.currentScript`: the page's script running (`dom::run_script` sets
// `__cur_script` to its index among the page's scripts, counted in `__next_script`), else null.
var __next_script = 0, __cur_script = -1;
var __ET = {
  get currentScript() {
    if (this !== document) { return undefined; }
    return __cur_script >= 0 && __cur_script < document.scripts.length ? document.scripts[__cur_script] : null;
  },
  // (Wave 57) Geometry: the layout the browser last gave (`__geo`), in page coordinates.
  getBoundingClientRect: function () { var r = __rect_of(this); return new DOMRect(r[0] - scrollX, r[1] - scrollY, r[2], r[3]); },
  getClientRects: function () { return [this.getBoundingClientRect()]; },
  scrollIntoView: function () { scrollTo(0, __rect_of(this)[1]); },
  get offsetWidth() { return __rect_of(this)[2]; },
  get offsetHeight() { return __rect_of(this)[3]; },
  get offsetLeft() { return __rect_of(this)[0]; },
  get offsetTop() { return __rect_of(this)[1]; },
  get clientWidth() { return __is_root(this) ? innerWidth : __rect_of(this)[2]; },
  get clientHeight() { return __is_root(this) ? innerHeight : __rect_of(this)[3]; },
  get scrollWidth() { return __is_root(this) ? __doc_w : __rect_of(this)[2]; },
  get scrollHeight() { return __is_root(this) ? __doc_h : __rect_of(this)[3]; },
  get scrollTop() { return __is_root(this) ? scrollY : 0; },
  get scrollLeft() { return __is_root(this) ? scrollX : 0; },
  addEventListener: function (type, f, o) {
    if (f === null || f === undefined) { return; }
    var once = false, capture = false, passive = false;
    if (o === true) { capture = true; }
    else if (o !== null && typeof o === "object") {
      once = !!o.once; capture = !!o.capture; passive = !!o.passive;
      if (o.signal !== undefined && o.signal !== null && o.signal.aborted) { return; }
    }
    this.__listen(String(type), f, once, capture, passive);
  },
  removeEventListener: function (type, f, o) {
    var c = o === true || (o !== null && typeof o === "object" && !!o.capture);
    this.__unlisten(String(type), f, c);
  },
  dispatchEvent: function (ev) { return __dispatch(this, ev); },
  // (Wave 57) What a node does by itself: `click()` dispatches a click and, unless canceled,
  // does its activation (`__activate`); `focus()`, `blur()`; a form's `submit()` (no event),
  // `requestSubmit()` and `reset()`.
  click: function () {
    if (this.__clicking) { return; }
    this.__clicking = true;
    var ok = true;
    try { ok = this.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 })); }
    finally { this.__clicking = false; }
    if (ok) { __activate(this); }
  },
  focus: function () { if (this !== window) { __focus_to(this); } },
  blur: function () { if (document.activeElement === this) { __focus_to(null); } },
  submit: function () { __submit_req = this; __submitter = null; },
  requestSubmit: function (by) { __request_submit(this, by === undefined ? null : by); },
  reset: function () {
    if (!this.dispatchEvent(new Event("reset", { bubbles: true, cancelable: true }))) { return; }
    var els = this.querySelectorAll("input, textarea, select");
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el.__dv !== undefined) { el.value = el.__dv; }
      if (el.__dc !== undefined) { el.checked = el.__dc; }
    }
  },
  createEvent: function (name) {
    var C = __ev_kinds[String(name).toLowerCase()];
    if (C === undefined) { throw new Error("NotSupportedError"); }
    var e = new C("");
    return e;
  }
};
// ---- Percent-encoding (strings are UTF-8 bytes: each byte past ASCII is escaped)
var __hex = "0123456789ABCDEF";
function __pct(s, keep) {
  var t = String(s);
  var out = "";
  for (var i = 0; i < t.length; i++) {
    var c = t.charCodeAt(i);
    var ch = t.charAt(i);
    if ((c >= 48 && c <= 57) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || (c < 128 && keep.indexOf(ch) >= 0)) {
      out = out + ch;
    } else {
      out = out + "%" + __hex.charAt(c >> 4) + __hex.charAt(c & 15);
    }
  }
  return out;
}
function __unpct(s, plus) {
  var t = String(s);
  var bytes = [];
  for (var i = 0; i < t.length; i++) {
    var ch = t.charAt(i);
    if (ch === "%" && i + 2 < t.length + 0 && /^[0-9a-fA-F]{2}$/.test(t.substring(i + 1, i + 3))) {
      bytes.push(parseInt(t.substring(i + 1, i + 3), 16));
      i = i + 2;
    } else if (plus && ch === "+") {
      bytes.push(32);
    } else {
      bytes.push(t.charCodeAt(i));
    }
  }
  return __utf8(bytes);
}
// Bytes (UTF-8) to a string, code point by code point.
function __utf8(b) {
  var out = "";
  var i = 0;
  while (i < b.length) {
    var c = b[i];
    var n = c < 128 ? 0 : (c >= 240 ? 3 : (c >= 224 ? 2 : (c >= 192 ? 1 : 0)));
    var cp = n === 0 ? c : (c & (63 >> n));
    for (var k = 1; k <= n && i + k < b.length; k++) { cp = cp * 64 + (b[i + k] & 63); }
    out = out + String.fromCharCode(cp);
    i = i + n + 1;
  }
  return out;
}
function encodeURIComponent(s) { return __pct(s, "-_.!~*'()"); }
function encodeURI(s) { return __pct(s, "-_.!~*'();/?:@&=+$,#"); }
function decodeURIComponent(s) { return __unpct(s, false); }
function decodeURI(s) { return __unpct(s, false); }
function escape(s) { return __pct(s, "@*_+-./"); }
function unescape(s) { return __unpct(s, false); }
// ---- Base64
var __b64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
function btoa(s) {
  var t = String(s);
  var out = "";
  for (var i = 0; i < t.length; i += 3) {
    var a = t.charCodeAt(i), b = i + 1 < t.length ? t.charCodeAt(i + 1) : 0, c = i + 2 < t.length ? t.charCodeAt(i + 2) : 0;
    var n = a * 65536 + b * 256 + c;
    out = out + __b64.charAt((n >> 18) & 63) + __b64.charAt((n >> 12) & 63)
      + (i + 1 < t.length ? __b64.charAt((n >> 6) & 63) : "=") + (i + 2 < t.length ? __b64.charAt(n & 63) : "=");
  }
  return out;
}
function atob(s) {
  var t = String(s).replace(/[ \t\n\f\r]/g, "").replace(/=+$/, "");
  var out = "";
  var bits = 0, acc = 0;
  for (var i = 0; i < t.length; i++) {
    var v = __b64.indexOf(t.charAt(i));
    if (v < 0) { throw new Error("InvalidCharacterError"); }
    acc = acc * 64 + v;
    bits = bits + 6;
    if (bits >= 8) { bits = bits - 8; out = out + String.fromCharCode((acc >> bits) & 255); acc = acc & ((1 << bits) - 1); }
  }
  return out;
}
// ---- TextEncoder/TextDecoder (arrays of bytes: there are no typed arrays)
function TextEncoder() { this.encoding = "utf-8"; }
TextEncoder.prototype.encode = function (s) {
  var t = s === undefined ? "" : String(s);
  var out = [];
  for (var i = 0; i < t.length; i++) { out.push(t.charCodeAt(i)); }
  return out;
};
function TextDecoder() { this.encoding = "utf-8"; }
TextDecoder.prototype.decode = function (b) { return b === undefined ? "" : __utf8(b); };
// ---- crypto (Math.random is the host's)
var crypto = {
  getRandomValues: function (a) { for (var i = 0; i < a.length; i++) { a[i] = Math.floor(Math.random() * 256); } return a; },
  randomUUID: function () {
    var h = "";
    for (var i = 0; i < 32; i++) {
      var d = Math.floor(Math.random() * 16);
      if (i === 12) { d = 4; }
      if (i === 16) { d = 8 + (d & 3); }
      h = h + "0123456789abcdef".charAt(d);
      if (i === 7 || i === 11 || i === 15 || i === 19) { h = h + "-"; }
    }
    return h;
  }
};
// ---- URL and URLSearchParams (http:, https: and other hierarchical schemes; RFC 3986 resolution)
function __form_enc(s) { return __pct(s, "*-._ ").replace(/ /g, "+"); }
class URLSearchParams {
  constructor(init) {
    this.__l = [];
    this.__u = null;
    if (init === undefined || init === null) { return; }
    if (typeof init === "object") {
      if (Array.isArray(init)) { for (var i = 0; i < init.length; i++) { this.__l.push([String(init[i][0]), String(init[i][1])]); } }
      else if (init instanceof URLSearchParams) { for (var j = 0; j < init.__l.length; j++) { this.__l.push([init.__l[j][0], init.__l[j][1]]); } }
      else { var ks = Object.keys(init); for (var k = 0; k < ks.length; k++) { this.__l.push([ks[k], String(init[ks[k]])]); } }
      return;
    }
    this.__parse(String(init));
  }
  __parse(t) {
    this.__l = [];
    if (t.charAt(0) === "?") { t = t.substring(1); }
    if (t === "") { return; }
    var parts = t.split("&");
    for (var i = 0; i < parts.length; i++) {
      if (parts[i] === "") { continue; }
      var e = parts[i].indexOf("=");
      var n = e < 0 ? parts[i] : parts[i].substring(0, e);
      var v = e < 0 ? "" : parts[i].substring(e + 1);
      this.__l.push([__unpct(n, true), __unpct(v, true)]);
    }
  }
  __changed() { if (this.__u !== null) { var q = this.toString(); this.__u.__search = q === "" ? "" : "?" + q; } }
  get size() { return this.__l.length; }
  append(n, v) { this.__l.push([String(n), String(v)]); this.__changed(); }
  delete(n) { var s = String(n); this.__l = this.__l.filter(function (p) { return p[0] !== s; }); this.__changed(); }
  get(n) { var s = String(n); for (var i = 0; i < this.__l.length; i++) { if (this.__l[i][0] === s) { return this.__l[i][1]; } } return null; }
  getAll(n) { var s = String(n); return this.__l.filter(function (p) { return p[0] === s; }).map(function (p) { return p[1]; }); }
  has(n) { return this.get(n) !== null; }
  set(n, v) {
    var s = String(n);
    var out = [];
    var done = false;
    for (var i = 0; i < this.__l.length; i++) {
      if (this.__l[i][0] === s) { if (!done) { out.push([s, String(v)]); done = true; } }
      else { out.push(this.__l[i]); }
    }
    if (!done) { out.push([s, String(v)]); }
    this.__l = out;
    this.__changed();
  }
  sort() { this.__l.sort(function (a, b) { return a[0] < b[0] ? -1 : (a[0] > b[0] ? 1 : 0); }); this.__changed(); }
  forEach(f) { for (var i = 0; i < this.__l.length; i++) { f(this.__l[i][1], this.__l[i][0], this); } }
  keys() { return this.__l.map(function (p) { return p[0]; }); }
  values() { return this.__l.map(function (p) { return p[1]; }); }
  entries() { return this.__l.map(function (p) { return [p[0], p[1]]; }); }
  toString() { return this.__l.map(function (p) { return __form_enc(p[0]) + "=" + __form_enc(p[1]); }).join("&"); }
}
function __dots(path) {
  var segs = path.split("/");
  var out = [];
  for (var i = 0; i < segs.length; i++) {
    var s = segs[i];
    if (s === "..") { if (out.length > 1) { out.pop(); } if (i === segs.length - 1) { out.push(""); } }
    else if (s === ".") { if (i === segs.length - 1) { out.push(""); } }
    else { out.push(s); }
  }
  var r = out.join("/");
  return r.charAt(0) === "/" ? r : "/" + r;
}
function __url_parse(s) {
  var m = /^([a-zA-Z][a-zA-Z0-9+.-]*):(.*)$/.exec(s);
  if (m === null) { return null; }
  var u = { protocol: m[1].toLowerCase() + ":", host: "", port: "", path: "", search: "", hash: "" };
  var rest = m[2];
  var h = rest.indexOf("#");
  if (h >= 0) { u.hash = rest.substring(h); rest = rest.substring(0, h); }
  var q = rest.indexOf("?");
  if (q >= 0) { u.search = rest.substring(q); rest = rest.substring(0, q); }
  if (rest.substring(0, 2) === "//") {
    rest = rest.substring(2);
    var sl = rest.indexOf("/");
    var auth = sl < 0 ? rest : rest.substring(0, sl);
    rest = sl < 0 ? "" : rest.substring(sl);
    var at = auth.lastIndexOf("@");
    if (at >= 0) { auth = auth.substring(at + 1); }
    var c = auth.lastIndexOf(":");
    if (c >= 0) { u.port = auth.substring(c + 1); auth = auth.substring(0, c); }
    u.host = auth.toLowerCase();
    if ((u.protocol === "http:" && u.port === "80") || (u.protocol === "https:" && u.port === "443")) { u.port = ""; }
    if (u.host === "" && (u.protocol === "http:" || u.protocol === "https:")) { return null; }
    u.path = __dots(rest === "" ? "/" : rest);
    u.special = true;
  } else {
    u.path = rest;
    u.special = false;
  }
  return u;
}
class URL {
  constructor(r, base) {
    var s = String(r).trim();
    var u = __url_parse(s);
    if (u === null && base !== undefined) {
      var b = __url_parse(String(base));
      if (b === null) { throw new TypeError("Invalid URL"); }
      u = { protocol: b.protocol, host: b.host, port: b.port, path: b.path, search: b.search, hash: "", special: b.special };
      var h = s.indexOf("#");
      var hash = h >= 0 ? s.substring(h) : "";
      var t = h >= 0 ? s.substring(0, h) : s;
      var q = t.indexOf("?");
      var search = q >= 0 ? t.substring(q) : "";
      var p = q >= 0 ? t.substring(0, q) : t;
      if (s.substring(0, 2) === "//") {
        var v = __url_parse(b.protocol + s);
        if (v === null) { throw new TypeError("Invalid URL"); }
        u = v;
      } else if (p === "") {
        u.search = q >= 0 ? search : b.search;
        u.hash = hash;
      } else {
        u.path = p.charAt(0) === "/" ? __dots(p) : __dots(b.path.substring(0, b.path.lastIndexOf("/") + 1) + p);
        u.search = search;
        u.hash = hash;
      }
    }
    if (u === null) { throw new TypeError("Invalid URL"); }
    this.protocol = u.protocol;
    this.hostname = u.host;
    this.port = u.port;
    this.pathname = u.path;
    this.__search = u.search === "?" ? "" : u.search;
    this.hash = u.hash === "#" ? "" : u.hash;
    this.__special = u.special;
    this.username = "";
    this.password = "";
    this.__params = null;
  }
  get search() { return this.__search; }
  set search(v) { var t = String(v); this.__search = (t === "" || t === "?") ? "" : (t.charAt(0) === "?" ? t : "?" + t); if (this.__params !== null) { this.__params.__parse(this.__search); } }
  get searchParams() { if (this.__params === null) { this.__params = new URLSearchParams(this.__search); this.__params.__u = this; } return this.__params; }
  get host() { return this.port === "" ? this.hostname : this.hostname + ":" + this.port; }
  get origin() { return this.__special ? this.protocol + "//" + this.host : "null"; }
  get href() { return this.protocol + (this.__special ? "//" + this.host : "") + this.pathname + this.__search + this.hash; }
  toString() { return this.href; }
  toJSON() { return this.href; }
}

// ---- (Wave 57) Focus, activation, forms, the view.
// The element focused (`document.activeElement`, an expando of the document): the body at first.
var __submit_req = null;
var __submitter = null;
function __focus_to(el) {
  var old = document.activeElement;
  if (old === undefined || old === document.body) { old = null; }
  if (old === el) { return; }
  if (old !== null) {
    old.dispatchEvent(new FocusEvent("blur", { relatedTarget: el }));
    old.dispatchEvent(new FocusEvent("focusout", { bubbles: true, relatedTarget: el }));
  }
  document.activeElement = el === null ? document.body : el;
  if (el !== null) {
    el.dispatchEvent(new FocusEvent("focus", { relatedTarget: old }));
    el.dispatchEvent(new FocusEvent("focusin", { bubbles: true, relatedTarget: old }));
  }
}
// The default action of mousedown at n: the focusable element at or above it gets the focus
// (none: the body).
function __focus_from(n) {
  var el = (n !== null && n.nodeType === 1) ? n.closest("input, select, textarea, button, a[href], [tabindex]") : null;
  __focus_to(el === undefined ? null : el);
}
// Where key events go: the element focused, else the body (else the document).
function __key_target() {
  var a = document.activeElement;
  if (a !== undefined && a !== null) { return a; }
  return document.body !== null ? document.body : document;
}
function __fire_ic(el) {
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
}
function __request_submit(f, by) {
  if (f.dispatchEvent(new SubmitEvent("submit", { bubbles: true, cancelable: true, submitter: by }))) {
    __submit_req = f; __submitter = by;
  }
}
// A click's activation (the default action of `click()`): a link is followed, a checkbox
// toggled and a radio button checked (then input and change), a submit button submits its form
// (a submit event first), a reset button resets it.
function __activate(el) {
  if (el === window || el.nodeType !== 1) { return; }
  var t = el.tagName;
  var ty = (el.getAttribute("type") || "").toLowerCase();
  if (t === "A" && el.getAttribute("href") !== null) { location.href = el.getAttribute("href"); return; }
  if (t === "INPUT") {
    if (ty === "checkbox") { el.checked = !el.checked; __fire_ic(el); return; }
    if (ty === "radio") { if (!el.checked) { el.checked = true; __fire_ic(el); } return; }
    if (ty === "submit" || ty === "image") { var f = el.closest("form"); if (f !== null) { __request_submit(f, el); } return; }
    if (ty === "reset") { var g = el.closest("form"); if (g !== null) { g.reset(); } return; }
    return;
  }
  if (t === "BUTTON") {
    var h = el.closest("form");
    if (h === null) { return; }
    if (ty === "" || ty === "submit") { __request_submit(h, el); } else if (ty === "reset") { h.reset(); }
  }
}
// The view: scroll position and size (the browser sets them, `dom::set_view`); a scroll fires
// scroll at the document (bubbling to window), a new size resize at window.
var scrollX = 0, scrollY = 0, pageXOffset = 0, pageYOffset = 0, innerWidth = 0, innerHeight = 0;
var __vw_set = false;
function __view(x, y, w, h) {
  var sc = x !== scrollX || y !== scrollY, rs = w !== innerWidth || h !== innerHeight;
  scrollX = x; scrollY = y; pageXOffset = x; pageYOffset = y; innerWidth = w; innerHeight = h;
  window.scrollX = x; window.scrollY = y; window.pageXOffset = x; window.pageYOffset = y;
  window.innerWidth = w; window.innerHeight = h; window.outerWidth = w; window.outerHeight = h;
  var first = !__vw_set;
  __vw_set = true;
  if (first) { return; }
  if (sc) { document.dispatchEvent(new Event("scroll", { bubbles: true })); }
  if (rs) { window.dispatchEvent(new UIEvent("resize")); }
}
// Run by `engine_for` once the host prototype is set (expandos made before it would not see
// `__ET`): the focus at the body, each control's value and checkedness at load (for `reset`).
function __init_page() {
  __init_history();
  document.activeElement = document.body;
  var els = document.querySelectorAll("input, textarea, select");
  for (var i = 0; i < els.length; i++) { els[i].__dv = els[i].value; els[i].__dc = els[i].checked; }
}

// ---- (Wave 57) Geometry, the view and media queries.
class DOMRect {
  constructor(x, y, w, h) {
    this.x = x || 0; this.y = y || 0; this.width = w || 0; this.height = h || 0;
    this.left = this.x; this.top = this.y; this.right = this.x + this.width; this.bottom = this.y + this.height;
  }
  toJSON() { return { x: this.x, y: this.y, width: this.width, height: this.height, top: this.top, left: this.left, right: this.right, bottom: this.bottom }; }
}
var __rects = {}, __doc_w = 0, __doc_h = 0;
// The browser's layout (`dom::call_entry`): the page's width and height, then per node laid out
// "node x y w h", separated by ";" (its border box, or the box around what it holds).
function __geo(dw, dh, s) {
  __doc_w = dw; __doc_h = dh; __rects = {};
  var parts = s.split(";");
  for (var i = 0; i < parts.length; i++) {
    var q = parts[i].split(" ");
    if (q.length === 5) { __rects[q[0]] = [Number(q[1]), Number(q[2]), Number(q[3]), Number(q[4])]; }
  }
}
function __is_root(el) { return el === document || el === document.documentElement || el === document.body; }
function __rect_of(el) {
  if (el === document) { return [0, 0, __doc_w, __doc_h]; }
  var r = __rects[String(el.__id())];
  return r === undefined ? [0, 0, 0, 0] : r;
}
// A scroll asked for (`scrollTo`, `scrollBy`, `scrollIntoView`), which the browser takes
// (`__scroll_take`) and then reports through `__view`.
var __scroll_q = null;
function scrollTo(x, y) {
  if (x !== null && typeof x === "object") { y = x.top !== undefined ? x.top : scrollY; }
  var v = Math.floor(Number(y));
  __scroll_q = v > 0 ? v : 0;
}
function scrollBy(x, y) {
  if (x !== null && typeof x === "object") { y = x.top !== undefined ? x.top : 0; }
  scrollTo(0, scrollY + (Number(y) || 0));
}
function scroll(x, y) { scrollTo(x, y); }
function __scroll_take() { if (__scroll_q === null) { return null; } var v = String(__scroll_q); __scroll_q = null; return v; }
function matchMedia(q) {
  q = String(q);
  return { media: q, matches: document.__media(q), onchange: null,
           addListener: function () {}, removeListener: function () {},
           addEventListener: function () {}, removeEventListener: function () {} };
}
// ---- (Wave 57) The session history: the states are kept here by entry number (0: the entry
// the page was loaded as, state null); what is asked goes on `__hq` for the browser
// (`__hist_take`: "p N URL" push, "r N URL" replace, "g N" a step of N); the browser reports a
// move with `__hmove`.
var __hst = [null], __hq = [], __hdepth = 0;
// At load (`nav`): `history.length`, the browser's history up to this page.
function __hinit(len) { __hdepth = len > 0 ? len - 1 : 0; history.length = len; }
// (Set up in `__init_page`: an expando made before the host prototype is set has none.)
function __init_history() {
history.state = null; history.scrollRestoration = "auto";
var d0 = Number(location.__depth);
__hinit(d0 >= 0 ? d0 + 1 : 1);
history.pushState = function (s, t, u) {
  var id = __hst.length; __hst.push(s === undefined ? null : s); history.state = __hst[id];
  __hdepth = __hdepth + 1; history.length = __hdepth + 1;
  __hq.push("p " + id + " " + (u === undefined || u === null ? "" : String(u)));
};
history.replaceState = function (s, t, u) {
  var id = __hst.length; __hst.push(s === undefined ? null : s); history.state = __hst[id];
  __hq.push("r " + id + " " + (u === undefined || u === null ? "" : String(u)));
};
history.forward = function () { __hq.push("g 1"); };
history.go = function (n) {
  n = Math.trunc(Number(n) || 0);
  if (n === 0) { location.reload(); return; }
  if (n === -1) { history.back(); return; }
  __hq.push("g " + n);
};
window.scrollTo = scrollTo; window.scrollBy = scrollBy; window.scroll = scroll; window.matchMedia = matchMedia;
}
function __hist_take() { return __hq.length > 0 ? __hq.shift() : null; }
// The browser moved within the document to entry `id` (`len` entries in all). `kind`: 1
// popstate (back or forward), 2 hashchange (the fragment changed), 4 scroll to the fragment.
function __hmove(id, len, kind, depth, oldU, newU) {
  history.length = len; __hdepth = depth;
  if (kind & 1) {
    history.state = id < __hst.length ? __hst[id] : null;
    window.dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
  }
  if (kind & 4) {
    var h = newU.indexOf("#"), f = h < 0 ? "" : newU.slice(h + 1);
    var el = f === "" ? null : document.getElementById(f);
    if (el !== null) { el.scrollIntoView(); } else if (f === "" || f === "top") { scrollTo(0, 0); }
  }
  if (kind & 2) { window.dispatchEvent(new HashChangeEvent("hashchange", { oldURL: oldU, newURL: newU })); }
}
