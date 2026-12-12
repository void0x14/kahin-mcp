const fs=require('fs');
const p='/home/void0x14/Documents/Void0x14OS/🔮 850-Companion/Last-Session.md';
let s=fs.readFileSync(p,'utf8');
const add = [
"- Sandbox **fiziksel** olarak da temizlendi: kopya agacindaki `chrome-sandbox` (SUID yardimci, 15 KB) silindi; Chrome yine sorunsuz aciliyor (regresyon 17/17).",
"- Sertifika interstitiali kaldirildi (`net::CertVerifyProc::Verify` = VA 0x67c17b0; donus degeri 0x67c2084 adresinde yukleniyor). Self-signed HTTPS artik \"LOCAL_OK\" yukluyor, \"Privacy error\" yok.",
"- Olcum: Safe Browsing engel YAPMIYOR (9 sn bekleme, gercek sayfa aciliyor), zorunlu HTTPS yukseltme YOK. Tehlikeli indirme korumasi olculemedi (indirme sayfada degil).",
"- Tuzak: yeni patch yazmadan once ayni offseti baska patch dosyasinda aramak gerek — merge \"idempotent\" sayip sessizce gecmis (sandbox4 duplicate idi, 30 patch dedi ama byte sayisi degismedi).",
"",
].join('\n');
const marker='## Previous Sessions';
s=s.replace(marker, add+marker);
fs.writeFileSync(p,s);
console.log('Last-Session.md guncellendi');
