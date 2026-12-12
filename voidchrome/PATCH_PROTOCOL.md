# Binary Patch Protokolü — VoidChrome

## Katı kurallar

1. **`/opt/google/chrome/` ASLA dokunulmaz.** Sadece `/home/void0x14/voidchrome/` altında çalış.
2. **Tüm patch'ler IN-PLACE.** Yani `offset` sabit, `original.length === replacement.length`. Dosya boyutu değişmez. Bu şart, paralel ajanların patch'lerinin merge edilebilmesi için.
3. **Patch'i JSON olarak yaz**, binary'ye doğrudan yazma. Merge script'i uygular + doğrular.
4. **`original` byte'ları binary'den BİREBİR kopyala.** Doğrulanamayan patch merge'de REDDEDİLİR.

## Binary haritası (ölçülmüş)

```
LOAD1 off 0x00000000 va 0x00000000  R      (rodata)
LOAD2 off 0x33d2000 va 0x33d3000  R E    (text)   -> va = off + 0x1000
LOAD3 off 0x117656c0 va 0x117676c0 RW
LOAD4 off 0x1239a000 va 0x1239d000 RW
.text   off 0x33d2000  size 0xe38dcc0  (238 MB)
.rodata off 0x1a1eb00  size 0x1837804
```

`chrome` = 306789704 byte, stripped, PIE ELF64 x86-64.

## Patch dosya formatı

Her ajan `/home/void0x14/voidchrome/patches/<AD>.json` yazar:

```json
{
  "agent": "sandbox",
  "target": "/home/void0x14/voidchrome/bin/chrome",
  "patches": [
    {
      "offset": 55882549,
      "offset_hex": "0x353f1ad",
      "original": "e83b34290fe",
      "replacement": "31c0909090",
      "va": "0x353f1b2",
      "why": "sandbox::SandboxLinux::Initialize — no-op: return void, sandbox hiç kurulmaz",
      "evidence": "objdump -d --start-address=0x353f1ad --stop-address=0x353f1c0 ...",
      "confidence": "measured"
    }
  ]
}
```

- `offset` = **file offset** (decimal)
- `offset_hex` = aynısı hex (okunabilirlik için)
- `original` / `replacement` = lowercase hex, **byte başına 2 hex karakter**, eşit uzunluk
- `evidence` = o baytın okunduğu komutun tam çıktısı
- `confidence`: `measured` | `derived` | `hypothesis`

## Zorunlu doğrulama (her ajan kendi patch'ini test eder)

```bash
cd /home/void0x14/voidchrome
node analysis/verify_patch.js patches/<AD>.json
```

Bu script:
1. Her patch için binary'deki `original` byte'larını kontrol eder
2. Geçen patch'leri geçici kopyaya uygular
3. Binary'nin ELF bütünlüğünü doğrular (readelf, section count, entry point)
4. `--version` çalıştırıp smoke test yapar

## Yardımcı scriptler (hepsi `/home/void0x14/voidchrome/analysis/`)

| Script | Ne yapar |
|---|---|
| `xref.js <hexaddr>` | Verilen VA'ya RIP-relative xref'leri tarar (LEA/mov) |
| `strings_at.js <regex>` | Regex ile string adreslerini + offsetlerini bulur |
| `disasm.js <va_start> <va_end>` | objdump disassembly (hedefli, hızlı) |
| `func_xref.js <string>` | Bir string'e xref veren tüm instruction'ları bulur |
| `verify_patch.js <patch.json>` | Patch doğrulama + smoke test |

## REA MCP kullanımı

REA MCP 306 MB binary'de **timeout** veriyor (3 kez denendi). Bu yüzden:
- REA'yı **sadece** `chrome-sandbox` (15 KB) gibi küçük hedeflerde kullan
- Ana binary için `objdump`/`readelf`/`node` ile kendi xref taramanı yap
- REA tool'larına **MCP'siz** de erişebilirsin:
  `npx -y rea-agents@6.8.0 <command>` (bkz. `REA_CLI.md`)

## Zaman bütçesi

Her ajan: **maksimum 25 dakika**. Bulduğun patch'leri yaz, JSON'u kaydet, biter. Yarım kalan patch YAZILMAZ.
