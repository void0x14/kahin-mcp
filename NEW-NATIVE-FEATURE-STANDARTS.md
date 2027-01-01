# NEW-NATIVE-FEATURE-STANDARTS

> **Kapsam:** `/opt/google/chrome/chrome` (287 MB Linux ELF64) ve tüm native binary-level işler için kalıcı standart.
> **Donanım Sınırı:** 15 GiB RAM — **3.5 GiB tavan kuralı** (RAM'i boğan veya OOM riski taşıyan hiçbir araç varsayılan olarak çalıştırılamaz).

---

## 1. Değişmez İlkeler

1. **Binary-Native Yaklaşım:** Hedef doğrudan gerçek Chrome ikilisidir (`/opt/google/chrome/chrome`). Kaynak kod tabanlı yaklaşım dışarıdadır.
2. **Sıfır Harici Karmaşa:** Yeni native özelliklerde harici `.py` linker/hotpatcher zinciri, çakışan segment/header yamaları ve canlı bellek saldırısı (`/proc/<pid>/mem`) kullanılmaz.
3. **İzinsiz Tasarım Yasağı:** Kullanıcının açık kararı olmadan profil, port, süreç adı veya kanca mimarisi uydurulmaz.
4. **Ham Asm / `objdump` Kusma Yasağı:** Önce `zword` ile tipli C çıktısı ve `xref` alınır; ham assembly yalnızca gerçekten gereken satırda incelenir.
5. **Varsayım Yasağı:** Bilinmeyen her nokta tahmin edilmeden doğrudan sorulur.
6. **Dil Standardı (Kullanıcı Kararı):**
   - **Büyük / yapısal native özellikler:** **Zig** (bit kontrollü, katı bellek düzeni, sıfır gizli katman) + giriş/çıkış köprüsünde **saf x86-64 ASM**. C/C++ kullanılmaz.
   - **Kritik olarak belirlenen bütün noktalar:** **Yalnızca saf x86-64 ASM** (Zig ve yan katmanları kesinlikle kullanılmaz).

---

## 2. Tersine Mühendislik Araç Yönlendirme Kuralı (287 MB Chrome, 3.5 GiB Tavan)

### 2.1. Karar Tablosu (Öncelik Sırasıyla)

| Öncelik | Koşul / İş Tipi | Araç & Sürüm | Yerel Yol / Komut | Ölçülen Süre & Tepe RAM (287 MB Chrome) | Not |
|---:|---|---|---|---|---|
| **1** | **İlk Tercih (Varsayılan)** — her native ELF / PE / Mach-O işi | **`zword v0.2.7`** / **`zword-mcp`** | `/home/void0x14/.local/bin/zword`<br>`/home/void0x14/.local/bin/zword-mcp` | `decompile-at` soğuk: **2.67 sn / 432 MiB**<br>`decompile-at` sıcak: **0.04 sn / 17 MiB** | Ham asm/objdump kusma; önce tipli C ve xref al. |
| **2** | **`zword` yetmezse** — gizlenmiş / obfuscated / MBA / OLLVM / VM-korumalı / Wasm / .NET / eBPF / JVM / şüpheli ifade | **`kraftwerk v0.5.1`** | `/home/void0x14/.local/bin/kraftwerk-server --tool=lift`<br>`/home/void0x14/.local/bin/kraftwerk-lift` | C (`--tool=lift`): **23.55 sn / 877.1 MiB**<br>MLIR (`kraftwerk-lift`): **15.13 sn / 569.1 MiB** | Karmaşık/gizlenmiş ifadelerde ikinci kademe. |
| **3** | **`zword` ve `kraftwerk` çıktısı çelişirse** — ikinci göz (RAM bol olduğunda) | **`kuna v1.1025`** | `/home/void0x14/.local/bin/kuna` | **12.50 sn / 2.160.8 MiB** | MCP yok; yalnız çelişki çözümünde ve RAM uygunken. |
| **4** | **Ultra hızlı dev dosya triyajı** — hex, maskeli arama, `mmap`, TOON (decompiler gerekmediğinde) | **`hexing-unit v0.1.0`** | `hexing-unit` *(PATH'te kurulunca)* | **0.02 sn / 16.1 MiB** | Dev dosyalarda anlık tarama ve ofset tespiti. |
| **5** | **Özel Format / Dar Alan** | Aşağıdaki §2.3 tablosu | Alana özel | — | Normal Linux Chrome ikilisinde açılmaz. |
| **6** | **YASAK (RAM / Süre Katili)** | **IDA Pro**, **Hopper**, **Ghidra**, `borer`, `flex`, `ceasta-cli`, `fission_cli`, `r2 aaa` | — | IDA 9.4 (`-a`): **3.506+ MiB / 4.1 sn** (tavan delindi)<br>Hopper: **3.347 MiB / 12.4 sn**<br>Ghidra (boş GUI): **3.154 MiB / 4.6 sn** | **Yalnız açık kullanıcı izniyle** kullanılabilir. |

### 2.2. Kademe 1 (`zword` / `zword-mcp`) Zorunlu Yetenek Seti

- `decompile-at` — soğuk `2.67 sn / 432 MiB`, sıcak `0.04 sn / 17 MiB` ile doğrudan tipli C.
- `xref-to` / `xref-from` — çağıran ve çağrılan ilişkilerini ham dump basmadan çıkar.
- `strings-xrefs` — metin sabitinden hedef fonksiyona doğrudan git.
- `annotate` — keşfedilen adres ve tipleri kalıcı işaretle.
- `emulate-until` — hedef koşula kadar izole emülasyonla davranışı doğrula.
- `debug` — C satırına eşli canlı `gdb` / `lldb` / QEMU oturumuyla gerçek zamanlı izleme.

### 2.3. Kademe 5 — Özel Format / Dar Alan Yönlendirmesi

| Hedef Alan | Araç | Kısıt |
|---|---|---|
| Sanallaştırmalı (VM-obfuscated) ağır ikili | `sefcom/pushan` | `angr`/Docker tabanlı; **normal ikilide açma**. |
| Windows VMProtect PE32+ unpack + IAT | `swapgs64/VMPeel` | Yalnız Windows PE32+; **Linux Chrome için değil**. |
| Android APK / DEX (sıfır JVM) | `MG1937/rust_ASC` veya `Seren0721/FE` / `Ch0pin/rdx` | Android hedeflerinde JVM açmadan analiz. |
| Web / JS / JSVMP | `vmoranv/jshookmcp` / `WhiteNightShadow/*` | Tarayıcı içi JS / JSVMP incelemesi. |

---

## 3. Hızlı Karar Akışı

```mermaid
flowchart TD
  S[Native / Binary İş Geldi] --> Q0{Decompiler gerekli mi?}
  Q0 -->|Hayır: hızlı hex / maskeli arama / mmap / TOON| H["hexing-unit v0.1.0<br/>0.02 sn / 16.1 MiB"]
  Q0 -->|Evet| Q1{Özel format mı?<br/>VM / VMProtect / APK / JSVMP}
  Q1 -->|Evet| SP["Özel Alan (§2.3)<br/>pushan / VMPeel / rust_ASC / jshookmcp"]
  Q1 -->|Hayır: ELF / PE / Mach-O| Z["1. zword v0.2.7 / zword-mcp<br/>decompile-at · xref · strings-xrefs · annotate · emulate-until · debug<br/>sıcak 0.04 sn / 17 MiB"]
  Z --> Q2{Yeterli mi?}
  Q2 -->|Evet| DONE[Tipli C + Canlı debug ile ilerle]
  Q2 -->|Hayır: obfuscated / MBA / OLLVM / VM / Wasm / .NET / eBPF / JVM| K["2. kraftwerk v0.5.1<br/>--tool=lift C: 23.55 sn / 877.1 MiB<br/>kraftwerk-lift MLIR: 15.13 sn / 569.1 MiB"]
  K --> Q3{zword ve kraftwerk çelişiyor mu?}
  Q3 -->|Hayır| DONE
  Q3 -->|Evet ve RAM bol| KU["3. kuna v1.1025 (ikinci göz)<br/>12.50 sn / 2.160.8 MiB"]
  KU --> DONE
```

---

## 4. Yasak Listesi (Açık İzin Olmadan Çalıştırılamaz)

- **IDA Pro** (`/opt/ida-pro-9.4/ida`) — 287 MB Chrome'da `-a` ile bile 4.1 sn'de `3.506+ MiB` (OOM tavanı delindi).
- **Hopper** (`/opt/hopper/bin/Hopper`) — 12.4 sn'de `3.347 MiB`.
- **Ghidra** (`/opt/ghidra/ghidraRun`) — Chrome'u açmadan boş GUI'de `3.154 MiB`.
- **`borer`**, **`flex`**, **`ceasta-cli`**, **`fission_cli`**, **`r2 aaa`** — bu makinede RAM/süre katili.

---

## 5. Açık Kalan Noktalar (Varsayım Yapılmadı)

- `hexing-unit` ikilisi şu an `PATH` altında bulunamadı; kurulu olduğu yol varsa bu dosyaya eklenecek.
- Yeni native özelliklerin ikiliye yazım/kalıcılık standardı (ör. `zword` + canlı `debug` sonrası kalıcı kaydetme akışı) kullanıcı onayıyla bu belgeye ek bölüm olarak işlenecek.
