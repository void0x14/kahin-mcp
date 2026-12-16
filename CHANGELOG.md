# Changelog

## Unreleased

- feat(captcha): hCaptcha + reCAPTCHA çözümü 5 MCP aracı olarak eklendi (`kahin_captcha_detect/targets/hcaptcha/recaptcha/status`) — çözücü ayrı CPython 3.11 venv'inde (`~/.local/share/kahin/captcha-venv`) alt süreç olarak çalışır, ana Camoufox venv'ine dokunmaz; Playwright `connect_over_cdp("http://127.0.0.1:9222")` ile kullanıcının açık VoidChrome oturumuna bağlanır ve `browser.close()` yalnız CDP bağlantısını düşürür. Canlı ölçüm (MCP araçları üzerinden): hCaptcha 36 karakter token **9.51 s** (önceki koşu 16.3 s), reCAPTCHA 2574 karakter token **25.69 s** (önceki koşu 19.8 s); geçerli demo sayfalarında hCaptcha 2/2, reCAPTCHA 2/2. Token enjeksiyonu: hCaptcha `{fields:2, callback:"onSuccess", callback_called:true}`, reCAPTCHA `{fields:1}`. Geetest port edilmedi: upstream `solve_geetest` `NotImplementedError` atıyor, `geetest.torchscript` 0 bayt.
- feat(botright): Chrome fingerprint maskeleme eklendi (`kahin_fingerprint_mask`) — `chrome-fingerprints==1.1` verisinden `External` motorunda tam CDP emülasyonu, `Mirage` motorunda JS override; `kahin_fingerprint_report` + `fingerprint_summary/ua_override/align_version` yardımcıları. Canlı prob: `about:blank` üzerinde 15/15 alan eşleşti, UA/client hints `Chrome/150.0.7871.114` ile hizalandı. Botright yüzeyi 12 araç, MCP toplamı **183**.
- chore(test-infra): proje kuralı gereği tüm test altyapısı kaldırıldı — `tests/`, `camoufox-harness/tests/` (pytest conftest + protokol uyum testi), Zig `tests.zig` ve `zig build test` adımı silindi; `pyproject.toml`'dan `[tool.ruff]` ve `pytest-asyncio` dev grubu, `.gitignore`'dan `.pytest_cache/`, CI/script'lerden pytest çağrıları çıkarıldı. `real-e2e.sh` artık sidecar'ı derleyip gerçek Camoufox runtime'ını başlatıyor ve kayıtlı araç sayısını doğruluyor. Perf benchmark kaynakları `camoufox-harness/perf/` ve `camoufox-harness/core/perf/` altına taşındı (test değil, ölçüm aracı).

- fix(external): Chrome 150 bağlam yıkımı çökmesi kökten kapatıldı — `Target.disposeBrowserContext` / `Browser.removeBrowserContext` artık bağlamın **sayfa** hedeflerini kapatıp bağlamdan düşmelerini bekledikten sonra yok ediyor. Ölçülen hata: canlı sayfa hedefi varken dispose tarayıcı ana iş parçacığında `SIGSEGV` (çekirdek dökümü `chrome+0xf7811d6`, `rdi=0xefefefefefefefef` — serbest bırakılmış `WebContents`); yamalı VoidChrome 150.0.7871.114 ve **tüm yamaları geri alınmış upstream ikili** aynı şekilde çöküyor, yani hata yama setinden değil. Ölçüm: hedef açıkken dispose 4/4 çöküş, kapat+bekle sonrası dispose 6/6 temiz, boş bağlamda dispose temiz; `service_worker` hedefleri kapatılamaz ve yıkımı bloke etmez. Takılı hedef kalırsa motor tarayıcıyı öldürmek yerine `refusing to dispose` ile açık hata döner. Aynı seam'de: `Browser`/`Schema`/`SystemInfo`/`Target` komutları artık oturumsuz yollanıyor — önceden `Target.createBrowserContext` bir sayfa oturumuna gidip `-32000 Not allowed` alıyordu, yani izole bağlam kahin üzerinden hiç açılamıyordu. Doğrulama: gerçek Chrome + gerçek profil üzerinde `External` motoruyla 5/5 döngü ayakta (guard kapalı kontrol aynı senaryoda transport'u düşürüyor)
-- feat(engine): patch'li Camoufox artık `$KAHIN_HOME/engines` altında — yamalar `patches/camoufox/` altında kayıt olarak durur (0001 Juggler frame child, 0002 nested OOPIF tıklama, 0003 per-context timezone, 0004 gentoo Rust vendor). `mirage._camoufox_bin()` env'den sonra `engines/current`'ı, sonra sürüm dizinlerini, en son Camoufox cache'ini dener; `launch_options`'a `executable_path` + `version.json`'dan `ff_version` verilir. Güncelleme akışı dayatılmaz: `camoufox fetch` yalnız cache'e yazar, `engines/current` veya `KAHIN_CAMOUFOX_BIN` ile hangi motorun kullanılacağı seçilir. Doğrulama: beta.31 `BuildID=20260928220336`, canlı `navigator.buildID`, gerçek e2e ve `tests/test_engine_resolver.py` geçti

- feat(waf): Baidu ADAS `nox_jst_v1` çerezini tarayıcısız üretme (P0-1) — `kahin/addons/nox/noxhost.c` QuickJS host'u WAF'ın kendi `nox_*.js` paketini `shim.js` (6 KB DOM yüzeyi) üzerinde çalıştırıp çerezi basıyor; `kahin/waf_cookie.py` script'leri challenge HTML'inden keşfedip `~/.cache/kahin/nox/` altında saklıyor, `kahin_waf_cookie_mint/status/header` araçları (162 → 165) sonucu `$KAHIN_HOME/nox/<origin>.cookie` dosyasına yazıyor. Ölçülen: peak RSS **10.3-11.4 MB** (tek hane), çerez başına **~9 ms**, tek süreçte 10/10 benzersiz (spawn yok), canlı doğrulama `https://gitee.com/explore/all` → **200** (124-126 KB). Gerçek tarayıcı gerekmiyor: nox paketi yalnız `window.resetNoxJstV1()` + yazılabilir `document.cookie` istiyor. TTL canlı ölçüldü (son geçerli 1653 s, ilk 405 1806 s) → yenileme `__noxExpire × 0.66` (30 → 1188 s); script URL'leri hardcode edilemez (yol öneki dağıtıma göre üretiliyor) ve yalnız origin altından gelen JS yüklenir. `bin/setup.mjs` QuickJS'i indirip host'u derler, cmake/cc yoksa nox kapalı kalır ve WAF'sız siteler etkilenmez

