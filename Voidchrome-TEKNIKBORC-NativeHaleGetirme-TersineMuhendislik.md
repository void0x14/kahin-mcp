# VoidChrome — Teknik Borç, Native Hale Getirme ve Otonom Tersine Mühendislik Yol Haritası

> **Bağlı Standart:** [NEW-NATIVE-FEATURE-STANDARTS.md](NEW-NATIVE-FEATURE-STANDARTS.md)
> **Hedef İkili:** `/opt/google/chrome/chrome` (`150.0.7871.114`, 287 MB Linux ELF64 PIE, stripped)
> **Çalışma Biçimi:** Tam otonom AI ajanları + `zword` / `zword-mcp` merkezli native tersine mühendislik (3.5 GiB RAM tavanı, 0 varsayım).

---

## 1. Mevcut Teknik Borç Envanteri (Doğrulanmış Ham Durum)

### 1.1. Birbirini Ezen Harici Python / ELF Katmanları

| Bileşen | Dosyalar | Ne Yapıyor | Somut Borç / Çakışma |
|---|---|---|---|
| **Hotpatcher** | `voidchrome/hotpatch.py`, `voidchrome/install.py`, `voidchrome/patches/150.0.7871.114/*.json` (12 grup / 116 yama) | Disk + canlı süreç belleğine (`/proc/<pid>/mem`, `SIGSTOP`/`SIGCONT`) bayt yazıyor. | `install.py` yalnız `hotpatch.py` + `libvoidgpu.so` + `gen_map.py` çalıştırır; `zemin`, `who_using_chrome` ve `agent_mode`'dan habersizdir. |
| **Zemin** | `voidchrome/zemin/elf_link.py`, `ctl.py`, `zemin_core.cc`, `zemin_scope.cc`, `bridge_lifecycle.cc`, `TamOtonomCaptchaSolver.cc` | Harici C++/ASM derleyip `0x11000000` (RX) + `0x11011000` (RW) segmentlerini ekliyor; `ctl.py` canlı belleğe `mmap` + `/proc/<pid>/mem` yazıyor. | Kullanıcı tarafından bildirilen **kritik tasarımsal bug** mevcut (detay §4'te soruldu). |
| **WhoUsingChrome** | `voidchrome/who_using_chrome/who_link.py`, `who_native.cc`, `who_trampoline.S` | `0x11200000` (RX) + `0x11210000` (RW) segmenti ekliyor; `e_phoff` ve `PT_PHDR`'ı `0x11200000`'a taşıyor; `0x0533A0D0` (`OnJsonRequest`) kancalıyor. | `agent_link.py` ile aynı `e_phoff` ve `0x0533A0D0` üzerinde çakışıyor. |
| **Agent Mode** | `voidchrome/agent_mode/agent_link.py`, `agent_native.cc`, `agent_trampoline.S` | İzinsiz tasarlanmış `--agent` modu (`Profile 23`, port `9333`, süreç adı `agent`, 14 hook, `0x11280000`/`0x11290000`). | Diskteki `/opt/google/chrome/chrome`'da (`readelf -lW`) **hiç yüklü değil**. Ayrıca `tek_profil_kilit.json`'ın kapattığı `--user-data-dir` yolunun üstüne tekrar kanca bindiriyor. |
| **Wrapper & GPU Shim** | `voidchrome/gpu/google-chrome-wrapper.sh`, `libvoidgpu.so` | Bash wrapper üzerinden `LD_PRELOAD=libvoidgpu.so` ve ekstra bayrak enjekte ediyor. | Harici kabuk katmanı ve `LD_PRELOAD` bağımlılığı taşıyor. |

### 1.2. Diskteki `/opt/google/chrome/chrome` Anlık Segment Durumu (`readelf -lW`)

- Orijinal Chrome segmentleri: `LOAD0` (`0x0`), `LOAD1` (`0x2fa1000`), `LOAD2` (`0x10076b60`), `LOAD3` (`0x10b87000`).
- Eklenmiş harici segmentler: `0x11000000`/`0x11011000` (**Zemin**) + `0x11200000`/`0x11210000` (**WhoUsingChrome**, `PHDR=0x11200000`).
- Eksik/ezilmiş katman: `0x11280000` (**Agent Mode** yok).

---

## 2. Otonom AI Ajanları + 2026 RE Yığını ile Native Hale Getirme Yol Haritası

### Faz 0 — Temiz Zemin & Sahiplik Kararı (Kod Yazmadan Önce)
- **Hedef:** İstenmeyen eski tasarımları (`agent_mode`, çakışan `.py` linker'lar, gereksiz Chrome korumaları/tripleri) kalem kalem ayırmak.
- **Araç:** Yalnız kullanıcı kararı (§4 soruları).
- **Çıktı:** "Sökülecekler", "Native kalacaklar" ve "Sıfırdan native tasarlanacaklar" kesin listesi.

### Faz 1 — `zword-mcp` ile Otonom İkili Haritalama (Sıfır Ham `objdump`)
- **Hedef:** 287 MB Chrome ikilisindeki tüm hedef alt sistemleri (`Profile`, `UserDataDir`, `DevTools`, `Crash/HangMonitor`, `Sandbox`, `Policy`, `Security`, `Zemin` kanca noktaları) `zword` / `zword-mcp` ile tipli C ve `xref` haritasına dökmek.
- **Araçlar:**
  1. `zword-mcp`: `strings-xrefs` → `xref-to` / `xref-from` → `decompile-at` (soğuk `2.67 sn / 432 MiB`, sıcak `0.04 sn / 17 MiB`) → `annotate`.
  2. Gizlenmiş/şüpheli ifade çıkarsa: `kraftwerk-server --tool=lift` (`23.55 sn / 877.1 MiB`) / `kraftwerk-lift` (`15.13 sn / 569.1 MiB`).
  3. Çelişki çıkarsa (RAM uygunken): `kuna` (`12.50 sn / 2.160.8 MiB`).
  4. Hızlı ham bayt/imza taraması gerekirse: `hexing-unit` (`0.02 sn / 16.1 MiB`).
- **Çıktı:** Tüm hedeflerin doğrulanmış, tipli C karşılıkları ve kesin adres/çağıran haritası.

### Faz 2 — `zemin` Kritik Tasarım Hatasının Kökten Temizlenmesi
- **Kök Hata (Doğrulanmış):** 20 Aralık 2026'da (`ba0303da` / `6c3d1239`, `@elf-builder`) kurulan **"ilk açılışta deftere bir kere yaz, bir daha bakma"** tasarımı (`voidchrome/zemin/elf_link.py:335-407`, `voidchrome/zemin/ctl.py:515-548`, commit `f636814`). Chrome açıkken yenisi atıldığında adresler/odalar kayınca bozuluyor; "yan tarafa koy, şalter bekle, eskiden devam et" yaklaşımı **kesin reddedildi**.
- **Hedef Tasarım (Kullanıcı Kararı):**
  - Eskisi kalmayacak; ek ayar yoksa her şey anında yenilenecek.
  - İçerideki de yeni gelen de eski/yeni iş hangisi lazımsa ve hangisi daha önemliyse ona gidecek.
  - "Bir kere yazıp bir daha bakmayan defter" mantığı tamamen çöpe atılıp **canlı yenilenen** yapı kurulacak.

### Faz 3 — Çökme Üreten Her Şeyin Tasarımsal Olarak Yok Edilmesi
- **Hedef (Kullanıcı Kararı):** Peşin statik liste yerine, canlıda ve `zword` (`decompile-at` + `debug`) analizinde çökme üreten **her kaynak** tek tek tespit edilip yok edilecek; **tasarımsal olarak çökme imkânsız hale getirilecek**.

### Faz 4 — Mevcut Yamaların Korunması, Native Dönüşüm ve `.py` Temizliği
- **Yamalar Dokunulmaz (Kullanıcı Kararı):** Mevcut yamaların hiçbiri silinemez. Her biri üzerinde tek tek ince işçilikle durulup **tamamen native ve internal** hale getirilecek.
- **Harici `.py` & Wrapper Kaldırma Zamanlaması:** `hotpatch.py`, `install.py`, `google-chrome-wrapper.sh` ve tüm `.py` linker'lar **şimdi silinmez**; tüm işlevler tamamen native ve internal hale getirildikten sonra kullanıcı tarafından bizzat `rm -rf` ile kaldırılacak.
- **GPU Katmanı (`libvoidgpu.so`):** İleride tamamen internal yapılacak; **şu an kapsam dışıdır**, dokunulmayacak.
- **Anı / Arşiv Push'u:** Mevcut yamalı `/opt/google/chrome/chrome` (287 MB) ikilisi anı kalması için GitHub'a pushlanacak *(Repo Kilidi gereği hedef repo ve 287 MB için GitHub Release / LFS tercihi kullanıcı onayıyla netleştirilir)*.

### Faz 5 — Otonom Canlı Doğrulama (Sıfır Varsayım)
- **Hedef:** Her native değişikliğin `zword` (`emulate-until` + `debug`) ve gerçek çalışan Chrome üzerinde (açık kullanıcı oturumunu bozmadan) canlı kanıtlanması.

---

## 3. Ajanlar İçin Kesin Çalışma Kuralları

1. **Araç Sırası:** Her iş `zword` / `zword-mcp` ile başlar; IDA Pro, Hopper, Ghidra, `borer`, `flex`, `ceasta-cli`, `fission_cli`, `r2 aaa` açık izin olmadan **yasaktır**.
2. **RAM Sınırı:** 3.5 GiB tavanı hiçbir adımda aşılmaz.
3. **Canlı Oturum Koruması:** Kullanıcının açık Chrome oturumu (`9222`) ve sekmeleri izinsiz kapatılmaz/bozulmaz.
4. **Sıfır Varsayım:** Belirsiz her tasarım kararı kullanıcıya sorulmadan uygulanmaz.
5. **Dil Kuralı (Kullanıcı Kararı):** C/C++ yerine **Zig + saf x86-64 ASM** kullanılır; kullanıcının kritik olarak belirlediği bütün yerlerde **yalnızca saf x86-64 ASM** yazılır (Zig kullanılmaz).

---

## 4. İşe Başlamadan Önce Harness & Araç Kurulum Kontrol Listesi (Eksikler)

Kullanıcının tüm harness'lara (`agy`, `claude`, `codex`, `opencode`) ajanlarıyla kurması gereken eksikler:

| Madde | Mevcut Durum (Doğrulanmış) | Yapılacak |
|---|---|---|
| **`zword` + `zword-mcp`** | İkililer mevcut: `/home/void0x14/.local/bin/zword`, `/home/void0x14/.local/bin/zword-mcp` | Tüm 4 harness'ın (`agy`, `claude`, `codex`, `opencode`) MCP yapılandırmasına `zword-mcp` ekle ve canlı tool çağrısını doğrula. |
| **`kraftwerk-server` + `kraftwerk-lift`** | İkililer mevcut: `/home/void0x14/.local/bin/kraftwerk-server`, `/home/void0x14/.local/bin/kraftwerk-lift` | `PATH` erişimini ve gerekirse MCP/araç bağlamasını tüm harness'larda doğrula. |
| **`kuna`** | İkili mevcut: `/home/void0x14/.local/bin/kuna` | Yalnız çelişki çözümü + RAM bol olduğunda çağrılacak şekilde erişimi doğrula. |
| **`hexing-unit v0.1.0`** | **EKSİK** (`PATH` altında bulunamadı) | İkiliyi kur / `/home/void0x14/.local/bin/hexing-unit` yoluna bağla; `NEW-NATIVE-FEATURE-STANDARTS.md` içine kesin yolunu yaz. |
| **Mevcut Yamalı Chrome Arşivi (287 MB)** | **TAMAMLANDI** — `https://github.com/void0x14/kahin-mcp/releases/tag/voidchrome-150.0.7871.114-ani-20270101` (`SHA256: 222d0c9fbd32c3839df25c5449953226ddbdb948c8eab7a646a1d7451249921d`) | Arşivlendi. |
