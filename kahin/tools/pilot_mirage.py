"""pilot_mirage.py — Mirage (Camoufox/Juggler) PILOT tools.

Faz 9 Task 3: DOM, Input and PageEx tools, every one backed by a REAL
Juggler surface (verified against microsoft/playwright
``browser_patches/firefox/juggler/protocol/Protocol.js``):

- DOM tools: Runtime.evaluate for queries, Page.dispatchMouseEvent for
  clicks/hover, Page.insertText for typing.
- Input tools: Page.dispatchMouseEvent / Page.dispatchKeyEvent (repeat is a
  REQUIRED bool per the protocol) / Page.dispatchWheelEvent.
- PageEx tools: Page.reload / Page.goBack / Page.goForward (frameId via
  Page.getFrameTree) / window.stop() evaluate / Page.getFrameTree /
  content+size evaluate.

Nothing here is faked: every call maps to a Juggler method or to a real
evaluate+dispatch+buffer chain.
"""

from __future__ import annotations

import asyncio
import math
from numbers import Integral, Real
from typing import Any

import orjson

from kahin._mcp import mcp
from kahin.actionability import wait_for_ready
from kahin.humanize import KeySpec, key_defaults as _key_defaults, resolve_key
from kahin.locators import VISIBLE_CHECK_JS, parse_locator, selector_all_js, selector_js
from kahin.page_state import collect_page_state, current_network_index, extract_visible_text_js
from kahin.residual_self.fate import (
    fallback_role_selector,
    learn_flow_delta,
    lookup_stored_flow,
    observe_reaction_js,
    resolve_dynamic_flow,
)
from kahin.tools._common import (
    _DW,
    _RO,
    _RW,
    _get_fate,
    _healer_ref,
    _mirage_call,
    _mirage_eval_result,
    _mirage_evaluate,
    _mirage_engine,
    _require_mirage,
)


_MAX_SELECTOR_LENGTH = 16_384
_MAX_FRAME_ID_LENGTH = 512
_MAX_ATTRIBUTE_LENGTH = 1_024
_MAX_INPUT_TEXT_LENGTH = 16_384
_MAX_KEY_TEXT_LENGTH = 4_096
_MAX_QUERY_LIMIT = 1_000
_MAX_WAIT_TIMEOUT = 120.0
_MAX_COORDINATE = 100_000.0
_MAX_WHEEL_DELTA = 100_000.0
_MAX_RETURNED_TEXT = 100_000


def _json_error(tool: str, message: str, code: str = "tool_error", **details: Any) -> str:
    payload: dict[str, Any] = {"error": message, "code": code, "tool": tool}
    payload.update(details)
    return orjson.dumps(payload, option=orjson.OPT_INDENT_2).decode()


def _text_arg(
    value: Any, *, tool: str, field: str, maximum: int, allow_none: bool = False,
) -> tuple[str | None, str | None]:
    if value is None and allow_none:
        return None, None
    if not isinstance(value, str):
        return None, _json_error(tool, f"{field} must be a string", "invalid_argument", field=field)
    if len(value) > maximum:
        return None, _json_error(
            tool,
            f"{field} exceeds the maximum length of {maximum}",
            "argument_too_large",
            field=field,
            maximum=maximum,
            received=len(value),
        )
    return value, None


def _validate_frame_id(frame_id: Any, tool: str) -> str | None:
    if frame_id is None:
        return None
    if not isinstance(frame_id, str) or not frame_id.strip():
        return _json_error(tool, "frame_id must be a non-empty string", "invalid_argument", field="frame_id")
    if len(frame_id) > _MAX_FRAME_ID_LENGTH:
        return _json_error(
            tool,
            f"frame_id exceeds the maximum length of {_MAX_FRAME_ID_LENGTH}",
            "argument_too_large",
            field="frame_id",
            maximum=_MAX_FRAME_ID_LENGTH,
            received=len(frame_id),
        )
    return None


