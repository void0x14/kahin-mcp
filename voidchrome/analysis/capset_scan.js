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
// syscall(__NR_capset=126) : mov $0x7e,%eax  (b8 7e 00 00 00)
const NR=0x7e;
const hits=[];
for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-8;off++){
  if(b[off]!==0xb8||b[off+1]!==NR||b[off+2]||b[off+3]||b[off+4]) continue;
  const va=off-TEXT_OFF+TEXT_VA;
  // ardindan 12 bayt icinde call *?  (syscall plt)
  const win=b.slice(off,off+24);
  let hasCall=false;
  for(let i=5;i<20;i++) if(win[i]===0xe8){ hasCall=true; break; }
  if(!hasCall) continue;
  const fo=findFuncStart(va);
  hits.push({va,fva:fo<0?-1:fo-TEXT_OFF+TEXT_VA});
}
console.log('syscall(126=capset) adayi:',hits.length);
const seen=new Set();
for(const h of hits){
  if(h.fva<0||seen.has(h.fva)) continue;
  seen.add(h.fva);
  console.log(`  fonk 0x${h.fva.toString(16)}  (call@0x${h.va.toString(16)})`);
}
console.log('\n=== ayirt edici: 0x7e (capset) + 0x7d (capget) birlikte ===');
