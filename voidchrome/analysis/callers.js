// GetInstance (0x73c4bf0) cagrisini ve kDefault yolunu haritala.
// 1) 0x73c4bf0'a relative call (e8 rel32) yapan fonksiyonlari bul
// 2) 0x127029c0 (is_default_user_data_dir cache) okuyan 5 fonksiyonun
//    etrafindaki dosya-yolu string referanslarini cikar
const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

function relCallers(target){
  const out=[];
  for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-5;off++){
    if(b[off]!==0xe8) continue;
    const rel=b.readInt32LE(off+1);
    const va=off-TEXT_OFF+TEXT_VA;
    if(va+5+rel===target) out.push(va);
  }
  return out;
}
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
console.log('=== 0x73c4bf0 (GetInstance) cagrilari ===');
for(const c of relCallers(0x73c4bf0)){
  const fo=findFuncStart(c);
  console.log('  call@0x'+c.toString(16)+'  fonk VA 0x'+(fo<0?'?':(fo-TEXT_OFF+TEXT_VA).toString(16)));
}
console.log('\n=== 0x73c5050 (StartHttpServer) cagrilari ===');
for(const c of relCallers(0x73c5050)){
  const fo=findFuncStart(c);
  console.log('  call@0x'+c.toString(16)+'  fonk VA 0x'+(fo<0?'?':(fo-TEXT_OFF+TEXT_VA).toString(16)));
}
console.log('\n=== 0x7538310 (DevToolsHttpHandler ctor) cagrilari ===');
for(const c of relCallers(0x7538310)){
  const fo=findFuncStart(c);
  console.log('  call@0x'+c.toString(16)+'  fonk VA 0x'+(fo<0?'?':(fo-TEXT_OFF+TEXT_VA).toString(16)));
}
console.log('\n=== 0xed253b0 (StartHttpServerInApprovalModeIfEnabled) cagrilari ===');
for(const c of relCallers(0xed253b0)){
  const fo=findFuncStart(c);
  console.log('  call@0x'+c.toString(16)+'  fonk VA 0x'+(fo<0?'?':(fo-TEXT_OFF+TEXT_VA).toString(16)));
}
