const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(/- \*\*\d+ patch\*\*, \d+ kategori, \d+ bayt değişiklik, 0 çakışma\./,
  '- **71 patch**, 31 kategori, 347 bayt değişiklik, 0 çakışma.');
proj = proj.replace(/- Regresyon: \*\*\d+\/\d+ geçiyor\*\* \([^)]*\)/,
  '- Regresyon: **21/21 geçiyor** (11 bölüm) + tam doğrulama 21/21');

const section = [
  '',
  '## Yeni ölçüm aracı: UD2 ile runtime erişilebilirlik (analysis/ud2_probe.js)',
  '',
  'Bu turda gdb denemesi (Chrome gdb altında açılmıyor) yerine **çalışan** bir yöntem',
  'bulundu: seçilen fonksiyonun ilk 2 baytı `ud2` (SIGILL) ile değiştirilip',
  '`testud2/` altına yazılıyor. Çalışma zamanında **çağrılan** fonksiyon anında SIGILL',
  'ile öldürüyor; **çağrılmayan** hiçbir iz bırakmıyor.',
  '',
  '- `analysis/ud2_probe.js` — ud2 işaretleme (testud2/ dizinine yazar, testbuild\'e dokunmaz)',
  '- `analysis/ud2_reach.sh <VA>...` — tek tek ölçüm (`analysis/reach_table.txt` çıktısı)',
  '- `analysis/ud2_group.sh <json>` — grubun tamamını birden deneme',
  '- `analysis/reach_table.md` — ölçülen sonuç tablosu (sandbox + güvenlik envanteri)',
  '',
  '**Sonuç**: linkli sandbox kodunun çoğu (cold fragment\'ler, ölü dallar) çalışma',
  'zamanında **hiç çağrılmıyor**. Çağrılanlar: `IsSingleThreadedImpl` (→ sandbox15 ile',
  'kapatıldı), `StopThreadAndEnsureNotCounted` (thread durdurma zorunlu — GPU buna bağlı),',
  '`SandboxLinux` singleton ctor\'u (durum gerekli), `ProcUtil` zygote-fork yolu.',
  '',
  '## Kapatılan iki yeni kalem (security12 + sandbox15, 3 patch)',
  '',
  '| Fonksiyon | VA | Etki |',
  '|-----------|----|-------|',
  '| `DownloadProtectionService::ParseManualBlocklistFlag` | ' + BT + '0x6d61850' + BT + ' | SB elle indirme engelleme listesi hiç yüklenmez |',
  '| `V4UpdateProtocolManager::ScheduleNextUpdateAfterInterval` | ' + BT + '0xe885620' + BT + ' | SB tehdit-listesi yenileme zamanlayıcısı hiç kurulmaz |',
  '| `ThreadHelpers::IsSingleThreadedImpl` | ' + BT + '0x5d1de20' + BT + ' | süreç "tek iş parçacığı" kontrolü kalkar → iş parçacığı kısıtı uygulanmaz, "multiple threads" çökme yolu da tetiklenemez |',
  '',
  '## Araç tuzakları (yeni)',
  '',
  '21. **ud2 probu için `testud2/` dizini gerekir** ve içine `chrome-tree/*` dosyalarının',
  '    **symlink**\'leri konmalı (icu/pak dosyaları yan yolda olmazsa Chrome açılmaz:',
  '    "Invalid file descriptor to ICU data received").',
  '22. **ud2 işareti `testbuild/`\'e yazılırsa** regresyonu bozar → ayrı dizin kullan.',
  '23. **SIGILL tespiti log\'dan yapılır**, "core dumped" mesajı bash\'e düşer; Chrome\'ın',
  '    kendi stderr\'ine yazılan log dosyası taranmalı.',
  '24. **Aynı anda iki Chrome 9222 portunu paylasir** → testler birbirine girer.',
  '',
].join('\n');
if (!proj.includes('## Yeni ölçüm aracı: UD2 ile runtime erişilebilirlik')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- **71 patch** (31 kategori, 347 bayt). Yeni: security12 (SB elle indirme engelleme listesi',
'  + v4 tehdit-listesi zamanlayicisi kapatildi) ve sandbox15 (surec "tek is parcacigi" kontrolu',
'  kaldirildi -> is parcacigi kisiti ve "multiple threads" cokme yolu yok).',
'- **Calisan yeni olcum araci**: ud2 (SIGILL) ile runtime erisilebilirlik. `analysis/ud2_probe.js`',
'  + `ud2_reach.sh` + `ud2_group.sh`; sonuc `analysis/reach_table.md`. gdb denemesi calismiyordu',
'  (Chrome gdb altinda acilmiyor), bu yontem calisiyor.',
'- Olcum: linkli sandbox kodunun cogu (cold fragment) calisma zamaninda HIC cagrilmiyor.',
'  Cagrilanlar: IsSingleThreadedImpl (kapatildi), StopThreadAndEnsureNotCounted (thread durdurma',
'  zorunlu -> GPU buna bagli), SandboxLinux singleton ctor\'u (durum gerekli), proc_util zygote yolu.',
'- Tuzak: ud2 probu icin ayri dizin (testud2/) + chrome-tree symlink\'leri (yoksa ICU hatasi).',
'',
].join('\n');
if (!ls.includes('71 patch** (31 kategori, 347 bayt)')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