- fix(mirage): komut timeout'u artık sebep döner (P0-1) — `MirageCommandTimeout.diagnosis.cause` ∈ `pending_js_dialog` / `webauthn_pending` / `page_busy` (`awaited_promise_pending`, `main_thread_blocked`, `slow_command`) / `dead_pipe`; teşhis yalnızca sınırlı problardır (`Browser.getInfo`, `Runtime.evaluate "0"`, pencere envanteri), takılan komutu yeniden denemez. Araç yanıtları `code: command_stalled` + `cause` + `hint`. Healer artık yalnızca `dead_pipe`'ta motoru yeniden başlatır; canlı motorda sınıflanmamış "timeout" dizgesi de restart tetiklemez (kanıt: `kahin.log` 2026-10-02 08:09/08:11 — iki `Page.captureScreenshot` takılması `RESTART_ENGINE` ile oturumu öldürmüştü)
- feat(inventory): tek pencere envanteri (P0-2) — `kahin/window_inventory.py` Juggler sekmelerini, Marionette pencerelerini (Bitwarden popup/FIDO2 popout dahil) ve açık JS/native dialogları tek listede birleştirir; `kahin_agent_status` `windows` + `windowSummary` (`fido2Popout`, `webauthnPending`, `jsDialogs`) döndürür ve dialog'lu sekmede evaluate denemez. `kahin_vault_login`'in `/fido2` taraması aynı `marionette_windows` tarayıcısını kullanır. Tüm Marionette kullanımı tek kilitten (`MARIONETTE_LOCK`) geçer; durum sorgusu meşgul kilidi beklemez, `busy` + sahibini raporlar
- fix(vault): FIDO2 popout açıkken kurulum sekmesi açılamıyordu — Marionette oturumu odaklı popup'tan başlıyor ve `WebDriver:NewWindow(type="tab")` orada hiç cevap vermiyordu ("Connection timed out after 3.0s", canlı yeniden üretildi). `kahin_vault_login` tam passkey anında `vault_login_unavailable` dönüyordu (4× tekrarın kaynağı). Sekme artık normal pencereden açılır (`_tab_host_handle`); düzeltme olmadan başarısız olan regresyon testi eklendi
- feat(vault): login-once kontratı (P1-1) — terminal eyleme (passkey seçildi / autofill tetiklendi) ulaşmış site için sonraki çağrı `no-op: unlocked since <ts>` + önceki sonuç döner (`force=true` yalnızca site çıkış yaptıysa). `auto`/`no_popout` sözlüğü tek okunur `outcome` alanına indi (`no_fido2_popout: site henüz passkey istemedi …`) + `next`. `kahin_passkey_setup_open` kasa açık okunmuşsa `no-op: unlocked since <ts>, setup-only tool`
- feat(vault): FIDO2 enjeksiyon self-check (P2-1) — passkey seçilmeden önce site sekmesinde `navigator.credentials.get`'in Bitwarden'ın fonksiyonu olduğu canlı test edilir; değilse `fido2 not injected on <origin>` (`code: fido2_not_injected`)
- feat(harness): MCP sınırında operatör disiplini (P1-2) — (a) aynı araç+argüman 2 başarısızlık → `harness_repeat_refused`, (b) ardışık 3 takılma → durum dökümü + `harness_halted`, (c) sayfa-kilidiyle takılan yol restart sonrası `harness_same_path_after_restart`, (d) gözlemsiz 4 tıklama → `harness_observation_required`. Yeni araç `kahin_operator_reset(reason)` (161 → 162); düzleşmiş hata yanıtlarına motorun son teşhisi geri eklenir
- fix(mirage): non-blocking dialog handling (P2-2) — dialog'lu sekmeye giden komut ~1.5 sn (`_DIALOG_BLOCK_GRACE`) sonra `pending_js_dialog` + dialogId ile döner; cevap bekleyen her komut dialog açılışıyla anında uyanır. Canlı ölçüm: `alert()` açan evaluate 30 sn yerine 1.55 sn; `Browser.*`, `Page.handleDialog` ve diğer sekmeler etkilenmez
- fix(passkey): `kahin_passkey_setup_status` "not_open" iken açık Bitwarden pencerelerinin rotalarını (`/fido2` …) döndürür (P3)
- docs: AGENTS.md/README tool envanteri 162'ye senkronlandı (`kahin_operator_reset`, belgelenmemiş `kahin_mirage_clear_overlays` dahil; Mirage 112, Healer 2); takılma teşhisi sözleşmesi `docs/juggler-ai-native.md` §3.8, popout notu `docs/passkey-mode.md`
- fix(sidecar): screenshot aşaması 0 (ana frame henüz yokken) artık görev süresinde başarısız olur. Önceki kod `if (main_frame_id == null) return;` ile görevi sonsuza kadar `inflight`'ta tutuyordu; süre dolunca `nextPollTimeoutMs` 0 dönüp ana döngü `poll(0)` ile **%100 CPU'da** dönüyor ve istemciye hiç cevap verilmiyordu (istemci timeout → MCP "failed/disabled"). Yeni Zig testi: `router: screenshot with no main frame fails at its deadline (no busy-spin)`; düzeltme geri alınınca test başarısız
- fix(sidecar): tarayıcı artık sidecar ile **birlikte ölür** — çocuk sürece `PR_SET_PDEATHSIG=SIGKILL` eklendi (`camoufox-harness/core/src/transport/pipe.zig`). Önce sidecar SIGKILL ile öldüğünde (OOM/çökme/istemci timeout) Camoufox **öksüz** kalıp kalıcı profilin kilidini tutuyordu; sonraki `browser_start` `Browser.enable` el sıkışmasında `error: BrowserClosed` ile ölüyordu (loglardaki `BrowserClosed`/`ChildSignaled`). Gerçek sidecar SIGKILL ile doğrulandı (tarayıcı 5 sn içinde öldü); yeni Zig testi `spawned child dies when its spawner dies (PR_SET_PDEATHSIG)`, `prctl` kaldırılınca başarısız
- fix(mirage): `Mirage.stop()` artık cevap okuyucusunu sidecar gitmeden iptal etmiyor; okuyucu `self._process` yerine **yakaladığı yerel akıştan** okur (`_start_reader`). Böylece `stop()` `self._process = None` yapsa da stdout gerçek EOF'a kadar boşaltılır ve büyük bir son cevap 64 KiB boruyu tıkayıp sidecar'ı kilitleyemez. Yeni test: `test_reader_drains_after_process_reference_cleared` (eski kodla `reader_error:AttributeError` ile başarısız)
- fix(mirage): `_SIDECAR_SHUTDOWN_TIMEOUT` 12.0 → 6.0 — PDEATHSIG öksüzlüğü kökten engellediği için bu değer artık **gecikme** sınırı; 6 sn + 1 sn okuyucu boşaltma + 2 sn reap = 9 sn, dış 15 sn bütçesinin (`_ENGINE_STOP_TIMEOUT`/`_MIRAGE_STOP_TIMEOUT`) altında kalır
- fix(dom_stream): `_DOM_STREAM_STATE` sınırlandı (`_MAX_DOM_STREAM_SESSIONS = 64`) — her sekme yeni Juggler session id'si ürettiği ve id'ler yeniden kullanılmadığı için harita uzun ömürlü MCP sürecinde sınırsız büyüyordu. Yeni test: `tests/test_dom_stream_state.py`
- chore(sidecar): binary yeniden derlenip `camoufox-harness/vendor/bin/kahin-sidecar` yenilendi (Zig 0.16.0, `-O ReleaseSafe`). Doğrulama: `zig build test` **204/204**, Python `pytest` (e2e hariç) **320 passed**, uçtan uca smoke (aç→gez→ekran görüntüsü→kapat) temiz ve öksüz tarayıcı yok. Üç bağımsız denetim turu sonucu **PASS**
- fix(guard): olumsuzlama artık hesaba katılıyor — kalıcılık ifadesinden hemen önce `no`/`not`/`without`/`never`/`yok`/`değil`/`gerekmiyor` varsa o ifade sinyal sayılmaz. Canlı doğrulandı: `"no session needed"` + `keş` → **izin**; `"hesabıma gir, paneli aç"` + `keş` → **engel**. (Önceki davranış `keş`'i gereksiz yere engelliyordu.)
- fix(guard): `AGIRBAS`/`KES` ASCII büyük harf yazımları normalleşmiyordu — Türkçe katlama ASCII `I`'yı noktasız `ı`'ya çevirdiği için mod "bilinmeyen" sayılıp **fail-open** geçiyordu. Artık iki katlama deneniyor; canlı doğrulandı (`AGIRBAS → ağırbaş`, `KES → keş`). Bağımsız denetim bulgusu
- fix(vault): `resolve_login`/`fill_credentials` non-string girdide istisna atıyordu (`urlsplit(123)`); boş `site_url` ise `indexOf("") === 0` yüzünden her sekmeye eşleşip rastgele bir sekme için karar döndürüyordu. İkisi de artık yapısal `unavailable` (`invalid_site_url`)
- feat(vault): per-origin passkey tespiti **canlı kanıtlı** — `resolve_login` gerçek bir passkey öğesi için `{"method":"passkey","count":1}` döner; 3 ardışık çağrıda aynı, sonraki çağrıyı bozmuyor, ve `resolve_login` sıfır autofill gönderimi yapar (pozitif kontrol: `fill_credentials` tam bir `collectPageDetails` yayar). Arama filtresi `finally` ile geri alınır (kalıcı filtre sonraki tüm çağrıları `unavailable` yapıyordu). Detay işareti güvenilmez `item-details-list` yerine `login-*` işaretleri
- feat(guard): mod koruması **canlı kanıtlandı**. OpenCode yeniden başlatıldıktan sonra `tool.execute.before`'ın MCP araçları için de tetiklendiği ölçüldü (üçüncü taraf aksi iddiası çürütüldü). `mode="keş"` + kalıcılık gerektiren oturum metni **engellendi** (R3, kanıt tokenı `oturum`) ve ajan doğru moda yönlendirildi; `mode` verilmediğinde izin verilip Kahin `mode_required` döndü; `mode="ağırbaş"` izin verilip tarayıcı başladı. Çift yükleme giderildi: sürüm kontrolündeki kaynak `scripts/opencode-plugin/` altına alındı, repo `.opencode/plugins/` boş bırakıldı (proje autoload'u ile global yükleme çakışıyordu). Sözleşme: `docs/state-modes.md` §5.1–5.2
- feat(vault): `kahin_vault_login` eklendi — site girişini Bitwarden kasasından **kod güdümlü** çözer; sıra sabittir ve ajan seçmez: passkey → credentials → kullanıcı (docs/state-modes.md §2.4). Araç yalnızca çözülen yöntemi, yapılan eylemi ve durumunu döndürür; kimlik bilgisi bu sınırı geçmez. Mirage motoru `passkey_mode=true` ile açılmış olmalı, araç kendisi tarayıcı başlatmaz (kaynak: `kahin/tools/vault_login_mirage.py`)
- docs: `AGENTS.md`/`README.md` tool envanteri 160'a senkronlandı — `kahin_vault_login` ve Bitwarden/Vault yüzeyi listeye eklendi, durum modu kuralı (`mode` zorunlu, `ağırbaş`/`keş`) öne çıkarıldı, Mirage sayımı 106 → 111
- feat(vault): Bitwarden kilit/timeout kökten kapatıldı ve **canlı kanıtlandı**. `configure_vault_timeout_root` uzantı popup'ından `user_<uid>_vaultTimeoutSettings_vaultTimeout="never"` + `vaultTimeoutAction="lock"` yazar ve geri okuyup doğrular; `passkey_setup_finish` önce bu yolu dener, olmaza arayüze düşer (`method: storage_root|ui`). Kanıtlanan tuzak: `never` tek başına yetmez — Bitwarden auto-unlock anahtarını (`<uid>_user_auto`) yalnızca kasa açılırken yazar, yoksa yeniden başlatmada kasa `#/lock` olur (sahibin daha önce kaybettiği oturumun kök nedeni buydu). Doğru sıra: giriş → `never` yaz → `never` devredeyken bir kez aç. Sonuç (canlı, yeniden başlatma sonrası): `never: true`, `user_auto` diskte, popup `#/tabs/vault`, kilitli değil. Otonom betikler: `scripts/bitwarden_ilk_kurulum.py`, `scripts/bitwarden_kasa_ac.py`
- fix(vault): erişilemeyen uzantı deposu artık "hesap yok" sayılmaz — nesne dönmeyen okuma `unavailable` olur (yanlış negatifi engeller). Canlı ölçüm: Marionette sandbox'ında `window.browser`/`window.chrome` Xray ile gizli, gerçek API `window.wrappedJSObject.browser` üzerinden erişilebilir
- feat(state): `kahin_browser_start` artık `mode` zorunlu kılar — `ağırbaş` (kalıcı) ve `keş` (geçici/unut beni). İki mod da istenildiği gibi çalıştırılır; seçim kullanıcınındır, sistem dayatmaz. `mode` verilmezse tarayıcı açılmaz (`mode_required`); `keş` yalnızca `ephemeral_ack=true` ile açılır (`ephemeral_ack_required`). `keş` her açılışta yeni ve benzersiz profil kullanır, `kahin_browser_stop` o profili ve içindeki her şeyi siler; `ağırbaş` tek ve sabit evdir (`$KAHIN_HOME/agirbas/profile`), kapanışta hiçbir şey silinmez. Eski `$KAHIN_HOME/profile` tek seferlik atomik taşımayla `agirbas/profile`'e alınır (mevcut uBlock/Bitwarden verisi korunur). ASCII yazımlar `agirbas`/`kes` de kabul edilir. Özetlerde `state_mode` döner. Sözleşme: `docs/state-modes.md`
- feat(bitwarden): Bitwarden `ağırbaş` profilinde gömülü ve pinli — imzalı XPI SHA-256/sürüm/Gecko kimliğiyle doğrulanır, `$KAHIN_HOME/addons/bitwarden/` altında bir kez indirilip çıkarılır ve profile idempotent kurulur. Sonraki başlatmalarda yeniden indirme/çıkarma/kopyalama yapılmaz (kanıt: ikinci `ağırbaş` başlatmasında XPI mtime değişmedi). Varlık iddia edilmez, profil kaydından doğrulanır: başlangıç yanıtı `present_active` / `present_disabled` / `present_pending_first_run` / `missing` / `unavailable` döner. `passkey_mode` artık yalnızca tek seferlik kurulum UI'ı için Marionette'i açar
- fix(state): geçici profil sızıntısı kapatıldı — `keş` durdurulunca profil silinir, ayrıca başlangıçta artık kalan `kahin-kes-*`/`kahin-fp-*` dizinleri süpürülür (39 artık dizin temizlendi)
- fix(crawler): sabit durum modu kaldırıldı; crawler modu işe göre motordan devralır (`job.launch_mode`), `keş` rotasyonunda `ephemeral_ack` geçer
- docs: `docs/state-modes.md` eklendi (durum modları, ayrı otomasyon ekseni, hesap çözümleme sırası passkey→credentials→kullanıcı, ajan yüzey minimizasyonu, Türkçe adlandırma politikası); README/AGENTS.md güncellendi

