const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');

proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **42 patch**, 15 kategori, 229 bayt değişiklik, 0 çakışma.');

const section = [
  '',
  '## Sandbox: yetki ve kimlik-haritasi kodları da kapatıldı (sandbox6, 3 patch)',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `Credentials::SetCapabilitiesOnCurrentThread` | ' + BT + '0x5d1ded0' + BT + ' | daima "başarılı" → ' + BT + 'capset' + BT + ' syscall\'u hiç çağrılmaz |',
  '| `Credentials::HasAnyCapability` | ' + BT + '0xd92cc80' + BT + ' | daima false → ' + BT + 'capget' + BT + ' sorgusu hiç yapılmaz |',
  '| `Credentials::SetGidAndUidMaps` | ' + BT + '0xd92cf00' + BT + ' | daima "başarılı" → ' + BT + '/proc/self/uid_map' + BT + '/' + BT + 'gid_map' + BT + ' dosyalarına hiç yazılmaz |',
  '',
  'Kanıt (strace, 42 patch\'li binary): ' + BT + 'NO_NEW_PRIVS' + BT + ' 0 · ' + BT + 'seccomp()' + BT + ' 0 · ' + BT + 'setuid/setgid/setres*' + BT + ' 0 ·',
  BT + 'unshare()' + BT + ' 0 · ' + BT + 'CLONE_NEWUSER' + BT + ' 0 · ' + BT + 'pivot_root' + BT + ' 0 · ' + BT + 'capget/capset' + BT + ' 0 · ' + BT + 'chroot/fchdir' + BT + ' 0.',
  '',
  '## Ölçülen güvenlik yolları — Safe Browsing ve tehlikeli indirme',
  '',
  '- **Safe Browsing**: 70 sn netlog içinde **tek bir SB isteği yok** (' + BT + 'safebrowsing.googleapis.com' + BT + ' 0, ' + BT + 'sb-ssl' + BT + ' 0, SB blob 0).',
  '  SB listesi hiç indirilmediği için SB motoru elimizde veri yok → kontrol "güvenli" dönüyor →',
  '  **engel üretemiyor**. SB test sayfası (malware.html) açıldı, sorunsuz yüklendi.',
  '- **Tehlikeli indirme koruması**: ' + BT + '.exe/.zip/.jar/.bin' + BT + ' → CDP ' + BT + 'Browser.downloadProgress' + BT + ' olayı ' + BT + 'state=completed' + BT + ' (hepsi indi). Engel yok.',
  '- SB *kodu* binary\'de duruyor; engelleme kararı (' + BT + 'BaseUIManager::DisplayBlockingPage' + BT + ' 0xa581fe0,',
  '  ' + BT + 'BrowserURLLoaderThrottle::BlockUrlLoader' + BT + ') callback sözleşmesi gereği "engelle" değil "devam et"',
  '  ayrımı yapıyor; bu yolları atlamak navigasyonu **askıda** bırakır (daha kötü). Ölçüm zaten engel yok',
  '  olduğu için risk alınmadı — elle birleştirilmiş bir patch, kanıtsız iyileştirmeden iyidir.',
  '',
  '## HTTP → HTTPS zorlama (Chromium 157)',
  '',
  '- Ölçüm: ' + BT + 'http://example.com|org|net/' + BT + ' → ' + BT + 'https://' + BT + 'e **zorlanıyor**; ' + BT + 'http://127.0.0.1/' + BT + ' **değişmiyor** (localhost muaf).',
  '  Wikipedia ' + BT + 'http://' + BT + ' kendi sunucusundan 301 veriyor (Chrome\'ın işi değil).',
  '- Mekanizma: ' + BT + 'HttpsFirstMode' + BT + ' ayarı + ' + BT + 'HttpsUpgrades' + BT + ' politikası (degerler: ' + BT + 'RequireHttpsOrHttp' + BT + ', ' + BT + 'RequireHttpsOrLocalhost' + BT + ', ' + BT + 'FallbackToHttp' + BT + ').',
  '  Karar fonksiyonu ' + BT + '0xbcfd190' + BT + ' ("https_only_mode_enabled" pref\'i okuyor) ama dönüş değeri',
  '  çağıran tarafından kullanılmıyor → ölçümde fark yaratmayan patch denemeleri geri alındı.',
  '  İlgili dosya: ' + BT + 'chrome/browser/ssl/typed_navigation_upgrade_throttle.cc' + BT + ' (' + BT + 'FallbackToHttp' + BT + ' 0xbcfc820).',
  '- Etki düşük: sayfa yine açılıyor, sadece şema https\'e çevriliyor.',
  '',
  '## Araç tuzakları (yeniden bulmaya gerek kalmasın)',
  '',
  '12. **awk + readelf**: ' + BT + 'strtonum($1)' + BT + ' "0x" öneki olmayan onaltılık dizeleri **ondalık** sanır →',
  '    relocation sorguları boş döner. Doğrusu: ' + BT + 'strtonum("0x"$1)' + BT + '.',
  '13. **vtable okuma**: vtable girdileri dosyada 0\'dır; RELATIVE relocation addend\'lerinden okunmalı',
  '    (' + BT + 'readelf -rW' + BT + ' + awk).',
  '14. **readelf -r çıktısı**: ' + BT + 'R_X86_64_RELATIVE' + BT + ' satırının son alanı addend (fonksiyon adresi).',
  '',
].join('\n');

if (!proj.includes('## Sandbox: yetki ve kimlik-haritasi kodlari da kapatildi')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **42 patch** (15 kategori, 229 bayt), regresyon **19/19**. Yeni: sandbox6 (3 patch) —',
'  `SetCapabilitiesOnCurrentThread` / `HasAnyCapability` / `SetGidAndUidMaps` etkisiz;',
'  strace\'te capget/capset/chroot/fchdir de 0.',
'- Safe Browsing **hic ag yapmiyor** (netlog: SB istegi 0) → SB listesi yok → motor engel uretemiyor.',
'  Tehlikeli indirme korumasi da engel degil (indirmeler state=completed).',
'- Chromium 157\'de http→https zorlama var (localhost muaf, example.* zorlaniyor); karar',
'  fonksiyonu 0xbcfd190 ama cagrani tarafindan kullanilmiyor → denenen patch\'ler etkisiz oldu, geri alindi.',
'- Tuzak: awk `strtonum($1)` onaltilik diziyi ondalik sanar → relocation sorgulari bos doner;',
'  `strtonum("0x"$1)` kullan. Vtable girdileri dosyada 0 → RELATIVE relocation addend\'inden okunur.',
'',
].join('\n');
if (!ls.includes('42 patch** (15 kategori, 229 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
