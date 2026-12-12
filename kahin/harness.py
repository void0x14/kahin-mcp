"""Operator discipline at the MCP boundary (P1-2).

The browser chain was healthy; the agent driving it was not: it re-ran a
call that had just failed twice, kept sending commands into a page that had
stopped answering, re-ran the same path after a restart that could not have
fixed it, and clicked blind. These four rules stop each loop where it starts,
for every tool, without trusting the agent to notice:

(a) ``repeat``   — the same tool with the same arguments failed
                   ``repeat_fail_limit`` times: the next identical call is
                   refused. Change the arguments, observe, or fix the cause.
(b) ``halt``     — ``timeout_halt`` consecutive stalls/timeouts: Kahin takes
                   a state dump (engine health + window inventory + recent
                   failures) and refuses every state-changing call until a
                   recovery tool succeeds or ``kahin_operator_reset``.
(c) ``restart``  — a call that stalled on a page-side lock (JS dialog,
                   WebAuthn, busy page) is refused after an engine restart:
                   a restart does not clear those causes. ``dead_pipe`` stalls
                   are exempt because a restart is their fix.
(d) ``blind``    — ``blind_click_limit`` clicks in a row without a single
                   observation: the next click is refused until the agent
                   looks at the page.

Every refusal is a structured JSON answer (``code: harness_*``) carrying the
evidence and the way out. ``KAHIN_HARNESS=0`` disables the layer.
"""

from __future__ import annotations

import ast
import asyncio
import base64
import hashlib
import importlib
import inspect
import json
import os
import re
import sys
import time
import traceback
from collections import deque
from pathlib import Path
from typing import Any

from mcp import types as mcp_types

try:
    import Levenshtein
except ImportError:  # pragma: no cover - optional only if stripped manually
    Levenshtein = None  # type: ignore[assignment]


_CLICK_TOOLS = frozenset({
    "kahin_click",
    "kahin_mirage_click",
    "kahin_mirage_click_humanized",
    "kahin_mirage_dblclick",
    "kahin_mirage_dom_action",
    "kahin_mirage_mouse_click",
})
# Tools whose answer shows the agent the live page or browser state.
_OBSERVATION_TOOLS = frozenset({
    "kahin_agent_status",
    "kahin_challenge_status",
    "kahin_cf_status",
    "kahin_extract",
    "kahin_iframe_tree",
    "kahin_mirage_accessibility_tree",
    "kahin_mirage_dialog_list",
    "kahin_mirage_dom_events",
    "kahin_mirage_dom_snapshot",
    "kahin_mirage_expect",
    "kahin_mirage_frame_tree",
    "kahin_mirage_get_attribute",
    "kahin_mirage_get_html",
    "kahin_mirage_get_text",
    "kahin_mirage_get_value",
    "kahin_mirage_page_content",
    "kahin_mirage_query",
    "kahin_mirage_query_all",
    "kahin_mirage_screencast_frame",
    "kahin_mirage_snapshot",
    "kahin_mirage_wait_for_text",
    "kahin_mirage_wait_selector",
    "kahin_ocr",
    "kahin_passkey_setup_status",
    "kahin_screenshot",
})
# Tools that change the lock state itself; never refused, and a success
# clears the halt and the failure counters (the world changed).
_RECOVERY_TOOLS = frozenset({
    "kahin_browser_start",
    "kahin_browser_stop",
    "kahin_mirage_dialog_accept",
    "kahin_mirage_dialog_dismiss",
    "kahin_operator_reset",
    "kahin_passkey_setup_close",
})
# Pure diagnostics: never refused by (a), always allowed during a halt.
_DIAGNOSTIC_TOOLS = frozenset({
    "kahin_agent_status",
    "kahin_engine_health",
    "kahin_engine_stats",
    "kahin_healer_stats",
    "kahin_mirage_dialog_list",
})
_PAGE_LOCK_CAUSES = frozenset({"pending_js_dialog", "webauthn_pending", "page_busy"})
_STALL_CODES = frozenset({"command_stalled", "engine_health_timeout"})
_ERROR_TEXT_LIMIT = 300
_DIALOG_ALLOWED_TOOLS = frozenset({
    "kahin_mirage_dialog_accept", "kahin_mirage_dialog_dismiss", "kahin_mirage_dialog_list",
    "kahin_agent_status", "kahin_engine_health", "kahin_engine_stats", "kahin_healer_stats",
    "kahin_mirage_tab_list", "kahin_mirage_tab_switch", "kahin_mirage_tab_new", "kahin_mirage_tab_close",
    "kahin_browser_stop", "kahin_operator_reset", "kahin_list_sessions", "kahin_get_session", "kahin_kill_session",
    "kahin_list_domains", "kahin_get_domain", "kahin_get_command", "kahin_get_event", "kahin_find_concept",
    "kahin_list_types", "kahin_get_type", "kahin_validate_command", "kahin_error_decode", "kahin_get_dependencies",
    "kahin_pattern_learn", "kahin_pattern_query", "kahin_pattern_suggest", "kahin_pattern_forget", "kahin_pattern_stats",
    "kahin_waf_cookie_mint", "kahin_waf_cookie_status", "kahin_waf_cookie_header", "kahin_cf_clear", "kahin_cf_status",
    "kahin_visualize_data", "kahin_extension_prepare", "kahin_identity_new", "kahin_identity_save", "kahin_identity_list",
    "kahin_identity_delete", "kahin_identity_pin", "kahin_identity_unpin", "kahin_identity_pins", "kahin_identity_for_domain",
    "kahin_proxy_resolve",
})
_NO_AUTO_VISUAL_TOOLS = frozenset({
    "kahin_screenshot", "kahin_mirage_screencast_start", "kahin_mirage_screencast_frame",
    "kahin_mirage_screencast_stop", "kahin_mirage_screencast_pending", "kahin_mirage_watch_start",
    "kahin_mirage_watch_stop", "kahin_browser_start", "kahin_browser_stop", "kahin_operator_reset",
    "kahin_healer_stats", "kahin_engine_health", "kahin_engine_stats",
})
_PRESERVE_STREAK_TOOLS = frozenset({"kahin_mirage_tab_switch", "kahin_mirage_tab_list", "kahin_mirage_tab_bring_front"})
_SENSITIVE_ARG_KEYS = frozenset({"destination", "media_destination", "proxy", "password", "token", "api_key"})


def _schema_types(prop_schema: Any) -> set[str]:
    if not isinstance(prop_schema, dict):
        return set()
    types: set[str] = set()
    t = prop_schema.get("type")
    if isinstance(t, str):
        types.add(t)
    elif isinstance(t, list):
        types.update(str(x) for x in t)
    for branch in prop_schema.get("anyOf") or prop_schema.get("oneOf") or ():
        types.update(_schema_types(branch))
    return types


_KEY_ALIASES: dict[str, tuple[str, ...]] = {
    "selector": ("css", "locator", "target_selector"),
    "key": ("keys",),
    "text": ("content",),
    "expression": ("script", "js"),
}
_WAIT_UNTIL_ALIASES: dict[str, str] = {
    "network_idle": "networkidle",
    "idle": "networkidle",
    "dom": "domcontentloaded",
    "dcl": "domcontentloaded",
    "dom_content_loaded": "domcontentloaded",
    "loaded": "load",
    "complete": "load",
}
_EXPECT_STATE_ALIASES: dict[str, str] = {
    "shown": "visible",
    "displayed": "visible",
    "clickable": "enabled",
    "interactive": "enabled",
}