def _bounded_float(value: Any, *, minimum: float, maximum: float, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(number):
        return default
    return max(minimum, min(maximum, number))


def _bounded_int(value: Any, *, minimum: int, maximum: int, default: int) -> int:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(number):
        return default
    return int(max(minimum, min(maximum, number)))


def _strict_float(
    value: Any,
    *,
    tool: str,
    field: str,
    minimum: float,
    maximum: float,
) -> tuple[float, str | None]:
    """Validate a browser coordinate/delta; never turn bad input into a click."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return 0.0, _json_error(tool, f"{field} must be a finite number", "invalid_argument", field=field)
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0, _json_error(tool, f"{field} must be a finite number", "invalid_argument", field=field)
    if not math.isfinite(number) or not minimum <= number <= maximum:
        return 0.0, _json_error(
            tool,
            f"{field} must be between {minimum:g} and {maximum:g}",
            "invalid_argument",
            field=field,
        )
    return number, None


def _strict_int(
    value: Any,
    *,
    tool: str,
    field: str,
    minimum: int,
    maximum: int,
) -> tuple[int, str | None]:
    if isinstance(value, bool) or not isinstance(value, Integral):
        return 0, _json_error(tool, f"{field} must be an integer", "invalid_argument", field=field)
    number = int(value)
    if not minimum <= number <= maximum:
        return 0, _json_error(
            tool,
            f"{field} must be between {minimum} and {maximum}",
            "invalid_argument",
            field=field,
        )
    return number, None


def _parse_mouse_button(value: Any, *, tool: str, field: str = "button") -> tuple[int, str | None]:
    if isinstance(value, str):
        mapped = {"left": 0, "middle": 1, "right": 2, "0": 0, "1": 1, "2": 2}.get(value.strip().lower())
        if mapped is not None:
            return mapped, None
    return _strict_int(value, tool=tool, field=field, minimum=0, maximum=2)


def _is_error_response(raw: str) -> bool:
    try:
        payload = orjson.loads(raw)
    except orjson.JSONDecodeError:
        return True
    return isinstance(payload, dict) and bool(payload.get("error"))


def _is_empty_json_reply(raw: Any) -> bool:
    if raw is None or raw == "" or raw == "{}":
        return True
    if not isinstance(raw, str):
        return raw == {}
    try:
        parsed = orjson.loads(raw)
        return parsed == {} or parsed is None
    except orjson.JSONDecodeError:
        return False


_EDITABLE_PREPARE_BODY_JS = (
    "  const tag = String(el.tagName || '').toLowerCase();"
    "  const inputType = String(el.type || '').toLowerCase();"
    "  const editable = el.isContentEditable || tag === 'textarea' || (tag === 'input' && !['button','checkbox','file','hidden','image','radio','range','reset','submit'].includes(inputType));"
    "  if (!editable) return {error: 'element is not editable', code: 'not_editable'};"
    "  if (el.disabled || el.readOnly || el.getAttribute('aria-disabled') === 'true') return {error: 'element is disabled or read-only', code: 'not_editable'};"
    "  const doc = el.ownerDocument || document;"
    "  const win = doc.defaultView || window;"
    "  const before = el.isContentEditable ? String(el.textContent || '') : String(el.value || '');"
    "  const hasContent = before.length > 0 || Boolean(!el.isContentEditable && el.validity && el.validity.badInput);"
    "  el.focus();"
    "  let needsClear = false;"
    "  let needsEndKey = false;"
    "  if (clear && hasContent) {"
    "    if (el.isContentEditable) {"
    "      const r = doc.createRange();"
    "      r.selectNodeContents(el);"
    "      const s = win.getSelection();"
    "      if (s) { s.removeAllRanges(); s.addRange(r); }"
    "      needsClear = true;"
    "    } else if (typeof el.select === 'function') {"
    "      el.select();"
    "      needsClear = true;"
    "    }"
    "  } else if (!clear && hasContent) {"
    "    if (el.isContentEditable) {"
    "      const r = doc.createRange();"
    "      r.selectNodeContents(el);"
    "      r.collapse(false);"
    "      const s = win.getSelection();"
    "      if (s) { s.removeAllRanges(); s.addRange(r); }"
    "    } else if (supportsSelectionRange && typeof el.setSelectionRange === 'function') {"
    "      try { el.setSelectionRange(before.length, before.length); } catch (_) { needsEndKey = true; }"
    "    } else {"
    "      needsEndKey = true;"
    "    }"
    "  }"
    "  const root = el.getRootNode ? el.getRootNode() : doc;"
    "  const ready = doc.activeElement === el || (root && root.activeElement === el);"
)


def _editable_prepare_js(clear: bool, *, supports_selection_range: bool = True) -> str:
    return (
        f"  const clear = {'true' if clear else 'false'};\n"
        f"  const supportsSelectionRange = {'true' if supports_selection_range else 'false'};\n"
        f"{_EDITABLE_PREPARE_BODY_JS}"
    )


async def _dispatch_key_spec(
    tool: str,
    spec: KeySpec,
    session_id: str,
) -> tuple[str, str, str | None]:
    """Dispatch a resolved ``KeySpec`` (with optional modifier chord and
    ``NS_ERROR_ILLEGAL_VALUE`` self-healing). Returns ``(down, up, err)``."""
    held_mods: list[KeySpec] = []
    try:
        for mod_name in spec.modifiers:
            mod_spec = resolve_key(mod_name)
            mod_res = await _safe_mirage_call(
                tool,
                "Page.dispatchKeyEvent",
                {
                    "type": "keydown",
                    "key": mod_spec.key,
                    "keyCode": mod_spec.key_code,
                    "location": mod_spec.location,
                    "code": mod_spec.code,
                    "repeat": False,
                },
                session_id=session_id,
            )
            if _is_error_response(mod_res):
                return mod_res, "{}", mod_res
            held_mods.append(mod_spec)

        code = spec.code
        key_code = spec.key_code
        base_down: dict[str, Any] = {
            "type": "keydown",
            "key": spec.key,
            "keyCode": key_code,
            "location": spec.location,
            "code": code,
            "repeat": False,
        }
        if spec.text is not None:
            base_down["text"] = spec.text

        down = await _safe_mirage_call(
            tool, "Page.dispatchKeyEvent", base_down, session_id=session_id,
        )
        if _is_error_response(down) and "NS_ERROR_ILLEGAL_VALUE" in down:
            # Self-heal: retry with empty code and keyCode=0, which Firefox accepts
            # for arbitrary Unicode/non-US keys.
            code = ""
            key_code = 0
            retry_down = {**base_down, "code": "", "keyCode": 0}
            down = await _safe_mirage_call(
                tool, "Page.dispatchKeyEvent", retry_down, session_id=session_id,
            )
            if _is_error_response(down):
                if spec.text:
                    ins = await _safe_mirage_call(
                        tool, "Page.insertText", {"text": spec.text}, session_id=session_id,
                    )
                    if not _is_error_response(ins):
                        return ins, "{}", None
                return down, "{}", down
        elif _is_error_response(down):
            return down, "{}", down

        up = await _safe_mirage_call(
            tool,
            "Page.dispatchKeyEvent",
            {
                "type": "keyup",
                "key": spec.key,
                "keyCode": key_code,
                "location": spec.location,
                "code": code,
                "repeat": False,
            },
            session_id=session_id,
        )
        if _is_error_response(up):
            return down, up, up
        return down, up, None
    finally:
        for mod_spec in reversed(held_mods):
            await _safe_mirage_call(
                tool,
                "Page.dispatchKeyEvent",
                {
                    "type": "keyup",
                    "key": mod_spec.key,
                    "keyCode": mod_spec.key_code,
                    "location": mod_spec.location,
                    "code": mod_spec.code,
                    "repeat": False,
                },
                session_id=session_id,
            )


async def _dispatch_named_key(tool: str, key: str, session_id: str) -> str | None:
    """Send a real Juggler keydown+keyup pair (e.g. Backspace or End)."""
    spec = resolve_key(key)
    _, _, err = await _dispatch_key_spec(tool, spec, session_id)
    return err


async def _clear_active_element(
    tool: str,
    frame_id: str | None,
    session_id: str,
) -> tuple[bool, str | None]:
    """Select and Backspace-clear the currently focused editable element, if any."""
    expr = (
        "(() => {"
        "  let el = document.activeElement;"
        "  while (el) {"
        "    if (el.shadowRoot && el.shadowRoot.activeElement) { el = el.shadowRoot.activeElement; continue; }"
        "    if (el.tagName === 'IFRAME') {"
        "      try { if (el.contentDocument && el.contentDocument.activeElement) { el = el.contentDocument.activeElement; continue; } } catch (_) {}"
        "    }"
        "    break;"
        "  }"
        "  if (!el || el === document.body || el === document.documentElement) return {needsClear: false};"
        "  const tag = String(el.tagName || '').toLowerCase();"
        "  const inputType = String(el.type || '').toLowerCase();"
        "  const editable = el.isContentEditable || tag === 'textarea' || (tag === 'input' && !['button','checkbox','file','hidden','image','radio','range','reset','submit'].includes(inputType));"
        "  if (!editable || el.disabled || el.readOnly || el.getAttribute('aria-disabled') === 'true') return {needsClear: false};"
        "  const before = el.isContentEditable ? String(el.textContent || '') : String(el.value || '');"
        "  const hasContent = before.length > 0 || Boolean(!el.isContentEditable && el.validity && el.validity.badInput);"
        "  if (!hasContent) return {needsClear: false};"
        "  const doc = el.ownerDocument || document;"
        "  const win = doc.defaultView || window;"
        "  if (el.isContentEditable) {"
        "    const r = doc.createRange();"
        "    r.selectNodeContents(el);"
        "    const s = win.getSelection();"
        "    if (s) { s.removeAllRanges(); s.addRange(r); }"
        "    return {needsClear: true};"
        "  }"
        "  if (typeof el.select === 'function') { el.select(); return {needsClear: true}; }"
        "  return {needsClear: false};"
        "})()"
    )
    result = await _safe_mirage_eval_result(tool, expr, frame_id, session_id=session_id)
    if isinstance(result, str):
        return False, result
    if result.get("exceptionDetails"):
        return False, _json_error(
            tool, "JavaScript evaluation failed", "javascript_error", exception=result["exceptionDetails"],
        )
    parsed, has_value = _evaluate_value(result)
    if not has_value or not isinstance(parsed, dict) or not parsed.get("needsClear"):
        return False, None
    err = await _dispatch_named_key(tool, "Backspace", session_id)
    if err:
        return False, err
    return True, None


_DEEP_ACTIVE_ELEMENT_JS = (
    "const deepActive = () => {"
    "  let a = document.activeElement;"
    "  while (a) {"
    "    const sr = a.shadowRootUnl || a.shadowRoot;"
    "    if (sr && sr.activeElement) { a = sr.activeElement; continue; }"
    "    if (a.tagName === 'IFRAME') {"
    "      try { if (a.contentDocument && a.contentDocument.activeElement) { a = a.contentDocument.activeElement; continue; } } catch (_) {}"
    "    }"
    "    break;"
    "  }"
    "  return a;"
    "};"
)


async def _wait_selector_mounted(
    tool: str,
    selector: str,
    frame_id: str | None,
    session_id: str,
    timeout: float,
) -> str | None:
    """Fast <1ms readiness probe; poll every 0.1s if selector is not yet mounted."""
    probe_expr = (
        "(() => {"
        f"  const el = {selector_js(selector)};"
        "  if (!el) return {state: 'missing'};"
        "  if (el.disabled === true || (el.matches && el.matches(':disabled')) || el.getAttribute?.('aria-disabled') === 'true') return {state: 'disabled'};"
        "  const r = el.getBoundingClientRect ? el.getBoundingClientRect() : {width: 0, height: 0};"
        "  const cs = getComputedStyle(el);"
        "  if (r.width <= 0 || r.height <= 0 || cs.display === 'none' || cs.visibility === 'hidden') return {state: 'hidden'};"
        "  return {state: 'ready'};"
        "})()"
    )
    loop = asyncio.get_running_loop()
    start = loop.time()
    deadline = start + max(0.0, float(timeout))
    last_state = "missing"
    while True:
        res = await _safe_mirage_eval_result(tool, probe_expr, frame_id, session_id=session_id)
        if isinstance(res, str):
            return res
        if not res.get("exceptionDetails"):
            val, has_val = _evaluate_value(res)
            if has_val and isinstance(val, dict):
                last_state = str(val.get("state") or "missing")
                if last_state == "ready":
                    return None
                if last_state == "hidden" and (loop.time() - start) >= 1.5:
                    return None
        if loop.time() >= deadline:
            break
        await asyncio.sleep(0.1)
    if last_state == "disabled":
        return _json_error(tool, "element is disabled or read-only", "not_editable", selector=selector, timeout=timeout)
    if last_state == "hidden":
        return None
    return _json_error(tool, "not found", "element_not_found", selector=selector, timeout=timeout)


async def _resolve_active_selector(
    tool: str,
    selector: str,
    action_kind: str,
    frame_id: str | None,
    session_id: str,
    timeout: float,
) -> tuple[str, str | None]:
    """Wait for ``selector`` to mount; on drift fall back to learned AX role+name."""
    wait_err = await _wait_selector_mounted(tool, selector, frame_id, session_id, timeout)
    if wait_err is None:
        return selector, None
    if '"element_not_found"' not in wait_err:
        return selector, wait_err
    _, _, stored = lookup_stored_flow(_mirage_engine(), _get_fate(), action_kind, selector)
    fb = fallback_role_selector(stored)
    if fb:
        fb_err = await _wait_selector_mounted(tool, fb, frame_id, session_id, min(timeout, 1.5))
        if fb_err is None:
            return fb, None
    return selector, wait_err


async def _maybe_clear_click_overlay(
    tool: str,
    selector: str,
    frame_id: str | None,
    session_id: str,
) -> None:
    """Clear residual overlays covering ``selector`` center using ``_OVERLAY_CLEAR_JS``."""
    point_expr = (
        "(() => {"
        f"  const el = {selector_js(selector)};"
        "  if (!el || !el.getBoundingClientRect) return null;"
        "  el.scrollIntoView?.({block: 'center', inline: 'center', behavior: 'instant'});"
        "  const r = el.getBoundingClientRect();"
        "  return (r.width > 0 && r.height > 0) ? {x: r.left + r.width / 2, y: r.top + r.height / 2} : null;"
        "})()"
    )
    res = await _safe_mirage_eval_result(tool, point_expr, frame_id, session_id=session_id)
    if not isinstance(res, dict):
        return
    pt, has_pt = _evaluate_value(res)
    if not has_pt or not isinstance(pt, dict):
        return
    from kahin.tools.stealth_mirage import _OVERLAY_CLEAR_JS  # noqa: PLC0415

    clear_expr = _OVERLAY_CLEAR_JS.replace("__X__", orjson.dumps(pt["x"]).decode()).replace(
        "__Y__", orjson.dumps(pt["y"]).decode(),
    )
    await _safe_mirage_eval_result(tool, clear_expr, frame_id, session_id=session_id)


async def _prepare_click_ready(
    tool: str,
    selector: str,
    action_kind: str,
    *,
    timeout: float,
    frame_id: str | None,
    session_id: str,
) -> tuple[float, float] | str:
    """Wait for click actionability with 1:1 ``needsOverlayClear`` replay & learn."""
    fate = _get_fate()
    origin, path, stored = lookup_stored_flow(_mirage_engine(), fate, action_kind, selector)
    if bool((stored or {}).get("focusBehavior", {}).get("needsOverlayClear")):
        await _maybe_clear_click_overlay(tool, selector, frame_id, session_id)
    ready = await _action_ready(tool, selector, timeout=timeout, frame_id=frame_id, session_id=session_id)
    if isinstance(ready, str) and "obscured" in ready:
        await _maybe_clear_click_overlay(tool, selector, frame_id, session_id)
        retry = await _action_ready(tool, selector, timeout=min(timeout, 3.0), frame_id=frame_id, session_id=session_id)
        if isinstance(retry, tuple):
            if origin:
                fate.record_flow_reaction(origin, path, f"{action_kind}:{selector}", {"needsOverlayClear": True})
            return retry
        return retry
    return ready


def _apply_caret_or_select_js(selector: str, clear: bool, *, supports_selection_range: bool = True) -> str:
    return (
        "(() => {"
        f"  const el = {selector_js(selector)};"
        '  if (!el) return {"error": "not found", "code": "element_not_found"};'
        f"{_editable_prepare_js(clear, supports_selection_range=supports_selection_range)}"
        "  return {hasContent, needsClear, needsEndKey};"
        "})()"
    )


async def _ensure_focus_caret_end(
    tool: str,
    selector: str,
    frame_id: str | None,
    session_id: str,
) -> None:
    """Ensure element holds focus and caret sits at end without double-clicking."""
    expr = (
        "(() => {"
        f"  {_DEEP_ACTIVE_ELEMENT_JS}"
        f"  const el = {selector_js(selector)};"
        "  if (!el) return {ok: false};"
        "  const doc = el.ownerDocument || document;"
        "  const active = deepActive();"
        "  if (active !== el) el.focus();"
        "  const ready = deepActive() === el;"
        "  if (ready) {"
        "    if (el.isContentEditable) {"
        "      const r = doc.createRange(); r.selectNodeContents(el); r.collapse(false);"
        "      const s = (doc.defaultView || window).getSelection();"
        "      if (s) { s.removeAllRanges(); s.addRange(r); }"
        "    } else if (typeof el.setSelectionRange === 'function') {"
        "      const len = String(el.value || '').length;"
        "      try { el.setSelectionRange(len, len); } catch (_) {}"
        "    }"
        "  }"
        "  return {ok: ready};"
        "})()"
    )
    res = await _safe_mirage_eval_result(tool, expr, frame_id, session_id=session_id)
    if isinstance(res, dict):
        val, has_val = _evaluate_value(res)
        if has_val and isinstance(val, dict) and val.get("ok"):
            return
    pt = await _element_point(selector, frame_id, session_id=session_id, tool=tool)
    if isinstance(pt, tuple):
        await _dispatch_mouse("mousedown", pt[0], pt[1], button=0, buttons=1, session_id=session_id)
        await _dispatch_mouse("mouseup", pt[0], pt[1], button=0, buttons=0, session_id=session_id)
        await asyncio.sleep(0.02)
        await _safe_mirage_eval_result(tool, expr, frame_id, session_id=session_id)


async def _focus_and_click_if_needed(
    tool: str,
    selector: str,
    frame_id: str | None,
    session_id: str,
) -> tuple[dict[str, Any], str | None]:
    """Focus ``selector`` and dispatch one click only if DOM/doc focus is missing."""
    focus_expr = (
        "(() => {"
        f"  {_DEEP_ACTIVE_ELEMENT_JS}"
        f"  const el = {selector_js(selector)};"
        '  if (!el) return {"error": "not found", "code": "element_not_found"};'
        "  const tag = String(el.tagName || '').toLowerCase();"
        "  const inputType = String(el.type || '').toLowerCase();"
        "  const editable = el.isContentEditable || tag === 'textarea' || (tag === 'input' && !['button','checkbox','file','hidden','image','radio','range','reset','submit'].includes(inputType));"
        "  if (!editable) return {error: 'element is not editable', code: 'not_editable'};"
        "  if (el.disabled || el.readOnly || el.getAttribute('aria-disabled') === 'true') return {error: 'element is disabled or read-only', code: 'not_editable'};"
        "  el.scrollIntoView?.({block: 'center', inline: 'center', behavior: 'instant'});"
        "  el.focus();"
        "  const doc = el.ownerDocument || document;"
        "  const active = deepActive();"
        "  const ready = active === el || doc.activeElement === el;"
        "  const before = el.isContentEditable ? String(el.textContent || '') : String(el.value || '');"
        "  return {ready, hasDocFocus: Boolean(doc.hasFocus && doc.hasFocus()), beforeLength: before.length, beforePrefix: before.slice(0, 4096), password: inputType === 'password'};"
        "})()"
    )
    res = await _safe_mirage_eval_result(tool, focus_expr, frame_id, session_id=session_id)
    if isinstance(res, str):
        return {}, res
    if res.get("exceptionDetails"):
        return {}, _json_error(tool, "JavaScript evaluation failed", "javascript_error", exception=res["exceptionDetails"])
    prep, has_val = _evaluate_value(res)
    if not has_val or not isinstance(prep, dict):
        return {}, _json_error(tool, "Browser returned an invalid focus result", "invalid_dom_result")
    if prep.get("error"):
        return {}, _json_error(tool, str(prep["error"]), str(prep.get("code") or "element_not_found"), selector=selector)
    if not prep.get("ready") or not prep.get("hasDocFocus"):
        pt = await _element_point(selector, frame_id, session_id=session_id, tool=tool)
        if isinstance(pt, tuple):
            await _dispatch_mouse("mousedown", pt[0], pt[1], button=0, buttons=1, session_id=session_id)
            await _dispatch_mouse("mouseup", pt[0], pt[1], button=0, buttons=0, session_id=session_id)
            await asyncio.sleep(0.02)
    return prep, None


async def _apply_clear_or_caret(
    tool: str,
    selector: str,
    frame_id: str | None,
    session_id: str,
    clear: bool,
    *,
    supports_selection_range: bool = True,
) -> tuple[bool, str | None]:
    """Select-and-clear existing content or move caret to the end."""
    caret_res = await _safe_mirage_eval_result(
        tool,
        _apply_caret_or_select_js(selector, clear, supports_selection_range=supports_selection_range),
        frame_id,
        session_id=session_id,
    )
    if isinstance(caret_res, str):
        return False, caret_res
    caret_val, has_caret = _evaluate_value(caret_res)
    needs_clear = bool(has_caret and isinstance(caret_val, dict) and caret_val.get("needsClear"))
    needs_end = bool(has_caret and isinstance(caret_val, dict) and caret_val.get("needsEndKey"))
    if needs_clear:
        err = await _dispatch_named_key(tool, "Backspace", session_id)
        if err:
            return True, err
        _, cur_len, _, _ = await _read_control_value(tool, selector, frame_id, session_id)
        if cur_len and cur_len > 0:
            for k in ("Control+a", "Backspace"):
                if err := await _dispatch_named_key(tool, k, session_id):
                    return True, err
    elif needs_end:
        if err := await _dispatch_named_key(tool, "End", session_id):
            return False, err
    return needs_clear, None


async def _focus_element_once(
    tool: str,
    selector: str,
    frame_id: str | None,
    session_id: str,
    *,
    clear: bool = False,
    supports_selection_range: bool = True,
) -> tuple[dict[str, Any], str | None]:
    """Focus ``selector`` (clicking if needed) BEFORE selecting/clearing or moving caret."""
    prep, err = await _focus_and_click_if_needed(tool, selector, frame_id, session_id)
    if err:
        return prep, err
    needs_clear, caret_err = await _apply_clear_or_caret(
        tool, selector, frame_id, session_id, clear, supports_selection_range=supports_selection_range,
    )
    prep["needsClear"] = needs_clear
    return prep, caret_err


async def _read_control_value(
    tool: str,
    selector: str | None,
    frame_id: str | None,
    session_id: str,
) -> tuple[str | None, int | None, bool, int]:
    """Read current value, length, password flag, and maxLength from selector or active element."""
    target = selector_js(selector) if selector else "null"
    expr = (
        "(() => {"
        f"  {_DEEP_ACTIVE_ELEMENT_JS}"
        f"  let el = {target};"
        "  if (!el) el = deepActive();"
        "  if (!el || el === document.body || el === document.documentElement) return null;"
        "  const tag = String(el.tagName || '').toLowerCase();"
        "  const type = String(el.getAttribute?.('type') || el.type || '').toLowerCase();"
        "  const isPassword = tag === 'input' && type === 'password';"
        "  let val = el.isContentEditable ? String(el.textContent || '') : el.value;"
        "  if ((val === undefined || val === null || val === '') && el.wrappedJSObject) {"
        "    try { const wv = el.wrappedJSObject.value; if (wv !== undefined && wv !== null) val = wv; } catch (_) {}"
        "  }"
        "  const text = val == null ? '' : String(val);"
        "  const maxLength = typeof el.maxLength === 'number' && el.maxLength > 0 ? el.maxLength : -1;"
        f"  return {{value: isPassword ? '[redacted]' : text.slice(0, {_MAX_RETURNED_TEXT}), length: text.length, isPassword, maxLength}};"
        "})()"
    )
    res = await _safe_mirage_eval_result(tool, expr, frame_id, session_id=session_id)
    if isinstance(res, str) or res.get("exceptionDetails"):
        return None, None, False, -1
    parsed, has_val = _evaluate_value(res)
    if not has_val or not isinstance(parsed, dict):
        return None, None, False, -1
    val = parsed.get("value")
    length = parsed.get("length")
    max_len = parsed.get("maxLength")
    return (
        val if isinstance(val, str) else None,
        length if isinstance(length, int) else None,
        bool(parsed.get("isPassword")),
        max_len if isinstance(max_len, int) else -1,
    )


async def _type_chars_loop(
    tool: str,
    normalized: str,
    selector: str | None,
    frame_id: str | None,
    session_id: str,
    needs_refocus: bool,
    cadence: list[float] | None,
) -> str | None:
    """Dispatch each resolved keystroke with optional refocus and cadence."""
    total = len(normalized)
    for index, ch in enumerate(normalized):
        if selector and index > 0 and needs_refocus:
            await _ensure_focus_caret_end(tool, selector, frame_id, session_id)
        _, _, key_err = await _dispatch_key_spec(tool, resolve_key(ch), session_id)
        if key_err:
            return key_err
        if cadence is not None and index < total - 1 and index < len(cadence) and cadence[index] > 0:
            await asyncio.sleep(cadence[index] / 1000.0)
    return None


async def _check_typed_match(
    tool: str,
    normalized: str,
    selector: str | None,
    frame_id: str | None,
    session_id: str,
    is_password: bool,
) -> tuple[str | None, int | None, bool, str, bool]:
    """Read typed value (with 30ms React flush retry) and return match status."""
    final_val, final_len, final_pw, max_len = await _read_control_value(tool, selector, frame_id, session_id)
    expected = normalized[:max_len] if max_len > 0 else normalized
    if not (selector and not is_password and not final_pw):
        return final_val, final_len, final_pw, expected, True
    if final_val != expected:
        await asyncio.sleep(0.03)
        final_val, final_len, final_pw, max_len = await _read_control_value(tool, selector, frame_id, session_id)
        expected = normalized[:max_len] if max_len > 0 else normalized
    return final_val, final_len, final_pw, expected, (final_val == expected)


async def _recover_typed_value(
    tool: str,
    normalized: str,
    selector: str,
    frame_id: str | None,
    session_id: str,
    cadence: list[float] | None,
    flow_ctx: dict[str, Any],
    fate: Any,
) -> tuple[str | None, int | None, bool, str | None]:
    """Record dynamic focus drift and re-type once; raise ``input_truncated`` if still wrong."""
    if flow_ctx.get("origin") and flow_ctx.get("flowKey") and flow_ctx.get("frameworks"):
        fate.record_flow_reaction(
            str(flow_ctx["origin"]),
            str(flow_ctx.get("path") or "/"),
            str(flow_ctx["flowKey"]),
            {"remountsOnKey": True, "dropsFocusOnKey": True},
        )
    _, ref_err = await _focus_element_once(tool, selector, frame_id, session_id, clear=True)
    if ref_err:
        return None, None, False, ref_err
    key_err = await _type_chars_loop(tool, normalized, selector, frame_id, session_id, True, cadence)
    if key_err:
        return None, None, False, key_err
    final_val, final_len, final_pw, expected, matched = await _check_typed_match(
        tool, normalized, selector, frame_id, session_id, False,
    )
    if not matched and cadence is None and normalized:
        _, ref_err = await _focus_element_once(tool, selector, frame_id, session_id, clear=True)
        if not ref_err:
            await _safe_mirage_call(tool, "Page.insertText", {"text": normalized}, session_id=session_id)
            final_val, final_len, final_pw, expected, matched = await _check_typed_match(
                tool, normalized, selector, frame_id, session_id, False,
            )
    if not matched:
        return final_val, final_len, final_pw, _json_error(
            tool,
            f"typed value truncated or rejected (expected {len(expected)} chars, got {len(final_val or '')})",
            "input_truncated",
            selector=selector,
            expectedLength=len(expected),
            actualLength=len(final_val or ""),
            value=final_val,
        )
    return final_val, final_len, final_pw, None


async def _dispatch_text_keys(
    tool: str,
    text_value: str,
    *,
    clear: bool,
    selector: str | None,
    frame_id: str | None,
    session_id: str,
    cadence: list[float] | None = None,
    timeout: float = 10.0,
) -> tuple[dict[str, Any] | None, str | None]:
    """Dispatch text via ``resolve_dynamic_flow`` + ``resolve_key`` with zero silent truncation."""
    normalized = text_value.replace("\r\n", "\n")
    active_selector = selector
    if active_selector:
        active_selector, wait_err = await _resolve_active_selector(
            tool, active_selector, "key_text", frame_id, session_id, timeout,
        )
        if wait_err:
            return None, wait_err
    sel_expr = selector_js(active_selector) if active_selector else None
    engine, fate = _mirage_engine(), _get_fate()
    flow_ctx = await resolve_dynamic_flow(
        engine, session_id, frame_id,
        selector=active_selector, selector_expr=sel_expr, action_kind="key_text", fate=fate,
    )
    focus_beh = (flow_ctx.get("flow") or {}).get("focusBehavior") or {}
    supports_sel = bool(focus_beh.get("supportsSelectionRange", True))

    cleared, is_password = False, False
    if active_selector:
        prep, err = await _focus_element_once(
            tool, active_selector, frame_id, session_id, clear=clear, supports_selection_range=supports_sel,
        )
        if err:
            return None, err
        cleared, is_password = bool(prep.get("needsClear")), bool(prep.get("password"))
    elif clear:
        cleared, clear_err = await _clear_active_element(tool, frame_id, session_id)
        if clear_err:
            return None, clear_err

    needs_refocus = bool(focus_beh.get("remountsOnKey") or focus_beh.get("dropsFocusOnKey"))
    should_observe = flow_ctx.get("mode") in ("learned_full", "learned_delta", "delta")
    if should_observe:
        await _safe_mirage_eval_result(tool, observe_reaction_js("arm", sel_expr), frame_id, session_id=session_id)

    key_err = await _type_chars_loop(tool, normalized, active_selector, frame_id, session_id, needs_refocus, cadence)
    if key_err:
        return None, key_err

    if should_observe and flow_ctx.get("origin") and flow_ctx.get("flowKey"):
        obs = await _safe_mirage_eval_result(tool, observe_reaction_js("collect", sel_expr), frame_id, session_id=session_id)
        if isinstance(obs, dict):
            reaction, has_r = _evaluate_value(obs)
            if has_r and isinstance(reaction, dict):
                fate.record_flow_reaction(str(flow_ctx["origin"]), str(flow_ctx.get("path") or "/"), str(flow_ctx["flowKey"]), reaction)

    final_val, final_len, final_pw, _, matched = await _check_typed_match(
        tool, normalized, active_selector, frame_id, session_id, is_password,
    )
    if not matched and active_selector:
        final_val, final_len, final_pw, rec_err = await _recover_typed_value(
            tool, normalized, active_selector, frame_id, session_id, cadence, flow_ctx, fate,
        )
        if rec_err:
            return None, rec_err

    return {
        "typed_length": len(normalized),
        "cleared": cleared,
        "value": final_val,
        "valueLength": final_len,
        "isPassword": is_password or final_pw,
        "flowMode": flow_ctx.get("mode"),
        "frameworks": flow_ctx.get("frameworks") or [],
    }, None


def _ensure_json_response(raw: Any, tool: str) -> str:
    if not isinstance(raw, str):
        try:
            return orjson.dumps(raw, option=orjson.OPT_INDENT_2).decode()
        except (TypeError, ValueError):
            return _json_error(tool, "Browser returned an invalid response", "invalid_engine_response")
    try:
        orjson.loads(raw)
    except orjson.JSONDecodeError:
        return _json_error(tool, raw[:1_000], "tool_failed", raw_response=True)
    return raw


def _evaluate_value(result: dict[str, Any]) -> tuple[Any, bool]:
    inner = result.get("result")
    if not isinstance(inner, dict):
        return None, False
    return inner.get("value"), "value" in inner


async def _safe_mirage_call(
    tool: str,
    method: str,
    params: dict[str, Any] | None = None,
    session_id: str | None = None,
) -> str:
    try:
        return _ensure_json_response(await _mirage_call(method, params, session_id=session_id), tool)
    except Exception as exc:  # noqa: BLE001 - public tools must return JSON errors
        return _json_error(tool, f"{method} failed: {exc}", "tool_failed")


async def _safe_mirage_evaluate(
    tool: str,
    expression: str,
    frame_id: str | None = None,
    session_id: str | None = None,
) -> str:
    try:
        return _ensure_json_response(
            await _mirage_evaluate(expression, frame_id, session_id=session_id), tool,
        )
    except Exception as exc:  # noqa: BLE001 - public tools must return JSON errors
        return _json_error(tool, f"JavaScript evaluation failed: {exc}", "tool_failed")


async def _safe_mirage_eval_result(
    tool: str,
    expression: str,
    frame_id: str | None = None,
    session_id: str | None = None,
) -> dict[str, Any] | str:
    try:
        result = await _mirage_eval_result(expression, frame_id, session_id=session_id)
    except Exception as exc:  # noqa: BLE001 - public tools must return JSON errors
        return _json_error(tool, f"JavaScript evaluation failed: {exc}", "tool_failed")
    if isinstance(result, str):
        return _ensure_json_response(result, tool)
    if not isinstance(result, dict):
        return _json_error(tool, "Browser returned an invalid evaluate response", "invalid_engine_response")
    if "error" in result:
        return _ensure_json_response(result, tool)
    return result


async def _capture_page_session(tool: str) -> tuple[str | None, str | None]:
    """Capture a live page session before a multi-step action.

    Returning the session alongside the first page lookup lets every
    evaluate/input call in the action use the same target even if another
    request switches the selected tab concurrently.
    """
    err = await _require_mirage()
    if err:
        return None, _ensure_json_response(err, tool)
    try:
        page = await _mirage_engine().ensure_page()
    except Exception as exc:  # noqa: BLE001 - public tool returns JSON
        return None, _json_error(tool, f"could not select a live page: {exc}", "session_unavailable")
    session_id = page.get("sessionId") if isinstance(page, dict) else None
    if not isinstance(session_id, str) or not session_id:
        return None, _json_error(tool, "selected page has no live session", "session_unavailable")
    return session_id, None


def _session_url(session_id: str | None) -> str | None:
    """Return the cached URL for ``session_id`` (or current target) without IPC."""
    try:
        engine = _mirage_engine()
    except Exception:  # noqa: BLE001
        return None
    infos = getattr(engine, "_target_infos", None)
    sessions = getattr(engine, "_sessions", None)
    if not isinstance(infos, dict) or not isinstance(sessions, dict):
        return None
    if session_id:
        for tid, sid in sessions.items():
            if sid == session_id:
                url = (infos.get(tid) or {}).get("url")
                return url if isinstance(url, str) and url else None
    get_cur = getattr(engine, "get_current_target", None)
    tid = get_cur() if callable(get_cur) else getattr(engine, "_current_target", None)
    url = (infos.get(tid or "") or {}).get("url")
    return url if isinstance(url, str) and url else None


async def _attach_page_state(
    payload: dict[str, Any],
    *,
    session_id: str | None,
    frame_id: str | None = None,
    before_net_len: int = 0,
    before_url: str | None = None,
    settle_ms: int = 250,
) -> None:
    """Attach live post-action ``pageState``; never fail the underlying action."""
    try:
        payload["pageState"] = await collect_page_state(
            _mirage_engine(),
            session_id,
            frame_id=frame_id,
            before_net_len=before_net_len,
            before_url=before_url,
            settle_ms=settle_ms,
        )
    except Exception:  # noqa: BLE001 - pageState must never break an action tool
        pass


def _q(selector: str) -> str:
    """Python string -> JS string literal (quotes/unicode safe)."""
    return orjson.dumps(selector).decode()


# --- shared dispatch helpers ----------------------------------------------


_last_mouse_position: tuple[float, float] = (1.0, 1.0)


def get_last_mouse_position() -> tuple[float, float]:
    """Last (x, y) dispatched through ``_dispatch_mouse``; (1.0, 1.0) until
    the first mouse event. Feeds humanized trajectory start points."""
    return _last_mouse_position


async def _dispatch_mouse(
    kind: str, x: float, y: float, *, button: int = 0, modifiers: int = 0,
    click_count: int = 1, buttons: int = 0, session_id: str | None = None,
) -> str:
    """Page.dispatchMouseEvent with the full required param set."""
    x = _bounded_float(x, minimum=0.0, maximum=_MAX_COORDINATE, default=0.0)
    y = _bounded_float(y, minimum=0.0, maximum=_MAX_COORDINATE, default=0.0)
    # Live-verified: Juggler never completes a dispatchMouseEvent at (0, 0)
    # on this Camoufox build — the call hangs until the 30s timeout and
    # leaves the input channel wedged. Nudge exact (0, 0) to (1, 1) without
    # shifting positive sub-pixel coordinates like 0.25 on 1px controls.
    if x == 0.0 and y == 0.0:
        x, y = 1.0, 1.0
    button = _bounded_int(button, minimum=0, maximum=2, default=0)
    modifiers = _bounded_int(modifiers, minimum=0, maximum=255, default=0)
    click_count = _bounded_int(click_count, minimum=1, maximum=10, default=1)
    buttons = _bounded_int(buttons, minimum=0, maximum=7, default=0)
    global _last_mouse_position
    if kind in ("mousemove", "mousedown", "mouseup"):
        _last_mouse_position = (x, y)
    params: dict[str, Any] = {
        "type": kind, "button": button, "x": x, "y": y,
        "modifiers": modifiers, "clickCount": click_count, "buttons": buttons,
    }
    return await _safe_mirage_call(
        "kahin_mirage_input", "Page.dispatchMouseEvent", params, session_id=session_id,
    )


_FRAME_OFFSET_JS = """function(el, cx, cy) {
  if (!el || !el.isConnected) return {error: "iframe is detached", code: "frame_offset_unavailable"};
  const compute = () => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    if (r.width <= 0 || r.height <= 0 || cs.display === "none" || cs.visibility === "hidden" || cs.pointerEvents === "none") {
      return {error: "iframe is not actionable", code: "element_not_actionable", reason: "not_visible"};
    }
    const bl = parseFloat(cs.borderLeftWidth) || 0;
    const bt = parseFloat(cs.borderTopWidth) || 0;
    const br = parseFloat(cs.borderRightWidth) || 0;
    const bb = parseFloat(cs.borderBottomWidth) || 0;
    const pl = parseFloat(cs.paddingLeft) || 0;
    const pt = parseFloat(cs.paddingTop) || 0;
    const pr = parseFloat(cs.paddingRight) || 0;
    const pb = parseFloat(cs.paddingBottom) || 0;
    const ow = el.offsetWidth;
    const oh = el.offsetHeight;
    const sx = ow > 0 ? r.width / ow : 1;
    const sy = oh > 0 ? r.height / oh : 1;
    const contentW = Math.max(0, (ow > 0 ? ow : r.width) - bl - br - pl - pr);
    const contentH = Math.max(0, (oh > 0 ? oh : r.height) - bt - bb - pt - pb);
    if (contentW <= 0 || contentH <= 0) {
      return {error: "iframe is not actionable", code: "element_not_actionable", reason: "not_visible"};
    }
    if (cx < -0.5 || cy < -0.5 || cx > contentW + 0.5 || cy > contentH + 0.5) {
      return {error: "element is clipped outside iframe bounds", code: "element_not_actionable", reason: "clipped"};
    }
    const quads = typeof el.getBoxQuads === "function" ? el.getBoxQuads({box: "content"}) : null;
    if (quads && quads.length > 0) {
      const q = quads[0];
      const u = cx / contentW;
      const v = cy / contentH;
      const p00 = q.p1, p10 = q.p2, p11 = q.p3, p01 = q.p4;
      const dx1 = p10.x - p11.x, dy1 = p10.y - p11.y;
      const dx2 = p01.x - p11.x, dy2 = p01.y - p11.y;
      const dx3 = p00.x - p10.x + p11.x - p01.x;
      const dy3 = p00.y - p10.y + p11.y - p01.y;
      const det = dx1 * dy2 - dx2 * dy1;
      if (Math.abs(det) > 1e-9) {
        const g = (dx3 * dy2 - dx2 * dy3) / det;
        const h = (dx1 * dy3 - dx3 * dy1) / det;
        const w = g * u + h * v + 1;
        if (Math.abs(w) > 1e-9) {
          return {
            px: ((p10.x - p00.x + g * p10.x) * u + (p01.x - p00.x + h * p01.x) * v + p00.x) / w,
            py: ((p10.y - p00.y + g * p10.y) * u + (p01.y - p00.y + h * p01.y) * v + p00.y) / w,
          };
        }
      }
      return {
        px: p00.x + (p10.x - p00.x) * u + (p01.x - p00.x) * v,
        py: p00.y + (p10.y - p00.y) * u + (p01.y - p00.y) * v,
      };
    }
    return {px: r.left + (bl + pl + cx) * sx, py: r.top + (bt + pt + cy) * sy};
  };
  let pos = compute();
  if (pos.error) return pos;
  if (pos.px < 0 || pos.py < 0 || pos.px > window.innerWidth || pos.py > window.innerHeight) {
    el.scrollIntoView({block: "center", inline: "center", behavior: "instant"});
    pos = compute();
    if (pos.error) return pos;
    if (pos.px < 0 || pos.py < 0 || pos.px > window.innerWidth || pos.py > window.innerHeight) {
      window.scrollBy({left: pos.px - window.innerWidth / 2, top: pos.py - window.innerHeight / 2, behavior: "instant"});
      pos = compute();
      if (pos.error) return pos;
    }
  }
  const px = pos.px, py = pos.py;
  if (px < 0 || py < 0 || px > window.innerWidth || py > window.innerHeight) {
    return {error: "iframe target point is outside viewport", code: "element_not_actionable", reason: "outside_viewport"};
  }
  let node = el;
  while (node) {
    const root = node.getRootNode ? node.getRootNode() : document;
    if (root && typeof root.elementFromPoint === "function") {
      const hit = root.elementFromPoint(px, py);
      if (hit && hit !== node && !node.contains(hit)) {
        return {error: "iframe is obscured", code: "element_not_actionable", reason: "obscured", hit: String(hit.tagName || "").toLowerCase()};
      }
    }
    node = root && root.host ? root.host : null;
  }
  return {x: px, y: py};
}"""


def _frame_parent_map(frame_tree: Any) -> dict[str, str | None]:
    parents: dict[str, str | None] = {}
    stack: list[tuple[Any, str | None]] = [(frame_tree, None)]
    while stack:
        node, parent_id = stack.pop()
        if not isinstance(node, dict):
            continue
        frame = node.get("frame")
        actual_parent = parent_id
        if isinstance(frame, dict):
            fid = frame.get("id")
            actual_parent = frame.get("parentId") if isinstance(frame.get("parentId"), str) else parent_id
            if isinstance(fid, str) and fid:
                parents[fid] = actual_parent
            next_parent = fid if isinstance(fid, str) and fid else actual_parent
        else:
            next_parent = actual_parent
        children = node.get("childFrames")
        if isinstance(children, list):
            stack.extend((child, next_parent) for child in children)
    return parents


def _frame_context_id(frame_id: str | None, session_id: str) -> str | None:
    if not frame_id:
        return None
    try:
        return _mirage_engine().resolve_context(frame_id, session_id=session_id)
    except Exception:  # noqa: BLE001
        return None


def _frame_nav_seq(frame_id: str | None, session_id: str) -> int:
    if not frame_id:
        return 0
    try:
        return _mirage_engine().frame_nav_seq(session_id, frame_id)
    except Exception:  # noqa: BLE001
        return 0


def _frame_context_changed(frame_id: str | None, initial_ctx: str | None, session_id: str) -> bool:
    if not frame_id:
        return False
    current = _frame_context_id(frame_id, session_id)
    return current is None or (initial_ctx is not None and current != initial_ctx)


async def _frame_alive_live(
    frame_id: str | None,
    initial_ctx: str | None,
    session_id: str,
    *,
    initial_nav_seq: int | None = None,
    flush: bool = True,
) -> bool:
    """Live roundtrip check that flushes browser event queue (catches async postMessage detach/nav)."""
    if not frame_id:
        return True
    if flush:
        await asyncio.sleep(0.02)
    if initial_nav_seq is not None and _frame_nav_seq(frame_id, session_id) != initial_nav_seq:
        return False
    if _frame_context_changed(frame_id, initial_ctx, session_id):
        return False
    if not initial_ctx:
        return False
    try:
        res = await asyncio.wait_for(
            _mirage_engine().call(
                "Runtime.evaluate",
                {"executionContextId": initial_ctx, "expression": "1", "returnByValue": True},
                session_id=session_id,
            ),
            timeout=1.5,
        )
    except Exception:  # noqa: BLE001
        return False
    if not isinstance(res, dict) or res.get("exceptionDetails"):
        return False
    if initial_nav_seq is not None and _frame_nav_seq(frame_id, session_id) != initial_nav_seq:
        return False
    if _frame_context_changed(frame_id, initial_ctx, session_id):
        return False
    try:
        tree_res = await asyncio.wait_for(
            _mirage_engine().call("Page.getFrameTree", session_id=session_id),
            timeout=1.5,
        )
        parents = _frame_parent_map(tree_res.get("frameTree") if isinstance(tree_res, dict) else None)
        if frame_id not in parents:
            return False
    except Exception:  # noqa: BLE001
        return False
    return True


async def _probe_result_or_abort(
    tool: str,
    result: Any,
    frame_id: str | None,
    session_id: str | None,
) -> dict[str, Any]:
    if isinstance(result, str):
        try:
            payload = orjson.loads(result)
        except orjson.JSONDecodeError:
            payload = None
        code = payload.get("code") if isinstance(payload, dict) else None
        if code in {"engine_unavailable", "engine_dead", "connection_lost", "session_unavailable"} or any(
            marker in result
            for marker in ("Mirage is dead", "Mirage not started", "Mirage stopped", "Connection lost")
        ):
            return {"abort": True, "code": str(code or "engine_unavailable"), "raw": result}
        if frame_id is not None and "no execution context for frame" in result:
            try:
                tree_res = await _mirage_engine().call("Page.getFrameTree", session_id=session_id)
                parents = _frame_parent_map(tree_res.get("frameTree") if isinstance(tree_res, dict) else None)
            except Exception:  # noqa: BLE001
                parents = {}
            if frame_id not in parents:
                return {
                    "abort": True,
                    "code": "frame_not_found",
                    "raw": _json_error(tool, f"frame {frame_id!r} not found in frame tree", "frame_not_found", frame_id=frame_id),
                }
        return {"error": "probe_failed"}
    if isinstance(result, dict):
        inner = result.get("result")
        probe_value = inner.get("value") if isinstance(inner, dict) else None
        return probe_value if isinstance(probe_value, dict) else {"error": "probe_failed"}
    return {"error": "probe_failed"}


async def _resolve_frame_point(
    local_x: float,
    local_y: float,
    frame_id: str | None,
    *,
    session_id: str | None = None,
    tool: str = "kahin_mirage_click",
) -> tuple[float, float] | str:
    """Translate frame-local (x, y) through all parent iframes via Juggler Page.adoptNode."""
    if isinstance(local_x, bool) or isinstance(local_y, bool) or not isinstance(local_x, Real) or not isinstance(local_y, Real):
        return _json_error(tool, "element returned invalid coordinates", "invalid_dom_result")
    x, y = float(local_x), float(local_y)
    if not math.isfinite(x) or not math.isfinite(y):
        return _json_error(tool, "element returned non-finite coordinates", "invalid_dom_result")
    if frame_id is None:
        return (
            _bounded_float(x, minimum=0.0, maximum=_MAX_COORDINATE, default=0.0),
            _bounded_float(y, minimum=0.0, maximum=_MAX_COORDINATE, default=0.0),
        )
    if err := _validate_frame_id(frame_id, tool):
        return err

    engine = _mirage_engine()
    sid = session_id
    if not sid:
        try:
            page = await engine.ensure_page()
            sid = page.get("sessionId") if isinstance(page, dict) else None
        except Exception as exc:  # noqa: BLE001
            return _json_error(tool, f"could not select a live page: {exc}", "session_unavailable")
    if not isinstance(sid, str) or not sid:
        return _json_error(tool, "selected page has no live session", "session_unavailable")

    try:
        tree_res = await engine.call("Page.getFrameTree", session_id=sid)
    except Exception as exc:  # noqa: BLE001
        return _json_error(tool, f"Page.getFrameTree failed: {exc}", "frame_offset_unavailable", frame_id=frame_id)
    parents = _frame_parent_map(tree_res.get("frameTree") if isinstance(tree_res, dict) else None)
    if frame_id not in parents:
        return _json_error(tool, f"frame {frame_id!r} not found in frame tree", "frame_not_found", frame_id=frame_id)
    if parents[frame_id] is None:
        return (
            _bounded_float(x, minimum=0.0, maximum=_MAX_COORDINATE, default=0.0),
            _bounded_float(y, minimum=0.0, maximum=_MAX_COORDINATE, default=0.0),
        )

    cur = frame_id
    seen: set[str] = set()
    while True:
        parent_id = parents.get(cur)
        if parent_id is None:
            break
        if cur in seen or len(seen) >= 20:
            return _json_error(tool, "frame hierarchy cycle or depth limit exceeded", "frame_offset_unavailable", frame_id=frame_id)
        seen.add(cur)
        parent_ctx = engine.resolve_context(parent_id, session_id=sid)
        if parent_ctx is None:
            return _json_error(tool, f"no execution context for parent frame {parent_id}", "frame_offset_unavailable", frame_id=frame_id)
        try:
            adopted = await engine.call("Page.adoptNode", {"frameId": cur, "executionContextId": parent_ctx}, session_id=sid)
        except Exception as exc:  # noqa: BLE001
            return _json_error(tool, f"Page.adoptNode failed: {exc}", "frame_offset_unavailable", frame_id=frame_id)
        object_id = (adopted.get("remoteObject") or {}).get("objectId") if isinstance(adopted, dict) else None
        if not isinstance(object_id, str) or not object_id:
            return _json_error(tool, f"could not adopt iframe owner for {cur}", "frame_offset_unavailable", frame_id=frame_id)
        try:
            cf = await engine.call(
                "Runtime.callFunction",
                {
                    "executionContextId": parent_ctx,
                    "functionDeclaration": _FRAME_OFFSET_JS,
                    "returnByValue": True,
                    "args": [{"objectId": object_id}, {"value": x}, {"value": y}],
                },
                session_id=sid,
            )
        except Exception as exc:  # noqa: BLE001
            return _json_error(tool, f"iframe offset evaluation failed: {exc}", "frame_offset_unavailable", frame_id=frame_id)
        finally:
            try:
                await engine.call("Runtime.disposeObject", {"executionContextId": parent_ctx, "objectId": object_id}, session_id=sid)
            except Exception:  # noqa: BLE001
                pass
        if not isinstance(cf, dict) or cf.get("exceptionDetails"):
            return _json_error(tool, "iframe offset callFunction failed", "frame_offset_unavailable", frame_id=frame_id)
        val = (cf.get("result") or {}).get("value") if isinstance(cf.get("result"), dict) else None
        if not isinstance(val, dict):
            return _json_error(tool, "iframe offset returned invalid payload", "frame_offset_unavailable", frame_id=frame_id)
        if "error" in val:
            details: dict[str, Any] = {"frame_id": frame_id}
            if val.get("reason") is not None:
                details["reason"] = val.get("reason")
            if val.get("hit") is not None:
                details["hit"] = val.get("hit")
            return _json_error(tool, str(val["error"]), str(val.get("code") or "element_not_actionable"), **details)
        try:
            x = float(val["x"])
            y = float(val["y"])
        except (KeyError, TypeError, ValueError):
            return _json_error(tool, "iframe offset returned invalid coordinates", "invalid_dom_result", frame_id=frame_id)
        if not math.isfinite(x) or not math.isfinite(y):
            return _json_error(tool, "iframe offset returned non-finite coordinates", "invalid_dom_result", frame_id=frame_id)
        cur = parent_id

    return (
        _bounded_float(x, minimum=0.0, maximum=_MAX_COORDINATE, default=0.0),
        _bounded_float(y, minimum=0.0, maximum=_MAX_COORDINATE, default=0.0),
    )


async def _element_point(
    selector: str,
    frame_id: str | None = None,
    session_id: str | None = None,
    tool: str = "kahin_mirage_click",
) -> tuple[float, float] | str:
    """Center point of the element's bounding rect in root-viewport coordinates."""
    if err := _validate_frame_id(frame_id, tool):
        return err
    expr = (
        "(() => {"
        f"  {VISIBLE_CHECK_JS}"
        f"  const el = {selector_js(selector)};"
        '  if (!el || el.nodeType !== 1 || typeof el.getBoundingClientRect !== "function") return {"error": "not found", "code": "element_not_found"};'
        '  if (!__kahinIsTrulyVisible(el)) return {"error": "element is not actionable", "code": "element_not_actionable", "reason": "not_visible"};'
        '  if (el.disabled === true || (el.matches && el.matches(":disabled")) || el.getAttribute("aria-disabled") === "true") return {"error": "element is disabled", "code": "element_not_actionable", "reason": "disabled"};'
        '  el.scrollIntoView({block: "center", inline: "center", behavior: "instant"});'
        "  const r = el.getBoundingClientRect();"
        "  const style = getComputedStyle(el);"
        '  if (r.width <= 0 || r.height <= 0 || style.pointerEvents === "none") return {"error": "element is not actionable", "code": "element_not_actionable", "reason": "not_visible"};'
        "  const localX = r.left + (r.width <= 1 ? r.width * 0.25 : r.width / 2);"
        "  const localY = r.top + (r.height <= 1 ? r.height * 0.25 : r.height / 2);"
        "  const vw = window.innerWidth || document.documentElement.clientWidth || 0;"
        "  const vh = window.innerHeight || document.documentElement.clientHeight || 0;"
        '  if (localX < 0 || localY < 0 || localX >= vw || localY >= vh || r.right <= 0 || r.bottom <= 0 || r.left >= vw || r.top >= vh) return {"error": "element is outside viewport", "code": "element_not_actionable", "reason": "not_in_viewport"};'
        "  const root = el.getRootNode ? el.getRootNode() : document;"
        '  const hit = (root && typeof root.elementFromPoint === "function" ? root.elementFromPoint(localX, localY) : null) || document.elementFromPoint(localX, localY);'
        '  if (!hit) return {"error": "element is not in viewport", "code": "element_not_actionable", "reason": "not_in_viewport"};'
        "  let cur = hit;"
        "  let contained = false;"
        "  while (cur) {"
        "    if (cur === el) { contained = true; break; }"
        "    const nextParent = cur.parentNode || cur.host || null;"
        "    if (nextParent) {"
        "      cur = nextParent;"
        "    } else {"
        "      const rn = cur.getRootNode ? cur.getRootNode() : null;"
        "      cur = (rn && rn !== cur && rn.host) ? rn.host : null;"
        "    }"
        "  }"
        '  if (!contained) return {"error": "element is obscured", "code": "element_not_actionable", "reason": "obscured", "hit": String(hit.tagName || "").toLowerCase()};'
        "  return {x: localX, y: localY};"
        "})()"
    )
    result = await _safe_mirage_eval_result(
        tool, expr, frame_id, session_id=session_id,
    )
    if isinstance(result, str):
        return result
    if result.get("exceptionDetails"):
        return _json_error(
            tool,
            "JavaScript evaluation failed",
            "javascript_error",
            exception=result["exceptionDetails"],
        )
    result_value = result.get("result") or {}
    point = result_value.get("value") if isinstance(result_value, dict) else None
    if not isinstance(point, dict):
        return _json_error(tool, "element not found", "element_not_found")
    if "error" in point:
        return _json_error(
            tool,
            str(point["error"]),
            str(point.get("code") or "element_not_actionable"),
            selector=selector,
            reason=point.get("reason"),
        )
    try:
        x = float(point["x"])
        y = float(point["y"])
    except (KeyError, TypeError, ValueError):
        return _json_error(tool, "element returned invalid coordinates", "invalid_dom_result")
    if not math.isfinite(x) or not math.isfinite(y):
        return _json_error(tool, "element returned non-finite coordinates", "invalid_dom_result")
    return await _resolve_frame_point(x, y, frame_id, session_id=session_id, tool=tool)


