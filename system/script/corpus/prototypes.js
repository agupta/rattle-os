"use strict";
// Prototype chains: Object.create, getPrototypeOf, setPrototypeOf, hasOwnProperty, `in`.
const animal = { kind: "animal", describe() { return this.name + " is an " + this.kind; } };
const dog = Object.create(animal);
dog.name = "Rex";
console.log(dog.describe(), dog.kind, Object.getPrototypeOf(dog) === animal);
console.log(dog.hasOwnProperty("name"), dog.hasOwnProperty("kind"), "kind" in dog, "nope" in dog);
console.log(Object.keys(dog).join(), JSON.stringify(dog));
const puppy = Object.create(dog);
puppy.name = "Bit";
console.log(puppy.describe(), puppy.kind, Object.getPrototypeOf(Object.getPrototypeOf(puppy)) === animal);
animal.kind = "ANIMAL";
console.log(puppy.describe());
const bare = Object.create(null);
bare.x = 1;
console.log(Object.getPrototypeOf(bare), bare.x, bare.toString, "x" in bare, Object.keys(bare).join());
console.log(Object.getPrototypeOf({}) === Object.prototype, Object.getPrototypeOf(Object.prototype));
console.log(Object.getPrototypeOf([]) === Array.prototype, Object.getPrototypeOf("s") === String.prototype);
console.log(({}).hasOwnProperty("toString"), "toString" in {}, [1, 2].hasOwnProperty(1), [1].hasOwnProperty("length"));
const base = { greet() { return "hi " + this.who; } };
const later = { who: "later" };
Object.setPrototypeOf(later, null);
console.log(Object.getPrototypeOf(later), later.greet);
const o2 = Object.create(Object.prototype);
o2.a = 1;
console.log(Object.getPrototypeOf(o2) === Object.prototype, o2.hasOwnProperty("a"));
try { Object.setPrototypeOf(animal, puppy); } catch (e) { console.log("cycle refused:", e.name); }
const late = Object.create(base); late.who = "late"; console.log(late.greet());
try { Object.create(5); } catch (e) { console.log(e.name); }
try { Object.getPrototypeOf(undefined); } catch (e) { console.log(e.name); }
console.log(Array.prototype.join.call([1, 2, 3], "+"), String.prototype.toUpperCase.call("abc"));
console.log(Object.prototype.hasOwnProperty.call({ q: 1 }, "q"), typeof Object.prototype.toString);
const counts = {};
for (const w of ["a", "b", "a"]) counts[w] = (counts.hasOwnProperty(w) ? counts[w] : 0) + 1;
console.log(JSON.stringify(counts));
