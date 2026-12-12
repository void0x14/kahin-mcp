# VoidChrome analiz araçları
- `xref.js xref 0xVA`         → o VA'ya işaret eden instruction'lar
- `xref.js strings <regex>`   → .rodata'da regex eşleşen string adresleri
- `xref.js func <string>`     → o string'e xref veren instruction'lar
- `xref.js ctx 0xVA [len]`    → VA etrafı hex+ascii dump
- `verify_patch.js <json>`    → patch doğrula + ELF bütünlük + smoke test
- `inventory.js`              → sandbox kaynak envanteri (28 konum, 252 xref)
