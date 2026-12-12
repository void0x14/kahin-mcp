#!/bin/bash
# TUM REGRESYON: yamalı binary uzerinde tum kanit zinciri.
# Not: her bolumun kendi zaman asimi var; hicbir bolum butun kaci sureyi kilitleyemez.
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME her zaman kendi X ekraninda (:99) calisir -> kullanicinin
# masaustunde pencere acilmaz. Alt betikler de ayni ekrani kullanir.
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"

KAHIN=/home/void0x14/Belgeler/mcp-projelerim/cdp-kahin-mcp
PASS=0; FAIL=0
ok(){ echo "  [GECTI] $1"; PASS=$((PASS+1)); }
no(){ echo "  [KALDI] $1"; FAIL=$((FAIL+1)); }

# voidchrome kopyasindan gelen TUM surecler (ana binary /opt/google/chrome DEGIL)
kill_voidchrome() {
  # 1) exe yolu (symlink cozumlenmis)
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
  # 2) /proc/exe okunamayan (silinmis inode) ya da baska yoldan baslatilan
  #    ornekler: komut satiri ile yakala
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    args=$(tr "\0" " " 2>/dev/null < "/proc/$p/cmdline")
    case "$args" in
      *"/voidchrome/testbuild/chrome"*|*"/voidchrome/voidchrome"*|*"/voidchrome/testud2/chrome"*)
        kill -9 "$p" 2>/dev/null;;
    esac
  done
  # 3) CDP portunu (9222) tutan herhangi bir surec -> testler birbirine girer
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    args=$(tr "\0" " " 2>/dev/null < "/proc/$p/cmdline")
    case "$args" in # SADECE bu projenin test Chrome'u (asla /opt/google/chrome)
      *"/voidchrome/"*"--user-data-dir=/tmp/opencod[e]*|*"/voidchrome/"*"--type=*)
      kill -9 "$p" 2>/dev/null;;
    esac
  done
}

