#!/bin/bash
# Hızlı yama döngüsü: aday patch -> merge -> testbuild -> HTTP->HTTPS ölçümü.
# Kullanım: bash analysis/try_patch.sh <patches.json>
set -u
ROOT=/home/void0x14/voidchrome
JSON=${1:?patches.json ver}

node "$ROOT/analysis/merge.js" 2>&1 | grep -E "TOPLAM|CAKISMA|Değişen|--version" | sed 's/^/  /'
cp "$ROOT/voidchrome" "$ROOT/testbuild/chrome" && chmod 755 "$ROOT/testbuild/chrome"
echo
timeout 200 node "$ROOT/analysis/http_upgrade_probe.js" 2>&1 | tail -8
