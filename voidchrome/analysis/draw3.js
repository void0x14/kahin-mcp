const fs=require('fs');
const OUT="/home/void0x14/Masaüstü/Chrome-Binary-Patch.excalidraw";
const NOW=Date.now();
let seed=20260126;
const rnd=()=>{seed=(seed*1103515245+12345)&0x7fffffff;return seed/0x7fffffff;};

const els=[];
function base(o){
  return Object.assign({
    angle:0, strokeStyle:"solid", roughness:0, opacity:100, groupIds:[], frameId:null,
    boundElements:null, updated:NOW, created:NOW, link:null, locked:false, fillStyle:"solid",
    strokeWidth:2, backgroundColor:"transparent", seed:Math.floor(rnd()*1e9), version:2,
    versionNonce:Math.floor(rnd()*2**31), isDeleted:false, roundness:null,
    labelPosition:null, baseFontSize:null
  },o);
}
function rect(x,y,w,h,sc,bg){
  els.push(base({type:"rectangle",x,y,width:w,height:h,strokeColor:sc,backgroundColor:bg,
    strokeWidth:3,roundness:{type:3},boundElements:[]}));
}
function text(x,y,t,fs_,fc="#1b1b1f",align="left"){
  const lines=t.split("\n");
  const maxLen=Math.max(...lines.map(l=>l.length));
  els.push(base({type:"text",x,y,
    width:Math.max(20,maxLen*fs_*0.52), height:fs_*1.25*lines.length,
    text:t,fontSize:fs_,fontFamily:5,textAlign:align,verticalAlign:"top",
    containerId:null,originalText:t,autoResize:true,lineHeight:1.25,
    strokeColor:fc,strokeWidth:1}));
}
const RED="#e03131",GRN="#2f9e44",YEL="#f08c00",BLU="#1971c2",GRY="#868e96",PUR="#9c36b5",DK="#212529";

// ══ 1) BAŞLIK ══
rect(40,20,1560,72,BLU,"#e7f5ff");
text(60,36,"CHROME BINARY PATCH — SANDBOX + REBRAND + KONTROL KANALI",26,BLU);
text(60,68,"Ölçülmüş veriler · build yok · binary patch · kanıtlar aşağıda",15,"#495057");

// ══ 2) RESMÎ KOMUT ══
rect(40,120,740,250,GRN,"#ebfbee");
text(60,136,"1) RESMÎ BAŞLATMA KOMUTU — HİÇBİR ÖZEL FLAG",19,GRN);
text(60,174,"SuperMenu tık → Exec=/usr/bin/google-chrome-stable",14);
text(60,200,"→ /opt/google/chrome/google-chrome (bash wrapper)",14);
text(60,226,"→ exec -a \"$0\" /opt/google/chrome/chrome",14);
text(60,258,"chrome-flags.conf = --password-store=basic (kurulumun kendi dosyası)",13,"#495057");
text(60,288,"SONUÇ: 1 komut · 0 custom flag · 0 remote-debugging",15,GRN);
text(60,322,"Wrapper SADECE flag okur, chrome'u exec eder. Değişen tek şey yok.",13,"#495057");

// ══ 3) UZAK DEBUGGING YOK ══
rect(820,120,780,250,YEL,"#fff4e6");
text(840,136,"2) UZAK DEBUGGING ZATEN YOK — ÖLÇÜLDÜ",19,YEL);
text(840,174,"$ /usr/bin/google-chrome-stable      (flag verilmeden)",13);
text(840,200,"$ ss -ltnp | grep 9222",13);
text(840,224,"LISTEN 127.0.0.1:9222  users:((\"chrome\",pid=…))",13);
text(840,250,"$ curl http://127.0.0.1:9222/json/version",13);
text(840,272,"< HTTP/1.1 404 Not Found",13,RED);
text(840,304,"Port bind EDILIYOR ama API KAPALI → kullanılamaz",13,"#495057");
text(840,332,"Kontrol: chrome.debugger.attach(per-tab CDP) + native messaging",13,GRN);