# Testler arasi 9222 portu paylasilir. Onceki Chrome'in TAMAMEN olmesi sart:
# yalnizca portun bosalmasi yetmez, zygote/GPU cocuklari yasamaya devam edip
# yeni Chrome'a yer kapatiyordu (testler birbirine girdi).
cleanup() {
  local round alive q exe portpid
  for round in $(seq 1 40); do
    kill_voidchrome
    alive=0
    for q in $(ls /proc | grep -E '^[0-9]+$'); do
      exe=$(readlink "/proc/$q/exe" 2>/dev/null)
      case "$exe" in */voidchrome/*) alive=1;; esac
    done
    portpid=$(ss -ltnp 2>/dev/null | grep ":9222" | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2)
    if [ "$alive" = "0" ] && [ -z "$portpid" ]; then
      return 0
    fi
    sleep 0.5
  done
  echo "  UYARI: onceki Chrome surumleri temizlenemedi (9222 sahibi: ${portpid:-bilinmiyor})"
}

# CDP ucu hazir mi? (browser'in acilması 1-2 sn gecikmeli olabilir)
wait_cdp() {
  local i code
  for i in $(seq 1 20); do
    code=$(curl -s -m 3 -o /dev/null -w "%{http_code}" "http://127.0.0.1:9222/json/version" 2>/dev/null)
    [ "$code" = "200" ] && return 0
    sleep 1
  done
  return 1
}

echo "=== 0) YENI yamalı binary testbuild'e ==="
cleanup
kill_voidchrome; sleep 2
cp "$ROOT/voidchrome" "$ROOT/testbuild/chrome" && chmod 755 "$ROOT/testbuild/chrome" && ok "voidchrome -> testbuild"

echo
echo "=== 1) Kontrol kanali: bayraksiz CDP ==="
cleanup
timeout 240 bash "$ROOT/analysis/test_channel.sh" > /tmp/opencode/reg_chan.txt 2>&1
grep -E "SANDBOX|izole olan|DevToolsActivePort|bayrak" /tmp/opencode/reg_chan.txt | head -6 | sed 's/^/  /'
grep -q '"Browser"' /tmp/opencode/reg_chan.txt && ok "/json/version JSON dondu" || no "/json/version"
grep -q 'bayrak YOK' /tmp/opencode/reg_chan.txt && ok "komut satirinda bayrak YOK" || no "bayrak var"
grep -q 'izole olan: 0' /tmp/opencode/reg_chan.txt && ok "hicbir surec izole degil" || no "izole surec var"

echo
echo "=== 2) Varsayilan profil (kullanici profili) ile kontrol kanali ==="
cleanup
timeout 240 bash "$ROOT/analysis/test_default_profile.sh" > /tmp/opencode/reg_def.txt 2>&1
grep -E "DevToolsActivePort|Browser" /tmp/opencode/reg_def.txt | head -4 | sed 's/^/  /'
grep -q '"Browser"' /tmp/opencode/reg_def.txt && ok "varsayilan profilde CDP acik" || no "varsayilan profilde CDP yok"

echo
echo "=== 3) WebSocket uctan uca CDP ==="
cleanup
timeout 240 bash "$ROOT/analysis/run_ws_test.sh" > /tmp/opencode/reg_ws.txt 2>&1
grep -E "getTargets|evaluate|navigate|closeTarget|BASARILI" /tmp/opencode/reg_ws.txt | head -8 | sed 's/^/  /'
grep -q "BASARILI" /tmp/opencode/reg_ws.txt && ok "WS uctan uca testi gecti" || no "WS testi kaldi"

echo
echo "=== 4) Kahin external motoru (MCP yuzeyi) ==="
cleanup
timeout 300 bash "$ROOT/analysis/run_mcp_test.sh" > /tmp/opencode/reg_mcp.txt 2>&1
grep -E "engine :|status|65536|external|h.l. ayakta" /tmp/opencode/reg_mcp.txt | head -8 | sed 's/^/  /'
grep -q "65536" /tmp/opencode/reg_mcp.txt && ok "kahin external motoru calisiyor" || no "kahin external motoru calismadi"
grep -q "tarayici h.l. ayakta" /tmp/opencode/reg_mcp.txt && ok "browser_stop tarayiciyi kapatmadi" || no "tarayici kapandi"

echo
echo "=== 5) Kahin MCP stdio uctan uca ==="
cleanup
timeout 300 bash "$ROOT/analysis/run_stdio_test.sh" > /tmp/opencode/reg_stdio.txt 2>&1
grep -E "engine:|mcp-ok|external|ayakta" /tmp/opencode/reg_stdio.txt | head -8 | sed 's/^/  /'
grep -q "MCP STDIO UCTAN UCA TESTI: BASARILI" /tmp/opencode/reg_stdio.txt && ok "MCP stdio testi gecti" || no "MCP stdio testi kaldi"

echo
echo "=== 6) Antidetect kapali (fingerprint env sizmiyor) ==="
cleanup
( cd "$KAHIN" && timeout 300 .venv/bin/python "$ROOT/analysis/test_mirage_no_antidetect.py" ) > /tmp/opencode/reg_anti.txt 2>&1
grep -E "CAMOU_CONFIG|userAgent|dogrulandi" /tmp/opencode/reg_anti.txt | head -5 | sed 's/^/  /'
grep -q "CAMOU_CONFIG_\* sayisi: 0" /tmp/opencode/reg_anti.txt && ok "cocuk surece fingerprint sizmadi" || no "fingerprint sizdi"

echo
echo "=== 7) Sandbox denetimi (18+ surec) ==="
cleanup
timeout 240 bash "$ROOT/analysis/sandbox_audit.sh" > /tmp/opencode/reg_sb.txt 2>&1
grep -E "Seccomp|izole|chrome-sandbox" /tmp/opencode/reg_sb.txt | head -3 | sed 's/^/  /'
if grep -qE "Seccomp: [1-9]|NoNewPrivs: 1|CapEff: 0{15}[1-9a-f]" /tmp/opencode/reg_sb.txt; then no "sandbox izi kaldi"; else ok "seccomp/NNP/capef yok"; fi
grep -q "hicbir surec chrome-sandbox OLABILECEGI bicildi" /tmp/opencode/reg_sb.txt && ok "chrome-sandbox helper hic exec edilmedi" || no "chrome-sandbox exec edildi"

echo
echo "=== 8) Minimal C ajan (vc) ==="
cleanup
timeout 240 bash "$ROOT/analysis/test_vc_agent.sh" > /tmp/opencode/reg_vc.txt 2>&1
grep -E 'value.:6|agent-ok|value.:42' /tmp/opencode/reg_vc.txt | head -4 | sed 's/^/  /'
grep -q '"value":6' /tmp/opencode/reg_vc.txt && ok "vc: Runtime.evaluate 1+2+3=6" || no "vc evaluate"
grep -q 'agent-ok' /tmp/opencode/reg_vc.txt && ok "vc: Page.navigate + evaluate sonucu" || no "vc navigate"
grep -q '"value":42' /tmp/opencode/reg_vc.txt && ok "vc: stdio modu cift yonlu" || no "vc stdio"

echo
echo "=== 9) Guvenlik engeli probu (sertifika interstitial) ==="
cleanup
timeout 300 node "$ROOT/analysis/interstitial_probe.js" > /tmp/opencode/reg_cert.txt 2>&1
grep -E "YEREL|Privacy|LOCAL_OK|ENGEL" /tmp/opencode/reg_cert.txt | head -8 | sed 's/^/  /'
grep -q "LOCAL_OK" /tmp/opencode/reg_cert.txt && ok "self-signed HTTPS engel YOK (Privacy error kaldirildi)" || no "sertifika engeli var"
grep -q "Privacy error" /tmp/opencode/reg_cert.txt && no "hala Privacy error" || ok "Privacy error gorunmuyor"

echo
echo "=== 10) Otomatik guncelleme yok (netlog kaniti) ==="
cleanup
timeout 400 node "$ROOT/analysis/update_probe.js" > /tmp/opencode/reg_upd.txt 2>&1
UPD=$(grep -c 'service/update2/' /tmp/opencode/updprobe/netlog.json 2>/dev/null | head -1)
BLOB=$(grep -c 'crx/blobs' /tmp/opencode/updprobe/netlog.json 2>/dev/null | head -1)
UPD=${UPD:-0}; BLOB=${BLOB:-0}
echo "  service/update2 istegi: $UPD | crx blob indirmesi: $BLOB"
[ "$UPD" = "0" ] && ok "hicbir Omaha guncelleme istegi gonderilmedi" || no "Omaha guncelleme istegi var ($UPD)"
[ "$BLOB" = "0" ] && ok "hicbir CRX guncelleme indirmesi yapilmadi" || no "CRX indirmesi var ($BLOB)"

echo
echo "=== 11) Zorunlu http->https yonelendirmesi yok ==="
cleanup
timeout 300 node "$ROOT/analysis/http_upgrade_probe.js" > /tmp/opencode/reg_http.txt 2>&1
grep -E "example|127.0.0.1" /tmp/opencode/reg_http.txt | sed 's/^/  /'
if grep -q "example.com .*ZORLANDI" /tmp/opencode/reg_http.txt; then no "http:// hala https'e zorlaniyor"; else ok "http:// adresler zorlanmiyor"; fi
grep -q "example.com .*degismedi" /tmp/opencode/reg_http.txt && ok "example.com http:// olarak kaldi" || no "example.com yine zorlandi"

cleanup
echo
echo "==========================================="
echo "  GECTI: $PASS   KALDI: $FAIL"
echo "==========================================="
[ "$FAIL" -eq 0 ]