async def _action_ready(
    tool: str,
    selector: str,
    *,
    timeout: float,
    frame_id: str | None,
    session_id: str | None,
    state: str = "visible",
) -> tuple[float, float] | str:
    """Actionability wait before input dispatch. Returns (x, y) or error str.

    ``state="attached"`` (focus-like path) waits with a single stable
    observation; the default ``visible`` path uses the full actionability
    probe (visible/enabled/in-view/hit-test) with the standard stability
    requirement. All non-ok probe states are retried until the deadline —
    actionability can change while a page settles (e.g. a disabled button
    becomes enabled) — so the last failure is only returned on timeout.
    """
    if err := _validate_frame_id(frame_id, tool):
        return err

    async def probe(expression: str) -> dict[str, Any]:
        result = await _safe_mirage_eval_result(tool, expression, frame_id, session_id=session_id)
        return await _probe_result_or_abort(tool, result, frame_id, session_id)

    if state == "attached":
        # Focus may legitimately target a hidden element. Use a presence-only
        # probe instead of the visible/actionable geometry check.
        expression = (
            "(() => {"
            f" const el = {selector_js(selector)};"
            " return el ? {ok: true} : {code: 'element_not_found'};"
            "})()"
        )
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max(0.0, timeout)
        last: dict[str, Any] = {"code": "element_not_found"}
        while True:
            result = await _safe_mirage_eval_result(
                tool, expression, frame_id, session_id=session_id,
            )
            if isinstance(result, str):
                return result
            if not isinstance(result, dict):
                last = {"code": "invalid_dom_result"}
            else:
                value = result.get("result") or {}
                probe_value = value.get("value") if isinstance(value, dict) else None
                if isinstance(probe_value, dict):
                    last = probe_value
                    if probe_value.get("ok"):
                        return 0.0, 0.0
            if loop.time() >= deadline:
                return _json_error(
                    tool,
                    f"element did not become attached: {last.get('code')}",
                    str(last.get("code") or "timeout"),
                    selector=selector,
                    timeout=timeout,
                )
            await asyncio.sleep(0.1)

    ready = await wait_for_ready(probe, selector, timeout=timeout)
    if not ready.get("ok"):
        if ready.get("aborted") and isinstance(ready.get("raw"), str):
            return ready["raw"]
        return _json_error(
            tool,
            f"element is not actionable: {ready.get('reason') or ready.get('code')}",
            str(ready.get("code") or "timeout"),
            selector=selector,
            timeout=timeout,
        )
    point = await _element_point(selector, frame_id, session_id=session_id, tool=tool)
    if not isinstance(point, tuple):
        return point
    return point


