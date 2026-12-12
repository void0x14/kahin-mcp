const fs=require('fs');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const HOME2='/tmp/opencode/vc_home3';
fs.rmSync(HOME2,{recursive:true,force:true});
fs.mkdirSync(HOME2+'/.config',{recursive:true});
const ud=HOME2+'/ud';

const BIN=process.argv[2]||ROOT+'/testbuild/chrome';
console.log('TEST EDILEN BINARY:',BIN);
const {spawn}=require('child_process');
const child=spawn(BIN,['--user-data-dir='+ud,'--no-first-run','--no-default-browser-check'],{
  env:{...process.env,HOME:HOME2}, detached:true, stdio:'ignore'
});
child.unref();
console.log('PID',child.pid);
setTimeout(()=>{
  const shellNs=fs.readlinkSync('/proc/self/ns/user');
  const shellPid=fs.readlinkSync('/proc/self/ns/pid');
  console.log('\n=== REFERANS ===');
  console.log('  shell  user:',shellNs,' pid:',shellPid);
  console.log('\n=== CHROME SURECLERI ===');
  const pids=fs.readdirSync('/proc').filter(p=>/^\d+$/.test(p));
  let sandboxed=0, unsandboxed=0;
  for(const p of pids){
    let cmd;
    try{ cmd=fs.readFileSync('/proc/'+p+'/cmdline','utf8').replace(/\0/g,' '); }catch(e){continue;}
    if(!cmd.includes(BIN)) continue;
    let u,pd;
    try{ u=fs.readlinkSync('/proc/'+p+'/ns/user'); pd=fs.readlinkSync('/proc/'+p+'/ns/pid'); }catch(e){continue;}
    const type=(cmd.match(/--type=(\S+)/)||[,'(browser)'])[1];
    const same = u===shellNs;
    if(same) unsandboxed++; else sandboxed++;
    console.log('  PID '+String(p).padEnd(9)+' type='+String(type).padEnd(12)+' user='+u+' pid='+pd+(same?'  <== SANDBOX YOK':'  <== AYRI (SANDBOX VAR)'));
  }
  console.log('\n  SONUC: '+unsandboxed+' process shell ile AYRI namespace (sandbox YOK), '+sandboxed+' process AYRI namespace (sandbox VAR)');
  console.log('\n=== NO-SANDBOX BAYRAGI ===');
  for(const p of pids){
    try{
      const cmd=fs.readFileSync('/proc/'+p+'/cmdline','utf8').replace(/\0/g,' ');
      if(cmd.includes(BIN)) console.log('  PID '+p+' no-sandbox='+(/no-sandbox/.test(cmd))+'  '+(cmd.match(/--type=\S+/)||[''])[0]);
    }catch(e){}
  }
  process.exit(0);
},16000);
