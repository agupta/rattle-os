function f(x) { if (x < 0) throw new RangeError("negative"); return x; }
try { f(-1); } catch (e) { console.log(e.name + ": " + e.message); }
try { throw { code: 42 }; } catch (e) { console.log(e.code); }
try { throw "str"; } catch (e) { console.log(e); }
function g() { try { return "try"; } finally { console.log("finally"); } }
console.log(g());
function h() { try { throw 1; } catch (e) { return "caught " + e; } finally { console.log("fin2"); } }
console.log(h());
function k() { try { return 1; } finally { return 2; } }
console.log(k());
let log = [];
for (let i = 0; i < 3; i++) { try { if (i == 1) continue; log.push(i); } finally { log.push("f" + i); } }
console.log(log.join());
try { try { throw new Error("inner"); } finally { console.log("cleanup"); } } catch (e) { console.log(e.message); }
try { undefinedFunction(); } catch (e) { console.log(e.name); }
try { (1)(); } catch (e) { console.log(e.name); }
const err = new Error("msg"); console.log(err.message, err.name, typeof err);
try { throw new TypeError(); } catch (e) { console.log(e.name, e.message === ""); }
try { } catch (e) { } finally { console.log("empty try"); }
try { throw 5 } catch { console.log("no binding") }
