#!/bin/bash
# VOID0X14 CHROME — TEK KOMUTLU TAM DOGRULAMA
# Hedefin her maddesini olcerek raporlar. Hiçbir sey değiştirmez (salt-okunur).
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
hr(){ echo; echo "------------------------------------------------------------"; }

kill_voidchrome() {
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
    args=$(tr "\0" " " 2>/dev/null < "/proc/$p/cmdline")
    case "$args" in
      *"/voidchrome/testbuild/chrome"*|*"/voidchrome/voidchrome"*|*"/voidchrome/testud2/chrome"*)
        kill -9 "$p" 2>/dev/null;;
      # SADECE bu projenin test Chrome'u (asla /opt/google/chrome)
      *"/voidchrome/"*"--user-data-dir=/tmp/opencod[e]*|*"/voidchrome/"*"--type=*)
        kill -9 "$p" 2>/dev/null;;
    esac
  done
}

echo "============================================================"
echo " VOID0X14 CHROME — YAMALI KOPYA TAM DOGRULAMA"
echo " $(date '+%Y-%m-%d %H:%M:%S')"
echo "============================================================"

# Onceki kosudan kalan Chrome sureclerini temizle (9222 yarisini onle)
kill_voidchrome
for i in $(seq 1 20); do
  ss -ltn 2>/dev/null | grep -q ":9222" || break
  sleep 0.5
done

hr; echo "[1] ANA BINARY KORUMASI"
BASE=$(cut -d' ' -f1 "$ROOT/analysis/MAIN_BINARY_BASELINE.sha256")
CUR=$(sha256sum /opt/google/chrome/chrome | cut -d' ' -f1)
echo "  baseline : $BASE"
echo "  mevcut   : $CUR"
[ "$BASE" = "$CUR" ] && ok "ana binary degistirilmedi" || no "ANA BINARY DEGISTIRILMIS!"

hr; echo "[2] YAMALI KOPYA"
kill_voidchrome; sleep 2
cd "$ROOT" && node analysis/merge.js > /tmp/opencode/va_merge.log 2>&1
grep -E "TOPLAM|CAKISMA|Değişen" /tmp/opencode/va_merge.log | sed 's/^/  /'
grep -q "CAKISMA: 0" /tmp/opencode/va_merge.log && ok "patch cakismasi yok" || no "patch cakismasi var"
"$ROOT/voidchrome" --version | sed 's/^/  /'
cp "$ROOT/voidchrome" "$ROOT/testbuild/chrome" && chmod 755 "$ROOT/testbuild/chrome"

hr; echo "[3] BAYRAKSIZ KONTROL KANALI"
bash "$ROOT/analysis/test_channel.sh" > /tmp/opencode/va_chan.log 2>&1
grep -E "DevTools listening|bayrak YOK|izole olan" /tmp/opencode/va_chan.log | head -4 | sed 's/^/  /'
grep -q '"Browser"' /tmp/opencode/va_chan.log && ok "CDP /json/version yanit veriyor" || no "CDP kapali"
grep -q 'bayrak YOK' /tmp/opencode/va_chan.log && ok "komut satirinda --remote-debugging yok" || no "bayrak var"
grep -q 'izole olan: 0' /tmp/opencode/va_chan.log && ok "hicbir surec izole degil" || no "izole surec var"

hr; echo "[4] SANDBOX DENETIMI (surec bazli)"
bash "$ROOT/analysis/sandbox_audit.sh" > /tmp/opencode/va_sb.log 2>&1
NS=$(grep -c "user:\[4026531837\]" /tmp/opencode/va_sb.log)
echo "  kabukla ayni ns/user olan surec: $NS"
grep -qE "Seccomp: [1-9]|NoNewPrivs: 1|CapEff: 0{15}[1-9a-f]" /tmp/opencode/va_sb.log && no "sandbox izi var" || ok "Seccomp/NoNewPrivs/CapEff = 0"
grep -q "hicbir surec chrome-sandbox OLABILECEGI bicildi" /tmp/opencode/va_sb.log && ok "chrome-sandbox yardimcisi exec edilmedi" || no "chrome-sandbox exec edildi"
test -e "$ROOT/chrome-tree/chrome-sandbox" && no "chrome-sandbox dosyasi kopyada duruyor" || ok "chrome-sandbox dosyasi kopyadan silinmis"

hr; echo "[5] SANDBOX SYSCALL IZI"
bash "$ROOT/analysis/sandbox_strace.sh" > /tmp/opencode/va_trace.log 2>&1
sed -n '/SANDBOX SYSCALL SAYACI/,/^$/p' /tmp/opencode/va_trace.log | sed 's/^/  /'
BAD=$(grep -E "^  (NO_NEW_PRIVS|seccomp\(|setuid\(|setgid\(|setresuid\(|setresgid\(|unshare\(|CLONE_NEWUSER|pivot_root) +[1-9]" /tmp/opencode/va_trace.log | wc -l)
[ "$BAD" = "0" ] && ok "tum sandbox syscall sayaclari 0" || no "$BAD sayac sifir degil"

