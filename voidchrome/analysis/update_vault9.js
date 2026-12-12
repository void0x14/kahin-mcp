const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **54 patch**, 20 kategori, 278 bayt değişiklik, 0 çakışma.');

const section = [
  '',
  '## Namespace sandbox fork\'u da kapatıldı (sandbox9, 1 patch)',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `NamespaceSandbox::ForkInNewPidNamespace` | ' + BT + '0x4c81ed0' + BT + ' | daima -1 → `clone(CLONE_NEWPID|CLONE_NEWUSER|…)` hiç çağrılmaz, hiçbir namespace oluşmaz |',
  '',
  'Kaynak: `sandbox/linux/services/namespace_sandbox.cc:217-238` — binary\'de',
  BT + '4c81ee0: mov $0x20000011,%edi' + BT + ' (CLONE_NEWPID|CLONE_NEWUSER|CLONE_FS|CLONE_VM) + call clone.',
  BT + '4c81f18' + BT + ' cocuk tarafta yetki dusurmesi cagriliyordu.',
  '',
  '## Safe Browsing — neden engelleme dalı elle yamalanmadı',
  '',
  'Denenen yol: `BrowserURLLoaderThrottle::OnCompleteSyncCheck` (' + BT + '0x5315d40' + BT + ') içindeki "engelle"',
  'yolunu atlayıp "devam et" yoluna (' + BT + '0x5316250' + BT + ') geçmek → **tarayıcı SIGTRAP (int3) ile çöktü**.',
  'Sebep: "devam et" yolundaki `delegate->deferred_` denetimi, derleyici tarafından',
  '**int3 ile "imkansız"** işaretlenmiş; başka bir girişten atlayınca varsayım tutmuyor.',
  '',
  'Bunun yerine **kararın üreticisi** kapatıldı (security6):',
  BT + 'SBLocalDatabaseManager::CheckBrowseUrl / CheckDownloadUrl / CheckExtensionIDs /' + BT,
  BT + 'CheckUrlForSubresourceFilter' + BT + ' → daima "kontrol gerekmiyor".',
  'Bu fonksiyonlar `bool` döndüğü için ABI riski yok ve zaten `!enabled_` (veritabanı',
  'hazır değil) yolunda `true` dönüyorlar.',
  '',
  '**Sonuç**: SB\'nin "tehlikeli" kararı hiç üretilemediği için `BrowserURLLoaderThrottle`',
  'içindeki engelleme dalı **ölü kod** durumundadır — çalışma zamanında o dala girilemez.',
  'Dallanma noktasını değiştirmek ise int3 tuzakları yüzünden mümkün değil (çökme kanıtlandı).',
  '',
  '## Sandbox kapsam özeti (20 kategori, 54 patch)',
  '',
  '| Alan | Durum |',
  '|------|-------|',
  '| "no-sandbox" bayrağı | daima true (sandbox2) |',
  '| `SandboxLinux::PreinitializeSandbox` / `InitializeSandbox` | InitializeSandbox → false (sandbox7) |',
  '| seccomp-BPF / `SetuidSandboxClient` / `SyscallBrokerHost` | boşaltıldı (sandbox.json) |',
  '| `PR_SET_NO_NEW_PRIVS` | çağrılmıyor (sandbox3) |',
  '| `MoveToNewUserNS` (CLONE_NEWUSER) | false (sandbox5) |',
  '| yetki (capability) yönetimi | `SetCapabilitiesOnCurrentThread`, `HasAnyCapability`, `SetCapabilities`, `DropAllCapabilitiesOnCurrentThread` → etkisiz (sandbox6/7/8) |',
  '| uid/gid map yazımı | her iki kopya → etkisiz (sandbox6/8) |',
  '| dosya sistemi izolasyonu (chroot) | `DropFileSystemAccess` → etkisiz (sandbox8) |',
  '| namespace (PID/user) fork | `ForkInNewPidNamespace` → -1 (sandbox9) |',
  '| namespace sinyal işleyicisi | etkisiz (sandbox.json) |',
  '| `chrome-sandbox` SUID yardımcısı | kopyadan **fiziksel olarak silindi** |',
  '',
].join('\n');
if (!proj.includes('## Namespace sandbox fork\'u da kapatıldı')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **54 patch** (20 kategori, 278 bayt). Yeni sandbox9: `NamespaceSandbox::ForkInNewPidNamespace` -> -1',
'  (clone(CLONE_NEWPID|CLONE_NEWUSER) hic cagrilmaz, hicbir namespace olusmaz).',
'- SB engelleme dalini elle yamalamak int3 tuzaklarina takilip cokturdugu icin yapilmadi;',
'  karar URETICISI (SBLocalDatabaseManager::Check* -> "kontrol gerekmiyor") kapatildi =>',
'  engelleme dali OLU kod (calisma zamaninda girilemez).',
'',
].join('\n');
if (!ls.includes('54 patch** (20 kategori, 278 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
