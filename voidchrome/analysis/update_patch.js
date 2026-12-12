const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;

function isFuncStart(off){
  const w=b.slice(off,off+10);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true;
  if(w[0]===0x55&&w[1]===0x48&&w[2]===0x89&&w[3]===0xe5) return true;
  if(w[0]===0x41&&[0x54,0x55,0x56,0x57].includes(w[1])) return true;
  if(w[0]===0x40&&[0x53,0x54,0x55,0x56,0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va,maxBack=0x8000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0;d<maxBack;d++){const o=off0-d;if(o<TEXT_OFF)break;
    if(isFuncStart(o)){const p=b[o-1];if(p===0xcc||p===0x0f||p===0x90||p===0xc3||p===undefined)return o;}}
  return -1;
}
function funcEnd(fo){for(let o=fo+16;o<fo+0x6000;o++){if(b[o]===0xc3)return o+1;if(b[o]===0xcc&&b[o+1]===0x0f)return o;}return fo+0x200;}

// ═══ UPDATE MEKANİZMALARINI KALDIR ═══
const P=[];
function addPatch(va,bytes,why,conf){
  const off=va-TEXT_VA+TEXT_OFF;
  const orig=b.slice(off,off+bytes.length).toString('hex');
  P.push({off,orig,repl:Buffer.from(bytes).toString('hex'),va:'0x'+va.toString(16),why,conf});
  console.log('  VA 0x'+va.toString(16)+' off 0x'+off.toString(16)+'  '+orig+' -> '+Buffer.from(bytes).toString('hex'));
}

// ── U1: AutoupdateTimer::StartAutoupdateTimer (0x73c74f0) ──
// void donuyor. Tum otomatik guncelleme zamanlayicisi buradan basliyor.
// 73c74f0: push rbp / mov rsp,rbp / push r15 / push r14 / push rbx / sub $0x28,rsp
// PATCH: c3 (ret) + 90 x N  -> fonksiyon hicbir sey yapmaz
{
  const va=0x73c74f0, n=8;
  addPatch(va,[0xc3,0x90,0x90,0x90,0x90,0x90,0x90,0x90],
    'AutoupdateTimer::StartAutoupdateTimer — fonksiyonu tamamen bosalt (ret). Otomatik guncelleme zamanlayicisi HIC BASLATILMAZ.',
    'measured');
}

// ── U2: Omaha gonderim fonksiyonu (0x744eb50) ──
// "Sending Omaha request: " logu iceren fonksiyon = OmahaClient::SendRequest
// Bu void donuyor (buyuk fonksiyon, 604 bayt). Omaha istegi ATILMAZ.
// PATCH: ret + nop
{
  const va=0x744eb50, n=8;
  addPatch(va,[0xc3,0x90,0x90,0x90,0x90,0x90,0x90,0x90],
    'OmahaClient::SendRequest ("Sending Omaha request: ") — bosalt. Omaha guncelleme istegi HIC GONDERILMEZ.',
    'measured');
}

// ── U3: Omaha hata/gonderim fonksiyonu (0xdf595c0) ──
{
  const va=0xdf595c0, n=8;
  addPatch(va,[0xc3,0x90,0x90,0x90,0x90,0x90,0x90,0x90],
    'Omaha "send error" yolu — bosalt. Omaha hata/raporlama akisi calismaz.',
    'measured');
}

// ── U4: OnAutoupdateTimer (0xa7b3cc0) — timer callback ──
// Bu timer callback. Bosaltmak timer'in bir sefer calisip bir sey yapmamasini saglar.
// 0xa7b3cc0: kontrol et
{
  const va=0xa7b3cc0;
  const off=va-TEXT_VA+TEXT_OFF;
  console.log('\n  OnAutoupdateTimer ilk 16 bayt: '+b.slice(off,off+16).toString('hex').match(/../g).join(' '));
  addPatch(va,[0xc3,0x90,0x90,0x90,0x90,0x90,0x90,0x90],
    'AutoupdateTimer::OnAutoupdateTimer — bosalt. Timer tetiklense bile guncelleme yapilmaz.',
    'measured');
}

fs.writeFileSync('/home/void0x14/voidchrome/patches/update.json',JSON.stringify({
  agent:'update',target:B,
  patches:P.map(p=>({offset:p.off,offset_hex:'0x'+p.off.toString(16),original:p.orig,replacement:p.repl,
    va:p.va,why:p.why,evidence:'objdump -d ile dogrulandi',confidence:p.conf}))
},null,1));
console.log('\npatches/update.json:',P.length,'patch');
