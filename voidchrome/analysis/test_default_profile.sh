#!/bin/bash
# TEST 2: default user-data-dir (kullanici profili) ile kontrol kanali
# Chrome 136+ "varsayilan kullanici verisi dizini" engelini kaldirdi mi?
# --user-data-dir YOK; HOME gecici -> default dir = $HOME/.config/google-chrome
set -u
ROOT=/home/void0x14/voidchrome
T=/tmp/opencode/cdptest_def
LOG=/tmp/opencode/cdptest_def.log

for p in $(ps -eo pid,args | grep "testbuild/chrome" | grep -v grep | awk '{print $1}'); do
  kill -9 "$p" 2>/dev/null
done
sleep 3

rm -rf "$T"; mkdir -p "$T/.config"
export HOME="$T"

cd "$ROOT/testbuild"
# HICBIR --user-data-dir bayragi -> Chrome kendi default dizinini kullanir
./chrome --no-first-run > "$LOG" 2>&1 &
CPID=$!
sleep 14

echo "=== PID $CPID ==="
echo "--- default profil dizini ---"
ls -d "$T/.config/google-chrome" 2>/dev/null && ls "$T/.config/google-chrome" | head -8
echo
echo "--- DevToolsActivePort (default profile) ---"
if [ -f "$T/.config/google-chrome/DevToolsActivePort" ]; then
  cat "$T/.config/google-chrome/DevToolsActivePort"; echo
else
  echo "YOK  <-- ENGEL KALDIYSA BURASI BOS OLUR"
fi
echo
echo "--- stderr ---"
grep -i "devtools\|remote debug" "$LOG" | head -3
echo
echo "--- komut satiri ---"
tr '\0' ' ' < /proc/$CPID/cmdline; echo
echo
PORT=9222
echo "--- /json/version ---"
curl -s -m 6 "http://127.0.0.1:$PORT/json/version" | head -c 300
echo
echo
echo "--- /json/list (ilk hedef) ---"
curl -s -m 6 "http://127.0.0.1:$PORT/json/list" | head -c 200
echo
kill -9 $CPID 2>/dev/null
echo "TEST2 BITTI"
