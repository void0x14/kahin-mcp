const fs=require('fs');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const SRC=ROOT+'/bin/chrome';
const PATCHDIR=ROOT+'/patches';

// Ana binary koruması
const MAIN='/opt/google/chrome/chrome';
const baselineHash=fs.readFileSync(ROOT+'/analysis/MAIN_BINARY_BASELINE.sha256','utf8').trim().split(/\s+/)[0];
const actualHash=cp.execSync('sha256sum '+MAIN).toString().trim().split(/\s+/)[0];
if(actualHash!==baselineHash){
  console.error('!!! ANA BINARY DEGISMIS — DURDURULUYOR');
  console.error('  beklenen:',baselineHash);
  console.error('  bulunan :',actualHash);
  process.exit(1);
}
console.log('✓ Ana binary dokunulmamış:',actualHash);

const base=fs.readFileSync(SRC);
const out=Buffer.from(base);
const applied=[], conflicts=[], rejected=[];

// patch dosyalarini topla (sirali: once sandbox, sonra digerleri)
const files=fs.existsSync(PATCHDIR)?fs.readdirSync(PATCHDIR).filter(f=>f.endsWith('.json')).sort():[];
console.log('\nPatch dosyaları:',files.join(', ')||'(yok)');

for(const f of files){
  let spec;
  try{ spec=JSON.parse(fs.readFileSync(PATCHDIR+'/'+f,'utf8')); }
  catch(e){ console.log('  '+f+': JSON HATASI '+e.message); continue; }
  const pl=spec.patches||[];
  let ok=0,conf=0,rej=0;
  for(const p of pl){
    const o=p.offset;
    if(typeof o!=='number'||o<0||o+p.original.length/2>out.length){ rej++; continue; }
    const cur=out.slice(o,o+p.original.length/2).toString('hex');
    if(cur!==p.original){
      // ayni patch daha once uygulanmissa ve hedef zaten yeni ise -> idempotent, atla
      if(out.slice(o,o+p.replacement.length/2).toString('hex')===p.replacement){ ok++; continue; }
      conflicts.push({file:f,offset:p.offset_hex,expected:p.original,found:cur,why:p.why});
      conf++; continue;
    }
    if(p.original.length!==p.replacement.length){ rej++; continue; }
    Buffer.from(p.replacement,'hex').copy(out,o);
    applied.push({file:f,...p}); ok++;
  }
  console.log('  '+f.padEnd(20),'agent='+(spec.agent||'?').padEnd(10),'toplam='+String(pl.length).padEnd(4),'uygulandi='+String(ok).padEnd(4),'cakisma='+conf+' red='+rej);
}

console.log('\nTOPLAM UYGULANAN PATCH:',applied.length);
console.log('CAKISMA:',conflicts.length);
conflicts.forEach(c=>console.log('  '+c.file+' '+c.offset+' beklenen='+c.expected+' bulunan='+c.found));

if(conflicts.length){
  console.log('\n⚠ Çakışan offsetler var — merge EDİLMEDİ. Çakışanları listele, düzelt.');
  fs.writeFileSync('/tmp/opencode/merge_conflicts.json',JSON.stringify(conflicts,null,1));
  process.exit(2);
}

// uygula
const OUTBIN=ROOT+'/voidchrome';
fs.writeFileSync(OUTBIN,out); fs.chmodSync(OUTBIN,0o755);
console.log('\n✓ Yazıldı:',OUTBIN,(out.length/1024/1024).toFixed(1)+'MB');
console.log('  Boyut değişmedi:',base.length===out.length);
let diff=0; for(let i=0;i<base.length;i++) if(base[i]!==out[i]) diff++;
console.log('  Değişen bayt:',diff);

// ELF butunlugu
const eh=cp.execSync('readelf -h '+OUTBIN).toString();
console.log('  ELF Entry:',(eh.match(/Entry point address:\s+(0x[0-9a-f]+)/)||[])[1]);
console.log('  Sections:',cp.execSync('readelf -SW '+OUTBIN+' | grep -c "^  \\["').toString().trim());
console.log('  LOAD segs:',cp.execSync('readelf -lW '+OUTBIN+' | grep -c LOAD').toString().trim());

// smoke test
try{
  const v=cp.execSync('cd '+ROOT+'/chrome-tree && '+OUTBIN+' --version 2>&1 | head -2',{timeout:30000}).toString().trim();
  console.log('  --version:',v);
}catch(e){ console.log('  --version HATA:',String(e.message).slice(0,150)); }

// rapor
const byAgent={};
for(const a of applied){ (byAgent[a.file]=byAgent[a.file]||[]).push(a); }
fs.writeFileSync(ROOT+'/logs/merge_report.json',JSON.stringify({
  at:new Date().toISOString(), applied:applied.length, diffBytes:diff,
  byFile:Object.fromEntries(Object.entries(byAgent).map(([k,v])=>[k,v.length])),
  patches:applied.map(p=>({file:p.file,offset:p.offset_hex,why:p.why,confidence:p.confidence}))
},null,1));
console.log('\nRapor: '+ROOT+'/logs/merge_report.json');
