#!/usr/bin/env python3
"""captcha_worker.py — isolated CAPTCHA solver process (CPython 3.11).

The solver stack (hcaptcha-challenger + recognizer) pins numpy 1.x and an
onnxruntime build that cannot share the main Kahin venv (Python 3.13, numpy 2).
This file is executed by the dedicated interpreter instead of being imported,
so it must not import the kahin package.

Wire protocol: one JSON request on stdin, one JSON result written to the
result_path named in that request (and echoed as a marker line). Browser
access is CDP only: the worker attaches to the user's already-running Chrome
and never launches a profile of its own.

Actions
-------
status      report runtime + model + CDP health (no solver imports)
hcaptcha    solve an hCaptcha widget (optionally with rqdata rewriting,
            mirroring Botright's mock_captcha)
recaptcha   solve a reCAPTCHA v2 widget through recognizer's AsyncChallenger
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import traceback
import urllib.request
from pathlib import Path
from typing import Any

CDP_URL = os.environ.get("KAHIN_CAPTCHA_CDP", "http://127.0.0.1:9222").rstrip("/")
CACHE_DIR = Path(os.environ.get("KAHIN_CAPTCHA_CACHE", "~/.local/share/kahin/captcha-cache")).expanduser()
TMP_DIR = Path(os.environ.get("KAHIN_CAPTCHA_TMP", "~/.local/share/kahin/captcha-tmp")).expanduser()
RESULT_MARKER = "KAHIN_CAPTCHA_RESULT "


def log(message: str) -> None:
    print(f"[captcha-worker] {message}", flush=True)


def http_json(url: str, timeout: float = 6.0) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode())


def close_blank_pages() -> list[str]:
    """Drop empty-URL page targets before connecting.

    Playwright's connect_over_cdp auto-attaches to every target; a tab with no
    URL whose renderer died keeps the attach handshake waiting forever. Such a
    tab is blank by definition, so closing it loses nothing.
    """
    try:
        targets = http_json(f"{CDP_URL}/json/list")
    except Exception as exc:  # noqa: BLE001 - diagnostics only
        log(f"target scan skipped: {exc}")
        return []
    closed: list[str] = []
    for target in targets:
        if target.get("type") != "page" or (target.get("url") or "").strip():
            continue
        target_id = target.get("id")
        if not target_id:
            continue
        try:
            urllib.request.urlopen(f"{CDP_URL}/json/close/{target_id}", timeout=5).read()
            closed.append(target_id)
        except Exception as exc:  # noqa: BLE001
            log(f"close {target_id[:8]} failed: {exc}")
    return closed


async def target_id_of(context: Any, page: Any) -> str | None:
    """Resolve a Playwright page back to its CDP target id."""
    try:
        session = await context.new_cdp_session(page)
    except Exception:  # noqa: BLE001 - not every page accepts a session
        return None
    try:
        info = await session.send("Target.getTargetInfo")
        return (info.get("targetInfo") or {}).get("targetId")
    except Exception:  # noqa: BLE001
        return None
    finally:
        try:
            await session.detach()
        except Exception:  # noqa: BLE001
            pass


async def pick_page(context: Any, target_id: str | None, url_match: str | None) -> tuple[Any, str]:
    pages = [page for page in context.pages if not page.is_closed()]
    if not pages:
        raise RuntimeError("CDP context has no open page; open a tab first")
    if target_id:
        for page in pages:
            if await target_id_of(context, page) == target_id:
                return page, "target_id"
        raise RuntimeError(f"target_id {target_id} not found among open pages")
    if url_match:
        for page in reversed(pages):
            if url_match in (page.url or ""):
                return page, "url_match"
        raise RuntimeError(f"no open page URL contains {url_match!r}")
    for page in reversed(pages):
        if (page.url or "").startswith(("http://", "https://")):
            return page, "newest"
    return pages[-1], "only"


async def open_target(context: Any, request: dict[str, Any]) -> tuple[Any, str, bool]:
    """Return (page, selection, opened_new_tab)."""
    site_url = request.get("page_url") or request.get("site_url")
    if request.get("sitekey") and not site_url:
        site_url = f"https://accounts.hcaptcha.com/demo?sitekey={request['sitekey']}"
    if not request.get("target_id") and not request.get("url_match") and site_url and request.get("new_page", True):
        page = await context.new_page()
        await page.goto(site_url, wait_until="domcontentloaded", timeout=60000)
        return page, "new_page", True
    page, selection = await pick_page(context, request.get("target_id"), request.get("url_match"))
    if site_url and page.url != site_url:
        await page.goto(site_url, wait_until="domcontentloaded", timeout=60000)
        selection = f"{selection}+navigated"
    return page, selection, False


async def install_rqdata_mock(page: Any, rq_data: str) -> dict[str, Any]:
    """Botright mock_captcha: replay getcaptcha with a caller-supplied rqdata."""
    stats = {"intercepted": 0, "rewritten": 0, "failed": 0}

    async def mock_json(route: Any, request: Any) -> None:
        stats["intercepted"] += 1
        if "hcaptcha" not in request.url or "getcaptcha" not in request.url:
            await route.continue_()
            return
        try:
            payload = dict(request.post_data_json or {})
        except Exception:  # noqa: BLE001 - form-encoded payloads
            payload = {}
        if rq_data:
            payload["rqdata"] = rq_data
            payload["hl"] = "en"
        try:
            response = await page.request.post(request.url, form=payload, headers=request.headers)
            await route.fulfill(response=response)
            stats["rewritten"] += 1
        except Exception as exc:  # noqa: BLE001
            stats["failed"] += 1
            log(f"rqdata rewrite failed: {exc}")
            await route.continue_()

    await page.route("**/getcaptcha/**", mock_json)
    return stats


async def inject_token(page: Any, token: str) -> dict[str, Any]:
    """Write the token into the widget response field and fire its callback.

    Google/hCaptcha normally invoke the site callback from inside the widget
    iframe. When the solver returns a token out-of-band the site's own JS never
    hears about it, so the response textarea stays empty and data-callback is
    never called. This mirrors what a successful interactive solve leaves
    behind, nothing more.
    """
    expression = """(token) => {
      const fields = Array.from(document.querySelectorAll(
        'textarea[name="h-captcha-response"], textarea[name="g-recaptcha-response"], ' +
        'input[name="h-captcha-response"], input[name="g-recaptcha-response"]'
      ));
      for (const el of fields) {
        el.value = token;
        el.dispatchEvent(new Event('input', {bubbles: true}));
        el.dispatchEvent(new Event('change', {bubbles: true}));
      }
      const widget = document.querySelector('.h-captcha, .g-recaptcha, [data-hcaptcha-widget-id], [data-sitekey]');
      const callback = widget ? widget.getAttribute('data-callback') : null;
      let callbackCalled = false;
      if (callback && typeof window[callback] === 'function') {
        window[callback](token);
        callbackCalled = true;
      }
      return {fields: fields.length, callback: callback, callback_called: callbackCalled};
    }"""
    return await page.evaluate(expression, token)


def hcaptcha_present_js() -> str:
    return """() => {
      const sel = [
        'iframe[src*="hcaptcha"]', '.h-captcha', '[data-hcaptcha-widget-id]',
        'textarea[name="h-captcha-response"]', 'div[data-sitekey]'
      ];
      const node = document.querySelector('.h-captcha, [data-hcaptcha-widget-id], div[data-sitekey]');
      return {
        widget: sel.some(s => !!document.querySelector(s)),
        api: typeof window.hcaptcha !== 'undefined',
        sitekey: node ? node.getAttribute('data-sitekey') : null
      };
    }"""


async def solve_hcaptcha(browser: Any, request: dict[str, Any]) -> dict[str, Any]:
    from hcaptcha_challenger.agents import AgentT

    context = browser.contexts[0]
    page, selection, opened = await open_target(context, request)
    resolved_target = await target_id_of(context, page)
    await page.wait_for_timeout(int(request.get("settle_ms", 2500)))

    presence = await page.evaluate(hcaptcha_present_js())
    if not (presence.get("widget") or presence.get("api")):
        return {
            "ok": False,
            "code": "captcha_not_found",
            "error": "no hCaptcha widget on the selected page",
            "page_url": page.url,
            "target_id": resolved_target,
            "presence": presence,
            "opened_new_tab": opened,
        }

    rq_stats = None
    if request.get("rqdata"):
        rq_stats = await install_rqdata_mock(page, str(request["rqdata"]))

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    agent = AgentT.from_page(page=page, tmp_dir=TMP_DIR, self_supervised=True)
    await agent.handle_checkbox()

    retries = max(1, min(int(request.get("max_retries", 8)), 20))
    statuses: list[dict[str, Any]] = []
    token: str | None = None
    for attempt in range(1, retries + 1):
        started = time.time()
        result = await agent.execute()
        label = str(result).rsplit(".", 1)[-1]
        statuses.append({"attempt": attempt, "status": label, "seconds": round(time.time() - started, 2)})
        if label == "CHALLENGE_SUCCESS":
            if agent.cr:
                token = agent.cr.generated_pass_UUID
            break
        if label == "CHALLENGE_BACKCALL":
            await page.wait_for_timeout(600)
            try:
                frame = page.frame_locator(agent.HOOK_CHALLENGE)
                await frame.locator("//div[@class='refresh button']").click(timeout=4000)
            except Exception as exc:  # noqa: BLE001 - refresh optional
                statuses.append({"attempt": attempt, "refresh_error": str(exc)[:160]})
        else:
            await page.wait_for_timeout(900)

    injection = await inject_token(page, token) if (token and request.get("inject")) else None
    payload = {
        "ok": bool(token),
        "code": "solved" if token else "retries_exhausted",
        "token": token,
        "token_len": len(token) if token else 0,
        "statuses": statuses,
        "page_url": page.url,
        "target_id": resolved_target,
        "selection": selection,
        "opened_new_tab": opened,
        "rqdata_mock": rq_stats,
        "injection": injection,
    }
    if not token:
        payload["error"] = f"hCaptcha token not obtained after {retries} attempt(s)"
    return payload


def recaptcha_present_js() -> str:
    return """() => {
      const frames = Array.from(document.querySelectorAll('iframe')).map(f => f.src || '');
      const node = document.querySelector('.g-recaptcha, [data-sitekey]');
      return {
        anchor: frames.some(src => src.indexOf('recaptcha/api2/anchor') >= 0 || src.indexOf('recaptcha/enterprise/anchor') >= 0),
        challenge: frames.some(src => src.indexOf('recaptcha/api2/bframe') >= 0 || src.indexOf('recaptcha/enterprise/bframe') >= 0),
        grecaptcha: typeof window.grecaptcha !== 'undefined',
        sitekey: node ? node.getAttribute('data-sitekey') : null
      };
    }"""


async def solve_recaptcha(browser: Any, request: dict[str, Any]) -> dict[str, Any]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    # recognizer's Detector loads YOLO("yolov8m-seg.pt") relative to the CWD.
    os.chdir(CACHE_DIR)
    from recognizer.agents.playwright import AsyncChallenger

    context = browser.contexts[0]
    page, selection, opened = await open_target(context, request)
    resolved_target = await target_id_of(context, page)
    await page.wait_for_timeout(int(request.get("settle_ms", 2500)))

    presence = await page.evaluate(recaptcha_present_js())
    if not (presence.get("anchor") or presence.get("grecaptcha") or presence.get("challenge")):
        return {
            "ok": False,
            "code": "captcha_not_found",
            "error": "no reCAPTCHA widget on the selected page",
            "page_url": page.url,
            "target_id": resolved_target,
            "presence": presence,
            "opened_new_tab": opened,
        }

    token = await AsyncChallenger(page).solve_recaptcha()
    ok = isinstance(token, str) and len(token) > 20
    injection = await inject_token(page, token) if (ok and request.get("inject")) else None
    return {
        "ok": ok,
        "code": "solved" if ok else "solver_returned_no_token",
        "token": token if ok else None,
        "token_len": len(token) if ok else 0,
        "solver_result": None if ok else str(token)[:300],
        "page_url": page.url,
        "target_id": resolved_target,
        "selection": selection,
        "injection": injection,
        "opened_new_tab": opened,
        "error": None if ok else "reCAPTCHA solver returned no usable token",
    }


def status_payload() -> dict[str, Any]:
    import importlib.util

    def spec(name: str) -> bool:
        try:
            return importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            return False

    def size(path: Path) -> int:
        try:
            return path.stat().st_size
        except OSError:
            return 0

    models_dir = Path(sys.prefix) / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages" / "hcaptcha_challenger" / "onnx" / "models"
    assets = list((models_dir / "_assets").glob("*.json")) if models_dir.exists() else []
    try:
        product = http_json(f"{CDP_URL}/json/version").get("Browser")
    except Exception as exc:  # noqa: BLE001
        product = f"unreachable: {exc}"
    return {
        "ok": True,
        "code": "ready",
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "venv_prefix": sys.prefix,
        "cdp": {"url": CDP_URL, "browser": product},
        "modules": {
            name: spec(name)
            for name in ("playwright", "hcaptcha_challenger", "onnxruntime", "recognizer", "torch", "ultralytics", "numpy")
        },
        "models": {
            "dir": str(models_dir),
            "objects_yaml_bytes": size(models_dir / "objects.yaml"),
            "asset_indexes": [str(path) for path in assets],
            "yolo_seg_bytes": size(CACHE_DIR / "yolov8m-seg.pt"),
        },
        "dirs": {"cache": str(CACHE_DIR), "tmp": str(TMP_DIR), "cache_exists": CACHE_DIR.exists(), "tmp_exists": TMP_DIR.exists()},
    }


async def dispatch(request: dict[str, Any]) -> dict[str, Any]:
    action = request.get("action", "status")
    if action == "status":
        return status_payload()

    from playwright.async_api import async_playwright

    closed = close_blank_pages()
    if closed:
        log(f"closed {len(closed)} blank page target(s)")
    playwright = await async_playwright().start()
    browser = None
    try:
        browser = await playwright.chromium.connect_over_cdp(CDP_URL, timeout=int(request.get("connect_timeout_ms", 90000)))
        if not browser.contexts:
            raise RuntimeError("CDP browser exposed no contexts")
        if action == "hcaptcha":
            payload = await solve_hcaptcha(browser, request)
        elif action == "recaptcha":
            payload = await solve_recaptcha(browser, request)
        else:
            payload = {"ok": False, "code": "unknown_action", "error": f"unknown action {action!r}"}
        payload["blank_targets_closed"] = len(closed)
        return payload
    finally:
        if browser is not None:
            try:
                await browser.close()  # drops the CDP connection, never closes Chrome
            except Exception:  # noqa: BLE001
                pass
        await playwright.stop()


def main() -> int:
    started = time.time()
    request_path = sys.argv[1] if len(sys.argv) > 1 else None
    if request_path:
        request = json.loads(Path(request_path).read_text())
    else:
        request = json.loads(sys.stdin.read() or "{}")
    result_path = request.get("result_path")
    try:
        payload = asyncio.run(dispatch(request))
    except Exception as exc:  # noqa: BLE001 - every failure must reach the bridge
        payload = {
            "ok": False,
            "code": "worker_exception",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc()[-4000:],
        }
    payload["action"] = request.get("action", "status")
    payload["elapsed_s"] = round(time.time() - started, 2)
    payload["pid"] = os.getpid()
    text = json.dumps(payload, indent=2, default=str)
    if result_path:
        Path(result_path).write_text(text)
        print(RESULT_MARKER + result_path, flush=True)
    else:
        print(text, flush=True)
    return 0 if payload.get("ok") else 3


if __name__ == "__main__":
    sys.exit(main())
