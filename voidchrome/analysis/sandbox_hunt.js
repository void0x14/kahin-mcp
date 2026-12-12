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

// 1) Sandbox ile ilgili kaynak dosya yollari (CHECK/LOG mesaji kaynaklari)
console.log('=== SANDBOX KAYNAK DOSYA YOLLARI ===');
const paths=[
 'sandbox/linux/services/namespace_sandbox.cc',
 'sandbox/linux/services/credentials.cc',
 'sandbox/linux/suid/client/setuid_sandbox_host.cc',
 'sandbox/linux/suid/launcher.cc',
 'sandbox/policy/linux/bpf_base_policy_linux.cc',
 'sandbox/policy/linux/bpf_renderer_policy_linux.cc',
 'sandbox/linux/seccomp-bpf-helpers/syscall_parameters_restrictions.cc',
 'content/browser/child_process_launcher.cc',
 'content/browser/zygote_host/zygote_host_impl_linux.cc',
 'content/browser/renderer_host/render_process_host_impl.cc',
];
const hits=[];
for(const p of paths){
  for(const a of findAll(p)){
    if(a>0x33d1b78) continue;
    hits.push([p,a]);
  }
}
for(const [p,a] of hits){
  console.log(`  ${p} @0x${a.toString(16)}`);
}

// 2) prctl PLT adresi
console.log('\n=== prctl / unshare / clone PLT ===');
for(const sym of ['prctl','unshare','seccomp','setuid','setgid','setresuid']){
  const r=cp.execSync(`objdump -R ${B} 2>/dev/null | grep -i " ${sym}@" | head -2`).toString().trim();
  console.log(`  ${sym}: ${r||'(yok)'}`);
}
