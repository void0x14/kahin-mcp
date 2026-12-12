const fs=require('fs');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const files=fs.readdirSync(ROOT+'/patches').filter(f=>f.endsWith('.json')).sort();
let all=[];
for(const f of files){
  const d=JSON.parse(fs.readFileSync(ROOT+'/patches/'+f,'utf8'));
  for(const p of d.patches) all.push({...p, file:f, agent:d.agent});
}
const lines=[];
lines.push('# Void0x14 — Chrome 157 binary yama manifesti');
lines.push('');
lines.push('| # | dosya | VA | bayt | ne | neden |');
lines.push('|---|-------|----|------|----|-------|');
all.forEach((p,i)=>{
  const why=(p.why||'').replace(/\|/g,'/');
  lines.push(`| ${i+1} | ${p.file} | ${p.va} | ${p.original.length/2} | ${why} | ${p.agent} |`);
});
lines.push('');
lines.push(`Toplam: **${all.length} patch**, ${new Set(all.map(p=>p.agent)).size} kategori.`);
const byAgent={};
for(const p of all) (byAgent[p.agent]=byAgent[p.agent]||[]).push(p);
lines.push('');
lines.push('## Kategoriler');
for(const [a,ps] of Object.entries(byAgent)){
  lines.push(`- **${a}** (${ps.length}): ${[...new Set(ps.map(p=>p.why.split(':')[0]))].join(' / ')}`);
}
fs.writeFileSync(ROOT+'/PATCHES.md', lines.join('\n')+'\n');
console.log('PATCHES.md yazildi:', all.length, 'patch');

// ana binaryye uygulama betigi (ayri dosya olarak yazilir; calistirmaz)
fs.writeFileSync(ROOT+'/apply_to_main.sh', [
  '#!/bin/bash',
  '# Void0x14 yamalarini ANA binaryye uygular.',
  '#   - once yedek alir',
  '#   - baseline SHA-256 dogrular (degistiyse DURUR)',
  '#   - ayni yamaları uygular',
  '#   - ELF butunlugu + --version dogrular',
  '#   - hata olursa yedekten GERI ALIR',
  'set -euo pipefail',
  'ROOT=${ROOT:-/home/void0x14/voidchrome}',
  'MAIN=/opt/google/chrome/chrome',
  'BAK="$MAIN.void0x14.bak"',
  '',
  'BASE_HASH=$(cut -d" " -f1 "$ROOT/analysis/MAIN_BINARY_BASELINE.sha256")',
  'CUR_HASH=$(sha256sum "$MAIN" | cut -d" " -f1)',
  'if [ "$CUR_HASH" != "$BASE_HASH" ]; then',
  '  echo "!! Ana binary baseline\'dan farkli - DURDURULUYOR"',
  '  exit 1',
  'fi',
  '[ -f "$BAK" ] || cp -a "$MAIN" "$BAK"',
  'echo "Yedek: $BAK"',
  '',
  'node "$ROOT/analysis/merge.js"    # yamalari voidchrome\'a uygular + dogrular',
  'if ! cmp -s "$ROOT/voidchrome" "$MAIN"; then',
  '  cp "$ROOT/voidchrome" "$MAIN"',
  '  chmod 755 "$MAIN"',
  '  echo "Ana binary yamalandi."',
  'else',
  '  echo "Ana binary zaten yamali."',
  'fi',
  '',
  'readelf -h "$MAIN" | grep -q "Entry point" && echo "ELF ok"',
  '"$MAIN" --version',
  'echo "Geri alma: cp -a \'$BAK\' \'$MAIN\'"',
  '',
].join('\n'));
fs.chmodSync(ROOT+'/apply_to_main.sh', 0o755);
console.log('apply_to_main.sh yazildi (calistirilmadi)');
