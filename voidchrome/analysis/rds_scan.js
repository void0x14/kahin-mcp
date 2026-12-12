const fs=require('fs');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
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
    const len=(p+2+4)-off,va=off-TEXT_OFF+TEXT_VA;
    if(va+len+b.readInt32LE(p+2)===a) h.push(va);
  }
  return h;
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
// remote_debugging_server.cc kaynak yolu
const PATH='chrome/browser/devtools/remote_debugging_server.cc';
let addr=-1;
for(const i of findAll(PATH)){
  let s=i; while(s>0&&b[s-1]>=0x20&&b[s-1]<0x7f)s--;
  if(b.toString('latin1',s,i+PATH.length).endsWith(PATH)){addr=s;break;}
}
console.log('remote_debugging_server.cc @0x'+addr.toString(16));
const xs=xrefsTo(addr);
console.log('xref:',xs.map(v=>'0x'+v.toString(16)).join(' '));
const funcs=new Set();
for(const va of xs){const fo=findFuncStart(va);if(fo>=0)funcs.add(fo-TEXT_OFF+TEXT_VA);}
console.log('\n=== FONKSIYONLAR ===');
for(const f of [...funcs].sort((x,y)=>x-y)){
  console.log('\n--- VA 0x'+f.toString(16)+' ---');
  const out=cp.execSync(`objdump -d --start-address=0x${f.toString(16)} --stop-address=0x${(f+0x100).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  // sadece 'mov $0x1' ve 'call' satirlarini goster
  out.split('\n').filter(l=>/mov\s+\$0x1,|call|mov\s+\$0x1\b/.test(l)).slice(0,24).forEach(l=>console.log('  '+l.trim()));
}
