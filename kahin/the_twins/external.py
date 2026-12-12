"""the_twins/external.py — External Engine (harici tarayıcıya bağlanır).

Kahin'in tarayıcıdan bağımsız (browser-agnostic) motoru.

Diğer motorlar bir *alt süreç* başlatır: Obscura kendi headless tarayıcısını,
Mirage/Camoufox kendi Firefox'ını. External motor hiçbir şey başlatmaz —
dışarıda zaten çalışan, CDP konuşan bir tarayıcıya **bağlanır**. Bu yüzden:

* hiçbir fingerprint üretilmez (BrowserForge/BrowserCamoufox devre dışıdır),
* hiçbir profil oluşturulmaz veya silinmez — profil kullanıcının kendisine aittir,
* ``kahin_browser_stop`` tarayıcıyı **kapatmaz**, sadece CDP oturumunu düşürür,
* stealth/insanlaştırma/geoip/proxy katmanlarına hiç dokunulmaz.

Sözleşme: dış tarayıcının CDP uç noktası ``http://127.0.0.1:<port>`` üzerinde
``/json/version`` ile keşfedilir; tarayıcı seviyesi WebSocket adresi
``webSocketDebuggerUrl`` alanından alınır. Chrome 136+ bu uç noktayı
``--remote-debugging-port`` bayrağı olmadan da yayınlar (Void0x14 yamaları).
"""

from __future__ import annotations

from typing import Any

import httpx

from kahin.the_twins.chassis import BrowserEngine, EngineContext

#: CDP uç noktası keşfi için denenecek varsayılan portlar. Birincisi
#: Void0x14 yamalı Chrome'un sabit kontrol kanalı portudur.
DEFAULT_PORTS: tuple[int, ...] = (9222,)

_DISCOVERY_TIMEOUT = 3.0


class External(BrowserEngine):
    """Dışarıda çalışan bir CDP tarayıcısına bağlanan motor.

    Bu motor tarayıcı sürecine sahip değildir: ``_process`` her zaman
    ``None`` kalır ve ``stop()`` yalnızca WebSocket'i kapatır. Kullanıcının
    tarayıcısı kahin tarafından kapatılmaz.
    """

    #: Görsel yetenekler (ekran görüntüsü, giriş, erişilebilirlik) gerçek
    #: Chrome üzerinde CDP ile doğrudan çalışır; Obscura'nın aksine Mirage'a
    #: yükseltilmesi gerekmez.
    native_visual = True

    def __init__(self) -> None:
        super().__init__()
        self._port: int | None = None
        self._ws_url: str | None = None
        self._state_mode: str | None = None

    @property
    def port(self) -> int | None:
        """Bağlanılan dış tarayıcının CDP portu."""
        return self._port

    async def start(self, headless: bool = True, port: int = 0, **kwargs: Any) -> EngineContext:
        """CDP uç noktasını keşfet, tarayıcı seviyesi WebSocket'e bağlan.

        ``port`` verilmezse (0) varsayılan portlar denenir. Bulunamazsa
        tarayıcı dışarıdan başlatılmaz; hata ``external_cdp_unreachable``
        olarak bildirilir.
        """
        del headless  # Dış tarayıcının görünürlüğü bize ait değil.
        candidates = [port] if port else list(DEFAULT_PORTS)
        last_error: Exception | None = None
        for candidate in candidates:
            try:
                ws_url, resolved_port = await self._discover(candidate)
            except Exception as exc:  # noqa: BLE001 - bir sonraki porta geç
                last_error = exc
                continue
            self._ws_url = ws_url
            self._port = resolved_port
            break
        else:
            raise RuntimeError(
                "external_cdp_unreachable: no CDP browser found on "
                + ", ".join(str(p) for p in candidates)
                + f" ({last_error})"
            )

        await self._connect_ws(self._ws_url)
        await self._create_target("about:blank")
        await self.send_cdp("Page", "enable")
        await self.send_cdp("Runtime", "enable")
        return EngineContext(
            engine_name="external",
            ws_url=self._ws_url,
            session_id=self._session_id,
            meta={"port": self._port, "owned": False},
        )

    async def _discover(self, port: int) -> tuple[str, int]:
        """``/json/version`` üzerinden tarayıcı seviyesi WS adresini çöz."""
        async with httpx.AsyncClient(timeout=_DISCOVERY_TIMEOUT) as client:
            resp = await client.get(f"http://127.0.0.1:{port}/json/version")
            resp.raise_for_status()
            payload = resp.json()
        ws_url = payload.get("webSocketDebuggerUrl")
        if not isinstance(ws_url, str) or not ws_url:
            raise RuntimeError(f"no webSocketDebuggerUrl on port {port}")
        return ws_url, port

    async def call(
        self, method: str, params: dict[str, Any] | None = None, session_id: str | None = None
    ) -> dict[str, Any]:
        """CDP: ``Domain.method`` token'ını domain/command çiftine katla."""
        del session_id  # CDP oturumu motorun kendi oturum modelinde.
        domain, _, command = method.partition(".")
        return await self.send_cdp(domain, command, params)

    def is_alive(self) -> bool:
        """WebSocket takılı ve okuyucu ölü değilse canlı."""
        return not self._dead and self._ws is not None

    def on_death(self, callback) -> None:
        self._death_callbacks.append(callback)  # type: ignore[arg-type]

    async def list_pages(self) -> list[dict[str, Any]]:
        """Açık sayfa hedeflerini CDP üzerinden listele."""
        result = await self.send_cdp("Target", "getTargets")
        infos = result.get("targetInfos") or []
        return [
            {
                "targetId": info.get("targetId"),
                "type": info.get("type"),
                "title": info.get("title"),
                "url": info.get("url"),
            }
            for info in infos
            if isinstance(info, dict) and info.get("type") == "page"
        ]
