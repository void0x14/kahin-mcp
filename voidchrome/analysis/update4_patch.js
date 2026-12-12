const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function add(va, why, evidence, conf) {
  const EXP = '554889e5';
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur + ' @0x' + va.toString(16));
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: 'c3909090',
    why, evidence, confidence: conf || 'measured'
  });
}

// ExtensionUpdater::CheckSoon  -> bos (void)
// Kaynak: chrome/browser/extensions/updater/extension_updater.cc:280-293
//   void ExtensionUpdater::CheckSoon() { ... PostTask(DoCheckSoon) ... }
// Bu, acilista "hemen bir guncelleme kontrolu yap" tetikleyicisidir.
add(0x7579a60,
  'GUNCELLEME: ExtensionUpdater::CheckSoon bosaltilir -> acilista eklenti guncelleme kontrolu tetiklenmez.',
  '7579a60 = ExtensionUpdater::CheckSoon (extension_updater.cc:286 ->PostTask(FROM_HERE, base::BindOnce(&ExtensionUpdater::DoCheckSoon ...))) | void donus | c3 = ret');

// ExtensionUpdater::ScheduleNextCheck -> bos (void)
// Kaynak: chrome/browser/extensions/updater/extension_updater.cc:259-270
//   void ExtensionUpdater::ScheduleNextCheck() { ... PostDelayedTask(NextCheck, delay); }
// Periyodik "bir sonraki kontrol" zamanlayicisi: surekli guncelleme kontrolu buradan gelir.
add(0x7579bb0,
  'GUNCELLEME: ExtensionUpdater::ScheduleNextCheck bosaltilir -> periyodik eklenti guncelleme kontrolu zamanlanmaz (hicbir zaman Omaha kontrol istegi gonderilmez).',
  '7579bb0 = ExtensionUpdater::ScheduleNextCheck (extension_updater.cc:266 ->PostDelayedTask(FROM_HERE, base::BindOnce(&ExtensionUpdater::NextCheck ...))) | void donus | c3 = ret');

fs.writeFileSync(ROOT + '/patches/update4.json', JSON.stringify({
  agent: 'update4', target: B,
  notes: 'Eklenti guncelleme kontrol zamanlayicilari kapatildi (CheckSoon + ScheduleNextCheck).',
  patches: P
}, null, 1));
console.log('patches/update4.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
