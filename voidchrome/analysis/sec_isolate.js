const fs=require('fs');
const {execFileSync,spawn}=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const SRC=ROOT+'/bin/chrome';
const BIN=ROOT+'/testbuild/chrome';
function killBin(){ try{ execFileSync('bash',['-c','ps -eo pid,args | grep "'+BIN+'" | grep -v grep | cut -d" " -f1 | while read p; do kill -9 $p 2>/dev/null; done']); }catch(e){} }
function build(extraPatches){   // [{offset,replacement}] ek patchler
  const out=Buffer.from(fs.readFileSync(SRC));
  for(const s of ['sandbox','update']){
    const f=ROOT+'/patches/'+s+'.json';
    for(const p of JSON.parse(fs.readFileSync(f,'utf8')).patches){
      if(out.slice(p.offset,p.offset+p.original.length/2).toString('hex')!==p.original) continue;
      Buffer.from(p.replacement,'hex').copy(out,p.offset);
    }
  }
  for(const p of extraPatches){
    if(out.slice(p.offset,p.offset+p.original.length/2).toString('hex')!==p.original) continue;
    Buffer.from(p.replacement,'hex').copy(out,p.offset);
  }
  fs.writeFileSync(BIN,out); fs.chmodSync(BIN,0o755);
}
function run(){
  killBin();
  const H='/tmp/opencode/dbg3_'+Date.now(); fs.mkdirSync(H+'/.config',{recursive:true});
  const log=fs.openSync(H+'/log','w');
  const c=spawn(BIN,['--user-data-dir='+H+'/ud','--no-first-run','--no-default-browser-check'],
    {env:{...process.env,HOME:H},detached:true,stdio:['ignore',log,log]});
  c.unref();
  execFileSync('sleep',['9']);
  let out='';
  try{ out=execFileSync('bash',['-c','ps -eo pid,args | grep "'+BIN+'" | grep -v grep'],{maxBuffer:1<<24}).toString(); }catch(e){}
  const shellNs=fs.readlinkSync('/proc/self/ns/user');
  let sb=0,nsb=0;
  for(const line of out.split('\n')){
    if(!line.trim()) continue;
    const pid=line.trim().split(/\s+/)[0];
    let u; try{ u=fs.readlinkSync('/proc/'+pid+'/ns/user'); }catch(e){continue;}
    if(u===shellNs) nsb++; else sb++;
  }
  let logTxt=''; try{ logTxt=fs.readFileSync(H+'/log','utf8'); }catch(e){}
  killBin(); try{ fs.rmSync(H,{recursive:true,force:true}); }catch(e){}
  return {sb,nsb,logTxt};
}
const SEC=JSON.parse(fs.readFileSync(ROOT+'/patches/security.json','utf8')).patches;
console.log('=== security patchlerini tek tek test et (sandbox+update baz) ===');
for(let i=0;i<SEC.length;i++){
  const p=SEC[i];
  build([{offset:p.offset,original:p.original,replacement:p.replacement}]);
  const r=run();
  const ok=r.nsb>0||r.sb>0;
  console.log('  ['+p.offset_hex+'] '+p.why.slice(0,44));
  console.log('      process='+(r.sb+r.nsb)+'  sb='+r.sb+' nsb='+r.nsb+'  -> '+(ok?'YASAYOR':'CRASH'));
  if(!ok){
    const err=r.logTxt.split('\n').filter(l=>/FATAL|Check failed|Segmentation|received signal|Illegal/.test(l)).slice(0,3);
    err.forEach(l=>console.log('      '+l.slice(0,160)));
  }
}
