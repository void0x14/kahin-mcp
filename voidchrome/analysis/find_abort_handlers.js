// Sandbox dosyalarindaki "FAIL-CLOSED" CHECK/LOG abort handler'larini bulur.
// Chromium'de `CHECK(x)` basarisizliginda o dosyanin/satirin CHECK-abort
// handler'ina (cold fragment) cagrilir ve browser OLDURULUR.
// Bu handler'lar "sandbox bir sey bulursa browser'i oldurur" yani
// sandbox'in fail-closed kisitini uygular.
//
// Tespit kurali: fonksiyon (a) kendi dosya yolunu (CHECK mesajinda kullanilir)
// referans aliyor, (b) 0xc495040 (LOG(FATAL)/ImmediateCrash yolu) cagrisini
// iceriyor, (c) iki komutu arasinda CHECK mesaj metni kuruyor.
//
// Cikti: VA listesi -> patches/sandbox16.json uretilir.
const fs = require('fs');
const cp = require('child_process');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe3936b0;

const ABORT_CALL = 0xc495040;   // base::internal::ImmediateCrash yolu
const MSG_BUILD = 0x38e82f0;    // CHECK mesajini kuran yardimci

function isFuncStart(off) {
  const w = b.slice(off, off + 10);
  if (w[0] === 0xf3 && w[1] === 0x0f && w[2] === 0x1e && w[3] === 0xfa) return true;
  if (w[0] === 0x55 && w[1] === 0x48 && w[2] === 0x89 && w[3] === 0xe5) return true;
  if (w[0] === 0x41 && [0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  if (w[0] === 0x40 && [0x53, 0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va, maxBack = 0x40000) {
  const off0 = va - TEXT_VA + TEXT_OFF;
  for (let d = 0; d < maxBack; d++) {
    const o = off0 - d; if (o < TEXT_OFF) break;
    if (isFuncStart(o)) { const p = b[o - 1]; if (p === 0xcc || p === 0x0f || p === 0x90 || p === 0xc3 || p === undefined) return o - TEXT_OFF + TEXT_VA; }
  }
  return -1;
}
function findAll(s) {
  const out = []; const n = Buffer.from(s, 'latin1'); let i = 0;
  while (true) { i = b.indexOf(n, i); if (i < 0) break; out.push(i); i += n.length; }
  return out;
}
function strStart(a) { let s = a; while (s > 0 && b[s - 1] !== 0) s--; return s; }

const SANDBOX_FILES = [
  'sandbox/linux/services/namespace_sandbox.cc',
  'sandbox/linux/services/credentials.cc',
  'sandbox/linux/services/proc_util.cc',
  'sandbox/linux/services/thread_helpers.cc',
  'sandbox/linux/services/syscall_wrappers.cc',
  'sandbox/linux/suid/client/setuid_sandbox_host.cc',
  'sandbox/linux/suid/launcher.cc',
  'sandbox/policy/linux/sandbox_linux.cc',
];

// Butun fonksiyon baslangiclarini topla (text icinde)
const allFuncs = [];
for (let o = TEXT_OFF; o < TEXT_OFF + TEXT_LEN - 16; o++) {
  if (!isFuncStart(o)) continue;
  const p = b[o - 1];
  if (p !== 0xcc && p !== 0x0f && p !== 0x90 && p !== 0xc3 && p !== undefined) continue;
  allFuncs.push(o - TEXT_OFF + TEXT_VA);
}
allFuncs.sort((a, c) => a - c);
console.log('text icinde fonksiyon basligi: ' + allFuncs.length);

const out = new Map(); // VA -> {file, hasAbort, hasMsg}

for (const file of SANDBOX_FILES) {
  for (const a of findAll(file)) {
    if (a >= TEXT_OFF) continue; // .rodata (dosya yolu) -> text disi
    const s = strStart(a);
    // bu dosya yolunu referans alan tum fonksiyonlar
    for (let fi = 0; fi < allFuncs.length; fi++) {
      const fva = allFuncs[fi];
      const fend = allFuncs[fi + 1] ?? (fva + 0x400);
      if (fend - fva > 0x4000) continue;
      const fo = fva - TEXT_VA + TEXT_OFF;
      const size = fend - fva;
      // dosya yolu referansi var mi?
      let refsFile = false;
      for (let i = fo; i < fo + size - 6; i++) {
        const m = b.readInt32LE(i + 2);
        if ((b[i] === 0x48 || b[i] === 0x4c) && (b[i + 1] === 0x8d)) {
          const va = (i - TEXT_OFF + TEXT_VA) + 7 + m;
          if (va === s) { refsFile = true; break; }
        }
      }
      if (!refsFile) continue;
      // abort cagrisi var mi?
      let hasAbort = false, hasMsg = false;
      for (let i = fo; i < fo + size - 5; i++) {
        if (b[i] === 0xe8) {
          const t = (i - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(i + 1);
          if (t === ABORT_CALL) hasAbort = true;
          if (t === MSG_BUILD) hasMsg = true;
        }
      }
      if (hasAbort) {
        const key = '0x' + fva.toString(16);
        if (!out.has(key)) out.set(key, { file, hasMsg });
      }
    }
  }
}

console.log('\n=== SANDBOX FAIL-CLOSED CHECK HANDLER\'LARI ===');
const list = [...out.entries()].sort((a, c) => parseInt(a[0]) - parseInt(c[0]));
for (const [va, info] of list) {
  console.log('  ' + va.padEnd(12) + info.file + (info.hasMsg ? '  (mesaj kurucu var)' : ''));
}
console.log('\n  toplam: ' + list.length);

fs.writeFileSync('/tmp/opencode/sandbox_abort_handlers.json',
  JSON.stringify({ vas: list.map(([va]) => va) }, null, 1));
console.log('  -> /tmp/opencode/sandbox_abort_handlers.json');