def _resolve_arg_key(
    raw_k: str,
    allowed_set: set[str],
    norm_to_canonical: dict[str, str],
    arguments: dict[str, Any],
) -> tuple[str, bool]:
    """Resolve camelCase, hyphenated, or explicit semantic alias keys."""
    if raw_k in allowed_set:
        return raw_k, False
    cand = norm_to_canonical.get(_normalize_arg_name(raw_k))
    if cand is not None and cand not in arguments:
        return cand, False
    low = _normalize_arg_name(raw_k)
    for canonical, aliases in _KEY_ALIASES.items():
        if canonical in allowed_set and canonical not in arguments and low in aliases:
            return canonical, False
    if low == "timeout_ms" and "timeout" in allowed_set and "timeout" not in arguments:
        return "timeout", True
    return raw_k, False


def _coerce_arg_value(tool_name: str, target_k: str, val: Any, expected: set[str]) -> Any:
    """Coerce explicit scalar/enum aliases to match the target schema."""
    if target_k == "button" and isinstance(val, str) and "integer" in expected:
        mapped_btn = {"left": 0, "middle": 1, "right": 2}.get(val.strip().lower())
        return mapped_btn if mapped_btn is not None else val
    if target_k == "wait_until" and isinstance(val, str):
        return _WAIT_UNTIL_ALIASES.get(val.strip().lower(), val)
    if target_k == "state" and tool_name == "kahin_mirage_expect" and isinstance(val, str):
        return _EXPECT_STATE_ALIASES.get(val.strip().lower(), val)
    if "string" in expected and isinstance(val, (int, float)) and not isinstance(val, bool):
        return str(val)
    if "integer" in expected and "string" not in expected:
        if isinstance(val, str):
            try:
                f = float(val.strip())
                return int(f) if f.is_integer() else val
            except ValueError:
                return val
        if isinstance(val, float) and val.is_integer():
            return int(val)
    if "number" in expected and "string" not in expected and isinstance(val, str):
        try:
            return float(val.strip())
        except ValueError:
            return val
    if "boolean" in expected and "string" not in expected and isinstance(val, str):
        low = val.strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
    return val


def _normalize_tool_arguments(tool: Any, arguments: Any) -> Any:
    """Auto-translate unambiguous camelCase/hyphenated keys and explicit aliases."""
    if not isinstance(arguments, dict):
        return arguments
    params_schema = getattr(tool, "parameters", None)
    props = params_schema.get("properties") if isinstance(params_schema, dict) else None
    if not isinstance(props, dict) or not props:
        return arguments
    allowed = list(props.keys())
    allowed_set = set(allowed)
    norm_to_canonical = {_normalize_arg_name(c): c for c in allowed}
    tool_name = getattr(tool, "name", "")

    translated: dict[str, Any] = {}
    for raw_k, val in arguments.items():
        target_k, is_ms_timeout = _resolve_arg_key(str(raw_k), allowed_set, norm_to_canonical, arguments)
        if is_ms_timeout and isinstance(val, (int, float)) and not isinstance(val, bool):
            val = float(val) / 1000.0
        expected = _schema_types(props.get(target_k))
        if val is None and "null" not in expected and target_k in allowed_set:
            continue
        translated[target_k] = _coerce_arg_value(tool_name, target_k, val, expected)
    if (
        tool_name == "kahin_mirage_key_press"
        and "key" not in translated
        and isinstance(translated.get("code"), str)
        and translated["code"].strip()
    ):
        translated["key"] = translated["code"].strip()
    return translated



def _active_mirage() -> Any | None:
    from kahin import _state as state  # noqa: PLC0415
    from kahin.the_twins.mirage import Mirage  # noqa: PLC0415

    engine = state._current_engine
    return engine if isinstance(engine, Mirage) else None


def _is_dialog_stall_raw(raw: Any) -> bool:
    if not isinstance(raw, str):
        return False
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    return (
        payload.get("cause") == "pending_js_dialog"
        or payload.get("code") == "pending_js_dialog"
    )


def _inject_auto_dialogs(raw: Any, auto_dialogs: list[dict[str, Any]]) -> tuple[Any, bool]:
    if not auto_dialogs or not isinstance(raw, str):
        return raw, False
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError):
        return raw, False
    if not isinstance(payload, dict):
        return raw, False
    existing = payload.get("dialogs")
    if isinstance(existing, list):
        payload["dialogs"] = [*existing, *auto_dialogs]
    else:
        payload["dialogs"] = auto_dialogs
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str), True
_CAMEL_RE_1 = re.compile(r"(.)([A-Z][a-z]+)")
_CAMEL_RE_2 = re.compile(r"([a-z0-9])([A-Z])")


def _normalize_arg_name(name: str) -> str:
    step1 = _CAMEL_RE_1.sub(r"\1_\2", name)
    return _CAMEL_RE_2.sub(r"\1_\2", step1).replace("-", "_").lower()


def _suggest_argument(unknown: str, allowed: list[str]) -> str | None:
    if not allowed or Levenshtein is None:
        return None
    norm_unknown = _normalize_arg_name(unknown)
    best_name: str | None = None
    best_score = 0.0
    for candidate in allowed:
        norm_cand = _normalize_arg_name(candidate)
        if norm_unknown == norm_cand:
            return candidate
        score = max(
            Levenshtein.ratio(unknown.lower(), candidate.lower()),
            Levenshtein.ratio(norm_unknown, norm_cand),
        )
        if score > best_score:
            best_score = score
            best_name = candidate
    return best_name if best_score >= 0.55 else None


def _unexpected_arguments_error(tool_name: str, tool: Any, arguments: Any) -> str | None:
    """Reject unknown or malformed tool arguments instead of silently dropping them."""
    if arguments is None:
        return None
    if not isinstance(arguments, dict):
        return json.dumps(
            {
                "error": f"{tool_name} arguments must be a JSON object.",
                "code": "invalid_argument",
                "tool": tool_name,
            },
            indent=2,
            ensure_ascii=False,
        )
    props = tool.parameters.get("properties") if isinstance(getattr(tool, "parameters", None), dict) else {}
    allowed = sorted(str(k) for k in (props or {}).keys())
    allowed_set = set(allowed)
    unexpected = sorted(str(k) for k in arguments.keys() if k not in allowed_set)
    if not unexpected:
        return None
    suggestions: dict[str, str] = {}
    for bad in unexpected:
        match = _suggest_argument(bad, allowed)
        if match is not None:
            suggestions[bad] = match
    payload: dict[str, Any] = {
        "error": (
            f"Bilinmeyen parametre(ler): {', '.join(unexpected)} ({tool_name}). "
            "Kahin bilinmeyen parametreleri asla sessizce yoksaymaz."
        ),
        "code": "unknown_argument",
        "tool": tool_name,
        "unexpected_arguments": unexpected,
        "allowed_arguments": allowed,
        "hint": (
            "Beklenmeyen parametreyi kaldırın veya şemadaki doğru adla tekrar çağırın; "
            "hiçbir tercih sessizce yutulmaz."
        ),
    }
    if suggestions:
        payload["suggestions"] = suggestions
    return json.dumps(payload, indent=2, ensure_ascii=False)


def enforce_strict_tool_arguments(mcp: Any) -> None:
    """Set extra='forbid' + top-level additionalProperties=false on every registered tool."""
    manager = mcp._tool_manager
    for tool in manager.list_tools():
        params = getattr(tool, "parameters", None)
        if isinstance(params, dict) and params.get("additionalProperties") is False:
            continue
        arg_model = getattr(getattr(tool, "fn_metadata", None), "arg_model", None)
        if arg_model is not None:
            arg_model.model_config = {**arg_model.model_config, "extra": "forbid"}
            arg_model.model_rebuild(force=True)
            tool.parameters = arg_model.model_json_schema(by_alias=True)
        if isinstance(getattr(tool, "parameters", None), dict):
            tool.parameters["additionalProperties"] = False


