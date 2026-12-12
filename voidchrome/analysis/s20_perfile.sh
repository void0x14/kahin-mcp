#!/bin/bash
# security20 patch'lerini DOSYA DOSYA test eder: her dosya grubunu 130-patch'li
# taban binaryye uygular, smoke testi calistirir, GECEN/SEGFAULT olanlari raporlar.
# Kullanim: bash analysis/s20_perfile.sh
set -u
ROOT=/home/void0x14/voidchrome
cd "$ROOT"

FILES=$(node -e '
const fs=require("fs");
const d=JSON.parse(fs.readFileSync("patches/security20.json","utf8"));
const s=new Set();
for(const p of d.patches) s.add(p.evidence.split(" ")[0]);
console.log([...s].join("\n"));')

OUT=/tmp/opencode/s20_perfile.txt
: > "$OUT"

for f in $FILES; do
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
  sleep 2
  node analysis/s20_subset.js "only:$f" > /dev/null
  CODE=$(curl -s -m 4 -o /dev/null -w "%{http_code}" http://127.0.0.1:9222/json/version 2>/dev/null)
  # CDP yoksa smoke ile dogrula
  RES="?"
  if [ "$CODE" != "200" ]; then
    R=$(timeout 300 bash analysis/smoke.sh 2>&1 | grep -E "json/version" | head -1)
    RES="$R"
  else
    RES="  /json/version -> 200"
  fi
  if echo "$RES" | grep -q "200"; then
    echo "GECTI  $f   $RES" | tee -a "$OUT"
  else
    echo "KALDI  $f   $RES" | tee -a "$OUT"
  fi
done

echo
echo "=== SONUC ===" | tee -a "$OUT"
grep -c GECTI "$OUT" | sed 's/^/  gecen dosya: /'
grep KALDI "$OUT" | sed 's/^/  /'
