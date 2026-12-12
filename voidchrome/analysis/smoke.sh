#!/bin/bash
# Hizli duman testi: Chrome acilir mi, CDP acar mi, gezinme calisir mi?
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
T=/tmp/opencode/smoke
cd "$ROOT"

for p in $(ls /proc | grep -E '^[0-9]+$'); do
  exe=$(readlink "/proc/$p/exe" 2>/dev/null)
  case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
done
sleep 3

rm -rf "$T"; mkdir -p "$T/.config"
HOME="$T" nohup "$ROOT/testbuild/chrome" --user-data-dir="$T/ud" --no-first-run > "$T/chrome.log" 2>&1 &
sleep 15
CODE=$(curl -s -m 5 -o /dev/null -w "%{http_code}" "http://127.0.0.1:9222/json/version" 2>/dev/null)
echo "  /json/version -> $CODE"

for u in "https://testsafebrowsing.appspot.com/s/malware.html" "http://example.com/" "https://example.com/"; do
  timeout 20 "$ROOT/agent/vc" exec Page.navigate "{\"url\":\"$u\"}" > /dev/null 2>&1
  sleep 4
  VAL=$(timeout 12 "$ROOT/agent/vc" exec Runtime.evaluate '{"expression":"location.href","returnByValue":true}' 2>&1 | grep -o '"value":"[^"]*"' | head -1)
  echo "  $u -> ${VAL:-YOK}"
done

echo "  --- log (son 4) ---"
tail -4 "$T/chrome.log" | sed 's/^/  /'
