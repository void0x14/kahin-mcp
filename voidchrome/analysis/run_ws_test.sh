#!/bin/bash
# Chrome'u baslat (bayrak/pref/politika YOK) + WS uctan uca test
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
T=/tmp/opencode/cdptest
LOG=/tmp/opencode/cdptest.log

for p in $(ps -eo pid,args | grep "testbuild/chrome" | grep -v grep | awk '{print $1}'); do
  kill -9 "$p" 2>/dev/null
done
sleep 3

rm -rf "$T"; mkdir -p "$T/.config"
export HOME="$T"
cd "$ROOT/testbuild"
./chrome --user-data-dir="$T/ud" --no-first-run > "$LOG" 2>&1 &
CPID=$!
sleep 13

if [ ! -f "$T/ud/DevToolsActivePort" ]; then
  echo "HATA: DevToolsActivePort olusmadi"; grep -i devtools "$LOG" | head -3; kill -9 $CPID; exit 1
fi

node "$ROOT/analysis/ws_test.js" "$T/ud/DevToolsActivePort"
RC=$?
kill -9 $CPID 2>/dev/null
exit $RC
