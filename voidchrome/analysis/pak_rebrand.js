// Locale .pak rebrand: "Google Chrome" -> "VoidChrome" (length changes -> offsets rebuilt)
const fs=require('fs'), path=require('path');
const P=require('./pak.js');
const FROM=Buffer.from('Google Chrome','latin1');
const TO=Buffer.from('VoidChrome','latin1');
const dir=process.argv[2]||'/home/void0x14/voidchrome/chrome-tree/locales';
const apply=process.argv[3]==='--apply';
let files=0,changedFiles=0,strHits=0,occ=0,roundtripFail=[];
const report=[];
for(const f of fs.readdirSync(dir).filter(x=>x.endsWith('.pak')).sort()){
  const fp=path.join(dir,f);
  const b=fs.readFileSync(fp);
  const p=P.parse(b);
  if(p.version!==5){ console.log('SKIP (v'+p.version+')',f); continue; }
  const res=P.resourcesOf(b,p);
  if(!P.build(p,res).equals(b)){ roundtripFail.push(f); continue; }
  files++;
  let fileOcc=0;
  const out=res.map(r=>{
    let s=r.toString('latin1'), c=0, i=0;
    while((i=s.indexOf('Google Chrome',i))>=0){ c++; i+=12; }
    if(!c) return r;
    fileOcc+=c;
    const parts=[]; let last=0;
    s.split('Google Chrome').forEach((seg,idx)=>{ parts.push(Buffer.from(seg,'latin1')); if(idx<parts.length-1) parts.push(TO); });
    return Buffer.concat(parts);
  });
  if(fileOcc){
    changedFiles++; occ+=fileOcc;
    const nb=P.build(p,out);
    report.push({file:f,occurrences:fileOcc,sizeBefore:b.length,sizeAfter:nb.length});
    if(apply){ fs.writeFileSync(fp,nb); }
  }
}
console.log('paket sayisi (parse+roundtrip OK):',files,'| roundtrip BASARISIZ:',roundtripFail.length,roundtripFail.slice(0,5).join(','));
console.log('degisen dosya:',changedFiles,'| toplam "Google Chrome" olayi:',occ);
if(apply){
  fs.writeFileSync('/home/void0x14/voidchrome/logs/locale_rebrand.json',JSON.stringify(report,null,1));
  console.log('rapor: logs/locale_rebrand.json');
}
