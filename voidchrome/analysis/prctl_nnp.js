const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
const PRCTL_PLT=0x11761470;
function isFuncStart(off){
  const w=b.slice(off,off+10);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true;
  if(w[0]===0x55&&w[1]===0x48&&w[2]===0x89&&w[3]===0xe5) return true;
  if(w[0]===0x41&&[0x54,0x55,0x56,0x57].includes(w[1])) return true;
  if(w[0]===0x40&&[0x53,0x54,0x55,0x56,0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va,maxBack=0x40000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0;d<maxBack;d++){const o=off0-d;if(o<TEXT_OFF)break;
    if(isFuncStart(o)){const p=b[o-1];if(p===0xcc||p===0x0f||p===0x90||p===0xc3||p===undefined)return o;}}
  return -1;
}
const sites=[];
for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-5;off++){
  if(b[off]!==0xe8) continue;
  const va=off-TEXT_OFF+TEXT_VA;
  if(va+5+b.readInt32LE(off+1)===PRCTL_PLT) sites.push(va);
}
console.log('=== prctl(PR_SET_NO_NEW_PRIVS=38) SITES ===');
let n=0;
for(const va of sites){
  const off=va-TEXT_VA+TEXT_OFF;
  // 24 bayt geriye: 'bf 26 00 00 00' (mov $0x26,%edi) ara, 32 bayt pencere
  const win=b.slice(off-32,off);
  const idx=win.lastIndexOf(Buffer.from([0xbf,0x26,0x00,0x00,0x00]));
  if(idx<0) continue;
  // bu noktadan cagriye kadar olan baytlar: bf 26 00 00 00 [arg2 mov] ... call
  const tail=win.slice(idx);
  const fo=findFuncStart(va);
  const fva=fo<0?'?':(fo-TEXT_OFF+TEXT_VA);
  console.log(`  call@0x${va.toString(16)} fonk=0x${fva.toString(16)}`);
  console.log(`     setup=${tail.toString('hex')}`);
  n++;
}
console.log('toplam PR_SET_NO_NEW_PRIVS noktasi:', n);
