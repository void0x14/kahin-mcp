const fs=require('fs');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
function findAll(s){const o=[];let i=0;const n=Buffer.from(s,'latin1');while(true){i=b.indexOf(n,i);if(i<0)break;o.push(i);i++;}return o;}
function xrefsTo(a){
  const h=[];
  for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-10;off++){
    let p=off; if(b[p]>=0x40&&b[p]<=0x4f)p++;
    const op=b[p],m=b[p+1];
    if(m===undefined||(m&0xc7)!==0x05)continue;
    const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
    if(!ok)continue;
    const len=(p+2+4)-off,va=off-TEXT_OFF+TEXT_VA;
    if(va+len+b.readInt32LE(p+2)===a) h.push(va);
  }
  return h;
}
// base::Feature adlari "DevToolsAcceptDebuggingConnections" olarak saklanir
for(const name of ['DevToolsAcceptDebuggingConnections','AcceptDebuggingConnections',
 'kDevToolsAcceptDebuggingConnections','DevToolsSharedProcessInfobar']){
  const as=findAll(name);
  console.log('"'+name+'" -> '+(as.length?as.map(a=>'0x'+a.toString(16)).join(' '):'YOK'));
  for(const a of as){
    if(a>0x33d1b78) continue;
    const ctx=b.toString('latin1',Math.max(0,a-40),a+name.length+40).replace(/[^\x20-\x7e]/g,'.');
    console.log('   ctx: '+ctx);
  }
}
