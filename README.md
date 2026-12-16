# Kahin

Chrome DevTools Protocol'unu bilen, doğrulayan ve kontrol eden MCP server.

```bash
uv pip install kahin
# opencode/claude code'a ekle:
# "kahin": { "command": "python3", "args": ["-m", "kahin.oracle"] }
```

## Ne işe yarar?

CDP'yi (Chrome DevTools Protocol) bilirsiniz ya da bilmezsiniz. Kahin bilir.

AI modeller Chrome'un içine girip sayfa gezip kod çalıştırabilir ama CDP'yi ezbere bilmezler — hangi domain hangi komutu alır, hangi parametre zorunludur, hangi event ne zaman fırlar bilmezler. Kahin bunu onlara söyler, yanlış yapınca düzeltir, bilmiyorsa öğretir.

56 domain, 667 komut, 237 event, 609 type — Chrome 148 protokolü gömülü.

## 183 Tool · 3 Engine (`external` · `mirage` · `shadow`)

Tool'lar engine-ayrımlı kategori dosyalarında (`kahin/tools/`): paylaşılan çekirdek + Obscura + Camoufox aileleri.

| Kategori | Ne işe yarar | Tool sayısı |
|----------|-------------|-------------|
|  GRIMOIRE — CDP Bilgi | Domain/komut/event/type sorgulama, semantik arama | 7 |
|  SERAPH — Doğrulama | Komut doğrulama, typo tespiti, hata çözümleme | 3 |
|  PILOT — Browser Kontrol | Chrome başlat/durdur, gezin, tıkla, kod çalıştır, ekran görüntüsü, OCR | 9 |
|  TRAINMAN — Session | Yeni sayfa aç/kapat, session listele | 4 |
|  DEJA_VU — Debug | CDP event geçmişi, network istekleri, console mesajları | 4 |
|  PROPHECY — Pattern DB | Kullanım desenlerini öğren, sorgula, öner | 5 |
|  HEALER — Onarım (3) | Hata istatistikleri, operatör disiplini sıfırlama, canlı binary hotswap (`kahin_healer_stats`, `kahin_operator_reset`, `kahin_hotswap`) | 3 |
|  MIRAGE — Camoufox Native (112) | Juggler protokolü üstünde gerçek-zamanlı DOM stream, DOM, Reliability, Input, PageEx, Tab, Network, Storage, Emulation, Dialog/Download/Worker/WS, Upload, Screencast + Watch, Accessibility, Engine sağlığı/istatistik, Agent-native snapshot/form/state/identity/status/challenge, Stealth audit/insansı girdi/identity rotasyonu/proxy-geo, kalıntı overlay temizliği | 112 |
|  ORBIT — Long Crawler (7) | Tek Mirage browser/tab üzerinde bounded background crawl, canlı crawl event stream (`kahin_crawl_events`), sonuç cursor'ı, rate-limit backoff, challenge pause/resume, rotation ve cancel | 7 |
|  VISUALIZATION (1) | Deterministik SVG görselleştirme (`kahin_visualize_data`) | 1 |
|  WAF-COOKIE (3) | Baidu ADAS `nox_jst_v1` çerez üretimi (`kahin_waf_cookie_mint`, `kahin_waf_cookie_status`, `kahin_waf_cookie_header`) | 3 |
|  EXTENSIONS (1) | Güvenli WebExtension hazırlama ve uyumluluk raporu (`kahin_extension_prepare`) | 1 |
|  CF-CLEAR — Cloudflare (2) | Embedded challenge solver + salt-okunur clearance raporu (`kahin_cf_clear`, `kahin_cf_status`) | 2 |
|  VAULT — Bitwarden (5) | Kod güdümlü hesap girişi (`kahin_vault_login`; sıra passkey → credentials → kullanıcı) + passkey kurulum araçları | 5 |
|  BOTRIGHT — Anti-detect (12) | Engine-agnostik proxy senkronu, UA client hints, insansı imleç/klavye, görsel engelleme, yanıt cache'i, işlem katmanı, stealth bayrakları, Chrome fingerprint maskesi | 12 |
|  CAPTCHA — Solver (5) | İzole CPython 3.11 alt süreçte hCaptcha/reCAPTCHA çözümü, hedef keşfi, durum probu; ana venv'e dokunmaz | 5 |
|  OBSCURA — Ayrı kategori | Obscura'ya özel tool'lar (hazırlanıyor) | 0 |

