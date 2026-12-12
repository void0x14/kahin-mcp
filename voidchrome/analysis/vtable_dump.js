// Bir vtable'in (sinifin sanal metotlarinin) girdilerini okur.
const fs = require('fs');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
function va2off(va) {
  if (va >= 0x1239a000) return va - 0x3000;
  if (va >= 0x117656c0) return va - 0x1000;
  if (va >= 0x33d2000) return va - 0x1000;
  return va;
}
const VT = parseInt(process.argv[2], 16);
const N = parseInt(process.argv[3] || '16', 10);
console.log(`vtable @0x${VT.toString(16)} (off 0x${va2off(VT).toString(16)})`);
for (let i = 0; i < N; i++) {
  const p = b.readBigUInt64LE(va2off(VT) + i * 8);
  console.log(`  slot ${String(i).padStart(2)} -> 0x${p.toString(16)}`);
}
