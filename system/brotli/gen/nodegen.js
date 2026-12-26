// writes test vectors: node compresses inputs with various parameters
const z=require('zlib'), fs=require('fs');
const out=[];
function rnd(seed){let s=seed;return ()=>{s=(s*1103515245+12345)&0x7fffffff;return s;}}
const texts=[];
const words=fs.readFileSync('/usr/share/dict/words','utf8').split('\n').slice(0,5000);
for(let k=0;k<60;k++){
  const r=rnd(k+1); let kind=k%6; let n=(r()%5000)+ (k<10?k:0);
  let b;
  if(kind==0){b=Buffer.alloc(n);for(let i=0;i<n;i++)b[i]=r()&255;}
  else if(kind==1){b=Buffer.alloc(n);for(let i=0;i<n;i++)b[i]=97+(r()%4);}
  else if(kind==2){let s='';while(s.length<n)s+=words[r()%words.length]+(r()%7==0?'. ':' ');b=Buffer.from(s.slice(0,n));}
  else if(kind==3){let s='';while(s.length<n)s+='<div class="x'+(r()%10)+'">The time of the world</div>\n';b=Buffer.from(s.slice(0,n));}
  else if(kind==4){b=Buffer.alloc(n,r()&255);}
  else {let s='';while(s.length<n)s+=String.fromCharCode(0x400+(r()%64))+'é';b=Buffer.from(s).slice(0,n);}
  texts.push(b);
}
for(let i=0;i<texts.length;i++){
  const q=i%12, lgwin=10+(i%15), mode=i%3;
  const c=z.brotliCompressSync(texts[i],{params:{[z.constants.BROTLI_PARAM_QUALITY]:q,[z.constants.BROTLI_PARAM_LGWIN]:lgwin,[z.constants.BROTLI_PARAM_MODE]:mode}});
  out.push({c:c.toString('hex'),d:texts[i].toString('hex'),q,lgwin});
}
fs.writeFileSync(process.argv[2],JSON.stringify(out));
