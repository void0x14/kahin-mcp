const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const PATCH=process.argv[2];
if(!PATCH){ console.error('kullanim: node verify_patch.js <patch.json>'); process.exit(1); }

const spec=JSON.parse(fs.readFileSync(PATCH,'utf8'));
const orig=fs.readFileSync(spec.target||B);
const out=Buffer.from(orig);

console.log('=== PATCH DOGRULAMA:',PATCH,'===');
console.log('agent:',spec.agent,'| patch sayisi:',spec.patches.length);

let ok=0, bad=0, skip=0;
const applied=[];
for(const p of spec.patches){
  const o=p.offset;
  if(typeof o!=='number'||o<0||o+p.original.length/2>out.length){ console.log('  REDDEDILIR (offset gecersiz):',p.offset_hex); bad++; continue; }
  const cur=out.slice(o,o+p.original.length/2).toString('hex');
  if(cur!==p.original){
    console.log('  REDDEDILIR (byte uyusmadi):',p.offset_hex,'beklenen',p.original,'bulunan',cur);
    bad++; continue;
  }
  if(p.original.length!==p.replacement.length){
    console.log('  REDDEDILIR (uzunluk degisti):',p.offset_hex,p.original.length,'->',p.replacement.length);
    bad++; continue;
  }
  Buffer.from(p.replacement,'hex').copy(out,o);
  applied.push(p); ok++;
}
console.log('  UYGULANDI:',ok,' REDDEDILDI:',bad);

// ELF butunlugu
console.log('\n=== ELF BUTUNLUK ===');
const hdr=cp.execSync(`readelf -h ${B}`).toString();
const h1=hdr.match(/Entry point address:\s+(0x[0-9a-f]+)/);
console.log('  Entry point:',h1?h1[1]:'?');
const sec1=cp.execSync(`readelf -SW ${B} | grep -c '^  \\['`).toString().trim();
console.log('  section sayisi:',sec1);
console.log('  dosya boyutu ayni mi:',orig.length===out.length, orig.length, out.length);

// smoke test
const TMP='/tmp/opencode/verify_'+Date.now()+'.chrome';
fs.writeFileSync(TMP,out); fs.chmodSync(TMP,0o755);
try{
  const r=cp.execSync(`cd /home/void0x14/voidchrome/chrome-tree && ${TMP} --version 2>&1 | head -2`,{timeout:30000}).toString().trim();
  console.log('  --version:',r);
}catch(e){ console.log('  --version HATA:',String(e.message).slice(0,120)); }

// sonuc dosyasi
if(applied.length){
  const res=JSON.stringify(spec,null,1).replace(/\n {4}\]/,'\n    ]');
  fs.writeFileSync('/tmp/opencode/verify_result.json',JSON.stringify({patch:PATCH,ok,bad,applied:applied.length},null,1));
}
console.log('\nSONUC: '+ok+' uygulandi, '+bad+' reddedildi');
fs.unlinkSync(TMP);