# ============================== DOM (12) ===================================


@mcp.tool(name="kahin_mirage_query", annotations=_RO)
async def mirage_query(selector: str, frame_id: str | None = None) -> str:
    """Mirage: info about the first element matching a locator (tag, id,
    class, text, visibility, rect) via Runtime.evaluate. Locator engines:
    css=/text=/role=/xpath=, nth=, >> chaining; bare strings stay CSS.
    frame_id: target an iframe (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_query", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    if not selector_value:
        return _json_error("kahin_mirage_query", "selector must not be empty", "invalid_argument", field="selector")
    async with _healer_ref.safe("kahin_mirage_query", selector=selector_value[:80]):
        expr = (
            "(() => {"
            f"  const el = {selector_js(selector_value)};"
            "  if (!el) return null;"
            "  const r = el.getBoundingClientRect();"
            "  return {"
            "    tag: el.tagName.toLowerCase(),"
            "    id: el.id || null,"
            f"    className: (typeof el.className === 'string' ? el.className.slice(0, {_MAX_RETURNED_TEXT}) : ''),"
            "    text: (el.textContent || '').trim().slice(0, 500),"
            "    visible: r.width > 0 && r.height > 0,"
            "    rect: {x: r.x, y: r.y, width: r.width, height: r.height}"
            "  };"
            "})()"
        )
        return await _safe_mirage_evaluate("kahin_mirage_query", expr, frame_id)


@mcp.tool(name="kahin_mirage_query_all", annotations=_RO)
async def mirage_query_all(selector: str, limit: int = 100, frame_id: str | None = None) -> str:
    """Mirage: list matching elements (tag, id, text, visibility), capped.
    Locator engines: css=/text=/role=/xpath=, >> chaining (no trailing nth=).
    frame_id: target an iframe (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_query_all", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    if not selector_value:
        return _json_error("kahin_mirage_query_all", "selector must not be empty", "invalid_argument", field="selector")
    limit_value = _bounded_int(limit, minimum=0, maximum=_MAX_QUERY_LIMIT, default=100)
    async with _healer_ref.safe(
        "kahin_mirage_query_all", selector=selector_value[:80], limit=limit_value,
    ):
        expr = (
            "(() => {"
            f"  const els = [...({selector_all_js(selector_value)})].slice(0, {limit_value});"
            "  return els.map(el => {"
            "    const r = el.getBoundingClientRect();"
            "    return {"
            "      tag: el.tagName.toLowerCase(),"
            "      id: el.id || null,"
            "      text: (el.textContent || '').trim().slice(0, 200),"
            "      visible: r.width > 0 && r.height > 0"
            "    };"
            "  });"
            "})()"
        )
        return await _safe_mirage_evaluate("kahin_mirage_query_all", expr, frame_id)


@mcp.tool(name="kahin_mirage_click", annotations=_DW)
async def mirage_click(selector: str, timeout: float = 10.0, return_snapshot: bool = False, frame_id: str | None = None) -> str:
    """Mirage: click an element by locator (css=/text=/role=/xpath=, >> chain).
    Waits for actionability (visible, enabled, stable, unobscured) up to
    ``timeout`` seconds, then dispatches real mousedown+mouseup at the element
    center. ``return_snapshot`` appends a fresh ``kahin_mirage_snapshot`` to
    the result so the agent sees the post-action DOM without an extra round
    trip. frame_id: target an iframe (kahin_mirage_frame_tree); main frame
    default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_click", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    if not selector_value:
        return _json_error("kahin_mirage_click", "selector must not be empty", "invalid_argument", field="selector")
    timeout_value = _bounded_float(timeout, minimum=0.0, maximum=_MAX_WAIT_TIMEOUT, default=10.0)
    async with _healer_ref.safe(
        "kahin_mirage_click", selector=selector_value[:80], timeout=timeout_value, frame_id=frame_id,
    ):
        session_id, capture_error = await _capture_page_session("kahin_mirage_click")
        if capture_error:
            return capture_error
        assert session_id is not None
        before_net_len = current_network_index()
        before_url = _session_url(session_id)
        ready = await _prepare_click_ready(
            "kahin_mirage_click", selector_value, "click",
            timeout=timeout_value, frame_id=frame_id, session_id=session_id,
        )
        if isinstance(ready, str):
            return ready
        x, y = ready
        flow_ctx = await resolve_dynamic_flow(
            _mirage_engine(), session_id, frame_id,
            selector=selector_value, selector_expr=selector_js(selector_value),
            action_kind="click", fate=_get_fate(),
        )
        initial_ctx = _frame_context_id(frame_id, session_id)
        initial_nav = _frame_nav_seq(frame_id, session_id)
        down = await _dispatch_mouse("mousedown", x, y, button=0, buttons=1, session_id=session_id)
        if _is_error_response(down):
            return down
        if not await _frame_alive_live(frame_id, initial_ctx, session_id, initial_nav_seq=initial_nav):
            return _json_error("kahin_mirage_click", "target frame detached or navigated during click", "frame_detached", frame_id=frame_id)
        up = await _dispatch_mouse("mouseup", x, y, button=0, buttons=0, session_id=session_id)
        if _is_error_response(up):
            return up
        result: dict[str, Any] = {"clicked": selector_value, "x": x, "y": y, "waited": True}
        if not _is_empty_json_reply(down):
            result["mousedown"] = down
        if not _is_empty_json_reply(up):
            result["mouseup"] = up
        if flow_ctx.get("frameworks"):
            result["flowMode"] = flow_ctx.get("mode")
            result["frameworks"] = flow_ctx.get("frameworks")
        if return_snapshot:
            from kahin.tools.agent_mirage import _snapshot_for_session  # noqa: PLC0415
            result["snapshot"] = orjson.loads(await _snapshot_for_session(session_id, max_tokens=1500, frame_id=frame_id))
        await _attach_page_state(
            result,
            session_id=session_id,
            frame_id=frame_id,
            before_net_len=before_net_len,
            before_url=before_url,
            settle_ms=2500,
        )
        return orjson.dumps(result, option=orjson.OPT_INDENT_2).decode()


@mcp.tool(name="kahin_mirage_type", annotations=_RW)
async def mirage_type(
    selector: str,
    text: str,
    return_snapshot: bool = False,
    frame_id: str | None = None,
    clear: bool = True,
    timeout: float = 10.0,
) -> str:
    """Mirage: focus an element and type text via Page.insertText (Juggler's
    real text-insertion method). By default ``clear=True`` replaces any existing
    value; ``clear=False`` places the caret at the end and appends. Waits up
    to ``timeout`` seconds for the selector to mount.
    ``return_snapshot`` appends a fresh ``kahin_mirage_snapshot`` to the
    result. frame_id: target an iframe (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_type", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    if not selector_value:
        return _json_error("kahin_mirage_type", "selector must not be empty", "invalid_argument", field="selector")
    text_value, error = _text_arg(
        text, tool="kahin_mirage_type", field="text", maximum=_MAX_INPUT_TEXT_LENGTH,
    )
    if error:
        return error
    if not isinstance(clear, bool):
        return _json_error("kahin_mirage_type", "clear must be a boolean", "invalid_argument", field="clear")
    timeout_value = _bounded_float(timeout, minimum=0.0, maximum=_MAX_WAIT_TIMEOUT, default=10.0)
    async with _healer_ref.safe(
        "kahin_mirage_type", selector=selector_value[:80], text_length=len(text_value or ""), frame_id=frame_id, clear=clear,
    ):
        session_id, capture_error = await _capture_page_session("kahin_mirage_type")
        if capture_error:
            return capture_error
        assert session_id is not None
        before_net_len = current_network_index()
        before_url = _session_url(session_id)
        selector_value, wait_err = await _resolve_active_selector(
            "kahin_mirage_type", selector_value, "type", frame_id, session_id, timeout_value,
        )
        if wait_err:
            return wait_err
        flow_ctx = await resolve_dynamic_flow(
            _mirage_engine(), session_id, frame_id,
            selector=selector_value, selector_expr=selector_js(selector_value),
            action_kind="type", fate=_get_fate(),
        )
        flow_input_mode = (flow_ctx.get("flow") or {}).get("inputMode")
        if flow_input_mode in ("key_dispatch", "refocus_key_dispatch") and text_value:
            outcome, type_err = await _dispatch_text_keys(
                "kahin_mirage_type",
                text_value,
                clear=clear,
                selector=selector_value,
                frame_id=frame_id,
                session_id=session_id,
                cadence=None,
                timeout=timeout_value,
            )
            if type_err:
                return type_err
            assert outcome is not None
            payload = {
                "typed": len(text_value),
                "selector": selector_value,
                "cleared": outcome["cleared"],
                "changed": True,
                "value": outcome["value"],
                "valueLength": outcome["valueLength"],
                "flowMode": flow_ctx.get("mode"),
                "frameworks": flow_ctx.get("frameworks") or [],
                "result": {},
            }
            if return_snapshot:
                from kahin.tools.agent_mirage import _snapshot_for_session  # noqa: PLC0415
                payload["snapshot"] = orjson.loads(await _snapshot_for_session(session_id, max_tokens=1500, frame_id=frame_id))
            await _attach_page_state(
                payload,
                session_id=session_id,
                frame_id=frame_id,
                before_net_len=before_net_len,
                before_url=before_url,
                settle_ms=150,
            )
            return orjson.dumps(payload, option=orjson.OPT_INDENT_2).decode()
        focused, err = await _focus_element_once("kahin_mirage_type", selector_value, frame_id, session_id, clear=clear)
        if err:
            return err
        needs_clear = bool(focused.get("needsClear"))
        if text_value:
            native = await _safe_mirage_call(
                "kahin_mirage_type", "Page.insertText", {"text": text_value}, session_id=session_id,
            )
            if _is_error_response(native):
                return native
            native_value = orjson.loads(native)
        else:
            native_value = {}
        verify_expr = (
            "(() => {"
            f"  const el = {selector_js(selector_value)};"
            "  if (!el) return {error: 'not found'};"
            "  const value = el.isContentEditable ? String(el.textContent || '') : String(el.value || '');"
            f"  const beforeLength = {focused.get('beforeLength', 0)};"
            f"  const beforePrefix = {_q(str(focused.get('beforePrefix', '')))};"
            f"  const expectedText = {_q(text_value or '')};"
            "  const maxLen = typeof el.maxLength === 'number' && el.maxLength > 0 ? el.maxLength : -1;"
            "  const matchesText = value === expectedText || (maxLen > 0 && value === expectedText.slice(0, maxLen));"
            "  const isPw = String(el.tagName || '').toLowerCase() === 'input' && String(el.type || '').toLowerCase() === 'password';"
            f"  return {{afterLength: value.length, value: isPw ? '[redacted]' : value.slice(0, {_MAX_RETURNED_TEXT}), changed: value.length !== beforeLength || value.slice(0, 4096) !== beforePrefix, matchesText}};"
            "})()"
        )
        verify = await _safe_mirage_eval_result(
            "kahin_mirage_type",
            verify_expr,
            frame_id,
            session_id=session_id,
        )
        if isinstance(verify, str):
            return verify
        verified, verified_value = _evaluate_value(verify)
        if not verified_value or not isinstance(verified, dict):
            return _json_error("kahin_mirage_type", "could not verify inserted text", "invalid_dom_result")
        if text_value and (
            verified.get("afterLength", 0) == 0
            or (verified.get("changed") is not True and verified.get("matchesText") is not True)
        ):
            # Dynamic site rejected/swallowed insertText: trigger delta learn & use key dispatch.
            if flow_ctx.get("origin") and flow_ctx.get("flowKey"):
                await learn_flow_delta(
                    _mirage_engine(), session_id, frame_id,
                    origin=str(flow_ctx["origin"]), path=str(flow_ctx.get("path") or "/"),
                    flow_key=str(flow_ctx["flowKey"]), selector_expr=selector_js(selector_value),
                    probe=flow_ctx.get("probe") or {}, action_kind="key_text", fate=_get_fate(),
                )
            _, fallback_err = await _dispatch_text_keys(
                "kahin_mirage_type",
                text_value,
                clear=clear,
                selector=selector_value,
                frame_id=frame_id,
                session_id=session_id,
                cadence=None,
            )
            if fallback_err:
                return fallback_err
            verify = await _safe_mirage_eval_result(
                "kahin_mirage_type", verify_expr, frame_id, session_id=session_id,
            )
            if isinstance(verify, str):
                return verify
            verified, verified_value = _evaluate_value(verify)
            if not verified_value or not isinstance(verified, dict):
                return _json_error("kahin_mirage_type", "could not verify inserted text", "invalid_dom_result")
        if clear and not text_value and verified.get("afterLength", 0) > 0:
            return _json_error(
                "kahin_mirage_type", "browser did not clear the editable element", "input_not_changed",
                selector=selector_value,
            )
        if text_value and (
            verified.get("afterLength", 0) == 0
            or (verified.get("changed") is not True and verified.get("matchesText") is not True)
        ):
            return _json_error(
                "kahin_mirage_type", "browser did not change the editable element", "input_not_changed",
                selector=selector_value,
            )
        payload = {
            "typed": len(text_value),
            "selector": selector_value,
            "cleared": needs_clear,
            "changed": bool(verified.get("changed")),
            "value": verified.get("value"),
            "valueLength": verified.get("afterLength"),
            "flowMode": flow_ctx.get("mode"),
            "frameworks": flow_ctx.get("frameworks") or [],
            "result": native_value,
        }
        if return_snapshot:
            from kahin.tools.agent_mirage import _snapshot_for_session  # noqa: PLC0415
            payload["snapshot"] = orjson.loads(await _snapshot_for_session(session_id, max_tokens=1500, frame_id=frame_id))
        await _attach_page_state(
            payload,
            session_id=session_id,
            frame_id=frame_id,
            before_net_len=before_net_len,
            before_url=before_url,
            settle_ms=150,
        )
        return orjson.dumps(payload, option=orjson.OPT_INDENT_2).decode()


@mcp.tool(name="kahin_mirage_get_text", annotations=_RO)
async def mirage_get_text(selector: str, frame_id: str | None = None) -> str:
    """Mirage: trimmed visible text of the first matching element.
    frame_id: target an iframe (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_get_text", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    if not selector_value:
        return _json_error("kahin_mirage_get_text", "selector must not be empty", "invalid_argument", field="selector")
    async with _healer_ref.safe("kahin_mirage_get_text", selector=selector_value[:80], frame_id=frame_id):
        expr = extract_visible_text_js(selector_js(selector_value), _MAX_RETURNED_TEXT)
        return await _safe_mirage_evaluate("kahin_mirage_get_text", expr, frame_id)


@mcp.tool(name="kahin_mirage_get_attribute", annotations=_RO)
async def mirage_get_attribute(selector: str, name: str, frame_id: str | None = None) -> str:
    """Mirage: attribute value of the first matching element.
    frame_id: target an iframe (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_get_attribute", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    name_value, error = _text_arg(
        name, tool="kahin_mirage_get_attribute", field="name", maximum=_MAX_ATTRIBUTE_LENGTH,
    )
    if error:
        return error
    if not selector_value or not name_value:
        return _json_error("kahin_mirage_get_attribute", "selector and name must not be empty", "invalid_argument")
    async with _healer_ref.safe(
        "kahin_mirage_get_attribute", selector=selector_value[:80], name=name_value[:80], frame_id=frame_id,
    ):
        expr = (
            "(() => {"
            f"  const el = {selector_js(selector_value)};"
            "  if (!el) return null;"
            f"  const name = {_q(name_value)};"
            "  const type = String(el.getAttribute('type') || el.type || '').toLowerCase();"
            "  if (type === 'password' && name.toLowerCase() === 'value') return '[redacted]';"
            f"  const value = el.getAttribute(name); return value == null ? null : String(value).slice(0, {_MAX_RETURNED_TEXT});"
            "})()"
        )
        return await _safe_mirage_evaluate("kahin_mirage_get_attribute", expr, frame_id)


@mcp.tool(name="kahin_mirage_set_attribute", annotations=_RW)
async def mirage_set_attribute(selector: str, name: str, value: str, frame_id: str | None = None) -> str:
    """Mirage: set an attribute on the first matching element.
    frame_id: target an iframe (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_set_attribute", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    name_value, error = _text_arg(
        name, tool="kahin_mirage_set_attribute", field="name", maximum=_MAX_ATTRIBUTE_LENGTH,
    )
    if error:
        return error
    value_value, error = _text_arg(
        value, tool="kahin_mirage_set_attribute", field="value", maximum=_MAX_INPUT_TEXT_LENGTH,
    )
    if error:
        return error
    if not selector_value or not name_value:
        return _json_error("kahin_mirage_set_attribute", "selector and name must not be empty", "invalid_argument")
    async with _healer_ref.safe(
        "kahin_mirage_set_attribute",
        selector=selector_value[:80], name=name_value[:80], value_length=len(value_value or ""), frame_id=frame_id,
    ):
        expr = (
            "(() => {"
            f"  const el = {selector_js(selector_value)};"
            '  if (!el) return {"error": "not found"};'
            f"  el.setAttribute({_q(name_value)}, {_q(value_value or '')});"
            '  return "set";'
            "})()"
        )
        return await _safe_mirage_evaluate("kahin_mirage_set_attribute", expr, frame_id)


@mcp.tool(name="kahin_mirage_focus", annotations=_RW)
async def mirage_focus(selector: str, timeout: float = 10.0, frame_id: str | None = None) -> str:
    """Mirage: wait for the element to be present, then focus it.
    Locator engines: css=/text=/role=/xpath=, >> chain. frame_id: target an
    iframe (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_focus", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    if not selector_value:
        return _json_error("kahin_mirage_focus", "selector must not be empty", "invalid_argument", field="selector")
    timeout_value = _bounded_float(timeout, minimum=0.0, maximum=_MAX_WAIT_TIMEOUT, default=10.0)
    async with _healer_ref.safe(
        "kahin_mirage_focus", selector=selector_value[:80], timeout=timeout_value, frame_id=frame_id,
    ):
        session_id, capture_error = await _capture_page_session("kahin_mirage_focus")
        if capture_error:
            return capture_error
        assert session_id is not None
        ready = await _action_ready(
            "kahin_mirage_focus", selector_value,
            timeout=timeout_value, frame_id=frame_id, session_id=session_id, state="attached",
        )
        if isinstance(ready, str):
            return ready
        expr = (
            "(() => {"
            f"  const el = {selector_js(selector_value)};"
            '  if (!el) return {"error": "not found"};'
            "  const tag = String(el.tagName || '').toLowerCase();"
            "  const inputType = String(el.type || '').toLowerCase();"
            "  const editable = el.isContentEditable || tag === 'textarea' || (tag === 'input' && !['button','checkbox','file','hidden','image','radio','range','reset','submit'].includes(inputType));"
            "  el.focus();"
            "  let needsEndKey = false;"
            "  if (editable && !el.disabled && !el.readOnly && el.getAttribute('aria-disabled') !== 'true') {"
            "    const doc = el.ownerDocument || document;"
            "    const win = doc.defaultView || window;"
            "    const before = el.isContentEditable ? String(el.textContent || '') : String(el.value || '');"
            "    const hasContent = before.length > 0 || Boolean(!el.isContentEditable && el.validity && el.validity.badInput);"
            "    if (hasContent) {"
            "      if (el.isContentEditable) {"
            "        const r = doc.createRange();"
            "        r.selectNodeContents(el);"
            "        r.collapse(false);"
            "        const s = win.getSelection();"
            "        if (s) { s.removeAllRanges(); s.addRange(r); }"
            "      } else if (typeof el.setSelectionRange === 'function') {"
            "        try { el.setSelectionRange(before.length, before.length); } catch (_) { needsEndKey = true; }"
            "      } else {"
            "        needsEndKey = true;"
            "      }"
            "    }"
            "  }"
            "  return {focused: true, needsEndKey};"
            "})()"
        )
        result = await _safe_mirage_eval_result("kahin_mirage_focus", expr, frame_id, session_id=session_id)
        if isinstance(result, str):
            return result
        if result.get("exceptionDetails"):
            return _json_error(
                "kahin_mirage_focus",
                "JavaScript evaluation failed",
                "javascript_error",
                exception=result["exceptionDetails"],
            )
        focused, has_value = _evaluate_value(result)
        if not has_value or not isinstance(focused, dict):
            return _json_error("kahin_mirage_focus", "Browser returned an invalid focus result", "invalid_dom_result")
        if focused.get("error"):
            return _json_error("kahin_mirage_focus", str(focused["error"]), "element_not_found", selector=selector_value)
        if focused.get("needsEndKey"):
            end_err = await _dispatch_named_key("kahin_mirage_focus", "End", session_id)
            if end_err:
                return end_err
        return orjson.dumps("focused").decode()


@mcp.tool(name="kahin_mirage_hover", annotations=_RW)
async def mirage_hover(selector: str, timeout: float = 10.0, frame_id: str | None = None) -> str:
    """Mirage: wait for actionability, then move the mouse over the element
    center (dispatchMouseEvent mousemove). Locator engines:
    css=/text=/role=/xpath=, >> chain. frame_id: target an iframe
    (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_hover", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    if not selector_value:
        return _json_error("kahin_mirage_hover", "selector must not be empty", "invalid_argument", field="selector")
    timeout_value = _bounded_float(timeout, minimum=0.0, maximum=_MAX_WAIT_TIMEOUT, default=10.0)
    async with _healer_ref.safe(
        "kahin_mirage_hover", selector=selector_value[:80], timeout=timeout_value, frame_id=frame_id,
    ):
        session_id, capture_error = await _capture_page_session("kahin_mirage_hover")
        if capture_error:
            return capture_error
        assert session_id is not None
        ready = await _action_ready(
            "kahin_mirage_hover", selector_value,
            timeout=timeout_value, frame_id=frame_id, session_id=session_id,
        )
        if isinstance(ready, str):
            return ready
        x, y = ready
        move = await _dispatch_mouse("mousemove", x, y, button=0, buttons=0, session_id=session_id)
        if _is_error_response(move):
            return move
        result = {"hovered": selector_value, "x": x, "y": y, "waited": True, "mousemove": move}
        return orjson.dumps(result, option=orjson.OPT_INDENT_2).decode()


@mcp.tool(name="kahin_mirage_get_html", annotations=_RO)
async def mirage_get_html(selector: str | None = None, frame_id: str | None = None) -> str:
    """Mirage: outerHTML of the first matching element, or the whole document.
    frame_id: target an iframe (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector,
        tool="kahin_mirage_get_html",
        field="selector",
        maximum=_MAX_SELECTOR_LENGTH,
        allow_none=True,
    )
    if error:
        return error
    async with _healer_ref.safe(
        "kahin_mirage_get_html", selector=selector_value or "", frame_id=frame_id,
    ):
        if selector_value:
            expr = (
                "(() => {"
                f"  const el = {selector_js(selector_value)};"
                "  if (!el) return null;"
                "  const copy = el.cloneNode(true);"
                "  if (String(copy.getAttribute('type') || '').toLowerCase() === 'password') copy.removeAttribute('value');"
                "  copy.querySelectorAll('input').forEach(input => {"
                "    if (String(input.getAttribute('type') || '').toLowerCase() === 'password') input.removeAttribute('value');"
                "  });"
                f"  return copy.outerHTML.slice(0, {_MAX_RETURNED_TEXT});"
                "})()"
            )
        else:
            expr = (
                "(() => {"
                "  const copy = document.documentElement.cloneNode(true);"
                "  copy.querySelectorAll('input').forEach(input => {"
                "    if (String(input.getAttribute('type') || '').toLowerCase() === 'password') input.removeAttribute('value');"
                "  });"
                f"  return copy.outerHTML.slice(0, {_MAX_RETURNED_TEXT});"
                "})()"
            )
        return await _safe_mirage_evaluate("kahin_mirage_get_html", expr, frame_id)


_WAIT_STATES = ("attached", "visible", "enabled")
_WAIT_STATE_JS: dict[str, str] = {
    # Each template returns {ok:true} or {code, reason?}. ${ELEMENT_JS} is
    # replaced with the locator-derived expression.
    "attached": (
        "(() => { const el = ${ELEMENT_JS};"
        " return el ? {ok: true} : {code: 'element_not_found'}; })()"
    ),
    "visible": """(() => {
        const el = ${ELEMENT_JS};
        if (!el) return {code: "element_not_found"};
        const r = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        if (r.width <= 0 || r.height <= 0 || style.display === "none" || style.visibility === "hidden")
            return {code: "element_not_actionable", reason: "not_visible"};
        return {ok: true};
    })()""",
    "enabled": """(() => {
        const el = ${ELEMENT_JS};
        if (!el) return {code: "element_not_found"};
        if (el.disabled === true || (el.matches && el.matches(":disabled")) || el.getAttribute("aria-disabled") === "true")
            return {code: "element_not_actionable", reason: "disabled"};
        return {ok: true};
    })()""",
}


async def _poll_state(
    tool: str,
    selector: str,
    *,
    timeout: float,
    state_name: str,
    frame_id: str | None,
    session_id: str | None,
    interval: float = 0.1,
) -> dict[str, Any] | str:
    """Poll the chosen state check until ok or deadline (never raises)."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max(0.0, timeout)
    template = _WAIT_STATE_JS[state_name]
    expression = template.replace("${ELEMENT_JS}", selector_js(selector))
    last: dict[str, Any] = {"code": "element_not_found"}
    while True:
        result = await _safe_mirage_eval_result(tool, expression, frame_id, session_id=session_id)
        if isinstance(result, str):
            return result
        if result.get("exceptionDetails"):
            return _json_error(
                tool, "JavaScript evaluation failed", "javascript_error",
                exception=result["exceptionDetails"],
            )
        value = result.get("result") or {}
        probe = value.get("value") if isinstance(value, dict) else None
        if isinstance(probe, dict):
            last = probe
            if probe.get("ok"):
                return {"found": True, "state": state_name, "selector": selector, "frame_id": frame_id}
        if loop.time() > deadline:
            break
        await asyncio.sleep(max(0.0, interval))
    return {
        "found": False,
        "timeout": timeout,
        "state": state_name,
        "selector": selector,
        "frame_id": frame_id,
        "code": "timeout",
        "reason": last.get("reason"),
    }


@mcp.tool(name="kahin_mirage_wait_selector", annotations=_RO)
async def mirage_wait_selector(
    selector: str, timeout: float = 10.0, state: str = "visible", frame_id: str | None = None,
) -> str:
    """Mirage: wait until the selector matches a state (locator engines:
    css=, text=, role=, xpath=, nth=, >> chaining). state:
    attached|visible|enabled. Returns {found:true} or
    {found:false, code:"timeout", reason}. frame_id: target an iframe
    (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_wait_selector", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    if not selector_value:
        return _json_error("kahin_mirage_wait_selector", "selector must not be empty", "invalid_argument", field="selector")
    timeout_value = _bounded_float(timeout, minimum=0.0, maximum=_MAX_WAIT_TIMEOUT, default=10.0)
    state_aliases = {
        "present": "attached",
        "exists": "attached",
        "dom": "attached",
        "shown": "visible",
        "displayed": "visible",
        "clickable": "enabled",
        "interactive": "enabled",
    }
    norm_state = state_aliases.get(str(state).strip().lower(), str(state).strip().lower())
    if norm_state not in _WAIT_STATES:
        return _json_error(
            "kahin_mirage_wait_selector",
            f"state must be one of {_WAIT_STATES}",
            "invalid_argument",
            field="state",
            received=state,
        )
    state = norm_state
    async with _healer_ref.safe(
        "kahin_mirage_wait_selector",
        selector=selector_value[:80], timeout=timeout_value, state=state, frame_id=frame_id,
    ):
        session_id, capture_error = await _capture_page_session("kahin_mirage_wait_selector")
        if capture_error:
            return capture_error
        assert session_id is not None
        result = await _poll_state(
            "kahin_mirage_wait_selector", selector_value,
            timeout=timeout_value, state_name=state, frame_id=frame_id, session_id=session_id,
        )
        if isinstance(result, str):
            return result
        return orjson.dumps(result, option=orjson.OPT_INDENT_2).decode()


@mcp.tool(name="kahin_mirage_get_value", annotations=_RO)
async def mirage_get_value(selector: str, frame_id: str | None = None) -> str:
    """Mirage: value of an input/select/textarea/contenteditable (or null when missing).
    Supports all locator engines (css=/text=/role=/xpath=/nth=/>>), shadow DOM
    (open & closed), React/Clerk Xray value getters, and multi-match visible/focused
    preference. frame_id: target an iframe (kahin_mirage_frame_tree); main frame default."""
    selector_value, error = _text_arg(
        selector, tool="kahin_mirage_get_value", field="selector", maximum=_MAX_SELECTOR_LENGTH,
    )
    if error:
        return error
    if not selector_value:
        return _json_error("kahin_mirage_get_value", "selector must not be empty", "invalid_argument", field="selector")
    async with _healer_ref.safe("kahin_mirage_get_value", selector=selector_value[:80], frame_id=frame_id):
        try:
            locs = parse_locator(selector_value)
        except ValueError as exc:
            return _json_error("kahin_mirage_get_value", str(exc), "invalid_argument", field="selector")
        fate = _get_fate()
        session_id, capture_error = await _capture_page_session("kahin_mirage_get_value")
        if capture_error:
            return capture_error
        assert session_id is not None
        origin_hint, path_hint, stored_flow = lookup_stored_flow(_mirage_engine(), fate, "get_value", selector_value)
        preferred_mode = str((stored_flow or {}).get("valueReadMode") or "dom_value")
        if locs[-1].engine == "index":
            candidates_js = f"(() => {{ const el = {selector_js(selector_value)}; return el ? [el] : []; }})()"
        else:
            candidates_js = selector_all_js(selector_value)
        expr = (
            "(() => {"
            f"  {_DEEP_ACTIVE_ELEMENT_JS}"
            f"  const preferredMode = {_q(preferred_mode)};"
            "  const active = deepActive();"
            f"  const candidates = {candidates_js};"
            "  if (!candidates || !candidates.length) return null;"
            "  const readByMode = (node, mode) => {"
            "    if (mode === 'dom_value') return node.value;"
            "    if (!node.wrappedJSObject) return null;"
            "    try {"
            "      const w = node.wrappedJSObject;"
            "      if (mode === 'xray_value') return w.value;"
            "      if (mode === 'react_props') {"
            "        const pk = Object.keys(w).find(k => k.startsWith('__reactProps'));"
            "        return (pk && w[pk]) ? w[pk].value : null;"
            "      }"
            "    } catch (_) {}"
            "    return null;"
            "  };"
            "  const readControl = (node) => {"
            "    if (!node) return {has: false, val: null, mode: 'dom_value'};"
            "    const tag = String(node.tagName || '').toLowerCase();"
            "    const type = String((node.getAttribute && node.getAttribute('type')) || node.type || '').toLowerCase();"
            "    if (type === 'password') return {has: true, val: '[redacted]', mode: 'dom_value'};"
            "    if (node.isContentEditable) return {has: true, val: String(node.textContent ?? ''), mode: 'dom_value'};"
            "    const modes = [preferredMode, 'dom_value', 'xray_value', 'react_props'].filter((m, i, a) => a.indexOf(m) === i);"
            "    for (const m of modes) {"
            "      const v = readByMode(node, m);"
            "      if (v !== undefined && v !== null && v !== '') return {has: true, val: String(v), mode: m};"
            "    }"
            "    if (tag === 'input' || tag === 'textarea' || tag === 'select') return {has: true, val: '', mode: preferredMode};"
            "    return {has: false, val: null, mode: preferredMode};"
            "  };"
            "  const findInnerControl = (node) => {"
            "    const q = (root) => root && root.querySelectorAll ? Array.from(root.querySelectorAll('input,textarea,select,[contenteditable]')) : [];"
            "    let inner = q(node);"
            "    if (!inner.length) { const sr = node.shadowRootUnl || node.shadowRoot; if (sr) inner = q(sr); }"
            "    return inner.length === 1 ? inner[0] : null;"
            "  };"
            "  const readNode = (node) => {"
            "    const direct = readControl(node);"
            "    if (direct.has) return direct;"
            "    const inner = findInnerControl(node);"
            "    if (inner) return readControl(inner);"
            "    return {has: false, val: null, mode: preferredMode};"
            "  };"
            "  const isVisible = (node) => {"
            "    if (!node || !node.getBoundingClientRect) return false;"
            "    const r = node.getBoundingClientRect();"
            "    const cs = getComputedStyle(node);"
            "    return r.width > 0 && r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden';"
            "  };"
            "  let chosen = candidates[0];"
            "  if (candidates.length > 1) {"
            "    const activeMatch = candidates.find(c => c === active || (c.contains && c.contains(active)));"
            "    if (activeMatch) {"
            "      chosen = activeMatch;"
            "    } else {"
            "      const firstInfo = readNode(chosen);"
            "      if (!isVisible(chosen) || firstInfo.val === '' || firstInfo.val === null) {"
            "        const better = candidates.find(c => isVisible(c) && readNode(c).val);"
            "        if (better) chosen = better;"
            "        else { const vis = candidates.find(isVisible); if (vis) chosen = vis; }"
            "      }"
            "    }"
            "  }"
            "  const info = readNode(chosen);"
            "  if (info.val == null) return null;"
            f"  return {{val: String(info.val).slice(0, {_MAX_RETURNED_TEXT}), readMode: info.mode, origin: location.origin, path: location.pathname}};"
            "})()"
        )
        res = await _safe_mirage_eval_result("kahin_mirage_get_value", expr, frame_id, session_id=session_id)
        if isinstance(res, str):
            return res
        if res.get("exceptionDetails"):
            return _json_error("kahin_mirage_get_value", "JavaScript evaluation failed", "javascript_error", exception=res["exceptionDetails"])
        parsed, has_val = _evaluate_value(res)
        if not has_val or parsed is None:
            return "null"
        if isinstance(parsed, dict) and "val" in parsed:
            val_out = parsed["val"]
            used_mode = str(parsed.get("readMode") or preferred_mode)
            if val_out not in (None, "") and used_mode != preferred_mode:
                eff_origin = str(parsed.get("origin") or origin_hint)
                eff_path = str(parsed.get("path") or path_hint)
                if eff_origin:
                    fate.update_flow(eff_origin, eff_path, f"get_value:{selector_value}", {"valueReadMode": used_mode, "flowSig": selector_value})
            return orjson.dumps(val_out).decode()
        return orjson.dumps(parsed).decode()


_MAX_EVAL_EXPRESSION_LENGTH = 100_000


@mcp.tool(name="kahin_mirage_eval", annotations=_RW)
async def mirage_eval(expression: str, frame_id: str | None = None) -> str:
    """Mirage: evaluate a JavaScript expression; result.value as JSON.
    frame_id: target an iframe (kahin_mirage_frame_tree); main frame default.
    Main-frame expressions run in the isolated master world (forceScopeAccess):
    Element.shadowRootUnl and cross-origin iframe contentDocument are readable
    there; page-world JS globals are not."""
    expression_value, error = _text_arg(
        expression, tool="kahin_mirage_eval", field="expression",
        maximum=_MAX_EVAL_EXPRESSION_LENGTH,
    )
    if error:
        return error
    if not expression_value or not expression_value.strip():
        return _json_error("kahin_mirage_eval", "expression must not be empty", "invalid_argument", field="expression")
    async with _healer_ref.safe("kahin_mirage_eval", frame_id=frame_id):
        return await _safe_mirage_evaluate("kahin_mirage_eval", expression_value, frame_id)


# ============================= Input (7) ===================================


@mcp.tool(name="kahin_mirage_mouse_click", annotations=_DW)
async def mirage_mouse_click(x: float, y: float, button: int = 0) -> str:
    """Mirage: raw click at viewport coordinates (mousedown+mouseup)."""
    tool = "kahin_mirage_mouse_click"
    x_value, error = _strict_float(x, tool=tool, field="x", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    y_value, error = _strict_float(y, tool=tool, field="y", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    button_value, error = _parse_mouse_button(button, tool=tool, field="button")
    if error:
        return error
    session_id, capture_error = await _capture_page_session(tool)
    if capture_error:
        return capture_error
    assert session_id is not None
    async with _healer_ref.safe(
        tool, x=x_value, y=y_value, button=button_value,
    ):
        before_net_len = current_network_index()
        before_url = _session_url(session_id)
        down = await _dispatch_mouse("mousedown", x_value, y_value, button=button_value, buttons=1, session_id=session_id)
        if _is_error_response(down):
            return down
        up = await _dispatch_mouse("mouseup", x_value, y_value, button=button_value, buttons=0, session_id=session_id)
        if _is_error_response(up):
            return up
        payload: dict[str, Any] = {"x": x_value, "y": y_value, "button": button_value}
        if not _is_empty_json_reply(down):
            payload["mousedown"] = down
        if not _is_empty_json_reply(up):
            payload["mouseup"] = up
        await _attach_page_state(
            payload,
            session_id=session_id,
            before_net_len=before_net_len,
            before_url=before_url,
            settle_ms=2500,
        )
        return orjson.dumps(payload, option=orjson.OPT_INDENT_2).decode()


@mcp.tool(name="kahin_mirage_mouse_move", annotations=_RW)
async def mirage_mouse_move(x: float, y: float) -> str:
    """Mirage: move the mouse to viewport coordinates (mousemove)."""
    tool = "kahin_mirage_mouse_move"
    x_value, error = _strict_float(x, tool=tool, field="x", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    y_value, error = _strict_float(y, tool=tool, field="y", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    session_id, capture_error = await _capture_page_session(tool)
    if capture_error:
        return capture_error
    assert session_id is not None
    async with _healer_ref.safe(tool, x=x_value, y=y_value):
        return await _dispatch_mouse("mousemove", x_value, y_value, buttons=0, session_id=session_id)


@mcp.tool(name="kahin_mirage_mouse_down", annotations=_RW)
async def mirage_mouse_down(x: float, y: float, button: int = 0) -> str:
    """Mirage: press a mouse button (mousedown)."""
    tool = "kahin_mirage_mouse_down"
    x_value, error = _strict_float(x, tool=tool, field="x", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    y_value, error = _strict_float(y, tool=tool, field="y", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    button_value, error = _parse_mouse_button(button, tool=tool, field="button")
    if error:
        return error
    session_id, capture_error = await _capture_page_session(tool)
    if capture_error:
        return capture_error
    assert session_id is not None
    async with _healer_ref.safe(tool, x=x_value, y=y_value, button=button_value):
        return await _dispatch_mouse("mousedown", x_value, y_value, button=button_value, buttons=1, session_id=session_id)


@mcp.tool(name="kahin_mirage_mouse_up", annotations=_RW)
async def mirage_mouse_up(x: float, y: float, button: int = 0) -> str:
    """Mirage: release a mouse button (mouseup)."""
    tool = "kahin_mirage_mouse_up"
    x_value, error = _strict_float(x, tool=tool, field="x", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    y_value, error = _strict_float(y, tool=tool, field="y", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    button_value, error = _parse_mouse_button(button, tool=tool, field="button")
    if error:
        return error
    session_id, capture_error = await _capture_page_session(tool)
    if capture_error:
        return capture_error
    assert session_id is not None
    async with _healer_ref.safe(tool, x=x_value, y=y_value, button=button_value):
        return await _dispatch_mouse("mouseup", x_value, y_value, button=button_value, buttons=0, session_id=session_id)


@mcp.tool(name="kahin_mirage_key_press", annotations=_RW)
async def mirage_key_press(
    key: str,
    code: str | None = None,
    key_code: int | None = None,
    text: str | None = None,
    selector: str | None = None,
    frame_id: str | None = None,
    timeout: float = 10.0,
) -> str:
    """Mirage: press one key or modifier chord (e.g. ``Enter``, ``-``, ``@``,
    ``Control+a``, ``Shift+Tab``) via Juggler ``Page.dispatchKeyEvent``.
    Missing, ``Unidentified``, or invalid ``code``/``key_code`` are resolved
    automatically. Optional ``selector`` waits up to ``timeout`` seconds and
    focuses the target element first."""
    tool = "kahin_mirage_key_press"
    key_value, error = _text_arg(key, tool=tool, field="key", maximum=128)
    if error:
        return error
    assert key_value is not None
    code_value, error = _text_arg(code, tool=tool, field="code", maximum=128, allow_none=True)
    if error:
        return error
    text_value, error = _text_arg(
        text, tool=tool, field="text", maximum=_MAX_INPUT_TEXT_LENGTH, allow_none=True,
    )
    if error:
        return error
    selector_value, error = _text_arg(
        selector, tool=tool, field="selector", maximum=_MAX_SELECTOR_LENGTH, allow_none=True,
    )
    if error:
        return error
    if selector_value is not None and not selector_value:
        return _json_error(tool, "selector must not be empty when provided", "invalid_argument", field="selector")
    if frame_err := _validate_frame_id(frame_id, tool):
        return frame_err
    timeout_value = _bounded_float(timeout, minimum=0.0, maximum=_MAX_WAIT_TIMEOUT, default=10.0)
    if key_code is None:
        key_code_arg: int | None = None
    else:
        key_code_arg, error = _strict_int(key_code, tool=tool, field="key_code", minimum=0, maximum=65_535)
        if error:
            return error

    spec = resolve_key(
        key_value,
        code=code_value,
        key_code=key_code_arg,
        text=text_value,
    )
    async with _healer_ref.safe(
        tool,
        key=spec.key[:40],
        code=spec.code[:40],
        key_code=spec.key_code,
        text_length=len(spec.text or ""),
        selector=selector_value[:80] if selector_value else None,
        frame_id=frame_id,
    ):
        session_id, capture_error = await _capture_page_session(tool)
        if capture_error:
            return capture_error
        assert session_id is not None
        before_net_len = current_network_index()
        before_url = _session_url(session_id)
        if selector_value:
            wait_err = await _wait_selector_mounted(tool, selector_value, frame_id, session_id, timeout_value)
            if wait_err:
                return wait_err
            flow_ctx = await resolve_dynamic_flow(
                _mirage_engine(), session_id, frame_id,
                selector=selector_value, selector_expr=selector_js(selector_value),
                action_kind="key_press", fate=_get_fate(),
            )
            _, focus_err = await _focus_element_once(tool, selector_value, frame_id, session_id, clear=False)
            if focus_err:
                return focus_err
        else:
            flow_ctx = await resolve_dynamic_flow(
                _mirage_engine(), session_id, frame_id,
                selector=None, selector_expr=None,
                action_kind="key_press", fate=_get_fate(),
            )
        down, up, key_err = await _dispatch_key_spec(tool, spec, session_id)
        if key_err:
            return key_err
        payload: dict[str, Any] = {
            "key": spec.key,
            "code": spec.code,
            "keyCode": spec.key_code,
        }
        if not _is_empty_json_reply(down):
            payload["keyDown"] = down
        if not _is_empty_json_reply(up):
            payload["keyUp"] = up
        if spec.modifiers:
            payload["modifiers"] = list(spec.modifiers)
        if selector_value:
            payload["selector"] = selector_value
        if flow_ctx.get("frameworks"):
            payload["flowMode"] = flow_ctx.get("mode")
        settle_ms = 2500 if spec.key in ("Enter", "Space", " ") else 150
        await _attach_page_state(
            payload,
            session_id=session_id,
            frame_id=frame_id,
            before_net_len=before_net_len,
            before_url=before_url,
            settle_ms=settle_ms,
        )
        return orjson.dumps(payload, option=orjson.OPT_INDENT_2).decode()


async def mirage_key_text_fast(
    text: str,
    *,
    clear: bool = False,
    selector: str | None = None,
    frame_id: str | None = None,
    timeout: float = 10.0,
) -> str:
    """Internal fast path for ``kahin_mirage_key_text`` (``delay_ms=0``): type
    text one character at a time with full punctuation/Unicode resolution,
    focus/caret recovery, and verified return state."""
    tool = "kahin_mirage_key_text"
    text_value, error = _text_arg(
        text, tool=tool, field="text", maximum=_MAX_KEY_TEXT_LENGTH,
    )
    if error:
        return error
    assert text_value is not None
    selector_value, error = _text_arg(
        selector, tool=tool, field="selector", maximum=_MAX_SELECTOR_LENGTH, allow_none=True,
    )
    if error:
        return error
    if selector_value is not None and not selector_value:
        return _json_error(tool, "selector must not be empty when provided", "invalid_argument", field="selector")
    if not isinstance(clear, bool):
        return _json_error(tool, "clear must be a boolean", "invalid_argument", field="clear")
    if frame_err := _validate_frame_id(frame_id, tool):
        return frame_err
    timeout_value = _bounded_float(timeout, minimum=0.0, maximum=_MAX_WAIT_TIMEOUT, default=10.0)
    async with _healer_ref.safe(
        tool, text_length=len(text_value or ""), clear=clear,
        selector=selector_value[:80] if selector_value else None, frame_id=frame_id,
    ):
        session_id, capture_error = await _capture_page_session(tool)
        if capture_error:
            return capture_error
        assert session_id is not None
        before_net_len = current_network_index()
        before_url = _session_url(session_id)
        outcome, type_err = await _dispatch_text_keys(
            tool,
            text_value,
            clear=clear,
            selector=selector_value,
            frame_id=frame_id,
            session_id=session_id,
            cadence=None,
            timeout=timeout_value,
        )
        if type_err:
            return type_err
        assert outcome is not None
        payload: dict[str, Any] = {
            "typed": outcome["typed_length"],
            "cleared": outcome["cleared"],
            "value": outcome["value"],
            "valueLength": outcome["valueLength"],
            "flowMode": outcome["flowMode"],
            "frameworks": outcome["frameworks"],
        }
        await _attach_page_state(
            payload,
            session_id=session_id,
            frame_id=frame_id,
            before_net_len=before_net_len,
            before_url=before_url,
            settle_ms=150,
        )
        return orjson.dumps(payload, option=orjson.OPT_INDENT_2).decode()


@mcp.tool(name="kahin_mirage_scroll", annotations=_RW)
async def mirage_scroll(delta_x: float = 0.0, delta_y: float = 100.0, x: float = 0.0, y: float = 0.0) -> str:
    """Mirage: scroll with a wheel event (Page.dispatchWheelEvent)."""
    tool = "kahin_mirage_scroll"
    x_value, error = _strict_float(x, tool=tool, field="x", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    y_value, error = _strict_float(y, tool=tool, field="y", minimum=0.0, maximum=_MAX_COORDINATE)
    if error:
        return error
    delta_x_value, error = _strict_float(
        delta_x, tool=tool, field="delta_x", minimum=-_MAX_WHEEL_DELTA, maximum=_MAX_WHEEL_DELTA,
    )
    if error:
        return error
    delta_y_value, error = _strict_float(
        delta_y, tool=tool, field="delta_y", minimum=-_MAX_WHEEL_DELTA, maximum=_MAX_WHEEL_DELTA,
    )
    if error:
        return error
    session_id, capture_error = await _capture_page_session(tool)
    if capture_error:
        return capture_error
    assert session_id is not None
    async with _healer_ref.safe(
        tool, delta_x=delta_x_value, delta_y=delta_y_value,
    ):
        return await _safe_mirage_call(tool, "Page.dispatchWheelEvent", {
            "x": x_value, "y": y_value, "deltaX": delta_x_value,
            "deltaY": delta_y_value, "deltaZ": 0.0, "modifiers": 0,
        }, session_id=session_id)


# ============================= PageEx (6) ==================================


async def _main_frame_id() -> tuple[str | None, str | None, str | None]:
    """Main frame id via Page.getFrameTree (driver-derived, real data)."""
    try:
        err = await _require_mirage()
        if err:
            return None, None, err
        engine = _mirage_engine()
        page = await engine.ensure_page()
        session_id = page.get("sessionId")
        result = await engine.call("Page.getFrameTree", session_id=session_id)
    except Exception as e:  # noqa: BLE001 - PageEx tools must return JSON errors
        return None, None, _json_error("kahin_mirage_frame_tree", f"Page.getFrameTree failed: {e}", "tool_failed")
    if not isinstance(result, dict):
        return None, None, _json_error(
            "kahin_mirage_frame_tree", "Browser returned an invalid frame tree", "invalid_engine_response",
        )
    frame_tree = result.get("frameTree")
    frame = (frame_tree.get("frame") if isinstance(frame_tree, dict) else None) or {}
    frame_id = frame.get("id") if isinstance(frame, dict) else None
    if not isinstance(session_id, str) or not session_id:
        return None, None, _json_error(
            "kahin_mirage_frame_tree", "Browser returned no live page session", "session_unavailable",
        )
    return (frame_id or None), session_id, None


@mcp.tool(name="kahin_mirage_reload", annotations=_RW)
async def mirage_reload() -> str:
    """Mirage: reload the current page through Juggler's no-argument method."""
    async with _healer_ref.safe("kahin_mirage_reload"):
        return await _safe_mirage_call("kahin_mirage_reload", "Page.reload")


@mcp.tool(name="kahin_mirage_go_back", annotations=_RW)
async def mirage_go_back() -> str:
    """Mirage: navigate back in history (Page.goBack with the main frameId)."""
    async with _healer_ref.safe("kahin_mirage_go_back"):
        frame_id, session_id, err = await _main_frame_id()
        if err:
            return err
        if not frame_id:
            return _json_error("kahin_mirage_go_back", "no main frame available", "frame_unavailable")
        return await _safe_mirage_call(
            "kahin_mirage_go_back", "Page.goBack", {"frameId": frame_id}, session_id=session_id,
        )


@mcp.tool(name="kahin_mirage_go_forward", annotations=_RW)
async def mirage_go_forward() -> str:
    """Mirage: navigate forward in history (Page.goForward)."""
    async with _healer_ref.safe("kahin_mirage_go_forward"):
        frame_id, session_id, err = await _main_frame_id()
        if err:
            return err
        if not frame_id:
            return _json_error("kahin_mirage_go_forward", "no main frame available", "frame_unavailable")
        return await _safe_mirage_call(
            "kahin_mirage_go_forward", "Page.goForward", {"frameId": frame_id}, session_id=session_id,
        )


@mcp.tool(name="kahin_mirage_stop", annotations=_RW)
async def mirage_stop() -> str:
    """Mirage: stop page loading (Runtime.evaluate window.stop())."""
    async with _healer_ref.safe("kahin_mirage_stop"):
        result = await _safe_mirage_evaluate("kahin_mirage_stop", "window.stop(); true")
        try:
            parsed = orjson.loads(result)
        except orjson.JSONDecodeError:
            return _json_error("kahin_mirage_stop", "Browser returned an invalid stop response", "invalid_engine_response")
        if isinstance(parsed, dict) and "error" in parsed:
            return result
        if parsed is not True:
            return _json_error("kahin_mirage_stop", "window.stop() did not complete", "invalid_engine_response")
        return '{"stopped": true}'


@mcp.tool(name="kahin_mirage_frame_tree", annotations=_RO)
async def mirage_frame_tree() -> str:
    """Mirage: frame tree of the current page (Page.getFrameTree)."""
    async with _healer_ref.safe("kahin_mirage_frame_tree"):
        return await _safe_mirage_call("kahin_mirage_frame_tree", "Page.getFrameTree")


@mcp.tool(name="kahin_mirage_page_content", annotations=_RO)
async def mirage_page_content() -> str:
    """Mirage: page HTML content + viewport/document sizes in one evaluate."""
    async with _healer_ref.safe("kahin_mirage_page_content"):
        expr = (
            "(() => ({"
            "  ...(() => {"
            "    const copy = document.documentElement.cloneNode(true);"
            "    copy.querySelectorAll('input').forEach(input => {"
            "      if (String(input.getAttribute('type') || '').toLowerCase() === 'password') input.removeAttribute('value');"
            "    });"
            f"    const html = copy.outerHTML; return {{html: html.slice(0, {_MAX_RETURNED_TEXT}), htmlLength: html.length, truncated: html.length > {_MAX_RETURNED_TEXT}}};"
            "  })(),"
            "  innerWidth: window.innerWidth,"
            "  innerHeight: window.innerHeight,"
            "  scrollWidth: document.documentElement.scrollWidth,"
            "  scrollHeight: document.documentElement.scrollHeight,"
            "  devicePixelRatio: window.devicePixelRatio"
            "}))()"
        )
        return await _safe_mirage_evaluate("kahin_mirage_page_content", expr)
