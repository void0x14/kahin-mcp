const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
function isFuncStart(off){
  const w=b.slice(off,off+10);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true;
  if(w[0]===0x55&&w[1]===0x48&&w[2]===0x89&&w[3]===0xe5) return true;
  if(w[0]===0x41&&[0x54,0x55,0x56,0x57].includes(w[1])) return true;
  if(w[0]===0x40&&[0x53,0x54,0x55,0x56,0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va,maxBack=0x8000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0;d<maxBack;d++){const o=off0-d;if(o<TEXT_OFF)break;
    if(isFuncStart(o)){const p=b[o-1];if(p===0xcc||p===0x0f||p===0x90||p===0xc3||p===undefined)return o;}}
  return -1;
}
// ERR_CERT_* araligi: -200 (0xffffff38) .. -222 (0xffffff22)
const LO=0xffffff20, HI=0xffffff3a;
// mov $imm32,%reg  (b8+r) ve cmp $imm32,%reg (81 /7 modrm 11 r=7)
function immediatesIn(lo,hi){
  const set=new Map();
  for(let off=lo;off<hi-6;off++){
    let imm=null;
    if(b[off]>=0xb8&&b[off]<=0xbf){ imm=b.readInt32LE(off+1); }
    else if(b[off]===0x81&&(b[off+1]&0xf8)===0xf8){ imm=b.readInt32LE(off+2); }
    else if(b[off]===0x83){ /* imm8, cmp */ const v=(b[off+1]&0x80)?b[off+2]-256:b[off+2]; imm=v; }
    if(imm===null) continue;
    const u=imm>>>0;
    if(u>=LO&&u<=HI){ const va=off-TEXT_OFF+TEXT_VA; if(!set.has(va)) set.set(va,imm); }
  }
  return set;
}
// fonksiyon fonksiyon tara: her fonksiyon basinda bir blok al, say
const marks=immediatesIn(TEXT_OFF,TEXT_OFF+TEXT_LEN);
console.log('ERR_CERT araliginda mov/cmp immediate sayisi:',marks.size);
// isaretleri fonksiyonlara bagla
const perFunc=new Map();
for(const va of marks.keys()){
  const f=findFuncStart(va);
  if(f<0) continue;
  const fva=f-TEXT_OFF+TEXT_VA;
  if(!perFunc.has(fva)) perFunc.set(fva,new Set());
  perFunc.get(fva).add(marks.get(va));
}
const cands=[...perFunc].map(([f,s])=>[f,s.size,[...s].map(x=>x>>>0)]).filter(x=>x[1]>=4).sort((a,b)=>b[1]-a[1]);
console.log('4+ farkli ERR_CERT kodu tasiyan fonksiyonlar:',cands.length);
for(const [f,n,codes] of cands.slice(0,6)){
  console.log(`\n--- fonk 0x${f.toString(16)}  ${n} kod: ${codes.map(c=>'0x'+c.toString(16)).join(' ')}`);
  const out=cp.execSync(`objdump -d --start-address=0x${f.toString(16)} --stop-address=0x${(f+0x70).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  console.log(out.split('\n').slice(0,26).join('\n'));
}
