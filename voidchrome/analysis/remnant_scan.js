// Kalan "sandbox" / "guvenlik" kaynak yollarini binary'de raporlar (DURUM RAPORU).
// Amac: hangi kodun HALA linkli oldugunu seffaf gostermek (olcum, degil patch).
const fs = require('fs');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);

const GROUPS = {
  'sandbox': [
    'sandbox/linux/services/namespace_sandbox.cc',
    'sandbox/linux/services/credentials.cc',
    'sandbox/linux/services/proc_util.cc',
    'sandbox/linux/services/thread_helpers.cc',
    'sandbox/linux/services/syscall_wrappers.cc',
    'sandbox/linux/suid/client/setuid_sandbox_host.cc',
    'sandbox/linux/suid/launcher.cc',
    'sandbox/policy/linux/sandbox_linux.cc',
    'sandbox/policy/linux/bpf_base_policy_linux.cc',
    'sandbox/policy/linux/bpf_renderer_policy_linux.cc',
  ],
  'guvenlik': [
    'components/safe_browsing/content/browser/browser_url_loader_throttle.cc',
    'components/safe_browsing/content/browser/base_ui_manager.cc',
    'components/safe_browsing/core/browser/db/sb_local_database_manager.cc',
    'chrome/browser/safe_browsing/safe_browsing_service.cc',
    'chrome/browser/safe_browsing/download_protection/download_protection_service.cc',
    'chrome/browser/ssl/typed_navigation_upgrade_throttle.cc',
    'chrome/browser/ssl/https_upgrades_interceptor.cc',
    'net/cert/cert_verify_proc.cc',
    'chrome/browser/extensions/extension_service.cc',
  ],
};

function countExact(sub) {
  const n = Buffer.from(sub, 'latin1');
  let c = 0, i = 0;
  while ((i = b.indexOf(n, i)) >= 0) { c++; i += n.length; }
  return c;
}

console.log('=== KALAN LINKLI KOD RAPORU (dokunulmamis kaynak yollari) ===\n');
for (const [grp, paths] of Object.entries(GROUPS)) {
  console.log('[' + grp + ']');
  for (const p of paths) {
    const n = countExact(p);
    console.log('  ' + (n ? 'LINKLI  ' : 'yok     ') + p + (n ? '  (' + n + ' referans)' : ''));
  }
  console.log('');
}

// Genel sayaclar
const counts = {
  "safe_browsing": countExact('safe_browsing'),
  "sandbox": countExact('sandbox'),
  "seccomp": countExact('seccomp'),
  "namespace_sandbox": countExact('namespace_sandbox'),
  "setuid_sandbox": countExact('setuid_sandbox'),
  "https_upgrades": countExact('https_upgrades'),
};
console.log('=== ANAHTAR DIZI SAYACLARI ===');
for (const [k, v] of Object.entries(counts)) console.log('  ' + k.padEnd(20) + v);
