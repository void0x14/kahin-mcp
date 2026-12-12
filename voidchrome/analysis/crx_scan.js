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
// extension dogrulama hata MESAJLARI (kaynak yolu degil, gercek mesaj)
const MSGS=[
 'CRX_INVALID_SIGNATURE','Extension is corrupted','Signature verification failed',
 'Cannot load extension','not a valid CRX','Manifest is invalid',
 'Extension has been corrupted','CRX_HASH_MISMATCH','CRX_FILE_OPEN_ERROR',
 'Extension is not signed','install_verifier',
 'Extension verification failed','Failed to load extension',
 'InstallVerifier','Unpacked extensions are not supported',
 'CRX_INVALID_PROOF','CRX_NO_SIGNATURE',
];
console.log('=== EXTENSION DOGRULAMA MESAJLARI ===');
for(const m of MSGS){
  const addrs=findAll(m);
  for(const a of addrs){
    const xs=xrefsTo(a);
    if(xs.length===0) continue;
    const ctx=b.toString('latin1',Math.max(0,a-40),a+m.length+40).replace(/[^\x20-\x7e]/g,'.');
    console.log('  "'+m+'" @0x'+a.toString(16)+' xref='+xs.length);
    console.log('     ctx: '+ctx);
  }
}