**Toplam: 183 tool.** (Tüm araçlarda bilinmeyen parametreler `unknown_argument` ile reddedilir.)

## Bir satırda özet

CDP'yi bilmeyen AI'a Chrome'u kontrol etmeyi öğreten, yanlış yapınca düzelten, her şeyi loglayan MCP.

## Kurulum

Zorunlu: Python 3.12+ · Node.js 18+ (npm launcher için). Kahin'in varsayılan
Camoufox binary'si kurulum sırasında resmi `camoufox fetch` komutuyla hazır edilir;
Chrome/Chromium kurulumu gerekmez.

### Otomatik kurulum — tek komut

```bash
pnpm add -g @kahinmcp/kahin
```

Bu kadar. Kurulum sonrası Kahin, sistemindeki AI CLI araçlarını otomatik tespit eder ve kendini kaydeder:

**Claude Code · Claude Desktop · Cursor · Windsurf · opencode · Codex CLI · Gemini CLI · Zed · VS Code · Cline · Cline CLI · Roo Code · Kilo Code · Continue · Amazon Q · Trae · BoltAI · Antigravity · Amp · MCPorter · GitHub Copilot CLI · Goose**

Mevcut config'lerine dokunmaz, sadece `kahin` girişini ekler (merge). Zaten kayıtlıysa atlar (idempotent). Elle JSON yazmana gerek yok.

Yeni bir araç kurduysan veya kurulum kaçırdıysa:

```bash
kahin setup
```

Otomatik kurulumu devre dışı bırakmak için: `KAHIN_SKIP_AUTO_SETUP=1`

`kahin` çalışınca MCP stdio server'ı başlar. Python ortamı `~/.local/share/kahin/` altında yönetilir.

Kaynak kodunla geliştirme:

```bash
git clone https://gitlab.com/void0x14/kahin-mcp
cd kahin-mcp
uv venv && source .venv/bin/activate
uv pip install -e .
```

## Kullanım

AI modeline şunu söyle: **"Kahin MCP'sini kullan."**

Gerisini AI halleder. Ama dilersen tool'ları direkt de çağırabilirsin:

```
→ kahin_list_domains                    → 56 domain listeler
→ kahin_get_command(Page,navigate)      → parametreleri gösterir
→ kahin_validate_command(Page,navigate) → doğrular
→ kahin_browser_start(mode="keş", ephemeral_ack=true) → navigate → extract → screenshot → stop
→ kahin_error_decode(error_code=-32601) → hatayı çözümler
```

`kahin_browser_start` varsayılan olarak **external** motorunu başlatır: dışarıda
zaten çalışan bir tarayıcının CDP ucuna bağlanır (Void0x14 yamalı Chrome
bayraksız olarak `127.0.0.1:9222` yayınlar), hiçbir alt süreç başlatmaz,
fingerprint üretmez, profil yaratmaz ve `kahin_browser_stop` o tarayıcıyı
kapatmaz — yalnızca CDP oturumunu düşürür. Profil kullanıcının olduğu için
`external` yalnızca `mode="ağırbaş"` kabul eder; `keş` reddedilir.
VoidChrome yama seti (184 in-place yama), sıfır-bağımlılıklı C CDP istemcisi
(`vc`) ve kurulum detayları: [VoidChrome & `external` kılavuzu](docs/voidchrome.md) · [`voidchrome/`](voidchrome/).

