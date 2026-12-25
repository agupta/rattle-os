const data = { users: [{ name: "ann", age: 31, tags: ["a", "b"] }, { name: "bo", age: 25, tags: [] }], total: 2, ok: true, none: null };
console.log(JSON.stringify(data));
const names = data.users.map(u => u.name.toUpperCase());
console.log(names.join(" & "));
const adults = data.users.filter(u => u.age > 30).map(u => u.name);
console.log(JSON.stringify(adults));
console.log(JSON.stringify("\u0001\t\\"), JSON.stringify({ "k\"": 1 }));
console.log(JSON.stringify([[], {}, [[]], { a: {} }]));
