const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const SRC='/home/void0x14/voidchrome/src';

const CANDS=[0x6892e50,0xe867a50,0xe88cb70,0xe88df10,0x5d1cb00,0x52e3930,0x52e3b60,0x5d1ded0,0x5d1dfb0,0x736ee00,0xd92cc80,0xd92cd00,0xd92cd40,0xd92cd80,0xd935460,0xd935680,0x5d1b530,0x5d1ce80,0x5d1fc90,0xd92d800,0xd92d9a0];

for(const fva of CANDS){
  const out=cp.execSync(`objdump -d --start-address=0x${fva.toString(16)} --stop-address=0x${(fva+0x180).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7);
  // dosya-yolu string referansi olan lea'lar
  const leas=out.filter(L=>/lea .*# 1[0-9a-f]{6} </.test(L) && /rip/.test(L));
  let file=null, lineNo=null;
  for(const L of leas){
    const m=L.match(/#\s+([0-9a-f]+)\s+</);
    if(!m) continue;
    const addr=parseInt(m[1],16);
    if(addr<0x1e00000||addr>0x3300000) continue;
    let s=addr; while(s>0&&b[s-1]!==0)s--;
    const e=b.indexOf(0,s);
    const str=b.toString('latin1',s,e);
    if(str.includes('.cc')||str.includes('.h')){ file={path:str, strAddr:addr}; break; }
  }
  if(!file){ console.log(`0x${fva.toString(16)}  (dosya yolu bulunamadi)`); continue; }
  // satir numarasi: dosya string'ine en yakin "mov $imm,%e?x"
  const idx=out.findIndex(L=>L.includes('# '+file.strAddr.toString(16)));
  let best=null;
  for(let i=Math.max(0,idx-14);i<Math.min(out.length,idx+14);i++){
    const m=out[i].match(/mov\s+\$0x([0-9a-f]+),%(e[abcd]x|r[0-9]+d|esi|edi|ebp)/);
    if(m) best={line:parseInt(m[1],16), i};
  }
  let srcLine='?';
  if(best){
    const p=SRC+'/'+file.path.replace(/^(\.\.\/)+/,'').replace(/\//g,'_');
    if(fs.existsSync(p)){
      const lines=fs.readFileSync(p,'utf8').split('\n');
      srcLine=(lines[best.line-1]||'?').trim().slice(0,120);
    }
  }
  console.log(`0x${fva.toString(16)}  ${file.path.replace(/^(\.\.\/)+/,'')} :${best?best.line:'?'}`);
  console.log(`     ${srcLine}`);
}
