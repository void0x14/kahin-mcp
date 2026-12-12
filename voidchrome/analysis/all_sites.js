const fs=require('fs');
const b=fs.readFileSync('/opt/google/chrome/chrome');
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
const STR=0x2dfad1b; // "no-sandbox"
const sites=[];
for(let off=TEXT_OFF; off<TEXT_OFF+TEXT_LEN-10; off++){
  let p=off;
  if(b[p]>=0x40&&b[p]<=0x4f) p++;
  const op=b[p], modrm=b[p+1];
  if(modrm===undefined||(modrm&0xc7)!==0x05) continue;
  const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
  if(!ok) continue;
  const len=p+6-off;
  const instrVA=off-TEXT_OFF+TEXT_VA;
  const target=instrVA+len+b.readInt32LE(p+2);
  if(target===STR) sites.push({off,instrVA,len,opcode:op,bytes:b.slice(off,off+len).toString('hex')});
}
console.log('TOPLAM no-sandbox xref:',sites.length);
for(const s of sites){
  // sonraki 12 bayt: genelde call
  const next=b.slice(s.off+s.len, s.off+s.len+12);
  console.log('VA 0x'+s.instrVA.toString(16), 'fileoff 0x'+s.off.toString(16), '['+s.bytes+']', '->', next.toString('hex'));
}
fs.writeFileSync('/tmp/opencode/patch/sites.json',JSON.stringify(sites));
