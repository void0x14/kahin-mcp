const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **46 patch**, 17 kategori, 244 bayt değişiklik, 0 çakışma.');

const section = [
  '',
  '## Sandbox: kalan giriş noktaları da kapatıldı (sandbox7, 3 patch)',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `SandboxLinux::InitializeSandbox` | ' + BT + '0x5d1ce80' + BT + ' | daima false (= kNoSandbox yolu, birebir aynı) → sandbox politikası hiç kurulmaz |',
  '| `Credentials::DropAllCapabilitiesOnCurrentThread` | ' + BT + '0x5d1dc60' + BT + ' | daima "başarılı" → yetki düşürme zinciri etkisiz |',
  '| `Credentials::SetCapabilitiesOnCurrentThread` | ' + BT + '0xd92cb60' + BT + ' | daima "başarılı" → hiçbir yetki değiştirilmez |',
  '',
  'Kanıt: sandbox_audit (13+ süreç, hepsi 0) + sandbox_strace (tüm sayaçlar 0,',
  'prctl türleri sadece PR_GET_NAME/PR_SET_NAME/PR_SET_PTRACER/PR_SET_VMA).',
  '',
  '## Safe Browsing: engelleme dalına müdahale **çöktü** (geri alındı)',
  '',
  '- `BrowserURLLoaderThrottle::OnCompleteSyncCheck` (VA ' + BT + '0x5315d40' + BT + ') içinde "engelle" yolu',
  '  (' + BT + '0x5315df3' + BT + ' → ' + BT + 'CancelWithError' + BT + ' → ' + BT + 'blocked_=true' + BT + ') bulundu ve "devam et" yoluna',
  '  (' + BT + '0x5316250' + BT + ' → ' + BT + 'delegate->Resume()' + BT + ') atlanması denendi.',
  '- **Sonuç: tarayıcı SIGTRAP (int3) ile çöktü.** Sebep: "devam et" yolundaki iki denetim',
  '  (delegate null / delegate->deferred_) derleyici tarafından **int3 ile "imkansız"** işaretlenmiş;',
  '  engelleme yolundan atlayınca bu varsayım tutmuyor → trap.',
  '- Patch **geri alındı** (yanlış varsayımla crash riski kabul edilmedi).',
  '- SB zaten ölçümle tamamen etkisiz: 70 sn netlog\'da **0 SB isteği** (liste hiç inmiyor →',
  '  kontrol "güvenli" dönüyor → engel yok), tehlikeli indirme koruması da engel değil.',
  '',
  '## Yeni tuzaklar',
  '',
  '19. **Derleyici "imkansız" işaretleri (int3/ud2)**: Chromium `-fno-...` ile derlenirken',
  '    bazı dallar `int3` ile işaretlenir ("derleyici bunun imkansız olduğunu kanıtladı").',
  '    O dallara **başka bir yoldan** atlamak runtime\'da SIGTRAP üretir. Kod okurken',
  '    `int3`/`ud2` görülürse o yolun sadece belli bir giriş noktasından gelebileceğini varsay.',
  '20. **Duplicate patch tuzağı (tekrar)**: `namespace_sandbox.cc` fonksiyonu ' + BT + '0x4c81ba0' + BT + ' (VA) →',
  '    dosya ofseti ' + BT + '0x4c80ba0' + BT + '; merge "b001c390 bulundu" diyerek çakışma verdi →',
  '    zaten ' + BT + 'sandbox.json' + BT + ' tarafından yamalanmıştı. **VA ile dosya ofsetini karıştırma.**',
  '',
].join('\n');
if (!proj.includes('## Sandbox: kalan giriş noktaları da kapatıldı')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **46 patch** (17 kategori, 244 bayt). Yeni sandbox7 (3 patch): `SandboxLinux::InitializeSandbox` -> false,',
'  `Credentials::DropAllCapabilitiesOnCurrentThread` / `SetCapabilitiesOnCurrentThread` -> basarili.',
'- SB engelleme dalini atlamayi denedim -> **tarayici SIGTRAP ile coktu**: "devam et" yolundaki',
'  denetimler derleyici tarafindan int3 ile "imkansiz" isaretlenmis, baska bir yoldan atlama trap uretiyor.',
'  Patch geri alindi; SB zaten olcumle etkisiz (0 ag istegi, hic engel yok).',
'- Tuzak: derleyici int3/ud2 isaretledigi dallara baska yoldan atlamak SIGTRAP uretir.',
'  VA ile dosya offsetini karistirma (0x4c81ba0 -> off 0x4c80ba0; duplicate patch yakalandi).',
'',
].join('\n');
if (!ls.includes('46 patch** (17 kategori, 244 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
