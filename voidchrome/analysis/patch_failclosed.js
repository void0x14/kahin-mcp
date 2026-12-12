// FAIL-CLOSED CHECK NOP'LAYICI
//
// Chromium'te `CHECK(x)` / `PCHECK(x)` / `LOG(FATAL)` basarisizliginda crash
// yoluna giden bir `call` vardir. O cagri 5 baytlik bir `call` komutudur
// (e8 + rel32). Cagriyi 5 adet NOP (90 90 90 90 90) ile degistirirsek:
//   - CHECK basarisizliginda artik tarayici OLMEZ (fail-closed -> fail-open)
//   - bayt sayisi degismez (in-place patch kurali)
//   - ABI etkilenmez (cagri yerine NOP; donus degeri kullanilmiyorsa da sorun yok)
//
// Girdi: analysis/find_failclosed.js ciktisi (/tmp/opencode/failclosed.json)
// Cikti: patches/sandbox16.json
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const CRASH_TARGETS = new Set([0xc495040, 0x4ee4e50]);

const spec = JSON.parse(fs.readFileSync('/tmp/opencode/failclosed.json', 'utf8'));
const P = [];

for (const item of spec.detail) {
  const va = parseInt(item.va, 16);
  const fo = off(va);
  const size = item.size || 0x200;
  let n = 0;
  for (let i = fo; i < fo + size - 5; i++) {
    if (b[i] !== 0xe8) continue;
    const t = (i - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(i + 1);
    if (!CRASH_TARGETS.has(t)) continue;
    // NOP cagri (5 bayt, ayni uzunluk)
    const orig = b.slice(i, i + 5).toString('hex');
    P.push({
      offset: i,
      offset_hex: '0x' + i.toString(16),
      va: '0x' + ((i - TEXT_OFF + TEXT_VA)).toString(16),
      original: orig,
      replacement: '9090909090',
      why: 'SANDBOX: fail-closed CHECK/LOG(FATAL) cagri NOP -> sandbox ihlali (ornegin "tek is parcacigi degil", "gecersiz fd", "capset basarisiz") tarayiciyi oldurmuyor, sadece devam ediyor.',
      evidence: item.file + ' icindeki crash cagri (call 0x' + t.toString(16) + ') -> 5x NOP; boyut degismiyor',
      confidence: 'measured',
    });
    n++;
  }
  if (n) console.log('  ' + item.va + ' ' + item.file + ' -> ' + n + ' crash cagri NOP');
}

fs.writeFileSync(ROOT + '/patches/sandbox16.json', JSON.stringify({
  agent: 'sandbox16', target: B,
  notes: 'Sandbox dosyalarindaki fail-closed CHECK/LOG(FATAL) crash cagrilari NOP: sandbox ihlali artik tarayiciyi oldurmuyor.',
  patches: P
}, null, 1));
console.log('\npatches/sandbox16.json yazildi: ' + P.length + ' patch');
