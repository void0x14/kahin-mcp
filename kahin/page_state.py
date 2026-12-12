"""page_state.py — Autonomous post-action live page-state collector.

Provides an ultra-fast (<30ms Runtime.evaluate) summary of what is actually
visible on screen after any browser action (navigate, click, type, key_press,
fill_form, dom_action), plus recent network HTTP >= 400 / failed-request
diagnostics from ``state._network_requests``.
"""

from __future__ import annotations

import asyncio
import base64
import time
from typing import Any

import orjson

from kahin import _state as state
from kahin.locators import VISIBLE_CHECK_JS

_ACTIVE_CAUSES = frozenset({
    "TYPE_FETCH",
    "TYPE_XHR",
    "TYPE_DOCUMENT",
    "FETCH",
    "XHR",
    "DOCUMENT",
})

_VISIBLE_TEXT_FN_JS = r"""
function __kahinExtractVisibleText(root, maxChars) {
  if (!root || root.nodeType !== 1) return "";
  const doc = root.ownerDocument || document;
  const skipTags = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE"]);
  const visCache = new WeakMap();
  const isVis = (el) => {
    if (!el || el.nodeType !== 1) return false;
    if (visCache.has(el)) return visCache.get(el);
    const v = __kahinIsTrulyVisible(el);
    visCache.set(el, v);
    return v;
  };
  if (!isVis(root)) return "";
  const limit = typeof maxChars === "number" && maxChars > 0 ? maxChars : 100000;
  const chunks = [];
  let total = 0;
  const walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
  let node;
  while ((node = walker.nextNode())) {
    const raw = node.nodeValue;
    if (!raw || !raw.trim()) continue;
    const pe = node.parentElement;
    if (!pe || skipTags.has(pe.tagName)) continue;
    if (!isVis(pe)) continue;
    const cleaned = raw.replace(/\s+/g, " ").trim();
    if (!cleaned) continue;
    chunks.push(cleaned);
    total += cleaned.length + 1;
    if (total >= limit + 64) break;
  }
  return chunks.join(" ").replace(/\s+/g, " ").trim().slice(0, limit);
}
""".strip()


def extract_visible_text_js(selector_expr: str = "document.body", max_chars: int = 100_000) -> str:
    """Return JS evaluating to truly visible, unclipped text of ``selector_expr`` (or null)."""
    limit = max(1, int(max_chars))
    return (
        "(() => {\n"
        f"{VISIBLE_CHECK_JS}\n"
        f"{_VISIBLE_TEXT_FN_JS}\n"
        f"  const el = {selector_expr};\n"
        "  if (!el) return null;\n"
        f"  return __kahinExtractVisibleText(el, {limit});\n"
        "})()"
    )


def current_network_index() -> int:
    """Return the current cursor into ``state._network_requests``."""
    return len(state._network_requests)


_IS_LOADING_FN_JS = r"""
function __kahinIsPageLoading(fa) {
  const loadingRe = /(sending|loading|submitting|yükleniyor|gönderiliyor)/i;
  const isDisabledEl = (el) => Boolean(
    el && (el.disabled || (el.matches && el.matches(":disabled")) || el.getAttribute?.("aria-disabled") === "true")
  );
  const elLabel = (el) => {
    if (!el) return "";
    const t = String(el.tagName || "").toUpperCase();
    const raw = (t === "INPUT") ? (el.value || "") : (el.innerText || el.textContent || "");
    return String(raw || "").replace(/\s+/g, " ").trim();
  };
  if (fa && fa.nodeType === 1 && isDisabledEl(fa) && loadingRe.test(elLabel(fa))) {
    return true;
  }
  try {
    const busy = document.querySelectorAll("[aria-busy='true']");
    for (let i = 0; i < busy.length; i++) {
      if (__kahinIsTrulyVisible(busy[i])) return true;
    }
    const btns = document.querySelectorAll("button, [role='button'], input[type='submit'], input[type='button'], input[type='reset']");
    for (let i = 0; i < btns.length; i++) {
      const b = btns[i];
      if (!__kahinIsTrulyVisible(b)) continue;
      if (isDisabledEl(b) && loadingRe.test(elLabel(b))) return true;
    }
  } catch (_) {}
  return false;
}
""".strip()


