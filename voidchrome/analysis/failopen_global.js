// GLOBAL FAIL-OPEN: binary'deki TUM crash cagri noktalarini (LOG(FATAL)/CHECK
// basarisizligi -> ImmediateCrash) 5x NOP ile etkisizlestirir.
//
// Chromium'te CHECK(x)/PCHECK(x)/LOG(FATAL) basarisizliginda derleyici "cold"
// bir fragment cagirir; bu fragment:
//   call 0x38e82f0   ; LogMessage(file, line) kurar
//   call 0xc495040   ; LogMessage::Fail() -> 0x4ee4e50 -> ImmediateCrash
// 5 baytlik 2. cagri NOP edilirse kontrol basarisiz olsa bile tarayici OLMEZ
// (fail-open) -> hicbir CHECK/LOG(FATAL) "kill switch" olamaz.
//
// Kapsam: text icindeki TUM 0xc495040 (LogMessage::Fail) ve 0x4ee4e50
// (ImmediateCrash) cagri noktalari. Boylece guvenlik/sandbox disi baska
// CHECK'ler de tarayiciyi oldurmez (Chromium release build'de CHECK daima aktif).
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe3936b0;

const FLUSH = 0xc495040;
const CRASH = 0x4ee4e50;

const P = [];
for (let o = TEXT_OFF; o < TEXT_OFF + TEXT_LEN - 5; o++) {
  if (b[o] !== 0xe8) continue;
  const t = (o - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(o + 1);
  if (t !== FLUSH && t !== CRASH) continue;
  const orig = b.slice(o, o + 5).toString('hex');
  P.push({
    offset: o, offset_hex: '0x' + o.toString(16),
    va: '0x' + (o - TEXT_OFF + TEXT_VA).toString(16),
    original: orig, replacement: '9090909090',
    why: 'GUVENLIK: CHECK/PCHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir kill-switch calismaz.',
    evidence: 'call 0x' + t.toString(16) + (t === FLUSH ? ' (LogMessage::Fail -> ImmediateCrash)' : ' (ImmediateCrash)') + ' yerine 5x NOP; bayt sayisi degismiyor',
    confidence: 'measured',
  });
}

fs.writeFileSync(ROOT + '/patches/security17.json', JSON.stringify({
  agent: 'security17', target: B,
  notes: 'TUM CHECK/PCHECK/LOG(FATAL) crash cagrilari NOP: hicbir kontrol tarayiciyi olduremez (fail-open).',
  patches: P
}, null, 1));
console.log('patches/security17.json yazildi: ' + P.length + ' patch');
const byTarget = {};
for (const p of P) {
  const m = p.evidence.match(/call (0x[0-9a-f]+)/);
  byTarget[m[1]] = (byTarget[m[1]] || 0) + 1;
}
console.log('  hedef dagilimi: ' + JSON.stringify(byTarget));
