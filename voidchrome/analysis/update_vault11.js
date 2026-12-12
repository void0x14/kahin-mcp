const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');

const section = [
  '',
  '## SUID başlatma yolu denemesi — **çöktü, geri alındı**',
  '',
  '`SetuidSandboxHost` içindeki SUID yardımcısı başlatma yolu (`0x5c570b0`; `GetSandboxBinaryPath`',
  'çağrısını içeriyor) boşaltıldı → Chrome **FATAL: Cannot communicate with zygote** ile',
  'açılmadı (`zygote_communication_linux.cc:291`).',
  '',
  '**Öğrenilen**: bu yol "ölü kod" değil — zygote ile iletişimde **canlı** olarak kullanılıyor',
  '(sandbox kapatılmış olsa bile süreç başlatma/handshake yolu bu fonksiyondan geçiyor).',
  'Bu yüzden zorlanmadı; 55 patchlik doğrulanmış duruma geri alındı.',
  '',
  'Aynı şekilde `SandboxLinux::StopThreadAndEnsureNotCounted` (`0x5d1b530`) no-op denemesi de',
  'GPU process\'ini `exit_code=133` (SIGTRAP) ile öldürdüğü için yamalanmadı.',
  '',
  '**Kalıcı kalan kapsam**:',
  '',
  '- `chrome-sandbox` SUID yardımcısı → kopyadan **fiziksel olarak silindi** (dosya yok, exec yok)',
  '- `SetuidSandboxClient` → boşaltıldı (sandbox.json)',
  '- `"no-sandbox"` bayrağı → daima true; `InitializeSandbox` → false',
  '- namespace/PID fork → -1; chroot → etkisiz; yetki yönetimi → etkisiz',
  '- syscall trace: `execve(chrome-sandbox)` **0**, tüm sandbox syscall\'ları 0',
  '',
].join('\n');
if (!proj.includes('## SUID başlatma yolu denemesi')) {
  proj = proj.replace('\n## Ölçülen güvenlik yolları', section + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- SUID baslatma yolunu (0x5c570b0) bosaltmayi denedim -> **FATAL: Cannot communicate with zygote**;',
'  bu yol zygote iletisiminde CANLI kullanimda, "olu kod" degil -> geri alindi.',
'- Ayni sekilde StopThreadAndEnsureNotCounted no-op denemesi GPU process\'ini exit_code=133 ile',
'  oldurdugu icin yamalanmadi.',
'- Kalici kapsam: chrome-sandbox yardimcisi fiziksel olarak silindi, SetuidSandboxClient bosaltildi,',
'  "no-sandbox" daima true, InitializeSandbox false, namespace fork -1, chroot/yetki yollari etkisiz.',
'',
].join('\n');
if (!ls.includes('SUID baslatma yolunu (0x5c570b0) bosaltmayi denedim')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
