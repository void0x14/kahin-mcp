# VoidChrome 150.0.7871.114 — Binary Yama Haritası

> Makine-okunur tam liste (12 grup / 116 yama): [MAP.json](MAP.json) (`python3 voidchrome/gen_map.py` ile otomatik üretilir).
> Tek komutla otonom kurulum (Chrome + `libsoda.so` + `OptGuide` + `libvoidgpu.so`): `sudo python3 voidchrome/install.py`
> İnteraktif görsel harita: [../docs/map.html](../docs/map.html)

## 1. ELF Bellek Düzeni (Ölçülmüş)

| Hedef | Segment | File Offset | Virtual Addr | `VA - Off` |
|---|---|---|---|---|
| `/opt/google/chrome/chrome` | `LOAD0` (`.rodata`) | `0x0` | `0x0` | `0x0` |
| `/opt/google/chrome/chrome` | `LOAD1` (`.text`) | `0x2fa0000` | `0x2fa1000` | `+0x1000` |
| `/opt/google/chrome/chrome` | `LOAD2` (RW) | `0x10074b60` | `0x10076b60` | `+0x2000` |
| `/opt/google/chrome/chrome` | `LOAD3` (RW) | `0x10b84000` | `0x10b87000` | `+0x3000` |
| `libsoda.so` (`1.2.12`) | `LOAD0` (`R E`) | `0x0` | `0x0` | `0x0` |

## 2. 12 Yama Grubu (116 Aktif Yama)

| Dosya (`patches/150.0.7871.114/`) | Hedef | Adet | Amaç |
|---|---|---:|---|
| `sandbox.json` | `chrome` | 23 | Tüm Linux sandbox / seccomp / userns / SUID katmanları kapalı |
| `oturum_baglama.json` | `chrome` | 44 | Aygıt-bağlı oturum / sunucu kimlik kısıtları bypass |
| `tek_profil_kilit.json` | `chrome` | 10 | İzole lacivert Chrome, env spoof ve sahte `--profile-directory` engeli |
| `stealth.json` | `chrome` | 11 | Bayrak gizleme + V8 Inspector sıfır CDP sızıntısı + `LocalFrame::GetChromeClient` null-safe (Brotector popup crash fix) |
| `update.json` | `chrome` | 7 | Omaha / CRX / otomatik güncelleme devre dışı |
| `log_susturma.json` | `chrome` | 7 | Ölümcül akış korunarak stderr gürültüsü susturma |
| `security.json` | `chrome` | 6 | `CertVerifyProc` `net::OK` + HttpsUpgrades serbestliği |
| `channel.json` | `chrome` | 4 | Bayraksız sabit `127.0.0.1:9222` CDP kanalı |
| `cerez_duz_yazim.json` | `chrome` | 1 | Şifresiz düz metin çerez yazımı |
| `rebrand.json` | `chrome` | 1 | Ürün adı rebrand (`UA` & `Sec-CH-UA` uyumlu) |
| `kutuphane/soda_yetki.json` | `libsoda.so` | 1 | `0x2a9fa10`: `tmpfile()==NULL` sandbox attestation → `mov al, 1; ret` (Live Captions + Translate) |
| `kutuphane/log_susturma_optguide.json` | `liboptimization_guide_internal.so` | 1 | OptGuide kütüphanesi stderr susturma |

## 3. Kritik Akış Diyagramları

### A. Zero-Restart Hotpatch Akışı (`hotpatch.py`)
```mermaid
flowchart LR
  J[patch.json] --> V{Byte doğrulama<br/>original == disk?}
  V -->|Evet| D[Atomik disk yazımı]
  D --> P{Hedef tipi?}
  P -->|EXE| PE["/proc/pid/exe tarama<br/>tüm Chrome PID'leri"]
  P -->|.so| PM["/proc/pid/maps tarama<br/>yüklü base VA bul"]
  PE --> W["/proc/pid/mem yaz<br/>(tarayıcı kapanmaz)"]
  PM --> W
```

### B. Live Captions & Live Translate Zinciri (`soda_yetki.json`)
```mermaid
sequenceDiagram
  participant Tab as Ses Çalan Sekme (YT / MP3 / Video)
  participant SR as SpeechRecognitionService
  participant SODA as libsoda.so (1.2.12)
  participant UI as Live Caption + Translate Bubble
  Tab->>SR: PCM Audio (48kHz)
  SR->>SODA: CreateExtendedSodaAsync()
  Note over SODA: 0x2a9fa10 yaması: b0 01 c3 90<br/>tmpfile() kontrolü → al=1 (authorized_=1)
  SR->>SODA: ExtendedAddAudio(pcm)
  SODA-->>SR: OnSodaResponse(type=1 metin)
  SR-->>UI: Caption + Google Translate (EN→TR)
```

### C. Tek-Profil Kilit Akışı (`tek_profil_kilit.json`)
```mermaid
flowchart TD
  CLI["chrome çağrısı<br/>(--user-data-dir / HOME / XDG / --profile-directory=X)"]
  CLI --> UDD["0x50bbcad: --user-data-dir & CHROME_USER_DATA_DIR atlanır"]
  UDD --> PW["0x5270090: getpwuid(getuid)->pw_dir + '/.config/google-chrome'"]
  PW --> PROF["0x5270140: SYS_access('<dir>/Preferences', F_OK)"]
  PROF -->|Gerçek profil var| OK["İstenen mevcut profil açılır"]
  PROF -->|Sahte / boş klasör| REAL["Sessizce temizlenir → aktif gerçek Chrome (9222) açılır"]
```

## 4. Yeni Yama Ekleme Protokolü (5 Adım)

1. **Canlı ölç:** `sudo gdb -p <PID>` ile hangi fonksiyon/dal kırılıyor veya ne dönüyor kanıtla.
2. **IN-PLACE JSON yaz:** `patches/150.0.7871.114/<ad>.json` (`offset`, `va`, `original`, `replacement`, `why`, `len(orig)==len(repl)`).
3. **Zero-restart uygula:** `sudo python3 voidchrome/hotpatch.py apply <ad>.json`.
4. **Gerçek tarayıcıda görsel doğrula:** Koyu gri Chrome (`9222`) üzerinde canlı sına; hata varsa `hotpatch.py revert <ad>.json`.
5. **Haritayı yenile:** `python3 voidchrome/gen_map.py` (hem `MAP.json` hem `docs/map.html` otomatik güncellenir).
