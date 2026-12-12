// GUVENLIK ENVANTERI: binary'de linkli kalan guvenlik fonksiyonlarini listeler ve
// hangisinin yamalandigini isaretler. Durum raporu (olcum), patch uretmez.
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe38dcc0;

function findAll(s) {
  const out = []; const n = Buffer.from(s, 'latin1'); let i = 0;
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
    if (isFuncStart(o)) { const p = b[o - 1]; if (p === 0xcc || p === 0x0f || p === 0x90 || p === 0xc3 || p === undefined) return o - TEXT_OFF + TEXT_VA; }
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

const patched = new Map();
for (const f of fs.readdirSync(ROOT + '/patches').filter(x => x.endsWith('.json'))) {
  const d = JSON.parse(fs.readFileSync(ROOT + '/patches/' + f, 'utf8'));
  for (const p of d.patches) patched.set(p.va, { file: f, why: p.why });
}

const FILES = [
  'components/safe_browsing/content/browser/browser_url_loader_throttle.cc',
  'components/safe_browsing/content/browser/base_ui_manager.cc',
  'components/safe_browsing/core/browser/db/sb_local_database_manager.cc',
  'components/safe_browsing/core/browser/db/v4_update_protocol_manager.cc',
  'components/safe_browsing/core/browser/db/v5_update_protocol_manager.cc',
  'chrome/browser/safe_browsing/safe_browsing_service.cc',
  'chrome/browser/safe_browsing/download_protection/download_protection_service.cc',
  'chrome/browser/ssl/typed_navigation_upgrade_throttle.cc',
  'net/cert/cert_verify_proc.cc',
];

console.log('=== GUVENLIK ENVANTERI (binary\'de linkli fonksiyonlar) ===\n');
for (const file of FILES) {
  const hits = findAll(file).filter(a => a < 0x33d2000);
  if (!hits.length) { console.log(file + '  -> (dosya yolu binary\'de yok)\n'); continue; }
  const seen = new Set(); const rows = [];
  for (const a of hits) {
    let s = a; while (s > 0 && b[s - 1] !== 0) s--;
    if (seen.has(s)) continue; seen.add(s);
    for (const va of xrefsTo(s)) {
      const fo = findFuncStart(va); if (fo < 0) continue;
      const key = '0x' + fo.toString(16);
      if (rows.some(r => r.va === key)) continue;
      const pt = patched.get(key);
      rows.push({ va: key, patched: pt ? pt.file : '-' });
    }
  }
  console.log(file + '  (' + rows.length + ' fonksiyon)');
  for (const r of rows) {
    console.log('   ' + r.va.padEnd(12) + (r.patched === '-' ? '  LINKLI (patch yok)' : '  YAMALI  [' + r.patched + ']'));
  }
  console.log('');
}
