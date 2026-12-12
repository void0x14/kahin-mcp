// Binary'deki tum kaynak yolu string'lerini (".cc" ile biten) topla.
const fs = require('fs');
const B = '/home/void0x14/voidchrome/bin/chrome';
const b = fs.readFileSync(B);
const needle = Buffer.from('.cc', 'latin1');
const set = new Map();
let i = 0;
while (true) {
  i = b.indexOf(needle, i);
  if (i < 0) break;
  // string baslangici: NUL'a kadar geri git
  let s = i;
  while (s > 0 && b[s - 1] !== 0) s--;
  // string sonu: NUL
  let e = b.indexOf(0, i);
  if (e < 0) e = b.length;
  const str = b.toString('latin1', s, e);
  if (/^[A-Za-z0-9_./+-]{4,120}$/.test(str) && str.includes('/')) {
    set.set(str, (set.get(str) || 0) + 1);
  }
  i += 3;
}
const keys = [...set.keys()].sort();
console.log('toplam kaynak yolu:', keys.length);
console.log('\n=== update / omaha / component / extension / updater ===');
for (const k of keys) if (/updat|omaha|component|extension/i.test(k)) console.log('  ' + k);
