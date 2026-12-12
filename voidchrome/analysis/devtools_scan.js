const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

function findAll(s){const o=[];let i=0;const n=Buffer.from(s,'latin1');while(true){i=b.indexOf(n,i);if(i<0)break;o.push(i);i++;}return o;}
function xrefsTo(a){
  const h=[];
  for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-10;off++){
    let p=off; if(b[p]>=0x40&&b[p]<=0x4f)p++;
    const op=b[p],m=b[p+1];
    if(m===undefined||(m&0xc7)!==0x05)continue;
    const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
    if(!ok)continue;
    const len=(p+2+4)-off, instrVA=off-TEXT_OFF+TEXT_VA;
    if(instrVA+len+b.readInt32LE(p+2)===a) h.push(instrVA);
  }
  return h;
}

// ═══ KONTROL KANALI: DevTools HTTP sunucusunu BAYRAK GEREK SINIZ baslat ═══
// Chromium: content/browser/devtools/devtools_http_handler.cc
//   DevToolsHttpHandler::Start()  /  DevToolsHttpHandler::SetupHttpHandler()
// Kaynak yolu + ilgili fonksiyonlar:
const PATHS=[
 'content/browser/devtools/devtools_http_handler.cc',
 'content/browser/devtools/remote_debugging_server.cc',
 'content/browser/devtools/devtools_http_handler.h',
 'content/browser/devtools/devtools_server.cc',
];
function srcAddr(p){
  const out=[];
  for(const i of findAll(p)){
    let s=i; while(s>0&&b[s-1]>=0x20&&b[s-1]<0x7f)s--;
    if(b.toString('latin1',s,i+p.length).endsWith(p)) out.push(s);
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
function findFuncStart(va,maxBack=0x8000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0;d<maxBack;d++){const o=off0-d;if(o<TEXT_OFF)break;
    if(isFuncStart(o)){const p=b[o-1];if(p===0xcc||p===0x0f||p===0x90||p===0xc3||p===undefined)return o;}}
  return -1;
}
console.log('=== DEVTOOLS HTTP HANDLER FONKSIYONLARI ===');
const allFuncs=new Set();
for(const p of PATHS){
  const as=srcAddr(p);
  if(!as.length){ console.log('  '+p+' -> kaynak yolu yok'); continue; }
  for(const a of as){
    const xs=xrefsTo(a);
    const fs2=new Set();
    for(const va of xs){ const fo=findFuncStart(va); if(fo>=0) fs2.add(fo-TEXT_OFF+TEXT_VA); }
    console.log('  '+p+' @0x'+a.toString(16)+' xref='+xs.length+' -> '+fs2.size+' fonk');
    [...fs2].forEach(f=>{ allFuncs.add(f); console.log('      VA 0x'+f.toString(16)); });
  }
}
console.log('\nTOPLAM FONKSIYON:',allFuncs.size);
fs.writeFileSync('/home/void0x14/voidchrome/analysis/devtools_funcs.json',
  JSON.stringify([...allFuncs].sort((a,b)=>a-b),null,1));
