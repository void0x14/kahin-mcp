const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
const CANDS=[0x3b7b840,0x72869f0,0x7ed41c0,0x83a7b70,0x85837a0,0x861e980,0xc56a330,0xc56b6e0,0xe379290,0xee4f919,0x1100d040];
const FILE=0x1e9a71c; // credentials.cc string baslangici
for(const f of CANDS){
  const off=f-TEXT_VA+TEXT_OFF;
  let hit=false, line=null;
  for(let i=0;i<0x600;i++){
    if(b[off+i]===0x48&&b[off+i+1]===0x8d){
      // lea r, [rip+disp32]
      const disp=b.readInt32LE(off+i+3);
      const va=off-TEXT_OFF+TEXT_VA+i;
      const target=va+7+disp;
      if(target===FILE){ hit=true; }
    }
    if(b[off+i]===0xba){ // mov $imm32,%edx  (satir numarasi)
      const imm=b.readInt32LE(off+i+1);
      if(imm>0&&imm<900) line=imm;
    }
  }
  console.log(`  0x${f.toString(16)}  credentials.cc=${hit?'EVET':'hayir'}  line=${line}`);
}
