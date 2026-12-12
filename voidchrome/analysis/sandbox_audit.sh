#!/bin/bash
# YAMALI Chrome'da kalan sandbox izlerini denetle.
# Ölçülen: seccomp filtresi, NoNewPrivs, namespace izolasyonu, sandbox helper,
#         renderer/zygote zinciri, setuid durumu.
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
T=/tmp/opencode/sbaudit
LOG=/tmp/opencode/sbaudit.log

kill_voidchrome() {
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink /proc/$p/exe 2>/dev/null)
    case "$exe" in
      */voidchrome/*) kill -9 "$p" 2>/dev/null;;
    esac
  done
}
kill_voidchrome; sleep 2

# YENI yamalı binary'yi testbuild'e al (eski kalmasin!)
cp "$ROOT/voidchrome" "$ROOT/testbuild/chrome" || { echo "cp basarisiz"; exit 1; }
chmod 755 "$ROOT/testbuild/chrome"
echo "testbuild/chrome <- voidchrome (guncel)"

rm -rf "$T"; mkdir -p "$T/.config"
export HOME="$T"
cd "$ROOT/testbuild"
./chrome --user-data-dir="$T/ud" --no-first-run > "$LOG" 2>&1 &
sleep 13

SHELL_USER=$(readlink /proc/self/ns/user)
SHELL_PID=$(readlink /proc/self/ns/pid)
SHELL_MNT=$(readlink /proc/self/ns/mnt)
SHELL_NET=$(readlink /proc/self/ns/net)
echo "=== REFERANS (kabuk) ==="
echo "  ns/user : $SHELL_USER"
echo "  ns/pid  : $SHELL_PID"
echo "  ns/mnt  : $SHELL_MNT"
echo "  ns/net  : $SHELL_NET"
echo
echo "=== HER CHILD SUREC: sandbox izleri ==="
printf "%-8s %-26s %-22s %-6s %-5s %-8s %s\n" PID TYPE ns/user Seccomp NoNewPrivs CapEff SANDBOX
for p in $(ls /proc | grep -E '^[0-9]+$'); do
  exe=$(readlink /proc/$p/exe 2>/dev/null)
  case "$exe" in */voidchrome/*) ;; *) continue;; esac
  args=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)
  type=$(echo "$args" | grep -o -- '--type=[a-z-]*' | head -1 | cut -d= -f2)
  [ -z "$type" ] && type=browser
  nsu=$(readlink /proc/$p/ns/user 2>/dev/null)
  sec=$(grep -m1 '^Seccomp:' /proc/$p/status 2>/dev/null | awk '{print $2}')
  nnp=$(grep -m1 '^NoNewPrivs:' /proc/$p/status 2>/dev/null | awk '{print $2}')
  cap=$(grep -m1 '^CapEff:' /proc/$p/status 2>/dev/null | awk '{print $2}')
  sb="YOK"
  echo "$args" | grep -q -- '--no-sandbox' && sb="bayrak"
  printf "%-8s %-26s %-22s %-6s %-5s %-8s %s\n" "$p" "$type" "$nsu" "${sec:-?}" "${nnp:-?}" "${cap:-?}" "$sb"
done
echo
echo "=== chrome-sandbox YARDIMCISI cagrildi mi? (helper exec) ==="
found=0
for p in $(ls /proc | grep -E '^[0-9]+$'); do
  exe=$(readlink /proc/$p/exe 2>/dev/null)
  case "$exe" in *chrome-sandbox*) echo "  PID $p -> $exe"; found=1;; esac
done
[ $found -eq 0 ] && echo "  hicbir surec chrome-sandbox OLABILECEGI bicildi ✓"
echo
echo "=== zygote / renderer zinciri (kumanda satirinda --no-sandbox var mi?) ==="
ps -eo pid,args | grep -F "testbuild/chrome" | grep -v grep | head -3
ps -eo pid,args | grep -F "$T/ud" | grep -v grep | awk '{print $1}' | while read p; do
  a=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)
  t=$(echo "$a" | grep -o -- '--type=[a-z-]*' | head -1)
  ns=$(echo "$a" | grep -c -- '--no-sandbox')
  echo "  pid=$p $t  --no-sandbox sayisi=$ns"
done
kill_voidchrome
