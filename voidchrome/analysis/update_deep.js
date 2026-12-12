const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;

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
function funcEnd(fo){for(let o=fo+16;o<fo+0x4000;o++){if(b[o]===0xc3)return o+1;if(b[o]===0xcc&&b[o+1]===0x0f)return o;}return fo+0x200;}

const TARGETS=[
 {va:0x73c7507, label:'StartAutoupdateTimer xref'},
 {va:0xdf5913b, label:'autoupdatecheckenabled (update config)'},
 {va:0x744ee7e, label:'Sending Omaha request:'},
 {va:0xdf596aa, label:'Omaha send error:'},
 {va:0xa7b3ce4, label:'OnAutoupdateTimer xref'},
 {va:0x67d7327, label:'Chrome_Linux (omaha appid)'},
];
for(const t of TARGETS){
  const fo=findFuncStart(t.va);
  if(fo<0){ console.log('\n### '+t.label+' -> BULUNAMADI'); continue; }
  const fe=funcEnd(fo);
  const fva=fo-TEXT_OFF+TEXT_VA;
  console.log('\n╔════════════════════════════════════════════');
  console.log('║ '+t.label);
  console.log('║ FONKSIYON: VA 0x'+fva.toString(16)+'  fileoff 0x'+fo.toString(16)+'  size '+(fe-fo));
  console.log('╚════════════════════════════════════════════');
  const out=cp.execSync(`objdump -d --start-address=0x${fva.toString(16)} --stop-address=0x${(fva+Math.min(fe-fo,260)).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  console.log(out);
}
