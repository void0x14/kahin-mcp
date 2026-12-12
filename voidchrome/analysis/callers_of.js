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
function findFuncStart(va, maxBack = 0x8000) {
  const off0 = va - TEXT_VA + TEXT_OFF;
  for (let d = 0; d < maxBack; d++) {
    const o = off0 - d; if (o < TEXT_OFF) break;
    if (isFuncStart(o)) { const p = b[o - 1]; if (p === 0xcc || p === 0x0f || p === 0x90 || p === 0xc3 || p === undefined) return o; }
  }
  return -1;
}
const T = parseInt(process.argv[2], 16);
const CTX = parseInt(process.argv[3] || '0x40', 16);
const callers = [];
for (let off = TEXT_OFF; off < TEXT_OFF + TEXT_LEN - 5; off++) {
  if (b[off] !== 0xe8) continue;
  const va = off - TEXT_OFF + TEXT_VA;
  if (va + 5 + b.readInt32LE(off + 1) === T) callers.push(va);
}
console.log(`0x${T.toString(16)} cagri noktalari: ${callers.length}`);
const seen = new Set();
for (const c of callers) {
  const fo = findFuncStart(c); const fva = fo < 0 ? -1 : fo - TEXT_OFF + TEXT_VA;
  const key = fva >= 0 ? fva : c;
  if (seen.has(key)) continue; seen.add(key);
  console.log(`  call@0x${c.toString(16)} fonk=0x${fva.toString(16)}`);
  const start = Math.max(0, c - TEXT_OFF + TEXT_OFF - 0x20);
  const out = cp.execSync(`objdump -d --start-address=0x${(c - 0x18).toString(16)} --stop-address=0x${(c + CTX).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  console.log(out.split('\n').map(l => '      ' + l.trim()).join('\n'));
}
