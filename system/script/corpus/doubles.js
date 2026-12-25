// Fractions, NaN, the infinities and -0.
console.log(1 / 3, 2 / 3, 10 / 4, -7 / 2, 0.1 + 0.2, 0.3 - 0.1, 1.1 * 1.1);
console.log(5.5 % 2, -5.5 % 2, 5 % 2.5, 0.3 % 0.1, 1e300 * 1e10, -1e300 * 1e10);
console.log(1 / 0, -1 / 0, 0 / 0, Infinity - Infinity, Infinity * 0, Infinity / Infinity);
console.log(String(-0), 1 / -0, 1 / (0 * -1), -0 === 0, 0 - 0, 1 / (-0 + 0), 1 / (-0 - 0));
console.log(9007199254740993, 9007199254740992 + 1, 2e53 + 1, 123456789012345680000);
console.log(1e21, 1e20, 1e-6, 1e-7, 123e-20, 5e-324, 1.7976931348623157e308, 2e308);
console.log(.5, 5., 0.1e1, 1.5E+3, 0x10, 0o777, 0b1111, 0.000001234, 100000000000000000000);
console.log(NaN === NaN, NaN == NaN, NaN < 1, NaN > 1, NaN <= NaN, Infinity > 1e308, -Infinity < -1e308);
console.log(typeof NaN, typeof Infinity, typeof -0, NaN ? 1 : 2, -0 ? 1 : 2, 0.5 ? 1 : 2);
let x = 0.1; x += 0.2; x *= 10; x /= 3; x -= 1; x %= 0.25; console.log(x);
let i = 1.5; i++; ++i; console.log(i, i--, --i, i);
console.log(-(-0) === 0, String(-(0)), String(-(-1.5)), +"", +" 12.5 ", +"1e3", +"0x1F");
console.log(+"-Infinity", +".5", +"5.", +"abc", +"1_000", +"12px", Number("  \n42\t"), String(Number("-0")));
console.log(1 / Number("-0"), Number(null), Number(undefined), Number(true), Number([]), Number([7]));
console.log("3" * "4.5", "10" / "4", "2" - 0.5, "1.5" == 1.5, "0x10" == 16, " 1 " == 1, "1e2" == 100);
console.log(0.1 + 0.2 === 0.3, 0.1 + 0.2 > 0.3, 1 < 1.0000000000000002);
