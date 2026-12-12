#!/bin/bash
# SANDBOX SYSCALL KANITI: yamalı binary'de sandbox syscall'leri sayılır.
# Beklenen: NO_NEW_PRIVS / seccomp / setuid / unshare / CLONE_NEWUSER / pivot_root = 0
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
T=/tmp/opencode/stz3
TRACE=/tmp/opencode/sandbox_trace.log

kill_voidchrome() {
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink "/proc/$p/exe" 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
}
kill_voidchrome; sleep 2
rm -rf "$T"; mkdir -p "$T/.config"
export HOME="$T"
cd "$ROOT/testbuild"
strace -f -e trace=prctl,unshare,clone,clone3,setuid,setgid,setresuid,setresgid,seccomp,pivot_root,capget,capset,chroot,fchdir \
  -o "$TRACE" \
  ./chrome --user-data-dir="$T/ud" --no-first-run > /tmp/opencode/stz3.log 2>&1 &
SPID=$!
sleep 13
echo "--- CDP kontrolu (kanal acik mi?) ---"
curl -s -m 5 "http://127.0.0.1:9222/json/version" | head -c 90 || echo "CDP YOK!"
echo
kill -9 $SPID 2>/dev/null
kill_voidchrome
echo
echo "=== SANDBOX SYSCALL SAYACI (hepsi 0 olmali) ==="
for pat in "NO_NEW_PRIVS" "seccomp(" "setuid(" "setgid(" "setresuid(" "setresgid(" "unshare(" "CLONE_NEWUSER" "pivot_root"; do
  n=$(grep -c -- "$pat" "$TRACE" 2>/dev/null | head -1); n=${n:-0}
  printf "  %-16s %s\n" "$pat" "$n"
done
echo
echo "=== prctl turleri ==="
grep -oE "prctl\(PR_[A-Z_]+" "$TRACE" 2>/dev/null | sort -u
