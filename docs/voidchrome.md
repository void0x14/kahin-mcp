# VoidChrome & `external` Motoru

VoidChrome, Kahin MCP'nin varsayılan `engine="external"` motoru için hazırlanmış,
**bayraksız CDP** (`127.0.0.1:9222`) yayınlayan in-place yamalı Chrome (`157.0.8103.38`)
çalışma ortamıdır. Kaynak yama seti, doğrulama betikleri ve sıfır-bağımlılıklı C CDP
istemcisi (`vc`) bu repoda [`voidchrome/`](../voidchrome/) altında tutulur.

## Ne Getirir?

| Bileşen | Yol | Görev |
|---|---|---|
| **In-place binary yamaları (193 adet)** | [`voidchrome/patches/`](../voidchrome/patches/) | Bayraksız `127.0.0.1:9222` CDP + `DevToolsActivePort`, sandbox iptali, sertifika/SafeBrowsing/CRX imza bypass, otomatik güncelleme kapatma, `Void0x14 OS X` rebrand, `stealth.json` (bayrak yutma + V8 `Error` `stack`/`name`/`message` + `reportToFrontend` `ret` + `setMaxCallStackSizeToCapture` `ret` CDP yan-kanal kapatma). |
| **Canlı Hot-Patcher (0 yeniden başlatma)** | [`voidchrome/hotpatch.py`](../voidchrome/hotpatch.py) | Hem diskteki `/opt/google/chrome/chrome` ikilisini hem açık tüm Chrome süreçlerinin belleğini (`/proc/<pid>/mem` + `SIGSTOP`/`SIGCONT`) kapatıp açmadan `apply` / `revert` / `status` ile günceller. |
| **Sanal Ekran GPU & Profil Yöneticisi** | [`voidchrome/gpu/voidgpu.py`](../voidchrome/gpu/voidgpu.py), [`libvoidgpu.c`](../voidchrome/gpu/libvoidgpu.c), [`profiles.json`](../voidchrome/gpu/profiles.json) | `weston --backend=headless-backend.so` (`/dev/dri/renderD128` donanım GPU) veya `Xvfb` üzerinde her sanal ekrana rastgele/hedefe yönelik/özel 24 GPU profilinden birini native `LD_PRELOAD` (`glGetString`/`glGetIntegerv`) ile sıfır JS izi ve canlı değiştirme desteğiyle atar. |
| **Yama protokolü & envanteri** | [`voidchrome/PATCH_PROTOCOL.md`](../voidchrome/PATCH_PROTOCOL.md), [`voidchrome/PATCHES.md`](../voidchrome/PATCHES.md) | Eşit-uzunluklu in-place yama kuralları, ELF haritası ve 190 yamanın VA/offset dökümü. |
| **Kahin `external` motoru** | [`kahin/the_twins/external.py`](../kahin/the_twins/external.py) | Dışarıda çalışan tarayıcının `127.0.0.1:9222` CDP ucuna doğrudan bağlanır; çocuk süreç başlatmaz, profil/fingerprint üretmez, `kahin_browser_stop` tarayıcıyı kapatmaz. |
| **Sayfa durum/sinyal katmanı** | [`kahin/page_state.py`](../kahin/page_state.py) | `external` ve `mirage` arasında ortak sayfa durum modeli. |
| **`vc` (C CDP istemcisi)** | [`voidchrome/agent/vc.c`](../voidchrome/agent/vc.c) | Kahin/Python/Node olmadan doğrudan `127.0.0.1:9222` ile konuşan tek-dosya statik C istemcisi. |

## Hızlı Kullanım

