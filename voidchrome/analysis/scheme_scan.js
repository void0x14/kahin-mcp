// "http" ve "https" sema sabitlerinin xreflerini bulur; ikisine de erisen
// fonksiyonlari (sema degistiren kod) listeler.
const fs = require('fs');
const cp = require('child_process');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe38dcc0;

function findExact(s) {
  const out = [];
  const n = Buffer.from(s + '\0', 'latin1');
  let i = 0;
  while (true) { i = b.indexOf(n, i); if (i < 0) break; out.push(i); i++; }
  return out;
}
function isFuncStart(off) {
  const w = b.slice(off, off + 10);
  if (w[0] === 0xf3 && w[1] === 0x0f && w[2] === 0x1e && w[3] === 0xfa) return true;
  if (w[0] === 0x55 && w[1] === 0x48 && w[2] === 0x89 && w[3] === 0xe5) return true;
  if (w[0] === 0x41 && [0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  if (w[0] === 0x40 && [0x53, 0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va, maxBack = 0x40000) {
  const off0 = va - TEXT_VA + TEXT_OFF;
  for (let d = 0; d < maxBack; d++) {
    const o = off0 - d; if (o < TEXT_OFF) break;
    if (isFuncStart(o)) { const p = b[o - 1]; if (p === 0xcc || p === 0x0f || p === 0x90 || p === 0xc3 || p === undefined) return o; }
  }
  return -1;
}
function xrefsTo(a) {
  const h = [];
  for (let off = TEXT_OFF; off < TEXT_OFF + TEXT_LEN - 10; off++) {
    let p = off; if (b[p] >= 0x40 && b[p] <= 0x4f) p++;
    const op = b[p], m = b[p + 1];
    if (m === undefined || (m & 0xc7) !== 0x05) continue;
    const ok = (op >= 0x00 && op <= 0x3b) || op === 0x63 || (op >= 0x84 && op <= 0x8f) ||
      op === 0xc6 || op === 0xc7 || op === 0xd1 || op === 0xd3 || op === 0xf6 || op === 0xf7 || op === 0xfe || op === 0xff;
    if (!ok) continue;
    const len = (p + 2 + 4) - off, va = off - TEXT_OFF + TEXT_VA;
    if (va + len + b.readInt32LE(p + 2) === a) h.push(va);
  }
  return h;
}
const httpsAddrs = findExact('https').filter(a => a < 0x33d2000);
const httpAddrs = findExact('http').filter(a => a < 0x33d2000);
console.log(`"https" tam eslesme: ${httpsAddrs.length} adres`);
console.log(`"http"  tam eslesme: ${httpAddrs.length} adres`);

const httpsFuncs = new Map();
for (const a of httpsAddrs) {
  for (const va of xrefsTo(a)) {
    const fo = findFuncStart(va); if (fo < 0) continue;
    const fva = fo - TEXT_OFF + TEXT_VA;
    httpsFuncs.set(fva, (httpsFuncs.get(fva) || 0) + 1);
  }
}
const httpFuncs = new Map();
for (const a of httpAddrs) {
  for (const va of xrefsTo(a)) {
    const fo = findFuncStart(va); if (fo < 0) continue;
    const fva = fo - TEXT_OFF + TEXT_VA;
    httpFuncs.set(fva, (httpFuncs.get(fva) || 0) + 1);
  }
}
console.log(`https'e erisen fonksiyon: ${httpsFuncs.size}, http'a erisen: ${httpFuncs.size}`);
const both = [...httpsFuncs.keys()].filter(f => httpFuncs.has(f));
console.log(`\n=== IKISINE DE ERISEN FONKSIYONLAR (sema degistirme adayi): ${both.length} ===`);
for (const f of both.sort((a, b) => a - b)) {
  console.log(`  0x${f.toString(16)}  https=${httpsFuncs.get(f)} http=${httpFuncs.get(f)}`);
}
