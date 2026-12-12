#!/bin/bash
# KUMULATIF patch testi: dosya gruplarini TEK TEK ekleyerek ilerler.
# Her adimda binary degistigi icin tarayici BIR KEZ yeniden baslatilir
# (analysis/browser.sh) ve test CDP uzerinden yapilir. Acil/kapa dongusu yok.
#
# Kullanim: bash analysis/s20_cumulative.sh <s20-json> <grup: sandbox|guvenlik>
set -u
ROOT=/home/void0x14/voidchrome
cd "$ROOT"
SPEC=${1:?s20 json}
GROUP=${2:-guvenlik}

FILES=$(node -e '
const fs=require("fs");
const d=JSON.parse(fs.readFileSync(process.argv[1],"utf8"));
const s=new Set();
for(const p of d.patches){
  const f=p.evidence.split(" ")[0];
  if(process.argv[2]==="sandbox" && !/sandbox\//.test(f)) continue;
  if(process.argv[2]==="guvenlik" && /sandbox\//.test(f)) continue;
  s.add(f);
}
console.log([...s].join("\n"));' "$SPEC" "$GROUP")

OUT=/tmp/opencode/s20_cum_$GROUP.txt
: > "$OUT"
ACC=/tmp/opencode/s20_acc.json

for f in $FILES; do
  node -e '
const fs=require("fs");
const all=JSON.parse(fs.readFileSync(process.argv[1],"utf8")).patches;
const grp=process.argv[2];
const cur=fs.existsSync("/tmp/opencode/s20_acc.json")
  ? JSON.parse(fs.readFileSync("/tmp/opencode/s20_acc.json","utf8")).patches : [];
const add=all.filter(p=>p.evidence.split(" ")[0]===grp);
const merged=[...cur];
for(const p of add) if(!merged.some(q=>q.offset===p.offset)) merged.push(p);
fs.writeFileSync("/tmp/opencode/s20_acc.json",JSON.stringify({patches:merged},null,1));
console.log("  biriktirilen: "+merged.length);
' "$SPEC" "$f"

  timeout 400 bash analysis/apply_test.sh "$ACC" "cum:$f" > /tmp/opencode/s20_cum_step.txt 2>&1
  if grep -q "GECTI" /tmp/opencode/s20_cum_step.txt; then
    echo "GECTI  $f" | tee -a "$OUT"
  else
    echo "KALDI  $f" | tee -a "$OUT"
    grep -E "TARAYICI|GECINDE" /tmp/opencode/s20_cum_step.txt | head -3 | sed 's/^/     /' | tee -a "$OUT"
    echo "  -> BIRIKTIRILEN SAYI: $(node -e 'console.log(JSON.parse(require("fs").readFileSync("/tmp/opencode/s20_acc.json","utf8")).patches.length)')" | tee -a "$OUT"
    break
  fi
done

echo
echo "=== $GROUP SONUC ===" | tee -a "$OUT"
cat "$OUT" | tee -a "$OUT"
