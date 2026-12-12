const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

// [fonkVA, dosyaYolu, strAdres]
const CANDS=[
 [0x4c81ba0,'sandbox/linux/services/namespace_sandbox.cc',0x1e87a15],
 [0x52e3930,'sandbox/linux/services/credentials.cc',0x1e9a71c],
 [0x52e3b60,'sandbox/linux/services/credentials.cc',0x1e9a71c],
 [0x5d1ded0,'sandbox/linux/services/credentials.cc',0x1e9a71c],
 [0x5d1dfb0,'sandbox/linux/services/credentials.cc',0x1e9a71c],
 [0x736ee00,'sandbox/linux/services/credentials.cc',0x1e9a71c],
 [0xd92cc80,'sandbox/linux/services/credentials.cc',0x1e9a71c],
 [0xd92cd00,'sandbox/linux/services/credentials.cc',0x1e9a71c],
 [0xd92cd40,'sandbox/linux/services/credentials.cc',0x1e9a71c],
 [0xd92cd80,'sandbox/linux/services/credentials.cc',0x1e9a71c],
 [0xd935460,'sandbox/linux/suid/client/setuid_sandbox_host.cc',0x1e8c738],
 [0xd935680,'sandbox/linux/suid/client/setuid_sandbox_host.cc',0x1e8c738],
 [0x5d1b530,'sandbox/policy/linux/sandbox_linux.cc',0x1e86655],
 [0x5d1cb00,'sandbox/policy/linux/sandbox_linux.cc',0x1e86655],
 [0x5d1ce80,'sandbox/policy/linux/sandbox_linux.cc',0x1e86655],
 [0x5d1fc90,'sandbox/policy/linux/sandbox_linux.cc',0x1e86655],
 [0xd92d800,'sandbox/policy/linux/sandbox_linux.cc',0x1e86655],
 [0xd92d9a0,'sandbox/policy/linux/sandbox_linux.cc',0x1e86655],
 [0x4c7b510,'content/browser/zygote_host/zygote_host_impl_linux.cc',0x1e87190],
 [0x5c55d30,'content/browser/zygote_host/zygote_host_impl_linux.cc',0x1e87190],
 [0x736ebf0,'content/browser/zygote_host/zygote_host_impl_linux.cc',0x1e87190],
 [0x6892e50,'chrome/browser/safe_browsing/safe_browsing_service.cc',0x1ef253a],
];
const SRC='/home/void0x14/voidchrome/src';
for(const [fva,file,strAddr] of CANDS){
  const out=cp.execSync(`objdump -d --start-address=0x${fva.toString(16)} --stop-address=0x${(fva+0x120).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  // dosya string referansi + satir numarasi
  const lines=out.split('\n');
  let lineNo=null, hasFile=false;
  for(let i=0;i<lines.length;i++){
    const L=lines[i];
    if(L.includes('# '+strAddr.toString(16))) hasFile=true;
    const m=L.match(/mov\s+\$0x([0-9a-f]+),%ecx/);
    if(m && hasFile){ lineNo=parseInt(m[1],16); break; }
  }
  // kaynak satirini oku
  let srcLine='?';
  if(lineNo!==null){
    const p=SRC+'/'+file.replace(/\//g,'_');
    if(fs.existsSync(p)){
      const src=fs.readFileSync(p,'utf8').split('\n');
      srcLine=(src[lineNo-1]||'?').trim().slice(0,110);
    }
  }
  console.log(`0x${fva.toString(16)}  ${file}:${lineNo}`);
  console.log(`     ${srcLine}`);
}