// ══ 4) PATCH A ══
rect(40,400,1560,340,RED,"#fff5f5");
text(60,416,"3) PATCH A — SANDBOX KALICI DEVRE DIŞI (11 nokta, 55 bayt)",19,RED);
text(60,454,"Kanıt: 'no-sandbox' string @ 0x2dfad1b → 13 LEA xref → 11 gerçek HasSwitch sorgusu",14);
text(60,478,"(2'si string-builder 0x38f3ff0 — sorgu değil, dokunulmadı)",13,"#868e96");
text(60,514,"YÖN TESPİTİ (disassembly):",15,RED);
text(80,540,"5d1c53c:  jne 5d1c79c              ← 'no-sandbox' YOLU",13);
text(80,564,"5d1c79c:  mov $0x7,%r14d           ← sandbox tipi 7 = kUseNoSandbox",13);
text(80,588,"67fcb87:  jne 67fc41f",13);
text(80,612,"67fc41f:  movq $0x95,-0xb0(%rbp)   ← kUseNoSandbox hata kodu",13);
text(60,644,"→ AL=1 (true) gerekli. İlk denemem AL=0 yapmıştı = YANLIŞ, düzeltildi.",13,RED);
text(620,514,"PATCH:  call rel32 (5B)  →  mov $0x1,%al + nop×3",14,RED);
text(620,540,"b0 01 90 90 90",14,DK);
text(620,574,"11 NOKTA (VA / fileoff):",14,RED);
const sites=[["0x52a66ee","0x52a56f8"],["0x5cf0b30","0x5cefb37"],["0x5d1c52e","0x5d1b535"],
["0x5d1cb47","0x5d1bb51"],["0x5d1d0e3","0x5d1c0ed"],["0x5d1e3e4","0x5d1d3eb"],
["0x620fac6","0x620ead0"],["0x67fcb76","0x67fbb80"],["0x6ca41e5","0x6ca31f4"],
["0x736ec08","0x736dc12"],["0x73caa10","0x73c9a1a"]];
sites.forEach((s,i)=>text(620+(i<6?0:330),602+(i%6)*21,s[0]+"   "+s[1],12,DK));
text(60,690,"Çıktı: chrome.patched · 65 değişen bayt · 292.6 MB · ELF bütünlük korundu (4 LOAD / 40 section / stripped)",13,DK);
text(60,716,"⚠ Sistem binary'si DEĞİŞTİRİLMEDİ — sadece /tmp/opencode/patch/chrome.patched üretildi",13,RED);

// ══ 5) KANIT ══
rect(40,770,1560,200,GRN,"#ebfbee");
text(60,786,"4) CANLI KANIT — NAMESPACE ÖLÇÜMÜ (sert kanıt)",19,GRN);
text(60,824,"Orijinal Chrome zygote:  user:[4026533072]  ← shell'den FARKLI → SANDBOX AKTİF",14);
text(60,852,"Patched  Chrome zygote:  user:[4026531837]  ← shell ile AYNI  → SANDBOX YOK",14);
text(60,880,"Shell referans:           user:[4026531837]",13,"#868e96");
text(760,824,"$ ./chrome.patched --version",13);
text(760,850,"Void0x14 OS 157.0.8103.38 unknown",13,GRN);
text(760,876,"Renderer argümanlarında --no-sandbox YOK",12,"#495057");
text(760,900,"(flag'e gerek yok, kod yolu tamamen atlandı)",12,"#495057");
text(60,928,"ELF bütünlük: 4 LOAD segment ✓ · 40 section ✓ · stripped korundu ✓ · 65 bayt değişti",12,"#495057");

// ══ 6) REBRAND ══
rect(40,1000,760,300,PUR,"#f8f0fc");
text(60,1016,"5) PATCH B — REBRAND (11 bayt, 1 nokta)",19,PUR);
text(60,1052,"6 'Google Chrome' olayı var; hangisi ürün adı?",13);
text(80,1078,"6 ayrı test binary üretip --version çalıştırdım:",12,"#868e96");
text(80,1102,"t0: Google Chrome   ← log mesajı",12);
text(80,1124,"t1: MK1        me  ← GERÇEK ÜRÜN ADI ✓",12,GRN);
text(80,1146,"t2/t3/t4: Google Chrome  ← policy hata mesajı",12);
text(80,1168,"t5: Google Chrome  ← sync client_id",12);
text(60,1200,"PATCH: 0x1d9afbf  'Google Chrome\\0' → 'Void0x14 OS\\0'",13,PUR);
text(60,1224,"11 bayt · null-terminator korunur · strlen bozulmaz",12,"#495057");
text(60,1252,"DIĞER 5 OLAY dokunulmadı (log/policy mesajı)",12,"#868e96");
text(60,1282,"⚠ Pencere başlığı hâlâ 'Google Chrome' → locale pak",12,YEL);

