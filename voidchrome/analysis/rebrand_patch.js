const fs=require('fs');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
const b=fs.readFileSync(B);

// Orijinal: "Google Chrome" = 13 bayt, null terminator +13'te.
// Yeni isim de 13 bayt olmali (strlen ayni, null terminator ayni yerde).
const NAME='Void0x14 OS X';   // Buffer.len = 13
const NB=Buffer.from(NAME,'latin1');
if(NB.length!==13){ console.error('ISIM UZUNLUGU '+NB.length+' != 13'); process.exit(1); }

function findAll(s){
  const out=[]; let i=0; const n=Buffer.from(s,'latin1');
  while(true){ i=b.indexOf(n,i); if(i<0) break; out.push(i); i++; }
  return out;
}

const hits=findAll('Google Chrome');
console.log('=== "Google Chrome" '+hits.length+' olay ===');
const P=[];
for(const off of hits){
  const nullAt=b[off+13]===0;
  const ctx=b.toString('latin1',off-14,off+26).replace(/[^\x20-\x7e]/g,'.');
  console.log('  off 0x'+off.toString(16)+'  null@13='+nullAt+'  '+ctx);
  if(!nullAt) continue;
  const orig=b.slice(off,off+13);
  P.push({
    off:off,
    orig:orig.toString('hex'),
    repl:NB.toString('hex'),
    va:'0x'+off.toString(16),
    why:'Rebrand: "Google Chrome" (13 karakter) -> "'+NAME+'" (13 karakter). Null terminator +13 byte\'te kalir, strlen degismez.'
  });
}
fs.writeFileSync(ROOT+'/patches/rebrand.json',JSON.stringify({
  agent:'rebrand', target:B,
  patches:P.map(function(p){
    return {
      offset:p.off, offset_hex:'0x'+p.off.toString(16),
      original:p.orig, replacement:p.repl, va:p.va,
      why:p.why, evidence:'indexOf + null@13 dogrulamasi', confidence:'measured'
    };
  })
},null,1));
console.log('\npatches/rebrand.json:',P.length,'patch');
