const fs=require('fs');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
const b=fs.readFileSync(B);

// patches/*.json -> gecici binary
const PATCHDIR=ROOT+'/patches';
const out=Buffer.from(b);
let applied=0,rej=0;
for(const f of fs.readdirSync(PATCHDIR).filter(x=>x.endsWith('.json'))){
  const spec=JSON.parse(fs.readFileSync(PATCHDIR+'/'+f,'utf8'));
  for(const p of spec.patches){
    const cur=out.slice(p.offset,p.offset+p.original.length/2).toString('hex');
    if(cur!==p.original){ rej++; continue; }
    Buffer.from(p.replacement,'hex').copy(out,p.offset);
    applied++;
  }
}
console.log('uygulanan patch:',applied,'red:',rej);
const TMP='/tmp/opencode/vc_test';
fs.writeFileSync(TMP,out); fs.chmodSync(TMP,0o755);
console.log('yazildi:',TMP);

// calistir
const HOME2='/tmp/opencode/vc_home';
fs.rmSync(HOME2,{recursive:true,force:true});
fs.mkdirSync(HOME2+'/.config',{recursive:true});
const ud=HOME2+'/ud';
const {spawn}=require('child_process');
const child=spawn(TMP,['--user-data-dir='+ud,'--no-first-run','--no-default-browser-check'],{
  env:{...process.env,HOME:HOME2}, detached:true, stdio:'ignore'
});
child.unref();
console.log('baslatildi PID',child.pid);
setTimeout(()=>{
  const ps=cp.execSync(`ps -eo pid,args | grep '[/]tmp/opencode/vc_test' || true`).toString();
  console.log('\n=== SURECLER ===\n'+ps);
  const pids=ps.split('\n').filter(l=>l.includes('vc_test')).map(l=>l.trim().split(/\s+/)[0]);
  console.log('\n=== NAMESPACE KARSILASTIRMASI ===');
  const shellNs=fs.readlinkSync('/proc/self/ns/user');
  console.log('shell ns     :',shellNs);
  for(const p of pids){
    try{
      const u=fs.readlinkSync('/proc/'+p+'/ns/user');
      const c=fs.readlinkSync('/proc/'+p+'/ns/pid');
      const cmd=fs.readFileSync('/proc/'+p+'/cmdline','utf8').replace(/\0/g,' ').slice(0,80);
      console.log('  PID '+p+' user='+u+' pid='+c+(u===shellNs?'  <== SANDBOX YOK':'  <== AYRI (sandbox var)'));
    }catch(e){}
  }
  // ozel komutlar
  console.log('\n=== OZEL KOMUTLAR ===');
  for(const p of pids){
    try{
      const cmd=fs.readFileSync('/proc/'+p+'/cmdline','utf8').replace(/\0/g,' ');
      const m=cmd.match(/--type=(\S+)/);
      if(m) console.log('  PID '+p+' type='+m[1]+'  no-sandbox='+/no-sandbox/.test(cmd));
    }catch(e){}
  }
  process.exit(0);
},15000);
