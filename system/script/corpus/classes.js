"use strict";
// Classes: constructor, methods, static methods, extends and super.
class Animal {
  constructor(name) {
    this.name = name;
  }
  speak() { return this.name + " makes a sound"; }
  describe() { return "I am " + this.name; }
  static create(name) { return new Animal(name); }
}
class Dog extends Animal {
  constructor(name, breed) {
    super(name);
    this.breed = breed;
  }
  speak() { return super.speak() + " (woof)"; }
  static kind() { return "canine"; }
}
class Puppy extends Dog {
  speak() { return "small " + super.speak(); }
}
const a = Animal.create("Generic");
const d = new Dog("Rex", "lab");
const p = new Puppy("Bit", "pug");
console.log(a.speak(), "|", d.speak(), "|", p.speak());
console.log(d.describe(), d.breed, p.breed, p.name, Dog.kind());
console.log(d instanceof Dog, d instanceof Animal, a instanceof Dog, p instanceof Animal, p instanceof Dog);
console.log(Object.getPrototypeOf(Dog.prototype) === Animal.prototype, Dog.prototype.constructor === Dog);
console.log(typeof Animal, Object.keys(d).join(), d.hasOwnProperty("speak"));
class Stack {
  constructor() { this.items = []; }
  push(x) { this.items.push(x); return this; }
  pop() { return this.items.pop(); }
  get_size() { return this.items.length; }
}
const s = new Stack().push(1).push(2).push(3);
console.log(s.pop(), s.get_size());
class Empty {}
console.log(typeof new Empty(), new Empty() instanceof Empty);
class Counter {
  constructor() { this.count = 0; }
  incrementer() { return () => { this.count++; return this.count; }; }
}
const c = new Counter();
const inc = c.incrementer();
inc(); inc();
console.log(c.count, inc());
class Temp { constructor(c) { this.c = c; } static fromF(f) { return new Temp((f - 32) * 5 / 9); } toF() { return this.c * 9 / 5 + 32; } }
console.log(Temp.fromF(212).c, new Temp(100).toF());
