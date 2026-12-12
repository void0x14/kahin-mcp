#!/bin/bash
# UD2 ERISILEBILIRLIK OLCUMU (guvenilir surum)
#
# Yontem: secilen fonksiyonun ilk 2 baytini ud2 (SIGILL) ile degistirir.
# Cagrilan fonksiyon aninda SIGILL ile oldurur -> Chrome processu olur.
# Cagrilmayan fonksiyon hicbir etki yaratmaz -> Chrome ayakta kalir.
#
# Tespit: Chrome processu AYAKTA MI? (kill -0) + CDP yaniti.
#   yasamis + CDP=200  -> HIC CAGRILMADI
#   olmus              -> CAGRILDI (SIGILL)
#
# Cikti: analysis/reach_table.txt (her VA icin sonuc)
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
cd "$ROOT"

mkdir -p "$ROOT/testud2"
for f in "$ROOT"/chrome-tree/*; do
  b=$(basename "$f")
  [ -e "$ROOT/testud2/$b" ] || ln -sf "../chrome-tree/$b" "$ROOT/testud2/$b"
done

OUT=${OUT:-$ROOT/analysis/reach_table.txt}
if [ "${APPEND:-0}" != "1" ]; then
  {
    echo "# UD2 ERISILEBILIRLIK OLCUMU"
    echo "# ud2 -> SIGILL: cagrilan fonksiyon aninda olur; cagrilmayan etkisiz."
    echo "# uretim: analysis/ud2_reach.sh  |  tarih: $(date '+%Y-%m-%d %H:%M')"
    echo ""
  } > "$OUT"
fi

for VA in "$@"; do
  printf '{"vas":["%s"]}\n' "$VA" > /tmp/opencode/va_one.json
  node analysis/ud2_probe.js /tmp/opencode/va_one.json > /dev/null

  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
  sleep 2

  T=/tmp/opencode/ud2t
  rm -rf "$T"; mkdir -p "$T/.config"
  HOME="$T" nohup "$ROOT/testud2/chrome" --user-data-dir="$T/ud" --no-first-run > "$T/chrome.log" 2>&1 &
  CPID=$!
  sleep 13
  # gezinme + SB sayfasi (daha fazla kod yolu tetikler)
  timeout 15 "$ROOT/agent/vc" exec Page.navigate '{"url":"http://example.com/"}' > /dev/null 2>&1
  timeout 15 "$ROOT/agent/vc" exec Page.navigate '{"url":"https://testsafebrowsing.appspot.com/s/malware.html"}' > /dev/null 2>&1
  sleep 5
  CODE=$(curl -s -m 5 -o /dev/null -w "%{http_code}" "http://127.0.0.1:9222/json/version" 2>/dev/null)

  ALIVE=no
  if kill -0 "$CPID" 2>/dev/null; then ALIVE=yes; fi

  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
  wait "$CPID" 2>/dev/null
  sleep 1

  if [ "$ALIVE" = "no" ]; then
    LINE="  $VA  CAGRILDI            (SIGILL: process oldu)"
  elif [ "$CODE" = "200" ]; then
    LINE="  $VA  HIC CAGRILMADI"
  else
    LINE="  $VA  BELIRSIZ            (yasadi ama CDP=$CODE)"
  fi
  echo "$LINE" >> "$OUT"
  echo "$LINE"
done

cp "$ROOT/voidchrome" "$ROOT/testbuild/chrome" && chmod 755 "$ROOT/testbuild/chrome"
echo "  (testbuild gercek yamalı binary ile yenilendi)"