- fix(sidecar): `Runtime.evaluate` artık gelen `executionContextId`'yi onurlandırır — `EvalFlow`'a pin'li context eklendi (`camoufox-harness/core/driver.zig`), `startEvaluate` id'yi flow'a işler (`camoufox-harness/core/ipc_main.zig`); frame-scoped evaluate main frame'e sessizce düşmez, pin'li id listede yoksa istek bekler/başarısız olur, başka frame'e kaymaz. Yeni Zig unit testi (`router: Runtime.evaluate honors an explicit executionContextId`); sidecar yeniden derlenip `camoufox-harness/vendor/bin/kahin-sidecar` yenilendi (önceki binary `/tmp/opencode/xframe-fix/kahin-sidecar.before` olarak yedeklendi). Python tarafındaki geçici `Runtime.callFunction` rotası kaldırıldı — frame eval yine `Runtime.evaluate` + executionContextId üzerinden gider
- fix(frames): cross-origin/closed-shadow iframe erişimi üç kök nedenle açıldı — (1) launch policy artık `fission.autostart=false` (Camoufox'un `camoufox.cfg` default'u her iframe'i süreç-dışı yapıyordu; Juggler subframe'lere in-process window/context açamıyordu), (2) policy `config.forceScopeAccess=true` ile her frame'in default world'ü system-principal master sandbox'a bağlandı (shadowRootUnl + cross-origin `contentDocument` evaluate'ten okunur), (3) bkz. yukarıdaki sidecar düzeltmesi. `kahin_mirage_eval` (expression + frame_id) tool'u eklendi; kabul testi: kapalı shadow + sandbox'lı cross-origin iframe içindeki checkbox için `{frameFound, frameId, iframeRect, checkboxRect, absoluteCenter}` döner ve koordinat tıklaması checkbox'ı çevirir (tests/test_e2e_xframe_shadow.py)
- feat(cf): rewrite `kahin_cf_clear` around the TR trust contract: frame-anchored native press/release, FakeShadowRoot-style shadow walk, 5 attempts with jittered 3s retries, and title-gate plus host-scoped `cf_clearance` evidence
- feat(watch): add localhost-only `kahin_mirage_watch_start` / `kahin_mirage_watch_stop` MJPEG live watch fed by the existing screencast pump; manual frame calls may race the watch pump
- verify(live): real nopecha Cloudflare attempt returned `cleared:false`, `method:timeout`, `clicks:0`; live watch `/snapshot.jpg` returned JPEG `ffd8ff`, and three screencast frames were ACKed with pending `0`
- docs: `AGENTS.md`/`README.md` tool envanteri kod gerçeğine senkronlandı — 155 kayıtlı tool (Mirage 106 + CF-Clear 2 + paylaşılan 47); `kahin_ocr`, `kahin_cf_clear`/`kahin_cf_status`, `kahin_mirage_watch_start`/`kahin_mirage_watch_stop` artık dokümanda listeli
- feat(cf): `kahin_cf_clear` artık önce tarayıcısız hızlı yol dener (curl_cffi impersonate: safari18_0 → chrome131, yalnızca python, browser açılmyor); düz CF burada geçilir (`method: fast:<profile>`, `browser: false`). Yalnızca JS/challenge/canvas kanıtlanınca browser yoluna düşülür (embedded solver). Yeni bağımlılık: `curl-cffi>=0.11`. Canlı kanıt: `use.ai` → `{cleared:true, method:fast:safari18_0, status:200, browser:false, elapsedMs:185}`