def _env_int(name: str, default: int, minimum: int) -> int:
    try:
        return max(minimum, int(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default


def _sanitize_arg_value(key: str, val: Any) -> Any:
    from kahin import media as _media  # noqa: PLC0415

    if key.lower() in _SENSITIVE_ARG_KEYS:
        if isinstance(val, str):
            digest = hashlib.sha256(val.encode("utf-8", errors="ignore")).hexdigest()[:8]
            return f"{_media.sanitize_destination(val)}#{digest}"
        return "***"
    if isinstance(val, str):
        return _media.redact_text(val)
    return val


def _signature(name: str, arguments: dict[str, Any] | None, *, tab_key: str | None = None) -> str:
    cleaned = {str(k): _sanitize_arg_value(str(k), v) for k, v in (arguments or {}).items()}
    try:
        args = json.dumps(cleaned, sort_keys=True, default=str, separators=(",", ":"))
    except (TypeError, ValueError):
        args = repr(sorted(cleaned.items()))
    prefix = f"{tab_key}:" if tab_key and tab_key != "default" and name not in _RECOVERY_TOOLS else ""
    return f"{prefix}{name}:{args}"


def _failure_of(raw: Any) -> dict[str, Any] | None:
    """The failure carried by a tool answer, or None for a success."""
    if not isinstance(raw, str):
        return None
    text = raw.lstrip()
    if not text.startswith("{"):
        return None
    try:
        payload = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    if "error" in payload and payload.get("error"):
        from kahin import media as _media  # noqa: PLC0415

        return {
            "error": _media.redact_text(str(payload.get("error")))[:_ERROR_TEXT_LIMIT],
            "code": payload.get("code"),
            "cause": payload.get("cause"),
        }
    exc_details = payload.get("exceptionDetails")
    if exc_details:
        from kahin import media as _media  # noqa: PLC0415

        msg = ""
        if isinstance(exc_details, dict):
            exc_obj = exc_details.get("exception") if isinstance(exc_details.get("exception"), dict) else {}
            msg = str(
                exc_obj.get("description")
                or exc_details.get("text")
                or exc_details.get("message")
                or exc_details
            )
        else:
            msg = str(exc_details)
        return {
            "error": _media.redact_text(msg or "JavaScript evaluation failed")[:_ERROR_TEXT_LIMIT],
            "code": payload.get("code") or "javascript_error",
            "cause": payload.get("cause"),
        }
    return None


def _unsuccessful_of(name: str, raw: Any) -> dict[str, Any] | None:
    """Hard failure OR soft unsuccessful result (matched=False / found=False) for auto-visual."""
    hard = _failure_of(raw)
    if hard is not None:
        return hard
    if not isinstance(raw, str):
        return None
    text = raw.lstrip()
    if not text.startswith("{"):
        return None
    try:
        payload = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("matched") is False:
        return {"error": f"{name}: matched=false", "code": payload.get("code") or "not_matched", "cause": None}
    if payload.get("found") is False:
        return {"error": f"{name}: found=false", "code": payload.get("code") or "not_found", "cause": None}
    return None


def _attach_auto_visual(raw: Any, info: dict[str, Any]) -> Any:
    if not isinstance(raw, str) or not info:
        return raw
    text = raw.lstrip()
    if not text.startswith("{"):
        return raw
    try:
        payload = json.loads(text)
    except (TypeError, ValueError):
        return raw
    if not isinstance(payload, dict):
        return raw
    payload["autoVisual"] = info
    return json.dumps(payload, indent=2, default=str)


def _exception_cause(error: BaseException) -> str | None:
    """The stall cause of an exception or of anything in its cause chain."""
    seen = 0
    current: BaseException | None = error
    while current is not None and seen < 8:
        diagnosis = getattr(current, "diagnosis", None)
        if isinstance(diagnosis, dict) and diagnosis.get("cause"):
            return str(diagnosis["cause"])
        current = current.__cause__ or current.__context__
        seen += 1
    return None


def _is_stall(failure: dict[str, Any]) -> bool:
    if failure.get("cause") in _PAGE_LOCK_CAUSES or failure.get("cause") == "dead_pipe":
        return True
    if failure.get("code") in _STALL_CODES:
        return True
    return "timeout" in str(failure.get("error") or "").lower()


class OperatorHarness:
    """Stateful guard in front of every MCP tool call."""

    def __init__(self) -> None:
        self.enabled = os.environ.get("KAHIN_HARNESS", "1").strip() not in ("0", "false", "off")
        self.auto_visual_enabled = os.environ.get("KAHIN_AUTO_VISUAL", "1").strip() not in ("0", "false", "off")
        self.repeat_fail_limit = _env_int("KAHIN_HARNESS_REPEAT_FAILS", 2, 1)
        self.timeout_halt = _env_int("KAHIN_HARNESS_TIMEOUT_HALT", 3, 1)
        self.blind_click_limit = _env_int("KAHIN_HARNESS_BLIND_CLICKS", 4, 1)
        self.reset_state()

    def reset_state(self) -> None:
        self._failures: dict[str, dict[str, Any]] = {}
        self._consecutive_stalls = 0
        self._halt: dict[str, Any] | None = None
        self._stalled_paths: dict[str, dict[str, Any]] = {}
        self._blocked_after_restart: dict[str, dict[str, Any]] = {}
        self._blind_clicks = 0
        self._recent: deque[dict[str, Any]] = deque(maxlen=8)
        self._engine_ref: Any = None
        self._generation = 0
        self._visual_streaks: dict[str, dict[str, Any]] = {}
        self._auto_visual_inflight: set[str] = set()
        self._last_auto_visual: dict[str, Any] | None = None
        self._last_auto_visual_by_tab: dict[str, dict[str, Any]] = {}

    # --- bookkeeping --------------------------------------------------------

    def _observe_engine(self) -> None:
        """A different engine object means a restart happened (any path)."""
        from kahin import _state as state  # noqa: PLC0415

        engine = state._current_engine
        if engine is None or engine is self._engine_ref:
            return
        if self._engine_ref is not None:
            self._generation += 1
            # (c) page-side stalls survive a restart; their exact path is blocked.
            for sig, info in self._stalled_paths.items():
                self._blocked_after_restart[sig] = {**info, "blockedAtGeneration": self._generation}
            self._stalled_paths.clear()
            self._failures.clear()
            self._consecutive_stalls = 0
            self._blind_clicks = 0
            self._visual_streaks.clear()
            self._auto_visual_inflight.clear()
            self._last_auto_visual = None
            self._last_auto_visual_by_tab.clear()
        self._engine_ref = engine

    def snapshot(self) -> dict[str, Any]:
        """Agent-readable harness state (exposed through kahin_agent_status)."""
        return {
            "enabled": self.enabled,
            "limits": {
                "repeatFails": self.repeat_fail_limit,
                "timeoutHalt": self.timeout_halt,
                "blindClicks": self.blind_click_limit,
            },
            "halted": self._halt is not None,
            "haltReason": (self._halt or {}).get("reason"),
            "consecutiveStalls": self._consecutive_stalls,
            "blindClicks": self._blind_clicks,
            "refusedRepeats": sorted(
                sig for sig, info in self._failures.items() if info["count"] >= self.repeat_fail_limit
            )[:16],
            "blockedAfterRestart": sorted(self._blocked_after_restart)[:16],
            "recentFailures": list(self._recent),
            "autoVisual": {
                "enabled": self.auto_visual_enabled,
                "lastCapture": self._last_auto_visual,
            },
        }

    # --- rules ------------------------------------------------------------------

    def precheck(self, name: str, arguments: dict[str, Any] | None, read_only: bool) -> dict[str, Any] | None:
        """A refusal payload, or None when the call may run."""
        if not self.enabled or name in _RECOVERY_TOOLS:
            return None
        self._observe_engine()
        _, tab_key = self._active_tab_key()
        sig = _signature(name, arguments, tab_key=tab_key)

        if self._halt is not None and not read_only and name not in _DIAGNOSTIC_TOOLS:
            return {
                "error": (
                    f"Kahin halted after {self.timeout_halt} consecutive stalls; "
                    f"{name} is refused until the cause is handled."
                ),
                "code": "harness_halted",
                "rule": "halt",
                "dump": self._halt.get("dump"),
                "hint": (
                    "Read the dump. Handle the cause with a recovery tool "
                    "(kahin_mirage_dialog_accept/dismiss, kahin_browser_stop/start) or call "
                    "kahin_operator_reset with the reason the next step is different. "
                    "Read-only observation tools stay available."
                ),
            }

        blocked = self._blocked_after_restart.get(sig)
        if blocked is not None:
            return {
                "error": (
                    f"{name} with these arguments stalled on '{blocked.get('cause')}' before the "
                    "engine restart; a restart does not clear that cause, so the same path is blocked."
                ),
                "code": "harness_same_path_after_restart",
                "rule": "restart",
                "cause": blocked.get("cause"),
                "previous": blocked,
                "hint": (
                    "Take a different path: handle the dialog, finish the WebAuthn ceremony through "
                    "kahin_vault_login, or observe with kahin_agent_status. kahin_operator_reset "
                    "lifts the block once the cause is gone."
                ),
            }

        failed = self._failures.get(sig)
        if failed is not None and failed["count"] >= self.repeat_fail_limit and name not in _DIAGNOSTIC_TOOLS:
            refusal: dict[str, Any] = {
                "error": (
                    f"{name} failed {failed['count']} times with identical arguments; "
                    "the identical call is refused."
                ),
                "code": "harness_repeat_refused",
                "rule": "repeat",
                "failures": failed["count"],
                "lastError": failed.get("last"),
                "hint": (
                    "Change the arguments, observe the page first (kahin_agent_status / "
                    "kahin_mirage_snapshot), or fix the reported cause."
                ),
            }
            _, tab_key = self._active_tab_key()
            tab_av = self._last_auto_visual_by_tab.get(tab_key)
            if tab_av is not None:
                refusal["autoVisual"] = tab_av
            return refusal

        if name in _CLICK_TOOLS and self._blind_clicks >= self.blind_click_limit:
            return {
                "error": (
                    f"{self._blind_clicks} clicks in a row without observing the page; "
                    f"{name} is refused until the page is observed."
                ),
                "code": "harness_observation_required",
                "rule": "blind",
                "blindClicks": self._blind_clicks,
                "hint": (
                    "Observe first: kahin_mirage_snapshot, kahin_screenshot, kahin_agent_status "
                    "or kahin_mirage_dom_events. Any observation re-enables clicking."
                ),
            }
        return None

    def _active_tab_key(self) -> tuple[Any, str] | tuple[None, str]:
        from kahin import _state as state  # noqa: PLC0415
        from kahin.the_twins.mirage import Mirage  # noqa: PLC0415

        engine = state._current_engine
        if not isinstance(engine, Mirage) or not engine.is_alive():
            return None, "default"
        get_cur = getattr(engine, "get_current_target", None)
        target = get_cur() if callable(get_cur) else engine._current_target
        sid = engine._sessions.get(target or "")
        return engine, (sid if isinstance(sid, str) and sid else "default")

    async def _maybe_auto_visual(
        self,
        name: str,
        raw: Any,
        unsuccessful: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        if not self.auto_visual_enabled or name in _NO_AUTO_VISUAL_TOOLS:
            return None
        engine, tab_key = self._active_tab_key()
        if unsuccessful is None:
            if name not in _DIAGNOSTIC_TOOLS and name not in _PRESERVE_STREAK_TOOLS:
                self._visual_streaks.pop(tab_key, None)
            return None
        if engine is None or tab_key in self._auto_visual_inflight:
            return None
        cause = unsuccessful.get("cause")
        if cause in {"pending_js_dialog", "dead_pipe"}:
            return None
        open_dialogs = getattr(engine, "open_dialogs", None)
        if callable(open_dialogs) and tab_key != "default" and open_dialogs(tab_key):
            return None

        streak = self._visual_streaks.setdefault(tab_key, {"count": 0, "first_png": None, "first_label": None})
        streak["count"] += 1
        count = streak["count"]

        from kahin import media as _media  # noqa: PLC0415

        if count == 1:
            try:
                ctx = await _media.collect_page_visual_context(
                    engine, session_id=None if tab_key == "default" else tab_key, full_page=False, collect_redact=True, timeout=1.5,
                )
                if not ctx.get("contextComplete"):
                    return None
                shot = await asyncio.wait_for(
                    engine.call(
                        "Page.captureScreenshot",
                        {"format": "png", "fullPage": False},
                        session_id=None if tab_key == "default" else tab_key,
                    ),
                    timeout=2.5,
                )
                raw_b64 = shot.get("data") if isinstance(shot, dict) else None
                if isinstance(raw_b64, str) and raw_b64.strip():
                    png_bytes, w1, h1 = _media.ensure_png(base64.b64decode(raw_b64))
                    if ctx.get("sensitiveRects"):
                        sx, sy = _media.effective_scale(w1, h1, ctx, full_page=False)
                        png_bytes, _ = _media.redact_png(png_bytes, ctx["sensitiveRects"], scale_x=sx, scale_y=sy)
                    streak["first_png"] = png_bytes
                    streak["first_label"] = f"Deneme 1: {name}"
            except Exception:  # noqa: BLE001 - tanı çekimi ana çağrıyı bozmaz
                pass
            return None

        if count < 2 or count % 2 != 0:
            return None

        self._auto_visual_inflight.add(tab_key)
        try:
            sid = None if tab_key == "default" else tab_key
            ctx = await _media.collect_page_visual_context(
                engine, session_id=sid, full_page=False, collect_redact=True, timeout=1.5,
            )
            shot = await asyncio.wait_for(
                engine.call("Page.captureScreenshot", {"format": "png", "fullPage": False}, session_id=sid),
                timeout=3.0,
            )
            raw_b64 = shot.get("data") if isinstance(shot, dict) else None
            if not isinstance(raw_b64, str) or not raw_b64.strip():
                return None
            if not ctx.get("contextComplete"):
                ctx = await _media.collect_page_visual_context(
                    engine, session_id=sid, full_page=False, collect_redact=True, timeout=1.5,
                )
            if not ctx.get("contextComplete"):
                streak["first_png"] = None
                return None
            current_png, cw, ch = _media.ensure_png(base64.b64decode(raw_b64))
            redacted_total = 0
            if ctx.get("sensitiveRects"):
                sx, sy = _media.effective_scale(cw, ch, ctx, full_page=False)
                current_png, r_cur = _media.redact_png(current_png, ctx["sensitiveRects"], scale_x=sx, scale_y=sy)
                redacted_total += r_cur

            frames: list[tuple[str, bytes]] = []
            if isinstance(streak.get("first_png"), bytes):
                frames.append((str(streak.get("first_label") or "Deneme 1"), streak["first_png"]))
                frames.append((f"Deneme {count}: {name}", current_png))
            else:
                frames.append((f"Gorunum (Deneme {count}): {name}", current_png))
                if int(ctx.get("scrollHeight") or 0) > int(ctx.get("innerHeight") or 0) * 1.25:
                    try:
                        full_ctx = await _media.collect_page_visual_context(
                            engine, session_id=sid, full_page=True, collect_redact=True, timeout=1.5,
                        )
                        if full_ctx.get("contextComplete"):
                            full_shot = await asyncio.wait_for(
                                engine.call("Page.captureScreenshot", {"format": "png", "fullPage": True}, session_id=sid),
                                timeout=3.0,
                            )
                            full_b64 = full_shot.get("data") if isinstance(full_shot, dict) else None
                            if isinstance(full_b64, str) and full_b64.strip():
                                full_png, fw, fh = _media.ensure_png(base64.b64decode(full_b64))
                                if full_ctx.get("sensitiveRects"):
                                    fsx, fsy = _media.effective_scale(fw, fh, full_ctx, full_page=True)
                                    full_png, r_full = _media.redact_png(
                                        full_png, full_ctx["sensitiveRects"], scale_x=fsx, scale_y=fsy,
                                    )
                                    redacted_total += r_full
                                frames.append(("Tam Sayfa", full_png))
                    except Exception:  # noqa: BLE001
                        pass

            header = f"Oto-Tani Suiti | {name} | deneme={count} | {unsuccessful.get('error', '')}"
            suite_png, width, height = _media.stitch_suite_png(frames, header)
            short_tool = name.replace("kahin_mirage_", "").replace("kahin_", "")
            filename = _media.build_png_filename(
                url=str(ctx.get("url") or ""),
                title=str(ctx.get("title") or ""),
                kind=f"oto-tani-{short_tool}",
            )
            delivery = await _media.deliver_png(suite_png, filename, None, topic=f"Oto-tani: {name}")
            streak["first_png"] = None
            if not delivery.get("ok"):
                return {
                    "triggered": True,
                    "attempts": count,
                    "stitched": True,
                    "error": delivery.get("error"),
                    "delivery": delivery,
                }
            vision_info = None
            run_vision, _ = _media.should_run_vision("auto")
            if run_vision:
                vision_info = await _media.analyze_with_vision_model(
                    suite_png,
                    local_path=delivery.get("path"),
                    prompt=f"Ajan {name} aracında {count} kez sonuç alamadı ({unsuccessful.get('error')}). Görseldeki nedeni özetle.",
                    timeout=25.0,
                )
            self._blind_clicks = 0
            info: dict[str, Any] = {
                "triggered": True,
                "attempts": count,
                "stitched": True,
                "panelCount": len(frames),
                "path": delivery.get("path"),
                "filename": filename,
                "format": "png",
                "bytes": len(suite_png),
                "width": width,
                "height": height,
                "redacted": redacted_total > 0 or bool(ctx.get("sensitiveRects")),
                "redactedRegions": redacted_total,
                "delivery": delivery,
                "vision": vision_info,
            }
            self._last_auto_visual = info
            self._last_auto_visual_by_tab[tab_key] = info
            return info
        except Exception:  # noqa: BLE001
            return None
        finally:
            self._auto_visual_inflight.discard(tab_key)

    async def record(self, name: str, arguments: dict[str, Any] | None, raw: Any, error: BaseException | None) -> Any:
        """Account one finished call (success or failure) and attach auto-visual suite when stuck."""
        if not self.enabled:
            return raw
        self._observe_engine()
        _, tab_key = self._active_tab_key()
        sig = _signature(name, arguments, tab_key=tab_key)
        if error is not None:
            from kahin import media as _media  # noqa: PLC0415

            failure: dict[str, Any] | None = {
                "error": f"{type(error).__name__}: {_media.redact_text(str(error))[:_ERROR_TEXT_LIMIT]}",
                "code": "tool_exception",
                "cause": _exception_cause(error),
            }
        else:
            failure = _failure_of(raw)

        unsuccessful = failure if failure is not None else _unsuccessful_of(name, raw)

        if name in _CLICK_TOOLS:
            self._blind_clicks += 1
        elif name in _OBSERVATION_TOOLS and failure is None:
            self._blind_clicks = 0

        if failure is None:
            self._failures.pop(sig, None)
            self._consecutive_stalls = 0
            if name in _RECOVERY_TOOLS:
                self._halt = None
                self._failures.clear()
                self._visual_streaks.clear()
                self._last_auto_visual = None
                self._last_auto_visual_by_tab.clear()
            auto_info = await self._maybe_auto_visual(name, raw, unsuccessful)
            if auto_info is not None:
                return _attach_auto_visual(raw, auto_info)
            return raw

        entry = {"tool": name, "at": round(time.time(), 3), **failure}
        self._recent.append(entry)
        slot = self._failures.setdefault(sig, {"count": 0, "last": None})
        slot["count"] += 1
        slot["last"] = failure
        if _is_stall(failure):
            self._consecutive_stalls += 1
            cause = failure.get("cause")
            if cause in _PAGE_LOCK_CAUSES:
                self._stalled_paths[sig] = {"tool": name, "cause": cause, "error": failure.get("error")}
            if self._consecutive_stalls >= self.timeout_halt and self._halt is None:
                self._halt = {
                    "since": round(time.time(), 3),
                    "reason": f"{self._consecutive_stalls} consecutive stalls (last: {name})",
                    "dump": await self._state_dump(),
                }
        else:
            self._consecutive_stalls = 0

        auto_info = await self._maybe_auto_visual(name, raw, unsuccessful)
        if auto_info is not None:
            return _attach_auto_visual(raw, auto_info)
        return raw

    async def _state_dump(self) -> dict[str, Any]:
        """Engine health + window inventory + recent failures, all bounded."""
        from kahin import _state as state  # noqa: PLC0415

        dump: dict[str, Any] = {"recentFailures": list(self._recent), "engine": None, "inventory": None}
        engine = state._current_engine
        if engine is None:
            return dump
        health = getattr(engine, "health", None)
        if callable(health):
            try:
                dump["engine"] = await asyncio.wait_for(health(), timeout=3.0)
            except Exception as exc:  # noqa: BLE001 - a dump never raises
                dump["engine"] = {"error": f"{type(exc).__name__}: {str(exc)[:160]}"}
        last_stall = getattr(engine, "_last_stall", None)
        if isinstance(last_stall, tuple) and len(last_stall) == 2:
            dump["lastStall"] = last_stall[1]
        try:
            from kahin import window_inventory  # noqa: PLC0415

            dump["inventory"] = await window_inventory.collect(engine, timeout=3.0)
        except Exception as exc:  # noqa: BLE001
            dump["inventory"] = {"error": f"{type(exc).__name__}: {str(exc)[:160]}"}
        return dump

    def operator_reset(self, reason: str) -> dict[str, Any]:
        before = self.snapshot()
        engine_ref = self._engine_ref
        generation = self._generation
        self.reset_state()
        self._engine_ref = engine_ref
        self._generation = generation
        return {"status": "reset", "reason": reason, "before": before}


def _attach_stall(raw: Any, started: float) -> Any:
    """Give a flattened error answer the stall diagnosis it lost on the way up."""
    if not isinstance(raw, str) or _failure_of(raw) is None:
        return raw
    from kahin import _state as state  # noqa: PLC0415

    last = getattr(state._current_engine, "_last_stall", None)
    if not (isinstance(last, tuple) and len(last) == 2 and last[0] >= started):
        return raw
    payload = json.loads(raw)
    if payload.get("cause"):
        return raw
    diagnosis = last[1] if isinstance(last[1], dict) else {}
    payload["cause"] = diagnosis.get("cause")
    payload["diagnosis"] = diagnosis
    payload.setdefault("hint", diagnosis.get("hint"))
    return json.dumps(payload, indent=2, default=str)


_harness = OperatorHarness()


def get_harness() -> OperatorHarness:
    return _harness


_HOTSWAP_PROTECTED = frozenset({"kahin._state", "kahin._mcp", "kahin._healer", "kahin.oracle", "kahin.harness"})
_HOTSWAP_STATEFUL_TOOLS = frozenset({
    "kahin.tools.screencast_server_mirage",
    "kahin.tools.passkey_mirage",
    "kahin.tools.vault_login_mirage",
})
_HOTSWAP_SHARED_CORE = frozenset({
    "kahin.the_twins.mirage",
    "kahin.the_twins.shadow",
    "kahin.the_source.architect",
    "kahin.tools._common",
    "kahin.residual_self.fate",
    "kahin.humanize",
    "kahin.locators",
    "kahin.actionability",
    "kahin.expect",
    "kahin.page_state",
    "kahin.media",
    "kahin.dom_stream",
    "kahin.agent_snapshot",
    "kahin.window_inventory",
    "kahin.tools.pilot_mirage",
})
_HOTSWAP_CORE_ORDER: tuple[str, ...] = (
    "kahin.locators",
    "kahin.actionability",
    "kahin.dom_stream",
    "kahin.agent_snapshot",
    "kahin.media",
    "kahin.page_state",
    "kahin.humanize",
    "kahin.expect",
    "kahin.residual_self.fate",
    "kahin.the_source.architect",
    "kahin.the_twins.chassis",
    "kahin.the_twins.capabilities",
    "kahin.the_twins.mirage",
    "kahin.the_twins.shadow",
)
_HOTSWAP_CORE_RANK = {mod: idx for idx, mod in enumerate(_HOTSWAP_CORE_ORDER)}
_MODULE_MTIMES: dict[str, int] = {}
_MCP_INSTRUCTIONS_MTIME: int | None = None
_KAHIN_ROOT = str(Path(__file__).resolve().parent)
_JUGGLER_TRACE_RE = re.compile(r"chrome://juggler/content/([^\s:'\"]+):(\d+)")


def _migrate_engine_class(mod_name: str, mod: Any) -> None:
    """Keep the live engine instance bound to the reloaded Mirage/Obscura class."""
    cls_name = {"kahin.the_twins.mirage": "Mirage", "kahin.the_twins.shadow": "Obscura"}.get(mod_name)
    if not cls_name:
        return
    new_cls = getattr(mod, cls_name, None)
    if not isinstance(new_cls, type):
        return
    from kahin import _state as state  # noqa: PLC0415

    eng = state._current_engine
    if eng is not None and type(eng).__name__ == new_cls.__name__ and type(eng) is not new_cls:
        eng.__class__ = new_cls


def _expand_hotswap_targets(targets: list[str]) -> list[str]:
    """Order reloads bottom-up and include dependent non-stateful tool modules."""
    target_set = set(targets)
    if any(t in _HOTSWAP_SHARED_CORE for t in target_set):
        for name in list(sys.modules):
            if (
                name.startswith("kahin.tools.")
                and name not in _HOTSWAP_PROTECTED
                and name not in _HOTSWAP_STATEFUL_TOOLS
                and name != "kahin.tools"
            ):
                target_set.add(name)

    def _order_key(name: str) -> tuple[int, int, str]:
        if not name.startswith("kahin.tools."):
            if name in _HOTSWAP_CORE_RANK:
                return (0, _HOTSWAP_CORE_RANK[name], name)
            return (1, 0, name)
        if name == "kahin.tools._common":
            return (2, 0, name)
        if name == "kahin.tools.pilot_mirage":
            return (3, 0, name)
        if name == "kahin.tools.dom_stream_mirage":
            return (4, 0, name)
        return (5, 0, name)

    return sorted(target_set, key=_order_key)


def _extract_mcp_instructions_from_file(path: str) -> str | None:
    """Parse ``FastMCP(..., instructions=...)`` string constant from ``kahin/_mcp.py``."""
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=path)
    except (OSError, SyntaxError):
        return None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        func_name = func.id if isinstance(func, ast.Name) else (func.attr if isinstance(func, ast.Attribute) else None)
        if func_name != "FastMCP":
            continue
        for kw in node.keywords:
            if kw.arg == "instructions" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                return kw.value.value
    return None


def _refresh_mcp_instructions(mcp: Any) -> bool:
    """Refresh live FastMCP instructions when ``kahin/_mcp.py`` changes on disk."""
    global _MCP_INSTRUCTIONS_MTIME
    mod = sys.modules.get("kahin._mcp")
    path = getattr(mod, "__file__", None)
    if not isinstance(path, str) or not path.endswith(".py"):
        return False
    try:
        mtime = os.stat(path).st_mtime_ns
    except OSError:
        return False
    if _MCP_INSTRUCTIONS_MTIME is None:
        _MCP_INSTRUCTIONS_MTIME = mtime
        return False
    if mtime == _MCP_INSTRUCTIONS_MTIME:
        return False
    new_instructions = _extract_mcp_instructions_from_file(path)
    if new_instructions is None:
        return False
    server = getattr(mcp, "_mcp_server", None)
    if server is not None:
        server.instructions = new_instructions
    prop = getattr(type(mcp), "instructions", None)
    if not isinstance(prop, property) or prop.fset is not None:
        try:
            mcp.instructions = new_instructions
        except AttributeError:
            pass
    _MCP_INSTRUCTIONS_MTIME = mtime
    return True


def _record_module_mtimes() -> None:
    global _MCP_INSTRUCTIONS_MTIME
    mcp_mod = sys.modules.get("kahin._mcp")
    mcp_path = getattr(mcp_mod, "__file__", None)
    if isinstance(mcp_path, str) and mcp_path.endswith(".py"):
        try:
            _MCP_INSTRUCTIONS_MTIME = os.stat(mcp_path).st_mtime_ns
        except OSError:
            pass
    for name, mod in list(sys.modules.items()):
        if not name.startswith("kahin.") or name in _HOTSWAP_PROTECTED:
            continue
        path = getattr(mod, "__file__", None)
        if isinstance(path, str) and path.endswith(".py"):
            try:
                _MODULE_MTIMES[name] = os.stat(path).st_mtime_ns
            except OSError:
                pass


def _changed_kahin_modules() -> list[str]:
    changed: list[str] = []
    for name, mod in list(sys.modules.items()):
        if not name.startswith("kahin.") or name in _HOTSWAP_PROTECTED:
            continue
        path = getattr(mod, "__file__", None)
        if not isinstance(path, str) or not path.endswith(".py"):
            continue
        try:
            mtime = os.stat(path).st_mtime_ns
        except OSError:
            continue
        prev = _MODULE_MTIMES.get(name)
        if prev is not None and mtime != prev:
            changed.append(name)
    return sorted(
        changed,
        key=lambda n: (n.startswith("kahin.tools."), _HOTSWAP_CORE_RANK.get(n, len(_HOTSWAP_CORE_ORDER)), n),
    )


def _reload_one_module(
    mcp: Any,
    mod_name: str,
    *,
    preserve_fate: bool = True,
) -> tuple[bool, dict[str, Any] | None]:
    mod = sys.modules.get(mod_name)
    if mod is None:
        return False, {"error": f"module {mod_name!r} is not loaded", "code": "module_not_loaded"}
    manager = mcp._tool_manager
    tools_map = getattr(manager, "_tools", None)
    snapshot: dict[str, Any] = {}
    if isinstance(tools_map, dict):
        for tname, tobj in list(tools_map.items()):
            if getattr(getattr(tobj, "fn", None), "__module__", None) == mod_name:
                snapshot[tname] = tools_map.pop(tname)
    old_schema = getattr(mod, "_schema", None) if mod_name == "kahin.tools._common" else None
    old_fate = getattr(mod, "_fate", None) if (mod_name == "kahin.tools._common" and preserve_fate) else None
    try:
        importlib.reload(mod)
    except Exception as exc:  # noqa: BLE001 - restore tools snapshot on bad edit
        if isinstance(tools_map, dict):
            tools_map.update(snapshot)
        return False, {
            "error": f"reload failed for {mod_name}: {exc}",
            "code": "hotswap_failed",
            "rawError": traceback.format_exc(),
        }
    if mod_name == "kahin.tools._common":
        if old_schema is not None:
            mod._schema = old_schema
        if old_fate is not None:
            mod._fate = old_fate
    _migrate_engine_class(mod_name, mod)
    path = getattr(mod, "__file__", None)
    if isinstance(path, str):
        try:
            _MODULE_MTIMES[mod_name] = os.stat(path).st_mtime_ns
        except OSError:
            pass
    return True, None


def hotswap_modules(mcp: Any, target_module: str | None = None, *, auto: bool = False) -> dict[str, Any]:
    """Reload edited ``kahin.*`` modules in-process, preserving ``kahin._state``."""
    if not _MODULE_MTIMES:
        _record_module_mtimes()
    instructions_refreshed = _refresh_mcp_instructions(mcp)
    if target_module:
        if target_module in _HOTSWAP_PROTECTED:
            if target_module == "kahin._mcp" and instructions_refreshed:
                return {
                    "reloaded": [],
                    "auto": auto,
                    "enginePreserved": True,
                    "instructionsRefreshed": True,
                }
            return {"reloaded": [], "error": f"{target_module} is protected", "code": "protected_module"}
        targets = _expand_hotswap_targets([target_module])
    else:
        changed = _changed_kahin_modules()
        targets = _expand_hotswap_targets(changed) if changed else []
    if not targets:
        res: dict[str, Any] = {"reloaded": [], "auto": auto, "enginePreserved": True}
        if instructions_refreshed:
            res["instructionsRefreshed"] = True
        return res
    preserve_fate = "kahin.residual_self.fate" not in targets
    reloaded: list[str] = []
    for mod_name in targets:
        ok, err_info = _reload_one_module(mcp, mod_name, preserve_fate=preserve_fate)
        if not ok:
            return {"reloaded": reloaded, "auto": auto, **(err_info or {})}
        reloaded.append(mod_name)
    enforce_strict_tool_arguments(mcp)
    from kahin import _state as state  # noqa: PLC0415
    eng = state._current_engine
    pid = getattr(getattr(eng, "_process", None), "pid", None)
    out: dict[str, Any] = {"reloaded": reloaded, "auto": auto, "enginePreserved": True, "pid": pid}
    if instructions_refreshed:
        out["instructionsRefreshed"] = True
    return out


def _read_source_line(path: str, lineno: int) -> str | None:
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
        if 1 <= lineno <= len(lines):
            return lines[lineno - 1].strip()
    except OSError:
        pass
    return None


def _find_code_line_in_file(path: str, code_marker: str) -> tuple[int, str, str | None] | None:
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    q_double, q_single = f'"{code_marker}"', f"'{code_marker}'"
    for idx, text in enumerate(lines):
        if q_double in text or q_single in text:
            fn_name: str | None = None
            for back in range(idx, -1, -1):
                stripped = lines[back].lstrip()
                if stripped.startswith(("async def ", "def ")):
                    fn_name = stripped.split("(", 1)[0].split()[-1]
                    break
            return idx + 1, text.strip(), fn_name
    return None


def _extract_juggler_fix_point(raw_error: str) -> dict[str, Any] | None:
    m = _JUGGLER_TRACE_RE.search(raw_error or "")
    if not m:
        return None
    rel, line_str = m.group(1), m.group(2)
    lineno = int(line_str)
    disk_path = f"/home/void0x14/.local/share/kahin/engines/current/chrome/juggler/content/{rel}"
    return {
        "file": disk_path,
        "line": lineno,
        "source": _read_source_line(disk_path, lineno),
    }


_FIX_POINT_MODULES: tuple[str, ...] = (
    "tools/pilot_mirage.py",
    "tools/pilot.py",
    "tools/reliability_mirage.py",
    "tools/agent_mirage.py",
    "tools/stealth_mirage.py",
    "tools/dejavu_mirage.py",
    "tools/dejavu.py",
    "tools/storage_mirage.py",
    "tools/dialog_mirage.py",
    "the_source/architect.py",
    "residual_self/fate.py",
    "actionability.py",
    "locators.py",
    "tools/_common.py",
    "the_twins/mirage.py",
)


def _fix_point_from_traceback(raw_error: str, exc: BaseException) -> dict[str, Any] | None:
    frames = traceback.extract_tb(exc.__traceback__)
    for frame in reversed(frames):
        if frame.filename.startswith(_KAHIN_ROOT):
            info: dict[str, Any] = {
                "file": frame.filename,
                "line": frame.lineno,
                "function": frame.name,
                "source": frame.line or _read_source_line(frame.filename, frame.lineno),
            }
            if j := _extract_juggler_fix_point(raw_error):
                info["juggler"] = j
            return info
    return None


def _fix_point_from_tool_fn(fn: Any, raw_error: str) -> dict[str, Any] | None:
    try:
        src_file = inspect.getsourcefile(fn)
        src_lines, start_line = inspect.getsourcelines(fn)
    except (OSError, TypeError):
        return None
    hit_line, hit_file, hit_func, hit_source = start_line, src_file, getattr(fn, "__name__", None), None
    markers: list[str] = []
    try:
        parsed = json.loads(raw_error) if raw_error.lstrip().startswith("{") else None
        if isinstance(parsed, dict) and parsed.get("code"):
            markers.append(str(parsed["code"]))
    except (TypeError, ValueError):
        pass
    matched_in_fn = False
    for offset, text in enumerate(src_lines):
        if markers and any(m in text for m in markers):
            hit_line, matched_in_fn = start_line + offset, True
            break
    if not matched_in_fn and markers:
        search_files = [src_file] if src_file else []
        for rel in _FIX_POINT_MODULES:
            cand = str(Path(_KAHIN_ROOT) / rel)
            if cand not in search_files:
                search_files.append(cand)
        for candidate_file in search_files:
            found = _find_code_line_in_file(candidate_file, markers[0])
            if found is not None:
                hit_file, hit_line, hit_source = candidate_file, found[0], found[1]
                if found[2]:
                    hit_func = found[2]
                break
    info: dict[str, Any] = {
        "file": hit_file,
        "line": hit_line,
        "function": hit_func,
        "source": hit_source or (_read_source_line(hit_file, hit_line) if hit_file else None),
    }
    if j := _extract_juggler_fix_point(raw_error):
        info["juggler"] = j
    return info


def _extract_fix_point(tool: Any, raw_error: str, exc: BaseException | None) -> dict[str, Any] | None:
    """Locate the exact source file, line, and function for an unhealthy call."""
    if exc is not None:
        if info := _fix_point_from_traceback(raw_error, exc):
            return info
    fn = getattr(tool, "fn", None)
    if fn is not None:
        if info := _fix_point_from_tool_fn(fn, raw_error):
            return info
    return _extract_juggler_fix_point(raw_error)


def _build_kahin_health(
    tool: Any,
    raw: Any,
    exc: BaseException | None,
) -> dict[str, Any]:
    """Mandatory per-call health report with raw error + pinpoint fixPoint."""
    from kahin import _state as state  # noqa: PLC0415

    eng = state._current_engine
    engine_kind = type(eng).__name__.lower() if eng is not None else None
    alive = bool(eng.is_alive()) if eng is not None and callable(getattr(eng, "is_alive", None)) else False
    pid = getattr(getattr(eng, "_process", None), "pid", None)
    fn_mod = getattr(getattr(tool, "fn", None), "__module__", None)

    raw_error: str | None = None
    if exc is not None:
        raw_error = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
    elif isinstance(raw, str):
        failure = _failure_of(raw)
        if failure is not None:
            raw_error = raw

    if raw_error is None:
        return {"ok": True, "engine": engine_kind, "alive": alive, "pid": pid, "hotswap": True}
    return {
        "ok": False,
        "engine": engine_kind,
        "alive": alive,
        "pid": pid,
        "rawError": raw_error,
        "fixPoint": _extract_fix_point(tool, raw_error, exc),
        "hotswap": {
            "available": True,
            "module": fn_mod,
            "tool": "kahin_hotswap",
            "autoReloadOnEdit": True,
        },
    }


def _attach_kahin_health(
    raw: Any,
    health: dict[str, Any],
    tool: Any,
    convert_result: bool,
) -> Any:
    """Attach ``kahinHealth`` to every tool response without breaking scalar returns."""
    if isinstance(raw, str) and raw.lstrip().startswith("{"):
        try:
            payload = json.loads(raw)
            if isinstance(payload, dict):
                payload["kahinHealth"] = health
                enriched = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
                return tool.fn_metadata.convert_result(enriched) if convert_result else enriched
        except (TypeError, ValueError):
            pass
    if convert_result:
        health_content = mcp_types.TextContent(
            type="text",
            text=json.dumps({"kahinHealth": health}, indent=2, ensure_ascii=False, default=str),
        )
        converted = tool.fn_metadata.convert_result(raw)
        if isinstance(converted, tuple) and len(converted) == 2 and isinstance(converted[0], list):
            return ([*converted[0], health_content], converted[1])
        if isinstance(converted, mcp_types.CallToolResult):
            converted.content.append(health_content)
            return converted
        if isinstance(converted, list):
            return [*converted, health_content]
        return converted
    return raw


def install(mcp: Any) -> None:
    """Wrap FastMCP's tool dispatch once; every client call passes the harness."""
    enforce_strict_tool_arguments(mcp)
    _record_module_mtimes()
    manager = mcp._tool_manager
    if getattr(manager, "_kahin_harness_installed", False):
        return
    original = manager.call_tool

    async def call_tool(
        name: str,
        arguments: dict[str, Any],
        context: Any = None,
        convert_result: bool = False,
    ) -> Any:
        hotswap_modules(mcp, auto=True)
        tool = manager.get_tool(name)
        if tool is None:
            return await original(name, arguments, context=context, convert_result=convert_result)

        arguments = _normalize_tool_arguments(tool, arguments)

        # Bilinmeyen argüman reddi (TercihSaygı) KAHIN_HARNESS=0 olsa bile aktiftir:
        # yanlış/uydurulmuş veya eski şema parametresi asla sessizce yutulamaz.
        unknown_err = _unexpected_arguments_error(name, tool, arguments)
        if unknown_err is not None:
            await _harness.record(
                name,
                arguments if isinstance(arguments, dict) else None,
                unknown_err,
                None,
            )
            health = _build_kahin_health(tool, unknown_err, None)
            if convert_result:
                enriched = _attach_kahin_health(unknown_err, health, tool, False)
                return mcp_types.CallToolResult(
                    content=[mcp_types.TextContent(type="text", text=str(enriched))],
                    isError=True,
                )
            return _attach_kahin_health(unknown_err, health, tool, False)
        annotations = getattr(tool, "annotations", None)
        read_only = bool(getattr(annotations, "readOnlyHint", False))
        refusal = _harness.precheck(name, arguments, read_only)
        if refusal is not None:
            raw: Any = json.dumps({**refusal, "tool": name}, indent=2, default=str)
            health = _build_kahin_health(tool, raw, None)
            return _attach_kahin_health(raw, health, tool, convert_result)
        started = time.monotonic()
        from kahin.subagent import (  # noqa: PLC0415
            extract_caller_identity,
            set_active_subagent_context,
            reset_active_subagent_context,
        )

        caller_id, target_id = extract_caller_identity(arguments, context)
        token = set_active_subagent_context(caller_id=caller_id, target_id=target_id)
        try:
            engine = _active_mirage()
            open_before: list[dict[str, Any]] = []
            if engine is not None:
                sid = engine.current_session_id()
                open_before = engine.open_dialogs(sid) if sid else []
                if open_before and name not in _DIALOG_ALLOWED_TOOLS:
                    from kahin.the_twins.mirage import describe_dialog  # noqa: PLC0415

                    described = [describe_dialog(item) for item in open_before]
                    raw = json.dumps(
                        {
                            "error": (
                                "Bu sekmede karar veya girdi bekleyen etkileşimli bir JS dialog açık; "
                                f"{name} çalıştırılamaz."
                            ),
                            "code": "dialog_response_required",
                            "tool": name,
                            "dialog": described[0],
                            "openDialogs": described,
                            "hint": (
                                "Takla atmadan dialog.howToResolve içindeki "
                                "kahin_mirage_dialog_accept veya kahin_mirage_dialog_dismiss çağrısını kullan."
                            ),
                        },
                        indent=2,
                        ensure_ascii=False,
                        default=str,
                    )
                    return _attach_kahin_health(
                        raw, _build_kahin_health(tool, raw, None), tool, convert_result,
                    )
            before_open_ids = {item.get("dialogId") for item in open_before}

            try:
                raw = await original(name, arguments, context=context, convert_result=False)
            except BaseException as exc:
                if isinstance(exc, Exception):
                    await _harness.record(name, arguments, None, exc)
                    err_payload = json.dumps(
                        {
                            "error": f"{type(exc).__name__}: {exc}",
                            "code": "tool_exception",
                            "tool": name,
                            "kahinHealth": _build_kahin_health(tool, None, exc),
                        },
                        indent=2,
                        ensure_ascii=False,
                        default=str,
                    )
                    if convert_result:
                        return mcp_types.CallToolResult(
                            content=[mcp_types.TextContent(type="text", text=err_payload)],
                            isError=True,
                        )
                    return err_payload
                raise
            raw = _attach_stall(raw, started)

            post_engine = _active_mirage()
            if post_engine is not None:
                await post_engine.flush_auto_dialogs()
                sid_after = post_engine.current_session_id()
                auto_dialogs, max_auto_seq = post_engine.peek_unreported_auto_dialogs(sid_after)
                open_after = post_engine.open_dialogs(sid_after) if sid_after else []
                new_interactive = [
                    item for item in open_after if item.get("dialogId") not in before_open_ids
                ]
                if new_interactive and _is_dialog_stall_raw(raw):
                    from kahin.the_twins.mirage import describe_dialog  # noqa: PLC0415

                    described_open = [describe_dialog(item) for item in new_interactive]
                    raw = json.dumps(
                        {
                            "status": "dialog_opened",
                            "tool": name,
                            "dialog": described_open[0],
                            "dialogs": [*auto_dialogs, *described_open],
                        },
                        indent=2,
                        ensure_ascii=False,
                        default=str,
                    )
                    if auto_dialogs:
                        post_engine.mark_auto_dialogs_delivered(sid_after, max_auto_seq)
                elif new_interactive:
                    if isinstance(raw, str):
                        try:
                            payload = json.loads(raw)
                        except (TypeError, ValueError):
                            payload = None
                        if isinstance(payload, dict):
                            from kahin.the_twins.mirage import describe_dialog  # noqa: PLC0415

                            described_open = [describe_dialog(item) for item in new_interactive]
                            if (
                                "nextDialog" not in payload
                                and "dialog" not in payload
                                and "dialogOpened" not in payload
                            ):
                                payload["dialogOpened"] = described_open[0]
                            raw = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
                    if auto_dialogs:
                        raw, injected = _inject_auto_dialogs(raw, auto_dialogs)
                        if injected:
                            post_engine.mark_auto_dialogs_delivered(sid_after, max_auto_seq)
                elif auto_dialogs:
                    raw, injected = _inject_auto_dialogs(raw, auto_dialogs)
                    if injected:
                        post_engine.mark_auto_dialogs_delivered(sid_after, max_auto_seq)

            raw = await _harness.record(name, arguments, raw, None)
            health = _build_kahin_health(tool, raw, None)
            return _attach_kahin_health(raw, health, tool, convert_result)
        finally:
            reset_active_subagent_context(token)

    manager.call_tool = call_tool
    manager._kahin_harness_installed = True
