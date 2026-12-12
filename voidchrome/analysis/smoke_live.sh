#!/bin/bash
# KALICI TARAYICI UZERINDE DUMAN TESTI (ac/kapa yok).
# Tarayici analysis/browser.sh ile bir kez acilir; bu script sadece CDP uzerinden
# gezinir ve sonucu raporlar.
set -u
ROOT=/home/void0x14/voidchrome

cd "$ROOT"
if ! curl -s -m 3 -o /dev/null http://127.0.0.1:9222/json/version; then
  echo "  !! tarayici kapali. Once: bash analysis/browser.sh start"
  exit 1
fi

echo "  /json/version -> 200"
for u in "https://testsafebrowsing.appspot.com/s/malware.html" "http://example.com/" "https://example.com/"; do
  timeout 25 "$ROOT/agent/vc" exec Page.navigate "{\"url\":\"$u\"}" > /dev/null 2>&1
  sleep 3
  VAL=$(timeout 15 "$ROOT/agent/vc" exec Runtime.evaluate '{"expression":"location.href","returnByValue":true}' 2>&1 | grep -o '"value":"[^"]*"' | head -1)
  echo "  $u -> ${VAL:-YOK}"
done
