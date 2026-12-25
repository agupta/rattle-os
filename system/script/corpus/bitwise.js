// The bitwise operators work on ToInt32 / ToUint32.
console.log(5 & 3, 5 | 3, 5 ^ 3, ~5, ~-1, ~0, ~~3.7, ~~-3.7);
console.log(1 << 31, 1 << 32, 1 << 33, -1 << 1, 3 << -1, 1 << 31.9);
console.log(-8 >> 1, -8 >>> 1, -8 >>> 0, -1 >>> 0, -1 >>> 31, 8 >> 33, 2147483648 >> 0);
console.log(4294967296 | 0, 4294967297 | 0, 2147483648 | 0, -2147483649 | 0, 1e21 | 0, 1.9 | 0, -1.9 | 0);
console.log(NaN | 0, Infinity | 0, -Infinity >>> 0, "12" | 0, "0x10" & 255, true << 3, null | 7, undefined ^ 1);
console.log(1 + 2 << 3, 1 << 2 + 3, 5 & 3 == 1, (5 & 3) == 1, 6 | 1 ^ 3 & 5, 1 | 2 && 0, 0 || 4 & 6);
console.log(-1 >>> 28, 0xFFFFFFFF | 0, 0xFFFFFFFF >>> 0, 0x80000000 >> 4, 0x80000000 >>> 4);
let h = 0;
for (const c of "hello") h = (h * 31 + c.charCodeAt(0)) | 0;
console.log(h, h >>> 0, (h >>> 0).toString(), (h & 0xff).toString());
let m = 12345;
for (let k = 0; k < 5; k++) { m = (m * 1103515245 + 12345) & 0x7fffffff; console.log(m); }
console.log(~~"7.9", typeof (1 | 0), -0 | 0, 1 / (-0 | 0));
