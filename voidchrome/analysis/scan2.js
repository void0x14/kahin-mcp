const fs=require('fs');
const b=fs.readFileSync('/opt/google/chrome/chrome');
// DOGRU ESLEME (readelf -l: Offset, VirtAddr)
// LOAD1 off 0x0        va 0x0          R
// LOAD2 off 0x33d2000 va 0x33d3000    RE   -> va = off + 0x1000
// LOAD3 off 0x117656c0 va 0x117676c0  RW   -> va = off + 0x2000
// LOAD4 off 0x1239a000 va 0x1239d000  RW   -> va = off + 0x3000
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
const TEXT_D=0x1000;
function findAll(s){const out=[];let i=0;const n=Buffer.from(s,'latin1');
 while(true){i=b.indexOf(n,i);if(i<0)break;out.push(i);i++;}return out;}
const targets={};
const want=['sandbox_host_linux.cc','sandbox_linux.cc','sandbox_ipc_linux.cc',
'zygote_host_impl_linux.cc','zygote_linux.cc','child_process_sandbox_support_impl_linux.cc',
'namespace_sandbox.cc','sandbox_bpf.cc','setuid_sandbox_client.cc','broker_host.cc',
'credentials.cc','libc_interceptor.cc','gpu_pre_sandbox_hook_linux.cc',
'network_sandbox_hook_linux.cc','audio_sandbox_hook_linux.cc','sandbox_directory_database.cc',
'sandbox_file_system_backend_delegate.cc','sandbox_origin_database.cc',
'The sandbox must be initialized first','Failed to instantiate the setuid sandbox client.',
'CHROME_DEVEL_SANDBOX','chrome-sandbox','Initialize sandbox','namespace sandbox','setuid sandbox',
'SetupSandbox','Cannot disable sandbox and use unsafe traps','The setuid sandbox is not running as root',
'Failed to move to new namespace','no-sandbox','--no-sandbox','sandbox_disabled',
'Failed to launch zygote','SandboxHost','sandbox_type'];
for(const w of want) for(const off of findAll(w)) if(off<0x33d1b78) targets[off]=w.slice(0,46);
console.log('hedef string sayisi:',Object.keys(targets).length);
const hits={};
for(let off=TEXT_OFF; off<TEXT_OFF+TEXT_LEN-10; off++){
  let p=off;
  const b0=b[p];
  if(b0>=0x40&&b0<=0x4f) p++;
  const op=b[p], modrm=b[p+1];
  if(modrm===undefined||(modrm&0xc7)!==0x05) continue;
  const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
  if(!ok) continue;
  const dispOff=p+2, len=dispOff+4-off;
  const instrVA=off-TEXT_OFF+TEXT_VA;
  const target=instrVA+len+b.readInt32LE(dispOff);
  if(target in targets)(hits[target]=hits[target]||[]).push(instrVA);
}
console.log('\n=== XREF (duzeltilmis esleme) ===');
for(const off of Object.keys(targets).map(Number).sort((a,b)=>a-b)){
  const h=hits[off]||[];
  console.log('0x'+off.toString(16).padStart(8,'0'), targets[off].padEnd(48), 'n='+String(h.length).padEnd(3), h.slice(0,12).map(x=>'0x'+x.toString(16)).join(' '));
}
fs.writeFileSync('/tmp/opencode/patch/hits.json',JSON.stringify({targets,hits}));
