#!/bin/bash
# BIR DOSYA GRUBU ICINDEKI patch'leri IKILI ARAMA ile cozer.
# Kullanim: bash analysis/s20_bisect_file.sh <s20-json> <dosya-adi>
#   ornek: bash analysis/s20_bisect_file.sh /tmp/opencode/s20_pending.json sb_local_database_manager.cc
#
# Her adimda: testbuild/chrome guncellenir, tarayici BIR KEZ yeniden baslar,
# CDP uzerinden duman testi yapilir.
set -u
ROOT=/home/void0x14/voidchrome
cd "$ROOT"
SPEC=${1:?s20 json}
FILE=${2:?dosya adi}

node -e '
const fs=require("fs");
const d=JSON.parse(fs.readFileSync(process.argv[1],"utf8"));
const list=d.patches.filter(p=>p.evidence.split(":")[0].endsWith(process.argv[2]));
fs.writeFileSync("/tmp/opencode/bis_file.json",JSON.stringify({patches:list},null,1));
console.log("  dosyadaki patch sayisi: "+list.length);
' "$SPEC" "$FILE"

test_set() {
  # $1 = json -> 0 gecti, 1 kaldi
  timeout 400 bash analysis/apply_test.sh "$1" "bis" > /tmp/opencode/bis_step.txt 2>&1
  if grep -q "GECTI" /tmp/opencode/bis_step.txt; then return 0; else return 1; fi
}

CUR=/tmp/opencode/bis_cur.json
cp /tmp/opencode/bis_file.json "$CUR"

echo "=== ikili arama basliyor ==="
while true; do
  N=$(node -e 'console.log(JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).patches.length)' "$CUR")
  [ "$N" -le 1 ] && break
  H=$((N/2))
  node -e '
const fs=require("fs");
const d=JSON.parse(fs.readFileSync(process.argv[1],"utf8"));
const h=Math.ceil(d.patches.length/2);
fs.writeFileSync("/tmp/opencode/bis_half.json",JSON.stringify({patches:d.patches.slice(0,h)},null,1));
console.error("  [sol " + h + " / sag " + (d.patches.length-h) + "]");
' "$CUR"
  if test_set /tmp/opencode/bis_half.json; then
    echo "  sol yarida sucul YOK -> sag yarida ara"
    node -e '
const fs=require("fs");
const d=JSON.parse(fs.readFileSync(process.argv[1],"utf8"));
const h=Math.ceil(d.patches.length/2);
fs.writeFileSync(process.argv[2],JSON.stringify({patches:d.patches.slice(h)},null,1));
' "$CUR" "$CUR"
  else
    echo "  sol yarida sucul VAR -> sol yarida ara"
    cp /tmp/opencode/bis_half.json "$CUR"
  fi
done

echo
echo "=== SUCUL ==="
node -e '
const fs=require("fs");
const d=JSON.parse(fs.readFileSync("/tmp/opencode/bis_cur.json","utf8"));
for(const p of d.patches) console.log("  "+p.va+"  "+p.original+" -> "+p.replacement+"  | "+p.evidence.slice(0,110));
'