## [0.3.10] — 2026-08-09

- fix(harness): align lifecycle tests and screenshot measure with grace-window runtime
- fix(stealth): disable Camoufox humanize mouse trajectory (drops acks, wedges input)
- fix(release): retry npm pack verification after publish
- chore: prepare v0.3.9
- chore: refresh packaged kahin wheel
- fix: harden single-engine crawler runtime
- fix: preserve crawler rotation state
- feat: add single-engine crawler rotation
- docs: define crawler identity rotation contract
- fix: harden Kahin browser runtime
- update
- ci(release): tolerate npm registry propagation

## [0.3.9] — 2026-08-09

### Eklenen
- `kahin_crawl_start` / `kahin_crawl_status` / `kahin_crawl_results` /
  `kahin_crawl_pause` / `kahin_crawl_resume` / `kahin_crawl_stop` eklendi:
  tek aktif Camoufox/Mirage motoru ve tek mevcut sekme üzerinde çalışan,
  bounded kuyruk/sonuç günlüğü ve cursor destekli crawler yüzeyi.
- Crawler; sayfa, derinlik, süre ve gecikme bütçelerini sınırlar, `Retry-After`
  ile rate-limit durumunda bounded backoff uygular ve otomatik identity
  rotasyonunu aynı browser/sekme yaşam döngüsü içinde yürütür.

