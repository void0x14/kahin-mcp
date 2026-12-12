#!/bin/bash
# UD2 grup probu: verilen VA listesinin TAMAMI ud2 ile isaretlenir.
# Chrome acilirsa -> HICBIRi cagrilmadi. Cokerse -> en az biri cagrildi.
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
cd "$ROOT"

run_group() {
  node analysis/ud2_probe.js "$1" > /dev/null
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
  sleep 2
  T=/tmp/opencode/bsg; rm -rf "$T"; mkdir -p "$T/.config"
  HOME="$T" nohup "$ROOT/testud2/chrome" --user-data-dir="$T/ud" --no-first-run > "$T/chrome.log" 2>&1 &
  sleep 13
  C=$(curl -s -m 5 -o /dev/null -w "%{http_code}" "http://127.0.0.1:9222/json/version" 2>/dev/null)
  S=$(grep -ciE "illegal instruction|signal 4|SIGILL" "$T/chrome.log" 2>/dev/null | head -1)
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
  sleep 1
  if [ "$C" = "200" ] && [ "${S:-0}" = "0" ]; then R="HIC CAGRILMADI"; else R="EN AZ BIRI CAGRILDI (CDP=$C,sinyal=${S:-0})"; fi
  echo "  $(basename "$1") ($2 fonksiyon) -> $R"
}

for f in "$@"; do
  n=$(node -e 'console.log(JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).vas.length)' "$f")
  run_group "$f" "$n"
done
