const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **58 patch**, 23 kategori, 294 bayt değişiklik, 0 çakışma.');

const section = [
  '',
  '## Tehlikeli indirme koruması ve SB tehdit listesi kapatıldı (security8/9, 3 patch)',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `DownloadProtectionService::SetEnabled` | ' + BT + '0x9986d60' + BT + ' | `enabled_` daima 0 → tehlikeli indirme koruması hiç devreye girmez |',
  '| `V4UpdateProtocolManager::IssueUpdateRequest` | ' + BT + '0xe885790' + BT + ' | SB v4 tehdit listesi isteği hiç gönderilmez |',
  '| `V5UpdateProtocolManager::IssueUpdateRequest` | ' + BT + '0xe886f60' + BT + ' | SB v5 tehdit listesi isteği hiç gönderilmez |',
  '',
  '**Bulgu**: netlog\'da SB\'nin `https://safebrowsing.googleapis.com/v4|v5/threatListUpdates:fetch`',
  'adresine **19 istek** gittiği görüldü (SB listesi ayrı bir component değil, doğrudan protocol',
  'manager indiriyor). Bu patch\'lerle SB artık **hiçbir ağ isteği yapmıyor**.',
  '',
  '## Tek komutlu tam doğrulama',
  '',
  '```bash',
  'bash /home/void0x14/voidchrome/analysis/verify_all.sh',
  '```',
  '',
  '10 bölümde hedefin her maddesini ölçer ve sonunda **kalan linkli kod raporunu** basar',
  '(`analysis/remnant_scan.js`): hangi sandbox/güvenlik kaynak yolları binary\'de hâlâ duruyorsa',
  'açıkça listelenir. Salt-okunur; hiçbir şeyi değiştirmez.',
  '',
].join('\n');
if (!proj.includes('## Tehlikeli indirme koruması ve SB tehdit listesi kapatıldı')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **58 patch** (23 kategori, 294 bayt). security8: tehlikeli indirme korumasi `SetEnabled` -> daima 0.',
'  security9: SB v4/v5 tehdit listesi istegi (`IssueUpdateRequest`) kapatildi -> netlog\'da SB istegi 19 -> 0.',
'- Yeni teslim: `analysis/verify_all.sh` (10 bolumlu tek komutlu tam dogrulama) + `analysis/remnant_scan.js`',
'  (kalan linkli kod raporu, seffaf).',
'',
].join('\n');
if (!ls.includes('58 patch** (23 kategori, 294 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
