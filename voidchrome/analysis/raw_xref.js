// Belirli bir adrese (PIC-relative) referans veren tum noktalari bulur (opcode filtresi yok).
const fs = require('fs');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe38dcc0;
const TARGET = parseInt(process.argv[2], 16);
const hits = [];
for (let off = TEXT_OFF; off < TEXT_OFF + TEXT_LEN - 4; off++) {
  const d = b.readInt32LE(off);
  // varsayim: disp bu konumda ve talimat sonrasi 4 bayt
  for (const next of [4, 3, 5, 6, 7]) {
    const target = (off - TEXT_OFF + TEXT_VA) + next + d;
    if (target === TARGET) { hits.push({ off, next, va: off - TEXT_OFF + TEXT_VA }); break; }
  }
}
console.log(`0x${TARGET.toString(16)}: ${hits.length} ham referans`);
const seen = new Set();
for (const h of hits) {
  const key = h.off;
  if (seen.has(key)) continue; seen.add(key);
  const ctx = b.slice(h.off - 4, h.off + 8).toString('hex');
  console.log(`  @0x${h.va.toString(16)} (+${h.next})  ctx=${ctx}`);
}
