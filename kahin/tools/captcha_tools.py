"""captcha_tools.py — CAPTCHA solvers and target inspection.

The heavy solver stack runs in the isolated CPython 3.11 runtime owned by
:mod:`kahin.captcha`; these tools are thin, validated MCP entry points. Solver
actions attach to the CDP endpoint (the user's running VoidChrome on 9222) and
never launch a browser or a profile of their own.
"""
from __future__ import annotations

from typing import Any

import orjson

from kahin import _state as state
from kahin._mcp import mcp
from kahin.captcha import cdp_url, run as run_captcha, runtime_python, targets as list_targets
from kahin.the_twins.mirage import Mirage
from kahin.tools._common import _RO, _RW, _require_engine


def _dump(payload: dict[str, Any]) -> str:
    return orjson.dumps(payload, option=orjson.OPT_INDENT_2, default=str).decode()


def _err(tool: str, message: str, code: str = "tool_failed", **extra: Any) -> str:
    return _dump({"error": message, "code": code, "tool": tool, **extra})


async def _eval(engine: Any, expression: str) -> Any:
    if isinstance(engine, Mirage):
        await engine.ensure_page()
        result = await engine.call("Runtime.evaluate", {"expression": expression, "returnByValue": True})
    else:
        result = await engine.send_cdp("Runtime", "evaluate", {"expression": expression, "returnByValue": True})
    if result.get("exceptionDetails"):
        raise RuntimeError(str(result["exceptionDetails"].get("text") or "JS evaluation error"))
    return (result.get("result") or {}).get("value")


_DETECT_JS = r"""(() => {
  const iframes = Array.from(document.querySelectorAll('iframe'));
  const srcs = iframes.map(f => f.src || '');
  const has = (needle) => srcs.some(src => src.indexOf(needle) >= 0);
  const sitekeys = Array.from(document.querySelectorAll('.h-captcha[data-sitekey], .g-recaptcha[data-sitekey], div[data-sitekey]'))
    .map(el => ({cls: el.className || '', sitekey: el.getAttribute('data-sitekey')}));
  return {
    url: location.href,
    title: document.title,
    ready_state: document.readyState,
    hcaptcha: {
      present: has('hcaptcha') || !!document.querySelector('.h-captcha, [data-hcaptcha-widget-id], textarea[name="h-captcha-response"]'),
      api: typeof window.hcaptcha !== 'undefined',
      iframes: srcs.filter(s => s.indexOf('hcaptcha') >= 0).length,
      checkbox_frame: iframes.some(f => (f.title || '').toLowerCase().indexOf('hcaptcha') >= 0)
    },
    recaptcha: {
      present: has('recaptcha/api2/anchor') || has('recaptcha/enterprise/anchor') || !!document.querySelector('.g-recaptcha, textarea[name="g-recaptcha-response"]'),
      api: typeof window.grecaptcha !== 'undefined',
      anchor: has('recaptcha/api2/anchor') || has('recaptcha/enterprise/anchor'),
      challenge: has('recaptcha/api2/bframe') || has('recaptcha/enterprise/bframe'),
      iframes: srcs.filter(s => s.indexOf('recaptcha') >= 0).length
    },
    sitekeys: sitekeys
  };
})()"""


@mcp.tool(name="kahin_captcha_detect", annotations=_RO)
async def captcha_detect() -> str:
    """Detect hCaptcha/reCAPTCHA widgets on the current engine page (DOM,
    frames, JS API presence, sitekeys). Read-only."""
    tool = "kahin_captcha_detect"
    err = await _require_engine()
    if err:
        return err
    engine = state._current_engine
    assert engine is not None
    try:
        report = await _eval(engine, _DETECT_JS)
    except Exception as exc:  # noqa: BLE001 - surface as tool error
        return _err(tool, str(exc), "detect_failed", engine=type(engine).__name__)
    return _dump({"engine": type(engine).__name__.lower(), **report})


@mcp.tool(name="kahin_captcha_targets", annotations=_RO)
async def captcha_targets() -> str:
    """List CDP page targets (target_id, url, title, blank) so solver calls can
    address an exact tab instead of the newest one. Read-only."""
    report = await list_targets()
    report["runtime"] = str(runtime_python()) if runtime_python() else None
    report["cdp"] = cdp_url()
    return _dump(report)


@mcp.tool(name="kahin_captcha_hcaptcha", annotations=_RW)
async def captcha_hcaptcha(
    page_url: str | None = None,
    sitekey: str | None = None,
    target_id: str | None = None,
    url_match: str | None = None,
    rqdata: str | None = None,
    max_retries: int = 8,
    new_page: bool = True,
    inject: bool = False,
    timeout_s: float | None = None,
) -> str:
    """Solve an hCaptcha widget and return its token.

    Selection: ``target_id`` (exact tab) > ``url_match`` (substring) > newest
    http(s) tab. With ``page_url``/``sitekey`` and no selector, a new tab is
    opened (``new_page``). ``rqdata`` mirrors Botright's getcaptcha rewrite.
    ``inject`` writes the token into the response textarea and calls the
    widget's ``data-callback`` when present.
    """
    tool = "kahin_captcha_hcaptcha"
    request: dict[str, Any] = {
        "max_retries": max(1, min(int(max_retries), 20)),
        "new_page": bool(new_page),
        "inject": bool(inject),
    }
    for key, value in (
        ("page_url", page_url),
        ("sitekey", sitekey),
        ("target_id", target_id),
        ("url_match", url_match),
        ("rqdata", rqdata),
    ):
        if value:
            request[key] = value
    result = await run_captcha("hcaptcha", timeout_s=timeout_s, **request)
    result["tool"] = tool
    return _dump(result)


@mcp.tool(name="kahin_captcha_recaptcha", annotations=_RW)
async def captcha_recaptcha(
    page_url: str | None = None,
    target_id: str | None = None,
    url_match: str | None = None,
    new_page: bool = True,
    inject: bool = False,
    timeout_s: float | None = None,
) -> str:
    """Solve a reCAPTCHA v2 widget and return its token.

    Same tab selection rules as ``kahin_captcha_hcaptcha``. The first run can
    download CLIP/CLIPSeg weights into the captcha cache, so the default budget
    is 15 minutes. ``inject`` fills ``g-recaptcha-response`` and fires the
    widget callback.
    """
    tool = "kahin_captcha_recaptcha"
    request: dict[str, Any] = {
        "new_page": bool(new_page),
        "inject": bool(inject),
    }
    for key, value in (("page_url", page_url), ("target_id", target_id), ("url_match", url_match)):
        if value:
            request[key] = value
    result = await run_captcha("recaptcha", timeout_s=timeout_s, **request)
    result["tool"] = tool
    return _dump(result)


@mcp.tool(name="kahin_captcha_status", annotations=_RO)
async def captcha_status() -> str:
    """Report the isolated CAPTCHA runtime: interpreter, solver modules, model
    assets, CDP endpoint and cache directories. Read-only."""
    result = await run_captcha("status", timeout_s=60.0)
    result["tool"] = "kahin_captcha_status"
    result["runtime_path"] = str(runtime_python()) if runtime_python() else None
    return _dump(result)


__all__ = [
    "captcha_detect",
    "captcha_hcaptcha",
    "captcha_recaptcha",
    "captcha_status",
    "captcha_targets",
]