`engine="mirage"` açıkça seçildiğinde Kahin kendi izole Camoufox/Firefox
tarayıcısını başlatır: fingerprint kimliği, insansı girdi, proxy/geo hizalama
ve başa baş rotasyon bu yolda yaşar. Shadow yalnızca hızlı, görsel olmayan
CDP işleri için açıkça seçilir; screenshot, mobile viewport, screencast, upload
veya accessibility isteyen bir tool, Shadow'ı Kahin içinde Camoufox'a
yükseltir. Ajanın başka bir otomasyon kütüphanesine geçmesi gerekmez.

Antidetect (BrowserForge fingerprint) varsayılan olarak **kapalıdır**
(`KAHIN_ANTIDETECT=1`): Mirage açılışı `launch_options()` çağırmaz, çocuk
sürece hiç `CAMOU_CONFIG_*` yazılmaz ve tarayıcı gerçek `navigator`/`screen`
değerlerini bildirir. Kimlik üretilmez, döndürülmez, sabitlenmez.
`KAHIN_ANTIDETECT=0` ile spoofing katmanı geri açılır.

`mode` zorunludur ve iki durum modundan biri seçilir. Her iki mod da istenildiği
gibi çalıştırılır; seçim kullanıcınındır:

- `mode="ağırbaş"` — kalıcı. Giriş, kayıtlı oturum, tekrar dönülecek iş, uzantı
  durumu ve kalıcı çerez için. Tek sabit ev; tarayıcı kapanınca hiçbir şey
  silinmez.
- `mode="keş"` — geçici, "unut beni". Tek seferlik keşif ve anonim kazıma için.
  Her açılışta yeni ve benzersiz profil; `kahin_browser_stop` profili ve içindeki
  her şeyi siler. `keş` ayrıca `ephemeral_ack=true` gerektirir.

`mode` verilmezse tarayıcı açılmaz. ASCII yazımlar `agirbas`/`kes` de kabul
edilir. Hesap otomasyonu (Bitwarden hesap havuzu) ağırbaş/keş'ten bağımsız ayrı
bir eksendir; o dalda keş de Bitwarden taşır. Ayrıntılı sözleşme:
[durum modları](docs/state-modes.md).

Bitwarden `ağırbaş` profilinde **gömülü ve pinlidir** (Camoufox'un uBlock'u
gibi): imzalı XPI sürüm ve SHA-256 ile doğrulanır, bir kez indirilip çıkarılır
ve bir kez profile kurulur. Sonraki başlatmalarda yeniden indirme, çıkarma veya
kopyalama yapılmaz; varlığı başlangıç yanıtında profil kaydından **doğrulanır**
(`present_active` / `present_disabled` / `missing`). İlk hesap girişi ve otonom
uzantı ayarları için [passkey modu kılavuzuna](docs/passkey-mode.md) bakın.

Bitwarden kurulumu bu makinede **tamamlandı**: hesap bir kez açıldı, kasa
`vaultTimeout = never` + auto-unlock anahtarı (`<uid>_user_auto`) ile kalıcı
hâle getirildi ve yeniden başlatma sonrası kasanın kendiliğinden açıldığı
canlı doğrulandı. **Bir daha giriş istenmez.**

Yalnızca yeni/temiz bir makinede gerekir (bu makinede çalıştırma):

```bash
.venv/bin/python scripts/bitwarden_ilk_kurulum.py   # hesap yoksa: tek giriş
.venv/bin/python scripts/bitwarden_kasa_ac.py       # never devredeyken tek açılış
```

İkinci adım mekaniktir: Bitwarden auto-unlock anahtarını yalnızca kasa
açılırken yazar. İkisi tamamlandığında kasa her açılışta kendiliğinden açılır.
Ayrıntı ve canlı kanıt: [durum modları §4](docs/state-modes.md).

Camoufox (Juggler native) ile:

```
→ kahin_browser_start(mode="keş", ephemeral_ack=true, engine="mirage")
→ kahin_mirage_query("#input") → kahin_mirage_type("merhaba")
→ kahin_mirage_click("#btn") → kahin_mirage_get_text("#result")
→ kahin_mirage_query("#btn", frame_id="subframe-...")   # iframe içi erişim
→ kahin_mirage_cookie_set/get/clear → kahin_mirage_storage_local_get
→ kahin_mirage_set_user_agent / set_viewport / set_geolocation
→ kahin_mirage_set_file_chooser_intercept(true)
→ (eşzamanlı) kahin_mirage_upload_files(["/abs/path"]) + kahin_mirage_click("input[type=file]")
→ kahin_mirage_screencast_start → kahin_mirage_screencast_frame (base64 JPEG)
→ kahin_mirage_accessibility_tree → kahin_engine_health → kahin_engine_stats
→ kahin_mirage_dom_start → kahin_mirage_dom_snapshot → kahin_mirage_dom_events
→ kahin_mirage_dom_action (snapshot'tan alınan canlı nodeId ile)
→ kahin_mirage_snapshot (ref'li ajan görünümü) → kahin_mirage_fill_form
→ kahin_mirage_state_save/load → kahin_identity_new/save/list/delete/report
→ kahin_agent_status (agent döngüsü özeti) → kahin_challenge_status (crawl öncesi)
→ kahin_crawl_start(seeds=[...]) → kahin_crawl_status → kahin_crawl_results(cursor=...)
→ kahin_crawl_pause/resume/stop
→ kahin_vault_login(site_url="https://...")   # passkey → credentials → kullanıcı; Mirage passkey_mode=true gerekir
```

`kahin_browser_start` tek bir Camoufox/sidecar süreci açar. İlk sayfa işlemi
aynı süreç içinde varsayılan bir sekmeyi tembel olarak oluşturur; sonraki işler
bu sekmeyi yeniden kullanır. Ayrı bir sayfa gerektiğinde yeni tarayıcı başlatmak
yerine `kahin_mirage_tab_new` ve `kahin_mirage_tab_switch` kullanın. Camoufox
aktifken `kahin_execute_cdp` ve diğer CDP araçları, eşdeğer Juggler/Mirage
çağrısına otomatik yönlendirilir ve CDP biçimli sonuç döndürür.
Makine genelinde aktif browser slot'u lock ile korunur; ikinci bağımsız MCP
süreci ikinci browser açmak yerine owner bilgisini içeren `engine_process_conflict`
döndürür. Native navigation hedefi bounded response timeout'a takılırsa Kahin
aynı browser/context içinde yalnızca hedef tab'ı yenileyebilir; başarılı recovery
`target_recovered: true` olarak raporlanır ve browser PID'si değişmez.

Uzun süreli crawl için `kahin_crawl_start` background job başlatır ve
MCP çağrısını açık tutmaz. Job aynı Camoufox browser'ı ve crawler tab'ını yeniden
kullanır; varsayılan rotation 20 başarılı sayfa veya 15 dakikadır. Her rotation
sayfa ledger'a yazıldıktan sonra gerçekleşir ve yeni BrowserForge fingerprint'i
gerçek bir Camoufox restart'ında üretilir. `kahin_crawl_results` bounded cursor
ile sonuçları parça parça verir. 429/503 için Retry-After ve capped backoff
uygulanır.

Tam liste için: [AGENTS.md](AGENTS.md). Juggler'ın ajan sözleşmesi ve gerçek-zamanlı
DOM akışı için [AI-native Juggler kılavuzuna](docs/juggler-ai-native.md) bakın.

## Proje Felsefesi

- **Tahmin yok, bilgi var.** AI tahmin etmez, Kahin'in gömülü CDP şemasına bakar.
- **Hata kabul, eğitim zorunlu.** Yanlış komut gelince düzeltir, neden yanlış olduğunu söyler.
- **Minimal bağımlılık.** Temel işlevler için 7 paket, hiçbiri ağır değil.
- **Her şey loglanır.** `kahin/logs/kahin.log` — JSON satırları, her hata kayıt altında.

## Bağımlılıklar

mcp · orjson · Levenshtein · websockets · httpx · camoufox · Pillow · pydantic · curl-cffi

## Port Uyarısı

