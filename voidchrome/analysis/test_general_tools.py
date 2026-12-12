#!/usr/bin/env python
"""external motoru ile PILOT/TRAINMAN/DEJA_VU genel araclarinin canli testi."""
import asyncio
import json
import sys

sys.path.insert(0, "/home/void0x14/Belgeler/mcp-projelerim/cdp-kahin-mcp")

from kahin import _state as state
from kahin.tools.pilot import browser_start, browser_stop, navigate, extract, evaluate


async def main() -> int:
    print("1) browser_start(engine='external', mode='ağırbaş')")
    out = await browser_start(engine="external", mode="ağırbaş")
    d = json.loads(out)
    print("   status:", d.get("status"), "| engine:", d.get("engine"),
          "| state_mode:", d.get("state_mode"), "| port:", d.get("port"))
    if d.get("error"):
        print("   HATA:", d.get("error"), d.get("code")); return 1

    print("\n2) navigate -> data: URL")
    out = await navigate(url="data:text/html,<title>GENEL</title><h1 id='x'>Merhaba</h1>")
    print("   ", out.replace("\n", " ")[:220])

    print("\n3) extract -> sayfa metni")
    out = await extract()
    print("   ", out.replace("\n", " ")[:220])

    print("\n4) evaluate -> document.title")
    out = await evaluate(expression="document.title")
    print("   ", out.replace("\n", " ")[:200])

    print("\n5) TRAINMAN: kahin_list_sessions")
    from kahin.tools.trainman import list_sessions
    out = await list_sessions()
    print("   ", out.replace("\n", " ")[:260])

    print("\n6) DEJA_VU: kahin_get_console")
    from kahin.tools.dejavu import get_console
    out = await get_console()
    print("   ", out.replace("\n", " ")[:200])

    print("\n7) browser_stop")
    out = await browser_stop()
    print("   ", out[:120])

    import httpx
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get("http://127.0.0.1:9222/json/version")
            print(f"   tarayici hâlâ ayakta: HTTP {r.status_code} ✓ (kapatilmadi)")
    except Exception as exc:
        print(f"   HATA: {exc}")

    print("\nGENEL ARACLAR TESTI: BASARILI")
    return 0


sys.exit(asyncio.run(main()))
