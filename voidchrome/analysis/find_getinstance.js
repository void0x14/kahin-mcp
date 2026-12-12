const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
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
function isFuncStart(off){
  const w=b.slice(off,off+10);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true;
  if(w[0]===0x55&&w[1]===0x48&&w[2]===0x89&&w[3]===0xe5) return true;
  if(w[0]===0x41&&[0x54,0x55,0x56,0x57].includes(w[1])) return true;
  if(w[0]===0x40&&[0x53,0x54,0x55,0x56,0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va,maxBack=0x20000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0;d<maxBack;d++){const o=off0-d;if(o<TEXT_OFF)break;
    if(isFuncStart(o)){const p=b[o-1];if(p===0xcc||p===0x0f||p===0x90||p===0xc3||p===undefined)return o;}}
  return -1;
}
function strAt(a,n){return b.toString('latin1',a,a+n).replace(/\0.*$/,'');}

console.log('=== ilgili switch/policy stringleri ===');
for(const a of [0x2800ce0,0x2800d10,0x2800d50,0x2800610,0x2800ba0,0x28013c0,0x28013a0]){
  console.log('  0x'+a.toString(16)+': "'+strAt(a,40)+'"');
}

for(const key of ['remote-debugging-pipe','remote-debugging-port','remote-allow-origins',
                  'devtools.remote_debugging.allowed','devtools.remote_debugging.user-enabled']){
  const as=findAll(key);
  console.log('\n=== "'+key+'" adresleri ===');
  for(const a of as){
    if(a>0x33d1b78) continue;
    const xs=xrefsTo(a);
    const funcs=new Set();
    for(const va of xs){const fo=findFuncStart(va);if(fo>=0)funcs.add(fo-TEXT_OFF+TEXT_VA);}
    console.log('  str@0x'+a.toString(16)+' xref='+xs.length);
    console.log('    fonklar: '+[...funcs].sort((x,y)=>x-y).map(f=>'0x'+f.toString(16)).join(' '));
    console.log('    xref adresleri: '+xs.map(v=>'0x'+v.toString(16)).join(' '));
  }
}
