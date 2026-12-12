const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **68 patch**, 29 kategori, 335 bayt değişiklik, 0 çakışma.');

const section = [
  '',
  '## Sandbox envanteri ve kalan kopyalar (sandbox14, 3 patch)',
  '',
  'Yeni teslim: `analysis/sandbox_inventory.js` → binary\'de linkli kalan sandbox fonksiyonlarını',
  'listeler ve hangisinin yamalandığını işaretler (durum raporu).',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `Credentials::MoveToNewUserNS` (2. kopya) | ' + BT + '0x52e3930' + BT + ' | daima false → `unshare(CLONE_NEWUSER)` hiçbir kopyadan yapılmaz |',
  '| `ThreadHelpers::RunWhileTrue` (procfs bekleme döngüsü) | ' + BT + '0x52a6ad0' + BT + ' | döngü hiç çalışmaz → sandbox\'ın thread sayma izlemesi yok |',
  '| `SetuidSandboxHost::SetupLaunchEnvironment/Options` | ' + BT + '0xd935680' + BT + ' | SUID helper için ortam/parametre hazırlanmaz |',
  '',
  '**Bilinçli olarak yamalanmayanlar** (dokunulursa çökme riski var):',
  '',
  '| Fonksiyon | VA | Neden |',
  '|-----------|----|-------|',
  '| `ProcUtil::OpenProc` | ' + BT + '0xd92cad0' + BT + ' | çağıranları `PCHECK(fd.is_valid())` → geçersiz fd **abort** eder |',
  '| `ThreadHelpers::IsSingleThreaded` | ' + BT + '0x5d1de20' + BT + ' | canlı yolda (yetki kontrolü) |',
  '| `SandboxLinux::PreinitializeSandbox` | ' + BT + '0x5d1cb00' + BT + ' | `pre_initialized_` bayrağı burada kurulur; atlanırsa sonraki `CHECK(pre_initialized_)` **çöker** (içindeki "no-sandbox" anahtarı zaten yamali) |',
  '| `SandboxLinux::SandboxLinux` (singleton) | ' + BT + '0x5d1fc90' + BT + ' | nesne kurulumu; atlanırsa erişim bozulur |',
  '| `SandboxLinux::StopThreadAndEnsureNotCounted` | ' + BT + '0x5d1b530' + BT + ' | thread\'i durdurmak **zorunlu** (GPU buna bağlı); sadece içindeki procfs izlemesi atlandı (sandbox12) |',
  '| derleyici cold fragment\'leri | ' + BT + '0x5d1dfb0' + BT + ', ' + BT + '0xd92cd80' + BT + ', ' + BT + '0xd92d800' + BT + ', ' + BT + '0xd92d9a0' + BT + ' | yalnızca yamalanmış ebeveynlerden erişilen çıkarılmış kod; ulaşılamaz |',
  '',
  '## Fonksiyon düzeyi erişilebilirlik kanıtı (gdb)',
  '',
  '`analysis/reach_proof.gdb` hazırlandı: PIE binary\'de taban ' + BT + '0x555555554000' + BT + ' (ASLR kapalı),',
  'sandbox/SB giriş noktalarına breakpoint. **Uygulama notu**: Chrome gdb altında',
  '(fork/thread olaylarında duraklayarak) 100 sn\'de bile açılmıyor → bu yöntem bu ortamda',
  'pratik değil; bunun yerine **sistem çağrısı düzeyi** kanıt kullanılıyor (strace: tüm sandbox',
  'syscall\'ları 0) ve **ağ düzeyi** (netlog: 0 istek).',
  '',
].join('\n');
if (!proj.includes('## Sandbox envanteri ve kalan kopyalar')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **68 patch** (29 kategori, 335 bayt). sandbox14: `MoveToNewUserNS` 2. kopya -> false,',
'  `RunWhileTrue` (procfs bekleme dongusu) -> etkisiz, SUID launch ortami -> etkisiz.',
'- Yeni teslim: `analysis/sandbox_inventory.js` (linkli sandbox fonksiyonlarinin yamali/yamali degil raporu).',
'- gdb ile fonksiyon duzeyi erisilebilirlik kaniti denendi: PIE taban 0x555555554000, breakpoint\'ler kuruldu',
'  ama Chrome gdb altinda 100 sn\'de acilmadigi icin pratik degil -> strace/netlog kaniti esas alindi.',
'- Bilincli olarak dokunulmayanlar: ProcUtil::OpenProc (PCHECK->abort), IsSingleThreaded (canli yol),',
'  PreinitializeSandbox (pre_initialized_ bayragi -> CHECK crash), sandbox singleton, StopThreadAndEnsureNotCounted',
'  (thread durdurma zorunlu; sadece icindeki izleme atlandi).',
'',
].join('\n');
if (!ls.includes('68 patch** (29 kategori, 335 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
