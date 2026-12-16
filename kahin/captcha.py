"""captcha.py — bridge to the isolated CAPTCHA runtime.

The solver dependencies (hcaptcha-challenger, recognizer, onnxruntime, torch)
live in their own CPython 3.11 virtualenv because the main Kahin venv is
Python 3.13 with numpy 2.x. This module owns the subprocess contract:

* one JSON request on stdin, one JSON result file (plus a marker line),
* a hard wall-clock timeout that kills the whole worker process group,
* structured errors carrying the worker's stderr tail when the solver dies.

The browser is reached over CDP (default http://127.0.0.1:9222); no browser is
ever launched here. Override the interpreter with KAHIN_CAPTCHA_PYTHON and the
endpoint with KAHIN_CAPTCHA_CDP.
"""
from __future__ import annotations

import asyncio
import os
import signal
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

import orjson

_REPO_ROOT = Path(__file__).resolve().parent.parent
_WORKER = Path(__file__).resolve().parent / "captcha_worker.py"

DEFAULT_RUNTIME = Path.home() / ".local/share/kahin/captcha-venv"
DEFAULT_CACHE = Path.home() / ".local/share/kahin/captcha-cache"
DEFAULT_TMP = Path.home() / ".local/share/kahin/captcha-tmp"

DEFAULT_CDP = "http://127.0.0.1:9222"
_MAX_TIMEOUT_S = 3600.0


def cdp_url() -> str:
    return os.environ.get("KAHIN_CAPTCHA_CDP", DEFAULT_CDP).rstrip("/")


def runtime_python() -> Path | None:
    """Interpreter that owns the solver stack, or None when not installed."""
    candidates: list[Path] = []
    explicit = os.environ.get("KAHIN_CAPTCHA_PYTHON")
    if explicit:
        candidates.append(Path(explicit).expanduser())
    candidates.append(DEFAULT_RUNTIME / "bin" / "python")
    if sys.version_info[:2] == (3, 11):
        candidates.append(Path(sys.executable))
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def _tail(text: str | bytes | None, limit: int = 1800) -> str:
    if not text:
        return ""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    return text.strip()[-limit:]


def _read_result(path: Path) -> dict[str, Any] | None:
    try:
        payload = orjson.loads(path.read_bytes())
    except (OSError, orjson.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _kill_group(proc: asyncio.subprocess.Process) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass


async def run(action: str, *, timeout_s: float | None = None, **params: Any) -> dict[str, Any]:
    """Execute one worker action and return its structured result.

    Never raises for solver failures: every failure comes back as a dict with
    ok=False plus a machine-readable ``code`` so MCP tools can surface it.
    """
    python = runtime_python()
    if python is None:
        return {
            "ok": False,
            "action": action,
            "code": "captcha_runtime_missing",
            "error": f"CAPTCHA runtime not found at {DEFAULT_RUNTIME}",
            "hint": "Create it with: python3.11 -m venv ~/.local/share/kahin/captcha-venv && "
            "~/.local/share/kahin/captcha-venv/bin/pip install playwright hcaptcha-challenger "
            "torch torchvision --extra-index-url https://download.pytorch.org/whl/cpu recognizer",
            "cdp": cdp_url(),
        }
    if not _WORKER.is_file():
        return {
            "ok": False,
            "action": action,
            "code": "captcha_worker_missing",
            "error": f"worker script not found: {_WORKER}",
        }

    default_timeout = 900.0 if action == "recaptcha" else 420.0
    if action == "status":
        default_timeout = 60.0
    budget = float(timeout_s or default_timeout)
    budget = max(5.0, min(budget, _MAX_TIMEOUT_S))

    handle, result_name = tempfile.mkstemp(prefix="kahin-captcha-", suffix=".json")
    os.close(handle)
    result_path = Path(result_name)
    request = {
        "action": action,
        "result_path": str(result_path),
        "cdp_url": cdp_url(),
        **params,
    }

    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("KAHIN_CAPTCHA_CDP", cdp_url())
    env.setdefault("KAHIN_CAPTCHA_CACHE", str(DEFAULT_CACHE))
    env.setdefault("KAHIN_CAPTCHA_TMP", str(DEFAULT_TMP))

    started = time.time()
    proc: asyncio.subprocess.Process | None = None
    stdout = b""
    stderr = b""
    timed_out = False
    try:
        proc = await asyncio.create_subprocess_exec(
            str(python),
            str(_WORKER),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(_REPO_ROOT),
            env=env,
            start_new_session=True,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(orjson.dumps(request)), timeout=budget
            )
        except asyncio.TimeoutError:
            timed_out = True
            _kill_group(proc)
            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=15)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                pass
    except asyncio.CancelledError:
        if proc is not None:
            _kill_group(proc)
        raise
    except OSError as exc:
        result_path.unlink(missing_ok=True)
        return {
            "ok": False,
            "action": action,
            "code": "captcha_worker_spawn_failed",
            "error": f"{type(exc).__name__}: {exc}",
            "runtime": str(python),
        }

    wall = round(time.time() - started, 2)
    payload = _read_result(result_path)
    result_path.unlink(missing_ok=True)

    if payload is None:
        payload = {
            "ok": False,
            "action": action,
            "code": "captcha_timeout" if timed_out else "captcha_worker_no_result",
            "error": (
                f"worker exceeded {budget:.0f}s budget"
                if timed_out
                else "worker exited without writing a result file"
            ),
        }
        if proc is not None:
            payload["returncode"] = proc.returncode
    payload.setdefault("action", action)
    payload["bridge"] = {
        "runtime": str(python),
        "cdp": cdp_url(),
        "wall_s": wall,
        "timeout_s": budget,
        "timed_out": timed_out,
        "returncode": None if proc is None else proc.returncode,
    }
    log_tail = _tail(stderr)
    if log_tail and (not payload.get("ok") or timed_out):
        payload["worker_stderr"] = log_tail
    marker = _tail(stdout, 400)
    if marker and not payload.get("ok") and "worker_stderr" not in payload:
        payload["worker_stdout"] = marker
    return payload


async def status() -> dict[str, Any]:
    return await run("status", timeout_s=60.0)


def _http_targets(timeout: float = 5.0) -> list[dict[str, Any]]:
    with urllib.request.urlopen(f"{cdp_url()}/json/list", timeout=timeout) as response:
        targets = orjson.loads(response.read())
    pages = []
    for target in targets:
        if target.get("type") != "page":
            continue
        url = target.get("url") or ""
        pages.append(
            {
                "target_id": target.get("id"),
                "url": url,
                "title": target.get("title") or "",
                "blank": not url.strip(),
            }
        )
    return pages


async def targets() -> dict[str, Any]:
    """List page targets exposed by the CDP endpoint (solver selection menu)."""
    try:
        pages = await asyncio.to_thread(_http_targets)
    except Exception as exc:  # noqa: BLE001 - unreachable CDP is a normal state
        return {
            "ok": False,
            "code": "cdp_unreachable",
            "error": f"{type(exc).__name__}: {exc}",
            "cdp": cdp_url(),
        }
    return {"ok": True, "cdp": cdp_url(), "count": len(pages), "pages": pages}
