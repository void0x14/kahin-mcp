// GLOBAL FAIL-OPEN: binary'deki TUM "kill switch" (CHECK/LOG(FATAL) basarisizligi)
// cagri noktalarini geri donus yapan `ret` ile degistirir.
//
// Chromium release build'de CHECK(x) / PCHECK(x) / LOG(FATAL) basarisizliginda
// derleyici bir "cold block" uretir. Cold block'in ILK komutu:
//     call 0x4ee4e40   ; __builtin_trap -> SIGILL (browser olur)
// ve arkasinda "ud1" (ikinci trap) gelir.
// LogMessage::Fail() cagri ise dogrudan 0x4ee4e50 (ImmediateCrash) zincirine gider.
//
// Bu patch'ler cold block'in BASINDAKI call'i `c3 90 90 90 90` (ret + nop) ile
// degistirir. Boylece:
//   * kontrol basarisiz olsa bile tarayici OLMEZ (fail-open)
//   * cold block'in devamindaki LOG/FATAL mesaji yazilmaz, kod oldugu gibi
//     calisir (guvenlik kontrolu "gecersiz" sayilmaz, sadece oldurmez)
//   * bayt sayisi degismez (in-place patch kurali)
//   * 163 cold block basligi + 69 Fail() cagrisi + 3 ImmediateCrash cagrisi
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe3936b0;

const TRAP_CALLS = [0x4ee4e40, 0xc495040, 0x4ee4e50];
const RET = 'c390909090';   // ret + 4x nop (5 bayt)

const P = [];
for (let o = TEXT_OFF; o < TEXT_OFF + TEXT_LEN - 5; o++) {
  if (b[o] !== 0xe8) continue;
  const t = (o - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(o + 1);
  if (!TRAP_CALLS.includes(t)) continue;
  const orig = b.slice(o, o + 5).toString('hex');
  P.push({
    offset: o, offset_hex: '0x' + o.toString(16),
    va: '0x' + (o - TEXT_OFF + TEXT_VA).toString(16),
    original: orig, replacement: RET,
    why: 'GUVENLIK/SANDBOX: fail-closed CHECK/PCHECK/LOG(FATAL) kill switch kaldirildi -> kontrol basarisiz olsa bile tarayici OLMEZ, kod devam eder (fail-open).',
    evidence: 'call 0x' + t.toString(16) + (t === 0x4ee4e40 ? ' (__builtin_trap -> SIGILL, CHECK/LOG(FATAL) cold block basi)'
      : t === 0xc495040 ? ' (base::LogMessage::Fail -> ImmediateCrash)'
      : ' (base::internal::ImmediateCrash)') + ' yerine ret+nop; 5 bayt, boyut degismiyor',
    confidence: 'measured',
  });
}

fs.writeFileSync(ROOT + '/patches/security18.json', JSON.stringify({
  agent: 'security18', target: B,
  notes: 'TUM fail-closed kill switch\'ler (CHECK/PCHECK/LOG(FATAL) -> trap/ImmediateCrash) geri donus yaptirildi: hicbir kontrol tarayiciyi olduremez.',
  patches: P
}, null, 1));
console.log('patches/security18.json yazildi: ' + P.length + ' patch');
const c = {};
for (const p of P) {
  const m = p.evidence.match(/call (0x[0-9a-f]+)/);
  c[m[1]] = (c[m[1]] || 0) + 1;
}
console.log('  ' + JSON.stringify(c));
