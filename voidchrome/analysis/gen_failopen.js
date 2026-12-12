// FAIL-CLOSED CHECK -> FAIL-OPEN NOPLAYICI (cold reporter fragment'leri)
//
// Chromium'te `CHECK(x)` / `PCHECK(x)` / `LOG(FATAL)` basarisizliginda derleyici
// "cold" bir yardimci fonksiyon cikarir (outlined). Bu fonksiyon:
//   1) LogMessage(file, line) kurar   -> call 0x38e82f0
//   2) LogMessage::Flush() cagirir    -> call 0xc495040  (-> ImmediateCrash)
// Bu 2. cagri NOP edilirse: CHECK basarisizliginda tarayici OLMEZ, kod devam eder
// (fail-open). Boylece "guvenlik/sandbox kisiti ihlali" tarayiciyi oldurmaz.
//
// Yalnizca gercekten cold-reporter olan fonksiyonlar hedeflenir:
//   - govde ~0x40 bayt (kucuk)
//   - dosya yolu dizesine + satir numarasina referans verir
//   - 0xc495040'a DOGRUDAN cagri yapar
const fs = require('fs');
const cp = require('child_process');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const FLUSH = 0xc495040;   // LogMessage::Flush -> crash zinciri
const LOGMSG = 0x38e82f0;  // LogMessage(file, line) kurucusu

const GROUPS = {
  sandbox: [
    'sandbox/linux/services/namespace_sandbox.cc',
    'sandbox/linux/services/credentials.cc',
    'sandbox/linux/services/proc_util.cc',
    'sandbox/linux/services/thread_helpers.cc',
    'sandbox/linux/suid/client/setuid_sandbox_host.cc',
    'sandbox/policy/linux/sandbox_linux.cc',
  ],
  guvenlik: [
    'components/safe_browsing/content/browser/browser_url_loader_throttle.cc',
    'components/safe_browsing/content/browser/base_ui_manager.cc',
    'components/safe_browsing/core/browser/db/sb_local_database_manager.cc',
    'components/safe_browsing/core/browser/db/v4_update_protocol_manager.cc',
    'components/safe_browsing/core/browser/db/v5_update_protocol_manager.cc',
    'chrome/browser/safe_browsing/safe_browsing_service.cc',
    'chrome/browser/safe_browsing/download_protection/download_protection_service.cc',
    'chrome/browser/ssl/typed_navigation_upgrade_throttle.cc',
    'net/cert/cert_verify_proc.cc',
  ],
};

function isFuncStart(off_) {
  const w = b.slice(off_, off_ + 10);
  if (w[0] === 0xf3 && w[1] === 0x0f && w[2] === 0x1e && w[3] === 0xfa) return true;
  if (w[0] === 0x55 && w[1] === 0x48 && w[2] === 0x89 && w[3] === 0xe5) return true;
  if (w[0] === 0x41 && [0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  if (w[0] === 0x40 && [0x53, 0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  return false;
}
// dosya yolu dizisinin TUM baslangic adresleri (tail-merged dahil)
function pathStarts(path) {
  const n = Buffer.from(path, 'latin1');
  const out = [];
  let i = 0;
  while (true) {
    i = b.indexOf(n, i);
    if (i < 0) break;
    let s = i;
    while (s > 0 && b[s - 1] !== 0) s--;
    out.push(s);
    i += n.length;
  }
  return out;
}

const allFuncs = [];
for (let o = TEXT_OFF; o < TEXT_OFF + 0xe3936b0 - 16; o++) {
  if (!isFuncStart(o)) continue;
  const p = b[o - 1];
  if (p !== 0xcc && p !== 0x0f && p !== 0x90 && p !== 0xc3 && p !== undefined) continue;
  allFuncs.push(o - TEXT_OFF + TEXT_VA);
}
allFuncs.sort((a, c) => a - c);

const P = [];
for (const [grp, files] of Object.entries(GROUPS)) {
  const starts = new Set();
  for (const f of files) for (const s of pathStarts(f)) starts.add(s);
  if (!starts.size) { console.log('  (dize bulunamadi) ' + grp); continue; }

  for (let fi = 0; fi < allFuncs.length; fi++) {
    const fva = allFuncs[fi];
    const fend = allFuncs[fi + 1] ?? (fva + 0x100);
    const size = fend - fva;
    if (size > 0x100) continue; // cold reporter'lar kucuktur
    const fo = off(fva);

    // 1) dosya yolu referansi (lea) + 2) satir numarasi (mov $imm,%edx)
    let hasPath = false, hasLine = false, flushAt = -1;
    for (let i = fo; i < fo + size - 6; i++) {
      if ((b[i] === 0x48 || b[i] === 0x4c) && b[i + 1] === 0x8d && (b[i + 2] & 0xc7) === 0x05) {
        const va = (i - TEXT_OFF + TEXT_VA) + 7 + b.readInt32LE(i + 3);
        if (starts.has(va)) hasPath = true;
      }
      if (b[i] === 0xba) hasLine = true; // mov $imm32,%edx (satir)
      if (b[i] === 0xe8) {
        const t = (i - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(i + 1);
        if (t === FLUSH) flushAt = i;
        if (t === LOGMSG) hasLine = hasLine || true;
      }
    }
    if (!hasPath || !hasLine || flushAt < 0) continue;

    const orig = b.slice(flushAt, flushAt + 5).toString('hex');
    P.push({
      offset: flushAt,
      offset_hex: '0x' + flushAt.toString(16),
      va: '0x' + (flushAt - TEXT_OFF + TEXT_VA).toString(16),
      original: orig,
      replacement: '9090909090',
      why: 'GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ, kod devam eder (fail-open).',
      evidence: 'cold reporter fragmenti VA 0x' + fva.toString(16) + ' (dosya/satir gömülü); call 0x' + FLUSH.toString(16) + ' (LogMessage::Flush -> ImmediateCrash) yerine 5x NOP; bayt sayisi degismiyor',
      confidence: 'measured',
    });
  }
}

fs.writeFileSync('/tmp/opencode/failopen_patches.json', JSON.stringify({ patches: P }, null, 1));
console.log('fail-open patch sayisi: ' + P.length);
const byFile = {};
for (const p of P) {
  const k = p.evidence.match(/fragmenti VA (0x[0-9a-f]+)/)[1];
  byFile[k] = (byFile[k] || 0) + 1;
}
console.log('  fragment sayisi: ' + Object.keys(byFile).length);
