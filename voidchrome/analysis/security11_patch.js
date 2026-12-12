const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function addVoid(va, why, evidence) {
  const EXP = '554889e5';
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== EXP) throw new Error('prolog bekleniyordu @0x' + va.toString(16) + ' bulundu ' + cur);
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: '31c0c390',
    why, evidence, confidence: 'measured'
  });
}

// A) BaseUIManager::DisplayBlockingPage -> hicbir sey gostermez.
//    Kaynak: components/safe_browsing/content/browser/base_ui_manager.cc:402-460
//      void BaseUIManager::DisplayBlockingPage(const UnsafeResource& resource) {
//        ... "blocking page" (SB interstitial) olusturulur ve gosterilir ...
//        resource.DispatchCallback(FROM_HERE, true /* proceed */, ...);
//      }
//    Bu fonksiyon yalnizca SB "tehlikeli" karari uretildiginde cagrilir; karar
//    ureticisi (SBLocalDatabaseManager::Check*) daima "kontrol gerekmiyor" dondugu
//    icin (security6) ve SB kontrolu hic baslamadigi icin (security10) BU DALA
//    GIRILEMEZ. Patch onu da kalici olarak etkisizlestirir.
addVoid(0xa581fe0,
  'GUVENLIK: Safe Browsing engelleme sayfasi (blocking page / interstitial) hicbir zaman gosterilmez -> SB UI kodu etkisiz.',
  'a581fe0 = BaseUIManager::DisplayBlockingPage (base_ui_manager.cc:402-460; SB karari "tehlikeli" oldugunda cagrilir, interstitial olusturulur) | void donus | 31 c0 = xor %eax,%eax | c3 = ret');

// B) BaseUIManager::OnBlockingPageDone -> hicbir sey yapmaz.
//    Kaynak: ayni dosya, 379-400 (interstitial kapatildiktan sonraki geri cagirma)
addVoid(0xa581c30,
  'GUVENLIK: Safe Browsing engelleme sayfasi "bitti" geri cagrilmasi etkisiz -> SB UI akisi tamamen kapatilir.',
  'a581c30 = BaseUIManager::OnBlockingPageDone (base_ui_manager.cc:379-400) | void donus | 31 c0 = xor %eax,%eax | c3 = ret');

fs.writeFileSync(ROOT + '/patches/security11.json', JSON.stringify({
  agent: 'security11', target: B,
  notes: 'Safe Browsing engelleme/interstitial UI yolu kalici olarak etkisizlestirildi (dallanma noktasina degil, giris noktasina mudahale).',
  patches: P
}, null, 1));
console.log('patches/security11.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
