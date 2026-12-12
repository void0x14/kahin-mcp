// Bir patch json dosyasindaki yamayi TABAN binaryye (voidchrome) uygular ve
// testbuild/chrome olarak yazar. Kaynak: voidchrome (merge.js cikti).
// Not: testbuild/chrome calisiyorsa ETXTBSY olur -> once suruculeri durdur.
// Kullanim: node analysis/apply_subset.js <patch-json>
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';

function killChrome() {
  let killed = 0;
  for (const p of fs.readdirSync('/proc')) {
    if (!/^\d+$/.test(p)) continue;
    let exe = '';
    try { exe = fs.readlinkSync('/proc/' + p + '/exe'); } catch { continue; }
    if (exe.includes('/voidchrome/')) {
      try { process.kill(Number(p), 'SIGKILL'); killed++; } catch {}
    }
  }
  return killed;
}

const spec = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const list = spec.patches || spec;

// calisan surucu dosyayi kilitliyor -> once onu kapat
const k = killChrome();
if (k) {
  const until = Date.now() + 5000;
  while (Date.now() < until) {
    try { fs.unlinkSync(ROOT + '/testbuild/chrome'); break; } catch {}
    try { fs.rmSync(ROOT + '/testbuild/chrome'); break; } catch {}
    // dosyayi silemiyorsak (hard link degil, silinmeli) biraz bekle
    break;
  }
}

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
console.log('  ' + n + '/' + list.length + ' patch uygulandi -> testbuild/chrome (' + k + ' surucu durduruldu)');
