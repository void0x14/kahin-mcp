const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
// vaddr = fileoff + 0x1000 (LOAD2: off 0x33d2000 -> va 0x33d3000)
function findAll(s){const out=[];let i=0;const n=Buffer.from(s,'latin1');
 while(true){i=b.indexOf(n,i);if(i<0)break;out.push(i);i++;}return out;}

// SANDBOX ile ilgili TUM kaynak dosya yollari (binary'ye gomulu)
const srcs=['sandbox/policy/linux/sandbox_linux.cc',
'sandbox/policy/linux/sandbox_debug_handling_linux.cc',
'sandbox/linux/services/namespace_sandbox.cc',
'sandbox/linux/services/credentials.cc',
'sandbox/linux/services/libc_interceptor.cc',
'sandbox/linux/services/init_process_reaper.cc',
'sandbox/linux/services/proc_util.cc',
'sandbox/linux/services/thread_helpers.cc',
'sandbox/linux/services/yama.cc',
'sandbox/linux/suid/client/setuid_sandbox_client.cc',
'sandbox/linux/suid/client/setuid_sandbox_host.cc',
'sandbox/linux/syscall_broker/broker_host.cc',
'sandbox/linux/syscall_broker/broker_channel.cc',
'sandbox/linux/seccomp-bpf/sandbox_bpf.cc',
'sandbox/linux/seccomp-bpf/trap.cc',
'sandbox/linux/seccomp-bpf-helpers/sigsys_handlers.cc',
'content/browser/sandbox_host_linux.cc',
'content/browser/sandbox_ipc_linux.cc',
'content/zygote/zygote_linux.cc',
'content/zygote/zygote_main_linux.cc',
'content/browser/zygote_host/zygote_host_impl_linux.cc',
'content/child/child_process_sandbox_support_impl_linux.cc',
'content/browser/child_process_launcher_linux.cc',
'services/credentials/service_impl.cc',
'chrome/browser/sandbox_host_linux.cc',
'chrome/browser/zygote_host/zygote_host_impl_linux.cc'];

const hits={};
for(const s of srcs){
  for(const off of findAll(s)){
    // tam yol: ../../sandbox/... -> geri git
    let st=off; while(st>0 && b[st-1]>=0x20 && b[st-1]<0x7f) st--;
    const full=b.toString('latin1',st,off+s.length);
    hits[st]={src:s, full};
  }
}
console.log('=== SANDBOX KAYNAK YOLU ADRESLERI (kaynak dosya -> binary adresi) ===');
const list=Object.entries(hits).sort((a,b)=>a[0]-b[0]);
list.forEach(([off,v])=>console.log('  0x'+Number(off).toString(16).padStart(8,'0'), v.src));
console.log('TOPLAM:',list.length);

// bu adreslere RIP-relative xref (LEA) tara
const targets=new Set(list.map(x=>Number(x[0])));
const xref={};
for(let off=TEXT_OFF; off<TEXT_OFF+TEXT_LEN-10; off++){
  let p=off;
  if(b[p]>=0x40&&b[p]<=0x4f) p++;
  const op=b[p], modrm=b[p+1];
  if(modrm===undefined||(modrm&0xc7)!==0x05) continue;
  const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
  if(!ok) continue;
  const len=(p+2+4)-off;
  const instrVA=off-TEXT_OFF+TEXT_VA;
  const target=instrVA+len+b.readInt32LE(p+2);
  if(targets.has(target))(xref[target]=xref[target]||[]).push(instrVA);
}
console.log('\n=== XREF SAYILARI ===');
let total=0;
for(const [t,v] of list){
  const n=(xref[t]||[]).length;
  total+=n;
  console.log('  0x'+Number(t).toString(16), hits[t].src.padEnd(56), 'xref='+n);
}
console.log('TOPLAM XREF:',total);
fs.writeFileSync('/home/void0x14/voidchrome/analysis/sandbox_inventory.json',
  JSON.stringify({hits:Object.fromEntries(list.map(([o,v])=>[o,v])),xref},null,1));
