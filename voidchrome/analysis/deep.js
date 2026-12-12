const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;

// ═══ KRİTİK FONKSİYONLARI TAM DISASSEMBLY İLE OKU ═══
// Her biri: VA, isim, boyut
const DEEP=[
 {va:0x5d1b530, n:'sandbox_linux.cc (0x5d1b530)', size:0x100},
 {va:0x5d1cb00, n:'sandbox_linux.cc (0x5d1cb00)', size:0x120},
 {va:0x4c81ba0, n:'namespace_sandbox.cc (NamespaceSandbox::Create?)', size:0xa0},
 {va:0x52a6ca0, n:'sandbox_bpf.cc (0x52a6ca0)', size:0x140},
 {va:0x5590c70, n:'sandbox_host_linux.cc (0x5590c70)', size:0x120},
 {va:0x52e3930, n:'credentials.cc (0x52e3930)', size:0xe0},
 {va:0xd934ea0, n:'setuid_sandbox_client.cc (0xd934ea0)', size:0x100},
 {va:0xd92ee60, n:'broker_host.cc (0xd92ee60)', size:0x140},
];
for(const d of DEEP){
  console.log('\n╔══════════════════════════════════════════════════════');
  console.log('║ '+d.n+'  VA 0x'+d.va.toString(16));
  console.log('╚══════════════════════════════════════════════════════');
  const out=cp.execSync(`objdump -d --start-address=0x${d.va.toString(16)} --stop-address=0x${(d.va+d.size).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  console.log(out);
}
