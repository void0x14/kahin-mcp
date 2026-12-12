const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

function findAll(s){const o=[];let i=0;const n=Buffer.from(s,'latin1');while(true){i=b.indexOf(n,i);if(i<0)break;o.push(i);i++;}return o;}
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

// prctl PLT stub adresi
const plt = cp.execSync(`objdump -d --section=.plt.sec --section=.plt ${B} 2>/dev/null`).toString();
const m = plt.match(/^([0-9a-f]+) <prctl@plt>:/m);
console.log('prctl@plt =', m?m[1]:'(bulunamadi)');
const prctlPlt = m ? parseInt(m[1],16) : null;

// prctl(PR_SET_NO_NEW_PRIVS=38, 1, 0, 0, 0) aramak:
// mov $0x26,%esi ; mov $0x1,%edx ; call prctl
if(prctlPlt!==null){
  console.log('\n=== PR_SET_NO_NEW_PRIVS (38) prctl cagrilari ===');
  let found=0;
  for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-16;off++){
    // mov $0x26,%esi  -> be 26 00 00 00
    if(b[off]!==0xbe||b[off+1]!==0x26||b[off+2]||b[off+3]||b[off+4]) continue;
    const va=off-TEXT_OFF+TEXT_VA;
    // ilgili 40 bayt icinde call prctl var mi?
    const win=b.slice(off,off+40);
    for(let i=0;i+5<=win.length;i++){
      if(win[i]!==0xe8) continue;
      const rel=win.readInt32LE(i+1);
      const target=va+i+5+rel;
      if(target===prctlPlt){
        const fo=findFuncStart(va);
        console.log(`  mov $0x26,%esi @0x${va.toString(16)}  call prctl @0x${(va+i).toString(16)}  fonk=0x${(fo<0?'?':(fo-TEXT_OFF+TEXT_VA)).toString(16)}`);
        found++;
      }
    }
  }
  if(!found) console.log('  (bulunamadi)');
}

// Sandbox yol stringlerine xref -> fonksiyon
console.log('\n=== SANDBOX FONKSIYONLARINA XREF ===');
for(const p of ['sandbox/linux/services/namespace_sandbox.cc','sandbox/linux/services/credentials.cc',
  'sandbox/linux/suid/client/setuid_sandbox_host.cc','content/browser/child_process_launcher.cc',
  'content/browser/zygote_host/zygote_host_impl_linux.cc']){
  for(const a of findAll(p)){
    if(a>0x33d1b78) continue;
    const xs=xrefsTo(a);
    const funcs=new Set();
    for(const va of xs){const fo=findFuncStart(va);if(fo>=0)funcs.add(fo-TEXT_OFF+TEXT_VA);}
    console.log(`  ${p}`);
    console.log(`     fonklar: ${[...funcs].sort((x,y)=>x-y).map(f=>'0x'+f.toString(16)).join(' ')}`);
    console.log(`     xref   : ${xs.map(v=>'0x'+v.toString(16)).join(' ')}`);
  }
}
