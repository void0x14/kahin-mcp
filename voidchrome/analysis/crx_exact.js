const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;

// 0x9983f80 civarindaki fonksiyonun BASLIGINI bul
function isFuncStart(off){
  const w=b.slice(off,off+10);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true;
  if(w[0]===0x55&&w[1]===0x48&&w[2]===0x89&&w[3]===0xe5) return true;
  if(w[0]===0x41&&[0x54,0x55,0x56,0x57].includes(w[1])) return true;
  if(w[0]===0x40&&[0x53,0x54,0x55,0x56,0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va,maxBack=0x4000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0;d<maxBack;d++){const o=off0-d;if(o<TEXT_OFF)break;
    if(isFuncStart(o)){const p=b[o-1];if(p===0xcc||p===0x0f||p===0x90||p===0xc3||p===undefined)return o;}}
  return -1;
}
const va=0x9984000;
const fo=findFuncStart(va);
const fva=fo-TEXT_VA+TEXT_VA;
console.log('CRX dogrulama fonksiyonu:');
console.log('  xref VA : 0x'+va.toString(16));
console.log('  fonk VA : 0x'+fva.toString(16)+'  fileoff 0x'+fo.toString(16));
console.log('  ilk 32  : '+b.slice(fo,fo+32).toString('hex').match(/../g).join(' '));
console.log();
const out=cp.execSync(`objdump -d --start-address=0x${fva.toString(16)} --stop-address=0x${(fva+0x180).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
console.log(out);