| Port | Kimin | Kullanma |
|------|-------|----------|
| 9222 | VoidChrome / Chrome DevTools (`external` varsayılan ucu) | BAYRAKSIZ CDP |
| 9240 | Kusatma Engine | RESERVED |
| 9241 | Eski Shadow/Obscura sabit portu | Varsayılan olarak kullanılmaz |
| — | Mirage/Camoufox | TCP portu yok; Juggler stdio pipe kullanır |

Shadow/Obscura için `kahin_browser_start` port verilmeden çağrıldığında Kahin,
her child için loopback üzerinde kernel'den geçici bir port alır. Böylece aynı
makinedeki bağımsız MCP/OpenCode süreçleri birbirlerinin WebSocket'ine bağlanmaz.
Sabit port yalnızca özellikle `port=...` verildiğinde kullanılır.

## Kendi Kendini Onarma

Kahin'de hata loglama ve kendini onarma sistemi gömülüdür:

- Hatalar `kahin/logs/kahin.log` dosyasına JSON satırları halinde yazılır
- Bağlantı kopması, engine çökmesi, session kaybı gibi durumlarda otomatik kurtarma dener
- `kahin_healer_stats` ile hata istatistikleri sorgulanabilir

## Mimari

```
oracle.py               → MCP server (bootstrap: mcp instance + engine lifecycle + main)
  tools/                → 183 tool, engine-ayrımlı kategori dosyaları
    _common.py          → capability routing, _safe_cdp, _require_engine, _auto_learn
    the_twins/capabilities → motor-yetenek sözleşmesi ve Mirage yükseltme matrisi
    grimoire/seraph/prophecy/healer → CDP bilgi + doğrulama + pattern (paylaşılan)
    pilot/trainman/dejavu           → browser/session/debug (paylaşılan)
    pilot_mirage/trainman_mirage/dejavu_mirage → Camoufox DOM+Input+PageEx / Tab / Network+Console
    storage_mirage/emulation_mirage/dialog_mirage → Storage / Emulation / Dialog+Download+Worker+WS
    pilot_obscura/trainman_obscura/dejavu_obscura → Shadow için ayrılmış paket sınırları; sahte tool kaydetmez
    engine.py           → engine_health + engine_stats
    botright_tools.py   → proxy/UA/humanize/cache/action-layer/stealth/fingerprint (12)
    captcha_tools.py    → izole CPython 3.11 hCaptcha/reCAPTCHA solver köprüsü (5)
  _healer.py            → Hata yönetimi, loglama, kendini onarma
  the_source/architect  → CDP şema motoru (56 domain, 667 komut)
  the_twins/external    → External engine (bayraksız VoidChrome / dış CDP 127.0.0.1:9222)
  the_twins/shadow      → Obscura engine (gerçek Obscura binary, WebSocket CDP)
  the_twins/mirage      → Mirage engine (Zig sidecar, Juggler native pipe, stealth)
  the_twins/chassis     → Ortak engine arayüzü (abstract: call/is_alive/on_death)
  page_state.py         → Motorlar arası ortak sayfa durum modeli
  residual_self/fate    → Pattern DB (öğrenme, sorgulama, önerme)
camoufox-harness/       → Zig sidecar (Juggler protocol, vendor binary gömülü)
voidchrome/             → VoidChrome in-place binary yama seti (184 yama), analiz betikleri ve C CDP istemcisi (`agent/vc.c`)
```

---

## 🗺️ Yol Haritası

