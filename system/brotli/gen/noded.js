// reads a JSON list of hex streams, prints a JSON list of hex outputs (null on error)
const z=require('zlib'), fs=require('fs');
const v=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const r=v.map(h=>{try{return z.brotliDecompressSync(Buffer.from(h,'hex'),{maxOutputLength:1<<26}).toString('hex')}catch(e){return null}});
fs.writeFileSync(process.argv[3],JSON.stringify(r));
