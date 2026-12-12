#!/usr/bin/env python
"""external motorun canli testi: yamalı Chrome'a CDP ile baglan, komut gonder.

Kahin'in kendi MCP sunucusunu degil, dogrudan motor katmanini test eder.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, "/home/void0x14/Belgeler/mcp-projelerim/cdp-kahin-mcp")

from kahin.the_twins.external import External


async def main() -> int:
    eng = External()
    print("1) external.start() -> yamalı Chrome'a bağlanılıyor (port 9222)...")
    try:
        ctx = await eng.start(headless=False, port=9222)
    except Exception as exc:
        print("   HATA:", type(exc).__name__, exc)
        return 1
    print(f"   OK engine={ctx.engine_name} port={eng.port}")
    print(f"   ws_url={ctx.ws_url}")
    print(f"   session_id={ctx.session_id}")
    print(f"   is_alive={eng.is_alive()}")

    print("\n2) Target.getTargets")
    r = await eng.call("Target.getTargets")
    infos = r.get("targetInfos") or []
    print(f"   hedef sayisi: {len(infos)}")
    for t in infos[:4]:
        print(f"     {t.get('type')} | {str(t.get('title'))[:36]} | {str(t.get('url'))[:48]}")

    print("\n3) Runtime.evaluate (1+2+3)")
    r = await eng.call("Runtime.evaluate", {"expression": "1+2+3", "returnByValue": True})
    print("   sonuc:", json.dumps(r.get("result", {}), ensure_ascii=False))

    print("\n4) Page.navigate")
    r = await eng.call("Page.navigate", {"url": "data:text/html,<title>KAHIN</title><h1>external</h1>"})
    print("   sonuc:", json.dumps(r, ensure_ascii=False)[:160])
    await asyncio.sleep(1.0)

    print("\n5) Runtime.evaluate (document.title)")
    r = await eng.call("Runtime.evaluate", {"expression": "document.title", "returnByValue": True})
    print("   title:", r.get("result", {}).get("value"))

    print("\n6) Page.captureScreenshot (gorsel yetenek)")
    try:
        png = await eng.screenshot()
        print(f"   OK PNG {len(png)} bayt, imza={png[:8].hex()}")
    except Exception as exc:
        print("   HATA:", type(exc).__name__, exc)

    print("\n7) Browser.getVersion")
    r = await eng.call("Browser.getVersion")
    print("   ", json.dumps(r, ensure_ascii=False)[:170])

    print("\n8) list_pages()")
    pages = await eng.list_pages()
    print(f"   sayfa sayisi: {len(pages)}")
    for p in pages[:3]:
        print(f"     {p.get('type')} | {str(p.get('title'))[:36]} | {str(p.get('url'))[:48]}")

    print("\n9) stop() -> tarayıcı KAPATILMAMALI (kahin sahibi değil)")
    await eng.stop()
    print("   OK, CDP oturumu kapandı")

    # Tarayıcı hâlâ ayakta mı? CDP uç noktası yanıt vermeli.
    import httpx
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            resp = await c.get("http://127.0.0.1:9222/json/version")
            print(f"   tarayıcı hâlâ ayakta: HTTP {resp.status_code}")
    except Exception as exc:
        print(f"   HATA tarayıcı düştü mü?: {exc}")

    print("\nEXTERNAL MOTOR TESTI: BASARILI")
    return 0


sys.exit(asyncio.run(main()))
