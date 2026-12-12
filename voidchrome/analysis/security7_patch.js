const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// Safe Browsing: navigasyon iptal (CancelWithError) cagrisi nötralize edilir.
// Kaynak: components/safe_browsing/content/browser/browser_url_loader_throttle.cc
//   void BrowserURLLoaderThrottle::BlockUrlLoader(bool showed_interstitial) {
//     blocked_ = true;
//     DeleteUrlChecker();
//     delegate_->CancelWithError(
//         showed_interstitial ? kNetErrorCodeForSafeBrowsing : net::ERR_ABORTED,
//         kCustomCancelReasonForURLLoader);
//   }
// Binary (531d40 = BrowserURLLoaderThrottle::OnCompleteSyncCheck, 53163de = engelleme yolu):
//   53163de: cmpq $0x0,0x98(%rcx)      ; this->delegate_ (ikinci delegate)
//   5316403: mov 0x98(%rax),%rdi        ; delegate
//   531640e: mov (%rdi),%rax            ; vtable
//   5316411..5316434: devirtualization denetimi
//   531643a: call *0x40(%rax)           ; delegate->CancelWithError(net_error, reason)  <-- BURASI
//   531643d: mov %eax,%r13d              ; "interstitial gosterildi" bayragi
// Ayni delegate'in vtable[18] (0x90) adresi 53162aa'da "devam et" yolunda
//   delegate->Resume() olarak cagrilir -> slot 0x40 = iptal (CancelWithError).
// Patch: cagri yerine "xor %eax,%eax; nop" -> iptal HIC yapilmaz, bayrak 0 (interstitial yok).
{
  const VA = 0x531643a, EXP = 'ff5040';
  const cur = b.slice(off(VA), off(VA) + 3).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '31c090',
    why: 'GUVENLIK: Safe Browsing navigasyon iptalini (delegate->CancelWithError) nötralize eder -> SB hicbir zaman navigasyonu iptal etmez, SB interstitial\'i gosterilmez.',
    evidence: '531643a: call *0x40(%rax) = delegate->CancelWithError (ayni delegate\'in vtable[18]=0x90 adresi 53162aa\'da delegate->Resume() olarak cagrilir) | 31 c0 = xor %eax,%eax | 90 = nop',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/security7.json', JSON.stringify({
  agent: 'security7', target: B,
  notes: 'SB navigasyon iptali (CancelWithError) nötralize edildi: SB artık ne engel üretir ne iptal eder.',
  patches: P
}, null, 1));
console.log('patches/security7.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