_PAGE_STATE_JS = (
    "(() => {\n"
    f"{VISIBLE_CHECK_JS}\n"
    f"{_VISIBLE_TEXT_FN_JS}\n"
    f"{_IS_LOADING_FN_JS}\n"
    r"""
  const vw = window.innerWidth || document.documentElement?.clientWidth || 0;
  const vh = window.innerHeight || document.documentElement?.clientHeight || 0;
  const url = String(location.href || "");
  const title = String(document.title || "");
  const readyState = String(document.readyState || "");

  const deepActive = () => {
    let a = document.activeElement;
    while (a) {
      const sr = a.shadowRootUnl || a.shadowRoot;
      if (sr && sr.activeElement) { a = sr.activeElement; continue; }
      if (a.tagName === "IFRAME") {
        try { if (a.contentDocument && a.contentDocument.activeElement) { a = a.contentDocument.activeElement; continue; } } catch (_) {}
      }
      break;
    }
    return a;
  };

  let focused = null;
  const fa = deepActive();
  if (fa && fa.nodeType === 1 && fa !== document.body && fa !== document.documentElement) {
    const ftag = String(fa.tagName || "").toLowerCase();
    const ftype = String(fa.getAttribute?.("type") || fa.type || "").toLowerCase();
    const fval = fa.isContentEditable ? String(fa.textContent || "") : (typeof fa.value === "string" ? fa.value : "");
    focused = {
      tag: ftag,
      type: ftype,
      name: String(fa.getAttribute?.("name") || ""),
      placeholder: String(fa.getAttribute?.("placeholder") || ""),
      text: String(fa.innerText || fa.textContent || "").replace(/\s+/g, " ").trim().slice(0, 80),
      valueLength: fval.length,
    };
  }

  const visibleErrors = [];
  const errSeen = new Set();
  const errSelector = [
    "[role='alert']",
    "[aria-live='assertive']",
    "[aria-invalid='true']",
    "[class*='error' i]",
    "[class*='invalid' i]",
    "[class*='alert' i]",
    "[class*='danger' i]",
    "[class*='destructive' i]",
    "[class*='text-red' i]",
    "[class*='text-rose' i]",
    "[data-error]",
    "[data-invalid]",
    "[style*='color']",
  ].join(",");
  const isReddish = (colorStr) => {
    const m = /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i.exec(String(colorStr || ""));
    if (!m) return false;
    const r = Number(m[1]), g = Number(m[2]), b = Number(m[3]);
    return r >= 170 && r > g * 1.6 && r > b * 1.6;
  };
  try {
    const candidates = document.querySelectorAll(errSelector);
    const maxScan = Math.min(candidates.length, 150);
    for (let i = 0; i < maxScan && visibleErrors.length < 5; i++) {
      const el = candidates[i];
      if (!__kahinIsTrulyVisible(el)) continue;
      const explicitErr = Boolean(
        el.matches("[role='alert'],[aria-live='assertive'],[aria-invalid='true'],[data-error],[data-invalid],[class*='error' i],[class*='invalid' i],[class*='alert' i],[class*='danger' i],[class*='destructive' i],[class*='text-red' i],[class*='text-rose' i]")
      );
      if (!explicitErr) {
        const cs = window.getComputedStyle(el);
        if (!isReddish(cs.color)) continue;
      }
      let msg = "";
      const tag = String(el.tagName || "").toUpperCase();
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
        msg = String(el.validationMessage || "").trim();
      } else {
        msg = String(el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
      }
      if (!msg || msg.length > 500) continue;
      const clipped = msg.slice(0, 200);
      if (errSeen.has(clipped)) continue;
      errSeen.add(clipped);
      visibleErrors.push(clipped);
    }
  } catch (_) {}

  const esc = (s) => (window.CSS && typeof CSS.escape === "function")
    ? CSS.escape(s)
    : String(s).replace(/([!"#$%&'()*+,./:;<=>?@[\\\]^`{|}~])/g, "\\$1");

  const uniqueCssPath = (el) => {
    const parts = [];
    let cur = el;
    let steps = 0;
    while (cur && cur.nodeType === 1 && cur !== document.body && steps < 5) {
      const tag = cur.tagName.toLowerCase();
      if (cur.id) {
        const idSel = "#" + esc(cur.id);
        try {
          if (document.querySelectorAll(idSel).length === 1) {
            parts.unshift(idSel);
            break;
          }
        } catch (_) {}
      }
      let idx = 1;
      let sib = cur.previousElementSibling;
      while (sib) {
        if (sib.tagName === cur.tagName) idx++;
        sib = sib.previousElementSibling;
      }
      let sameTag = false;
      let nextSib = cur.nextElementSibling;
      while (nextSib) {
        if (nextSib.tagName === cur.tagName) { sameTag = true; break; }
        nextSib = nextSib.nextElementSibling;
      }
      parts.unshift(idx > 1 || sameTag ? `${tag}:nth-of-type(${idx})` : tag);
      cur = cur.parentElement;
      steps++;
    }
    return parts.join(" > ");
  };

  const buildSelector = (el, tag, type, text) => {
    if (el.id && !/^\s*$/.test(el.id)) {
      const idSel = "#" + esc(el.id);
      try { if (document.querySelectorAll(idSel).length === 1) return idSel; } catch (_) {}
    }
    const attrs = ["data-testid", "data-test", "name", "aria-label", "placeholder"];
    for (const attr of attrs) {
      const val = el.getAttribute && el.getAttribute(attr);
      if (!val || val.length > 80) continue;
      const s = `${tag}[${attr}=${JSON.stringify(val)}]`;
      try { if (document.querySelectorAll(s).length === 1) return s; } catch (_) {}
    }
    if ((tag === "input" || tag === "textarea" || tag === "select") && type) {
      const s = `${tag}[type=${JSON.stringify(type)}]`;
      try {
        const matches = Array.from(document.querySelectorAll(s)).filter(__kahinIsTrulyVisible);
        if (matches.length === 1 && matches[0] === el) return s;
      } catch (_) {}
    }
    if (text && text.length <= 60 && (tag === "button" || tag === "a" || el.getAttribute("role") === "button")) {
      const baseTag = (tag === "button" || tag === "a") ? tag : "[role='button']";
      const s = `${baseTag}:has-text(${JSON.stringify(text)})`;
      try {
        const matches = Array.from(document.querySelectorAll(baseTag)).filter((n) => {
          if (!__kahinIsTrulyVisible(n)) return false;
          const nt = String(n.innerText || n.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
          return nt.includes(text.toLowerCase());
        });
        if (matches.length === 1 || matches[0] === el) return s;
      } catch (_) {}
    }
    if (tag === "a" && el.hasAttribute("href")) {
      const href = el.getAttribute("href");
      if (href && href.length <= 100) {
        const s = `a[href=${JSON.stringify(href)}]`;
        try { if (document.querySelectorAll(s).length === 1) return s; } catch (_) {}
      }
    }
    return uniqueCssPath(el) || tag;
  };

  const visibleActions = [];
  const actionSeen = new Set();
  const buckets = [
    "input:not([type='hidden']):not([type='submit']):not([type='button']):not([type='reset']), textarea, select, [contenteditable='true'], [role='textbox'], [role='combobox']",
    "button, [role='button'], input[type='submit'], input[type='button'], input[type='reset'], summary",
    "a[href], [role='link']",
  ];
  for (const q of buckets) {
    if (visibleActions.length >= 20) break;
    let nodes;
    try { nodes = document.querySelectorAll(q); } catch (_) { continue; }
    for (let i = 0; i < nodes.length && visibleActions.length < 20; i++) {
      const el = nodes[i];
      if (actionSeen.has(el)) continue;
      if (!__kahinIsTrulyVisible(el)) continue;
      const r = el.getBoundingClientRect();
      const x = Math.round(r.left + r.width / 2);
      const y = Math.round(r.top + r.height / 2);
      if (x < 0 || y < 0 || x >= vw || y >= vh) continue;
      actionSeen.add(el);
      const tag = String(el.tagName || "").toLowerCase();
      const rawType = el.getAttribute("type");
      const type = rawType ? String(rawType).toLowerCase() : (tag === "input" ? "text" : String(el.getAttribute("role") || ""));
      const isPwd = tag === "input" && type === "password";
      const labelText = (
        el.innerText ||
        el.textContent ||
        el.getAttribute("aria-label") ||
        el.getAttribute("placeholder") ||
        el.getAttribute("title") ||
        (!isPwd && (tag === "input" && (type === "submit" || type === "button" || type === "reset")) ? el.value : "") ||
        ""
      );
      const text = String(labelText).replace(/\s+/g, " ").trim().slice(0, 80);
      let value = "";
      if (isPwd) {
        value = `[password:${String(el.value || "").length} chars]`;
      } else if (tag === "input" || tag === "textarea" || tag === "select") {
        value = String(el.value ?? "").slice(0, 120);
      } else if (el.isContentEditable) {
        value = String(el.textContent ?? "").slice(0, 120);
      }
      visibleActions.push({
        tag,
        type,
        text,
        selector: buildSelector(el, tag, type, text),
        x,
        y,
        w: Math.round(r.width),
        h: Math.round(r.height),
        disabled: Boolean(el.disabled || (el.matches && el.matches(":disabled")) || el.getAttribute("aria-disabled") === "true"),
        value,
      });
    }
  }

  const rootTextTarget = document.body || document.documentElement;
  const visibleText = rootTextTarget ? __kahinExtractVisibleText(rootTextTarget, 400) : "";

  return {
    url,
    title,
    readyState,
    viewport: {width: vw, height: vh, dpr: window.devicePixelRatio || 1},
    focused,
    visibleErrors,
    visibleActions,
    visibleText,
    _loading: __kahinIsPageLoading(fa),
  };
})()
"""
)


