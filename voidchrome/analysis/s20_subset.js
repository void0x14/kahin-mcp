#!/usr/bin/env node
// security20 patch'lerinden bir ALT-KUME uygulayip testbuild/chrome uretir.
// Kullanim: node analysis/s20_subset.js <grup>   (grup: "sandbox" | "guvenlik" | "hepsi" | <dosya adi>)
// Sonuc: testbuild/chrome yazilir.
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const spec = JSON.parse(fs.readFileSync(ROOT + '/patches/security20.json', 'utf8'));
const group = process.argv[2] || 'hepsi';

const fileOf = p => p.evidence.split(' ')[0];
let list = spec.patches;
if (group === 'sandbox') list = spec.patches.filter(p => /sandbox\//.test(p.evidence));
else if (group === 'guvenlik') list = spec.patches.filter(p => !/sandbox\//.test(p.evidence));
else if (group.startsWith('except:')) {
  const ex = group.slice(7);
  list = spec.patches.filter(p => !fileOf(p).includes(ex));
} else if (group !== 'hepsi') list = spec.patches.filter(p => fileOf(p).includes(group));

const out = Buffer.from(fs.readFileSync(ROOT + '/voidchrome'));
let n = 0;
for (const p of list) {
  const o = parseInt(p.offset_hex, 16);
  const orig = Buffer.from(p.original, 'hex');
  const repl = Buffer.from(p.replacement, 'hex');
  if (orig.length !== repl.length) { console.log('  UYUMSUZ ' + p.va); continue; }
  if (!out.slice(o, o + orig.length).equals(orig)) { console.log('  UYUSMUYOR ' + p.va); continue; }
  repl.copy(out, o);
  n++;
}
fs.writeFileSync(ROOT + '/testbuild/chrome', out);
fs.chmodSync(ROOT + '/testbuild/chrome', 0o755);
console.log('  ' + group + ': ' + n + '/' + spec.patches.length + ' patch uygulandi -> testbuild/chrome');