### Düzeltilen
- Aktif motor yeniden kullanılmadan tekrar browser açılması, degraded health
  durumunda canlı context'in gereksiz değiştirilmesi ve crawler sırasında
  sekmenin kaybolması engellendi.
- Sidecar stdin yazımları ve sayfa işlemleri bounded hale getirildi; engine
  çökmesi sonrası URL yeniden kuyruğa alınarak aynı crawler işi kontrollü
  recovery ile sürdürülebilir hale geldi.
- Humanized mouse trajectory artık Juggler'ın tamamlamadığı aynı-koordinat
  no-op dispatch'ini göndermiyor; gerçek hareket adımı korunuyor.
- CAPTCHA ve erişim engeli bypass edilmiyor: crawler challenge'ı açıkça
  `paused` durumuna geçiriyor ve ajan müdahalesi için aynı işi koruyor.
- Her rotation gerçek per-launch fingerprint değişimiyle doğrulanıyor;
  proxy/geo ayarları ve kayıtlı identity kullanımı yeniden başlatma/rotasyon
  sonrasında korunuyor.
- Proxy ile başlatma için Camoufox'un `geoip` extra'sı paket bağımlılığına
  alındı; temiz kurulumlar artık native proxy/geo ayarını eksik modül yüzünden
  başarısız bırakmıyor. GeoIP endpoint'i erişilemezse proxy korunarak
  proxy-only launch fallback'i uygulanıyor.
- npm launcher wheel install marker'ı ve Camoufox hazırlığı bounded komut
  süreleriyle tekrar kurulumları güvenli ve hızlı hale getiriyor.

### Gerçek doğrulama
- Paketlenmiş stdio MCP ile 146 tool ve 2 resource list/read doğrulandı.
- Gerçek crawler akışında tek engine PID ve tek sekme ile 4 sayfa başarıyla
  işlendi, 4 rotation gerçekleşti; rate-limit ve CAPTCHA challenge durumları
  tekrar çağrılarda tutarlı biçimde korundu.
- Gerçek engine kill sonrası crawler 1 recovery attempt ile 5 başarılı sayfayı
  tamamladı; ayrı identity probe'unda her rotation fingerprint hash'i değişti.
- Dış web sayfasında stealth audit `14/14`, DOM snapshot/event reset-dropped,
  accessibility tree ve `browser_stop` sonrası parent MCP transport bağlantısı
  doğrulandı.

## [0.3.8] — 2026-08-08

### Eklenen
- `kahin_mirage_expect` / `kahin_mirage_check` / `kahin_mirage_uncheck` /
  `kahin_mirage_select_option` / `kahin_mirage_dblclick` / `kahin_mirage_drag` /
  `kahin_mirage_wait_for_text` / `kahin_mirage_wait_for_timeout` /
  `kahin_mirage_route` eklendi: retry'li web-first assertion, doğrulamalı
  checkbox/radio/select eylemleri, gerçek çift tıklama, sınırlı drag-and-drop,
  metin/süre bekleme ve tek sonraki istek için abort/continue/fulfill route.
- `kahin_mirage_wait_selector` artık `state=attached|visible|enabled`
  (varsayılan `visible`) destekler; timeout yanıtı `code:"timeout"` ve son
  `reason` ile döner.
- `kahin_mirage_query` / `kahin_mirage_query_all` / `kahin_mirage_type` /
  `kahin_mirage_wait_selector` locator motorunu kabul eder (`css=` / `text=` /
  `role=` / `xpath=` / `nth=` ve `>>` zincirleme).
- `kahin_mirage_click` / `kahin_mirage_hover` / `kahin_mirage_focus` aksiyon
  öncesi Playwright tarzı actionability bekler (görünür, enabled, stabil,
  engelsiz; retry + `timeout` parametresi).
- `kahin_navigate` artık `wait_until=commit|domcontentloaded|load|networkidle`,
  bounded `timeout` ve `referer` kabul eder; lifecycle beklemesi aşılırsa
  `code:"navigation_timeout"` döner.
