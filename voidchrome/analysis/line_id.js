// Verilen fonksiyon VA'larinin hangi kaynak satiri oldugunu bulur.
// Chromium CHECK/LOG makrolari __LINE__ degerini bir yazmaca yukler (mov $imm,%ecx gibi).
const fs = require('fs');
const cp = require('child_process');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe38dcc0;
const SRC = '/home/void0x14/voidchrome/src';

const FILE_STR = parseInt(process.argv[2], 16);   // dosya yolu string baslangic adresi
const SRC_FILE = process.argv[3];                  // yerel kaynak dosya adi
const FUNCS = process.argv.slice(4).map(x => parseInt(x, 16));

const srcLines = fs.existsSync(SRC + '/' + SRC_FILE)
  ? fs.readFileSync(SRC + '/' + SRC_FILE, 'utf8').split('\n') : [];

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

for (const fva of FUNCS) {
  const out = cp.execSync(`objdump -d --start-address=0x${fva.toString(16)} --stop-address=0x${(fva + 0x260).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n');
  let fileSeen = false, line = null, lineStr = '';
  for (const L of out) {
    // dosya string referansi
    const m = L.match(/#\s+([0-9a-f]+)\s+</);
    if (m) {
      const a = parseInt(m[1], 16);
      if (a === FILE_STR) { fileSeen = true; continue; }
    }
    if (!fileSeen) continue;
    // mov $imm,%ecx  (b9 xx xx xx xx)  ya da %edx (ba) ya da %r8d (41 b8)
    let imm = null;
    if (L.includes('mov    $0x') && /%ecx|%edx|%r8d|%r9d/.test(L)) {
      const mm = L.match(/\$0x([0-9a-f]+),%(ecx|edx|r8d|r9d)/);
      if (mm) imm = parseInt(mm[1], 16);
    }
    if (imm !== null && imm > 0 && imm < 3000) { line = imm; lineStr = L.trim(); break; }
  }
  console.log(`0x${fva.toString(16)}  satır=${line}   (${lineStr})`);
  if (line && srcLines[line - 1]) console.log(`     ${srcLines[line - 1].trim().slice(0, 120)}`);
}
