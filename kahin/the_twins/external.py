"""the_twins/external.py — External Engine (harici tarayıcıya bağlanır).

Kahin'in tarayıcıdan bağımsız (browser-agnostic) motoru.

Diğer motorlar bir *alt süreç* başlatır: Obscura kendi headless tarayıcısını,
Mirage/Camoufox kendi Firefox'ını. External motor hiçbir şey başlatmaz —
dışarıda zaten çalışan, CDP konuşan bir tarayıcıya **bağlanır**. Bu yüzden:

* hiçbir fingerprint üretilmez (BrowserForge/BrowserCamoufox devre dışıdır),
* hiçbir profil oluşturulmaz veya silinmez — profil kullanıcının kendisine aittir,
* ``kahin_browser_stop`` tarayıcıyı **kapatmaz**, sadece CDP oturumunu düşürür,
* stealth/insanlaştırma/geoip/proxy katmanlarına hiç dokunulmaz,
* bağlam yıkımı (``Target.disposeBrowserContext`` / ``Browser.removeBrowserContext``)
  Chrome'un çökertemediği sıraya çevrilir (bkz. ``send_cdp``).

Sözleşme: dış tarayıcının CDP uç noktası ``http://127.0.0.1:<port>`` üzerinde
``/json/version`` ile keşfedilir; tarayıcı seviyesi WebSocket adresi
``webSocketDebuggerUrl`` alanından alınır. Chrome 136+ bu uç noktayı
``--remote-debugging-port`` bayrağı olmadan da yayınlar (Void0x14 yamaları).
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from kahin.the_twins.chassis import ENGINE_SESSION, BrowserEngine, EngineContext

logger = logging.getLogger(__name__)

#: CDP uç noktası keşfi için denenecek varsayılan portlar. Birincisi
#: Void0x14 yamalı Chrome'un sabit kontrol kanalı portudur.
DEFAULT_PORTS: tuple[int, ...] = (9222,)

_DISCOVERY_TIMEOUT = 3.0

#: Bir tarayıcı bağlamını yok eden CDP komutları. İkisi de aynı yıkım yoluna
#: girer (``Target.disposeBrowserContext`` eski, ``Browser.removeBrowserContext``
#: yeni addır) ve ikisi de aşağıdaki sıralama onarımından geçer.
_CONTEXT_TEARDOWN: frozenset[tuple[str, str]] = frozenset(
    {
        ("Target", "disposeBrowserContext"),
        ("Browser", "removeBrowserContext"),
    }
)

#: Tarayıcı seviyesinde çalışan CDP alanları. Bunlar bir *sayfa* oturumuna
#: gönderilirse Chrome ``-32000 Not allowed`` döner (ölçüldü: ``Target``
#: üzerinde ``createBrowserContext`` oturumla reddediliyor, oturumsuz geçiyor).
_BROWSER_LEVEL_DOMAINS: frozenset[str] = frozenset({"Browser", "Schema", "SystemInfo", "Target"})

#: Bağlam yıkımını bloke *etmeyen* hedef tipleri. Uzantıların service worker
#: hedefleri kapatılamaz ve bağlam yıkımını engellemez (ölçüldü: sayfa
#: kapandıktan sonra 4 service_worker hedefiyle dispose 5/5 temiz). Liste bilinçli
#: olarak "zararsızlar" biçiminde: tanınmayan bir tip bekleme tarafında kalır,
#: yani yanlış tarafa düşerse tarayıcıyı öldürmek yerine yıkım reddedilir.
_HARMLESS_TARGET_TYPES: frozenset[str] = frozenset(
    {"browser", "service_worker", "shared_worker", "worker"}
)

#: Bağlam yıkımı, hedeflerinin kaybolmasını bu kadar bekler. ``Target.closeTarget``
#: eşzamanlı değildir: hedef ancak renderer kapandıktan sonra bağlamdan düşer.
_TEARDOWN_TARGET_TIMEOUT = 3.0
_TEARDOWN_POLL_INTERVAL = 0.05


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

    async def send_cdp(
        self,
        domain: str,
        command: str,
        params: dict[str, Any] | None = None,
        *,
        session_id: Any = ENGINE_SESSION,
    ) -> dict[str, Any]:
        """CDP gönderimi + bağlam yıkımı sıralama onarımı.

        Chrome 150 (``150.0.7871.114``; yamalı VoidChrome ve yamasız upstream
        ikili aynı şekilde) hâlâ canlı bir hedefe sahip tarayıcı bağlamını yok
        ederken tarayıcı ana iş parçacığında SIGSEGV veriyor: off-the-record
        profil yıkımı, serbest bırakılmış ``WebContents`` üzerinden yürüyor.
        Ölçüm: hedef açıkken ``dispose`` 4/4 çöküş, hedefler kapatılıp
        kaybolmaları beklenince 6/6 temiz.

        Bu yüzden bağlam yıkımı iki adıma çevrilir: önce bağlamın hedefleri
        kapatılır ve bağlamdan düşmeleri beklenir, sonra bağlam gerçekten yok
        edilir. Bağlam yine tamamen yok olur — sızıntı yok, sözleşme aynı.
        """
        if (domain, command) in _CONTEXT_TEARDOWN:
            return await self._teardown_browser_context(domain, command, params or {})
        return await self._send(domain, command, params, session_id=session_id)

    async def _send(
        self,
        domain: str,
        command: str,
        params: dict[str, Any] | None = None,
        *,
        session_id: Any = ENGINE_SESSION,
    ) -> dict[str, Any]:
        """Tek kablo adımı: tarayıcı seviyesi alanlar oturumsuz gider.

        Testler yıkım sırasını gerçek tarayıcı olmadan sürebilsin diye ayrı
        tutulur.
        """
        if session_id is ENGINE_SESSION and domain in _BROWSER_LEVEL_DOMAINS:
            return await super().send_cdp(domain, command, params, session_id=None)
        return await super().send_cdp(domain, command, params, session_id=session_id)

    async def _teardown_browser_context(
        self, domain: str, command: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Bağlamı, hedefleri kapatıldıktan sonra yok et."""
        context_id = params.get("browserContextId")
        if not context_id:
            raise RuntimeError(f"{domain}.{command} requires browserContextId")
        closed = await self._close_context_targets(context_id)
        stuck = await self._wait_context_teardown(context_id)
        if stuck:
            raise RuntimeError(
                f"{domain}.{command}: context {context_id} still owns live "
                f"{sorted(stuck)} target(s) after {_TEARDOWN_TARGET_TIMEOUT:.1f}s; refusing to "
                "dispose it because Chrome 150 segfaults when a browser context is destroyed "
                "with live targets"
            )
        if closed:
            logger.info(
                "%s.%s: closed %d live target(s) in context %s before teardown "
                "(Chrome 150 UAF workaround)",
                domain,
                command,
                len(closed),
                context_id,
            )
        return await self._send(domain, command, params)

    async def _close_context_targets(self, context_id: str) -> list[str]:
        """Bağlamın kapatılabilir hedeflerini kapat; kapatılanları döndür."""
        closed: list[str] = []
        for target in await self._context_targets(context_id):
            if target.get("type") in _HARMLESS_TARGET_TYPES:
                continue
            target_id = target.get("targetId")
            if not target_id:
                continue
            try:
                await self._send("Target", "closeTarget", {"targetId": target_id})
                closed.append(target_id)
            except Exception as exc:  # noqa: BLE001 - hedef zaten kapanmış olabilir
                logger.debug("closeTarget %s atlandı: %s", target_id, exc)
        return closed

    async def _context_targets(self, context_id: str) -> list[dict[str, Any]]:
        """Bağlama ait hedef bilgileri."""
        infos = (await self._send("Target", "getTargets")).get("targetInfos") or []
        return [
            info
            for info in infos
            if isinstance(info, dict) and info.get("browserContextId") == context_id
        ]

    async def _wait_context_teardown(self, context_id: str) -> set[str]:
        """Yıkımı bloke eden hedeflerin kaybolmasını bekle.

        ``closeTarget`` eşzamanlı değil: hedef ancak renderer kapandıktan sonra
        bağlamdan düşer. Takılı kalan tipler kümesi döner (boş = temiz).
        """
        deadline = time.monotonic() + _TEARDOWN_TARGET_TIMEOUT
        while True:
            stuck = {
                str(target.get("type"))
                for target in await self._context_targets(context_id)
                if target.get("type") not in _HARMLESS_TARGET_TYPES
            }
            if not stuck:
                return set()
            if time.monotonic() >= deadline:
                return stuck
            await asyncio.sleep(_TEARDOWN_POLL_INTERVAL)

    def is_alive(self) -> bool:
        """WebSocket takılı ve okuyucu ölü değilse canlı."""
        return not self._dead and self._ws is not None

    def on_death(self, callback) -> None:
        self._death_callbacks.append(callback)  # type: ignore[arg-type]

    async def eval_isolated(self, expression: str, *, world_name: str = "") -> dict[str, Any]:
        """Evaluate JS in an isolated V8 world (avoids mainWorldExecution leaks)."""
        tree = await self.send_cdp("Page", "getFrameTree")
        frame_id = ((tree.get("frameTree") or {}).get("frame") or {}).get("id")
        if not frame_id:
            return await self.send_cdp("Runtime", "evaluate", {"expression": expression, "returnByValue": True})
        world = await self.send_cdp(
            "Page",
            "createIsolatedWorld",
            {"frameId": frame_id, "worldName": world_name, "grantUniveralAccess": True},
        )
        ctx_id = world.get("executionContextId")
        params: dict[str, Any] = {"expression": expression, "returnByValue": True}
        if ctx_id is not None:
            params["contextId"] = ctx_id
        return await self.send_cdp("Runtime", "evaluate", params)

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
