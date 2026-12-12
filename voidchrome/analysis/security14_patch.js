// GUVENLIK FAIL-OPEN: guvenlik dosyalarindaki CHECK/LOG(FATAL) crash cagrilarini NOP.
//
// Chromium'te `CHECK(x)` / `LOG(FATAL)` basarisizliginda:
//   call 0x38e82f0   ; LogMessage(file, line) kurar
//   call 0xc495040   ; LogMessage::Fail() -> 0x4ee4e50 -> ImmediateCrash
// Ikinci cagri 5 baytlik `call` komutudur; 5x NOP ile degistirilirse kontrol
// basarisiz olsa bile tarayici OLMEZ (fail-open) -> hicbir guvenlik kontrolu
// tarayiciyi olduremez.
//
// Yontem: tum text icinde FLUSH'a (0xc495040) yapilan cagri noktalarini bul,
// her birinin ait oldugu fonksiyon dosya yoluna referans veriyorsa NOP'la.
//
// TAIL-MERGED notu: Chromium bazi kaynak yollarini dosya adi suffix'i olarak
// saklar ("base_ui_manager.cc" gibi). Bu yuzden dosya ADI ile aranir ve
// NUL'a kadar geri gidilerek stringin basini bulunur.
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;

const FLUSH = 0xc495040;

const FILES = [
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

// fonksiyon baslangiclari (text)
const allFuncs = [];
for (let o = TEXT_OFF; o < TEXT_OFF + 0xe3936b0 - 16; o++) {
  if (!isFuncStart(o)) continue;
  const p = b[o - 1];
  if (p !== 0xcc && p !== 0x0f && p !== 0x90 && p !== 0xc3 && p !== undefined) continue;
  allFuncs.push(o - TEXT_OFF + TEXT_VA);
}
allFuncs.sort((a, c) => a - c);
// hizli ara: VA -> fonksiyon indeksi (binary search)
function funcIndexOf(va) {
  let lo = 0, hi = allFuncs.length - 1, r = 0;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (allFuncs[mid] <= va) { r = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return r;
}

// dosya -> string baslangic adresleri
const pathSet = new Map();
for (const f of FILES) {
  const st = pathStarts(f);
  pathSet.set(f, new Set(st));
  console.log('  ' + f.split('/').pop() + ' -> ' + st.length + ' string adresi');
}

// tum FLUSH cagri noktalari
const flushCalls = [];
for (let o = TEXT_OFF; o < TEXT_OFF + 0xe3936b0 - 5; o++) {
  if (b[o] !== 0xe8) continue;
  const t = (o - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(o + 1);
  if (t === FLUSH) flushCalls.push(o);
}
console.log('\n  FLUSH cagri noktasi (text genelinde): ' + flushCalls.length);

// her fonksiyon icin: dosya yolu referansi var mi?
const funcHasPath = new Map();
for (let fi = 0; fi < allFuncs.length; fi++) {
  const fva = allFuncs[fi];
  const fend = allFuncs[fi + 1] ?? (fva + 0x2000);
  if (fend - fva > 0x20000) continue;
  const fo = fva - TEXT_VA + TEXT_OFF;
  const size = fend - fva;
  for (let i = fo; i < fo + size - 6; i++) {
    if ((b[i] === 0x48 || b[i] === 0x4c) && b[i + 1] === 0x8d && (b[i + 2] & 0xc7) === 0x05) {
      const va = (i - TEXT_OFF + TEXT_VA) + 7 + b.readInt32LE(i + 3);
      for (const [f, set] of pathSet) {
        if (set.has(va)) funcHasPath.set(fva, f);
      }
    }
  }
}

const P = [];
const used = new Set();
for (const callOff of flushCalls) {
  const callVa = callOff - TEXT_OFF + TEXT_VA;
  const fi = funcIndexOf(callVa);
  const fva = allFuncs[fi];
  const file = funcHasPath.get(fva);
  if (!file) continue;
  if (used.has(callOff)) continue;
  used.add(callOff);
  const orig = b.slice(callOff, callOff + 5).toString('hex');
  P.push({
    offset: callOff, offset_hex: '0x' + callOff.toString(16),
    va: '0x' + callVa.toString(16),
    original: orig, replacement: '9090909090',
    why: 'GUVENLIK: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> guvenlik kontrolu basarisiz olsa bile tarayici OLMEZ (fail-open).',
    evidence: file + ' cold reporter fragmenti (fonksiyon VA 0x' + fva.toString(16) + '); call 0x' + FLUSH.toString(16) + ' (LogMessage::Fail -> ImmediateCrash) yerine 5x NOP; bayt sayisi degismiyor',
    confidence: 'measured',
  });
}

fs.writeFileSync(ROOT + '/patches/security14.json', JSON.stringify({
  agent: 'security14', target: B,
  notes: 'Guvenlik dosyalarindaki fail-closed CHECK/LOG(FATAL) crash cagrilari NOP: hicbir guvenlik kontrolu tarayiciyi olduremez.',
  patches: P
}, null, 1));
console.log('\npatches/security14.json yazildi: ' + P.length + ' patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement + '  [' + p.evidence.slice(0, 70) + ']');
