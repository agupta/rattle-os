// Reads [{d, q, lgwin, mode}] (d in hex) as JSON on stdin; writes the same list with c, the
// stream node's zlib (the reference Brotli encoder) makes, in hex.
const z = require('zlib');
const v = JSON.parse(require('fs').readFileSync(0, 'utf8'));
for (const e of v) {
  const P = z.constants;
  e.c = z.brotliCompressSync(Buffer.from(e.d, 'hex'), {params: {
    [P.BROTLI_PARAM_QUALITY]: e.q, [P.BROTLI_PARAM_LGWIN]: e.lgwin, [P.BROTLI_PARAM_MODE]: e.mode,
    [P.BROTLI_PARAM_SIZE_HINT]: e.d.length / 2}}).toString('hex');
}
process.stdout.write(JSON.stringify(v));