hr; echo "[6] OTOMATIK GUNCELLEME + SAFE BROWSING AG TRAFIGI (netlog)"
node "$ROOT/analysis/update_probe.js" > /tmp/opencode/va_net.log 2>&1
N=/tmp/opencode/updprobe/netlog.json
for pat in "service/update2/" "crx/blobs" "safebrowsing" "sb-ssl"; do
  c=$(grep -c -- "$pat" "$N" 2>/dev/null | head -1); c=${c:-0}
  printf "  %-18s %s\n" "$pat" "$c"
done
U=$(grep -c "service/update2/" "$N" 2>/dev/null | head -1); U=${U:-0}
B=$(grep -c "crx/blobs" "$N" 2>/dev/null | head -1); B=${B:-0}
S=$(grep -c "safebrowsing" "$N" 2>/dev/null | head -1); S=${S:-0}
[ "$U" = "0" ] && ok "hicbir Omaha guncelleme istegi yok" || no "Omaha istegi var ($U)"
[ "$B" = "0" ] && ok "hicbir CRX guncelleme indirmesi yok" || no "CRX indirmesi var ($B)"
[ "$S" = "0" ] && ok "Safe Browsing hicbir ag istegi yapmiyor" || no "SB ag istegi var ($S)"

hr; echo "[7] GUVENLIK ENGELLERI"
node "$ROOT/analysis/interstitial_probe.js" > /tmp/opencode/va_cert.log 2>&1
grep -E "YEREL|Privacy|LOCAL_OK|ENGEL" /tmp/opencode/va_cert.log | head -6 | sed 's/^/  /'
grep -q "LOCAL_OK" /tmp/opencode/va_cert.log && ok "self-signed HTTPS engeli yok (Privacy error kaldirildi)" || no "sertifika engeli var"
node "$ROOT/analysis/http_upgrade_probe.js" > /tmp/opencode/va_http.log 2>&1
grep -E "example|127.0.0.1" /tmp/opencode/va_http.log | sed 's/^/  /'
grep -q "example.com .*degismedi" /tmp/opencode/va_http.log && ok "http:// zorlanmiyor" || no "http:// hala https'e zorlaniyor"

hr; echo "[8] KAHIN (agnostic motor + antidetect kapali)"
bash "$ROOT/analysis/run_mcp_test.sh" > /tmp/opencode/va_mcp.log 2>&1
grep -q "65536" /tmp/opencode/va_mcp.log && ok "kahin external motoru calisiyor" || no "kahin external motoru calismadi"
grep -q "tarayici h.l. ayakta" /tmp/opencode/va_mcp.log && ok "browser_stop tarayiciyi kapatmadi" || no "browser_stop tarayiciyi kapatti"
bash "$ROOT/analysis/run_stdio_test.sh" > /tmp/opencode/va_stdio.log 2>&1
grep -q "MCP STDIO UCTAN UCA TESTI: BASARILI" /tmp/opencode/va_stdio.log && ok "MCP stdio uctan uca gecti" || no "MCP stdio testi kaldi"
( cd "$KAHIN" && timeout 300 .venv/bin/python "$ROOT/analysis/test_mirage_no_antidetect.py" ) > /tmp/opencode/va_anti.log 2>&1
grep -q "CAMOU_CONFIG_\* sayisi: 0" /tmp/opencode/va_anti.log && ok "cocuk surece fingerprint sizmadi (antidetect kapali)" || no "antidetect siziyor"

hr; echo "[9] MINIMAL C AJANI"
bash "$ROOT/analysis/test_vc_agent.sh" > /tmp/opencode/va_vc.log 2>&1
grep -q '"value":6' /tmp/opencode/va_vc.log && ok "vc: Runtime.evaluate 1+2+3=6" || no "vc evaluate"
grep -q "agent-ok" /tmp/opencode/va_vc.log && ok "vc: Page.navigate + evaluate" || no "vc navigate"
grep -q '"value":42' /tmp/opencode/va_vc.log && ok "vc: stdio modu cift yonlu" || no "vc stdio"

hr; echo "[10] KALAN LINKLI KOD RAPORU (durum, olcum degil)"
node "$ROOT/analysis/remnant_scan.js" | sed 's/^/  /'

hr
echo "============================================================"
echo "  GECTI: $PASS   KALDI: $FAIL"
echo "============================================================"
[ "$FAIL" -eq 0 ]