_LOADING_CHECK_JS = (
    "(() => {\n"
    f"{VISIBLE_CHECK_JS}\n"
    f"{_IS_LOADING_FN_JS}\n"
    "  return __kahinIsPageLoading(document.activeElement);\n"
    "})()"
)


def _event_matches_session(event: dict[str, Any], session_id: str | None) -> bool:
    if session_id is None:
        return True
    return event.get("session_id") == session_id


def _request_cause(params: dict[str, Any]) -> str:
    raw = params.get("cause") or params.get("type") or params.get("resourceType") or ""
    return str(raw).upper()


def _network_activity_status(
    before_net_len: int,
    session_id: str | None,
) -> tuple[bool, bool]:
    """Return ``(has_inflight_active_req, recent_request_fired)`` after ``before_net_len``."""
    events = list(state._network_requests)
    start = min(max(0, before_net_len), len(events))
    tail = events[start:]
    if not tail:
        return False, False
    now = time.time()
    pending_ids: set[str] = set()
    recent_fire = False
    for ev in tail:
        if not isinstance(ev, dict) or not _event_matches_session(ev, session_id):
            continue
        ev_name = ev.get("event")
        params = ev.get("params")
        if not isinstance(params, dict):
            continue
        rid = params.get("requestId")
        if ev_name == "requestWillBeSent":
            if isinstance(rid, str) and rid and _request_cause(params) in _ACTIVE_CAUSES:
                pending_ids.add(rid)
                ts = ev.get("timestamp")
                if isinstance(ts, (int, float)) and (now - float(ts)) <= 0.12:
                    recent_fire = True
        elif ev_name in ("responseReceived", "requestFailed", "requestFinished"):
            if isinstance(rid, str) and rid:
                pending_ids.discard(rid)
    return bool(pending_ids), recent_fire


