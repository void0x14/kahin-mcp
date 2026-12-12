// Verilen VA'larin fonksiyonlarinda hangi kaynak dosya string'ine referans verildigini bulur.
const fs = require('fs');
const cp = require('child_process');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
for (const va of process.argv.slice(2).map(x => parseInt(x, 16))) {
  const off = va - TEXT_VA + TEXT_OFF;
  const out = cp.execSync(`objdump -d --start-address=0x${va.toString(16)} --stop-address=0x${(va + 0x200).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n');
  const files = new Set();
  for (const L of out) {
    const m = L.match(/#\s+([0-9a-f]+)\s+</);
    if (!m) continue;
    const a = parseInt(m[1], 16);
    if (a >= 0x1e00000 && a < 0x3300000) {
      let s = a; while (s > 0 && b[s - 1] !== 0) s--;
      const e = b.indexOf(0, s);
      const str = b.toString('latin1', s, e);
      if (str.includes('.cc')) files.add(str);
    }
  }
  console.log(`0x${va.toString(16)} -> ${[...files].join(' | ') || '(dosya string referansi yok)'}`);
}
