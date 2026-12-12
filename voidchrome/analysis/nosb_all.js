const fs=require('fs');
const cp=require('child_process');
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

// "no-sandbox" string'inin TUM kullanim yerleri
const STR=findAll('no-sandbox').filter(o=>o<0x33d1b78);
console.log('=== "no-sandbox" string adresleri ===');
STR.forEach(a=>{
  const xs=xrefsTo(a);
  console.log('  0x'+a.toString(16)+' xref='+xs.length+'  '+(xs.slice(0,8).map(v=>'0x'+v.toString(16)).join(' ')));
});
console.log();
// Her xref icin: cagridan sonra "test al,al; jne" (HasSwitch sonucu) var mi?
// Eger varsa: HasSwitch("no-sandbox") sonucu AL=1'e zorlanir.
console.log('=== Her no-sandbox xref: cagri + sonraki branch analizi ===');
const targets=new Set();
for(const a of STR) for(const va of xrefsTo(a)) targets.add(va);
for(const va of [...targets].sort((x,y)=>x-y)){
  const o=va-TEXT_VA+TEXT_OFF;
  const after=b.slice(o,o+26);
  const h=after.toString('hex').match(/../g).join(' ');
  console.log('  VA 0x'+va.toString(16).padEnd(9)+' '+h);
}
