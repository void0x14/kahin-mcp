// Verilen VA araligindaki fonksiyonlari ve cagri sayilarini listeler (kucuk + birden fazla cagri).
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
  if (w[0] === 0x40 && [0x53, 0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  return false;
}
const LO = parseInt(process.argv[2], 16), HI = parseInt(process.argv[3], 16);
const starts = [];
for (let o = LO - TEXT_VA + TEXT_OFF; o < HI - TEXT_VA + TEXT_OFF; o++) {
  if (!isFuncStart(o)) continue;
  const p = b[o - 1];
  if (p !== 0xcc && p !== 0x0f && p !== 0x90 && p !== 0xc3 && p !== undefined) continue;
  starts.push(o - TEXT_OFF + TEXT_VA);
}
starts.sort((a, b2) => a - b2);
// cagri sayilari (tum text)
const calls = new Map();
for (let off = TEXT_OFF; off < TEXT_OFF + TEXT_LEN - 5; off++) {
  if (b[off] !== 0xe8) continue;
  const va = off - TEXT_OFF + TEXT_VA;
  const t = va + 5 + b.readInt32LE(off + 1);
  calls.set(t, (calls.get(t) || 0) + 1);
}
console.log(`${starts.length} fonksiyon (${LO.toString(16)}..${HI.toString(16)})`);
console.log('kucuk (<=0x90 bayt) ve birden fazla cagri edilenler:');
for (let i = 0; i < starts.length; i++) {
  const f = starts[i];
  const next = starts[i + 1] ?? (HI + 0x1000);
  const size = next - f;
  const n = calls.get(f) || 0;
  if (size <= 0x90 && n >= 2) console.log(`  0x${f.toString(16)}  boyut=0x${size.toString(16)}  cagri=${n}`);
}
