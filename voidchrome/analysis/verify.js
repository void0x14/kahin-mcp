const fs=require('fs');
const b=fs.readFileSync('/opt/google/chrome/chrome');
// segment haritasi: vaddr = fileoff + delta
// LOAD1 off 0x0         va 0x0          delta 0
// LOAD2 off 0x33d2000  va 0x33d3000    delta 0x1000
// LOAD3 off 0x117656c0 va 0x117676c0  delta 0x2000
// LOAD4 off 0x1239a000 va 0x1239d000  delta 0x3000
function va2off(va){
  if(va < 0x33d2000) return va;
  if(va < 0x117656c0) return va-0x1000;
  if(va < 0x1239a000) return va-0x2000;
  return va-0x3000;
}
const STR=0x2dfad1b;
const sites=[];
const TEXT_OFF=0x33d2000, TEXT_LEN=0xe38dcc0;
for(let off=TEXT_OFF; off<TEXT_OFF+TEXT_LEN-10; off++){
  let p=off;
  if(b[p]>=0x40&&b[p]<=0x4f) p++;
  const op=b[p], modrm=b[p+1];
  if(modrm===undefined||(modrm&0xc7)!==0x05) continue;
  const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
  if(!ok) continue;
  const len=(p+2+4)-off;
  const instrVA=off+0x1000;
  const target=instrVA+len+b.readInt32LE(p+2);
  if(target===STR && op===0x8d) sites.push({off,instrVA,len});
}
console.log('=== no-sandbox LEA siteleri (tekil) ===');
const uniq=sites.filter((s,i,arr)=>arr.findIndex(x=>x.off===s.off||x.off+1===s.off)===i||!sites.some(x=>x.off===s.off-1));
const byCall={};
for(const s of uniq){
  // sonraki 16 bayt icinde call rel32 ara
  let callT=null, callOff=null;
  for(let k=s.off+s.len; k<s.off+s.len+16 && k+5<=b.length; k++){
    if(b[k]===0xe8){
      const rel=b.readInt32LE(k+1);
      callT=(k+0x1000)+5+rel; callOff=k; break;
    }
  }
  const key=callT?('0x'+callT.toString(16)):'yok';
  (byCall[key]=byCall[key]||[]).push(s.instrVA);
  console.log('VA 0x'+s.instrVA.toString(16), 'call->', key, 'callfileoff 0x'+callOff?.toString(16));
}
console.log('\n=== CALL HEDEFI GRUPLARI ===');
for(const [k,v] of Object.entries(byCall)) console.log(k.padEnd(14), 'site sayisi:', v.length, v.map(x=>'0x'+x.toString(16)).join(' '));
