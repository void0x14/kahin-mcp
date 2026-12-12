// VA araligindaki tum fonksiyonlarin referans verdigi string'leri (pref/olcu adlari) listeler.
const fs = require('fs');
const cp = require('child_process');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;

function isFuncStart(off) {
  const w = b.slice(off, off + 10);
  if (w[0] === 0xf3 && w[1] === 0x0f && w[2] === 0x1e && w[3] === 0xfa) return true;
  if (w[0] === 0x55 && w[1] === 0x48 && w[2] === 0x89 && w[3] === 0xe5) return true;
  if (w[0] === 0x41 && [0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  if (w[0] === 0x40 && [0x53, 0x54, 0x55, 0x56, 0x57].includes(w[1])) return true;
  return false;
}
function strAt(a) {
  let s = a; while (s > 0 && b[s - 1] !== 0) s--;
  const e = b.indexOf(0, s);
  return { start: s, text: b.toString('latin1', s, e) };
}

const LO = parseInt(process.argv[2], 16);
const HI = parseInt(process.argv[3], 16);
const off = va => va - TEXT_VA + TEXT_OFF;

// fonksiyon baslangiclarini bul
const funcs = [];
for (let o = off(LO); o < off(HI); o++) {
  if (!isFuncStart(o)) continue;
  const p = b[o - 1];
  if (p !== 0xcc && p !== 0x0f && p !== 0x90 && p !== 0xc3 && p !== undefined) continue;
  const va = o - TEXT_OFF + TEXT_VA;
  if (funcs.length && va - funcs[funcs.length - 1] < 0x20) continue;
  funcs.push(va);
}
console.log(`${funcs.length} fonksiyon ${LO.toString(16)}..${HI.toString(16)}`);

for (const f of funcs) {
  const out = cp.execSync(`objdump -d --start-address=0x${f.toString(16)} --stop-address=0x${(f + 0x300).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n');
  const strs = new Set();
  for (const L of out) {
    const m = L.match(/#\s+([0-9a-f]+)\s+</);
    if (!m) continue;
    const a = parseInt(m[1], 16);
    if (a < 0x1e00000 || a > 0x3300000) continue;
    const t = strAt(a).text;
    if (t.length > 2 && t.length < 70 && /[a-z]/.test(t)) strs.add(t);
  }
  console.log(`\n0x${f.toString(16)}: ${[...strs].slice(0, 8).join(' | ')}`);
}
