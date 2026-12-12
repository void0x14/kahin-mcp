const fs=require('fs');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const BIN=process.argv[2]||ROOT+'/testbuild/chrome';
const LABEL=process.argv[3]||'PATCHLI';

const HOME2='/tmp/opencode/vc_final_'+Date.now();
fs.mkdirSync(HOME2+'/.config',{recursive:true});
const ud=HOME2+'/ud';
const {spawn}=require('child_process');
const child=spawn(BIN,['--user-data-dir='+ud,'--no-first-run','--no-default-browser-check'],
  {env:{...process.env,HOME:HOME2}, detached:true, stdio:'ignore'});
child.unref();
console.log('=== '+LABEL+' ===');
console.log('binary:',BIN);
console.log('PID:',child.pid);

// sayfa ac ki renderer process'leri dogalsin
setTimeout(()=>{
  // bir sayfa ac
  try{
    const args=['--user-data-dir='+ud,'--no-first-run'];
    // zaten calisiyor; yeni sekme acmak icin xdotool yerine chrome'u tekrar calistir (yeni sekme acar)
    spawn(BIN,args,{env:{...process.env,HOME:HOME2},detached:true,stdio:'ignore'}).unref();
  }catch(e){}
},4000);

setTimeout(()=>{
  const shellNs=fs.readlinkSync('/proc/self/ns/user');
  const pids=fs.readdirSync('/proc').filter(p=>/^\d+$/.test(p));
  const rows=[];
  for(const p of pids){
    let cmd;
    try{ cmd=fs.readFileSync('/proc/'+p+'/cmdline','utf8').replace(/\0/g,' '); }catch(e){continue;}
    if(!cmd.includes(BIN)) continue;
    let u;
    try{ u=fs.readlinkSync('/proc/'+p+'/ns/user'); }catch(e){continue;}
    const type=(cmd.match(/--type=(\S+)/)||[,'(browser)'])[1];
    rows.push({p,type,u,same:u===shellNs,noSandbox:/no-sandbox/.test(cmd)});
  }
  const sb=rows.filter(r=>!r.same).length, nsb=rows.filter(r=>r.same).length;
  console.log('\n  shell ns:',shellNs);
  console.log('\n  PID         type            ns              durum');
  rows.forEach(r=>console.log('  '+r.p.padEnd(12)+r.type.padEnd(15)+r.u.padEnd(26)+(r.same?'SANDBOX YOK':'AYRI (SANDBOX VAR)')));
  console.log('\n  SONUC: '+nsb+' process sandbox\'siz, '+sb+' process sandbox\'li');
  console.log('  --no-sandbox bayragi kullanan process: '+rows.filter(r=>r.noSandbox).length);
  console.log('  Toplam Chrome process: '+rows.length);
  // temizlik
  rows.forEach(r=>{try{process.kill(r.p,'SIGKILL');}catch(e){}});
  process.exit(0);
},20000);