// ══ 7) LOCALE ══
rect(840,1000,760,300,BLU,"#e7f5ff");
text(860,1016,"6) LOCALE PAK — MARKA %100 DEĞİL (AÇIK İŞ)",19,BLU);
text(860,1052,"en-US.pak id=923 off=0x166b1 'Google Chrome'      ← ÜRÜN ADI",13);
text(860,1076,"en-US.pak id=956 off=0x16b3a '$1 - Google Chrome' ← PENCERE BAŞLIĞI",13);
text(860,1106,"220 locale pak → 631 'Google Chrome' olayı",13,YEL);
text(860,1138,"Parser ÇALIŞIYOR (Chromium v5 layout doğrulandı):",12,GRN);
text(860,1160,"version(4) encoding(4) rc(2) ac(2)",11);
text(860,1180,"Entry = uint16 id + uint32 file_offset",11);
text(860,1208,"⚠ 'Google Chrome' 12 karakter sınırı → yeni isim ≤12 olmalı",12,RED);
text(860,1232,"  '$1 - Google Chrome' kalıpları bozulur",11,"#868e96");
text(860,1260,"⚠ 220 pak henüz patch'lenmedi — sadece parser doğrulandı",12,RED);
text(860,1286,"ÇÖZÜM: yeni isim ≤12 karakter seç (örn. 'Void0x14 OS')",12,GRN);

// ══ 8) SÜRTÜNME ══
rect(40,1330,760,340,YEL,"#fff4e6");
text(60,1346,"7) SÜRTÜNME SWITCH'LERİ — BİNARY'DE MEVCUT",19,YEL);
text(60,1382,"Her biri HasSwitch sorgusu → aynı desenle patch'lenebilir (1-2 nokta)",12);
["no-default-browser-check","hide-crash-restore-bubble","disable-search-engine-choice-screen",
"disable-component-update","disable-background-networking","disable-sync","no-pings",
"disable-breakpad","disable-domain-reliability","disable-background-timer-throttling",
"disable-renderer-backgrounding","disable-backgrounding-occluded-windows",
"disable-component-extensions-with-background-pages","disable-infobars","no-first-run"]
.forEach((s,i)=>text(80,1410+i*17,"• "+s,12,DK));
text(60,1680,"⚠ 13 switch × ~2 nokta = ~26 patch — HEPSİ DOĞRULANMADI",12,RED);

// ══ 9) GÜNCELLEME ══
rect(840,1330,760,340,RED,"#fff5f5");
text(860,1346,"8) GÜNCELLEME — PATCH'İ EZER",19,RED);
text(860,1386,"https://update.googleapis.com/service/update2/json",12);
text(860,1410,"component id 'Chrome_Linux' @ 0x1adb1be",12);
text(860,1444,"ÇÖZÜM (policy, kod değişmeden):",13,GRN);
text(880,1470,'{ "ComponentUpdatesEnabled": false }',12,DK);
text(860,1502,"/etc/opt/chrome/policies/managed/  ← zaten var (rat_transkit.json)",12);
text(860,1536,"⚠ Google policy cache'ini yenileyebilir",12,YEL);
text(860,1566,"⚠ Paket yönetimi (pacman) güncellemeyi de ezebilir",12,YEL);
text(860,1602,"Ek: 'Kaynak kodu yama' 16 dosya bulundu ama HİÇBİRİ derlenmedi — patch runtime'da",12,RED);
text(860,1626,"Ek: chrome-sandbox binary'si (15 KB setuid) patch'lenmedi — kullanılmıyor artık",12,RED);

// ══ 10) VİDEO ══
rect(40,1700,1160,340,GRN,"#ebfbee");
text(60,1716,"9) VİDEO + TIMELINE — ÖLÇÜLDÜ, HAZIR",19,GRN);
text(60,1756,"$ ffmpeg -f x11grab -framerate 30 -video_size 1920x1200 -i :0.0",12);
text(60,1780,"→ 291 kare / 10 sn = 29.1 fps   (libx264 ultrafast)",13,GRN);
text(60,1806,"$ ffmpeg -f x11grab -framerate 60 -video_size 1920x1200 -i :0.0",12);
text(60,1830,"→ 577 kare / 10 sn = 57.7 fps",13,GRN);
text(60,1858,"Her karede pts_time: 0.000000, 0.033367, 0.533867, …",12);
text(60,1886,"X11 :0 · KDE · 1920x1200@60Hz · ffmpeg x11grab VAR",12,"#495057");
text(660,1756,"OLAY KANALI (extension):",13,GRN);
text(660,1780,"chrome.webNavigation + tabs.onUpdated + DOM observer",11);
text(660,1802,"→ { t_mono, url, title, kind }",11);
text(660,1828,"JOIN: video pts_time ↔ olay t",12);
text(660,1852,"→ 'önce şu vardı, sonra şu oldu' otomatik",11);
text(660,1880,"ÖNCE/SONRA KARE: t±Δ kes → frame_N.png + frame_N.txt",11);
text(660,1908,"Regex yok · event yok · hepsi durum",11,GRN);

