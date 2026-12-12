// credentials.cc'deki yetki fonksiyonlarini (capset/capget syscall imzasiyla) bulur.
const fs = require('fs');
const cp = require('child_process');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe38dcc0;

function isFuncStart(off) {
  const w = b.slice(off, off + 10);
  if (w[0] === 0xf3 && w[1] === 0x0f && w[2] === 0x1e && w[3] === 0xfa) return true;
  if (w[0] === 0x55 && w[1] === 0x48 && w[2] === 0x89 && w[3] === 0xe5) return true;
  if (w[0] === 0x41 && [0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  if (w[0] === 0x40 && [0x53, 0x54, 0x55, 0x56, 0x57].includes(b[off + 1])) return true;
  return false;
}
function findFuncStart(va, maxBack = 0x8000) {
  const off0 = va - TEXT_VA + TEXT_OFF;
  for (let d = 0; d < maxBack; d++) {
    const o = off0 - d; if (o < TEXT_OFF) break;
    if (isFuncStart(o)) { const p = b[o - 1]; if (p === 0xcc || p === 0x0f || p === 0x90 || p === 0xc3 || p === undefined) return o; }
  }
  return -1;
}
const hits = [];
for (let off = TEXT_OFF; off < TEXT_OFF + TEXT_LEN - 16; off++) {
  // movabs $0x20080522,%rXX  -> 49 b8 22 05 08 20 00 00 00 00
  if (b[off] === 0x49 && b[off + 1] === 0xb8 &&
      b[off + 2] === 0x22 && b[off + 3] === 0x05 && b[off + 4] === 0x08 && b[off + 5] === 0x20) {
    const va = off - TEXT_OFF + TEXT_VA;
    hits.push({ va, kind: 'CAP_VERSION_3', fo: findFuncStart(va) });
    continue;
  }
  // mov $0x7e,%eax (capset=126) / mov $0x7d,%eax (capget=125)  -> b8 7e/7d 000000
  if (b[off] === 0xb8 && (b[off + 1] === 0x7e || b[off + 1] === 0x7d) &&
      !b[off + 2] && !b[off + 3] && !b[off + 4]) {
    const va = off - TEXT_OFF + TEXT_VA;
    hits.push({ va, kind: b[off + 1] === 0x7e ? 'capset(126)' : 'capget(125)', fo: findFuncStart(va) });
  }
}
console.log('=== yetki imzalari ===');
for (const h of hits) {
  const fva = h.fo < 0 ? '?' : '0x' + (h.fo - TEXT_OFF + TEXT_VA).toString(16);
  console.log(`  ${h.kind.padEnd(14)} @0x${h.va.toString(16)}  fonk=${fva}`);
}
console.log('\n=== CAP_VERSION_3 iceren fonksiyonlar (detay) ===');
const seen = new Set();
for (const h of hits) {
  if (h.kind !== 'CAP_VERSION_3' || h.fo < 0) continue;
  const fva = h.fo - TEXT_OFF + TEXT_VA;
  if (seen.has(fva)) continue; seen.add(fva);
  const out = cp.execSync(`objdump -d --start-address=0x${fva.toString(16)} --stop-address=0x${(fva + 0x90).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  console.log(`\n--- 0x${fva.toString(16)} ---`);
  console.log(out.split('\n').slice(0, 24).map(l => '  ' + l.trim()).join('\n'));
}
