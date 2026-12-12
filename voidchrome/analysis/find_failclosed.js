// FAIL-CLOSED CHECK/LOG(FATAL) HANDLER TESPITI
//
// Chromium'te `CHECK(x)` / `PCHECK(x)` / `LOG(FATAL)` basarisizliginda:
//   1) o dosya/satir icin ozel bir "cold" fonksiyon cagrilir
//   2) cold fonksiyon "dosya_yolu:satir" mesajini kurar
//   3) crash/ImmediateCrash yoluna atar
//
// Bu cold fonksiyonlar "dosya yolu" dizisine TAIL-MERGED olarak referans verir
// (dizinin SONUNA isaret eder, basina degil) -> xref taramasinda NUL'a kadar
// geri gitmek gerekir.
//
// Bu betik, verilen dosya yollarindan her biri icin o dosyanin
// CHECK/LOG(FATAL) handler'larini bulur ve VA listesini yazar.
// Bu handler'lar no-op yapildiginda ilgili CHECK "fail-open" olur:
// ihlal olsa bile tarayici OLMEZ (sandbox'in fail-closed kisiti kalkar).
const fs = require('fs');
const cp = require('child_process');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe3936b0;

const ABORT_CALL = 0xc495040;   // LOG(FATAL)/ImmediateCrash zinciri
const CRASH = 0x4ee4e50;        // ImmediateCrash

function isFuncStart(off) {
  const w = b.slice(off, off + 10);
  if (w[0] === 0xf3 && w[1] === 0x0f && w[2] === 0x1e && w[3] === 0xfa) return true;
  if (w[0] === 0x55 && w[1] === 0x48 && w[2] === 0x89 && w[3] === 0xe5) return true;
  if (w[0] === 0x41 && [0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  if (w[0] === 0x40 && [0x53, 0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  return false;
}

// Bir dizinin TUM olasi "tail-merged" baslangic adresleri:
// NUL'a kadar geri gider ve oradan itibaren dizinin SONUNA kadar olan
// adres araliklarini verir.
function stringEndings(path) {
  const n = Buffer.from(path, 'latin1');
  const out = [];
  let i = 0;
  while (true) {
    i = b.indexOf(n, i);
    if (i < 0) break;
    // dizinin basindan NUL'a kadar olan tam stringi bul
    let s = i;
    while (s > 0 && b[s - 1] !== 0) s--;
    const end = s + n.length; // dizinin bittigi adres (dosyanin sonu)
    out.push({ start: s, end, prefix: b.toString('latin1', s, i).slice(-24) });
    i += n.length;
  }
  return out;
}

const FILES = process.argv.slice(2);
if (!FILES.length) {
  console.log('kullanim: node analysis/find_failclosed.js <dosya_yolu> ...');
  process.exit(1);
}

// Fonksiyon baslangiclarini topla
const allFuncs = [];
for (let o = TEXT_OFF; o < TEXT_OFF + TEXT_LEN - 16; o++) {
  if (!isFuncStart(o)) continue;
  const p = b[o - 1];
  if (p !== 0xcc && p !== 0x0f && p !== 0x90 && p !== 0xc3 && p !== undefined) continue;
  allFuncs.push(o - TEXT_OFF + TEXT_VA);
}
allFuncs.sort((a, c) => a - c);

const found = [];

for (const file of FILES) {
  const endings = stringEndings(file);
  if (!endings.length) { console.log('  (dize bulunamadi) ' + file); continue; }
  for (let fi = 0; fi < allFuncs.length; fi++) {
    const fva = allFuncs[fi];
    const fend = allFuncs[fi + 1] ?? (fva + 0x600);
    if (fend - fva > 0x3000) continue;
    const fo = fva - TEXT_VA + TEXT_OFF;
    const size = fend - fva;
    // 1) bu fonksiyon dosya yolunun sonuna (veya basina) isaret ediyor mu?
    let hitEnd = null;
    for (let i = fo; i < fo + size - 6; i++) {
      if (b[i] !== 0x48 && b[i] !== 0x4c) continue;
      if (b[i + 1] !== 0x8d) continue;
      const modrm = b[i + 2];
      if ((modrm & 0xc7) !== 0x05) continue; // [rip+disp32]
      const va = (i - TEXT_OFF + TEXT_VA) + 7 + b.readInt32LE(i + 3);
      for (const e of endings) {
        if (va === e.end || va === e.start) { hitEnd = e; break; }
      }
      if (hitEnd) break;
    }
    if (!hitEnd) continue;
    // 2) crash/abort yolunu cagirIYor mu? (dogrudan veya 1 seviye dolayli)
    let hitsCrash = false;
    const calls = [];
    for (let i = fo; i < fo + size - 5; i++) {
      if (b[i] !== 0xe8) continue;
      const t = (i - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(i + 1);
      calls.push(t);
      if (t === ABORT_CALL || t === CRASH) hitsCrash = true;
    }
    // NOT: sadece DOGRUDAN crash cagrisi aranir (1 seviye dolayli -> yanlis pozitif)
    if (!hitsCrash) continue;
    found.push({ va: fva, file, prefix: hitEnd.prefix, size });
  }
}

found.sort((a, c) => a.va - c.va);
console.log('\n=== FAIL-CLOSED CHECK/LOG(FATAL) HANDLER\'LARI ===');
const seen = new Set();
for (const f of found) {
  const k = '0x' + f.va.toString(16);
  if (seen.has(k)) continue;
  seen.add(k);
  console.log(`  ${k.padEnd(12)} ${f.file}  [son: "${f.prefix}"]  boyut=0x${f.size.toString(16)}`);
}
console.log('\n  toplam: ' + seen.size);

fs.writeFileSync('/tmp/opencode/failclosed.json', JSON.stringify({
  vas: found.map(f => '0x' + f.va.toString(16)),
  detail: found.map(f => ({ va: '0x' + f.va.toString(16), file: f.file })),
}, null, 1));
console.log('  -> /tmp/opencode/failclosed.json');
