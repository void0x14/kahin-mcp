const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

// GUVENILIR fonksiyon tespiti:
//  a) endbr64  = f3 0f 1e fa
//  b) push %rbp; mov %rsp,%rbp = 55 48 89 e5
//  c) mov %rsp,%rbp = 48 89 e5 (sub rsp ile)
//  Tek push (57/56/53) TEK BASINA guvenilir DEGIL.
function isFuncStart(off){
  const w=b.slice(off,off+10);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true;
  if(w[0]===0x55&&w[1]===0x48&&w[2]===0x89&&w[3]===0xe5) return true;
  // coklu push r12..r15 + sub rsp
  if(w[0]===0x41&&[0x54,0x55,0x56,0x57].includes(w[1])) return true;
  if(w[0]===0x40&&[0x53,0x54,0x55,0x56,0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va,maxBack=0x8000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0;d<maxBack;d++){
    const o=off0-d; if(o<TEXT_OFF)break;
    if(isFuncStart(o)){
      // oncesi int3/ud2/nop olmali (fonksiyon sonu)
      const p=b[o-1];
      if(p===0xcc||p===0x0f||p===0x90||p===undefined) return o;
    }
  }
  return -1;
}
function xrefsTo(strAddr){
  const hits=[];
  for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-10;off++){
    let p=off; if(b[p]>=0x40&&b[p]<=0x4f)p++;
    const op=b[p],m=b[p+1];
    if(m===undefined||(m&0xc7)!==0x05)continue;
    const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
    if(!ok)continue;
    const len=(p+2+4)-off, instrVA=off-TEXT_OFF+TEXT_VA;
    if(instrVA+len+b.readInt32LE(p+2)===strAddr) hits.push(instrVA);
  }
  return hits;
}
const SRCS={
 'sandbox/policy/linux/sandbox_linux.cc':0x01e86655,
 'content/browser/sandbox_host_linux.cc':0x01e866d0,
 'sandbox/linux/services/namespace_sandbox.cc':0x01e87a15,
 'sandbox/linux/seccomp-bpf/sandbox_bpf.cc':0x01ee24f4,
 'sandbox/linux/syscall_broker/broker_host.cc':0x01e8cd67,
 'sandbox/linux/services/credentials.cc':0x01e9a71c,
 'sandbox/linux/suid/client/setuid_sandbox_client.cc':0x01e9178d,
 'content/browser/sandbox_ipc_linux.cc':0x01e878eb,
 'content/zygote/zygote_linux.cc':0x01e8754d,
 'content/browser/zygote_host/zygote_host_impl_linux.cc':0x01e87190,
 'content/child/child_process_sandbox_support_impl_linux.cc':0x01e871cc,
};
const seen=new Map();
for(const [name,addr] of Object.entries(SRCS)){
  for(const va of xrefsTo(addr)){
    const fo=findFuncStart(va);
    if(fo<0) continue;
    const fva=fo-TEXT_OFF+TEXT_VA;
    if(!seen.has(fva)) seen.set(fva,new Set());
    seen.get(fva).add(name);
  }
}
const list=[...seen.entries()].sort((a,b)=>a[0]-b[0]);
console.log('FONKSIYON SAYISI:',list.length,'\n');
for(const [fva,srcs] of list){
  const fo=fva-TEXT_VA+TEXT_OFF;
  console.log('VA 0x'+fva.toString(16).padStart(9)+' off 0x'+fo.toString(16).padStart(8)+'  '+[...srcs].join(','));
  console.log('    ilk16: '+b.slice(fo,fo+16).toString('hex').match(/../g).join(' '));
}
fs.writeFileSync('/home/void0x14/voidchrome/analysis/sandbox_funcs.json',
  JSON.stringify(list.map(([fva,srcs])=>({fva,fo:fva-TEXT_VA+TEXT_OFF,srcs:[...srcs]})),null,1));
