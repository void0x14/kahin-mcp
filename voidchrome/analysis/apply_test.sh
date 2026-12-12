#!/bin/bash
# Kalici tarayici uzerinde patch kumesi testi.
# Tarayici YALNIZCA binary degistiginde yeniden baslatilir; testler CDP uzerinden
# yapilir (ac/kapa dongusu yok).
#
# Kullanim: bash analysis/apply_test.sh <patch-json> [label]
set -u
ROOT=/home/void0x14/voidchrome
cd "$ROOT"

SPEC=${1:?patch json ver}
LABEL=${2:-test}

# 1) yamayi taban binaryye uygula (testbuild/chrome uzerine)
node analysis/apply_subset.js "$SPEC" || exit 1

# 2) tarayiciyi YENIDEN baslat (binary degisti)
bash analysis/browser.sh start > /dev/null 2>&1

sleep 2
CODE=$(curl -s -m 4 -o /dev/null -w "%{http_code}" http://127.0.0.1:9222/json/version 2>/dev/null)
if [ "$CODE" != "200" ]; then
  echo "  [$LABEL] TARAYICI ACILMADI (CDP=$CODE) -> BASARISIZ"
  tail -3 /tmp/opencode/browser99/chrome.log | sed 's/^/     /'
  exit 1
fi

OUT=$(timeout 200 bash analysis/smoke_live.sh 2>&1)
if echo "$OUT" | grep -q "YOK"; then
  echo "  [$LABEL] GECINDE GOMEZDI:"
  echo "$OUT" | sed 's/^/     /'
  exit 1
fi
echo "  [$LABEL] GECTI"
echo "$OUT" | sed 's/^/     /'