// ══ 11) KONTROL ══
rect(1240,1700,360,340,PUR,"#f8f0fc");
text(1260,1716,"10) KONTROL KANALI",19,PUR);
text(1260,1756,"Uzak debugging: 0",13,GRN);
text(1260,1784,"chrome.debugger.attach({tabId},'1.3')",11);
text(1260,1804,"→ per-tab CDP, port açmaz",11,"#495057");
text(1260,1832,"native messaging (stdio):",12);
text(1260,1852,"com.openai.codexextension.json",10);
text(1260,1870,"com.anthropic…browser_extension.json",10);
text(1260,1902,"⚠ Codex extension ÖLÜ",12,RED);
text(1260,1922,"   disable_reasons=[1]",12,RED);

// ══ 12) DURUM TABLOSU ══
rect(40,2070,1560,300,GRY,"#f1f3f5");
text(60,2086,"12) GERÇEK DURUM — ÖLÇÜLMÜŞ / ÇIKARSAMA / BİLİNMEYEN",19,DK);
text(80,2124,"✅ ÖLÇÜLDÜ (kanıtlı):",14,GRN);
text(100,2148,"• no-sandbox xref → 11 nokta; patch çalıştı; namespace kanıtlandı",11);
text(100,2168,"• Rebrand 0x1d9afbf → --version 'Void0x14 OS' doğrulandı",11);
text(100,2188,"• Video 29.1 / 57.7 fps, pts_time mevcut",11);
text(100,2208,"• 9222 → 404 (uzak debugging kapalı)",11);
text(100,2228,"• SuperMenu/wrapper komutu doğrulandı",11);
text(100,2248,"• 220 locale pak / 631 olay sayıldı; pak parser çalışıyor",11);
text(100,2268,"• Paket v5 layout'u Chromium kaynak kodundan doğrulandı",11);
text(620,2124,"⚠ ÇIKARSAMA (ölçülmedi):",14,YEL);
text(640,2148,"• Tüm sürtünme switch'leri kalkar",11);
text(640,2168,"• ~26 ek patch doğru çalışır",11);
text(640,2188,"• Locale markası sorunsuz çözülür",11);
text(1100,2124,"❓ BİLİNMEYEN:",14,RED);
text(1120,2148,"• Google policy cache güncellemesi",11);
text(1120,2168,"• pacman güncellemesi ezmesi",11);
text(1120,2188,"• Senin profiline dokunma riski",11);
text(1120,2208,"• Extension çakışmaları",11);
text(80,2312,"Bu çizim 100% ŞEMATİKTİR — sayılar, offset'ler ve fps değerleri bu oturumda ÖLÇÜLMÜŞTÜR.",13,RED);

// Z-ORDER: text'ler once (onde), rect'ler sonra (arka plan)
const rects=els.filter(e=>e.type==="rectangle");
const texts=els.filter(e=>e.type==="text");
texts.sort((a,b)=>a.y-b.y||a.x-b.x);
rects.sort((a,b)=>a.y-b.y||a.x-b.x);
const ordered=[...texts,...rects];
ordered.forEach((e,i)=>{e.index="a"+i;});

const doc={type:"excalidraw",version:2,source:"https://excalidraw.com",elements:ordered,
  appState:{viewBackgroundColor:"#ffffff",gridSize:null,zoom:{value:0.55},scrollX:-60,scrollY:-40,
    currentItemStrokeColor:"#1b1b1f",currentItemBackgroundColor:"transparent",
    currentItemFillStyle:"solid",currentItemStrokeWidth:2,currentItemStrokeStyle:"solid",
    currentItemRoundness:"round",currentItemOpacity:100,currentItemFontFamily:5,
    currentItemFontSize:16,currentItemTextAlign:"left",currentItemStartArrowhead:null,
    currentItemEndArrowhead:"arrow",currentItemArrowhead:"arrow",showGrid:false,
    zenModeEnabled:false,viewModeEnabled:false,theme:"light",name:null,
    exportWithDarkMode:false,exportBackground:false,exportScale:1,exportPadding:10,
    exportEmbedScene:false,exportMetadata:false},
  files:{}};
fs.writeFileSync(OUT,JSON.stringify(doc));
console.log("YAZILDI:",OUT);
console.log("elements:",ordered.length,"(text",texts.length,"+ rect",rects.length+")");
console.log("boyut:",(fs.statSync(OUT).size/1024).toFixed(1),"KB");
