"""Engine lifecycle and event collectors shared across oracle and pilot."""

from __future__ import annotations

import time
from typing import Any

from kahin import _state as state
from kahin.the_twins.chassis import EventData

_MAX_EVENT_DEPTH = 8
_MAX_EVENT_ITEMS = 100
_MAX_EVENT_STRING = 4096
_MAX_POST_DATA_STRING = 16384


def _bound_event(value: Any, depth: int = 0, key: str | None = None) -> Any:
    """Keep debug buffers useful without allowing page data to become a RAM sink."""
    if depth >= _MAX_EVENT_DEPTH:
        return "[event depth truncated]"
    if isinstance(value, str):
        limit = _MAX_POST_DATA_STRING if key == "postData" else _MAX_EVENT_STRING
        if len(value) <= limit:
            return value
        return value[:limit] + f"…[truncated {len(value) - limit} chars]"
    if isinstance(value, dict):
        items = list(value.items())[:_MAX_EVENT_ITEMS]
        result = {str(k): _bound_event(item, depth + 1, k) for k, item in items}
        if len(value) > len(items):
            result["__truncated_items__"] = len(value) - len(items)
        return result
    if isinstance(value, (list, tuple)):
        result = [_bound_event(item, depth + 1) for item in value[:_MAX_EVENT_ITEMS]]
        if len(value) > len(result):
            result.append(f"[truncated {len(value) - len(result)} items]")
        return result
    return value


def _on_cdp_event(evt: EventData) -> None:
    state._event_seq += 1
    params = _bound_event(evt.params)
    if evt.method == "Page.screencastFrame" and isinstance(params, dict):
        data = params.get("data")
        if isinstance(data, str):
            params["dataLength"] = len(data)
            params["data"] = "[screencast frame omitted from event history]"
    state._current_event_log.append({
        "seq": state._event_seq,
        "event": evt.method,
        "params": params,
        "session_id": evt.session_id,
    })


def _on_network_event(evt: EventData) -> None:
    if evt.method.startswith("Network."):
        state._network_requests.append({
            "event": evt.method.replace("Network.", ""),
            "params": _bound_event(evt.params),
            "timestamp": time.time(),
            "session_id": evt.session_id,
        })
        if evt.method == "Network.requestWillBeSent" and isinstance(evt.params, dict):
            for hdr in evt.params.get("headers") or ():
                if isinstance(hdr, dict) and str(hdr.get("name", "")).lower() == "next-action":
                    aid = hdr.get("value")
                    if isinstance(aid, str) and aid:
                        from kahin.the_source.architect import schedule_server_action_prewarm  # noqa: PLC0415

                        schedule_server_action_prewarm(evt.session_id, aid)
                    break


def _on_console_event(evt: EventData) -> None:
    if evt.method == "Runtime.console":
        args = [
            _bound_event(a.get("value"))
            for a in evt.params.get("args", [])
            if isinstance(a, dict)
        ]
        state._console_messages.append({
            "type": evt.params.get("type"),
            "args": args,
            "location": _bound_event(evt.params.get("location")),
            "session_id": evt.session_id,
        })


def _on_engine_death(engine: Any) -> None:
    """Reader EOF: mark the engine dead but keep it reachable for cleanup."""
    if state._current_engine is engine:
        if getattr(engine, "_preserve_state_on_stop", False):
            return
        if getattr(engine, "_stopping", False):
            state.clear_state()
            return
        process = getattr(engine, "_process", None)
        state._last_engine_death = {
            "engine": type(engine).__name__.lower(),
            "reason": getattr(engine, "_death_reason", None) or "transport_closed",
            "timestamp": getattr(engine, "_death_at", None) or time.time(),
            "pid": getattr(process, "pid", None),
            "returncode": getattr(process, "returncode", None),
            "stderr_log": str(getattr(engine, "_stderr_path", "")) or None,
        }
        state.clear_state()
        state.release_browser_lock()
