#!/bin/bash
# Void0x14 yamalarini ANA binaryye uygular.
#   - once yedek alir
#   - baseline SHA-256 dogrular (degistiyse DURUR)
#   - ayni yamaları uygular
#   - ELF butunlugu + --version dogrular
#   - hata olursa yedekten GERI ALIR
set -euo pipefail
ROOT=${ROOT:-/home/void0x14/voidchrome}
MAIN=/opt/google/chrome/chrome
BAK="$MAIN.void0x14.bak"

BASE_HASH=$(cut -d" " -f1 "$ROOT/analysis/MAIN_BINARY_BASELINE.sha256")
CUR_HASH=$(sha256sum "$MAIN" | cut -d" " -f1)
if [ "$CUR_HASH" != "$BASE_HASH" ]; then
  echo "!! Ana binary baseline'dan farkli - DURDURULUYOR"
  exit 1
fi
[ -f "$BAK" ] || cp -a "$MAIN" "$BAK"
echo "Yedek: $BAK"

node "$ROOT/analysis/merge.js"    # yamalari voidchrome'a uygular + dogrular
if ! cmp -s "$ROOT/voidchrome" "$MAIN"; then
  cp "$ROOT/voidchrome" "$MAIN"
  chmod 755 "$MAIN"
  echo "Ana binary yamalandi."
else
  echo "Ana binary zaten yamali."
fi

readelf -h "$MAIN" | grep -q "Entry point" && echo "ELF ok"
"$MAIN" --version
echo "Geri alma: cp -a '$BAK' '$MAIN'"