async def _micro_settle(
    *,
    before_net_len: int,
    session_id: str | None,
    settle_ms: int,
) -> bool:
    """Wait briefly for post-action network activity; return True if active requests occurred."""
    if settle_ms <= 0:
        return False
    loop = asyncio.get_running_loop()
    start = loop.time()
    idle_cap = min(settle_ms, 100) / 1000.0
    active_cap = min(settle_ms, 3000) / 1000.0
    saw_active = False
    while True:
        in_flight, recent_fire = _network_activity_status(before_net_len, session_id)
        if in_flight or recent_fire:
            saw_active = True
            cap = active_cap
        else:
            cap = idle_cap
        elapsed = loop.time() - start
        if elapsed >= cap:
            break
        if saw_active and not in_flight and not recent_fire:
            dom_wait = min(0.12, max(0.0, active_cap - elapsed))
            if dom_wait > 0:
                await asyncio.sleep(dom_wait)
            break
        step = 0.1 if saw_active else 0.05
        await asyncio.sleep(min(step, max(0.005, cap - elapsed)))
    return saw_active


def _collect_http_errors(
    before_net_len: int,
    session_id: str | None,
) -> list[dict[str, Any]]:
    events = list(state._network_requests)
    req_by_id: dict[str, dict[str, str]] = {}
    for ev in events:
        if not isinstance(ev, dict) or not _event_matches_session(ev, session_id):
            continue
        if ev.get("event") != "requestWillBeSent":
            continue
        params = ev.get("params")
        if not isinstance(params, dict):
            continue
        rid = params.get("requestId")
        if not isinstance(rid, str) or not rid:
            continue
        req = params.get("request") if isinstance(params.get("request"), dict) else {}
        req_by_id[rid] = {
            "url": str(params.get("url") or req.get("url") or ""),
            "method": str(params.get("method") or req.get("method") or ""),
        }

    start = min(max(0, before_net_len), len(events))
    errors: list[dict[str, Any]] = []
    for ev in events[start:]:
        if not isinstance(ev, dict) or not _event_matches_session(ev, session_id):
            continue
        ev_name = ev.get("event")
        params = ev.get("params")
        if not isinstance(params, dict):
            continue
        rid = params.get("requestId") if isinstance(params.get("requestId"), str) else None
        req_meta = req_by_id.get(rid or "", {})
        if ev_name == "responseReceived":
            resp = params.get("response") if isinstance(params.get("response"), dict) else params
            status = resp.get("status")
            if isinstance(status, (int, float)) and not isinstance(status, bool) and int(status) >= 400:
                errors.append({
                    "url": str(resp.get("url") or params.get("url") or req_meta.get("url") or "")[:500],
                    "method": str(req_meta.get("method") or params.get("method") or ""),
                    "status": int(status),
                    "statusText": str(resp.get("statusText") or ""),
                    "requestId": rid,
                    "errorText": None,
                })
        elif ev_name == "requestFailed":
            errors.append({
                "url": str(params.get("url") or req_meta.get("url") or "")[:500],
                "method": str(req_meta.get("method") or params.get("method") or ""),
                "status": None,
                "statusText": None,
                "requestId": rid,
                "errorText": str(params.get("errorText") or params.get("localizedDescription") or "request_failed")[:200],
            })
    return errors[-3:]


