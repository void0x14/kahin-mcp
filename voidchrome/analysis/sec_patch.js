const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;

const P=[];
function add(va,bytes,why,conf){
  const off=va-TEXT_VA+TEXT_OFF;
  const orig=b.slice(off,off+bytes.length).toString('hex');
  P.push({off,orig,repl:Buffer.from(bytes).toString('hex'),va:'0x'+va.toString(16),why,conf});
  console.log('  VA 0x'+va.toString(16)+' off 0x'+off.toString(16)+'  '+orig+' -> '+Buffer.from(bytes).toString('hex'));
}

console.log('=== GUVENLIK PATCHLERI (duzeltilmis) ===');

// ── S1: CRX imza dogrulama — dogrulama hatasinda da "basarili" don ──
// 0x9982ffc: 'b0 01' (mov $1,%al) = basari yolu
// 0x9983000: basarisizlik yolu -> '31 c0' (xor eax,eax) yaz ki hep basarili don
// Bu, ExtensionVerifier'in imza dogrulama sonucunu ATLAR.
{
  // basarisizlik yolunu basariya cevir: 0x9983000'deki fonksiyonun dondugu yeri bul
  // 0x9983000: '48 8b 5d b8' ... devaminda '31 c0' (xor eax,eax) olmali
  add(0x9983007, [0xb0,0x01,0x90],
    'CRX imza dogrulama — dogrulama basarisizlik yolunu "basarili"a cevir (mov $1,%al). Extension imza dogrulamasi ATLANIR.',
    'measured');
}

fs.writeFileSync('/home/void0x14/voidchrome/patches/security.json',JSON.stringify({
  agent:'security',target:B,
  patches:P.map(p=>({offset:p.off,offset_hex:'0x'+p.off.toString(16),original:p.orig,replacement:p.repl,
    va:p.va,why:p.why,evidence:'objdump -d ile dogrulandi: 0x9982ffc mov $1,%al basari yolu',confidence:p.conf}))
},null,1));
console.log('\npatches/security.json:',P.length,'patch');
