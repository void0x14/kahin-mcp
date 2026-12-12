#!/bin/bash
# UD2 IKILI ARAMA: verilen VA listesinde calisma zamaninda CAGRILAN fonksiyonlari bulur.
# Yontem: listenin yarisine ud2 konur; Chrome cokerse o yarida en az biri cagrilir.
# Kullanim: bash analysis/ud2_bisect.sh <vajson_dosya>
#
# NOT: SPLIT sayaci alt-kabukta (command substitution) artmadigi icin yari bolme
# TEK bir node cagriyla iki ayri dosya yazar.
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
cd "$ROOT"
SRC=${1:?vajson dosyasi ver}

survives() {
  # $1 = va listesi dosyasi -> 0 yasadi, 1 coktu
  node analysis/ud2_probe.js "$1" > /dev/null
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
  sleep 2
  T=/tmp/opencode/bis; rm -rf "$T"; mkdir -p "$T/.config"
  HOME="$T" nohup "$ROOT/testud2/chrome" --user-data-dir="$T/ud" --no-first-run > "$T/chrome.log" 2>&1 &
  sleep 12
  C=$(curl -s -m 5 -o /dev/null -w "%{http_code}" "http://127.0.0.1:9222/json/version" 2>/dev/null)
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
  sleep 1
  [ "$C" = "200" ] && return 0 || return 1
}

# split <kaynak> <sol_dosya> <sag_dosya>
split() {
  node -e '
    const fs=require("fs");
    const d=JSON.parse(fs.readFileSync(process.argv[1],"utf8"));
    const half=Math.ceil(d.vas.length/2);
    fs.writeFileSync(process.argv[2],JSON.stringify({vas:d.vas.slice(0,half)}));
    fs.writeFileSync(process.argv[3],JSON.stringify({vas:d.vas.slice(half)}));
  ' "$1" "$2" "$3"
}

CRASHED=()

walk() {
  local F=$1
  local N=$(node -e 'console.log(JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).vas.length)' "$F")
  if [ "$N" -le 1 ]; then
    local V=$(node -e 'console.log(JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).vas[0]||"?")' "$F")
    if ! survives "$F"; then
      CRASHED+=("$V"); echo "  CAGRILDI: $V"
    else
      echo "  HIC CAGRILMADI: $V"
    fi
    return
  fi
  local L="/tmp/opencode/bisL_$$.json" R="/tmp/opencode/bisR_$$.json"
  split "$F" "$L" "$R"
  local LSV=$(node -e 'console.log(JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).vas.join(","))' "$L")
  local RSV=$(node -e 'console.log(JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).vas.join(","))' "$R")
  echo "  [$N] sol=$LSV | sag=$RSV"
  if survives "$L"; then
    echo "  [$N] sol yarida cagrilan YOK -> sag yarida ara"
    walk "$R"
  else
    echo "  [$N] sol yarida en az biri CAGRILDI -> sol yarida ara"
    walk "$L"
  fi
  rm -f "$L" "$R"
}

echo "=== UD2 IKILI ARAMA: $SRC ==="
printf '{"vas":[]}\n' > /tmp/opencode/bis_empty.json
if survives /tmp/opencode/bis_empty.json; then
  echo "  (on-testi: bos grup yasadi -> tespit guvenilir)"
else
  echo "  !!! ON-TESTI BASARISIZ: bos grup coktu -> tespit guvenilmez, duruluyor"
  exit 1
fi
walk "$SRC"
echo
echo "=== SONUC ==="
if [ ${#CRASHED[@]} -eq 0 ]; then
  echo "  CAGRILAN YOK (hepsi erisilemez)"
else
  echo "  CAGRILANLAR:"
  for v in "${CRASHED[@]}"; do echo "    $v"; done
fi