async def _attach_error_bodies(
    engine: Any,
    session_id: str | None,
    http_errors: list[dict[str, Any]],
) -> None:
    if engine is None or not http_errors:
        return
    getter = getattr(engine, "get_response_body", None)
    if not callable(getter):
        return

    async def _fetch_one(entry: dict[str, Any]) -> None:
        rid = entry.get("requestId")
        status = entry.get("status")
        if not isinstance(rid, str) or not rid or not isinstance(status, int) or status < 400:
            return
        try:
            res = await asyncio.wait_for(getter(rid, session_id=session_id), timeout=0.35)
        except Exception:  # noqa: BLE001 - body fetch must never break an action tool
            return
        if not isinstance(res, dict):
            return
        raw_b64 = res.get("base64body")
        if isinstance(raw_b64, str) and raw_b64:
            try:
                decoded = base64.b64decode(raw_b64).decode("utf-8", errors="replace")
                entry["body"] = decoded[:400]
                return
            except Exception:  # noqa: BLE001
                return
        body = res.get("body")
        if isinstance(body, str):
            if res.get("base64Encoded") is True:
                try:
                    entry["body"] = base64.b64decode(body).decode("utf-8", errors="replace")[:400]
                    return
                except Exception:  # noqa: BLE001
                    return
            entry["body"] = body[:400]

    await asyncio.gather(*(_fetch_one(item) for item in http_errors), return_exceptions=True)


async def _evaluate_js_value(
    engine: Any,
    session_id: str | None,
    frame_id: str | None,
    expression: str,
) -> Any:
    if engine is None:
        return None
    params: dict[str, Any] = {"expression": expression, "returnByValue": True}
    if frame_id is not None and callable(getattr(engine, "resolve_context", None)):
        try:
            ctx_id = engine.resolve_context(frame_id, session_id=session_id)
            if ctx_id is not None:
                params["executionContextId"] = ctx_id
        except Exception:  # noqa: BLE001
            pass

    try:
        call_fn = getattr(engine, "call", None)
        if callable(call_fn):
            raw = await asyncio.wait_for(
                call_fn("Runtime.evaluate", params, session_id=session_id),
                timeout=1.5,
            )
        else:
            send_cdp = getattr(engine, "send_cdp", None)
            if not callable(send_cdp):
                return None
            raw = await asyncio.wait_for(
                send_cdp("Runtime", "evaluate", params),
                timeout=1.5,
            )
    except Exception:  # noqa: BLE001
        return None

    if not isinstance(raw, dict) or raw.get("exceptionDetails"):
        return None
    result = raw.get("result")
    if not isinstance(result, dict):
        return None
    return result.get("value")


async def _evaluate_page_state(
    engine: Any,
    session_id: str | None,
    frame_id: str | None,
) -> dict[str, Any]:
    value = await _evaluate_js_value(engine, session_id, frame_id, _PAGE_STATE_JS)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = orjson.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except orjson.JSONDecodeError:
            pass
    return {}


