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
// mov $imm32,%reg  ->  b8+r imm32   ; imm = 0xffffff38 (-200)
const TARGET=Buffer.from([0x38,0xff,0xff,0xff]);
const OPS=new Set([0xb8,0xb9,0xba,0xbb,0xbc,0xbd,0xbe,0xbf]);
const hits=[];
for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-8;off++){
  if(!OPS.has(b[off])) continue;
  if(b[off+1]!==TARGET[0]||b[off+2]!==TARGET[1]||b[off+3]!==TARGET[2]||b[off+4]!==TARGET[3]) continue;
  const va=off-TEXT_OFF+TEXT_VA;
  const fo=findFuncStart(va);
  hits.push({va,fva:fo<0?-1:fo-TEXT_OFF+TEXT_VA});
}
console.log('mov $-200 (ERR_CERT_AUTHORITY_INVALID) aday sayisi:',hits.length);
const byFunc=new Map();
for(const h of hits){ if(h.fva<0) continue; byFunc.set(h.fva,(byFunc.get(h.fva)||0)+1); }
for(const [f,c] of [...byFunc].sort((a,b)=>b[1]-a[1]).slice(0,12)){
  console.log(`  fonk 0x${f.toString(16)}  adet=${c}`);
}
console.log('\n=== EN COK HITLI FONKSIYONLARIN DISASYEMBLY (ilk 40 satir) ===');
for(const [f] of [...byFunc].sort((a,b)=>b[1]-a[1]).slice(0,4)){
  console.log(`\n--- 0x${f.toString(16)} ---`);
  const out=cp.execSync(`objdump -d --start-address=0x${f.toString(16)} --stop-address=0x${(f+0x90).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  console.log(out);
}
