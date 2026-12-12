const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

// "remote-debugging-port" string adresi
const STR=0x28013c0;
console.log('=== "remote-debugging-port" okuyan TUM instruction\'lar (tam liste) ===');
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
  if(target===STR) hits.push({va:instrVA,off,bytes:b.slice(off,off+len).toString('hex')});
}
hits.forEach(h=>console.log('  VA 0x'+h.va.toString(16),'off 0x'+h.off.toString(16),'['+h.bytes+']'));

// Her hit icin 48 bayt ileri: switch okuma + branch
console.log('\n=== HER HIT: 44 BAYT SONRA (switch testi + branch) ===');
for(const h of hits){
  console.log('\n--- VA 0x'+h.va.toString(16)+' (off 0x'+h.off.toString(16)+') ---');
  const ctx=b.slice(h.off,h.off+44);
  console.log('  '+ctx.toString('hex').match(/../g).join(' '));
  // branch tespiti: 0f84/0f85/74/75
  for(let k=0;k<ctx.length-2;k++){
    if(ctx[k]===0x0f&&(ctx[k+1]===0x84||ctx[k+1]===0x85)){
      const disp=b.readInt32LE(h.off+k+2);
      const brVA=h.va+k;
      console.log('  BRANCH @VA 0x'+brVA.toString(16)+': '+(ctx[k+1]===0x84?'je':'jne')+' +'+(disp>=0?'0x'+disp.toString(16):'-0x'+(-disp).toString(16))+'  (fileoff 0x'+(h.off+k).toString(16)+')');
    }
  }
}
