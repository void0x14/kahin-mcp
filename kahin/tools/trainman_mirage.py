"""trainman_mirage.py — Mirage (Camoufox/Juggler) TRAINMAN tools.

Faz 9 Task 3: Juggler session lifecycle over Mirage.call():

- tab_new          -> Browser.newPage (+ attachedToTarget session tracking)
- tab_switch       -> Mirage.switch_page (routes page-scoped calls)
- tab_close        -> Page.close on the target's session
- tab_list         -> attachedToTarget-derived target/session table
- tab_bring_front  -> Page.bringToFront
- context_new      -> Browser.createBrowserContext (isolated context)
- context_close    -> Browser.removeBrowserContext (real cleanup)

All real Juggler methods — no fallbacks.
"""

from __future__ import annotations

import asyncio
from numbers import Integral
from typing import Any

import orjson

from kahin._mcp import mcp
from kahin.tools._common import (
    _DW,
    _RO,
    _RW,
    _healer_ref,
    _mirage_call,
    _mirage_engine,
    _require_mirage,
)


@mcp.tool(name="kahin_mirage_tab_new", annotations=_RW)
async def mirage_tab_new(url: str = "about:blank", browser_context_id: str | None = None) -> str:
    """Mirage: open a new tab (Browser.newPage) and make it the current one.
    Returns {targetId, sessionId}."""
    if not isinstance(url, str) or not url or len(url) > 16_384:
        return orjson.dumps({
            "error": "url must be a non-empty string of at most 16384 characters",
            "code": "invalid_argument",
            "field": "url",
        }).decode()
    if browser_context_id is not None and (not isinstance(browser_context_id, str) or not browser_context_id):
        return orjson.dumps({
            "error": "browser_context_id must be a non-empty string when provided",
            "code": "invalid_argument",
            "field": "browser_context_id",
        }).decode()
    async with _healer_ref.safe("kahin_mirage_tab_new", url=url[:120]):
        err = await _require_mirage()
        if err:
            return err
        try:
            engine = _mirage_engine()
            # Browser.newPage is an attach primitive in Juggler. Navigate
            # through Kahin's bounded navigation contract after the target is
            # frame-ready; passing the URL into the sidecar's combined flow
            # can return before the requested document is committed.
            page = await engine.create_page(url="about:blank", browser_context_id=browser_context_id)
            navigation: dict[str, Any] | None = None
            if url != "about:blank":
                from kahin.tools.pilot import navigate as pilot_navigate  # noqa: PLC0415

                raw_navigation = await pilot_navigate(url=url, wait_until="load")
                try:
                    navigation = orjson.loads(raw_navigation)
                except orjson.JSONDecodeError:
                    navigation = {"error": raw_navigation[:1_000]}
                if isinstance(navigation, dict) and navigation.get("error"):
                    return orjson.dumps({
                        "error": "newPage navigation failed",
                        "code": navigation.get("code", "navigation_failed"),
                        "target": page,
                        "navigation": navigation,
                    }, option=orjson.OPT_INDENT_2).decode()
                # A bounded target recovery may have replaced the page. Return
                # the live target/session pair rather than the stale one.
                page = await engine.ensure_page()
            if navigation is not None:
                page["navigation"] = navigation
            return orjson.dumps(page, option=orjson.OPT_INDENT_2).decode()
        except RuntimeError as e:
            return orjson.dumps({"error": f"newPage failed: {e}"}).decode()


@mcp.tool(name="kahin_mirage_tab_switch", annotations=_RW)
async def mirage_tab_switch(target_id: str | None = None, index: int | None = None) -> str:
    """Mirage: route page-scoped calls to an existing tab by targetId or 0-based index."""
    if target_id is None and index is None:
        return orjson.dumps({
            "error": "Either target_id or index must be provided",
            "code": "invalid_argument",
            "field": "target_id",
        }).decode()
    if target_id is not None and (not isinstance(target_id, str) or not target_id):
        return orjson.dumps({
            "error": "target_id must be a non-empty string",
            "code": "invalid_argument",
            "field": "target_id",
        }).decode()
    if index is not None and (isinstance(index, bool) or not isinstance(index, Integral) or int(index) < 0):
        return orjson.dumps({
            "error": "index must be a non-negative integer",
            "code": "invalid_argument",
            "field": "index",
        }).decode()
    async with _healer_ref.safe(
        "kahin_mirage_tab_switch",
        target_id=target_id[:80] if isinstance(target_id, str) else None,
        index=int(index) if index is not None else None,
    ):
        err = await _require_mirage()
        if err:
            return err
        try:
            engine = _mirage_engine()
            resolved_target_id = target_id
            if resolved_target_id is None:
                assert index is not None
                pages: list[dict[str, Any]] = await engine.list_pages()
                idx = int(index)
                if idx >= len(pages):
                    return orjson.dumps({
                        "error": f"tab index {idx} out of range (open tabs: {len(pages)})",
                        "code": "invalid_argument",
                        "field": "index",
                        "availableCount": len(pages),
                    }).decode()
                resolved_target_id = str(pages[idx].get("targetId") or "")
            result = await engine.switch_page(resolved_target_id)
            if index is not None and isinstance(result, dict):
                result = {**result, "index": int(index)}
            return orjson.dumps(result, option=orjson.OPT_INDENT_2).decode()
        except RuntimeError as e:
            return orjson.dumps({"error": f"switch failed: {e}"}).decode()


