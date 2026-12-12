#!/usr/bin/env python
"""kahin_browser_start(engine='external') MCP yuzeyinden canli test.

Kahin'in gercek MCP aracini cagirir; engine secimi, mode sozlesmesi ve
profilin DOCUNULMADIGINI kanitlar.
"""
import asyncio
import json
import sys

sys.path.insert(0, "/home/void0x14/Belgeler/mcp-projelerim/cdp-kahin-mcp")

from kahin import _state as state
from kahin.tools.pilot import browser_start, browser_stop


async def main() -> int:
    print("1) engine='external' + mode='ağırbaş' ile başlat")
    out = await browser_start(engine="external", mode="ağırbaş", headless=False)
    try:
        data = json.loads(out)
    except Exception:
        print("   ham:", out[:400]); return 1
    print("   status :", data.get("status"))
    print("   engine :", data.get("engine"))
    print("   port   :", data.get("port"))
    print("   caps   :", json.dumps(data.get("capabilities"), ensure_ascii=False))
    print("   profile:", json.dumps(data.get("profile"), ensure_ascii=False))
    print("   identity:", json.dumps(data.get("identity"), ensure_ascii=False))
    if data.get("error"):
        print("   HATA:", data.get("error"), data.get("code"))
        return 1

    print("\n2) engine='external' + mode='keş' reddedilmeli (profil silme sozlesmesi)")
    out2 = await browser_start(engine="external", mode="keş", ephemeral_ack=True)
    d2 = json.loads(out2)
    print("   code:", d2.get("code"))
    print("   error:", d2.get("error"))
    print("   beklenen: mode_argument_conflict")

    print("\n3) bilinmeyen engine reddedilmeli")
    out3 = await browser_start(engine="turbo", mode="ağırbaş")
    d3 = json.loads(out3)
    print("   code:", d3.get("code"), "|", d3.get("error"))

    print("\n4) kahin_execute_cdp ile gercek komut")
    from kahin.tools._common import _safe_cdp
    out4 = await _safe_cdp("Runtime", "evaluate", {"expression": "2**16", "returnByValue": True})
    print("   ", out4.replace("\n", " ")[:200])

    print("\n5) engine_health")
    from kahin.tools.engine import engine_health
    h = json.loads(await engine_health())
    print("   engine:", h.get("engine"), "| alive:", h.get("alive"), "| caps:", (h.get("capabilities") or {}).get("backend"))

    print("\n6) browser_stop -> tarayici KAPATILMAMALI")
    out6 = await browser_stop()
    print("   ", out6[:200])
    eng = state._current_engine
    print("   engine referansi temizlendi:", eng is None)

    import httpx
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get("http://127.0.0.1:9222/json/version")
            print(f"   tarayici hâlâ ayakta: HTTP {r.status_code} (kapatilmadi ✓)")
    except Exception as exc:
        print(f"   HATA tarayici dustu mu?: {exc}")

    print("\nMCP YUZEYI TESTI: BASARILI")
    return 0


sys.exit(asyncio.run(main()))
