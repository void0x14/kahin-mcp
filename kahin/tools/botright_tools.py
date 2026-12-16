"""botright_tools.py — Engine-agnostic Botright capabilities exposed as MCP tools.

Works seamlessly on BOTH ``engine="external"`` (VoidChrome CDP on 127.0.0.1:9222)
and ``engine="mirage"`` (Camoufox/Juggler) without spawning isolated browsers.
"""

from __future__ import annotations

import asyncio
import base64
import random
from typing import Any, Literal

import orjson

from kahin import _state as state
from kahin._mcp import mcp
from kahin.botright import (
    CACHEABLE_RESOURCE_TYPES,
    IMAGE_BLOCK_PATTERNS,
    STEALTH_CHROME_FLAGS,
    USER_ACTION_LAYER_JS,
    USER_ACTION_LAYER_REMOVE_JS,
    ResponseCacheStore,
    align_fingerprint_version,
    adjust_browser_version,
    build_ua_client_hints,
    chrome_fingerprint,
    fingerprint_js,
    fingerprint_probe_js,
    fingerprint_summary,
    fingerprint_ua_override,
    humancursor_trajectory,
    resolve_ip_and_geo,
)
from kahin.humanize import bezier_trajectory, jittered_delay, resolve_key, step_delays, typing_cadence
from kahin.the_twins.mirage import Mirage
from kahin.tools._common import _DW, _RO, _RW, _healer_ref, _require_engine

_last_pos: tuple[float, float] = (12.0, 12.0)
_action_layer_script_id: str | None = None
_cache_store = ResponseCacheStore()
_cache_listener_attached_engine: Any = None
_images_blocked: bool = False

_CDP_MODIFIER_BITS = {"Alt": 1, "Control": 2, "Meta": 4, "Shift": 8}
_CDP_BUTTON_MAP = {"left": ("left", 1), "middle": ("middle", 4), "right": ("right", 2)}
_JUGGLER_BUTTON_MAP = {"left": 0, "middle": 1, "right": 2}


def _dump(payload: dict[str, Any]) -> str:
    return orjson.dumps(payload, option=orjson.OPT_INDENT_2).decode()


def _err(tool: str, message: str, code: str = "tool_failed", **extra: Any) -> str:
    return _dump({"error": message, "code": code, "tool": tool, **extra})


def _is_mirage(engine: Any) -> bool:
    return isinstance(engine, Mirage)


async def _eval_js(engine: Any, expression: str) -> Any:
    """Evaluate JS expression returning value on either External CDP or Mirage."""
    if _is_mirage(engine):
        await engine.ensure_page()
        res = await engine.call("Runtime.evaluate", {"expression": expression, "returnByValue": True})
    else:
        res = await engine.send_cdp("Runtime", "evaluate", {"expression": expression, "returnByValue": True})
    if res.get("exceptionDetails"):
        raise RuntimeError(str(res["exceptionDetails"].get("text") or "JS evaluation error"))
    return (res.get("result") or {}).get("value")


async def _dispatch_mouse(
    engine: Any,
    event_type: Literal["move", "down", "up"],
    x: float,
    y: float,
    *,
    button: Literal["left", "middle", "right"] = "left",
    click_count: int = 1,
    modifiers: list[str] | None = None,
) -> None:
    global _last_pos
    mods = modifiers or []
    if _is_mirage(engine):
        await engine.ensure_page()
        jtype = {"move": "mousemove", "down": "mousedown", "up": "mouseup"}[event_type]
        btn = _JUGGLER_BUTTON_MAP[button] if event_type != "move" else 0
        buttons = (1 << btn) if event_type == "down" else 0
        await engine.call(
            "Page.dispatchMouseEvent",
            {
                "type": jtype,
                "x": int(round(x)),
                "y": int(round(y)),
                "button": btn,
                "buttons": buttons,
                "clickCount": click_count if event_type != "move" else 0,
                "modifiers": sum(_CDP_MODIFIER_BITS.get(m, 0) for m in mods),
            },
        )
    else:
        ctype = {"move": "mouseMoved", "down": "mousePressed", "up": "mouseReleased"}[event_type]
        cbtn, cbits = _CDP_BUTTON_MAP[button]
        params: dict[str, Any] = {
            "type": ctype,
            "x": float(x),
            "y": float(y),
            "modifiers": sum(_CDP_MODIFIER_BITS.get(m, 0) for m in mods),
        }
        if event_type != "move":
            params["button"] = cbtn
            params["buttons"] = cbits if event_type == "down" else 0
            params["clickCount"] = click_count
        await engine.send_cdp("Input", "dispatchMouseEvent", params)
    _last_pos = (float(x), float(y))


