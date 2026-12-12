const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **53 patch**, 19 kategori, 272 bayt değişiklik, 0 çakışma.');

const section = [
  '',
  '## Safe Browsing: karar **üreticisi** etkisizleştirildi (security6, 4 patch)',
  '',
  'Engelleme dalına (`BrowserURLLoaderThrottle`) müdahale int3 tuzaklarına takıldı ve',
  'çöktü (bkz. aşağıdaki not). Bunun yerine kararın **üretildiği** yeri kapatıldı:',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `SBLocalDatabaseManager::CheckBrowseUrl` | ' + BT + '0xe878820' + BT + ' | daima "kontrol gerekmiyor" → hiçbir URL tehlikeli ilan edilemez |',
  '| `SBLocalDatabaseManager::CheckDownloadUrl` | ' + BT + '0xe878d00' + BT + ' | daima "kontrol gerekmiyor" → tehlikeli indirme koruması veritabanı kısmı devre dışı |',
  '| `SBLocalDatabaseManager::CheckExtensionIDs` | ' + BT + '0xe878e70' + BT + ' | daima "kontrol gerekmiyor" |',
  '| `SBLocalDatabaseManager::CheckUrlForSubresourceFilter` | ' + BT + '0x74b5e90' + BT + ' | daima "kontrol gerekmiyor" |',
  '',
  'Kaynak: `components/safe_browsing/core/browser/db/sb_local_database_manager.cc` —',
  'hepsi `bool` dönüyor ve `!enabled_` (veritabanı hazır değil) yolunda zaten `true`',
  'dönüyorlar; patch bu durumu **kod seviyesinde** sabitler. ABI riski yok (bool dönüşü).',
  '',
  '## Sandbox: dosya sistemi izolasyonu da kapatıldı (sandbox8, 3 patch)',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `Credentials::DropFileSystemAccess` | ' + BT + '0xd92cdc0' + BT + ' | daima "başarılı" → `chroot("/proc/self/fdinfo/")` ve `chdir("/")` **hiç yapılmaz** |',
  '| `Credentials::SetCapabilities` | ' + BT + '0xd92cc40' + BT + ' | daima "başarılı" → yetki zincirinin dış ucu da etkisiz |',
  '| `Credentials::SetGidAndUidMaps` (2. kopya) | ' + BT + '0xd92cb10' + BT + ' | daima "başarılı" → `/proc/self/{uid,gid}_map` hiç yazılmaz |',
  '',
  '## Toplam sandbox kapsamı (19 kategori, 53 patch)',
  '',
  '| Alan | Durum |',
  '|------|-------|',
  '| "no-sandbox" bayrağı | daima true (sandbox2, 10 patch) |',
  '| `SandboxLinux::PreinitializeSandbox` / `InitializeSandbox` | InitializeSandbox → false (sandbox7) |',
  '| seccomp-BPF politikası / `SetuidSandboxClient` / `SyscallBrokerHost` | boşaltıldı (sandbox.json) |',
  '| `PR_SET_NO_NEW_PRIVS` | çağrılmıyor (sandbox3) |',
  '| `MoveToNewUserNS` (CLONE_NEWUSER) | false (sandbox5) |',
  '| yetki (capability) yönetimi | `SetCapabilitiesOnCurrentThread`, `HasAnyCapability`, `SetCapabilities`, `DropAllCapabilitiesOnCurrentThread` → etkisiz (sandbox6/7/8) |',
  '| uid/gid map yazımı | her iki kopya → etkisiz (sandbox6/8) |',
  '| dosya sistemi izolasyonu (chroot) | `DropFileSystemAccess` → etkisiz (sandbox8) |',
  '| `chrome-sandbox` SUID yardımcısı | kopyadan **fiziksel olarak silindi** |',
  '| namespace_sandbox sinyal işleyicisi | etkisiz (sandbox.json) |',
  '',
  'Kanıt: `sandbox_audit` (15+ süreç: `ns/user` kabukla aynı, Seccomp/NoNewPrivs/CapEff 0) +',
  '`sandbox_strace` (tüm sayaçlar 0; `capget/capset/chroot/fchdir` dahil).',
  '',
].join('\n');
if (!proj.includes('## Safe Browsing: karar **üreticisi** etkisizleştirildi')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **53 patch** (19 kategori, 272 bayt). SB kararinin URETICISI kapatildi (security6, 4 patch):',
'  `SBLocalDatabaseManager::CheckBrowseUrl` / `CheckDownloadUrl` / `CheckExtensionIDs` /',
'  `CheckUrlForSubresourceFilter` -> daima "kontrol gerekmiyor" -> hicbir URL/indirme tehlikeli',
'  ilan edilemez (bool donus, ABI riski yok).',
'- Sandbox8 (3 patch): `Credentials::DropFileSystemAccess` -> chroot/chdir HIC yapilmaz;',
'  `SetCapabilities` ve `SetGidAndUidMaps` (2. kopya) etkisiz.',
'- SB engelleme dalini elle atlamak int3 tuzaklarina takildi (onceki tur) -> ureticiden',
'  kapatmak daha guvenli ve daha temiz.',
'',
].join('\n');
if (!ls.includes('53 patch** (19 kategori, 272 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
