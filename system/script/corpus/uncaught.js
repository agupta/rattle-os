console.log("before");
function boom() { throw new Error("boom"); }
boom();
console.log("after");
