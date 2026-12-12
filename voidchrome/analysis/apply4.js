const fs=require('fs');
const SRC='/opt/google/chrome/chrome';
const b=fs.readFileSync(SRC);
const out=Buffer.from(b);
const TEXT_OFF=0x33d2000, TEXT_LEN=0xe38dcc0, TEXT_VA=0x33d3000;

// ══ PATCH A: no-sandbox sorgusunu daima TRUE yap ══
// Kanıt: 0x5d1c53c 'jne 5d1c79c' -> 5d1c79c: 'mov $0x7,%r14d' (sandbox tipi 7 = kUseNoSandbox)
//       0x67fcb87 'jne 67fc41f' -> 67fc41f: 'movq $0x95,-0xb0(%rbp)' (kUseNoSandbox hata kodu)
// Yani: AL=1 (true) => no-sandbox yolu => sandbox KURULMAZ.
// call rel32 (5B) -> mov $1,%al (b0 01) + nop x3
const STR=Buffer.from('no-sandbox','latin1');
const strOff=b.indexOf(STR,0x2dfad00);
const REAL_CALLEES=new Set([0x3baa9b0,0x5860a30]);
const sites=[];
for(let off=TEXT_OFF; off<TEXT_OFF+TEXT_LEN-10; off++){
  if(b[off]!==0x48||b[off+1]!==0x8d||b[off+2]!==0x35) continue;
  const disp=b.readInt32LE(off+3);
  const va=off-TEXT_OFF+TEXT_VA;
  if(va+7+disp!==strOff) continue;
  sites.push(off);
}
const PATCH=Buffer.from([0xb0,0x01,0x90,0x90,0x90]); // mov $1,%al; nop x3
let patched=0;
console.log('=== PATCH A: no-sandbox -> daima TRUE (sandbox devre disi) ===');
for(const off of sites){
  let callOff=-1;
  for(let k=off+7;k<off+28&&k+5<=b.length;k++){ if(b[k]===0xe8){callOff=k;break;} }
  if(callOff<0) continue;
  const callee=(callOff-TEXT_OFF+TEXT_VA)+5+b.readInt32LE(callOff+1);
  if(!REAL_CALLEES.has(callee)) continue;
  const orig=b.slice(callOff,callOff+5);
  orig.copy(out,callOff,0,5);
  PATCH.copy(out,callOff);
  patched++;
  console.log('  VA 0x'+(off-TEXT_OFF+TEXT_VA).toString(16).padEnd(9),
    'call@0x'+callOff.toString(16), orig.toString('hex'),'->',PATCH.toString('hex'));
}
console.log('  toplam patch:',patched);

// ══ PATCH B: REBRAND — sadece GERCEK urun adi (0x1d9afbf) ══
// t1 testi: 0x1d9afbf degistirilince --version degisti. Diger 5'i log/hata mesaji.
// Bu biri null-terminated: once='\0', sonra='e' -> "Google Chrome\0gnome\0"
const BRAND=process.argv[2]||'Void0x14 OS';
const brandBuf=Buffer.from(BRAND,'latin1');
const O=0x1d9afbf;
console.log('\n=== PATCH B: REBRAND (0x1d9afbf, null-terminated) ===');
console.log('  eski:',JSON.stringify(b.toString('latin1',O,O+13)));
brandBuf.copy(out,O);
out[O+brandBuf.length]=0x00; // null terminator
console.log('  yeni:',JSON.stringify(out.toString('latin1',O,O+brandBuf.length+1)));

fs.writeFileSync('/tmp/opencode/patch/chrome.patched',out);
let diff=0;for(let i=0;i<b.length;i++)if(b[i]!==out[i])diff++;
console.log('\ndegisen bayt:',diff);
