// Tek pass ile coklu hedef icin RIP-relative xref tarar.
// kullanim: node fastxref.js <hexva,hexva,...>
const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
const targets=new Set(process.argv[2].split(',').filter(Boolean).map(x=>parseInt(x,16)));
const hits={};
for(const t of targets) hits[t]=[];
for(let off=TEXT_OFF; off<TEXT_OFF+TEXT_LEN-10; off++){
  let p=off;
  const b0=b[p];
  if(b0>=0x40&&b0<=0x4f) p++;       // REX prefix
  const op=b[p], modrm=b[p+1];
  if(modrm===undefined||(modrm&0xc7)!==0x05) continue;
  const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
  if(!ok) continue;
  const len=(p+2+4)-off;
  const instrVA=off-TEXT_OFF+TEXT_VA;
  const target=instrVA+len+b.readInt32LE(p+2);
  if(targets.has(target)) hits[target].push({va:instrVA,off,bytes:b.slice(off,off+len).toString('hex')});
}
for(const t of targets){
  console.log('=== HEDEF VA 0x'+t.toString(16)+' xref:'+hits[t].length);
  hits[t].forEach(h=>console.log('   VA 0x'+h.va.toString(16),'off 0x'+h.off.toString(16),'['+h.bytes+']'));
}
