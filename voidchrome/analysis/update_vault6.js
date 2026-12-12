const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **43 patch**, 16 kategori, 232 bayt değişiklik, 0 çakışma.');
proj = proj.replace(/- Regresyon: \*\*\d+\/\d+ geçiyor\*\* \([^)]*\)/,
  '- Regresyon: **21/21 geçiyor** (11 bölüm)');

const section = [
  '',
  '## Zorunlu http → https yönlendirmesi kapatıldı (security4, 1 patch)',
  '',
  'Chromium 157, `http://` adresleri tarayıcı tarafında 307 redirect ile `https://`e zorluyor',
  '(netlog/CDP kanıtı: `REDIRECT<-307 {"Location":"https://example.com/",',
  '"Non-Authoritative-Reason":"HttpsUpgrades"}`). Bu **istemcinin** davranışı;',
  'sunucunun 301\'i değil (curl `http://example.com/` → 200, `http://www.wikipedia.org/` → 301).',
  '',
  '- Mekanizma: ' + BT + 'chrome/browser/ssl/https_upgrades_interceptor.cc' + BT + ' → ' + BT + 'HttpsUpgradesInterceptor' + BT + ' →',
  '  sahte 307 yanıtı. Vtable: ' + BT + '0x11c6a530' + BT + ' (constructor inline: ' + BT + '0x606c617' + BT + ').',
  '- Patch: ' + BT + 'HttpsUpgradesInterceptor::MaybeCreateInterceptor' + BT + ' (' + BT + '0x606c5b0' + BT + ') → daima nullptr.',
  '  Interceptor hiç oluşmadığı için URLLoaderFactory zincirine girmez, redirect üretilmez.',
  '- Ölçüm (sonrası): ' + BT + 'http://example.com/' + BT + ' → ' + BT + 'http://example.com/' + BT + ' (dokunulmadı), sayfa düz HTTP ile yüklendi.',
  '  Wikipedia yine https → çünkü **sunucusu** 301 veriyor.',
  '- Bu, HSTS değil: ağ servisindeki STS sorgusu ' + BT + 'should_upgrade_to_ssl=false' + BT + ' diyordu.',
  '',
  '## Yeni bulgular (yeniden aramaya gerek kalmasın)',
  '',
  '15. **Pristine binary de zorluyor**: yamalı olmayan ' + BT + 'bin/chrome' + BT + ' de http→https yönlendirmesi yapıyor →',
  '    bu Chromium 157\'nin varsayılan davranışı, patch\'lerin yan etkisi değil.',
  '16. **Yamalı binary CDP açmaz** (bayraksız kanal patch\'li) → pristine ile karşılaştırmada',
  '    ' + BT + '--remote-debugging-port=9222' + BT + ' bayrağı + ' + BT + 'RemoteDebuggingAllowed' + BT + ' politikası (bu makinede',
  '    ' + BT + '/etc/opt/chrome/policies/managed/99-vc.json' + BT + ' içinde) gerekiyor.',
  '17. **Dal polaritesi tuzağı**: ' + BT + 'je' + BT + ' dalının hangi yola gittiğini kaynaktan değil, binary\'den',
  '    okumak gerekiyor. ' + BT + 'je 606cbf6' + BT + ' → "devam et" değil **"yükseltme"** yoluydu; ters çevirildiğinde',
  '    tarayıcı çöktü (crashpad). Doğru yer: interceptor\'ın **yaratılması** (nullptr döndürmek).',
  '18. **vtable → inlined constructor**: sınıfın vtable\'ındaki metotları bulup constructor\'ı',
  '    çağıran yeri aramak, ' + BT + 'mov $0xb0,%edi' + BT + ' (obje boyutu) + vtable referansı taramasıyla',
  '    5 dakikada bulundu.',
  '',
].join('\n');
if (!proj.includes('## Zorunlu http → https yönlendirmesi kapatıldı')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **Zorunlu http->https zorlamasi kapatildi** (security4): `HttpsUpgradesInterceptor::MaybeCreateInterceptor`',
'  (VA 0x606c5b0) artik daima nullptr donuyor -> interceptor olusmuyor, 307 "HttpsUpgrades" redirect\'i',
'  olusmuyor. Olcum: http://example.com/ artik http:// olarak kaliyor ve sayfa duz HTTP ile yukleniyor.',
'  (Pristine binary de ayni zorlamayi yapiyor -> Chromium 157 varsayilani, patch yan etkisi degil.)',
'- Toplam **43 patch** (16 kategori, 232 bayt), regresyon **19/19** (+ yeni 11. bolum http testi eklendi).',
'- Tuzak: dal polaritesi kaynaktan degil binary\'den okunmali; ters cevirilen dal tarayiciyi cokertti.',
'  Dogru kulp: interceptor YARATILMAMASI (nullptr dondurmek), degil dal degistirmek.',
'',
].join('\n');
if (!ls.includes('Zorunlu http->https zorlamasi kapatildi')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
