const fs = require('fs');
const BT = String.fromCharCode(96);
const p = '/home/void0x14/Documents/Void0x14OS/🏰 300-Projects/void0x14-chrome/README.md';
let s = fs.readFileSync(p, 'utf8');

const add = [
'11. **Regresyon flakesi ve çözümü**: testler 9222 portunu paylaşıyor. Önceki Chrome\'in',
'    süreçleri ölse bile **orphan** zygote/GPU çocukları yaşamaya devam edip portu',
'    tutuyordu -> yeni Chrome CDP açamıyordu (' + BT + '/json/version' + BT + ' boş, 14 sn sonra browser ölü).',
'    Çözüm: ' + BT + 'run_regression.sh' + BT + ' artık (a) komut satırından da orphan avlıyor,',
'    (b) 9222\'yi tutan PID\'i raporluyor, (c) her bölümün kendi zaman aşımı var (sonsuza kadar asılı kalamaz),',
'    (d) ' + BT + 'analysis/stability_test.sh' + BT + ' ile 3x açılış/kararlılık ölçümü yapılabiliyor.',
'',
].join('\n');
if (!s.includes('11. **Regresyon flakesi')) {
  s = s.replace('\n## Ölçülen güvenlik yolları', add + '\n## Ölçülen güvenlik yolları');
}
fs.writeFileSync(p, s);
console.log('vault notu guncellendi');
