#!/bin/bash
# Minimal C ajanin (vc) yamalı Chrome'a karsi uctan uca testi.
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
T=/tmp/opencode/vctest
LOG=/tmp/opencode/vctest.log

kill_voidchrome() {
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink /proc/$p/exe 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
}
kill_voidchrome; sleep 2
cp "$ROOT/voidchrome" "$ROOT/testbuild/chrome"; chmod 755 "$ROOT/testbuild/chrome"

rm -rf "$T"; mkdir -p "$T/.config"
export HOME="$T"
cd "$ROOT/testbuild"
./chrome --user-data-dir="$T/ud" --no-first-run > "$LOG" 2>&1 &
sleep 13
[ -f "$T/ud/DevToolsActivePort" ] || { echo "Chrome CDP acilmadi"; exit 1; }

VC="$ROOT/agent/vc"
echo "=== 1) vc info (Browser.getVersion) ==="
"$VC" info | head -c 400; echo
echo
echo "=== 2) vc targets (Target.getTargets) ==="
"$VC" targets | head -c 600; echo
echo
echo "=== 3) vc exec Runtime.evaluate 1+2+3 ==="
"$VC" exec Runtime.evaluate '{"expression":"1+2+3","returnByValue":true}' | head -c 600; echo
echo
echo "=== 4) vc exec Page.navigate ==="
"$VC" exec Page.navigate '{"url":"data:text/html,<title>VC</title><p id=p>agent-ok</p>"}' | head -c 600; echo
sleep 1
echo
echo "=== 5) evaluate ile sonuc oku ==="
"$VC" exec Runtime.evaluate '{"expression":"document.getElementById(\"p\").textContent","returnByValue":true}' | head -c 600; echo
echo
echo "=== 6) stdio komut modu (3 komut, cift yonlu) ==="
printf '%s\n%s\n%s\n' \
  '{"id":1,"method":"Browser.getVersion"}' \
  '{"id":2,"method":"Runtime.evaluate","params":{"expression":"6*7","returnByValue":true}}' \
  '{"id":3,"method":"Target.getTargets"}' \
  | "$VC" | grep -E "^CDP" | cut -c1-260
echo
echo "=== 7) hata durumu: gecersiz method ==="
"$VC" exec Foo.bar '{}' | head -c 220; echo
echo
echo "=== 8) Chrome kapanmadi mi? (kanal ayakta) ==="
curl -s -m 5 "http://127.0.0.1:9222/json/version" | head -c 90; echo

kill_voidchrome
echo
echo "VC AJAN TESTI: TAMAMLANDI"
