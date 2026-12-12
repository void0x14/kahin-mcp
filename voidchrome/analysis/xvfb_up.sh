#!/bin/bash
# Xvfb :99 kalici olarak ayakta tutar (kullanicinin :0 masaustune dokunmaz)
if DISPLAY=:99 xdpyinfo >/dev/null 2>&1; then exit 0; fi
setsid --fork Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp > /tmp/opencode/xvfb99.log 2>&1 < /dev/null
for i in $(seq 1 20); do
  sleep 1
  DISPLAY=:99 xdpyinfo >/dev/null 2>&1 && exit 0
done
exit 1
