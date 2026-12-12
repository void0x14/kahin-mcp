const fs=require('fs');
const {execFileSync,spawn}=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const SRC=ROOT+'/bin/chrome';
const BIN=ROOT+'/testbuild/chrome';

function killBin(){
  try{ execFileSync('bash',['-c','ps -eo pid,args | grep "'+BIN+'" | grep -v grep | cut -d" " -f1 | while read p; do kill -9 $p 2>/dev/null; done']); }catch(e){}
}
function build(sets){
  const out=Buffer.from(fs.readFileSync(SRC));
  const applied=[];
  for(const s of sets){
    const f=ROOT+'/patches/'+s+'.json';
    if(!fs.existsSync(f)) continue;
    const spec=JSON.parse(fs.readFileSync(f,'utf8'));
    for(const p of spec.patches){
      const cur=out.slice(p.offset,p.offset+p.original.length/2).toString('hex');
      if(cur!==p.original){ applied.push(s+'/'+p.offset_hex+' ESKISIYOR (bulunan='+cur+' beklenen='+p.original+')'); continue; }
      Buffer.from(p.replacement,'hex').copy(out,p.offset);
      applied.push(s+'/'+p.offset_hex+' OK');
    }
  }
  fs.writeFileSync(BIN,out); fs.chmodSync(BIN,0o755);
  return applied;
}
function run(){
  killBin();
  const H='/tmp/opencode/dbg_'+Date.now();
  fs.mkdirSync(H+'/.config',{recursive:true});
  const log=fs.openSync(H+'/log','w');
  const c=spawn(BIN,['--user-data-dir='+H+'/ud','--no-first-run','--no-default-browser-check'],
    {env:{...process.env,HOME:H},detached:true,stdio:['ignore',log,log]});
  c.unref();
  execFileSync('sleep',['10']);
  let out='';
  try{ out=execFileSync('bash',['-c','ps -eo pid,args | grep "'+BIN+'" | grep -v grep'],{maxBuffer:1<<24}).toString(); }catch(e){}
  const shellNs=fs.readlinkSync('/proc/self/ns/user');
  const rows=[];
  for(const line of out.split('\n')){
    if(!line.trim()) continue;
    const pid=line.trim().split(/\s+/)[0];
    let u; try{ u=fs.readlinkSync('/proc/'+pid+'/ns/user'); }catch(e){continue;}
    const rest=line.trim();
    const type=(rest.match(/--type=(\S+)/)||[,'(browser)'])[1];
    rows.push({pid,type,u,same:u===shellNs});
  }
  let logTxt='';
  try{ logTxt=fs.readFileSync(H+'/log','utf8').split('\n').slice(0,6).join('\n'); }catch(e){}
  killBin();
  try{ fs.rmSync(H,{recursive:true,force:true}); }catch(e){}
  return {rows,logTxt};
}

const sets=['sandbox','update','security','rebrand'];
const ap=build(sets);
console.log('=== PATCH UYGULAMA DURUMU ===');
ap.forEach(a=>console.log('  '+a));
const r=run();
console.log('\n=== CALISMA ===');
console.log('  process sayisi:',r.rows.length);
const sb=r.rows.filter(x=>!x.same), nsb=r.rows.filter(x=>x.same);
console.log('  SANDBOX VAR :',sb.length, sb.map(x=>x.type).join(','));
console.log('  SANDBOX YOK :',nsb.length, nsb.map(x=>x.type).join(','));
console.log('\n  LOG:\n'+r.logTxt.split('\n').map(l=>'    '+l).join('\n'));
