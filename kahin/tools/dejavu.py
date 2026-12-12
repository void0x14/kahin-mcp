"""dejavu.py — DEJA_VU tools: debug, network and console inspection (engine-agnostic)."""

from __future__ import annotations

import orjson
import time
from typing import Any

from kahin import _state as state
from kahin._mcp import mcp
from kahin.the_source.architect import enrich_network_event
from kahin.tools._common import _RO, _healer_ref, _network_response_payload, _require_engine, _safe_cdp

_MAX_LIMIT = 1000


def _limit(value: int, default: int = 50) -> int:
    """Validate a bounded history request instead of letting Python slicing
    turn a negative value into an almost-unbounded result.
    """
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(_MAX_LIMIT, result))


def _build_request_meta(events: list[dict[str, Any]]) -> dict[tuple[Any, str], dict[str, Any]]:
    """Index requestId metadata across the buffer so response/failure events keep url and method."""
    meta_map: dict[tuple[Any, str], dict[str, Any]] = {}
    for ev in events:
        if not isinstance(ev, dict):
            continue
        params = ev.get("params") or {}
        rid = params.get("requestId")
        if not isinstance(rid, str) or not rid:
            continue
        req = params.get("request") or {}
        resp = _network_response_payload(ev)
        entry = meta_map.setdefault((ev.get("session_id"), rid), {})
        url = params.get("url") or req.get("url") or resp.get("url")
        method = params.get("method") or req.get("method")
        rtype = params.get("type") or params.get("resourceType")
        cause = params.get("cause") or req.get("cause")
        if url:
            entry["url"] = url
        if method:
            entry["method"] = method
        if rtype:
            entry["resourceType"] = rtype
        if cause:
            entry["cause"] = cause
    return meta_map


def _network_summary(
    event: dict[str, Any],
    req_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Keep the legacy network tool crawl-friendly by default."""
    params = event.get("params") or {}
    request = params.get("request") or {}
    response = _network_response_payload(event)
    meta = req_meta or {}
    summary: dict[str, Any] = {
        "event": event.get("event"),
        "timestamp": event.get("timestamp"),
        "session_id": event.get("session_id"),
        "requestId": params.get("requestId"),
        "url": params.get("url") or request.get("url") or response.get("url") or meta.get("url"),
        "method": params.get("method") or request.get("method") or meta.get("method"),
        "resourceType": params.get("type") or params.get("resourceType") or meta.get("resourceType"),
        "cause": params.get("cause") or request.get("cause") or meta.get("cause"),
        "status": response.get("status"),
        "statusText": response.get("statusText"),
        "mimeType": response.get("mimeType"),
        "errorText": params.get("errorText"),
    }
    return {key: value for key, value in summary.items() if value is not None}


@mcp.tool(name="kahin_event_history", annotations=_RO)
async def event_history(event_type: str | None = None, limit: int = 50) -> str:
    """View a bounded CDP event history, optionally filtered by event type."""
    async with _healer_ref.safe("kahin_event_history", event_type=event_type or "", limit=limit):
        err = await _require_engine()
        if err:
            return err
        bounded = _limit(limit)
        if event_type:
            filtered = [e for e in state._current_event_log if e["event"] == event_type][-bounded:]
        else:
            filtered = list(state._current_event_log)[-bounded:]
        return orjson.dumps(filtered, option=orjson.OPT_INDENT_2).decode()


@mcp.tool(name="kahin_list_network_requests", annotations=_RO)
async def list_network_requests(limit: int = 20, detail: bool = False) -> str:
    """List bounded network summaries; use ``detail`` for raw events."""
    async with _healer_ref.safe("kahin_list_network_requests", limit=limit, detail=detail):
        if not isinstance(detail, bool):
            return orjson.dumps({
                "error": "detail must be a boolean",
                "code": "invalid_argument",
                "tool": "kahin_list_network_requests",
                "field": "detail",
            }, option=orjson.OPT_INDENT_2).decode()
        err = await _require_engine()
        if err:
            return err
        all_events = list(state._network_requests)
        meta_map = _build_request_meta(all_events)
        events = all_events[-_limit(limit, default=20):]
        dl = time.perf_counter() + 0.018
        items = [
            enrich_network_event(
                event,
                detail=detail,
                summary=None
                if detail
                else _network_summary(
                    event,
                    meta_map.get((event.get("session_id"), (event.get("params") or {}).get("requestId"))),
                ),
                deadline=dl,
            )
            for event in events
        ]
        return orjson.dumps(
            items,
            option=orjson.OPT_INDENT_2,
        ).decode()


@mcp.tool(name="kahin_get_console", annotations=_RO)
async def get_console(limit: int = 100) -> str:
    """Get a bounded set of console messages from the current session."""
    async with _healer_ref.safe("kahin_get_console", limit=limit):
        err = await _require_engine()
        if err:
            return err
        return orjson.dumps(
            list(state._console_messages)[-_limit(limit, default=100):],
            option=orjson.OPT_INDENT_2,
        ).decode()


@mcp.tool(name="kahin_iframe_tree", annotations=_RO)
async def iframe_tree() -> str:
    """Get the iframe/frame tree of the current page."""
    async with _healer_ref.safe("kahin_iframe_tree"):
        return await _safe_cdp("Page", "getFrameTree")