@mcp.tool(name="kahin_mirage_tab_close", annotations=_DW)
async def mirage_tab_close(target_id: str) -> str:
    """Mirage: close a tab (Page.close on its Juggler session)."""
    if not isinstance(target_id, str) or not target_id:
        return orjson.dumps({
            "error": "target_id must be a non-empty string",
            "code": "invalid_argument",
            "field": "target_id",
        }).decode()
    async with _healer_ref.safe("kahin_mirage_tab_close", target_id=target_id[:80]):
        err = await _require_mirage()
        if err:
            return err
        try:
            result = await _mirage_engine().close_page(target_id)
            return orjson.dumps(result, option=orjson.OPT_INDENT_2).decode()
        except RuntimeError as e:
            return orjson.dumps({"error": f"close failed: {e}"}).decode()


async def _tab_metadata(engine: Any, session_id: str, fallback_url: str, fallback_title: str) -> tuple[str, str]:
    open_dialogs = getattr(engine, "open_dialogs", None)
    if callable(open_dialogs) and open_dialogs(session_id):
        return fallback_url, fallback_title
    call_fn = getattr(engine, "call", None)
    if not callable(call_fn):
        return fallback_url, fallback_title
    try:
        res = await asyncio.wait_for(
            call_fn(
                "Runtime.evaluate",
                {
                    "expression": "({url: String(location.href || ''), title: String(document.title || '')})",
                    "returnByValue": True,
                },
                session_id=session_id,
            ),
            timeout=0.5,
        )
    except Exception:  # noqa: BLE001
        return fallback_url, fallback_title
    val = ((res.get("result") or {}).get("value")) if isinstance(res, dict) else None
    if not isinstance(val, dict):
        return fallback_url, fallback_title
    url = str(val.get("url") or fallback_url)
    title = str(val.get("title") or fallback_title)
    return url, title


@mcp.tool(name="kahin_mirage_tab_list", annotations=_RO)
async def mirage_tab_list() -> str:
    """Mirage: all open tabs with index, url, title, Juggler session ids, and current flag."""
    async with _healer_ref.safe("kahin_mirage_tab_list"):
        err = await _require_mirage()
        if err:
            return err
        engine = _mirage_engine()
        pages: list[dict[str, Any]] = await engine.list_pages()
        target_infos = getattr(engine, "_target_infos", None)
        if not isinstance(target_infos, dict):
            target_infos = {}

        meta_tasks = []
        base_rows: list[tuple[int, str, str, bool, str, str]] = []
        for idx, page in enumerate(pages):
            tid = str(page.get("targetId") or "")
            sid = str(page.get("sessionId") or "")
            info = target_infos.get(tid) or {}
            fb_url = str(page.get("url") or info.get("url") or "")
            fb_title = str(page.get("title") or info.get("title") or "")
            base_rows.append((idx, tid, sid, bool(page.get("current")), fb_url, fb_title))
            meta_tasks.append(_tab_metadata(engine, sid, fb_url, fb_title))

        resolved_meta = await asyncio.gather(*meta_tasks, return_exceptions=True) if meta_tasks else []
        enriched: list[dict[str, Any]] = []
        for (idx, tid, sid, current, fb_url, fb_title), meta in zip(base_rows, resolved_meta):
            if isinstance(meta, tuple) and len(meta) == 2:
                url, title = meta
            else:
                url, title = fb_url, fb_title
            enriched.append({
                "index": idx,
                "targetId": tid,
                "sessionId": sid,
                "current": current,
                "url": url,
                "title": title,
            })
        return orjson.dumps(enriched, option=orjson.OPT_INDENT_2).decode()


@mcp.tool(name="kahin_mirage_tab_bring_front", annotations=_RW)
async def mirage_tab_bring_front() -> str:
    """Mirage: bring the current tab to the front (Page.bringToFront)."""
    async with _healer_ref.safe("kahin_mirage_tab_bring_front"):
        return await _mirage_call("Page.bringToFront")


@mcp.tool(name="kahin_mirage_context_new", annotations=_RW)
async def mirage_context_new() -> str:
    """Mirage: create an isolated browser context (Browser.createBrowserContext).
    Returns the browserContextId to pass to kahin_mirage_tab_new."""
    async with _healer_ref.safe("kahin_mirage_context_new"):
        return await _mirage_call("Browser.createBrowserContext")


@mcp.tool(name="kahin_mirage_context_close", annotations=_DW)
async def mirage_context_close(browser_context_id: str) -> str:
    """Mirage: close an isolated browser context and all tabs in it
    (Browser.removeBrowserContext). Refuses an empty or malformed id."""
    if not isinstance(browser_context_id, str) or not browser_context_id.strip():
        return orjson.dumps({
            "error": "browser_context_id must be a non-empty string",
            "code": "invalid_argument",
            "field": "browser_context_id",
        }).decode()
    if len(browser_context_id) > 512:
        return orjson.dumps({
            "error": "browser_context_id exceeds the 512-character limit",
            "code": "invalid_argument",
            "field": "browser_context_id",
        }).decode()
    async with _healer_ref.safe(
        "kahin_mirage_context_close", browser_context_id=browser_context_id[:80],
    ):
        return await _mirage_call(
            "Browser.removeBrowserContext", {"browserContextId": browser_context_id},
        )
