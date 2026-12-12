const fs=require('fs');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;

// Feature adlari .rodata'da bir TABLO halinde saklanir (base::Feature kFeatureInfo).
// Her kayit: {name_ptr(8), ...}
// Feature adinin adresi: 0x1b9a944
const NAME_ADDR=0x1b9a944;
// .data.rel.ro icinde 8-bayt pointer olarak ara
const DRRO_OFF=0x117676c0, DRRO_END=0x117676c0+0xc34940;
const DATA_OFF=0x1239d000, DATA_END=0x1239d000+0x382d2c;
const pat=Buffer.alloc(8); pat.writeBigUInt64LE(BigInt(NAME_ADDR));
console.log('=== "DevToolsAcceptDebuggingConnections" pointer tablosu ===');
for(const [nm,off,end] of [['DRRO',DRRO_OFF,DRRO_END],['DATA',DATA_OFF,DATA_END]]){
  let i=off; const hits=[];
  while(true){ i=b.indexOf(pat,i); if(i<0||i>=end)break; hits.push(i); i++; }
  console.log('  '+nm+': '+hits.map(h=>'0x'+h.toString(16)).join(' '));
}
console.log();
// FeatureInfo yapisi: base::FeatureInfo { const char* name; base::FeatureFlags flags; ... }
// Feature'ler FeatureList'te constexpr dizi olarak durur, .data.rel.ro'da
// FeatureInfo* pointer'lari olur. Bu yuzden isim pointer'i degil,
// FeatureInfo* pointer'i var. FeatureInfo icindeki ilk alan name.
console.log('=== FeatureInfo tablosu: isim pointer\'i olan kayitlar ===');
for(const [nm,off,end] of [['DRRO',DRRO_OFF,DRRO_END],['DATA',DATA_OFF,DATA_END]]){
  let i=off; let n=0;
  while(n<40){
    const v=b.readBigUInt64LE(i);
    if(v>0x100000 && v<0x3300000){
      const p=Number(v);
      // p'ye bak: bir FeatureInfo olabilir -> onceki alanlar
      if(p+16<b.length){
        const s1=b.toString('latin1',p,p+40).split('\0')[0];
        if(s1.length>3 && /^k?[A-Za-z]/.test(s1)) console.log('  '+nm+' @0x'+i.toString(16)+' -> 0x'+p.toString(16)+' : '+JSON.stringify(s1.slice(0,50)));
        n++;
      }
    }
    i+=8;
  }
}
