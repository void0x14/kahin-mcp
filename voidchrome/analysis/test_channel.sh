#!/bin/bash
# Kontrol kanali canli testi: hicbir bayrak, hicbir pref, hicbir politika olmadan
# CDP'nin acilip /json/version'in calistigini olc.
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
T=/tmp/opencode/cdptest
LOG=/tmp/opencode/cdptest.log

# 1) eski test sureclerini oldur (PID ile, pkill kullanma) -> ETXTBSY icin once
#    Kendi PID'mizi ve script yolumuzu (..../voidchrome/...) HARIC TUT
SELF=$$
for p in $(ps -eo pid,args | grep "testbuild/chrome" | grep -v grep | awk '{print $1}'); do
  [ "$p" = "$SELF" ] && continue
  kill -9 "$p" 2>/dev/null
done
sleep 3

# 2) testbuild hazirla
mkdir -p "$ROOT/testbuild"
for f in "$ROOT"/chrome-tree/*; do
  b=$(basename "$f")
  [ -e "$ROOT/testbuild/$b" ] || ln -sf "$f" "$ROOT/testbuild/$b"
done
cp "$ROOT/voidchrome" "$ROOT/testbuild/chrome" || { echo "CP BASARISIZ (ETXTBSY)"; exit 1; }
chmod 755 "$ROOT/testbuild/chrome"

# 3) temiz profil: HICBIR pref, HICBIR politika, HICBIR bayrak yok
rm -rf "$T"; mkdir -p "$T/.config"
export HOME="$T"

cd "$ROOT/testbuild"
./chrome --user-data-dir="$T/ud" --no-first-run > "$LOG" 2>&1 &
CPID=$!
sleep 14

echo "=== Chrome PID: $CPID ==="
echo
echo "--- DevToolsActivePort ---"
if [ -f "$T/ud/DevToolsActivePort" ]; then
  cat "$T/ud/DevToolsActivePort"; echo
else
  echo "YOK"
fi
echo
echo "--- stderr'daki DevTools satiri ---"
grep -i "devtools" "$LOG" | head -3
echo
echo "--- komut satirinda bayrak var mi? (olmamali) ---"
tr '\0' ' ' < /proc/$CPID/cmdline | grep -o "remote-debugging[^ ]*" || echo "bayrak YOK (dogru)"
echo
PORT=9222
echo "--- GET /json/version ---"
curl -s -m 6 "http://127.0.0.1:$PORT/json/version" | head -c 600
echo
echo "--- GET /json/list ---"
curl -s -m 6 "http://127.0.0.1:$PORT/json/list" | head -c 400
echo
echo "--- PUT /json/new?about:blank ---"
curl -s -m 6 -X PUT "http://127.0.0.1:$PORT/json/new?about:blank" | head -c 400
echo
echo "--- GET / (kesif sayfasi) ---"
curl -s -m 6 -o /dev/null -w "http_code=%{http_code}\n" "http://127.0.0.1:$PORT/"
echo
echo "=== SANDBOX KONTROLU ==="
SHELLNS=$(readlink /proc/self/ns/user)
echo "shell ns/user : $SHELLNS"
BAD=0; TOT=0
for p in $(ps -eo pid,args | grep "$ROOT/testbuild/chrome" | grep -v grep | awk '{print $1}'); do
  TOT=$((TOT+1))
  n=$(readlink /proc/$p/ns/user 2>/dev/null)
  if [ "$n" != "$SHELLNS" ]; then BAD=$((BAD+1)); echo "  AYRIK NS: pid=$p ns=$n"; fi
done
echo "Chrome alt sureci: $TOT | izole olan: $BAD"
echo
kill -9 $CPID 2>/dev/null
echo "TEST BITTI"
