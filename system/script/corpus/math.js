console.log(Math.floor(5), Math.ceil(-3), Math.abs(-7), Math.abs(7), Math.round(4));
console.log(Math.min(3, 1, 2), Math.max(3, 1, 2), Math.max(1, NaN), Math.min("4", 5));
console.log(parseInt("123"), parseInt("  -45abc"), parseInt("abc"), parseInt("0x1A"), parseInt("ff", 16));
console.log(parseInt("101", 2), parseInt("z", 36), parseInt(""), parseInt("12", 1), parseInt("7", 8));
console.log(parseInt("11", 4294967298), parseInt("11", -4294967294), parseInt("11", 4294967296), parseInt("11", 37), parseInt("11", -1));
console.log(Number("12"), Number(""), Number("x"), Number(true), Number(null), Number(undefined), Number([]), Number([7]));
console.log(Number("0b11"), Number("0o7"), Number(" 9 "), Number("1e3"), Number("+5"), Number("-0x1"));
