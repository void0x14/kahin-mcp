#!/bin/bash
# KALICI BROWSER OTURUMU
#
# Chrome'u bir kez acar, kendi X ekraninda (:99) calistirir ve ACIK TUTAR.
# Testler CDP (127.0.0.1:9222) uzerinden bu sabit tarayiciya baglanir.
# Boylece her test icin Chrome kapatilip acilmaz.
#
# Kullanim:
#   bash analysis/browser.sh start [binary]   # binary yoksa testbuild/chrome
#   bash analysis/browser.sh stop
#   bash analysis/browser.sh restart [binary]
#   bash analysis/browser.sh status
#   bash analysis/browser.sh nav <url>
#   bash analysis/browser.sh eval <js>
#   bash analysis/browser.sh cdp <method> <json-params>
set -u
ROOT=/home/void0x14/voidchrome
DISP=":99"
PROF=/tmp/opencode/browser99
PORT=9222

ensure_x() {
  # Xvfb :99 ayakta mi? degilse baslat (self-healing)
  if ! DISPLAY=$DISP xdpyinfo >/dev/null 2>&1; then
    setsid Xvfb $DISP -screen 0 1920x1080x24 -nolisten tcp > /tmp/opencode/xvfb99.log 2>&1 < /dev/null &
    for i in $(seq 1 20); do
      sleep 1
      DISPLAY=$DISP xdpyinfo >/dev/null 2>&1 && break
    done
    echo "  Xvfb $DISP baslatildi"
  fi
}

kill_chrome() {
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
  sleep 1
}

# Test betikleri (sandbox_audit vb.) 9222 portunu kendileri alir.
# Onlar calisirken kalici oturumun portu kapali olmali -> pause/resume.
pause()  { kill_chrome; echo "  kalici oturum duraklatildi (testler icin port serbest)"; }
resume() {
  ensure_x
  mkdir -p "$PROF/.config"; rm -rf "$PROF/ud"
  DISPLAY=$DISP HOME=$PROF nohup "$ROOT/testbuild/chrome" \
      --user-data-dir="$PROF/ud" --no-first-run --no-default-browser-check \
      > "$PROF/chrome.log" 2>&1 &
  for i in $(seq 1 30); do
    sleep 1
    [ "$(curl -s -m 3 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/json/version" 2>/dev/null)" = "200" ] \
      && { echo "  kalici oturum geri acildi"; return 0; }
  done
  echo "  !! kalici oturum acilmadi"
}

start_chrome() {
  BIN=${1:-$ROOT/testbuild/chrome}
  for attempt in 1 2 3; do
    kill_chrome
    ensure_x
    mkdir -p "$PROF/.config"
    rm -rf "$PROF/ud"
    DISPLAY=$DISP HOME=$PROF nohup "$BIN" \
        --user-data-dir="$PROF/ud" --no-first-run --no-default-browser-check \
        > "$PROF/chrome.log" 2>&1 &
    for i in $(seq 1 30); do
      sleep 1
      CODE=$(curl -s -m 3 -o /dev/null -w "%{http_code}" "http://127.0.0.1:$PORT/json/version" 2>/dev/null)
      [ "$CODE" = "200" ] && { echo "  tarayici hazir (DISPLAY=$DISP, CDP=$PORT)"; return 0; }
    done
    echo "  deneme $attempt basarisiz, tekrar deneniyor..." >&2
    sleep 3
  done
  echo "  !! tarayici acilmadi"; tail -5 "$PROF/chrome.log"; return 1
}

cmd=${1:-status}
case "$cmd" in
  start)   start_chrome "${2:-}" ;;
  stop)    kill_chrome; echo "  tarayici kapatildi" ;;
  restart) start_chrome "${2:-}" ;;
  status)
    CODE=$(curl -s -m 3 -o /dev/null -w "%{http_code}" "http://127.0.0.1:$PORT/json/version" 2>/dev/null)
    if [ "$CODE" = "200" ]; then
      echo "  tarayici ACIK (DISPLAY=$DISP, CDP=$PORT)"
      curl -s -m 3 "http://127.0.0.1:$PORT/json/version" | head -c 300; echo
    else
      echo "  tarayici KAPALI"
    fi ;;
  pause)  pause ;;
  resume) resume ;;
  nav)
    timeout 25 "$ROOT/agent/vc" exec Page.navigate "{\"url\":\"$2\"}" >/dev/null 2>&1
    sleep 3
    timeout 15 "$ROOT/agent/vc" exec Runtime.evaluate '{"expression":"location.href","returnByValue":true}' 2>&1 \
      | grep -o '"value":"[^"]*"' | head -1 ;;
  eval)
    timeout 15 "$ROOT/agent/vc" exec Runtime.evaluate "{\"expression\":\"$2\",\"returnByValue\":true}" 2>&1 \
      | grep -o '"value":.*' | head -1 ;;
  cdp)
    timeout 20 "$ROOT/agent/vc" exec "$2" "$3" 2>&1 | head -c 2000 ;;
esac