- Faz 2 agent-native yüzey: `kahin_mirage_snapshot` (ref'li, token bütçeli
  satırlar; truncation asla sessiz değildir), `kahin_mirage_fill_form`
  (ref'lerle çok alanlı doldurma; stale ref `requiresSnapshot` döner) ve
  click/type/check/uncheck/select_option/dblclick/drag'e opsiyonel
  `return_snapshot` kancası.
- Oturum kalıcılığı: `kahin_mirage_state_save` / `kahin_mirage_state_load`
  (url + cookie + local/sessionStorage; mutlak yol zorunlu, load önce
  kaydedilen url'e döner).
- Kimlik kalıcılığı: `kahin_identity_new` / `kahin_identity_save` /
  `kahin_identity_list` / `kahin_identity_delete` / `kahin_identity_report` +
  `kahin_browser_start(identity=...)` ile gerçek Camoufox fingerprint
  pinleme; rapor canlı `navigator.userAgent`'ı sayfa-içi doğrular.
- `kahin_agent_status`: agent döngüsü özeti — engine liveness, sayfa durumu,
  sekme sayısı, gerçek DOM-stream bookkeeping'inden `refsLive`/`domCursor`,
  dialog/network/console sayaçları ve identity; engine yoksa yapılandırılmış
  idle yanıt, asla hata fırlatmaz.
- Faz 3 stealth/anti-detect yüzeyi: `kahin_stealth_audit` (14 salt-okunur
  leak probe'u, skor `{passed, total, ratio}`; hiçbir check atlanmaz),
  `kahin_mirage_mouse_trajectory` / `kahin_mirage_click_humanized` ve
  cadence'li `kahin_mirage_key_text` (jitter'lı Bézier yörünge, gerçek DOM
  tıklaması, jitter'lı tuş hızı; hepsi seed'li deterministik).
- Domain başına kimlik rotasyonu: `kahin_identity_pin` / `kahin_identity_unpin`
  / `kahin_identity_pins` / `kahin_identity_for_domain` — kanonik domain
  anahtarlı, bounded ve doğrulanmış `~/.config/kahin/pins.json` deposu.
- `kahin_fingerprint_report` (canlı sayfadan sitenin göreceği fingerprint;
  emülasyon onayından kanıt üretmez) ve `kahin_proxy_resolve` + `kahin_browser_start(proxy=...)`
  (proxy exit-IP geo + timezone/locale/geolocation önerileri; URL kimlik
  bilgileri asla loglanmaz; aktif engine config'iyle çakışma
  `engine_config_conflict`).
- Stealth CI kapısı: `KAHIN_REQUIRE_STEALTH=1` altında audit ratio ≥ 0.8 ve
  identity rotasyonu tam fingerprint özetini değiştirmek zorunludur;
  `scripts/stealth-regression.py` drift-watcher'ı sabitlenmiş
  `camoufox-harness/perf/stealth-baseline.json` ile karşılaştırır
  (0 = temiz, 1 = yeni leak, 2 = ortam; baseline yalnızca
  `KAHIN_UPDATE_BASELINE=1` ile yeniden yazılır) ve GitLab `stealth-regression`
  job'ı (`stage: verify`, real-e2e ile aynı unprivileged/GTK kurulumu)
  schedule/main'da suite + regression'ı çalıştırır.
- Faz 4 performans yüzeyi: Zig sidecar non-blocking'e geçti — tek-in-flight
  darboğazı kalktı, stdin işleme browser yanıtını asla bloklamaz ve birden
  fazla istek aynı anda in-flight olabilir (IPC sözleşmesi değişmedi). N=20
  `Runtime.evaluate` concurrency probe'u
  (`camoufox-harness/perf/concurrency.md`): seri 74.78 → 28.56 ms,
  paralel duvar süresi 56.89 → 8.71 ms (6.5× düşüş), ratio 1.314 → 3.281.
- `kahin_engine_stats` eklendi: monotonic clock ile uptime + healer
  tracker'dan bounded per-tool rollup (`tool_calls`/`tool_errors`,
  `top_slow` ≤ 10, `last_error`); tüm `safe()` süre ölçümleri
  `time.monotonic()`'a taşındı; engine yoksa yapılandırılmış
  `engine_unavailable` yanıtı döner.
- Identity başına bounded profile prewarm: stabil sha256 identity hash +
  ölçülen hazırlık süreleri in-process cache (max 8, FIFO) ve
  `~/.cache/kahin/profiles/<hash>.json` içinde tutulur; gerçek launch işi
  asla atlanmaz (dürüst metadata/reuse kaydı; kimlik payload'ı metadata'da
  saklanmaz).

### Düzeltilen
- Obscura/Shadow doğrudan screenshot çağrısını artık fail-closed reddeder;
  görsel capture sözleşmesi Mirage’a ait kalır ve generic CDP yolu Mirage’a
  doğru şekilde yükseltilir.
- Stealth CI gate’i Xvfb ile sabit bir grafik yüzeyinde ve `TZ=Etc/UTC` ile
  çalışır; timezone probe’u geçerli `UTC` çıktısını da kabul eder. Böylece
  runner’ın DISPLAY/TZ farkları gerçek stealth drift’i gibi raporlanmaz.
- Release tag’leri stealth regression kapısından geçmeden npm publish’e
  ulaşamaz; npm publish sonrası registry’den sürüm tekrar okunarak local
  package sürümüyle birebir eşleşme kanıtlanır.
- Identity rotation e2e gate’i Linux/Windows kimlik çiftiyle en az iki canlı
  fingerprint boyutunu deterministik doğrular; yalnızca runner WebGL’ine
  bağlı rastgele identity çakışması artık release’i düşürmez.
- CI browser image’larına Mesa/llvmpipe runtime’ı eklenerek WebGL stealth
  probe’u gerçek software-rendered context üzerinde doğrulanır; baseline
  gevşetilmez.
- Runner’da Mesa’nın gerçek software renderer’ı açıkça `llvmpipe` olarak
  seçilir; WebGL gate’i yalnızca kütüphanelerin kurulu olmasına güvenmez.
- Stealth audit’in webgl check’i artık runner grafik yığınından bağımsız:
  WebGL API varlığını (context entry point) doğrular; GL’siz CI runner’ında
  context oluşturma başarısızlığı artık sahte “leak” olarak raporlanmaz.
  CI browser gate’leri ayrıca Mesa GL kütüphanelerini kurar, böylece GL
  sunan runner’larda `fingerprint_report` gerçek WebGL değerlerini okur.
- `lib/` içindeki gömülü wheel HEAD kaynağından yeniden üretildi: Obscura
  screenshot guard’ı, stealth/agent/reliability modülleri ve güncel Zig
  sidecar dahil — npm paketinin taşıdığı wheel ile kaynak ağacı senkron
  kalır.

## [0.3.7] — 2026-08-06

### Eklenen
- Gerçek Camoufox/Mirage akışı için canlı DOM snapshot/event cursor sözleşmesi;
  stale node, reset ve dropped durumları artık ajanı yeni snapshot almaya zorlar.
- CI üzerinde Playwright veya sahte e2e yerine checkout'tan derlenen Zig sidecar,
  resmi Camoufox ve zorunlu gerçek browser testlerinden oluşan release gate'i.

### Düzeltilen
- Mirage çağrıları, DOM/input/network/storage/screencast ve iframe işlemlerinde
  doğru page/session sahipliğine sabitlendi; paralel sekmeler birbirine karışmaz.
- Sidecar IPC ve process lifecycle hataları artık yutulmadan fail-closed davranır;
  screenshot, upload, accessibility ve network yanıtları bounded hale getirildi.
- npm launcher her kurulumda gömülü wheel'i günceller ve Camoufox binary'sini
  hazırlar; npm release sorgusu ağ/auth hatalarını yanlışlıkla başarı saymaz.
- GitLab gerçek-browser job'u Firefox'u Docker root olarak çalıştırmaz; npm
  publish artık release-check yanında real-e2e kapısına da bağlıdır.
- CI image'ına Camoufox'un GTK/DBus/audio/X11 runtime bağımlılıkları eklendi;
  testten önce gerçek binary `--version` ile başlatılabilirliği doğrulanıyor.
- Network response-body çağrıları, request event'i gövde erişilebilir olmadan
  geldğinde native completion yarışını sınırlı retry ile güvenle tamamlıyor.

### Testler
- Gerçek Camoufox/Mirage uygulama suite'i: 120 passed.
- Zig sidecar testleri: 201/201 passed; ruff, compile, shell/YAML ve npm pack
  release kontrolleri başarılı.

## [0.3.6] — 2026-08-06

### Düzeltilen
- `Page.getLayoutMetrics` ve `Page.stopLoading` CDP çağrıları Mirage içinde
  gerçek sayfa ölçümü/evaluate ile karşılanıyor; Juggler'ın olmayan methodları
  artık yanıltıcı typo yerine `unsupported_on_engine` olarak raporlanıyor.
- Shadow -> Mirage handoff event/network buffer'larını silmiyor; görsel
  capability'ye geçmeden önce toplanan gerçek teşhis verisi korunuyor.
- npm release script'i sürüm registry'de zaten varsa CI auth olmadan idempotent
  şekilde başarılı tamamlanıyor.

### Testler
- Gerçek Camoufox'ta CDP layout metrics, Shadow'dan mobile viewport ve
  screenshot handoff doğrulandı.

## [0.3.5] — 2026-08-06

### Düzeltilen
- `kahin_browser_start()` artık varsayılan olarak gerçek Camoufox/Mirage
  başlatıyor; screenshot, mobile viewport, screencast, upload ve accessibility
  çağrıları Shadow seçilmiş olsa bile Kahin içinde görsel backend'e yükseltiliyor.
- Yeni capability sözleşmesi `kahin_engine_health` yanıtında motorun gerçek
  görsel/mobile/DOM-stream/a11y/screencast sınırlarını raporluyor; generic
  `kahin_screenshot` ve `Page.captureScreenshot` yolu dış otomasyon fallback'i
  kullanmadan Camoufox'a geçiyor.
- Shadow/Obscura artık bağımsız MCP/OpenCode süreçleri arasında sabit `9241`
  portunu paylaşmıyor; varsayılan başlatma her child için geçici loopback portu
  kullanıyor ve gerçek portu raporluyor.
- Port çakışmasında ikinci child'ın yabancı browser WebSocket'ine bağlanıp
  yanlışlıkla `started` dönmesi engellendi; child kararlılığı doğrulanmadan
  engine state'e yayınlanmıyor ve başarısız child temizleniyor.
- Mirage/Zig sidecar shutdown cancellation path'i child ve IPC kaynaklarını
  güvenle temizliyor.

### Testler
- İki bağımsız Shadow instance'ı ve explicit port çakışması gerçek Obscura
  binary'siyle regresyon testine alındı.
- Shadow -> Camoufox screenshot handoff ve varsayılan motor gerçek browser ile
  doğrulandı.
- Python runtime suite: 115 passed; Zig sidecar tests/build: passed.

## [0.3.4] — 2026-08-05

### Eklenen
- Mirage/Juggler için gerçek-zamanlı DOM stream: bounded semantic snapshot,
  cursor tabanlı MutationObserver + input/focus/click/change event delta'ları,
  reset/dropped sinyalleri ve canlı nodeId action yüzeyi.
- `kahin_mirage_dom_start`, `kahin_mirage_dom_snapshot`,
  `kahin_mirage_dom_events`, `kahin_mirage_dom_action`,
  `kahin_mirage_dom_stop` olmak üzere 5 yeni tool.
- Ajanların source okumadan kullanacağı [AI-native Juggler kılavuzu](docs/juggler-ai-native.md).

### Değişen
- MCP server instructions artık adaptive Mirage DOM akışını, cursor/reset ve
  canlı nodeId kurallarını doğrudan ajana bildiriyor.

### Testler
- Gerçek Camoufox e2e: DOM snapshot + delta + canlı type/click action ve
  navigation sonrası stream reset regresyonları.

Tüm önemli değişiklikler bu dosyada tutulur. Format: [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) — [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.3] — 2026-08-05

### Düzeltilen
- Firefox/Camoufox child süreci öldüğünde stale engine referansı erken silinmiyor; `kahin_browser_stop` artık sidecar'ı güvenle reap edip temizleyebiliyor.
- Ölü engine health/tool hataları açıkça `kahin_browser_stop` ardından `kahin_browser_start` akışını öneriyor.

### Testler
- Gerçek Firefox child kill → health dead → stop → yeniden start regresyonu doğrulandı.
- Phantom liveness testleri: 13 passed.

## [0.3.2] — 2026-08-05

### Düzeltilen
- Camoufox/Mirage artık aynı browser sürecini ve sekmeleri yeniden kullanıyor; tekrar eden `browser_start` çağrıları ikinci browser açmıyor.
- Başlangıç, sağlık kontrolü ve stop timeout'larında sidecar/Camoufox orphan süreçleri temizleniyor.
- Mirage araçlarının ilk sekme yokken timeout olması düzeltildi; eşzamanlı ilk çağrılar tek sekmeye birleşiyor.
- CDP çağrıları Target/Input/Emulation/Network eşdeğerlerine otomatik yönlendiriliyor ve CDP biçimli sonuç döndürüyor.
- Eşzamanlı Juggler çağrılarında yanlış pending request silinmesi düzeltildi.

### Testler
- Python uygulama testleri: 106 passed
- Zig sidecar testleri: passed

## [0.3.0] — 2026-08-03

### Eklenen
- **7 yeni tool (toplam 104)**:
  - **Iframe erişimi**: 12 DOM tool'una opsiyonel `frame_id` parametresi — `Runtime.callFunction` ile hedef frame'in `executionContextId`'si üstünde evaluate; `Runtime.executionContextCreated/Destroyed/Cleared` event'lerinden frame→context map (Mirage reader loop'ta)
  - **Dosya yükleme (2)**: `kahin_mirage_set_file_chooser_intercept`, `kahin_mirage_upload_files` — `Page.setInterceptFileChooserDialog` + `fileChooserOpened` bekleme + `Page.setFileInputFiles` (absolute path zorunlu, multi-file, timeout)
  - **Canlı screencast (4)**: `kahin_mirage_screencast_start/frame/stop/pending` — `Page.startScreencast` (base64-JPEG frame'ler), her frame için zorunlu `screencastFrameAck` (kMaxFramesInFlight=1), FIFO frame queue, stop'ta temizlik
  - **Erişilebilirlik (1)**: `kahin_mirage_accessibility_tree` — `Accessibility.getFullAXTree` (Camoufox-only; upstream Playwright'da yok, CDP'de de yok)
- **Gerçek HTTP e2e** (`tests/test_e2e_network.py`): network_requests, get_response_body, interception continue/abort — localhost stdlib server ile, dış ağ yok
- **Iframe e2e** (`tests/test_e2e_iframe.py`): frame tree, iframe içi query/click/type — 4 PASS
- **Upload e2e** (`tests/test_e2e_upload.py`): single/multi dosya byte-exact, timeout, absolute path zorunluluğu — 4 PASS
- **Screencast e2e** (`tests/test_e2e_screencast.py`): start/clamp, JPEG magic + ack stream, pending queue, stop temizliği — 4 PASS
- **A11y e2e** (`tests/test_e2e_accessibility.py`): role/name/placeholder yansıması, nodeCount/truncated — 4 PASS

### Değişen
- Sidecar router: `Accessibility.*` page session kuralına eklendi (önceden root'a düşüyordu → `-32000 "Handler for ... does not implement"`); 196 Zig test
- `Network.enable`'in Juggler'da OLMADIĞI doğrulandı (event'ler default) — network tool'ları gerçek HTTP'te as-is çalışıyor, bug yok
- data: URL network skip testi kaldırıldı (yerini gerçek HTTP e2e aldı)

### Düzeltilen
- `Accessibility.getFullAXTree` route bug'ı (page session'a yönlendirme)

## [0.2.0] — 2026-08-03

### Eklenen
- **65 yeni Juggler-native MCP tool** (toplam 97) — motor ayırımlı kategori dosyaları (`kahin/tools/`):
  - DOM (12): `kahin_mirage_query`, `kahin_mirage_query_all`, `kahin_mirage_click`, `kahin_mirage_type`, `kahin_mirage_get_text`, `kahin_mirage_get_attribute`, `kahin_mirage_set_attribute`, `kahin_mirage_focus`, `kahin_mirage_hover`, `kahin_mirage_get_html`, `kahin_mirage_wait_selector`, `kahin_mirage_get_value`
  - Input (7): mouse_click, mouse_move, mouse_down, mouse_up, key_press, key_text, scroll
  - PageEx (6): reload, go_back, go_forward, stop, frame_tree, page_content
  - Tab/Session (6): tab_new, tab_switch, tab_close, tab_list, tab_bring_front, context_new
  - Network/Console (10): network_requests, get_response_body, intercept_requests, unintercept_requests, network_continue, network_abort, cache_disable, clear_cache, console_log, errors_list
  - Storage (6): cookie_get, cookie_set, cookie_clear, storage_local_get, storage_local_set, storage_session_get
  - Emulation (10): set_user_agent, set_viewport, set_device_scale_factor, set_media, set_touch, set_color_scheme, set_reduced_motion, set_locale, set_timezone, set_geolocation
  - Dialog/Download/Worker/WS (7): dialog_list, dialog_accept, dialog_dismiss, download_list, download_save, worker_list, websocket_list
  - Engine (1): `kahin_engine_health`
- **Phantom liveness sistemi**: `is_alive`/`on_death`, boot'ta `Browser.health` doğrulaması, ölü engine otomatik eviction + state temizliği
- `Mirage.call(method, params, session_id)` API'si — session yönetimi (`create_page/close_page/switch_page/list_pages`)
- `tests/test_phantom.py`, `tests/test_e2e_mirage.py` (gerçek Camoufox e2e: DOM, tab, cookie, dialog, kill, localStorage, emulation)
- pytest-asyncio dev-dep

### Değişen
- Sidecar wire Juggler-native: `{"id","method","params","sessionId?"}` — CDP-şekilli `domain/command` katmanı kaldırıldı
- No-op `Network.enable`/`Console.enable` handler'ları silindi; event adları verbatim forward
- `Network.getResponseBody` → `{base64body, evicted?}`; `Page.dispatchKeyEvent` zorunlu `repeat:bool`
- Screenshot: gerçek viewport ölçümü + `full_page` full-content clip
- Result-less Juggler reply'ları (`{"id":N}`) artık boş `result` olarak kabul ediliyor
- `Page.reload` frameId ile gönderiliyor; frame tree `d.getFrameTree` (gerçek iç içe hiyerarşi)
- oracle.py bootstrap-only — tool tanımları `kahin/tools/` kategori modüllerinde
- Versiyonlar senkronize: package.json / pyproject.toml / `kahin.__version__`

### Düzeltilen
- `@intCast(id)` trap riski (negatif/oversize id → `-32600`)
- `newPage`/`screenshot` hata yutma — artık gerçek hata yanıtı
- devicePixelRatio override: `Page.setViewportSize` yerine `Browser.setDefaultViewport`
- `engine._proc` → `_process` (shadow health pid artık gerçek)
- Sidecar process HUP'ta temiz exit

## [0.1.8] — 2026-08-02

### Değişen
- npm paketi GitLab'a taşındı + GitLab CI publish eklendi (`scripts/npm-publish.sh`, `.gitlab-ci.yml`)
- Versiyon farkı kontrolüyle otomatik yayın

## [0.1.7] — 2026-08-01

### Eklenen
- GitHub auto-publish workflow (`.github/workflows/publish.yml`)
- One-command install: 22 AI CLI istemcisini otomatik tespit + MCP kaydı

## [0.1.0–0.1.6] — 2026-08-01

### Eklenen
- Global npm launcher + auto-setup
- Shadow engine: gerçek Obscura binary (auto-install cascade)
- Mirage engine: gerçek Camoufox via Zig sidecar IPC (Faz 5)
- Zig Juggler harness: pipe transport, Browser/Page/Runtime/Network/Input/Emulation adapters, interception, process manager, perf + crash-recovery
- CDP ansiklopedisi: 56 domain, 667 komut, 237 event, 609 type (Chrome 148)

[0.3.4]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.3.3...v0.3.4
[0.3.5]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.3.4...v0.3.5
[0.3.3]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.3.2...v0.3.3
[0.3.2]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.3.1...v0.3.2
[0.2.0]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.1.8...v0.2.0
[0.1.8]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.1.7...v0.1.8
[0.1.7]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.1.6...v0.1.7
[0.3.6]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.3.5...v0.3.6
[0.3.7]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.3.6...v0.3.7
[0.3.8]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.3.7...v0.3.8
[0.3.9]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.3.8...v0.3.9
[0.3.10]: https://gitlab.com/void0x14/kahin-mcp/-/compare/v0.3.9...v0.3.10
