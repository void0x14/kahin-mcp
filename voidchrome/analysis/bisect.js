const fs=require('fs');
const {execFileSync,spawn}=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const SRC=ROOT+'/bin/chrome';
const BIN=ROOT+'/testbuild/chrome';

function build(sets){
  const out=Buffer.from(fs.readFileSync(SRC));
  for(const s of sets){
    const f=ROOT+'/patches/'+s+'.json';
    if(!fs.existsSync(f)) continue;
    const spec=JSON.parse(fs.readFileSync(f,'utf8'));
    for(const p of spec.patches){
      if(out.slice(p.offset,p.offset+p.original.length/2).toString('hex')!==p.original) continue;
      Buffer.from(p.replacement,'hex').copy(out,p.offset);
    }
  }
  fs.writeFileSync(BIN,out); fs.chmodSync(BIN,0o755);
}
function killBin(){
  try{
    execFileSync('bash',['-c',
      'ps -eo pid,args | grep "'+BIN+'" | grep -v grep | cut -d" " -f1 | while read p; do kill -9 $p 2>/dev/null; done']);
  }catch(e){}
}
function measure(){
  killBin();
  const H='/tmp/opencode/bs_'+Date.now();
  fs.mkdirSync(H+'/.config',{recursive:true});
  const c=spawn(BIN,['--user-data-dir='+H+'/ud','--no-first-run','--no-default-browser-check'],
    {env:{...process.env,HOME:H},detached:true,stdio:'ignore'});
  c.unref();
  execFileSync('sleep',['11']);
  let out='';
  try{ out=execFileSync('bash',['-c','ps -eo pid,args | grep "'+BIN+'" | grep -v grep'],{maxBuffer:1<<24}).toString(); }
  catch(e){ out=''; }
  const shellNs=fs.readlinkSync('/proc/self/ns/user');
  let sb=0,nsb=0,total=0;
  for(const line of out.split('\n')){
    if(!line.trim()) continue;
    const pid=line.trim().split(/\s+/)[0];
    let u; try{ u=fs.readlinkSync('/proc/'+pid+'/ns/user'); }catch(e){continue;}
    total++; if(u===shellNs) nsb++; else sb++;
  }
  killBin();
  try{ fs.rmSync(H,{recursive:true,force:true}); }catch(e){}
  return {sb,nsb,total};
}

const combos=[
  ['sandbox'],
  ['update'],
  ['security'],
  ['rebrand'],
  ['sandbox','update'],
  ['sandbox','update','security','rebrand']
];
for(const c of combos){
  build(c);
  const m=measure();
  const verdict=(m.sb===0)?'SANDBOX YOK OK':'SANDBOX VAR FAIL';
  console.log('  ['+c.join('+').padEnd(40)+'] sb='+String(m.sb).padEnd(3)+' nsb='+String(m.nsb).padEnd(3)+' total='+String(m.total).padEnd(3)+' -> '+verdict);
}