async def _dispatch_key(engine: Any, event_type: Literal["down", "up"], key_name: str) -> None:
    spec = resolve_key(key_name)
    if _is_mirage(engine):
        await engine.ensure_page()
        await engine.call(
            "Page.dispatchKeyEvent",
            {
                "type": "keydown" if event_type == "down" else "keyup",
                "key": spec.key,
                "code": spec.code,
                "keyCode": spec.key_code,
                "location": spec.location,
                "text": spec.text if event_type == "down" else None,
            },
        )
    else:
        params: dict[str, Any] = {
            "type": "keyDown" if event_type == "down" else "keyUp",
            "key": spec.key,
            "code": spec.code,
            "windowsVirtualKeyCode": spec.key_code,
            "nativeVirtualKeyCode": spec.key_code,
        }
        if event_type == "down" and spec.text:
            params["text"] = spec.text
        await engine.send_cdp("Input", "dispatchKeyEvent", params)


async def _locate_element(
    engine: Any,
    selector: str,
    *,
    scroll_into_view: bool = True,
    position_x: float | None = None,
    position_y: float | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Locate element, optionally scroll into view, and return click geometry."""
    js = f"""
    (() => {{
      const el = document.querySelector({orjson.dumps(selector).decode()});
      if (!el) return {{ found: false }};
      if ({'true' if scroll_into_view else 'false'} && typeof el.scrollIntoView === "function") {{
        el.scrollIntoView({{ block: "center", inline: "center", behavior: "instant" }});
      }}
      const r = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      const visible = r.width > 0 && r.height > 0 && style.visibility !== "hidden" && style.display !== "none" && Number(style.opacity) !== 0;
      const disabled = Boolean(el.disabled);
      const checked = typeof el.checked === "boolean" ? el.checked : (el.getAttribute("aria-checked") === "true");
      return {{
        found: true,
        visible,
        disabled,
        checked,
        tag: (el.tagName || "").toLowerCase(),
        x: r.left,
        y: r.top,
        width: r.width,
        height: r.height,
      }};
    }})()
    """
    info = await _eval_js(engine, js)
    if not isinstance(info, dict) or not info.get("found"):
        raise LookupError(f"Element not found for selector: {selector!r}")
    if not force and not info.get("visible"):
        raise ValueError(f"Element is not visible: {selector!r}")
    if not force and info.get("disabled"):
        raise ValueError(f"Element is disabled: {selector!r}")
    tx = info["x"] + (float(position_x) if position_x is not None else info["width"] / 2.0)
    ty = info["y"] + (float(position_y) if position_y is not None else info["height"] / 2.0)
    info["target_x"] = round(max(0.0, tx), 2)
    info["target_y"] = round(max(0.0, ty), 2)
    return info


async def _move_humanly(
    engine: Any,
    tx: float,
    ty: float,
    *,
    curve: Literal["kahin", "humancursor"] = "kahin",
    seed: int | None = None,
    modifiers: list[str] | None = None,
) -> list[tuple[float, float]]:
    sx, sy = _last_pos
    if curve == "humancursor":
        pts = humancursor_trajectory(sx, sy, tx, ty, seed=seed)
    else:
        pts = bezier_trajectory(sx, sy, tx, ty, seed=seed)
    delays = step_delays(len(pts), base_ms=4.0, jitter_ms=2.0, seed=seed)
    for idx, (px, py) in enumerate(pts):
        await _dispatch_mouse(engine, "move", px, py, modifiers=modifiers)
        if idx < len(pts) - 1:
            await asyncio.sleep(delays[idx] / 1000.0)
    return pts


def _validate_modifiers(tool: str, modifiers: list[str] | None) -> tuple[list[str], str | None]:
    if modifiers is None:
        return [], None
    out: list[str] = []
    for m in modifiers:
        if m not in _CDP_MODIFIER_BITS:
            return [], _err(tool, f"Invalid modifier {m!r}; use Alt|Control|Meta|Shift", "invalid_argument")
        if m not in out:
            out.append(m)
    return out, None


@mcp.tool(name="kahin_proxy_sync", annotations=_RW)
async def proxy_sync(
    proxy_url: str | None = None,
    apply_timezone: bool = True,
    apply_locale: bool = True,
    apply_geolocation: bool = True,
    accuracy: float = 15.0,
    timeout: float = 6.0,
) -> str:
    """Resolve exit IP geo (via proxy or direct egress) and live-sync timezone,
    BCP-47 locale, and geolocation overrides onto the active browser (External CDP
    or Mirage). Supports all Botright proxy formats (ip:port, ip:port:user:pass,
    user:pass:ip:port, user:pass@ip:port, scheme://...)."""
    tool = "kahin_proxy_sync"
    async with _healer_ref.safe(tool, has_proxy=bool(proxy_url)):
        err = await _require_engine()
        if err:
            return err
        engine = state._current_engine
        assert engine is not None
        geo = await asyncio.to_thread(resolve_ip_and_geo, proxy_url, max(1.0, min(float(timeout), 30.0)))
        if geo.get("error"):
            return _dump({"synced": False, **geo})

        applied: dict[str, Any] = {}
        tz = geo.get("timezone") or ""
        locale = geo.get("locale") or "en-US"
        lat, lon = geo.get("latitude"), geo.get("longitude")

        if _is_mirage(engine):
            ctx_id = engine.current_browser_context_id()
            base = {"browserContextId": ctx_id} if ctx_id else {}
            if apply_timezone and tz:
                await engine.call("Browser.setTimezoneOverride", {**base, "timezoneId": tz})
                applied["timezone"] = tz
            if apply_locale and locale:
                await engine.call("Browser.setLocaleOverride", {**base, "locale": locale})
                applied["locale"] = locale
            if apply_geolocation and lat is not None and lon is not None:
                await engine.call(
                    "Browser.setGeolocationOverride",
                    {**base, "geolocation": {"latitude": lat, "longitude": lon, "accuracy": float(accuracy)}},
                )
                applied["geolocation"] = {"latitude": lat, "longitude": lon, "accuracy": float(accuracy)}
        else:
            if apply_timezone and tz:
                await engine.send_cdp("Emulation", "setTimezoneOverride", {"timezoneId": tz})
                applied["timezone"] = tz
            if apply_locale and locale:
                await engine.send_cdp("Emulation", "setLocaleOverride", {"locale": locale})
                applied["locale"] = locale
            if apply_geolocation and lat is not None and lon is not None:
                try:
                    await engine.send_cdp("Browser", "grantPermissions", {"permissions": ["geolocation"]})
                except Exception:
                    pass
                await engine.send_cdp(
                    "Emulation",
                    "setGeolocationOverride",
                    {"latitude": lat, "longitude": lon, "accuracy": float(accuracy)},
                )
                applied["geolocation"] = {"latitude": lat, "longitude": lon, "accuracy": float(accuracy)}

        return _dump({
            "synced": True,
            "engine": "mirage" if _is_mirage(engine) else type(engine).__name__.lower(),
            "geo": geo,
            "applied": applied,
        })


@mcp.tool(name="kahin_user_action_layer", annotations=_RW)
async def user_action_layer(enabled: bool = True) -> str:
    """Toggle Botright's visual user-action canvas overlay (green mousemove,
    black mousedown, blue mouseup dots) on the live page and across navigations."""
    global _action_layer_script_id
    tool = "kahin_user_action_layer"
    async with _healer_ref.safe(tool, enabled=enabled):
        err = await _require_engine()
        if err:
            return err
        engine = state._current_engine
        assert engine is not None
        if enabled:
            res = await _eval_js(engine, USER_ACTION_LAYER_JS)
            if not _is_mirage(engine) and _action_layer_script_id is None:
                try:
                    added = await engine.send_cdp(
                        "Page", "addScriptToEvaluateOnNewDocument", {"source": USER_ACTION_LAYER_JS}
                    )
                    _action_layer_script_id = added.get("identifier")
                except Exception:
                    pass
            return _dump({"enabled": True, "engine": type(engine).__name__.lower(), "result": res})
        res = await _eval_js(engine, USER_ACTION_LAYER_REMOVE_JS)
        if not _is_mirage(engine) and _action_layer_script_id:
            try:
                await engine.send_cdp(
                    "Page", "removeScriptToEvaluateOnNewDocument", {"identifier": _action_layer_script_id}
                )
            except Exception:
                pass
            _action_layer_script_id = None
        return _dump({"enabled": False, "engine": type(engine).__name__.lower(), "result": res})


@mcp.tool(name="kahin_block_images", annotations=_RW)
async def block_images(enabled: bool = True) -> str:
    """Block or unblock image resource requests to save bandwidth and speed up
    page loads (Botright block_images). Uses CDP Network.setBlockedURLs on
    External/Chrome."""
    global _images_blocked
    tool = "kahin_block_images"
    async with _healer_ref.safe(tool, enabled=enabled):
        err = await _require_engine()
        if err:
            return err
        engine = state._current_engine
        assert engine is not None
        if _is_mirage(engine):
            return _err(
                tool,
                "Persistent image blocking is supported on External/CDP Chrome; on Mirage use kahin_mirage_route.",
                "unsupported_engine",
            )
        await engine.send_cdp("Network", "enable")
        urls = list(IMAGE_BLOCK_PATTERNS) if enabled else []
        await engine.send_cdp("Network", "setBlockedURLs", {"urls": urls})
        _images_blocked = bool(enabled)
        return _dump({
            "enabled": _images_blocked,
            "patterns": len(urls),
            "engine": type(engine).__name__.lower(),
        })


@mcp.tool(name="kahin_response_cache", annotations=_RW)
async def response_cache(action: Literal["enable", "disable", "stats", "clear"] = "stats") -> str:
    """Manage bounded LRU HTTP response caching (Botright cache_responses) for
    static assets on External/CDP Chrome via CDP Fetch interception."""
    global _cache_listener_attached_engine
    tool = "kahin_response_cache"
    async with _healer_ref.safe(tool, action=action):
        if action == "stats":
            return _dump(_cache_store.stats())
        if action == "clear":
            cleared = _cache_store.clear()
            return _dump({"cleared": cleared, **_cache_store.stats()})

        err = await _require_engine()
        if err:
            return err
        engine = state._current_engine
        assert engine is not None
        if _is_mirage(engine):
            return _err(tool, "Response cache Fetch interception requires External/CDP Chrome.", "unsupported_engine")

        if action == "disable":
            _cache_store.enabled = False
            try:
                await engine.send_cdp("Fetch", "disable")
            except Exception:
                pass
            return _dump(_cache_store.stats())

        if _cache_listener_attached_engine is not engine:
            async def _on_fetch_event(evt: Any) -> None:
                if evt.method != "Fetch.requestPaused" or not _cache_store.enabled:
                    return
                p = evt.params or {}
                req_id = p.get("requestId")
                if not req_id:
                    return
                req = p.get("request") or {}
                url = str(req.get("url") or "")
                rtype = str(p.get("resourceType") or "").lower()
                is_resp = "responseStatusCode" in p
                try:
                    if not is_resp:
                        if req.get("method") == "GET" and rtype in CACHEABLE_RESOURCE_TYPES:
                            cached = _cache_store.get(url)
                            if cached is not None:
                                await engine.send_cdp(
                                    "Fetch",
                                    "fulfillRequest",
                                    {
                                        "requestId": req_id,
                                        "responseCode": cached["status"],
                                        "responseHeaders": cached["headers"],
                                        "body": cached["body_b64"],
                                    },
                                )
                                return
                        await engine.send_cdp("Fetch", "continueRequest", {"requestId": req_id})
                    else:
                        status = int(p.get("responseStatusCode") or 200)
                        if status == 200 and rtype in CACHEABLE_RESOURCE_TYPES and url:
                            body_res = await engine.send_cdp("Fetch", "getResponseBody", {"requestId": req_id})
                            body = body_res.get("body", "")
                            body_b64 = body if body_res.get("base64Encoded") else base64.b64encode(body.encode("utf-8")).decode("ascii")
                            headers = p.get("responseHeaders") or []
                            _cache_store.put(url, status=status, headers=headers, body_b64=body_b64)
                        await engine.send_cdp("Fetch", "continueResponse", {"requestId": req_id})
                except Exception:
                    try:
                        await engine.send_cdp("Fetch", "continueRequest", {"requestId": req_id})
                    except Exception:
                        pass

            await engine.on_event(_on_fetch_event)
            _cache_listener_attached_engine = engine

        _cache_store.enabled = True
        await engine.send_cdp(
            "Fetch",
            "enable",
            {
                "patterns": [
                    {"urlPattern": "*", "requestStage": "Request"},
                    {"urlPattern": "*", "requestStage": "Response"},
                ]
            },
        )
        return _dump(_cache_store.stats())


@mcp.tool(name="kahin_set_ua_hints", annotations=_RW)
async def set_ua_hints(
    user_agent: str,
    platform: str = "Linux",
    architecture: str = "x86",
    bitness: str = "64",
    platform_version: str = "6.6.0",
    model: str = "",
    mobile: bool = False,
    full_version: str | None = None,
    accept_language: str = "en-US",
    align_version: str | None = None,
) -> str:
    """Apply consistent User-Agent + full Client Hints (userAgentMetadata) to
    BOTH Emulation.setUserAgentOverride and Network.setUserAgentOverride on
    External/CDP Chrome (or Browser.setUserAgentOverride on Mirage)."""
    tool = "kahin_set_ua_hints"
    async with _healer_ref.safe(tool, platform=platform):
        err = await _require_engine()
        if err:
            return err
        engine = state._current_engine
        assert engine is not None
        ua = adjust_browser_version(user_agent, "Chrome", align_version) if align_version else user_agent
        payload = build_ua_client_hints(
            ua,
            platform=platform,
            architecture=architecture,
            bitness=bitness,
            platform_version=platform_version,
            model=model,
            mobile=mobile,
            full_version=full_version,
            accept_language=accept_language,
        )
        if _is_mirage(engine):
            ctx_id = engine.current_browser_context_id()
            params = {"userAgent": ua, **({"browserContextId": ctx_id} if ctx_id else {})}
            await engine.call("Browser.setUserAgentOverride", params)
        else:
            await engine.send_cdp("Emulation", "setUserAgentOverride", payload)
            await engine.send_cdp("Network", "setUserAgentOverride", payload)
        return _dump({"applied": True, "engine": type(engine).__name__.lower(), "override": payload})


@mcp.tool(name="kahin_human_hover", annotations=_RW)
async def human_hover(
    selector: str,
    position_x: float | None = None,
    position_y: float | None = None,
    modifiers: list[str] | None = None,
    scroll_into_view: bool = True,
    force: bool = False,
    trial: bool = False,
    curve: Literal["kahin", "humancursor"] = "kahin",
    seed: int | None = None,
) -> str:
    """Engine-agnostic humanized hover over an element (External VoidChrome & Mirage)."""
    tool = "kahin_human_hover"
    mods, mod_err = _validate_modifiers(tool, modifiers)
    if mod_err:
        return mod_err
    async with _healer_ref.safe(tool, selector=selector[:80]):
        err = await _require_engine()
        if err:
            return err
        engine = state._current_engine
        assert engine is not None
        try:
            info = await _locate_element(
                engine, selector, scroll_into_view=scroll_into_view,
                position_x=position_x, position_y=position_y, force=force,
            )
        except (LookupError, ValueError) as exc:
            return _err(tool, str(exc), "element_not_actionable")
        if trial:
            return _dump({"trial": True, "selector": selector, "target": [info["target_x"], info["target_y"]]})
        for m in mods:
            await _dispatch_key(engine, "down", m)
        pts = await _move_humanly(engine, info["target_x"], info["target_y"], curve=curve, seed=seed, modifiers=mods)
        for m in reversed(mods):
            await _dispatch_key(engine, "up", m)
        return _dump({"hovered": selector, "to": [info["target_x"], info["target_y"]], "points": len(pts), "curve": curve})


@mcp.tool(name="kahin_human_click", annotations=_DW)
async def human_click(
    selector: str,
    button: Literal["left", "middle", "right"] = "left",
    click_count: int = 1,
    delay_ms: float = 35.0,
    position_x: float | None = None,
    position_y: float | None = None,
    modifiers: list[str] | None = None,
    scroll_into_view: bool = True,
    force: bool = False,
    trial: bool = False,
    curve: Literal["kahin", "humancursor"] = "kahin",
    seed: int | None = None,
) -> str:
    """Engine-agnostic humanized click with trajectory, scroll-into-view,
    modifiers, position offset, and trial mode (External VoidChrome & Mirage)."""
    tool = "kahin_human_click"
    mods, mod_err = _validate_modifiers(tool, modifiers)
    if mod_err:
        return mod_err
    async with _healer_ref.safe(tool, selector=selector[:80]):
        err = await _require_engine()
        if err:
            return err
        engine = state._current_engine
        assert engine is not None
        try:
            info = await _locate_element(
                engine, selector, scroll_into_view=scroll_into_view,
                position_x=position_x, position_y=position_y, force=force,
            )
        except (LookupError, ValueError) as exc:
            return _err(tool, str(exc), "element_not_actionable")
        if trial:
            return _dump({"trial": True, "selector": selector, "target": [info["target_x"], info["target_y"]]})
        tx, ty = info["target_x"], info["target_y"]
        for m in mods:
            await _dispatch_key(engine, "down", m)
        pts = await _move_humanly(engine, tx, ty, curve=curve, seed=seed, modifiers=mods)
        rng = random.Random(seed)
        await asyncio.sleep(rng.uniform(0.04, 0.14))
        for n in range(1, max(1, min(int(click_count), 3)) + 1):
            await _dispatch_mouse(engine, "down", tx, ty, button=button, click_count=n, modifiers=mods)
            await asyncio.sleep(jittered_delay(max(10.0, delay_ms), 10.0, seed=seed) / 1000.0)
            await _dispatch_mouse(engine, "up", tx, ty, button=button, click_count=n, modifiers=mods)
            if n < click_count:
                await asyncio.sleep(rng.uniform(0.06, 0.12))
        for m in reversed(mods):
            await _dispatch_key(engine, "up", m)
        return _dump({"clicked": selector, "button": button, "click_count": click_count, "to": [tx, ty], "points": len(pts), "curve": curve})


@mcp.tool(name="kahin_human_dblclick", annotations=_DW)
async def human_dblclick(
    selector: str,
    button: Literal["left", "middle", "right"] = "left",
    delay_ms: float = 25.0,
    position_x: float | None = None,
    position_y: float | None = None,
    modifiers: list[str] | None = None,
    scroll_into_view: bool = True,
    force: bool = False,
    trial: bool = False,
    curve: Literal["kahin", "humancursor"] = "kahin",
    seed: int | None = None,
) -> str:
    """Engine-agnostic humanized double-click (External VoidChrome & Mirage)."""
    return await human_click(
        selector=selector,
        button=button,
        click_count=2,
        delay_ms=delay_ms,
        position_x=position_x,
        position_y=position_y,
        modifiers=modifiers,
        scroll_into_view=scroll_into_view,
        force=force,
        trial=trial,
        curve=curve,
        seed=seed,
    )


@mcp.tool(name="kahin_human_check", annotations=_DW)
async def human_check(
    selector: str,
    checked: bool = True,
    position_x: float | None = None,
    position_y: float | None = None,
    scroll_into_view: bool = True,
    force: bool = False,
    trial: bool = False,
    curve: Literal["kahin", "humancursor"] = "kahin",
    seed: int | None = None,
) -> str:
    """Engine-agnostic humanized checkbox/radio set_checked (clicks only if
    current state differs from target ``checked`` state, then verifies)."""
    tool = "kahin_human_check"
    async with _healer_ref.safe(tool, selector=selector[:80], checked=checked):
        err = await _require_engine()
        if err:
            return err
        engine = state._current_engine
        assert engine is not None
        try:
            info = await _locate_element(
                engine, selector, scroll_into_view=scroll_into_view,
                position_x=position_x, position_y=position_y, force=force,
            )
        except (LookupError, ValueError) as exc:
            return _err(tool, str(exc), "element_not_actionable")
        if bool(info.get("checked")) == bool(checked):
            return _dump({"selector": selector, "checked": bool(checked), "changed": False})
        if trial:
            return _dump({"trial": True, "selector": selector, "would_toggle_to": bool(checked)})
        tx, ty = info["target_x"], info["target_y"]
        pts = await _move_humanly(engine, tx, ty, curve=curve, seed=seed)
        await _dispatch_mouse(engine, "down", tx, ty, button="left", click_count=1)
        await asyncio.sleep(jittered_delay(25.0, 10.0, seed=seed) / 1000.0)
        await _dispatch_mouse(engine, "up", tx, ty, button="left", click_count=1)
        after = await _locate_element(engine, selector, scroll_into_view=False, force=True)
        return _dump({
            "selector": selector,
            "checked": bool(after.get("checked")),
            "expected": bool(checked),
            "changed": True,
            "points": len(pts),
        })


@mcp.tool(name="kahin_human_type", annotations=_RW)
async def human_type(
    selector: str,
    text: str,
    delay_ms: float = 55.0,
    jitter_ms: float = 25.0,
    clear: bool = False,
    scroll_into_view: bool = True,
    curve: Literal["kahin", "humancursor"] = "kahin",
    seed: int | None = None,
) -> str:
    """Engine-agnostic humanized click-to-focus + per-character cadence typing
    (External VoidChrome & Mirage)."""
    tool = "kahin_human_type"
    async with _healer_ref.safe(tool, selector=selector[:80], length=len(text)):
        err = await _require_engine()
        if err:
            return err
        engine = state._current_engine
        assert engine is not None
        try:
            info = await _locate_element(engine, selector, scroll_into_view=scroll_into_view)
        except (LookupError, ValueError) as exc:
            return _err(tool, str(exc), "element_not_actionable")
        tx, ty = info["target_x"], info["target_y"]
        pts = await _move_humanly(engine, tx, ty, curve=curve, seed=seed)
        await _dispatch_mouse(engine, "down", tx, ty, button="left", click_count=1)
        await asyncio.sleep(0.025)
        await _dispatch_mouse(engine, "up", tx, ty, button="left", click_count=1)
        if clear:
            await _eval_js(
                engine,
                f"(() => {{ const el = document.querySelector({orjson.dumps(selector).decode()}); if (el) {{ el.focus(); el.value = ''; el.dispatchEvent(new Event('input', {{bubbles:true}})); }} }})()",
            )
        cadence = typing_cadence(len(text), base_ms=delay_ms, jitter_ms=jitter_ms, seed=seed)
        for ch, ms in zip(text, cadence):
            await _dispatch_key(engine, "down", ch)
            await _dispatch_key(engine, "up", ch)
            await asyncio.sleep(ms / 1000.0)
        return _dump({"typed": len(text), "selector": selector, "points": len(pts), "curve": curve})


@mcp.tool(name="kahin_stealth_flags", annotations=_RO)
async def _probe_fingerprint(engine: Any) -> dict[str, Any]:
    last: Exception | None = None
    for _ in range(4):
        try:
            probe = await _eval_js(engine, fingerprint_probe_js())
            return probe if isinstance(probe, dict) else {}
        except Exception as exc:  # noqa: BLE001 - context can vanish during reload
            last = exc
            await asyncio.sleep(0.8)
    raise last or RuntimeError("fingerprint probe failed")


@mcp.tool(name="kahin_fingerprint_mask", annotations=_RW)
async def fingerprint_mask(
    fingerprint_index: int | None = None,
    locale: str = "en-US",
    timezone: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    accuracy: float = 0.7,
    align_version: bool = True,
    reload: bool = False,
    dry_run: bool = False,
) -> str:
    """Apply a real chrome-fingerprints profile to the live page.

    External engine: full CDP emulation (UA + Client Hints, device metrics,
    locale, optional timezone/geolocation) plus an init script for
    hardwareConcurrency, deviceMemory, doNotTrack, screen surface and WebGL
    vendor/renderer. ALWAYS returns a probe of what the page actually reports,
    so applied values are measured, not assumed.

    Mirage already boots with a generated Camoufox fingerprint; only JS-level
    overrides are attempted there and UA/Client Hints/screen metrics remain
    Camoufox's. The verification block states exactly which fields took.
    """
    tool = "kahin_fingerprint_mask"
    err = await _require_engine()
    if err:
        return err
    engine = state._current_engine
    assert engine is not None
    mirage = _is_mirage(engine)
    notes: list[str] = []

    try:
        profile = chrome_fingerprint(fingerprint_index)
    except Exception as exc:  # noqa: BLE001 - missing dataset is actionable
        return _err(tool, str(exc), "fingerprint_unavailable")

    if align_version and not mirage:
        try:
            version_info = await engine.send_cdp("Browser", "getVersion")
            product = str(version_info.get("product") or "")
            version = product.split("Chrome/", 1)[1].split(" ", 1)[0].strip() if "Chrome/" in product else ""
            if version:
                profile = align_fingerprint_version(profile, version)
                notes.append(f"aligned Chrome version to running engine: {version}")
            else:
                notes.append("running product version unavailable; kept dataset version")
        except Exception as exc:  # noqa: BLE001 - alignment is optional
            notes.append(f"version probe failed, kept dataset version: {exc}")
    elif align_version and mirage:
        notes.append("mirage: version alignment skipped; Camoufox owns the UA")

    ua_payload = fingerprint_ua_override(profile, locale=locale)
    script = fingerprint_js(profile, locale=locale)
    summary = fingerprint_summary(profile)
    profile_screen = profile["screen"]
    profile_webgl = profile["webgl"]
    expected = {
        "userAgent": profile["navigator"]["user_agent"],
        "platform": ua_payload["platform"],
        "language": locale,
        "hardwareConcurrency": profile["hardware_concurrency"],
        "deviceMemory": profile["device_memory"],
        "devicePixelRatio": profile_screen["device_pixel_ratio"],
        "screen": {
            "width": profile_screen["width"],
            "height": profile_screen["height"],
            "availWidth": profile_screen["avail_width"],
            "availHeight": profile_screen["avail_height"],
            "colorDepth": profile_screen["color_depth"],
            "pixelDepth": profile_screen["pixel_depth"],
        },
        "webgl": {"vendor": profile_webgl["unmasked_vendor"], "renderer": profile_webgl["unmasked_renderer"]},
        "webdriver": False,
    }

    if dry_run:
        return _dump({
            "applied": False,
            "dry_run": True,
            "engine": type(engine).__name__.lower(),
            "profile_index": fingerprint_index,
            "profile": summary,
            "ua_override": ua_payload,
            "init_script_chars": len(script),
            "notes": notes,
        })

    applied: dict[str, Any] = {}
    try:
        if mirage:
            await engine.ensure_page()
            try:
                await engine.call("Page.addScriptToEvaluateOnNewDocument", {"source": script})
                applied["init_script"] = True
            except Exception as exc:  # noqa: BLE001 - not all Juggler builds expose it
                applied["init_script"] = False
                notes.append(f"Juggler init script unavailable: {exc}")
            await _eval_js(engine, script)
            applied["current_document"] = True
            notes.append("mirage: CDP Emulation.* is unavailable; UA, Client Hints, screen metrics, locale and timezone stay as Camoufox generated them")
        else:
            await engine.send_cdp("Emulation", "setUserAgentOverride", ua_payload)
            await engine.send_cdp("Network", "setUserAgentOverride", ua_payload)
            applied["user_agent"] = True
            applied["client_hints"] = True
            await engine.send_cdp("Emulation", "setDeviceMetricsOverride", {
                "width": int(profile_screen["width"]),
                "height": int(profile_screen["height"]),
                "deviceScaleFactor": float(profile_screen["device_pixel_ratio"]),
                "mobile": False,
            })
            applied["device_metrics"] = True
            await engine.send_cdp("Emulation", "setLocaleOverride", {"locale": locale})
            applied["locale"] = locale
            if timezone:
                await engine.send_cdp("Emulation", "setTimezoneOverride", {"timezoneId": timezone})
                applied["timezone"] = timezone
            if latitude is not None and longitude is not None:
                await engine.send_cdp("Emulation", "setGeolocationOverride", {
                    "latitude": float(latitude),
                    "longitude": float(longitude),
                    "accuracy": float(accuracy),
                })
                applied["geolocation"] = {"latitude": latitude, "longitude": longitude, "accuracy": accuracy}
            await engine.send_cdp("Page", "enable")
            script_result = await engine.send_cdp("Page", "addScriptToEvaluateOnNewDocument", {"source": script})
            applied["init_script"] = script_result.get("identifier")
            await _eval_js(engine, script)
            applied["current_document"] = True
            if reload:
                await engine.send_cdp("Page", "reload", {"ignoreCache": True})
                applied["reloaded"] = True
    except Exception as exc:  # noqa: BLE001 - report partial application
        return _err(tool, str(exc), "fingerprint_apply_failed", applied=applied, notes=notes)

    observed = await _probe_fingerprint(engine)
    observed_screen = observed.get("screen") or {}
    observed_webgl = observed.get("webgl") or {}
    matched = {
        "userAgent": observed.get("userAgent") == expected["userAgent"],
        "platform": observed.get("platform") == expected["platform"],
        "language": observed.get("language") == expected["language"],
        "hardwareConcurrency": observed.get("hardwareConcurrency") == expected["hardwareConcurrency"],
        "deviceMemory": observed.get("deviceMemory") == expected["deviceMemory"],
        "devicePixelRatio": observed.get("devicePixelRatio") == expected["devicePixelRatio"],
        "screen.width": observed_screen.get("width") == expected["screen"]["width"],
        "screen.height": observed_screen.get("height") == expected["screen"]["height"],
        "screen.availWidth": observed_screen.get("availWidth") == expected["screen"]["availWidth"],
        "screen.availHeight": observed_screen.get("availHeight") == expected["screen"]["availHeight"],
        "screen.colorDepth": observed_screen.get("colorDepth") == expected["screen"]["colorDepth"],
        "screen.pixelDepth": observed_screen.get("pixelDepth") == expected["screen"]["pixelDepth"],
        "webgl.vendor": observed_webgl.get("vendor") == expected["webgl"]["vendor"],
        "webgl.renderer": observed_webgl.get("renderer") == expected["webgl"]["renderer"],
        "webdriver": observed.get("webdriver") == expected["webdriver"],
    }
    return _dump({
        "applied": True,
        "engine": type(engine).__name__.lower(),
        "profile_index": fingerprint_index,
        "profile": summary,
        "ua_override": ua_payload,
        "emulation": applied,
        "verification": {
            "page_url": await _eval_js(engine, "location.href"),
            "expected": expected,
            "observed": observed,
            "matched": matched,
            "mismatches": [field for field, ok in matched.items() if not ok],
        },
        "notes": notes,
    })
async def stealth_flags() -> str:
    """Return Botright-curated Chromium stealth/WebRTC flags for VoidChrome."""
    return _dump({
        "flags": list(STEALTH_CHROME_FLAGS),
        "webrtc_policy": "disable_non_proxied_udp",
    })
