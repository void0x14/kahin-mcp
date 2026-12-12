// FAIL-OPEN (dal duvuzari) - GERCEK KOMUT SINIRLARIyla.
//
// Onceki surum byte hizalama olmadan taradigi icin YANLIŞ POZITIF uretiyordu
// (orn. `movabs $0x7fff..., %rax` komutunun icindeki 0x7f baytini jcc sayiyordu).
// Bu surum objdump ciktisindaki GERCEK komut adreslerini kullanir.
//
// Yontem:
//   1) objdump -d -> tum jcc (jal/jmp haric, kosullu dallar) satirlari
//   2) her jcc icin hedef adres: cold blok mu? (LogMessage kurucusu + crash cagri)
//      ya da dogrudan trap (int3/ud2/ud1)
//   3) hedef cold blok olan jcc'ler NOP'lanir -> kontrol HIC tetiklenmez
//
// Kapsam: yalnizca sandbox + guvenlik dosyalarini referans alan fonksiyonlar.
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe3936b0;
const off = va => va - TEXT_VA + TEXT_OFF;

const FILES = [
  'sandbox/linux/services/namespace_sandbox.cc',
  'sandbox/linux/services/credentials.cc',
  'sandbox/linux/services/proc_util.cc',
  'sandbox/linux/services/thread_helpers.cc',
  'sandbox/linux/services/syscall_wrappers.cc',
  'sandbox/linux/suid/client/setuid_sandbox_host.cc',
  'sandbox/linux/suid/launcher.cc',
  'sandbox/policy/linux/sandbox_linux.cc',
  'components/safe_browsing/content/browser/browser_url_loader_throttle.cc',
  'components/safe_browsing/content/browser/base_ui_manager.cc',
  'components/safe_browsing/core/browser/db/sb_local_database_manager.cc',
  'components/safe_browsing/core/browser/db/v4_update_protocol_manager.cc',
  'components/safe_browsing/core/browser/db/v5_update_protocol_manager.cc',
  'chrome/browser/safe_browsing/safe_browsing_service.cc',
  'chrome/browser/safe_browsing/download_protection/download_protection_service.cc',
  'chrome/browser/ssl/typed_navigation_upgrade_throttle.cc',
  'net/cert/cert_verify_proc.cc',
];

const LOGMSG_CTORS = new Set([0x38e82f0, 0x3bbab50]);
const CRASH = new Set([0xc495040, 0x4ee4e50, 0x4ee4e40]);

