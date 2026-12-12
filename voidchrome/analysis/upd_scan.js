const fs = require('fs');
const cp = require('child_process');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000, TEXT_LEN = 0xe38dcc0;

function findAll(s) {
  const o = []; let i = 0; const n = Buffer.from(s, 'latin1');
  while (true) { i = b.indexOf(n, i); if (i < 0) break; o.push(i); i++; }
  return o;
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
function stringStart(a) { let s = a; while (s > 0 && b[s - 1] !== 0) s--; return s; }
function stringAt(a) { const s = stringStart(a); const e = b.indexOf(0, s); return b.toString('latin1', s, e); }

// components/updater (eklenti + bilesen guncelleme) ve extension updater
const PATHS = [
  'components/updater/omaha_request.cc',
  'components/updater/omaha_request.h',
  'components/updater/updater_configuration.cc',
  'components/updater/configurator.cc',
  'components/updater/policy_manager.cc',
  'components/updater/component_updater.cc',
  'chrome/browser/updater/omaha_client.cc',
  'chrome/browser/updater/updater.cc',
  'chrome/browser/extensions/extension_updater.cc',
  'chrome/browser/extensions/update_checker.cc',
  'chrome/browser/extensions/extension_service.cc',
  'chrome/browser/updater/super_dry_run.cc',
  'chrome/browser/component_updater/chrome_component_installer.cc',
];

for (const p of PATHS) {
  let any = false;
  for (const a of findAll(p)) {
    if (a > 0x33d2000) continue;
    const S = stringStart(a); any = true;
    const xs = xrefsTo(S);
    const funcs = new Set();
    for (const va of xs) { const fo = findFuncStart(va); if (fo >= 0) funcs.add(fo - TEXT_OFF + TEXT_VA); }
    console.log(`${p}`);
    console.log(`   str@0x${S.toString(16)} ("${stringAt(S).slice(0, 60)}") xref=${xs.length}`);
    if (xs.length) console.log(`   fonklar: ${[...funcs].sort((x, y) => x - y).map(f => '0x' + f.toString(16)).join(' ')}`);
  }
  if (!any) console.log(`${p}\n   (yok)`);
}
