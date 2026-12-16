# cdp-kahin-mcp & VoidChrome — Ajan Hızlı Haritası (Rölanti)

> **Rölanti kuralı:** Ne az, ne fazla. Bu dosya bilinçli olarak kısa tutulur; tüm repo haritası, kurallar ve karar akışı buradadır.
> Detaylı MCP araç listesi → [docs/mcp-tools-reference.md](docs/mcp-tools-reference.md) | Binary harita → [voidchrome/MAP.json](voidchrome/MAP.json) | İnteraktif akış → [docs/map.html](docs/map.html)

## 1. Kırmızı Çizgiler (İhlal Edilemez)

| Kural | Zorunlu Davranış |
|---|---|
| **Gerçek Chrome (`9222`)** | Açık koyu gri VoidChrome zaten `127.0.0.1:9222` yayınlar. `engine="external", mode="ağırbaş"` ile bağlan; ASLA ayrı lacivert profil veya `--user-data-dir` açma (`tek_profil_kilit.json` binary'de engeller). |
| **GPU Zorunlu** | Chrome'a ASLA `--disable-gpu` geçme. |
| **Dinamik Önce** | Runtime sorununda **önce** canlı ölç (`sudo gdb`, CDP/netlog, ekran görüntüsü), sonra nokta atışı statik inceleme. Statik döngüde boşa dönme (`dynamic-first-guard` 12 dk'da keser). |
| **Zero-Restart Hotpatch** | Binary/SO yamasını JSON yaz → `sudo python3 voidchrome/hotpatch.py apply <dosya.json>` ile diske + tüm canlı PID'lere (`/proc/<pid>/mem`) tarayıcıyı kapatmadan uygula. |
| **İnvariant** | Tüm binary yamalar IN-PLACE (`len(original) == len(replacement)`). Chrome'un tek bir işlevini bile kırma; her yamayı gerçek tarayıcıda görsel/canlı doğrula. |
| **Repo Kilidi** | Commit/push öncesi `git rev-parse --show-toplevel` doğrula; `--no-verify` yasak. |

## 2. Sistem Akışı

```mermaid
flowchart LR
  A[AI Ajan / MCP] -->|engine=external 9222| VC["VoidChrome 150.0.7871.114<br/>/opt/google/chrome/chrome"]
  A -->|engine=mirage| MG["Camoufox / Juggler"]
  A -->|hotpatch.py apply| HP["Disk + /proc/pid/mem<br/>Zero-Restart Patcher"]
  HP -->|12 grup / 116 yama| VC
  HP -->|kutuphane/soda_yetki.json| SODA["libsoda.so 1.2.12<br/>Live Captions + Translate"]
  HP -->|kutuphane/log_susturma_optguide| OG["liboptimization_guide_internal.so"]
  A -->|Botright + Stealth araçları| BT["kahin/tools/botright_tools.py<br/>proxy_sync · human_* · cache · action_layer · fingerprint_mask"]
  BT --> VC
  BT --> MG
  A -->|kahin_captcha_* / cap solver| CW["kahin/captcha_worker.py<br/>CPython 3.11 · hCaptcha · reCAPTCHA · token inject"]
  CW --> VC
```

## 3. Rölanti Karar Ağacı (İş Geldi → Nereye Git?)

```mermaid
flowchart TD
  Q{Görev Tipi?}
  Q -->|Chrome binary / .so hatası| D1["1. sudo gdb ile canlı ölç<br/>2. voidchrome/MAP.json oku<br/>3. IN-PLACE JSON yaz<br/>4. hotpatch.py apply (zero-restart)<br/>5. python3 voidchrome/gen_map.py"]
  Q -->|Web otomasyon / gerçek oturum| D2["kahin_browser_start(engine='external', mode='ağırbaş')<br/>+ kahin_human_click / type / hover / check<br/>+ kahin_user_action_layer / block_images / response_cache"]
  Q -->|Proxy / Geo / UA Client Hints| D3["kahin_proxy_sync(proxy_url=...)<br/>kahin_set_ua_hints(...)<br/>kahin_stealth_audit() / kahin_stealth_flags()"]
  Q -->|CAPTCHA / token| D6["kahin_captcha_detect → kahin_captcha_targets<br/>kahin_captcha_hcaptcha / recaptcha (inject=true)<br/>motor gerekmez: 9222'ye doğrudan bağlanır"]
  Q -->|Fingerprint / UA maskesi| D7["kahin_fingerprint_mask(index=N, align_version=true)<br/>CDP emulation + init script · probe doğrulaması zorunlu"]
  Q -->|İzole kimlik / çoklu crawl| D4["kahin_browser_start(engine='mirage', mode='ağırbaş'|'keş')<br/>+ kahin_crawl_start / kahin_identity_*"]
  Q -->|Ham CDP komutu| D5["ÖNCE kahin_validate_command()<br/>SONRA kahin_execute_cdp()<br/>Hata → kahin_error_decode()"]
```

## 4. Repo Haritası (Tek Bakışta)

| Yol | Ne Var | Ne Zaman Oku |
|---|---|---|
| [voidchrome/README.md](voidchrome/README.md) | ELF segment haritası, 12 patch grubu (116 yama), Mermaid akışları | Binary/SO yaması öncesi |
| [voidchrome/MAP.json](voidchrome/MAP.json) | 116 yamanın tamamı (makine-okunur; `gen_map.py` üretir) | Hangi offset'e ne yapılmış görmek için |
| [voidchrome/hotpatch.py](voidchrome/hotpatch.py) | Disk + canlı `/proc/<pid>/mem` (EXE + `.so`) atomic hotpatch | Yama uygulama / durum / geri alma |
| [kahin/captcha.py](kahin/captcha.py) + [kahin/captcha_worker.py](kahin/captcha_worker.py) | İzole CPython 3.11 çözücü köprüsü: alt süreç + timeout, rqdata mock, token enjeksiyonu (`~/.local/share/kahin/captcha-venv`) | CAPTCHA çözümü / runtime teşhisi |
| [kahin/tools/captcha_tools.py](kahin/tools/captcha_tools.py) | 5 MCP aracı: `kahin_captcha_detect/targets/hcaptcha/recaptcha/status` | CAPTCHA çağrıları |
| [kahin/the_twins/external.py](kahin/the_twins/external.py) | Açık VoidChrome (`9222`) CDP köprüsü + Chrome 150 teardown fix | External motor işleri |
| [kahin/the_twins/mirage.py](kahin/the_twins/mirage.py) | Camoufox / Juggler motoru | İzole/stealth tarayıcı işleri |
| [kahin/botright.py](kahin/botright.py) | Çoklu-format proxy, yedekli GeoIP+BCP-47, UA Hints, HumanCursor, LRU cache, action layer | Botright yetenekleri çekirdeği |
| [kahin/tools/botright_tools.py](kahin/tools/botright_tools.py) | 12 motor-agnostik MCP aracı (`kahin_proxy_sync`, `kahin_human_*`, `kahin_block_images`, `kahin_response_cache`, `kahin_user_action_layer`, `kahin_set_ua_hints`, `kahin_stealth_flags`, `kahin_fingerprint_mask`) | External + Mirage otomasyon |
| [kahin/stealth.py](kahin/stealth.py) & [kahin/humanize.py](kahin/humanize.py) | Stealth audit probu, pin deposu, WebRTC policy, Bézier + tuş kadansı | Anti-detect & insanlaştırma |
| [docs/map.html](docs/map.html) | İnteraktif görsel akış + 116 yama arama + karar simülatörü | İnsan incelemesi / görsel şov |
| [docs/mcp-tools-reference.md](docs/mcp-tools-reference.md) | Detaylı MCP araç kılavuzu (arşiv referans) | Belirli bir MCP aracı detayı için |

## 5. Sık Kullanılan Komutlar

```bash
# 1. Tek komutla tam otonom VoidChrome kurulumu (Chrome + libsoda + OptGuide + libvoidgpu.so + MAP)
sudo python3 voidchrome/install.py
sudo python3 voidchrome/install.py --status

# 2. Tekil zero-restart yama uygulama & harita yenileme
sudo python3 voidchrome/hotpatch.py apply stealth.json
python3 voidchrome/gen_map.py

# 3. Kahin hızlı doğrulama (canlı smoke; test yazılmaz/çalıştırılmaz)
.venv/bin/python -c "import kahin.oracle, kahin._mcp as m; print(len(m.mcp._tool_manager._tools))"

# 4. MCP yerleşik kaynakları (kaynak kod taramadan oku)
#    kahin://docs/agents  |  kahin://docs/voidchrome-map  |  kahin://docs/usage
```

## 6. Durum Modları (`kahin_browser_start`)

- `mode="ağırbaş"` (kalıcı; `engine="external"` yalnız bunu kabul eder, kullanıcının açık Chrome'una dokunmaz).
- `mode="keş"` + `ephemeral_ack=true` (yalnız `engine="mirage"`, kapanınca silinen geçici profil).
- Tüm MCP araçları katı şemalıdır (`additionalProperties: false` → `code="unknown_argument"`).
