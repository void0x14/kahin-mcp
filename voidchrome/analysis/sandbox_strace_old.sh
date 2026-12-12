#!/bin/bash
set -u
ROOT=/home/void0x14/voidchrome

# YAMALI CHROME kendi X ekraninda (:99) calisir -> kullanicinin masaustune dokunmaz
# (guvenlik/sandbox testleri de ayni ekrani kullanir)
export VC_DISPLAY=":99"
bash "$(dirname "$0")/xvfb_up.sh" 2>/dev/null || true
export DISPLAY=":99"
T=/tmp/opencode/stz
kill_voidchrome() {
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    exe=$(readlink /proc/$p/exe 2>/dev/null)
    case "$exe" in */voidchrome/*) kill -9 "$p" 2>/dev/null;; esac
  done
}
kill_voidchrome; sleep 2
rm -rf "$T"; mkdir -p "$T/.config"
export HOME="$T"
cd "$ROOT/testbuild"
strace -f -e trace=prctl,unshare,clone,clone3,setuid,setgid,setresuid,setresgid,seccomp \
  -o /tmp/opencode/zygote.strace \
  ./chrome --user-data-dir="$T/ud" --no-first-run > /tmp/opencode/stz.log 2>&1 &
SPID=$!
sleep 14
kill -9 $SPID 2>/dev/null
kill_voidchrome
