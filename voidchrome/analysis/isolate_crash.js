const fs=require('fs');
const {execFileSync,spawn}=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const SRC=ROOT+'/bin/chrome';
const BIN=ROOT+'/testbuild/chrome';
function killBin(){ try{ execFileSync('bash',['-c','ps -eo pid,args | grep "'+BIN+'" | grep -v grep | cut -d" " -f1 | while read p; do kill -9 $p 2>/dev/null; done']); }catch(e){} }
function build(sets){
  const out=Buffer.from(fs.readFileSync(SRC));
  for(const s of sets){
    const f=ROOT+'/patches/'+s+'.json'; if(!fs.existsSync(f)) continue;
    for(const p of JSON.parse(fs.readFileSync(f,'utf8')).patches){
      if(out.slice(p.offset,p.offset+p.original.length/2).toString('hex')!==p.original) continue;
      Buffer.from(p.replacement,'hex').copy(out,p.offset);
    }
  }
  fs.writeFileSync(BIN,out); fs.chmodSync(BIN,0o755);
}
function run(){
  killBin();
  const H='/tmp/opencode/dbg2_'+Date.now(); fs.mkdirSync(H+'/.config',{recursive:true});
  const log=fs.openSync(H+'/log','w');
  const c=spawn(BIN,['--user-data-dir='+H+'/ud','--no-first-run','--no-default-browser-check'],
    {env:{...process.env,HOME:H},detached:true,stdio:['ignore',log,log]});
  c.unref();
  execFileSync('sleep',['9']);
  let n=0;
  try{ n=parseInt(execFileSync('bash',['-c','ps -eo args | grep -c "'+BIN+'" || true']).toString().trim()); }catch(e){}
  const exit=c.exitCode;
  let logTxt='';
  try{ logTxt=fs.readFileSync(H+'/log','utf8'); }catch(e){}
  killBin();
  try{ fs.rmSync(H,{recursive:true,force:true}); }catch(e){}
  return {n,logTxt};
}
// her seti tek tek VE kademeli test et
const T=[
 ['sandbox'],
 ['sandbox','update'],
 ['sandbox','update','security'],
 ['sandbox','update','security','rebrand']
];
for(const sets of T){
  build(sets);
  const r=run();
  const crashed = r.n<=1;
  const err=r.logTxt.split('\n').filter(l=>l.includes('ERROR')||l.includes('FATAL')||l.includes('Check failed')||l.includes('Segmentation')).slice(0,3).join(' | ');
  console.log('['+sets.join('+').padEnd(38)+'] process='+String(r.n).padEnd(3)+(crashed?'CRASH':'OK   ')+'  '+err.slice(0,150));
}
