const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

// LOAD haritasi: VA = off + delta
// LOAD1: off 0x0        va 0x0            delta 0
// LOAD2: off 0x33d2000  va 0x33d3000     delta 0x1000
// LOAD3: off 0x117656c0 va 0x117676c0    delta 0x1000
// LOAD4: off 0x1239a000 va 0x1239d000     delta 0x3000
function vaOf(off){
  if(off>=0x1239a000) return off+0x3000;
  if(off>=0x117656c0) return off+0x1000;
  if(off>=0x33d2000) return off+0x1000;
  return off;
}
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
function xrefsToVa(va){
  const h=[];
  for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-10;off++){
    let p=off; if(b[p]>=0x40&&b[p]<=0x4f)p++;
    const op=b[p],m=b[p+1];
    if(m===undefined||(m&0xc7)!==0x05)continue;
    const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
    if(!ok)continue;
    const len=(p+2+4)-off,thisVa=off-TEXT_OFF+TEXT_VA;
    if(thisVa+len+b.readInt32LE(p+2)===va) h.push(thisVa);
  }
  return h;
}

console.log('=== SANDBOX KAYNAK YOLU -> XREF (VA duzeltmesiyle) ===');
for(const p of ['sandbox/linux/services/namespace_sandbox.cc','sandbox/linux/services/credentials.cc',
  'sandbox/linux/suid/client/setuid_sandbox_host.cc','content/browser/child_process_launcher.cc',
  'content/browser/zygote_host/zygote_host_impl_linux.cc','sandbox/linux/seccomp-bpf-helpers/syscall_parameters_restrictions.cc']){
  for(const off of findAll(p)){
    const va=vaOf(off);
    const xs=xrefsToVa(va);
    const funcs=new Set();
    for(const x of xs){const fo=findFuncStart(x);if(fo>=0)funcs.add(fo-TEXT_OFF+TEXT_VA);}
    console.log(`  ${p}`);
    console.log(`     off=0x${off.toString(16)} va=0x${va.toString(16)}  xref=${xs.length}`);
    if(xs.length) console.log(`     fonklar: ${[...funcs].sort((a,b)=>a-b).map(f=>'0x'+f.toString(16)).join(' ')}`);
    if(xs.length) console.log(`     xref   : ${xs.map(v=>'0x'+v.toString(16)).join(' ')}`);
  }
}
