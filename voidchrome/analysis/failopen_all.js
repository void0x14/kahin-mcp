// TUM guvenlik/sandbox CHECK/LOG(FATAL) crash cagrilarini NOP'lar (fail-open).
//
// Chromium'te `CHECK(x)` / `PCHECK(x)` / `LOG(FATAL)` basarisizliginda:
//   call 0x38e82f0   ; LogMessage(file, line) kurar
//   call 0xc495040   ; LogMessage::Fail() -> 0x4ee4e50 -> ImmediateCrash
// 5 baytlik `call` komutu 5x NOP ile degistirilirse kontrol basarisiz olsa bile
// tarayici OLMEZ -> hicbir guvenlik/sandbox kontrolu "fail-closed" olamaz.
//
// Tespit: text icindeki TUM 0xc495040 cagri noktalari taranir; her birinin
// ait oldugu fonksiyon guvenlik/sandbox dosya yoluna referans veriyorsa NOP'lanir.
// (Dosya yolu tail-merged olarak saklanir; dosya ADI ile aranir.)
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe3936b0;
const off = va => va - TEXT_VA + TEXT_OFF;

const FLUSH = 0xc495040;
const CRASH = 0x4ee4e50;

const FILES = [
  // sandbox
  'sandbox/linux/services/namespace_sandbox.cc',
  'sandbox/linux/services/credentials.cc',
  'sandbox/linux/services/proc_util.cc',
  'sandbox/linux/services/thread_helpers.cc',
  'sandbox/linux/services/syscall_wrappers.cc',
  'sandbox/linux/suid/client/setuid_sandbox_host.cc',
  'sandbox/linux/suid/launcher.cc',
  'sandbox/policy/linux/sandbox_linux.cc',
  // guvenlik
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

function isFuncStart(o) {
  const w = b.slice(o, o + 10);
  if (w[0] === 0xf3 && w[1] === 0x0f && w[2] === 0x1e && w[3] === 0xfa) return true;
  if (w[0] === 0x55 && w[1] === 0x48 && w[2] === 0x89 && w[3] === 0xe5) return true;
  if (w[0] === 0x41 && [0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  if (w[0] === 0x40 && [0x53, 0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  return false;
}
// dosya yolu dizisinin BASLANGIC adresleri (tail-merged: dosya adi suffix'i)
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
function funcIndexOf(va) {
  let lo = 0, hi = allFuncs.length - 1, r = 0;
  while (lo <= hi) { const mid = (lo + hi) >> 1; if (allFuncs[mid] <= va) { r = mid; lo = mid + 1; } else hi = mid - 1; }
  return r;
}

// dosya -> string adresleri
const pathSet = new Map();
for (const f of FILES) {
  const st = pathStarts(f);
  pathSet.set(f, new Set(st));
  console.log('  ' + f.split('/').pop().padEnd(34) + ' -> ' + st.length + ' string adresi');
}

// FLUSH + CRASH cagri noktalari
const crashCalls = [];
for (let o = TEXT_OFF; o < TEXT_OFF + TEXT_LEN - 5; o++) {
  if (b[o] !== 0xe8) continue;
  const t = (o - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(o + 1);
  if (t === FLUSH || t === CRASH) crashCalls.push({ off: o, va: o - TEXT_OFF + TEXT_VA, target: t });
}
console.log('\n  crash cagri noktasi (text genelinde): ' + crashCalls.length);

// fonksiyon -> dosya (path referansi olan)
const funcFile = new Map();
for (const cc of crashCalls) {
  const fi = funcIndexOf(cc.va);
  const fva = allFuncs[fi];
  if (funcFile.has(fva)) continue;
  const fend = allFuncs[fi + 1] ?? (fva + 0x2000);
  const fo = off(fva);
  const size = fend - fva;
  if (size > 0x40000) continue;
  let hit = null;
  for (let i = fo; i < fo + size - 6; i++) {
    if ((b[i] !== 0x48 && b[i] !== 0x4c) || b[i + 1] !== 0x8d || (b[i + 2] & 0xc7) !== 0x05) continue;
    const va = (i - TEXT_OFF + TEXT_VA) + 7 + b.readInt32LE(i + 3);
    for (const [f, set] of pathSet) if (set.has(va)) { hit = f; break; }
    if (hit) break;
  }
  if (hit) funcFile.set(fva, hit);
}

const P = [];
const seen = new Set();
for (const cc of crashCalls) {
  const fi = funcIndexOf(cc.va);
  const fva = allFuncs[fi];
  const file = funcFile.get(fva);
  if (!file) continue;
  if (seen.has(cc.off)) continue;
  seen.add(cc.off);
  const orig = b.slice(cc.off, cc.off + 5).toString('hex');
  P.push({
    offset: cc.off, offset_hex: '0x' + cc.off.toString(16),
    va: '0x' + cc.va.toString(16),
    original: orig, replacement: '9090909090',
    why: 'GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz.',
    evidence: file + ' (fonksiyon VA 0x' + fva.toString(16) + '); call 0x' + cc.target.toString(16) + ' (LogMessage::Fail -> ImmediateCrash) yerine 5x NOP; bayt sayisi degismiyor',
    confidence: 'measured',
  });
}

fs.writeFileSync(ROOT + '/patches/security15.json', JSON.stringify({
  agent: 'security15', target: B,
  notes: 'Guvenlik + sandbox dosyalarindaki TUM fail-closed CHECK/LOG(FATAL) crash cagrilari NOP: hicbir kontrol tarayiciyi olduremez.',
  patches: P
}, null, 1));
console.log('\npatches/security15.json yazildi: ' + P.length + ' patch');
const byFile = {};
for (const p of P) { const m = p.evidence.match(/^([^(]+) \(/); const k = m ? m[1] : '?'; byFile[k] = (byFile[k] || 0) + 1; }
for (const k in byFile) console.log('  ' + k.padEnd(46) + byFile[k]);
