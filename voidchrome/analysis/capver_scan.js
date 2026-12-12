const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
// LINUX_CAPABILITY_VERSION_3 = 0x20080522 ; LINUX_CAPABILITY_U32S_3 = 2
const needle=Buffer.from([0x22,0x05,0x08,0x20]);
const OPS=new Set([0xb8,0xb9,0xba,0xbb,0xbc,0xbd,0xbe,0xbf,0xc7]);
const hits=[];
for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-12;off++){
  if(!OPS.has(b[off])) continue;
  if(!b.slice(off+1,off+5).equals(needle)) continue;
  const va=off-TEXT_OFF+TEXT_VA;
  hits.push(va);
}
console.log('LINUX_CAPABILITY_VERSION_3 (0x20080522) mov adayi:',hits.length);
// fonksiyon basini bul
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
const set=new Set();
for(const va of hits){ const fo=findFuncStart(va); if(fo>=0) set.add(fo-TEXT_OFF+TEXT_VA); }
console.log('fonksiyonlar:',[...set].sort((a,b)=>a-b).map(f=>'0x'+f.toString(16)).join(' '));
// capset (0x7e) ile ayni fonksiyonda olup olmadigina bak
for(const f of [...set].sort((a,b)=>a-b)){
  const off0=f-TEXT_VA+TEXT_OFF;
  let hasCapset=false, has126=false;
  for(let i=0;i<0x400&&off0+i<TEXT_OFF+TEXT_LEN;i++){
    if(b[off0+i]===0xb8&&b[off0+i+1]===0x7e&&!b[off0+i+2]&&!b[off0+i+3]&&!b[off0+i+4]) has126=true;
  }
  console.log(`  0x${f.toString(16)}: icinde mov $0x7e(var) = ${has126}`);
}
