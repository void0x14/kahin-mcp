const fs=require('fs');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const BIN=process.argv[2]||ROOT+'/testbuild/chrome';
const LABEL=process.argv[3]||'PATCHLI';
const TAG='/tmp/opencode/vcfin_'+Date.now();

const HOME2=TAG+'_home';
fs.mkdirSync(HOME2+'/.config',{recursive:true});
const ud=HOME2+'/ud';
const {spawn}=require('child_process');
const child=spawn(BIN,['--user-data-dir='+ud,'--no-first-run','--no-default-browser-check'],
  {env:{...process.env,HOME:HOME2}, detached:true, stdio:'ignore'});
child.unref();
console.log('=== '+LABEL+' ===');
console.log('binary:',BIN,'PID:',child.pid);

setTimeout(()=>{
  const shellNs=fs.readlinkSync('/proc/self/ns/user');
  const out=cp.execSync('ps -eo pid,args',{maxBuffer:1<<26}).toString();
  const rows=[];
  for(const line of out.split('\n')){
    if(!line.includes(BIN)) continue;
    const m=line.trim().match(/^(\d+)\s+(.*)$/);
    if(!m) continue;
    const pid=m[1], cmd=m[2];
    if(cmd.includes('ps -eo')) continue;
    let u;
    try{ u=fs.readlinkSync('/proc/'+pid+'/ns/user'); }catch(e){continue;}
    const type=(cmd.match(/--type=(\S+)/)||[,'(browser)'])[1];
    rows.push({pid,type,u,same:u===shellNs,noSandbox:/no-sandbox/.test(cmd)});
  }
  const sb=rows.filter(r=>!r.same).length, nsb=rows.filter(r=>r.same).length;
  console.log('\n  shell ns:',shellNs);
  console.log('\n  PID         type            ns               durum');
  rows.forEach(r=>console.log('  '+r.pid.padEnd(12)+r.type.padEnd(15)+r.u.padEnd(26)+(r.same?'SANDBOX YOK':'AYRI (SANDBOX VAR)')));
  console.log('\n  SONUC: '+nsb+' process sandbox\'siz, '+sb+' process sandbox\'li');
  console.log('  --no-sandbox bayragi: '+rows.filter(r=>r.noSandbox).length+' process');
  console.log('  Toplam: '+rows.length+' Chrome process');
  fs.writeFileSync('/tmp/opencode/last_rows.json',JSON.stringify(rows.map(r=>r.pid)));
  process.exit(0);
},22000);
