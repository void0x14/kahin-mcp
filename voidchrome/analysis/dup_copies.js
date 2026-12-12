// AYNI KAYNAK DOSYANIN BIRDEN FAZLA KOPYASI MI BINARY'DE VAR?
// Chromium bazi dosyalari birden fazla TU/library kopyasi olarak linkler
// (orn. farkli build konfigurasyonlari). Bu durumda tek bir VA'yi yamamak
// YETMEZ -- diger kopyalar da etkisizlestirilmeli.
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const b = fs.readFileSync(ROOT + '/bin/chrome');
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;

const FILES = [
  'chrome/browser/safe_browsing/download_protection/download_protection_service.cc',
  'components/safe_browsing/content/browser/browser_url_loader_throttle.cc',
  'components/safe_browsing/content/browser/base_ui_manager.cc',
  'components/safe_browsing/core/browser/db/sb_local_database_manager.cc',
  'chrome/browser/safe_browsing/safe_browsing_service.cc',
  'sandbox/linux/services/credentials.cc',
  'sandbox/linux/services/proc_util.cc',
  'sandbox/linux/services/thread_helpers.cc',
  'sandbox/linux/services/namespace_sandbox.cc',
  'sandbox/policy/linux/sandbox_linux.cc',
  'sandbox/linux/suid/client/setuid_sandbox_host.cc',
  'chrome/browser/ssl/typed_navigation_upgrade_throttle.cc',
  'components/safe_browsing/core/browser/db/v4_update_protocol_manager.cc',
  'components/safe_browsing/core/browser/db/v5_update_protocol_manager.cc',
  'net/cert/cert_verify_proc.cc',
];

// Butun "*.cc" yol dizilerini topla (NUL'a kadar geri git)
const strings = new Map(); // start -> text
{
  const re = /\.\.\/\.\.\/[A-Za-z0-9_./+-]{4,120}\.cc/g;
  const s = b.toString('latin1');
  let m;
  while ((m = re.exec(s)) !== null) {
    const start = m.index;
    const end = start + m[0].length;
    if (!strings.has(start)) strings.set(start, { text: m[0], end });
  }
}

console.log('=== KAYNAK DOSYA KOPYALARI ===\n');
for (const f of FILES) {
  const copies = [];
  for (const [start, info] of strings) {
    if (info.text !== f) continue;
    copies.push({ start, end: info.end });
  }
  if (!copies.length) { console.log(f + '  -> (yok)'); continue; }
  console.log(f + '  -> ' + copies.length + ' kopya');
  for (const c of copies) console.log('     str@0x' + c.start.toString(16) + ' (son adres 0x' + c.end.toString(16) + ')');
}
