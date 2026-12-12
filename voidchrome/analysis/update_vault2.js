const fs = require('fs');
const BASE = '/home/void0x14/Documents/Void0x14OS';
const BT = String.fromCharCode(96);

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');

proj = proj.replace(
  /- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **39 patch**, 14 kategori, 217 bayt değişiklik, 0 çakışma.'
);
proj = proj.replace(
  /- Regresyon: \*\*\d+\/\d+ geçiyor\*\* \(`analysis\/run_regression\.sh`\)\./,
  '- Regresyon: **20/20 geçiyor** (' + BT + 'analysis/run_regression.sh' + BT + ', 10 bölüm).\n' +
  '- **Otomatik güncelleme tamamen kapalı** (netlog kanıtı): 70 sn ağ izinde\n' +
  '  ' + BT + 'service/update2' + BT + ' isteği **0**, ' + BT + 'crx/blobs' + BT + ' indirmesi **0**.'
);

const updSection = [
  '',
  '## Otomatik güncelleme (Chromium 157 mimarisi + ölçüm)',
  '',
  'Chromium 157\'de üç ayrı güncelleme hattı var; üçü de kapatıldı:',
  '',
  '| Hat | Kaynak | Patch |',
  '|-----|--------|-------|',
  '| Tarayıcı uygulama güncellemesi (Omaha XML) | ' + BT + 'chrome/browser/browser_process_impl.cc' + BT + ' (' + BT + 'StartAutoupdateTimer' + BT + ' 1439, ' + BT + 'OnAutoupdateTimer' + BT + ' 1987) | ' + BT + 'update.json' + BT + ' (4) |',
  '| Omaha gönderimi | ' + BT + 'components/update_client/request_sender.cc' + BT + ' (' + BT + 'SendInternal' + BT + ' 252, ' + BT + 'HandleSendError' + BT + ' 367) | ' + BT + 'update.json' + BT + ' |',
  '| Bileşen (component) güncelleme | ' + BT + 'components/component_updater/component_updater_service.cc' + BT + ' (' + BT + 'CrxUpdateService::Start' + BT + ' 179, ' + BT + 'CheckForUpdates' + BT + ' 458, ' + BT + 'OnDemandUpdate' + BT + ' 391) | ' + BT + 'update2.json' + BT + ' (2), ' + BT + 'update5.json' + BT + ' (1) |',
  '| Güncelleme görev hattı | ' + BT + 'components/update_client/update_client.cc' + BT + ' (' + BT + 'UpdateClientImpl::RunTask' + BT + ' 155) | ' + BT + 'update3.json' + BT + ' (1) |',
  '| Eklenti güncelleme zamanlayıcısı | ' + BT + 'chrome/browser/extensions/updater/extension_updater.cc' + BT + ' (' + BT + 'CheckSoon' + BT + ' 280, ' + BT + 'ScheduleNextCheck' + BT + ' 259) | ' + BT + 'update4.json' + BT + ' (2) |',
  '| Eklenti manifest/CRX trafiği | ' + BT + 'extensions/browser/updater/extension_downloader.cc' + BT + ' (' + BT + 'CreateManifestLoader' + BT + ' 489, ' + BT + 'StartExtensionLoader' + BT + ' 1258) | ' + BT + 'update6.json' + BT + ' (2) |',
  '',
  'Ölçüm yöntemi: ' + BT + 'analysis/update_probe.js' + BT + ' → 70 sn ' + BT + '--log-net-log' + BT + ' → netlog\'da',
  BT + 'service/update2' + BT + ' ve ' + BT + 'crx/blobs' + BT + ' sayacı. Kapatılmadan önce 7 istek + 19 CRX indirmesi',
  'görülüyordu; şimdi **0 / 0**.',
  '',
  'Not: ' + BT + 'chrome/browser/browser_process_impl.cc' + BT + ' hattı tarayıcının kendi güncellemesini',
  'başlatır; ' + BT + 'components/update_client' + BT + ' ise hem bileşen hem eklenti hattının ortak',
  'ağ katmanıdır. İkisi birlikte kesilince hiçbir Omaha isteği gitmiyor.',
  '',
].join('\n');
if (!proj.includes('## Otomatik güncelleme (Chromium 157')) {
  proj = proj.replace('\n## Sıradaki', updSection + '\n## Sıradaki');
}

