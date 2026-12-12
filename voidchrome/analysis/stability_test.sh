#!/bin/bash
# Kararlilik testi: yamalı binary N kez acilir, her seferinde browser processi
# canli mi ve CDP ucu yanit veriyor mu kontrol edilir.
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
N=${1:-3}
T=/tmp/opencode/stab
LOG=/tmp/opencode/stab.log

kill_voidchrome() {
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
}

for i in $(seq 1 $N); do
  kill_voidchrome; sleep 2
  rm -rf "$T"; mkdir -p "$T/.config"
  export HOME="$T"
  cd "$ROOT/testbuild"
  ./chrome --user-data-dir="$T/ud" --no-first-run > "$LOG" 2>&1 &
  CPID=$!
  sleep 20
  if kill -0 "$CPID" 2>/dev/null; then ALIVE="canli"; else ALIVE="OLDU"; fi
  HTTP=$(curl -s -m 5 -o /dev/null -w "%{http_code}" "http://127.0.0.1:9222/json/version")
  echo "  deneme $i: browser=$ALIVE  /json/version=$HTTP"
  if [ "$ALIVE" = "OLDU" ] || [ "$HTTP" != "200" ]; then
    echo "  --- son 6 log satiri ---"
    tail -6 "$LOG" | sed 's/^/    /'
  fi
done
kill_voidchrome
echo "KARARLILIK TESTI BITTI"
