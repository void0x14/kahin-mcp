const fs = require('fs');
const BT = String.fromCharCode(96);
const BASE = '/home/void0x14/Documents/Void0x14OS';

const projPath = BASE + '/🏰 300-Projects/void0x14-chrome/README.md';
let proj = fs.readFileSync(projPath, 'utf8');
proj = proj.replace(
  /- Regresyon: \*\*\d+\/\d+ geçiyor\*\*/,
  '- Regresyon: **19/19 geçiyor** (10 bölüm, ~7 dk)'
);
if (!proj.includes('sandbox_strace.sh')) {
  proj = proj.replace(
    '\n## Ölçülen güvenlik yolları',
    '\nSandbox syscall kanıtı (39 patch\'li binary): ' + BT + 'analysis/sandbox_strace.sh' + BT + ' →\n' +
    '`NO_NEW_PRIVS` 0 · `seccomp()` 0 · `setuid/setgid/setres*` 0 · `unshare()` 0 ·\n' +
    '`CLONE_NEWUSER` 0 · `pivot_root` 0. Trace\'te kalan prctl türleri sadece\n' +
    '`PR_GET_NAME` / `PR_SET_NAME` / `PR_SET_PTRACER` / `PR_SET_VMA` — **PR_SET_NO_NEW_PRIVS hiç çağrılmıyor**.\n' +
    '\n## Ölçülen güvenlik yolları'
  );
}
fs.writeFileSync(projPath, proj);
console.log('proje notu guncellendi');

const lsPath = BASE + '/🔮 850-Companion/Last-Session.md';
let ls = fs.readFileSync(lsPath, 'utf8');
const add = [
'- Tam regresyon (10 bolum) **19/19** gecti. Regresyon scripti artik her bolume zaman asimi koyuyor',
'  (sonsuza kadar asili kalamaz) ve orphan Chrome sureclerini hem /proc/exe hem komut satiri ile avliyor.',
'- Sandbox syscall kaniti (39 patch\'li binary): NO_NEW_PRIVS/seccomp/setuid/unshare/CLONE_NEWUSER/pivot_root = 0;',
'  trace\'te PR_SET_NO_NEW_PRIVS hic gorunmuyor.',
'',
].join('\n');
if (!ls.includes('Tam regresyon (10 bolum) **19/19**')) {
  ls = ls.replace('## Previous Sessions', add + '## Previous Sessions');
}
fs.writeFileSync(lsPath, ls);
console.log('Last-Session.md guncellendi');
