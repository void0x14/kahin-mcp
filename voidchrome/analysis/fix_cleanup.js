const fs=require('fs');
const p='/home/void0x14/voidchrome/analysis/run_regression.sh';
let s=fs.readFileSync(p,'utf8');
const old = `cleanup() {
  kill_voidchrome
  for i in 1 2 3 4 5 6 7 8 9 10; do
    ss -ltn 2>/dev/null | grep -q ":9222" || return 0
    sleep 0.5
  done
}`;
const neu = `cleanup() {
  # 9222 portu testler arasi paylasiliyor; onceki Chrome'in TAMAMEN
  # olmesi sart (yalnizca portun bosalmasi yetmez: zygote/GPU cocuklari
  # yasamaya devam ediyor ve yeni Chrome'a yer kapiliyordu).
  for round in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    kill_voidchrome
    alive=0
    for q in $(ls /proc | grep -E '^[0-9]+$'); do
      exe=$(readlink /proc/$q/exe 2>/dev/null)
      case "$exe" in */voidchrome/*) alive=1;; esac
    done
    if [ "$alive" = "0" ] && ! ss -ltn 2>/dev/null | grep -q ":9222"; then
      return 0
    fi
    sleep 0.5
  done
  echo "  UYARI: onceki Chrome surumleri temizlenemedi (9222 dolu kalabilir)"
}`;
if(!s.includes(old)) { console.error('cleanup blogu bulunamadi'); process.exit(1); }
s=s.replace(old,neu);
fs.writeFileSync(p,s);
console.log('cleanup() guclendirildi');