const traps = [
  '9. **merge.js eşit-uzunluk kuralı**: patch ' + BT + 'original' + BT + ' ve ' + BT + 'replacement' + BT + ' bayt sayısı',
  '   eşit değilse patch **uygulanmaz** ve "red=N" olarak sayılır — hata vermez, sessizce',
  '   geçer. ' + BT + 'update2.json' + BT + ' ilk yazıldığında 4 bayt → 3 bayt eşleşmediği için 2 patch',
  '   "red" oldu, sayı 31\'de kaldı. Her patch yazımında uzunluk eşitliği kontrol edilmeli.',
  '10. **Ölçüm tuzağı**: ' + BT + 'analysis/sandbox_audit.sh' + BT + ' ve ' + BT + 'strace' + BT + ' script\'leri ' + BT + 'voidchrome' + BT + '\'u',
  '    ' + BT + 'testbuild/' + BT + '\'e **kopyalamadan** çalıştırılırsa bayat binary ölçülür.',
  '',
].join('\n');
if (!proj.includes('9. **merge.js eşit-uzunluk')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', traps + '\n## Ölçülen güvenlik yolları');
}

proj = proj.replace(
  /\| Tehlikeli indirme koruması \| \.exe indirme denemesi \| ölçülemedi \(indirme sayfada değil\) \|/,
  '| Tehlikeli indirme koruması | ' + BT + '.exe/.zip/.jar/.bin' + BT + ' CDP indirme olayları | engel **yok** (' + BT + 'state=completed' + BT + ', hepsi indi) |\n' +
  '| Otomatik güncelleme | 70 sn netlog | **engel yok**: ' + BT + 'service/update2' + BT + ' 0, ' + BT + 'crx/blobs' + BT + ' 0 |'
);
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **Otomatik guncelleme tamamen kapandi** (39 patch, 217 bayt). Chromium 157 uc ayri hat vardi:',
'  tarayici uygulama guncellemesi (' + BT + 'BrowserProcessImpl::StartAutoupdateTimer' + BT + '),',
'  bilesen guncellemesi (' + BT + 'CrxUpdateService::Start' + BT + '/' + BT + 'CheckForUpdates' + BT + '),',
'  eklenti guncellemesi (' + BT + 'ExtensionUpdater::CheckSoon' + BT + '/' + BT + 'ScheduleNextCheck' + BT + ' +',
'  ' + BT + 'ExtensionDownloader::CreateManifestLoader' + BT + '/' + BT + 'StartExtensionLoader' + BT + ') ve ortak Omaha',
'  gonderim katmani (' + BT + 'RequestSender::SendInternal' + BT + ', ' + BT + 'UpdateClientImpl::RunTask' + BT + '). Hepsi bosaltildi.',
'- **Olcum**: 70 sn ' + BT + '--log-net-log' + BT + ' -> ' + BT + 'service/update2' + BT + ' istegi **0**, ' + BT + 'crx/blobs' + BT + ' indirmesi **0**',
'  (kapali iken 7 istek + 19 CRX vardi). Regresyona 10. bolum olarak eklendi.',
'- Tuzak: ' + BT + 'merge.js' + BT + ' original/replacement bayt sayisi esit degilse patch' + BT + 'i **uygulamaz**,',
'  "red=N" diye sayip sessizce gecer. Uzunluk esitligi her patch yaziminda kontrol edilmeli.',
'',
].join('\n');
if (!ls.includes('Otomatik guncelleme tamamen kapandi')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
