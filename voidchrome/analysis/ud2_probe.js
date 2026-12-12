// UD2 erisilebilirlik probu: secilen fonksiyonlara ud2 (SIGILL) yerlestirir.
// Ulasilan her fonksiyon (calisma zamaninda cagrilan) aninda SIGILL ile coktur.
// Cagrilmayanlar -> o fonksiyon calisma zamaninda HIC calismiyor demektir.
// Cikti: testud2/chrome (regresyonun testbuild'ine DOKUNMAZ).
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const spec = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const vas = spec.vas.map(v => typeof v === 'string' ? parseInt(v, 16) : v);

// voidchrome = yamali kopya; ud2 isareti uzerine yaz
const out = Buffer.from(fs.readFileSync(ROOT + '/voidchrome'));
let n = 0;
for (const va of vas) {
  const o = off(va);
  if (o < TEXT_OFF || o + 2 > out.length) { console.log('  ATLANDI (offset disi): 0x' + va.toString(16)); continue; }
  out[o] = 0x0f; out[o + 1] = 0x0b; // ud2
  n++;
}
fs.mkdirSync(ROOT + '/testud2', { recursive: true });
fs.writeFileSync(ROOT + '/testud2/chrome', out);
fs.chmodSync(ROOT + '/testud2/chrome', 0o755);
console.log('ud2 yerlestirildi: ' + n + ' fonksiyon -> testud2/chrome');
