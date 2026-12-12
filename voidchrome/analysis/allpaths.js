// Binary'deki tum "*.cc" kaynak yollarini listele (update/omaha/extension ile ilgili olanlar).
const fs = require('fs');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const RE = /[A-Za-z0-9_./+-]{4,90}\.cc/g;
const seen = new Map();
let m;
while ((m = RE.exec(b.toString('latin1'))) !== null) {
  const s = m[0];
  if (!s.includes('/')) continue;
  seen.set(s, (seen.get(s) || 0) + 1);
}
const keys = [...seen.keys()].sort();
console.log('toplam kaynak yolu:', keys.length);
console.log('\n=== update / omaha / component / extension ile ilgili ===');
for (const k of keys) {
  if (/updat|omaha|component|extension/i.test(k)) console.log('  ' + k);
}
console.log('\n=== tum liste (ilk 120) ===');
keys.slice(0, 120).forEach(k => console.log('  ' + k));
