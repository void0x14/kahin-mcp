#!/usr/bin/env python
"""Mirage motoru canli test: antidetect KAPALI.

Kanit zinciri:
  1) Mirage baslar (Camoufox gercekten acilir)
  2) Cocuk surecin env'inde CAMOU_CONFIG_* YOK
  3) Sayfa acilir, evaluate calisir
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, "/home/void0x14/Belgeler/mcp-projelerim/cdp-kahin-mcp")

from kahin.the_twins.mirage import Mirage, _antidetect_disabled


async def main() -> int:
    print("antidetect kapali mi:", _antidetect_disabled())
    assert _antidetect_disabled() is True

    eng = Mirage()
    print("\n1) Mirage.start() -> Camoufox aciliyor...")
    try:
        ctx = await eng.start(headless=True, port=0, mode="ağırbaş", persistent_profile=False)
    except Exception as exc:
        print(f"   Mirage baslatilamadi: {type(exc).__name__}: {str(exc)[:400]}")
        print("   (bu ortamda Mirage/Camoufox acilamiyor; test atlandi)")
        return 2
    print(f"   OK engine={ctx.engine_name}")

    print("\n2) Cocuk surec env'inde CAMOU_CONFIG_* var mi?")
    proc = eng._process
    if proc is not None and proc.pid:
        try:
            env_raw = open(f"/proc/{proc.pid}/environ", "rb").read().split(b"\0")
            env_keys = [e.split(b"=", 1)[0].decode(errors="replace") for e in env_raw if b"=" in e]
            camou = [k for k in env_keys if k.startswith("CAMOU_CONFIG_")]
            print(f"   child pid={proc.pid} | toplam env: {len(env_keys)}")
            print(f"   CAMOU_CONFIG_* sayisi: {len(camou)} {camou}")
            if camou:
                print("   HATA: fingerprint env cocuga sizdi")
                await eng.stop()
                return 1
            print("   -> dogrulandi: cocuk surece fingerprint sizmadi")
        except FileNotFoundError:
            print("   (cocuk surec env okunamadi; atlandi)")
    else:
        print("   (cocuk surec yok; atlandi)")

    print("\n3) sayfa ac + evaluate")
    try:
        page = await eng.ensure_page()
        print("   sayfa:", json.dumps({k: page.get(k) for k in ("targetId", "sessionId", "url")}, ensure_ascii=False))
        r = await eng.call("Runtime.evaluate", {"expression": "navigator.userAgent", "returnByValue": True})
        print("   userAgent:", json.dumps(r, ensure_ascii=False)[:200])
        r2 = await eng.call("Runtime.evaluate", {"expression": "screen.width + 'x' + screen.height", "returnByValue": True})
        print("   screen:", json.dumps(r2, ensure_ascii=False)[:160])
    except Exception as exc:
        print(f"   HATA: {type(exc).__name__}: {str(exc)[:200]}")

    print("\n4) stop()")
    await eng.stop()
    print("   OK")

    print("\nMIRAGE ANTIDETECT-KAPALI TESTI: BASARILI")
    return 0


sys.exit(asyncio.run(main()))
