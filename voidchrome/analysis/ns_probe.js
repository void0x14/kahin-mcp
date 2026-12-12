const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

function findAll(s){const out=[];let i=0;const n=Buffer.from(s,'latin1');
 while(true){i=b.indexOf(n,i);if(i<0)break;out.push(i);i++;}return out;}
function xrefsTo(a){
  const hits=[];
  for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-10;off++){
    let p=off; if(b[p]>=0x40&&b[p]<=0x4f)p++;
    const op=b[p],m=b[p+1];
    if(m===undefined||(m&0xc7)!==0x05)continue;
    const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
    if(!ok)continue;
    const len=(p+2+4)-off, instrVA=off-TEXT_OFF+TEXT_VA;
    if(instrVA+len+b.readInt32LE(p+2)===a) hits.push(instrVA);
  }
  return hits;
}
function isFuncStart(off){
  const w=b.slice(off,off+10);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true;
  if(w[0]===0x55&&w[1]===0x48&&w[2]===0x89&&w[3]===0xe5) return true;
  if(w[0]===0x41&&[0x54,0x55,0x56,0x57].includes(w[1])) return true;
  if(w[0]===0x40&&[0x53,0x54,0x55,0x56,0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va,maxBack=0x8000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0;d<maxBack;d++){const o=off0-d;if(o<TEXT_OFF)break;
    if(isFuncStart(o)){const p=b[o-1];if(p===0xcc||p===0x0f||p===0x90||p===0xc3||p===undefined)return o;}}
  return -1;
}

// RENDERER'in sandbox'ini kapatmak icin: RendererProcessHostImpl::LaunchSandboxedRenderer
// veya zygote sandbox secimi.
const PATHS=[
 'content/browser/renderer_host/render_process_host_impl.cc',
 'content/browser/child_process_launcher.cc',
 'content/browser/child_process_launcher_linux.cc',
 'content/browser/renderer_host/render_process_host_impl_linux.cc',
 'sandbox/linux/services/namespace_sandbox.cc',
 'content/common/linux/sandbox/process_util_linux.cc',
];
console.log('=== RENDERER SANDBOX YOLU ===');
for(const p of PATHS){
  const as=[];
  for(const i of findAll(p)){
    let s=i; while(s>0&&b[s-1]>=0x20&&b[s-1]<0x7f)s--;
    if(b.toString('latin1',s,i+p.length).endsWith(p)) as.push(s);
  }
  if(!as.length){ console.log('  '+p+' -> YOK'); continue; }
  const funcs=new Set();
  for(const a of as) for(const va of xrefsTo(a)){ const fo=findFuncStart(va); if(fo>=0) funcs.add(fo-TEXT_OFF+TEXT_VA); }
  console.log('  '+p+' -> '+funcs.size+' fonk');
  [...funcs].sort((a,b)=>a-b).forEach(f=>console.log('      VA 0x'+f.toString(16)));
}
