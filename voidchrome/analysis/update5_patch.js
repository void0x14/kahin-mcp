const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// CrxUpdateService::Start() -> bosalt (void).
// Kaynak: components/component_updater/component_updater_service.cc:179-197
//   void CrxUpdateService::Start() {
//     DCHECK_CALLED_ON_VALID_SEQUENCE(sequence_checker_);
//     if (update_checks_disabled_) { VLOG(1) << "...update checks are disabled"; return; }   <- 181-184
//     VLOG(1) << "CrxUpdateService starting up. First update attempt will take place in "
//             << config_->InitialDelay() << " seconds. ...";                                <- 185-189
//     scheduler_->Schedule(config_->InitialDelay(), config_->NextCheckDelay(),
//         base::BindRepeating(base::IgnoreResult(&CrxUpdateService::CheckForUpdates), ...));  <- 191-196
//   }
// Chromium'un kendi "update_checks_disabled_" yolu da tam olarak burada erken doner.
// Bu patch ayni erken-donus davranisini uygular: zamanlayici hic kurulmaz ->
// ilk/sonraki guncelleme denemesi yapilmaz, Omaha ("service/update2") istegi gonderilmez.
// Olcum: netlog'da "CrxUpdateService starting up. First update attempt will take place in 60 s"
// -> 60 saniye sonra 7 adet service/update2/crx istegi + 19 crx blob indirmesi.
{
  const VA = 0x61b3950, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'c3909090',
    why: 'GUNCELLEME: CrxUpdateService::Start bosaltilir -> bilesen guncelleme zamanlayicisi hic kurulmaz; ilk/sonraki guncelleme denemesi yapilmaz, Omaha ("service/update2") istegi gonderilmez. Chromium\'un kendi "update_checks_disabled_" erken-donus yoluyla ayni davranis.',
    evidence: '61b3950 = CrxUpdateService::Start (VLOG "CrxUpdateService starting up. " @0x218cbec; component_updater_service.cc:185-189 InitialDelay/NextCheckDelay; :191 scheduler_->Schedule(..., &CrxUpdateService::CheckForUpdates)) | void donus | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/update5.json', JSON.stringify({
  agent: 'update5', target: B,
  notes: 'Bilesen guncelleme zamanlayicisi kurulmuyor (CrxUpdateService::Start bosaltildi).',
  patches: P
}, null, 1));
console.log('patches/update5.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
