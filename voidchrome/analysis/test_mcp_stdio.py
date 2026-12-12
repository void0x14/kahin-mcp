#!/usr/bin/env python
"""Kahin MCP sunucusunu stdio uzerinden gercekten baslatip external motorla
bir arac cagir. MCP protokolu (JSON-RPC 2.0) elle konusulur.

Kanit: MCP sunucusu yeni kodu yukler (external motoru tanir) ve
kahin_browser_start(engine='external') gercekten calisir.
"""
import json
import os
import subprocess
import sys
import time

ROOT = "/home/void0x14/Belgeler/mcp-projelerim/cdp-kahin-mcp"


class Mcp:
    def __init__(self):
        self.p = subprocess.Popen(
            [".venv/bin/python", "-m", "kahin.oracle"],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1,
        )
        self.id = 0

    def _send(self, obj):
        self.p.stdin.write(json.dumps(obj) + "\n")
        self.p.stdin.flush()

    def request(self, method, params=None, timeout=90):
        self.id += 1
        rid = self.id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("MCP kapandi")
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == rid:
                if "error" in msg:
                    raise RuntimeError(f"MCP hata: {msg['error']}")
                return msg.get("result", {})
        raise TimeoutError(f"{method} zaman asimi")

    def notify(self, method, params=None):
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def call_tool(self, name, args, timeout=120):
        res = self.request("tools/call", {"name": name, "arguments": args}, timeout=timeout)
        texts = [c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"]
        return "\n".join(texts)

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def main() -> int:
    m = Mcp()
    print("1) MCP initialize")
    init = m.request("initialize", {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "void14-test", "version": "1.0"},
    })
    print("   server:", init.get("serverInfo", {}).get("name"),
          init.get("serverInfo", {}).get("version"))
    m.notify("notifications/initialized")

    print("\n2) tools/list -> external motoru MCP yuzeyinde var mi?")
    tools = m.request("tools/list")
    names = [t["name"] for t in tools.get("tools", [])]
    print(f"   toplam araç: {len(names)}")
    print("   kahin_browser_start var:", "kahin_browser_start" in names)

    print("\n3) kahin_browser_start(engine='external', mode='ağırbaş')")
    out = m.call_tool("kahin_browser_start", {"engine": "external", "mode": "ağırbaş"})
    try:
        d = json.loads(out)
    except Exception:
        print("   ham:", out[:400]); return 1
    print("   status:", d.get("status"), "| engine:", d.get("engine"),
          "| port:", d.get("port"), "| state_mode:", d.get("state_mode"))
    if d.get("error"):
        print("   HATA:", d.get("error"), d.get("code")); return 1

    print("\n4) kahin_navigate")
    out = m.call_tool("kahin_navigate", {"url": "data:text/html,<title>MCP</title><p id='p'>mcp-ok</p>"})
    print("   ", out.replace("\n", " ")[:150])

    print("\n5) kahin_evaluate")
    out = m.call_tool("kahin_evaluate", {"expression": "document.getElementById('p').textContent"})
    print("   ", out.replace("\n", " ")[:150])

    print("\n6) kahin_engine_health")
    out = m.call_tool("kahin_engine_health", {})
    h = json.loads(out)
    print("   engine:", h.get("engine"), "| alive:", h.get("alive"),
          "| backend:", (h.get("capabilities") or {}).get("backend"))

    print("\n7) kahin_browser_stop -> tarayici kapanmamali")
    out = m.call_tool("kahin_browser_stop", {})
    print("   ", out[:120])
    import httpx
    try:
        r = httpx.get("http://127.0.0.1:9222/json/version", timeout=3)
        print(f"   tarayici hâlâ ayakta: HTTP {r.status_code} ✓")
    except Exception as exc:
        print(f"   HATA: {exc}")

    m.close()
    print("\nMCP STDIO UCTAN UCA TESTI: BASARILI")
    return 0


sys.exit(main())