```bash
# 1) Yamaları doğrula ve kapatıp açmadan canlı uygula / geri al
cd voidchrome
sudo python3 hotpatch.py apply stealth.json     # disk + tüm açık Chrome süreçleri
sudo python3 hotpatch.py revert stealth.json    # disk + tüm açık Chrome süreçlerinden geri al
sudo python3 hotpatch.py status all             # 190 yama disk + canlı PID durumu

# 2) Kahin ile bağlan (bayraksız çalışan VoidChrome'a)
# kahin_browser_start(mode="ağırbaş", engine="external")
# kahin_navigate(url="https://example.com")
# kahin_browser_stop()   # tarayıcı kapanmaz, yalnız CDP oturumu düşer

# 3) Opsiyonel: sıfır-bağımlılıklı C istemcisi derle
gcc -O2 -std=c11 -Wall -Wextra -static -o voidchrome/agent/vc voidchrome/agent/vc.c
./voidchrome/agent/vc info
```

## Kritik Sabitler & Düzeltmeler

- **`security10.json` (`0x5315d40`, 5 bayt `c6 47 20 01 c3`)**: `BrowserURLLoaderThrottle::WillStartRequest` içinde `skip_checks_` (`0x20(%rdi) = 1`) set edilerek dönülür. Aksi halde `url_checker_` (`0x158`) `NULL` kalır ve indirme sırasında `WillProcessResponse` (`0xa58d857`) `SIGSEGV` üretir.
- **`stealth.json` (9 yama, 32 bayt)**: `--enable-automation` (`0x2801990`) ve `AutomationControlled` (`0x30d6334`) bayraklarını sessizce yutar (`navigator.webdriver=false`); `v8_inspector::descriptionForError` (`0x94ba250` `name`, `0x94ba371` `stack`, `0x94ba4d8` `message`), `V8ConsoleMessage::reportToFrontend` (`0x41db700` `ret` + `0x41db8e8`/`0x41db96a`) ve `V8Debugger::setMaxCallStackSizeToCapture` (`0x5c9fa30` `ret`) ile `Runtime.enable` aktifken bile `pixelscan.net/bot-check` `CDP: Clear (detected: [])`, `bot-detector.rebrowser.net` `runtimeEnableLeak 🟢`, `brotector` `Average 0` ve `deviceandbrowserinfo.com` `22/22 false` geçer.
- **İzole test zorunluluğu**: Doğrulama ve regresyon betikleri (`voidchrome/analysis/`) yalnızca `Xvfb :99` üzerinde ve `*/voidchrome/*` ikili yoluna filtrelenmiş süreç temizliğiyle çalışır; sistemdeki `/opt/google/chrome` oturumlarına dokunmaz.

## İleri Aşama Vizyonu & Yol Haritası (Kahin Birleşik Tarayıcı Katmanı)

VoidChrome + `engine="external"` aşaması, Kahin'in iki çekirdekli gelecek mimarisinin temelidir:

- [ ] **Chrome == Firefox Birleşik Protokol Paritesi**: `external` (CDP / VoidChrome) ve `mirage` (Juggler / Camoufox-Firefox) motorlarının tek bir ortak yetenek ve eylem sözleşmesi altında birebir aynı davranışı vermesi (`kahin/the_twins/capabilities.py` + `kahin/page_state.py`).
- [ ] **MV2 / MV3 Bağımsız Eklenti Eşitliği**: CRX imza/kısıt bypass'ı (`voidchrome/patches/security.json`) ve `kahin_extension_prepare` katmanı birleştirilerek, Manifest V2 ve Manifest V3 fark etmeksizin aynı eklenti paketinin hem Chrome (VoidChrome) hem Firefox (Mirage) üzerinde ek sürtünmesiz çalışması.
- [ ] **Native Davranışsal Kinematik (Yerleşik Giriş Motoru)**: `Input.dispatchMouseEvent` / klavye / scroll olaylarının `0ms` ışınlanma veya sabit `dt` üretmeden doğrudan native/yerleşik katmanda insani hareket eğrileri, ivmelenme, mikro-sapma ve doğal zamanlama ile işlenmesi (sıfır sürtünme, sıfır harici betik bağımlılığı).