- [x] **VoidChrome & `external` motoru** — 184 in-place binary yama ([`voidchrome/`](voidchrome/)), bayraksız `127.0.0.1:9222` CDP, indirme `SIGSEGV` düzeltmesi (`security10.json`), sıfır-bağımlılıklı C CDP istemcisi (`vc`) ve `engine="external"` varsayılan akışı ([docs/voidchrome.md](docs/voidchrome.md))
- [ ] **Chrome == Firefox birleşik protokol paritesi** — VoidChrome (CDP / `external`) ile Camoufox-Firefox (Juggler / `mirage`) arasında ortak protokol/eylem eşitliği
- [ ] **MV2 / MV3 bağımsız eklenti eşitliği** — CRX imza bypass'ı + `kahin_extension_prepare` ile aynı eklentinin Manifest V2/V3 ayrımı olmadan hem Chrome hem Firefox üzerinde çalışması
- [x] **Juggler protokolü** için AI-native uçtan uca dokümantasyon, kullanım ve pratik örnekleri
- [x] **Camoufox entegrasyonu tamamlandı** — gerçek Camoufox (Zig sidecar + Juggler pipe) varsayılandır; görsel capability isteyen Shadow çağrıları Kahin içinde Mirage'a yükseltilir
- [x] **Obscura entegrasyonu tamamlandı** — gerçek Obscura binary'si (WebSocket CDP) ile çalışıyor, startup problemleri giderildi
- [ ] **SKILLS** destekleri ve konfigre edilebilir kişsiel hazır skills oluşturma özelliği
- [x] **Tek tık kurulum** — `pnpm add -g @kahinmcp/kahin`, sonra `kahin` (ilk çalıştırmada Python ortamını otomatik kurar)
- [ ] **Zero-dependency** hedefi (Go/Rust portu)
- [ ] **LSP modu** — kod içinde hata yakalama, AI'a yanlışını yüzüne vurma
- [x] **Tool sayısı 183** — Camoufox/Mirage 112 tool (DOM stream 5, DOM 10, Reliability 9, Input 10, PageEx 5, Tab 7, Network/Console 10, Storage 6, Emulation 10, Dialog/Download/Worker/WS 7, Engine 2, Upload 2, Screencast + Watch 6, Accessibility 1, Agent 11, Stealth 11) + ORBIT 7 + VAULT 5 + WAF-COOKIE 3 + CF-CLEAR 2 + BOTRIGHT 12 + CAPTCHA 5 + paylaşılan 37 çekirdek (Grimoire 7, Seraph 3, Pilot 9, Trainman 4, DejaVu 4, Prophecy 5, Healer 3, Visualization 1, Extensions 1)
- [x] **Faz 4 performans yüzeyi** — non-blocking Zig sidecar (N=20 probe: paralel duvar 56.89 → 8.71 ms, ratio 1.314 → 3.281), `kahin_engine_stats` (monotonic uptime + per-tool rollup, top_slow ≤ 10) ve identity başına bounded prewarm metadata (launch asla atlanmaz; dürüst reuse kaydı)
- [ ] **Obscura ayrı tool'ları** — CDP-yeteneklerine özel pilot_obscura/trainman_obscura/dejavu_obscura kategorilerini doldur

- [ ] **Gerçek zamanlı izleme** — AI'ın Kahin'i nasıl kullandığını canlı gör
- [ ] **Web dashboard** — tool çağrıları, hata oranları, trendler
- [ ] **MCP Ekosistemi** — üçüncü taraf MCP'lere proxy/entegrasyon
- [x] **CLI aracı** — `kahin` komutu ile hızlı sorgulama (npm launcher, `pnpm add -g @kahinmcp/kahin`)
- [ ] **Pasif tarama** — arka planda CDP event'lerini izle, değişiklik olunca bildir
- [ ] **Dokümantasyon sitesi** — kapsamlı kullanım kılavuzu

- [ ] **CDP derleyici** — yeni Chrome sürümlerini otomatik tanıyıp şemayı güncelle
- [ ] **Plugin sistemi** — herkes kendi CDP tool'unu yazıp ekleyebilir
- [ ] **All-in-one MCP** — sadece CDP değil, browser kontrolünün tek adresi
- [ ] **AI davranış analizi** — hangi tool ne sıklıkta kullanılmış, hata trendleri
- [ ] **Paylaşımlı oturum** — ekibin MCP'sini tek merkezden yönet
- [ ] **İleri kendini onarma** — öngörülü hata önleme, otomatik düzeltme

---

## Geliştirme

```bash
uv run python -c "import kahin.oracle; from kahin._mcp import mcp; print(len(mcp._tool_manager._tools))"  # kayıtlı tool sayısı
uv run python -m kahin.oracle # manuel başlatma
```
