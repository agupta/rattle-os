// Math and Number functions on doubles.
console.log(Math.floor(2.7), Math.floor(-2.2), Math.ceil(2.2), Math.ceil(-2.7), String(Math.ceil(-0.5)));
console.log(Math.round(2.5), Math.round(-2.5), Math.round(2.4999999999999996), String(Math.round(-0.4)), Math.round(0.49999999999999994));
console.log(Math.abs(-3.5), Math.abs(-Infinity), Math.abs(NaN), Math.trunc(4.7), Math.trunc(-4.7), String(Math.trunc(-0.2)));
console.log(Math.sqrt(2), Math.sqrt(16), Math.sqrt(-1), Math.sqrt(Infinity), String(Math.sqrt(-0)), Math.sqrt(1e-300));
console.log(Math.sign(-3), Math.sign(0.001), Math.sign(NaN), 1 / Math.sign(-0), Math.sign("-5"), Math.sign(-Infinity));
console.log(Math.min(), Math.max(), Math.min(1, NaN, 3), Math.max(2.5, 1.5), 1 / Math.min(0, -0), 1 / Math.max(-0, 0));
console.log(Math.min(-0, 0) === 0, 1 / Math.max(-0, -0), Math.max("3", 2), Math.min(1, "x"), Math.max(-Infinity, -1e308));
console.log(Number.isInteger(5), Number.isInteger(5.5), Number.isInteger(-0), Number.isInteger(Infinity), Number.isInteger("5"));
console.log(Number.isNaN(NaN), Number.isNaN("abc"), isNaN("abc"), isNaN("12"), isNaN(undefined), isNaN(null));
console.log(Number.isFinite(1e308), Number.isFinite("1"), isFinite("1"), isFinite(Infinity), isFinite(NaN), isFinite(-1e-300));
console.log((1.005).toFixed(2), (1.45).toFixed(1), (-1.5).toFixed(0), (2.5).toFixed(0), (0).toFixed(2), (-0).toFixed(1));
console.log((1e21).toFixed(2), (123.456).toFixed(10), (0.000001).toFixed(7), (-0.0001).toFixed(2), (1 / 3).toFixed(20));
console.log((999.995).toFixed(2), (5e-324).toFixed(3), (1.23e20).toFixed(2), NaN.toFixed(2), (-Infinity).toFixed(1));
console.log((0.5).toFixed(), (1.5).toFixed(undefined), (12.34).toFixed(1.9), (2 / 3).toFixed(100).length);
try { (1).toFixed(101) } catch (e) { console.log(e.name) }
try { (1).toFixed(-1) } catch (e) { console.log(e.name) }
console.log(parseInt("123456789012345678901234567890"), parseInt("-123456789012345678901234567890"));
console.log(parseInt("zzzzzzzzzzzzzzzzzz", 36), parseInt("ffffffffffffffffffff", 16), parseInt("11111111111111111111111111111111111111111111111111111111", 2));
console.log(parseInt("12345678901234567890", 7), parseInt("vvvvvvvvvvvvvvvv", 32), parseInt("3333333333333333333333333333", 4));
console.log(String(parseInt("-0")), 1 / parseInt("-0"), parseInt("10", Infinity), parseInt("10", 2.9), parseInt("10", -0), parseInt("12.9"));
console.log(Math.floor(-0.5) === -1, Math.ceil(1.0000000000000002), Math.round(1e16 + 1), Math.floor(1e300));
