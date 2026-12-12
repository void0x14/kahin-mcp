const fs=require('fs');
const p='/home/void0x14/voidchrome/analysis/run_regression.sh';
let s=fs.readFileSync(p,'utf8');
// her "=== N)" basligindan once cleanup() cagir (9222 port paylasimi yarisini onle)
let n=0;
s=s.replace(/^(echo "=== \d\))/gm, (m)=>{ n++; return 'cleanup\n'+m; });
fs.writeFileSync(p,s);
console.log('cleanup() eklendi:', n, 'bolum');