async def _wait_for_inflight_and_loading(
    engine: Any,
    session_id: str | None,
    frame_id: str | None,
    *,
    before_net_len: int,
    deadline: float,
    saw_inflight: bool,
) -> None:
    """Wait in 100ms steps for late XHR or loading UI to settle, then +120ms DOM settle."""
    loop = asyncio.get_running_loop()
    while loop.time() < deadline:
        in_flight, recent_fire = _network_activity_status(before_net_len, session_id)
        if in_flight or recent_fire:
            saw_inflight = True
        elif saw_inflight:
            dom_wait = min(0.12, max(0.0, deadline - loop.time()))
            if dom_wait > 0:
                await asyncio.sleep(dom_wait)
            return
        else:
            still_loading = bool(await _evaluate_js_value(engine, session_id, frame_id, _LOADING_CHECK_JS))
            if not still_loading:
                dom_wait = min(0.12, max(0.0, deadline - loop.time()))
                if dom_wait > 0:
                    await asyncio.sleep(dom_wait)
                return
        rem = deadline - loop.time()
        if rem <= 0:
            return
        await asyncio.sleep(min(0.1, rem))


async def collect_page_state(
    engine: Any,
    session_id: str | None,
    *,
    frame_id: str | None = None,
    before_net_len: int = 0,
    before_url: str | None = None,
    settle_ms: int = 250,
    fetch_http_error_bodies: bool = True,
) -> dict[str, Any]:
    """Collect live visible DOM state and recent network errors after an action."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + (min(settle_ms, 3000) / 1000.0) if settle_ms > 0 else loop.time()

    await _micro_settle(
        before_net_len=before_net_len,
        session_id=session_id,
        settle_ms=settle_ms,
    )

    dom_state = await _evaluate_page_state(engine, session_id, frame_id)

    if settle_ms > 0 and loop.time() < deadline:
        in_flight_now, recent_fire_now = _network_activity_status(before_net_len, session_id)
        is_loading = bool(dom_state.get("_loading"))
        if is_loading or in_flight_now or recent_fire_now:
            await _wait_for_inflight_and_loading(
                engine,
                session_id,
                frame_id,
                before_net_len=before_net_len,
                deadline=deadline,
                saw_inflight=(in_flight_now or recent_fire_now),
            )
            re_state = await _evaluate_page_state(engine, session_id, frame_id)
            if re_state:
                dom_state = re_state

    visible_actions = dom_state.get("visibleActions") if isinstance(dom_state.get("visibleActions"), list) else []
    visible_text = dom_state.get("visibleText") if isinstance(dom_state.get("visibleText"), str) else ""
    if not visible_actions and visible_text.strip():
        await asyncio.sleep(0.2)
        retry_state = await _evaluate_page_state(engine, session_id, frame_id)
        if retry_state:
            dom_state = retry_state

    http_errors = _collect_http_errors(before_net_len, session_id)
    if fetch_http_error_bodies and http_errors:
        await _attach_error_bodies(engine, session_id, http_errors)

    url = dom_state.get("url") if isinstance(dom_state.get("url"), str) else ""
    title = dom_state.get("title") if isinstance(dom_state.get("title"), str) else ""
    ready_state = dom_state.get("readyState") if isinstance(dom_state.get("readyState"), str) else ""
    viewport = dom_state.get("viewport") if isinstance(dom_state.get("viewport"), dict) else {
        "width": 0,
        "height": 0,
        "dpr": 1,
    }
    focused = dom_state.get("focused") if isinstance(dom_state.get("focused"), dict) else None
    visible_errors = dom_state.get("visibleErrors") if isinstance(dom_state.get("visibleErrors"), list) else []
    visible_actions = dom_state.get("visibleActions") if isinstance(dom_state.get("visibleActions"), list) else []
    visible_text = dom_state.get("visibleText") if isinstance(dom_state.get("visibleText"), str) else ""

    return {
        "url": url,
        "title": title,
        "readyState": ready_state,
        "viewport": viewport,
        "focused": focused,
        "visibleErrors": visible_errors,
        "visibleActions": visible_actions,
        "visibleText": visible_text,
        "httpErrors": http_errors,
        "changed": {
            "urlChanged": bool(before_url and url and url != before_url),
            "hasErrors": bool(visible_errors or http_errors),
        },
    }
