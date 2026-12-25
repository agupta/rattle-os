function cons(head, tail) { return { head, tail }; }
function fromArray(a) { let l = null; for (let i = a.length - 1; i >= 0; i--) l = cons(a[i], l); return l; }
function toArray(l) { const out = []; while (l !== null) { out.push(l.head); l = l.tail; } return out; }
function reverse(l) { let r = null; while (l) { r = cons(l.head, r); l = l.tail; } return r; }
function mapList(f, l) { return l === null ? null : cons(f(l.head), mapList(f, l.tail)); }
const l = fromArray([1, 2, 3, 4]);
console.log(toArray(reverse(l)).join(), toArray(mapList(x => x * x, l)).join());
const tree = { v: 5, l: { v: 3, l: null, r: { v: 4, l: null, r: null } }, r: { v: 8, l: null, r: null } };
function inorder(t, out) { if (t) { inorder(t.l, out); out.push(t.v); inorder(t.r, out); } return out; }
console.log(inorder(tree, []).join(" "));
function insert(t, v) { if (!t) return { v, l: null, r: null }; if (v < t.v) t.l = insert(t.l, v); else t.r = insert(t.r, v); return t; }
let bst = null; for (const v of [7, 2, 9, 1, 5, 8]) bst = insert(bst, v);
console.log(inorder(bst, []).join(" "), JSON.stringify(bst.l));
