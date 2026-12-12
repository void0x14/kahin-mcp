#!/bin/bash
# Yamalı Chrome'u başlat + external motor testi.
# Temizlik: exe-link ile SADECE voidchrome ağacındaki süreçleri öldürür
# (kullanıcının /opt/google/chrome/chrome sürecine asla dokunmaz).
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
T=/tmp/opencode/cdptest
LOG=/tmp/opencode/cdptest.log

kill_voidchrome() {
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink /proc/$p/exe 2>/dev/null)
    case "$exe" in
      */voidchrome/testbuild/chrome|*/voidchrome/voidchrome|*/voidchrome/bin/chrome)
        kill -9 "$p" 2>/dev/null;;
    esac
  done
}

kill_voidchrome
sleep 3
if ss -ltn 2>/dev/null | grep -q ":9222"; then
  echo "UYARI: 9222 baska bir surec tarafından tutuluyor (asagida kontrol edilmedi)"
fi

rm -rf "$T"; mkdir -p "$T/.config"
export HOME="$T"
cd "$ROOT/testbuild"
./chrome --user-data-dir="$T/ud" --no-first-run > "$LOG" 2>&1 &
sleep 13

if [ ! -f "$T/ud/DevToolsActivePort" ]; then
  echo "Chrome CDP acilmadi:"; grep -i devtools "$LOG" | head -3; exit 1
fi
echo "Chrome hazir. DevToolsActivePort:"
cat "$T/ud/DevToolsActivePort"; echo
echo

cd /home/void0x14/Belgeler/mcp-projelerim/cdp-kahin-mcp
.venv/bin/python "$ROOT/analysis/test_external_engine.py"
RC=$?

kill_voidchrome
exit $RC
