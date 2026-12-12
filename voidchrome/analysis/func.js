const fs=require('fs');
const B=process.env.VCBIN || '/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

// Chromium'un sembol tablosu yok (stripped). Fonksiyon sinirlarini
// prolog imzalarindan buluyoruz:
//   endbr64 (f3 0f 1e fa)  + push rbp / push rbx ...
//   55                    push %rbp
//   41 5x                 push %r12..%r15
//   53                    push %rbx
//   41 56 / 41 57         push %r14 / %r15
//   48 83 ec xx           sub $xx,%rsp
function isFuncStart(off){
  const w=b.slice(off,off+16);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true; // endbr64
  if(w[0]===0x55) return true;                                          // push rbp
  if(w[0]===0x41&&(w[1]===0x54||w[1]===0x55||w[1]===0x56||w[1]===0x57)) return true;
  if(w[0]===0x53) return true;
  if(w[0]===0x56) return true;
  if(w[0]===0x57) return true;
  return false;
}
// geriye dogru en yakin fonksiyon basligini bul
function findFuncStart(va, maxBack=0x4000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0; d<maxBack; d+=1){
    const o=off0-d;
    if(o<TEXT_OFF) break;
    if(isFuncStart(o)){
      // fonksiyon basligi olmali: oncesinde ya int3/ud2 ya da baska fonksiyon bitisi
      const prev=b[o-1];
      if(prev===0xcc||prev===0x0f||prev===0x90||prev===0xc3||prev===undefined) return o;
    }
  }
  return -1;
}
// fonksiyon sonu: ret (c3) veya sonraki fonksiyon basligi
function findFuncEnd(funcOff){
  for(let o=funcOff+16; o<funcOff+0x8000; o++){
    if(b[o]===0xc3) return o+1;
    if(b[o]===0xcc&&b[o+1]===0x0f) return o; // int3 + ud2 = fonksiyon sonu
  }
  return -1;
}
const mode=process.argv[2];
if(mode==='func'){
  // verilen VA'daki fonksiyonun basligini ve govdesini yaz
  const va=parseInt(process.argv[3],16);
  const fo=findFuncStart(va);
  if(fo<0){ console.log('FONKSIYON BASLIGI BULUNAMADI'); process.exit(1); }
  const fe=findFuncEnd(fo);
  console.log('VA 0x'+va.toString(16));
  console.log('  fonksiyon basligi: VA 0x'+(fo-TEXT_OFF+TEXT_VA).toString(16)+'  fileoff 0x'+fo.toString(16));
  console.log('  boyut: '+(fe-fo)+' bayt (tahmini)');
  console.log('  ilk 48 bayt: '+b.slice(fo,fo+48).toString('hex').match(/../g).join(' '));
  console.log('  VA ofstart: 0x'+(fo-TEXT_OFF+TEXT_VA).toString(16));
}
if(mode==='funcctx'){
  const va=parseInt(process.argv[3],16);
  const n=parseInt(process.argv[4]||'64',16);
  const fo=findFuncStart(va);
  if(fo<0){ console.log('BULUNAMADI'); process.exit(1); }
  const start=fo-TEXT_OFF+TEXT_VA;
  console.log('FONKSIYON: VA 0x'+start.toString(16)+' fileoff 0x'+fo.toString(16));
  const cp=require('child_process');
  const out=cp.execSync(`objdump -d --start-address=0x${start.toString(16)} --stop-address=0x${(start+n).toString(16)} --section=.text ${B} 2>/dev/null`).toString();
  console.log(out.split('\n').slice(6).join('\n'));
}
if(mode==='allfuncs'){
  // belirli bir bolgedeki tum fonksiyon basliklarini listele (belirtilen VA'dan itibaren)
  const from=parseInt(process.argv[3],16);
  const cnt=parseInt(process.argv[4]||'20',16);
  const fo=from-TEXT_VA+TEXT_OFF;
  const out=[];
  for(let o=fo;o<fo+0x2000 && out.length<cnt;o++){
    if(isFuncStart(o)){
      const prev=b[o-1];
      if(prev===0xcc||prev===0x0f||prev===0x90||prev===0xc3||prev===undefined)
        out.push('VA 0x'+(o-TEXT_OFF+TEXT_VA).toString(16)+' fileoff 0x'+o.toString(16));
    }
  }
  console.log(out.join('\n'));
}