function isFuncStart(o) {
  const w = b.slice(o, o + 10);
  if (w[0] === 0xf3 && w[1] === 0x0f && w[2] === 0x1e && w[3] === 0xfa) return true;
  if (w[0] === 0x55 && w[1] === 0x48 && w[2] === 0x89 && w[3] === 0xe5) return true;
  if (w[0] === 0x41 && [0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  if (w[0] === 0x40 && [0x53, 0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  return false;
}
function pathStarts(path) {
  const base = path.slice(path.lastIndexOf('/') + 1);
  const n = Buffer.from(base, 'latin1');
  const out = [];
  let i = 0;
  while (true) {
    i = b.indexOf(n, i);
    if (i < 0) break;
    let s = i;
    while (s > 0 && b[s - 1] !== 0) s--;
    const e = b.indexOf(0, s);
    if (b.toString('latin1', s, e).endsWith(base)) out.push(s);
    i += n.length;
  }
  return [...new Set(out)];
}

const allFuncs = [];
for (let o = TEXT_OFF; o < TEXT_OFF + TEXT_LEN - 16; o++) {
  if (!isFuncStart(o)) continue;
  const p = b[o - 1];
  if (p !== 0xcc && p !== 0x0f && p !== 0x90 && p !== 0xc3 && p !== undefined) continue;
  allFuncs.push(o - TEXT_OFF + TEXT_VA);
}
allFuncs.sort((a, c) => a - c);

const pathSet = new Map();
for (const f of FILES) pathSet.set(f, new Set(pathStarts(f)));

// fonksiyon -> dosya
const funcFile = new Map();
for (let fi = 0; fi < allFuncs.length; fi++) {
  const fva = allFuncs[fi];
  const fend = allFuncs[fi + 1] ?? (fva + 0x2000);
  const fo = off(fva);
  const size = fend - fva;
  if (size > 0x40000) continue;
  for (let i = fo; i < fo + size - 7; i++) {
    if ((b[i] !== 0x48 && b[i] !== 0x4c) || b[i + 1] !== 0x8d || (b[i + 2] & 0xc7) !== 0x05) continue;
    const va = (i - TEXT_OFF + TEXT_VA) + 7 + b.readInt32LE(i + 3);
    for (const [f, set] of pathSet) if (set.has(va)) { funcFile.set(fva, f); break; }
    if (funcFile.has(fva)) break;
  }
}
function fileOfFunc(va) {
  let lo = 0, hi = allFuncs.length - 1, r = 0;
  while (lo <= hi) { const mid = (lo + hi) >> 1; if (allFuncs[mid] <= va) { r = mid; lo = mid + 1; } else hi = mid - 1; }
  return funcFile.get(allFuncs[r]);
}

// T: hata yolu mu? (Siki kriter)
function failurePath(T) {
  const to = off(T);
  if (to < TEXT_OFF || to >= TEXT_OFF + TEXT_LEN) return null;
  const w = b.slice(to, to + 4);
  // (A) dogrudan trap: hedef int3/ud2 -> CHECK basarisizligi -> tarayici olur.
  //     Bu dal NOP'laninca kontrol HIC tetiklenmez (fail-open) ve kod
  //     normal yoldan devam eder -> state bozulmaz.
  if (w[0] === 0xcc) return 'trap(int3)';
  if (w[0] === 0x0f && (w[1] === 0x0b || w[1] === 0xb9)) return 'trap(ud2/ud1)';
  // (B) cold blok: LogMessage kurucusu -> ardindan crash cagrisi (ayni blok icinde)
  let msgAt = -1;
  for (let i = to; i < to + 0x40; i++) {
    if (b[i] !== 0xe8) continue;
    const t = (i - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(i + 1);
    if (LOGMSG_CTORS.has(t)) { msgAt = i; break; }
  }
  if (msgAt < 0) return null;
  for (let i = msgAt; i < msgAt + 0x30; i++) {
    if (b[i] !== 0xe8) continue;
    const t = (i - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(i + 1);
    if (CRASH.has(t)) return 'cold blok';
  }
  return null;
}

// objdump ciktisindan gercek jcc'ler
const P = [];
const seen = new Set();
let stat = { rel8: 0, rel32: 0 };

// dosyayi satir satir oku (dev dosya icin chunk'li stream)
const lines = [];
{
  const fd = fs.openSync('/tmp/opencode/branches.txt', 'r');
  const CH = 1 << 20;
  const buf = Buffer.alloc(CH);
  let carry = '';
  for (;;) {
    const n = fs.readSync(fd, buf, 0, CH, null);
    if (n <= 0) break;
    const chunk = carry + buf.toString('latin1', 0, n);
    const parts = chunk.split('\n');
    carry = parts.pop();
    for (const p of parts) lines.push(p);
  }
  fs.closeSync(fd);
  if (carry) lines.push(carry);
}

for (const L of lines) {
  // orn: "  33d3039:\t0f 84 57 02 00 00\tje     33d3296 <...>"
  //      "  33d301d:\t74 70                \tje     33d308f <...>"
  const m = L.match(/^\s*([0-9a-f]+):\s+((?:[0-9a-f]{2}\s+)+)\s*j([a-z]+)\s+([0-9a-f]+)/);
  if (!m) continue;
  const va = parseInt(m[1], 16);
  const bytes = m[2].trim().split(/\s+/).map(x => parseInt(x, 16));
  const isRel32 = bytes[0] === 0x0f;
  const target = parseInt(m[4], 16);
  const len = isRel32 ? 6 : 2;
  // sadece kosullu dallar (je/jne/jz/jnz/ja/jae/jb/jbe/jg/jge/jl/jle/js/jns)
  const cc = m[4];
  if (cc === 'mp' || cc === 'e' || cc === 'a' || cc === 'l') continue;  // jmp/jal
  const file = fileOfFunc(va);
  if (!file) continue;
  const kind = failurePath(target);
  if (!kind) continue;
  const o = off(va);
  if (seen.has(o)) continue;
  seen.add(o);
  const orig = b.slice(o, o + len).toString('hex');
  const repl = '90'.repeat(len);
  if (len === 2) stat.rel8++; else stat.rel32++;
  P.push({
    offset: o, offset_hex: '0x' + o.toString(16),
    va: '0x' + va.toString(16),
    original: orig, replacement: repl,
    why: 'GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez.',
    evidence: file + ': j' + cc + ' @0x' + va.toString(16) + ' -> hata yolu 0x' + target.toString(16) + ' [' + kind + ']; ' + len + ' baytlik dal ' + orig + ' -> ' + repl + ' (objdump komut siniri dogrulanmis)',
    confidence: 'measured',
  });
}

fs.writeFileSync(ROOT + '/patches/security20.json', JSON.stringify({
  agent: 'security20', target: B,
  notes: 'Sandbox + guvenlik dosyalarindaki CHECK/LOG(FATAL) hata yollarina giren TUM dallar NOP (objdump komut sinirlari dogrulanmis): hicbir kontrol tarayiciyi olduremez.',
  patches: P
}, null, 1));
console.log('patches/security20.json yazildi: ' + P.length + ' patch  (rel8=' + stat.rel8 + ', rel32=' + stat.rel32 + ')');
const byFile = {};
for (const p of P) { const f = p.evidence.split(':')[0]; byFile[f] = (byFile[f] || 0) + 1; }
for (const k in byFile) console.log('  ' + k.padEnd(58) + byFile[k]);
