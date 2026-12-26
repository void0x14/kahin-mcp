# VoidChrome & `external` Motoru

VoidChrome, Kahin MCP'nin varsayılan `engine="external"` motoru için hazırlanmış,
**bayraksız dinamik CDP** (bayraksız `127.0.0.1:9222`, `--remote-debugging-port=N` ile sınırsız paralel port) yayınlayan sürüm-farkındalı in-place yamalı Chrome (`150.0.7871.114` & `157.0.8103.38`)
çalışma ortamıdır. Kaynak yama setleri, GPU/WebGL sanallaştırma motoru ve sıfır-bağımlılıklı C CDP
istemcisi (`vc`) bu repoda [`voidchrome/`](../voidchrome/) altında tutulur.

## Ne Getirir?

| Bileşen | Yol | Görev |
|---|---|---|
| **Sürüm-farkındalı in-place binary yamaları** | [`voidchrome/patches/`](../voidchrome/patches/) (`157.0.8103.38`), [`voidchrome/patches/150.0.7871.114/`](../voidchrome/patches/150.0.7871.114/) (`150.0.7871.114`, 50 yama) | Bayraksız `127.0.0.1:9222` + dinamik `--remote-debugging-port=N` + `DevToolsActivePort`, sandbox iptali, sertifika/SafeBrowsing/CRX imza bypass, otomatik güncelleme kapatma, `Void0x14 OS X` rebrand (Google Sync `client` etiketi korunur), `stealth.json` (bayrak yutma + V8 `Error` `stack`/`name`/`message` + non-string console nesne atlama + `setMaxCallStackSizeToCapture` `ret`). Her makine kendi yerel Chrome sürümünü ve yerel BoringSSL TLS el sıkışmasını korur. |
| **Canlı Hot-Patcher (0 yeniden başlatma)** | [`voidchrome/hotpatch.py`](../voidchrome/hotpatch.py) | Hedef ikilinin ELF `.rodata` sürümünü otomatik algılar; diskteki `/opt/google/chrome/chrome` ikilisini ve eşleşen açık Chrome süreçlerinin belleğini (`/proc/<pid>/mem` + `SIGSTOP`/`SIGCONT`) kapatıp açmadan `apply` / `revert` / `status` ile günceller. |
| **Sanal Ekran GPU & Profil Yöneticisi** | [`voidchrome/gpu/voidgpu.py`](../voidchrome/gpu/voidgpu.py), [`libvoidgpu.c`](../voidchrome/gpu/libvoidgpu.c), [`profiles.json`](../voidchrome/gpu/profiles.json), [`google-chrome-wrapper.sh`](../voidchrome/gpu/google-chrome-wrapper.sh) | Varsayılan `weston-x11` (gerçek `/dev/dri/renderD128` donanım GPU + X11 core pointer `anyPointer: fine`) ve sıfır-bayrak `Xvfb` otomatik düşüşü üzerinde **3.203 TechPowerUp GPU** veritabanından 25+ WebGL1/WebGL2 donanım limitini (`glGetString`, `glGetIntegerv`, `glGetInteger64v`, `glGetFloatv`, `glReadPixels`) tutarlı biçimde uygular; `--disable-gpu-process-crash-limit` ile sınırsız canlı `voidgpu switch` destekler ve Chrome 150 harici `libEGL.so`/`libGLESv2.so` ile çakışmaz. |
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
- **`stealth.json` (8 yama, 30 bayt)**: `--enable-automation` (`0x2801990`) ve `AutomationControlled` (`0x30d6334`) bayraklarını sessizce yutar (`navigator.webdriver=false`); `v8_inspector::descriptionForError` (`0x94ba250` `name`, `0x94ba371` `stack`, `0x94ba4d8` `message`), `V8ConsoleMessage::reportToFrontend` (`0x41db8da` non-string arg0 nesne sarmalama atlama + `0x41db96a` `generatePreview=0`) ve `V8Debugger::setMaxCallStackSizeToCapture` (`0x5c9fa30` `ret`) ile `Runtime.consoleAPICalled` normal akmaya devam ederken `Runtime.enable` aktif durumda `pixelscan.net/bot-check` `CDP: Clear (detected: [])`, `bot-detector.rebrowser.net` **`18/18 🟢`** (`0` sarı/`0` kırmızı), `brotector` `Average 0` ve `deviceandbrowserinfo.com` `22/22 false` geçer.
- **Bağlam yıkımı tuzağı (yama setinden bağımsız)**: Chrome `150.0.7871.114` — yamalı VoidChrome **ve** tüm yamaları geri alınmış upstream ikili — hâlâ canlı bir *sayfa* hedefine sahip tarayıcı bağlamını `Target.disposeBrowserContext` ile yok ederken tarayıcı ana iş parçacığında `SIGSEGV` veriyor. Çekirdek dökümü: `chrome+0xf7811d6` (`cmpq $0x0,0x58(%rdi)`), `rdi=0xefefefefefefefef` (serbest bırakılmış PartitionAlloc dilimi), çağıran `chrome+0xa437bc0` bir yıkıcı ve `this+0x638` çoktan serbest bırakılmış. Ölçüm: hedef açıkken dispose **4/4 çöküş**; hedefler kapatılıp kaybolmaları beklendiğinde **6/6 temiz**; bağlam boşken dispose temiz; `closeTarget` (dispose'suz) temiz. Tetikleyici uzantı yüklü gerçek profil (`--disable-extensions` ile 4/4 temiz, taze profilde temiz); `service_worker` hedefleri kapatılamaz ve yıkımı bloke etmez. Bu yüzden `kahin/the_twins/external.py` bağlam yıkımını iki adıma çevirir ve takılı hedef kalırsa tarayıcıyı öldürmek yerine açık hata döner.
- **İzole test zorunluluğu**: Doğrulama ve regresyon betikleri (`voidchrome/analysis/`) yalnızca `Xvfb :99` üzerinde ve `*/voidchrome/*` ikili yoluna filtrelenmiş süreç temizliğiyle çalışır; sistemdeki `/opt/google/chrome` oturumlarına dokunmaz.

## İleri Aşama Vizyonu & Yol Haritası (Kahin Birleşik Tarayıcı Katmanı)

VoidChrome + `engine="external"` aşaması, Kahin'in iki çekirdekli gelecek mimarisinin temelidir:

- [ ] **Chrome == Firefox Birleşik Protokol Paritesi**: `external` (CDP / VoidChrome) ve `mirage` (Juggler / Camoufox-Firefox) motorlarının tek bir ortak yetenek ve eylem sözleşmesi altında birebir aynı davranışı vermesi (`kahin/the_twins/capabilities.py` + `kahin/page_state.py`).
- [ ] **MV2 / MV3 Bağımsız Eklenti Eşitliği**: CRX imza/kısıt bypass'ı (`voidchrome/patches/security.json`) ve `kahin_extension_prepare` katmanı birleştirilerek, Manifest V2 ve Manifest V3 fark etmeksizin aynı eklenti paketinin hem Chrome (VoidChrome) hem Firefox (Mirage) üzerinde ek sürtünmesiz çalışması.
- [ ] **Native Davranışsal Kinematik (Yerleşik Giriş Motoru)**: `Input.dispatchMouseEvent` / klavye / scroll olaylarının `0ms` ışınlanma veya sabit `dt` üretmeden doğrudan native/yerleşik katmanda insani hareket eğrileri, ivmelenme, mikro-sapma ve doğal zamanlama ile işlenmesi (sıfır sürtünme, sıfır harici betik bağımlılığı).

## `--agent` Argümanı (Native Tek-Profil Ajan Modu)

`--agent`, VoidChrome'u insan oturumundan tasarımsal/native olarak ayrı bir süreç, ayrı veri kökü ve ayrı kontrol portunda çalıştıran komut satırı argümanıdır. Sandbox veya sonradan eklenmiş bir izolasyon yaması değildir; Chromium'un veri kökü, tek-örnek kilidi, CDP portu ve profil yönetimi doğrudan `--agent` bayrağına göre ayrışır.

| Özellik | Normal (İnsan Modu) | `--agent` (Ajan Modu) |
|---|---|---|
| Veri kökü (`DIR_USER_DATA`) | `~/.config/google-chrome` | `~/.config/google-chrome-agent` |
| İzin verilen profil | Kullanıcının tüm profilleri | Yalnızca `amelelerin-profili-agent` (`Profile 23`) |
| Diğer profillere erişim | Normal | Tasarımsal olarak yok (`Local State` ve `ProfileAttributesStorage` içinde bulunmaz; `--user-data-dir`, `HOME`, `XDG_CONFIG_HOME`, `CHROME_USER_DATA_DIR`, `--profile-directory` geçersiz kılınır) |
| Profil CRUD & seçici | Açık | Kapalı: yeni profil oluşturma, silme, ad/avatar değiştirme ve `chrome://profile-picker` native olarak devre dışı |
| `/json/who/*` kontrol ucu | Tüm profillerde tam yetki | `list` yalnız `amelelerin-profili-agent` döner; `open` yalnız onu kabul eder; `create`, `delete`, `rename`, `update`, `picker` `403 agent_mode_locked` döner |
| `file://` insan profili erişimi | Normal | `FileURLLoaderFactory` içindeki 4 `FileURLToFilePath` çağrısı normalize + `O_PATH`/`/proc/self/fd` symlink çözümünden sonra `~/.config/google-chrome` altına inen yolları `net::ERR_INVALID_URL` ile keser; `~/.config/google-chrome-agent` erişimi açık kalır |
| CDP portu | Varsayılan `9222` (`--remote-debugging-port=N` destekli) | Sabit `9333` (`--remote-debugging-port=9222` dahil ezilir) |
| `SingletonLock` / `DevToolsActivePort` / `Crash Reports` | `~/.config/google-chrome/` altında | `~/.config/google-chrome-agent/` altında |
| Süreç adı (`comm`) | `chrome` | `void-agent` (`PR_SET_NAME`; wrapper `argv[0]` değerini `"$0"` korur) |
| Kapat / yeniden aç etkisi | Yalnız insan Chrome'u etkilenir | Yalnız ajanın `void-agent` süreci etkilenir; insanın `9222` / `chrome` oturumu kapanmaz |

### Bileşenler ve Yönetim (`AGENTM01`)

- Kaynak ve bağlayıcı: [`voidchrome/agent_mode/agent_native.cc`](../voidchrome/agent_mode/agent_native.cc), [`agent_trampoline.S`](../voidchrome/agent_mode/agent_trampoline.S), [`agent_link.py`](../voidchrome/agent_mode/agent_link.py) (`RX=0x11220000`, `RW=0x11230000`, 14 hook; `WHOUSE02` sonrası zincirlenir).
- Durum / geri alma / uygulama:
  ```bash
  sudo python3 voidchrome/agent_mode/agent_link.py status --binary /opt/google/chrome/chrome
  sudo python3 voidchrome/agent_mode/agent_link.py revert --binary /opt/google/chrome/chrome
  sudo python3 voidchrome/agent_mode/agent_link.py apply  --binary /opt/google/chrome/chrome
  ```
- `who_link.py`, `apply`/`revert` sırasında `AGENTM01` modülünü otomatik geri alıp yeniden takar.
- `hotpatch.py --disk-only status all` çalıştırıldığında `AGENTM01` aktifken `0x05270090`, `0x05270140` ve `0x05271811` için `mismatch: 3` görünür; `agent_link.py revert` sonrası `0` olur.

### Kullanım

```bash
# Ajan tarayıcısını başlat (insan Chrome'u 9222'de çalışmaya devam eder)
/opt/google/chrome/google-chrome --agent
# veya wrapper'sız doğrudan:
/opt/google/chrome/chrome --agent

# Ajan CDP ucu (insan 9222'den bağımsız)
curl -s http://127.0.0.1:9333/json/version
curl -s http://127.0.0.1:9333/json/who/list
```

### Tasarım Sınırı (Şeffaf Not)

- Bu özellik **VoidChrome binary/uygulama katmanında** tasarımsal ayrım sağlar: ajan tarayıcısı içinden (`ProfileManager`, CDP, `/json/who/*`, `chrome://profile-picker`, `file://`, `--user-data-dir`, `--profile-directory`, `HOME`/`XDG`) insan profillerine erişilemez, okunamaz veya müdahale edilemez.
- Aynı Linux kullanıcısı (`void0x14`) altında keyfi kabuk komutu çalıştıran bir süreç işletim sistemi düzeyinde aynı UID'ye sahip diğer dosya ve PID'lere erişebilir (ör. `ps`, `kill`, doğrudan diskten dosya okuma); OS düzeyi mutlak ayrım ayrı Linux UID hesabı gerektirir.
