const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// A) CrxUpdateService::CheckForUpdates -> daima false, HIC BIR GUNCELLEME ISTEGI GONDERILMEZ.
//    Kaynak: components/component_updater/component_updater_service.cc:458-488
//      bool CrxUpdateService::CheckForUpdates(UpdateScheduler::OnFinishedCallback on_finished) {
//        ...
//        config_->GetCrxCache()->RemoveIfNot(components_order_, ... UpdateClient::Update ...);
//        return true; }
//    Bu fonksiyon bilesen/eklenti guncelleme istegini (Omaha "chromecrx") baslatan tek yoldur.
//    Geri donus degeri bool (eax); "31 c0 c3" = xor %eax,%eax ; ret -> false.
//    Not: on_finished cagrilmaz -> zamanlayici bir daha guncelleme planlamaz (istenen).
{
  const VA = 0xdf3df40, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('A beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '31c0c390',
    why: 'GUNCELLEME: CrxUpdateService::CheckForUpdates daima false doner -> bilesen/eklenti Omaha ("chromecrx") guncelleme istegi HIC GONDERILMEZ. Otomatik guncelleme zamanlayicisi bos kalir.',
    evidence: 'df3df40 = CrxUpdateService::CheckForUpdates (component_updater_service.cc:467 FROM_HERE std::move(on_finished) / :474 UpdateClient::Update) | rdi=this, rsi=on_finished, bool donus | 31 c0 = xor %eax,%eax | c3 = ret',
    confidence: 'measured'
  });
}

// B) CrxUpdateService::OnDemandUpdate -> hicbir sey yapma (void).
//    Kaynak: components/component_updater/component_updater_service.cc:391-418
//      void CrxUpdateService::OnDemandUpdate(const std::string& id, OnDemandUpdateCallback callback)
//    "c3" = ret: istek yapilmaz, callback cagrilmaz.
{
  const VA = 0x6e0ffc0, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('B beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'c3909090',
    why: 'GUNCELLEME: CrxUpdateService::OnDemandUpdate bosaltilir -> kullaniciya/on-demand tetiklenen bilesen guncelleme istegi de yapilmaz.',
    evidence: '6e0ffc0 = CrxUpdateService::OnDemandUpdate (component_updater_service.cc:401 FROM_HERE base::BindOnce(std::move(callback), ...) | void donus | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/update2.json', JSON.stringify({
  agent: 'update2', target: B,
  notes: 'Bilesen/eklenti (Omaha chromecrx) guncelleme istekleri kapatildi: hem zamanlanmis (CheckForUpdates) hem on-demand (OnDemandUpdate) yollari bosaltildi.',
  patches: P
}, null, 1));
console.log('patches/update2.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
