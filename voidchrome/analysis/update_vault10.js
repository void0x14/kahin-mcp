const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **55 patch**, 21 kategori, 281 bayt değişiklik, 0 çakışma.');

const section = [
  '',
  '## Safe Browsing: navigasyon iptali de nötralize edildi (security7, 1 patch)',
  '',
  '| Çağrı | VA | Etki |',
  '|-------|----|-------|',
  '| `delegate->CancelWithError(net_error, reason)` | ' + BT + '0x531643a' + BT + ' | çağrı yerine `xor %eax,%eax; nop` → SB navigasyonu **hiç iptal etmez**, SB interstitial\'i gösterilmez |',
  '',
  'Doğrulama (aynı binary):',
  '- `https://testsafebrowsing.appspot.com/s/malware.html` → **açıldı**, interstitial yok',
  '- `https://testsafebrowsing.appspot.com/s/phishing.html` → **açıldı**, interstitial yok',
  '- `http://example.com/` → `http://example.com/` (zorlanma yok)',
  '- netlog: ' + BT + 'safebrowsing' + BT + ' 0 · ' + BT + 'sb-ssl' + BT + ' 0 (SB hiç ağ yapmıyor)',
  '',
  '**Yöntem notu**: "devam et" yoluna (`0x5316250`) atlamak int3 tuzaklarına takılıp',
  'SIGTRAP üretiyordu. Doğru yer **iptal çağrısının kendisi**: aynı delegate\'in vtable\'inde',
  BT + '[18] (0x90) adresi ' + BT + '0x53162aa' + BT + ' → ' + BT + 'Resume()' + BT + ', ' + BT + '[8] (0x40) adresi ' + BT + '0x531643a' + BT + ' → ' + BT + 'CancelWithError()' + BT + '.',
  'Böylece engelleme dalı **ölü kod** olmadan da iptal çağrısı etkisizleştirildi ve int3',
  'yoluna girilmedi.',
  '',
  '## Zorlanmayan iki kalem (bilinçli)',
  '',
  '- `SandboxLinux::StopThreadAndEnsureNotCounted` (' + BT + '0x5d1b530' + BT + '): no-op denemesi GPU process\'ini',
  '  `exit_code=133` (SIGTRAP) ile öldürdü — çağıran taraf CHECK\'e dayanıyor, atlanamıyor.',
  '- `SetuidSandboxHost::GetSandboxBinaryPath` (' + BT + '0xd935460' + BT + '): `std::string` döndürüyor (sret) →',
  '  ABI riski. Zaten erişilemez durumda: "no-sandbox" bayrağı, boşaltılmış `SetuidSandboxClient`',
  '  ve **fiziksel olarak silinmiş** `chrome-sandbox` yardımcısı.',
  '',
].join('\n');
if (!proj.includes('## Safe Browsing: navigasyon iptali de nötralize edildi')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **55 patch** (21 kategori, 281 bayt). security7: SB `delegate->CancelWithError` cagrisi (VA 0x531643a) nötralize',
'  edildi -> SB navigasyonu hic iptal etmez, interstitial gostermez. int3 tuzakli "devam et" yoluna girilmedi.',
'- SB test sayfalari (malware.html, phishing.html) ayni binary ile acildi, interstitial yok; netlog\'da SB istegi 0.',
'- Zorlanmayanlar: StopThreadAndEnsureNotCounted (no-op -> GPU exit_code=133) ve GetSandboxBinaryPath (sret ABI riski);',
'  ikisi de zaten erisilemez durumda.',
'',
].join('\n');
if (!ls.includes('55 patch** (21 kategori, 281 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
