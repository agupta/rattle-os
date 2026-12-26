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
function Event(type, init) {
  var o = (init === undefined || init === null) ? {} : init;
  this.type = String(type);
  this.bubbles = !!o.bubbles;
  this.cancelable = !!o.cancelable;
  this.composed = !!o.composed;
  this.defaultPrevented = false;
  this.isTrusted = false;
  this.target = null;
  this.currentTarget = null;
  this.timeStamp = performance.now();
}
Event.prototype.preventDefault = function () { if (this.cancelable) { this.defaultPrevented = true; } };
Event.prototype.stopPropagation = function () { this.__stop = true; };
Event.prototype.stopImmediatePropagation = function () { this.__stop = true; this.__imm = true; };
function CustomEvent(type, init) {
  Event.call(this, type, init);
  this.detail = (init !== undefined && init !== null && init.detail !== undefined) ? init.detail : null;
}
CustomEvent.prototype = Object.create(Event.prototype);
CustomEvent.prototype.constructor = CustomEvent;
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
