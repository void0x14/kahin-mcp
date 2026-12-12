const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

// VA -> fileoff (tum segmentler icin)
function va2off(va){
  if(va < 0x33d2000) return va;                 // LOAD1
  if(va < 0x117656c0) return va-0x1000;          // LOAD2 (.text)
  if(va < 0x1239a000) return va-0x2000;          // LOAD3
  return va-0x3000;                             // LOAD4
}
function findAll(s){const out=[];let i=0;const n=Buffer.from(s,'latin1');
 while(true){i=b.indexOf(n,i);if(i<0)break;out.push(i);i++;}return out;}

const mode=process.argv[2];
const arg=process.argv[3];
const arg2=process.argv[4];

if(mode==='xref'){
  // hex VA verilir -> o adrese LEA/mov eden instruction'lar
  const T=parseInt(arg,16);
  console.log('HEDEF VA: 0x'+T.toString(16));
  const hits=[];
  for(let off=TEXT_OFF; off<TEXT_OFF+TEXT_LEN-10; off++){
    let p=off;
    if(b[p]>=0x40&&b[p]<=0x4f) p++;
    const op=b[p], modrm=b[p+1];
    if(modrm===undefined||(modrm&0xc7)!==0x05) continue;
    const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
    if(!ok) continue;
    const len=(p+2+4)-off;
    const instrVA=off-TEXT_OFF+TEXT_VA;
    const target=instrVA+len+b.readInt32LE(p+2);
    if(target===T) hits.push({va:instrVA,off,bytes:b.slice(off,off+len).toString('hex')});
  }
  console.log('XREF SAYISI:',hits.length);
  hits.forEach(h=>console.log('  VA 0x'+h.va.toString(16),'off 0x'+h.off.toString(16),'['+h.bytes+']'));
}

if(mode==='strings'){
  // regex verilir -> eslesen string adresleri
  const re=new RegExp(arg,'g');
  const strs=[];
  // .rodata bolgesini tara
  const R0=0x1a1eb00, R1=R0+0x1837804;
  let i=R0;
  while(i<R1){
    if(b[i]>=0x20&&b[i]<0x7f){
      let e=i; while(e<R1&&b[e]>=0x20&&b[e]<0x7f) e++;
      const s=b.toString('latin1',i,e);
      if(re.test(s)) strs.push({off:i,va:i,len:s.length,s});
      i=e+1;
    } else i++;
  }
  console.log('ESLESME:',strs.length);
  strs.forEach(s=>console.log('  off 0x'+s.off.toString(16),'len='+s.len,JSON.stringify(s.s.slice(0,90))));
}

if(mode==='func'){
  // string verilir -> o string'e xref veren instruction'lar (fonksiyon girislerini bul)
  const needle=Buffer.from(arg,'latin1');
  const addrs=findAll(arg).filter(o=>o<0x33d1b78);
  console.log('STRING ADRESLERI:',addrs.map(a=>'0x'+a.toString(16)).join(' '));
  const T=new Set(addrs);
  const hits=[];
  for(let off=TEXT_OFF; off<TEXT_OFF+TEXT_LEN-10; off++){
    let p=off;
    if(b[p]>=0x40&&b[p]<=0x4f) p++;
    const op=b[p], modrm=b[p+1];
    if(modrm===undefined||(modrm&0xc7)!==0x05) continue;
    const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
    if(!ok) continue;
    const len=(p+2+4)-off;
    const instrVA=off-TEXT_OFF+TEXT_VA;
    const target=instrVA+len+b.readInt32LE(p+2);
    if(T.has(target)) hits.push({va:instrVA,off,bytes:b.slice(off,off+len).toString('hex')});
  }
  console.log('XREF:',hits.length);
  hits.forEach(h=>console.log('  VA 0x'+h.va.toString(16),'off 0x'+h.off.toString(16),'['+h.bytes+']'));
}

if(mode==='ctx'){
  // VA -> etrafindaki hex dump
  const va=parseInt(arg,16);
  const len=arg2?parseInt(arg2,16):64;
  const off=va2off(va);
  console.log('VA 0x'+va.toString(16),'fileoff 0x'+off.toString(16));
  console.log(b.slice(off,off+len).toString('hex').match(/../g).join(' '));
  console.log('ASCII:',JSON.stringify(b.toString('latin1',off,off+len).replace(/[^\x20-\x7e]/g,'.')));
}
