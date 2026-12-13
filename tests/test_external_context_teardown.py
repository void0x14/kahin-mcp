"""Chrome 150 bağlam yıkımı regresyonu (external motor).

Ölçülen hata: hâlâ canlı bir *sayfa* hedefine sahip tarayıcı bağlamı
``Target.disposeBrowserContext`` ile yok edilince Chrome tarayıcı süreci
SIGSEGV veriyor (tarayıcı ana iş parçacığı, serbest bırakılmış ``WebContents``;
çekirdek dökümünde ``rdi = 0xefefefefefefefef``). Yamalı VoidChrome
150.0.7871.114 ve yamasız upstream ikili aynı davranıyor — hata binary yama
setinden gelmiyor.

External motor bu yüzden bağlamı iki adımda yok eder: önce bağlamın kapatılabilir
hedeflerini kapatır ve bağlamdan düşmelerini bekler, sonra bağlamı gerçekten
yok eder. Uzantıların ``service_worker`` hedefleri kapatılamaz ve yıkımı bloke
etmez; onlara dokunulmaz.
"""

from __future__ import annotations

import pytest

from kahin.the_twins import external as external_module
from kahin.the_twins.external import External

pytestmark = pytest.mark.asyncio


class FakeExternal(External):
    """Gerçek WebSocket yerine komut kaydı tutan External."""

    def __init__(self, targets: list[dict], linger: int = 0) -> None:
        super().__init__()
        self.calls: list[tuple[str, str, dict]] = []
        self._targets = [dict(t) for t in targets]
        self._closed: set[str] = set()
        self._linger = linger  # closeTarget sonrası kaç getTargets turu daha görünür

    @property
    def methods(self) -> list[str]:
        return [f"{d}.{c}" for d, c, _ in self.calls]

    async def _send(self, domain, command, params=None, *, session_id=None):
        params = dict(params or {})
        self.calls.append((domain, command, params))
        if (domain, command) == ("Target", "getTargets"):
            visible = [t for t in self._targets if t["targetId"] not in self._closed]
            if self._linger > 0 and self._closed:
                self._linger -= 1
                visible = visible + [t for t in self._targets if t["targetId"] in self._closed]
            return {"targetInfos": visible}
        if (domain, command) == ("Target", "closeTarget"):
            self._closed.add(params["targetId"])
            return {"success": True}
        if (domain, command) in {
            ("Target", "disposeBrowserContext"),
            ("Browser", "removeBrowserContext"),
        }:
            return {}
        return {}


def _targets() -> list[dict]:
    return [
        {"targetId": "P1", "browserContextId": "CTX", "type": "page"},
        {"targetId": "P2", "browserContextId": "CTX", "type": "page"},
        {"targetId": "SW1", "browserContextId": "CTX", "type": "service_worker"},
        {"targetId": "D1", "type": "page"},  # varsayılan bağlam
    ]


async def test_dispose_closes_page_targets_before_teardown():
    engine = FakeExternal(_targets())
    await engine.send_cdp("Target", "disposeBrowserContext", {"browserContextId": "CTX"})

    closed = {c["targetId"] for d, cmd, c in engine.calls if cmd == "closeTarget"}
    assert closed == {"P1", "P2"}
    assert engine.methods[0] == "Target.getTargets"
    assert engine.methods[-1] == "Target.disposeBrowserContext"


async def test_service_worker_targets_are_left_alone_and_do_not_block():
    engine = FakeExternal(_targets())
    await engine.send_cdp("Target", "disposeBrowserContext", {"browserContextId": "CTX"})
    assert "SW1" not in engine._closed
    assert engine.methods[-1] == "Target.disposeBrowserContext"


async def test_default_context_target_is_left_alone():
    engine = FakeExternal(_targets())
    await engine.send_cdp("Target", "disposeBrowserContext", {"browserContextId": "CTX"})
    assert "D1" not in engine._closed


async def test_remove_browser_context_uses_same_ordering():
    engine = FakeExternal(_targets())
    await engine.send_cdp("Browser", "removeBrowserContext", {"browserContextId": "CTX"})
    assert engine.methods[-1] == "Browser.removeBrowserContext"
    assert engine.methods.index("Target.closeTarget") < engine.methods.index(
        "Browser.removeBrowserContext"
    )


async def test_empty_context_is_disposed_without_close_calls():
    engine = FakeExternal([{"targetId": "D1", "type": "page"}])
    await engine.send_cdp("Target", "disposeBrowserContext", {"browserContextId": "CTX"})
    assert "Target.closeTarget" not in engine.methods
    assert engine.methods[-1] == "Target.disposeBrowserContext"


async def test_teardown_waits_for_asynchronous_page_removal():
    """closeTarget eşzamanlı değil: hedef bir süre daha görünür kalır."""
    engine = FakeExternal(_targets(), linger=2)
    await engine.send_cdp("Target", "disposeBrowserContext", {"browserContextId": "CTX"})
    get_targets = [i for i, m in enumerate(engine.methods) if m == "Target.getTargets"]
    assert len(get_targets) >= 3, "sayfa hedefleri kaybolana kadar yoklanmalı"
    assert engine.methods[-1] == "Target.disposeBrowserContext"


async def test_missing_context_id_is_rejected():
    engine = FakeExternal(_targets())
    with pytest.raises(RuntimeError, match="requires browserContextId"):
        await engine.send_cdp("Target", "disposeBrowserContext", {})
    assert engine.methods == []


async def test_stuck_page_target_is_not_disposed(monkeypatch):
    """Sayfa takılı kalırsa tarayıcıyı öldürmek yerine açık hata dön."""
    monkeypatch.setattr(external_module, "_TEARDOWN_TARGET_TIMEOUT", 0.05)
    engine = FakeExternal(_targets(), linger=10_000)
    with pytest.raises(RuntimeError, match="refusing to dispose"):
        await engine.send_cdp("Target", "disposeBrowserContext", {"browserContextId": "CTX"})
    assert "Target.disposeBrowserContext" not in engine.methods


async def test_other_commands_bypass_the_guard():
    engine = FakeExternal(_targets())
    await engine.send_cdp("Target", "createTarget", {"url": "about:blank"})
    assert engine.methods == ["Target.createTarget"]
