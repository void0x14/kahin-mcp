// Bir kaynak dosya string'inin xref fonksiyonlarini -> kaynak satiri -> fonksiyon adi ile eslestirir.
const fs = require('fs');
const cp = require('child_process');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe38dcc0;

const FILE_ADDR = parseInt(process.argv[2], 16);
const SRC_FILE = process.argv[3];

const srcLines = fs.readFileSync(SRC_FILE, 'utf8').split('\n');
// satir -> fonksiyon adi haritasi
const fnByLine = new Map();
let cur = '?';
for (let i = 0; i < srcLines.length; i++) {
  const m = srcLines[i].match(/^([A-Za-z_][A-Za-z0-9_:<>~\s\*&]*::[A-Za-z0-9_~]+)\s*\(/);
  if (m) cur = m[1].trim();
  fnByLine.set(i + 1, cur);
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

// string BASINI bul (tail-merged olabilir)
function stringStart(a) { let s = a; while (s > 0 && b[s - 1] !== 0) s--; return s; }
const S = stringStart(FILE_ADDR);
console.log(`dosya string @0x${S.toString(16)}`);
const xs = xrefsTo(S);
const funcs = new Set();
for (const va of xs) { const fo = findFuncStart(va); if (fo >= 0) funcs.add(fo - TEXT_OFF + TEXT_VA); }
console.log(`xref=${xs.length} fonk sayisi=${funcs.size}\n`);

for (const f of [...funcs].sort((a, b) => a - b)) {
  const out = cp.execSync(`objdump -d --start-address=0x${f.toString(16)} --stop-address=0x${(f + 0x300).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n');
  let fileSeen = false, line = null;
  for (const L of out) {
    const m = L.match(/#\s+([0-9a-f]+)\s+</);
    if (m) { if (parseInt(m[1], 16) === S) { fileSeen = true; continue; } }
    if (!fileSeen) continue;
    const mm = L.match(/\$0x([0-9a-f]+),%(ecx|edx|r8d|r9d)/);
    if (mm) { const v = parseInt(mm[1], 16); if (v > 0 && v < 3000) { line = v; break; } }
  }
  const name = line ? (fnByLine.get(line) || '?') : '?';
  console.log(`0x${f.toString(16)}  satır=${line}  ${name}`);
  if (line) console.log(`      ${(srcLines[line - 1] || '').trim().slice(0, 110)}`);
}
