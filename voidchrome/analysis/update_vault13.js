const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **61 patch**, 25 kategori, 306 bayt değişiklik, 0 çakışma.');

const section = [
  '',
  '## SB kontrolü hiç başlatılmıyor (security10, 1 patch) — engelleme dalı ölü kod',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `BrowserURLLoaderThrottle::WillStartRequest` | ' + BT + '0x5315d40' + BT + ' | hemen döner → SB kontrolü başlamaz, `*defer` dokunulmaz (navigasyon deferral olmadan devam eder), `OnCompleteSyncCheck` (engelleme dalı) **hiç çağrılmaz** |',
  '',
  'Kaynak doğrulaması: `browser_url_loader_throttle.cc:181-260` — `*defer` yalnızca',
  ':338/:410/:446\'da set edilir; `:199-212` "skip" yolları `*defer`\'a dokunmaz.',
  'Bu yüzden patch navigasyonu **askıya bırakmaz** (int3 tuzağına girilmez).',
  '',
  'Bu, daha önce int3\'e çarpan denemeden farklıdır: dallanma noktası değiştirilmedi,',
  '**kontrolün başlatıldığı yer** kapatıldı → engelleme dalına hiç girilmiyor.',
  '',
  '## Sandbox: kalan credentials.cc sorguları da etkisiz (sandbox11, 2 patch)',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `Credentials::GetRESIds` | ' + BT + '0x52e3b60' + BT + ' | daima false → getresuid/getresgid sorgusu ve uid/gid okuma yolu hiç çalışmaz |',
  '| `Credentials::CanCreateProcessInNewUserNS` | ' + BT + '0x736ee00' + BT + ' | daima false → yeni user namespace içinde süreç oluşturma denemesi (fork/clone) hiç yapılmaz |',
  '',
  'Çağıranlar doğrulandı: `GetRESIds` ← `MoveToNewUserNS` (zaten false),',
  '`CanCreateProcessInNewUserNS`, `SetGidAndUidMaps` (sadece DCHECK) — hepsi "false" yolunu',
  'güvenli ele alıyor. Bu yollar zygote el sıkışma yolunda **değil** (SUID başlatma yolunun',
  'olduğu kanıtlandı: `FATAL: Cannot communicate with zygote`).',
  '',
].join('\n');
if (!proj.includes('## SB kontrolü hiç başlatılmıyor')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **61 patch** (25 kategori, 306 bayt). security10: `BrowserURLLoaderThrottle::WillStartRequest` (0x5315d40) -> hemen doner;',
'  SB kontrolu hic baslamaz, `*defer` dokunulmaz (askiya kalmaz), engelleme dali HIC CAGRILMAZ -> olu kod.',
'  Bu, onceki int3 tuzakli denemeden farkli: dallanma degil, kontrolun BASLATILDIGI yer kapandi.',
'- sandbox11: `Credentials::GetRESIds` -> false, `CanCreateProcessInNewUserNS` -> false (zygote yolunda degil).',
'',
].join('\n');
if (!ls.includes('61 patch** (25 kategori, 306 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
