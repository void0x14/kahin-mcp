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
function stringStart(a) { let s = a; while (s > 0 && b[s - 1] !== 0) s--; return s; }
const A = parseInt(process.argv[2], 16);
const S = stringStart(A);
const e = b.indexOf(0, S);
console.log(`string @0x${S.toString(16)}: "${b.toString('latin1', S, e).slice(0, 90)}"`);
const xs = xrefsTo(S);
const funcs = new Set();
for (const va of xs) { const fo = findFuncStart(va); if (fo >= 0) funcs.add(fo - TEXT_OFF + TEXT_VA); }
console.log(`xref=${xs.length} fonklar: ${[...funcs].sort((x, y) => x - y).map(f => '0x' + f.toString(16)).join(' ')}`);
for (const f of [...funcs].sort((x, y) => x - y)) {
  const out = cp.execSync(`objdump -d --start-address=0x${f.toString(16)} --stop-address=0x${(f + 0x60).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  console.log(`\n--- 0x${f.toString(16)} ---`);
  console.log(out.split('\n').slice(0, 20).map(l => '  ' + l.trim()).join('\n'));
}
