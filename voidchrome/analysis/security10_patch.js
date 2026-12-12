const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// BrowserURLLoaderThrottle::WillStartRequest -> hicbir kontrol BASLATMAZ.
// Kaynak: components/safe_browsing/content/browser/browser_url_loader_throttle.cc:181-260
//   void BrowserURLLoaderThrottle::WillStartRequest(
//       network::ResourceRequest* request, bool* defer) {
//     ...
//     if (KnownSafeUrl(request->url) && !should_override_known_safe_decision) {
//       skip_checks_ = true; return;          // 199-202  -> *defer HIC SET EDILMEZ
//     }
//     if (request->destination != kDocument) {
//       skip_checks_ = true; return;          // 204-212  -> *defer HIC SET EDILMEZ
//     }
//     ... sync_sb_checker_ = ...; async_sb_checker_ = ...   (kontrol burada baslar)
//   }
// Binary: 0x5315d40 (VLOG/UMA dizesi "SafeBrowsing.BrowserThrottle.RequestDestination" @0x1c975b2).
//   *defer yalnizca DOGRULAMA/redirect yollarinda (338, 410) ve DeferRequest()'te (446)
//   set edilir; WillStartRequest'in "skip" yollari *defer'a dokunmaz.
// Patch: fonksiyon hemen doner -> SB kontrolu hic baslamaz, *defer dokunulmaz ->
//   navigasyon deferral olmadan normal sekilde devam eder (askiya kalmaz),
//   OnCompleteSyncCheck (engelleme dalı) HIC CAGRILMAZ -> o dal ölü kod.
{
  const VA = 0x5315d40, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'c3909090',
    why: 'GUVENLIK: Safe Browsing kontrolü hiç başlatılmaz -> SB navigasyonu asla engellemez/iptal etmez, SB interstitial\'i gösterilmez; navigasyon *defer dokunulmadan normal devam eder.',
    evidence: '5315d40 = BrowserURLLoaderThrottle::WillStartRequest (browser_url_loader_throttle.cc:181; "SafeBrowsing.BrowserThrottle.RequestDestination" @0x1c975b2; :199-212 skip yollari *defer\'a dokunmaz; *defer yalnizca :338/:410/:446\'da set edilir) | void donus | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/security10.json', JSON.stringify({
  agent: 'security10', target: B,
  notes: 'Safe Browsing URL kontrolu (BrowserURLLoaderThrottle::WillStartRequest) tamamen kapatildi: kontrol hic baslamaz, engelleme dali olu kod.',
  patches: P
}, null, 1));
console.log('patches/security10.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
