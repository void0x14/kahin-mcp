# vc — Void0x14 Agent (minimal C CDP istemcisi)

Yamali Chrome'un CDP ucu **bayraksiz** yayinlar (`127.0.0.1:9222`).
`vc` o ucu konusur: Python, Node, pip, npm ya da baska bir kutuphane
gerekmez. Statik derlenir, ~900 KB, tek dosya.

## Derleme

```bash
gcc -O2 -std=c11 -Wall -Wextra -static -o vc vc.c
```

## Kullanim

```bash
./vc                              # stdio komut modu (her satir bir CDP komutu)
./vc info                         # Browser.getVersion
./vc targets                      # Target.getTargets
./vc exec Runtime.evaluate '{"expression":"1+2+3","returnByValue":true}'
./vc exec Page.navigate '{"url":"https://example.com"}'
./vc port 9333 exec Browser.getVersion   # farkli CDP portu
```

### stdio komut modu

Her stdin satiri bir CDP komutudur; yanitlar stdout'a `CDP <json>` onekiyle,
olaylar `EVT <json>` onekiyle yazilir:

```bash
printf '%s\n' \
  '{"id":1,"method":"Browser.getVersion"}' \
  '{"id":2,"method":"Runtime.evaluate","params":{"expression":"6*7","returnByValue":true}}' \
  | ./vc
```

Sayfa-seviyesi domain'ler (`Page`, `Runtime`, `Network`, `Input`, `DOM`,
`Accessibility`, ...) oturum ister. `vc` gerektiginde ilk sayfa hedefine
`Target.attachToTarget` ile baglanip `sessionId` otomatik ekler; elle
sessionId vermek isterseniz komuta `"sessionId":"..."` ekleyin.

## Protokol

1. `GET /json/version` -> `webSocketDebuggerUrl` (tarayici seviyesi uc).
2. RFC6455 el sikisigi: `Sec-WebSocket-Key` (16 rastgele bayt, base64) ve
   `Sec-WebSocket-Accept` dogrulamasi (SHA-1 + base64, dahili implementasyon).
3. CDP mesajlari maskeli metin cerceveleriyle gonderilir (istemci cerceveleri
   RFC'e gore maskelidir).

Uygulama icinde kullanilanlar: SHA-1, base64, TCP/HTTP/WS — harici bagimlilik
yoktur.

## Neden var

Kahin MCP'si `engine="external"` ile ayni ucu kullanir. `vc` ise **kahin
olmadan** calisan, sifir bagimlilikli bir yoldur: bir kabuk betigi, bir cron
isigi ya da baska bir ajan tarayiciyi dogrudan surulebilir.

## Dogrulama

```bash
bash ../analysis/test_vc_agent.sh
```
