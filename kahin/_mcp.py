"""The single shared FastMCP instance.

Why this module exists: ``python -m kahin.oracle`` loads oracle.py as
``__main__``; the tool modules' ``from kahin.oracle import mcp`` would then
re-import ``kahin.oracle`` under its own name, creating a SECOND FastMCP
instance — tools registered on it, while ``main()`` ran the first (empty)
one. Importing ``mcp`` from this dedicated module guarantees exactly one
instance regardless of how the server is launched (``-m``, entry point,
``import``).
"""

from mcp.server.fastmcp import FastMCP
from pathlib import Path

from kahin import __version__


_DOC_ROOT = Path(__file__).with_name("_docs")
_REPO_ROOT = Path(__file__).resolve().parents[1]


def _packaged_doc(name: str) -> str:
    candidates = [
        _DOC_ROOT / name,
        _REPO_ROOT / name,
        _REPO_ROOT / "docs" / name,
    ]
    for path in candidates:
        try:
            if path.is_file():
                return path.read_text(encoding="utf-8")
        except OSError:
            continue
    return f"# Kahin documentation unavailable\n\nFileNotFoundError: {name}"

mcp = FastMCP(
    name="kahin",
    instructions=(
        "I am the Oracle. Use the built-in documentation tools instead of "
        "searching the source tree: kahin_find_concept/kahin_get_command/"
        "kahin_get_event/kahin_get_type answer CDP questions, and "
        "kahin_validate_command must pass before any raw CDP call. On a "
        "validation error, use kahin_error_decode or the returned "
        "correction; do not guess method names or schemas. "
        "Unknown tool arguments are strictly rejected with code='unknown_argument' "
        "and never silently ignored. "
        "kahin_browser_start REQUIRES an explicit mode: mode='ağırbaş' "
        "(persistent) or mode='keş' with ephemeral_ack=true (ephemeral, "
        "deleted on kahin_browser_stop); omitting mode returns mode_required "
        "and never starts a browser. The default engine is 'external': it "
        "attaches to the CDP endpoint of an already-running browser (the "
        "Void0x14-patched Chrome publishes one on 127.0.0.1:9222 with no "
        "flags), generates no fingerprint, creates no profile, and "
        "kahin_browser_stop leaves that browser running. 'external' accepts "
        "only mode='ağırbaş' because the profile belongs to the user. Use "
        "engine='mirage' for a self-launched isolated browser with fingerprint "
        "identity, humanized input and proxy/geo alignment. Start one browser "
        "and reuse it; with mirage/camoufox, "
        "use tabs (kahin_mirage_tab_new/switch/close) for separate pages instead "
        "of starting another browser. CDP commands are automatically routed to "
        "their Mirage equivalent when Camoufox is active. If Shadow was "
        "explicitly selected, visual capabilities promote the live page to "
        "Mirage inside Kahin; never leave Kahin for another automation library. "
        "Ports 9222 and 9240 are RESERVED. Check kahin_agent_status "
        "(stateMode, windows, windowSummary, harness) and kahin_engine_health "
        "after failures; use kahin_operator_reset after diagnosing a harness "
        "halt. For adaptive Mirage automation, start "
        "kahin_mirage_dom_start, read kahin_mirage_dom_snapshot, then consume "
        "kahin_mirage_dom_events with its streamId/cursor; on reset or dropped "
        "take a fresh snapshot, and use kahin_mirage_dom_action only with a "
        "live nodeId. For long-running crawls use "
        "kahin_crawl_start/status/results/events/pause/resume/stop: it reuses "
        "one Mirage browser/tab, rotates fresh launch identity only at page "
        "boundaries, and honors bounded Retry-After backoff."
    ),
)

# FastMCP currently derives serverInfo.version from the MCP SDK when no
# version is supplied. Override that fallback with Kahin's own package
# version so clients can identify the runtime they are actually connected to.
mcp._mcp_server.version = __version__


@mcp.resource("kahin://docs/usage")
def usage_documentation() -> str:
    """Packaged Kahin usage contract available through MCP resources."""
    return _packaged_doc("README.md")


@mcp.resource("kahin://docs/juggler-ai-native")
def juggler_ai_native_documentation() -> str:
    """Packaged Mirage/Juggler agent contract available through MCP."""
    return _packaged_doc("juggler-ai-native.md")


@mcp.resource("kahin://docs/agents")
def agents_quickstart() -> str:
    """Compact AI-agent quickstart, rules, and decision flows (AGENTS.md)."""
    return _packaged_doc("AGENTS.md")


@mcp.resource("kahin://docs/voidchrome-map")
def voidchrome_binary_map() -> str:
    """Machine-readable VoidChrome 150 binary patch map (voidchrome/MAP.json)."""
    path = _REPO_ROOT / "voidchrome" / "MAP.json"
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return _packaged_doc("voidchrome.md")
