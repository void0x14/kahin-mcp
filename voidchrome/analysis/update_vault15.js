const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **65 patch**, 28 kategori, 323 bayt değişiklik, 0 çakışma.');

const section = [
  '',
  '## SB engelleme sayfası (interstitial) yolu kapatıldı (security11, 2 patch)',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `BaseUIManager::DisplayBlockingPage` | ' + BT + '0xa581fe0' + BT + ' | SB engelleme/interstitial sayfası hiç gösterilmez |',
  '| `BaseUIManager::OnBlockingPageDone` | ' + BT + '0xa581c30' + BT + ' | SB UI geri çağırma akışı etkisiz |',
  '',
  'Bu sefer **dallanma noktasına değil, giriş noktasına** müdahale edildi → int3 tuzaklarına',
  'girilmiyor (çökme riski yok). SB karar üreticisi zaten "kontrol gerekmiyor" dediği için',
  'bu dal **zaten ulaşılamaz** durumdaydı; patch onu kalıcı olarak kapatıyor.',
  '',
  '## SUID yardımcısı komut satırına eklenmiyor (sandbox13, 1 patch)',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `SetuidSandboxHost::PrependWrapper` | ' + BT + '0xd935460' + BT + ' | ' + BT + 'chrome-sandbox' + BT + ' komut satırına hiç eklenmez; "yardımcı eksik" ' + BT + 'LOG(FATAL)' + BT + ' tetiklenemez |',
  '',
  'Kaynak: `setuid_sandbox_host.cc:158-179` — `:161-168` yardımcı yoksa ' + BT + 'LOG(FATAL)' + BT + ',',
  ":170-176 yanlis izinlerde LOG(FATAL) yaziyor, :178 komut satirina ekliyor.",
  'Bu, "girişin tamamını değil, **yalnızca helper\'ın kullanıldığı bölümü**" etkisizleştiren',
  'çökmesiz formdur (önceki deneme ' + BT + '0x5c570b0' + BT + ' zygote el sıkışma yolunu kesmişti →',
  BT + 'FATAL: Cannot communicate with zygote' + BT + ').',
  '',
].join('\n');
if (!proj.includes('## SB engelleme sayfası (interstitial) yolu kapatıldı')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **65 patch** (28 kategori, 323 bayt). security11: SB engelleme sayfasi (`BaseUIManager::DisplayBlockingPage`)',
'  ve geri cagrimi etkisiz -> SB interstitial hic gosterilmez (giris noktasindan mudahale, int3 yok).',
'- sandbox13: `SetuidSandboxHost::PrependWrapper` bos -> chrome-sandbox komut satirina hic eklenmez,',
'  "yardimci eksik" LOG(FATAL) tetiklenemez (onceki zygote-kirici denemenin cokmesiz hali).',
'',
].join('\n');
if (!ls.includes('65 patch** (28 kategori, 323 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
