const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
function findAll(s){const o=[];let i=0;const n=Buffer.from(s,'latin1');while(true){i=b.indexOf(n,i);if(i<0)break;o.push(i);i++;}return o;}
function findAllBytes(buf){const o=[];let i=0;while(true){i=b.indexOf(buf,i);if(i<0)break;o.push(i);i++;}return o;}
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
const targets=['sandbox/linux/services/namespace_sandbox.cc','sandbox/linux/services/credentials.cc',
 'sandbox/linux/suid/client/setuid_sandbox_host.cc','content/browser/child_process_launcher.cc',
 'content/browser/zygote_host/zygote_host_impl_linux.cc'];
for(const t of targets){
  for(const off of findAll(t)){
    const va=off; // LOAD1: va == off
    const imm=Buffer.alloc(4); imm.writeUInt32LE(va>>>0);
    const refs=findAllBytes(imm).filter(o=>o>=TEXT_OFF&&o<TEXT_OFF+TEXT_LEN);
    const funcs=new Set();
    for(const r of refs){const fo=findFuncStart(r-TEXT_OFF+TEXT_VA);if(fo>=0)funcs.add(fo-TEXT_OFF+TEXT_VA);}
    console.log(`${t}`);
    console.log(`   off/va=0x${va.toString(16)}  ham-adres referansi: ${refs.length}`);
    if(refs.length){
      console.log(`   fonklar: ${[...funcs].sort((a,b)=>a-b).map(f=>'0x'+f.toString(16)).join(' ')}`);
      console.log(`   ref off : ${refs.map(r=>'0x'+(r-TEXT_OFF+TEXT_VA).toString(16)).join(' ')}`);
      // her ref icin 8 bayt onceki komutu goster
      for(const r of refs.slice(0,4)){
        const va2=r-TEXT_OFF+TEXT_VA;
        console.log(`      @0x${va2.toString(16)}: ${b.slice(r-8,r).toString('hex')}`);
      }
    }
  }
}
