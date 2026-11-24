"""residual_self/fate.py — Pattern DB & Autonomous Dynamic-Site Flow Memory (Kader)."""

from __future__ import annotations

import json
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / ".fate_db.json"  # legacy path, retained for explicit callers

_MAX_FLOW_SITES = 256
_MAX_FLOWS_PER_SITE = 64

# Hardcoded registry of modern web frameworks, meta-frameworks, auth widgets,
# and reactive UI libraries whose DOM/focus/value lifecycle is dynamic.
MODERN_WEB_FRAMEWORKS: tuple[str, ...] = (
    "react", "nextjs", "clerk", "vue", "nuxt", "angular", "svelte", "sveltekit",
    "solid", "qwik", "astro", "remix", "react-router", "ember", "lit", "stencil",
    "polymer", "alpine", "htmx", "livewire", "turbo", "stimulus", "preact",
    "inferno", "mithril", "backbone", "knockout", "dojo", "marko", "blazor",
    "flutter-web", "auth0", "okta", "supabase-auth", "firebase-ui",
    "stripe-elements", "radix", "headlessui", "mui", "antd", "chakra",
    "mantine", "prime", "vuetify", "shadcn",
)

_UUID_SEGMENT_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE,
)
_HEX_ID_RE = re.compile(r"^[0-9a-f]{16,}$", re.IGNORECASE)


def _default_db_path() -> Path:
    configured = os.environ.get("KAHIN_FATE_PATH")
    if configured:
        return Path(configured).expanduser()
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "kahin" / "fate_db.json"


def _default_flows_path(db_path: Path) -> Path:
    configured = os.environ.get("KAHIN_FATE_FLOWS_PATH")
    if configured:
        return Path(configured).expanduser()
    return db_path.with_name("fate_flows.json")


def site_key(origin: str, path: str) -> str:
    """Normalize ``origin + path`` so dynamic ID segments map to one site key."""
    clean_origin = (origin or "").strip().rstrip("/").lower() or "unknown"
    raw_parts = [p for p in (path or "/").split("/") if p]
    norm_parts: list[str] = []
    for part in raw_parts:
        if part.isdigit() or _UUID_SEGMENT_RE.match(part) or _HEX_ID_RE.match(part):
            norm_parts.append(":id")
        else:
            norm_parts.append(part)
    return f"{clean_origin}/{'/'.join(norm_parts)}" if norm_parts else f"{clean_origin}/"


def flow_changed(stored_flow: dict[str, Any] | None, current_sig: str) -> bool:
    """Return True when a stored flow's structural signature diverged."""
    if not isinstance(stored_flow, dict):
        return False
    prev_sig = stored_flow.get("flowSig")
    return bool(prev_sig and current_sig and prev_sig != current_sig)


class FateDB:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path).expanduser() if path else _default_db_path()
        self._flows_path = _default_flows_path(self._path)
        self._patterns: list[dict[str, Any]] = []
        self._flows: dict[str, dict[str, Any]] = {}
        self._load()
        self._load_flows()

    def clear(self) -> None:
        self._patterns = []
        self._flows = {}
        self._save()
        self._save_flows()

    def _load(self) -> None:
        if self._path.exists():
            try:
                loaded = json.loads(self._path.read_text(encoding="utf-8"))
                self._patterns = loaded if isinstance(loaded, list) else []
            except (json.JSONDecodeError, OSError):
                self._patterns = []

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_name(self._path.name + ".tmp")
        temporary.write_text(json.dumps(self._patterns, indent=2), encoding="utf-8")
        temporary.replace(self._path)

    def _load_flows(self) -> None:
        if self._flows_path.exists():
            try:
                loaded = json.loads(self._flows_path.read_text(encoding="utf-8"))
                self._flows = loaded if isinstance(loaded, dict) else {}
            except (json.JSONDecodeError, OSError):
                self._flows = {}

    def _save_flows(self) -> None:
        while len(self._flows) > _MAX_FLOW_SITES:
            oldest = min(
                self._flows.items(),
                key=lambda kv: float((kv[1] or {}).get("updatedAt") or 0.0),
            )[0]
            self._flows.pop(oldest, None)
        self._flows_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._flows_path.with_name(self._flows_path.name + ".tmp")
        temporary.write_text(json.dumps(self._flows, indent=2), encoding="utf-8")
        temporary.replace(self._flows_path)

    def get_site(self, origin: str, path: str) -> dict[str, Any] | None:
        return self._flows.get(site_key(origin, path))

    def get_flow(self, origin: str, path: str, flow_key: str) -> dict[str, Any] | None:
        site = self.get_site(origin, path)
        if not isinstance(site, dict):
            return None
        flows = site.get("flows")
        return flows.get(flow_key) if isinstance(flows, dict) else None

    def save_site_learning(
        self,
        origin: str,
        path: str,
        *,
        frameworks: list[str],
        ast_summary: dict[str, Any],
        ax_summary: dict[str, Any],
        flow_key: str,
        flow_entry: dict[str, Any],
    ) -> dict[str, Any]:
        """Persist full learned site AST/AX structure plus the initial flow."""
        key = site_key(origin, path)
        now = time.time()
        site = self._flows.get(key) or {
            "siteKey": key,
            "origin": origin,
            "path": path,
            "createdAt": now,
            "flows": {},
        }
        site["frameworks"] = list(frameworks)
        site["astSummary"] = ast_summary
        site["axSummary"] = ax_summary
        site["updatedAt"] = now
        flows = site.setdefault("flows", {})
        flows[flow_key] = {**flow_entry, "updatedAt": now}
        self._flows[key] = site
        self._save_flows()
        return flows[flow_key]

    def update_flow(
        self,
        origin: str,
        path: str,
        flow_key: str,
        flow_entry: dict[str, Any],
    ) -> dict[str, Any]:
        """Update only the changed flow entry (delta re-learn, no full AST rewrite)."""
        key = site_key(origin, path)
        now = time.time()
        site = self._flows.setdefault(
            key,
            {"siteKey": key, "origin": origin, "path": path, "createdAt": now, "flows": {}},
        )
        flows = site.setdefault("flows", {})
        while len(flows) >= _MAX_FLOWS_PER_SITE and flow_key not in flows:
            oldest_fk = min(flows.items(), key=lambda kv: float((kv[1] or {}).get("updatedAt") or 0.0))[0]
            flows.pop(oldest_fk, None)
        flows[flow_key] = {**flow_entry, "updatedAt": now}
        site["updatedAt"] = now
        self._save_flows()
        return flows[flow_key]

    def record_flow_reaction(
        self,
        origin: str,
        path: str,
        flow_key: str,
        reaction: dict[str, Any],
    ) -> None:
        """Persist observed runtime key/focus reaction into an existing flow."""
        existing = self.get_flow(origin, path, flow_key)
        if not isinstance(existing, dict):
            return
        merged = dict(existing)
        focus_beh = dict(merged.get("focusBehavior") or {})
        focus_beh.update(reaction)
        merged["focusBehavior"] = focus_beh
        if reaction.get("remountsOnKey") or reaction.get("dropsFocusOnKey"):
            merged["inputMode"] = "refocus_key_dispatch"
        self.update_flow(origin, path, flow_key, merged)

    def learn(self, domain: str, command: str, params: dict[str, Any], context: str = "") -> None:
        for p in self._patterns:
            if p["domain"] == domain and p["command"] == command:
                p["frequency"] += 1
                p["last_used"] = time.time()
                if context and context not in p["contexts"]:
                    p["contexts"].append(context)
                self._save()
                return
        self._patterns.append({
            "domain": domain,
            "command": command,
            "params_pattern": list(params.keys()),
            "contexts": [context] if context else [],
            "frequency": 1,
            "last_used": time.time(),
        })
        self._save()

    def query(self, domain: str | None = None, context: str = "", limit: int = 10) -> list[dict[str, Any]]:
        results = self._patterns
        if domain:
            results = [p for p in results if p["domain"] == domain]
        if context:
            results = [p for p in results if context in p["contexts"]]
        results.sort(key=lambda p: (-p["frequency"], -p["last_used"]))
        return results[:limit]

    def suggest(self, partial: str, limit: int = 5) -> list[dict[str, Any]]:
        matches = []
        for p in self._patterns:
            full = f"{p['domain']}.{p['command']}"
            if partial.lower() in full.lower():
                matches.append({"full_name": full, "frequency": p["frequency"], "domain": p["domain"], "command": p["command"]})
        matches.sort(key=lambda x: -x["frequency"])
        return matches[:limit]

    def forget(self, domain: str, command: str) -> bool:
        for i, p in enumerate(self._patterns):
            if p["domain"] == domain and p["command"] == command:
                self._patterns.pop(i)
                self._save()
                return True
        return False

    def prune(self, valid_commands: set[str]) -> int:
        """Remove records that do not name a command in the loaded schema."""
        before = len(self._patterns)
        self._patterns = [
            pattern for pattern in self._patterns
            if f"{pattern.get('domain')}.{pattern.get('command')}" in valid_commands
        ]
        removed = before - len(self._patterns)
        if removed:
            self._save()
        return removed

    def stats(self) -> dict[str, Any]:
        if not self._patterns and not self._flows:
            return {"total": 0, "domains": 0, "top": [], "learnedSites": 0}
        domain_counts = Counter(p["domain"] for p in self._patterns)
        top = sorted(self._patterns, key=lambda p: -p["frequency"])[:5]
        return {
            "total": len(self._patterns),
            "domains": len(domain_counts),
            "top": [f"{p['domain']}.{p['command']} (x{p['frequency']})" for p in top],
            "learnedSites": len(self._flows),
            "learnedFlows": sum(len((s or {}).get("flows") or {}) for s in self._flows.values()),
        }


# --- Dynamic Framework Detection, 1ms Probe & Deep AST/AX Learning ---------

_FRAMEWORK_DETECT_JS = r"""
  const w = window.wrappedJSObject || window;
  const fw = [];
  const addFw = (name, cond) => { if (cond && !fw.includes(name)) fw.push(name); };
  const rootEl = document.getElementById("__next") || document.getElementById("root") || document.getElementById("app");
  const rootWrapped = rootEl && (rootEl.wrappedJSObject || rootEl);
  const bodyWrapped = document.body && (document.body.wrappedJSObject || document.body);
  const rootKeys = [
    ...(rootWrapped ? Object.keys(rootWrapped) : []),
    ...(bodyWrapped && bodyWrapped !== rootWrapped ? Object.keys(bodyWrapped) : []),
  ];
  addFw("react", Boolean(w.React || w.__REACT_DEVTOOLS_GLOBAL_HOOK__ || rootKeys.some(k => k.startsWith("__reactContainer") || k.startsWith("__reactFiber") || k.startsWith("__reactProps")) || document.querySelector("[data-reactroot]")));
  addFw("nextjs", Boolean(w.__NEXT_DATA__ || w.__next_f || document.getElementById("__next") || document.querySelector("script[src*='/_next/']")));
  addFw("clerk", Boolean(w.Clerk || document.querySelector("[class*='cl-'], [data-clerk-component], script[src*='clerk']")));
  addFw("vue", Boolean(w.Vue || w.__VUE__ || w.__VUE_DEVTOOLS_GLOBAL_HOOK__ || rootKeys.some(k => k.startsWith("__vue")) || document.querySelector("[data-v-app]")));
  addFw("nuxt", Boolean(w.__NUXT__ || document.getElementById("__nuxt")));
  addFw("angular", Boolean(w.ng || w.getAllAngularRootElements || document.querySelector("[ng-version], [_nghost-], [_ngcontent-]")));
  addFw("svelte", Boolean(document.querySelector("[class*='svelte-']") || Object.keys(w).some(k => k.startsWith("__svelte"))));
  addFw("sveltekit", Boolean(w.__sveltekit_ || document.querySelector("[data-sveltekit-preload-data]")));
  addFw("solid", Boolean(w._$HY || w.Solid));
  addFw("qwik", Boolean(document.querySelector("[q\\:container], [q\\:base]")));
  addFw("astro", Boolean(document.querySelector("astro-island, astro-slot")));
  addFw("remix", Boolean(w.__remixContext || w.__remixManifest));
  addFw("react-router", Boolean(w.__reactRouterContext));
  addFw("ember", Boolean(w.Ember || document.querySelector(".ember-application")));
  addFw("lit", Boolean(w.litElementVersions || w.litHtmlVersions));
  addFw("stencil", Boolean(document.querySelector("[s-cr], .hydrated")));
  addFw("polymer", Boolean(w.Polymer));
  addFw("alpine", Boolean(w.Alpine || document.querySelector("[x-data]")));
  addFw("htmx", Boolean(w.htmx || document.querySelector("[hx-get], [hx-post]")));
  addFw("livewire", Boolean(w.Livewire || document.querySelector("[wire\\:id]")));
  addFw("turbo", Boolean(w.Turbo || document.querySelector("turbo-frame")));
  addFw("stimulus", Boolean(w.Stimulus || document.querySelector("[data-controller]")));
  addFw("preact", Boolean(w.__PREACT_DEVTOOLS__));
  addFw("inferno", Boolean(w.Inferno || document.querySelector("[data-inferno]")));
  addFw("mithril", Boolean(w.m && typeof w.m.mount === "function" && typeof w.m.redraw === "function"));
  addFw("backbone", Boolean(w.Backbone && w.Backbone.View));
  addFw("knockout", Boolean(w.ko && typeof w.ko.applyBindings === "function"));
  addFw("dojo", Boolean(w.dojo || w.dijit));
  addFw("marko", Boolean(w.$components || document.querySelector("[data-marko], [data-marko-key]")));
  addFw("blazor", Boolean(w.Blazor));
  addFw("flutter-web", Boolean(w._flutter || document.querySelector("flutter-view, flt-glass-pane")));
  addFw("auth0", Boolean(w.Auth0Lock || document.querySelector("[data-auth0], .auth0-lock-widget")));
  addFw("okta", Boolean(w.OktaSignIn || document.getElementById("okta-sign-in")));
  addFw("supabase-auth", Boolean(document.querySelector("[class*='supabase-auth']")));
  addFw("firebase-ui", Boolean(w.firebaseui || document.getElementById("firebaseui-auth-container")));
  addFw("stripe-elements", Boolean(w.Stripe || document.querySelector("iframe[name^='__privateStripeFrame']")));
  addFw("radix", Boolean(document.querySelector("[data-radix-popper-content-wrapper], [data-radix-collection-item]")));
  addFw("headlessui", Boolean(document.querySelector("[data-headlessui-state]")));
  addFw("mui", Boolean(document.querySelector("[class*='Mui']")));
  addFw("antd", Boolean(document.querySelector("[class*='ant-']")));
  addFw("chakra", Boolean(document.querySelector("[class*='chakra-']")));
  addFw("mantine", Boolean(document.querySelector("[class*='mantine-']")));
  addFw("prime", Boolean(document.querySelector("[class*='p-component']")));
  addFw("vuetify", Boolean(document.querySelector(".v-application")));
  addFw("shadcn", Boolean(document.querySelector("[data-slot]")));
"""


def build_inspect_flow_js(selector_expr: str | None) -> str:
    """Build <1ms synchronous JS probing frameworks, readiness, and flow signature."""
    target_lookup = selector_expr if selector_expr else "null"
    return (
        "(() => {"
        f"{_FRAMEWORK_DETECT_JS}"
        "  const deepActive = () => {"
        "    let a = document.activeElement;"
        "    while (a) {"
        "      const sr = a.shadowRootUnl || a.shadowRoot;"
        "      if (sr && sr.activeElement) { a = sr.activeElement; continue; }"
        "      break;"
        "    }"
        "    return a;"
        "  };"
        f"  let el = {target_lookup};"
        "  if (!el) el = deepActive();"
        "  if (el && el !== document.body && el !== document.documentElement) {"
        "    const tag = String(el.tagName || '').toLowerCase();"
        "    const type = String(el.getAttribute?.('type') || el.type || '').toLowerCase();"
        "    const wEl = el.wrappedJSObject || el;"
        "    const fwKeys = Object.keys(wEl).filter(k => k.startsWith('__react') || k.startsWith('__vue') || k.startsWith('__svelte') || k === '_valueTracker');"
        "    if (fwKeys.some(k => k.startsWith('__react')) && !fw.includes('react')) fw.push('react');"
        "    if (fwKeys.some(k => k.startsWith('__vue')) && !fw.includes('vue')) fw.push('vue');"
        "    const r = el.getBoundingClientRect ? el.getBoundingClientRect() : {width: 0, height: 0};"
        "    const cs = el instanceof Element ? getComputedStyle(el) : null;"
        "    const visible = Boolean(r.width > 0 && r.height > 0 && cs && cs.display !== 'none' && cs.visibility !== 'hidden');"
        "    const editable = Boolean(el.isContentEditable || tag === 'textarea' || (tag === 'input' && !['button','checkbox','file','hidden','image','radio','range','reset','submit'].includes(type)));"
        "    const active = deepActive();"
        "    const focused = active === el || document.activeElement === el;"
        "    const rootNode = el.getRootNode ? el.getRootNode() : document;"
        "    const inShadow = Boolean(rootNode && rootNode.host);"
        "    let supportsSelectionRange = false;"
        "    if (typeof el.setSelectionRange === 'function') {"
        "      try { const s = el.selectionStart; supportsSelectionRange = s !== undefined; } catch (_) {}"
        "    }"
        "    const val = el.isContentEditable ? String(el.textContent || '') : (el.value !== undefined && el.value !== null ? String(el.value) : null);"
        "    let wrappedValue = null;"
        "    try { if (wEl && wEl.value !== undefined && wEl.value !== null) wrappedValue = String(wEl.value); } catch (_) {}"
        "    let reactValue = null;"
        "    try {"
        "      const pk = fwKeys.find(k => k.startsWith('__reactProps'));"
        "      if (pk && wEl[pk] && wEl[pk].value !== undefined && wEl[pk].value !== null) reactValue = String(wEl[pk].value);"
        "    } catch (_) {}"
        "    const parentTag = el.parentElement ? el.parentElement.tagName.toLowerCase() : '';"
        "    const flowSig = [tag, type, el.getAttribute?.('name') || '', el.id || '', el.getAttribute?.('role') || '', parentTag, inShadow ? 'shadow' : 'light', fwKeys.length ? 'fw' : 'plain'].join('|');"
        "    return {"
        "      origin: location.origin, path: location.pathname, frameworks: fw, found: true,"
        "      tag, type, visible, editable, focused, inShadow, hasFrameworkProps: fwKeys.length > 0,"
        "      supportsSelectionRange, value: type === 'password' ? '[redacted]' : val,"
        "      wrappedValue: type === 'password' ? '[redacted]' : wrappedValue,"
        "      reactValue: type === 'password' ? '[redacted]' : reactValue,"
        "      flowSig"
        "    };"
        "  }"
        "  return {origin: location.origin, path: location.pathname, frameworks: fw, found: false, flowSig: 'missing'};"
        "})()"
    )


def export_full_ast_js() -> str:
    """Export bounded interactive + structural DOM AST across light and shadow DOM."""
    return (
        "(() => {"
        "  const interactive = [];"
        "  const forms = [];"
        "  const iframes = [];"
        "  const stack = [document.documentElement || document.body];"
        "  let totalNodes = 0;"
        "  let shadowRoots = 0;"
        "  while (stack.length && totalNodes < 3000) {"
        "    const node = stack.pop();"
        "    if (!node || node.nodeType !== 1) continue;"
        "    totalNodes++;"
        "    const tag = node.tagName.toLowerCase();"
        "    const role = node.getAttribute('role') || '';"
        "    if (tag === 'form' && forms.length < 20) {"
        "      const fields = Array.from(node.querySelectorAll('input,textarea,select')).slice(0, 20).map(f => f.getAttribute('name') || f.id || f.tagName.toLowerCase());"
        "      forms.push({id: node.id || '', action: node.getAttribute('action') || '', fields});"
        "    }"
        "    if (tag === 'iframe' && iframes.length < 20) {"
        "      iframes.push({src: (node.getAttribute('src') || '').slice(0, 200), name: node.getAttribute('name') || '', id: node.id || ''});"
        "    }"
        "    const isInteractive = ['input','textarea','select','button','a'].includes(tag) || node.isContentEditable || ['button','textbox','combobox','link','checkbox','radio'].includes(role);"
        "    if (isInteractive && interactive.length < 150) {"
        "      const w = node.wrappedJSObject || node;"
        "      const fwKeys = Object.keys(w).filter(k => k.startsWith('__react') || k.startsWith('__vue') || k.startsWith('__svelte'));"
        "      const r = node.getBoundingClientRect();"
        "      const rootNode = node.getRootNode ? node.getRootNode() : document;"
        "      interactive.push({"
        "        tag, type: node.getAttribute('type') || '', name: node.getAttribute('name') || '',"
        "        id: node.id || '', role, ariaLabel: node.getAttribute('aria-label') || '',"
        "        placeholder: node.getAttribute('placeholder') || '',"
        "        testId: node.getAttribute('data-testid') || '',"
        "        href: tag === 'a' ? (node.getAttribute('href') || '').slice(0, 160) : '',"
        "        parentTag: node.parentElement ? node.parentElement.tagName.toLowerCase() : '',"
        "        inShadow: Boolean(rootNode && rootNode.host),"
        "        visible: r.width > 0 && r.height > 0, fwBound: fwKeys.length > 0"
        "      });"
        "    }"
        "    const sr = node.shadowRootUnl || node.shadowRoot;"
        "    if (sr) { shadowRoots++; const sc = sr.children; for (let i = sc.length - 1; i >= 0; i--) stack.push(sc[i]); }"
        "    const ch = node.children;"
        "    for (let i = ch.length - 1; i >= 0; i--) stack.push(ch[i]);"
        "  }"
        "  return {totalNodes, shadowRoots, formsCount: forms.length, forms, iframesCount: iframes.length, iframes, interactiveCount: interactive.length, interactive};"
        "})()"
    )


def export_delta_subtree_js(selector_expr: str | None) -> str:
    """Export only the local form/container subtree around a changed flow."""
    target = selector_expr if selector_expr else "document.activeElement"
    return (
        "(() => {"
        f"  const el = {target};"
        "  if (!el) return {found: false, nodes: []};"
        "  const container = el.closest?.('form, [role=\"dialog\"], main, section') || el.parentElement || el;"
        "  const nodes = [];"
        "  const walk = container.querySelectorAll ? container.querySelectorAll('input,textarea,select,button,[role],[contenteditable]') : [];"
        "  for (const n of Array.from(walk).slice(0, 40)) {"
        "    nodes.push({tag: n.tagName.toLowerCase(), type: n.getAttribute('type') || '', name: n.getAttribute('name') || '', id: n.id || '', role: n.getAttribute('role') || ''});"
        "  }"
        "  return {found: true, containerTag: container.tagName?.toLowerCase() || '', nodeCount: nodes.length, nodes};"
        "})()"
    )


def observe_reaction_js(phase: str, selector_expr: str | None) -> str:
    """Arm or collect a lightweight runtime DOM/focus reaction probe during real typing."""
    sym = "Symbol.for('kahin.flowReactionProbe')"
    if phase == "arm":
        target = selector_expr if selector_expr else "document.activeElement"
        return (
            "(() => {"
            f"  const prev = window[{sym}]; if (prev && prev.obs) {{ try {{ prev.obs.disconnect(); }} catch (_) {{}} }}"
            f"  const el = {target};"
            "  const state = {target: el, remounted: false, blurred: false, mutations: 0, obs: null, onBlur: null};"
            "  if (el && el.addEventListener) {"
            "    state.onBlur = () => { state.blurred = true; };"
            "    el.addEventListener('blur', state.onBlur, {once: true});"
            "  }"
            "  const root = (el && el.parentElement) || document.body || document.documentElement;"
            "  if (root && typeof MutationObserver === 'function') {"
            "    state.obs = new MutationObserver((recs) => {"
            "      state.mutations += recs.length;"
            "      if (state.target && !state.target.isConnected) state.remounted = true;"
            "    });"
            "    state.obs.observe(root, {childList: true, subtree: true});"
            "  }"
            f"  window[{sym}] = state;"
            "  return true;"
            "})()"
        )
    return (
        "(() => {"
        f"  const st = window[{sym}];"
        "  if (!st) return {remountsOnKey: false, dropsFocusOnKey: false, mutations: 0};"
        "  try { st.obs && st.obs.disconnect(); } catch (_) {}"
        "  const remounts = Boolean(st.remounted || (st.target && !st.target.isConnected));"
        "  const drops = Boolean(st.blurred);"
        "  const muts = st.mutations || 0;"
        f"  delete window[{sym}];"
        "  return {remountsOnKey: remounts, dropsFocusOnKey: drops, mutations: muts};"
        "})()"
    )


def summarize_ax_tree(raw_tree: dict[str, Any] | None) -> dict[str, Any]:
    """Summarize interactive nodes from Juggler's ``Accessibility.getFullAXTree``."""
    if not isinstance(raw_tree, dict):
        return {"totalNodes": 0, "interactive": []}
    total = 0
    interactive: list[dict[str, Any]] = []
    stack: list[dict[str, Any]] = [raw_tree]
    interesting = {"textbox", "searchbox", "combobox", "pushbutton", "button", "link", "checkbox", "radio", "menuitem"}
    while stack:
        node = stack.pop()
        total += 1
        role = str(node.get("role") or "")
        if (role in interesting or node.get("editable")) and len(interactive) < 120:
            entry: dict[str, Any] = {"role": role, "name": str(node.get("name") or "")[:120]}
            if node.get("editable"):
                entry["editable"] = True
            if node.get("focused"):
                entry["focused"] = True
            if node.get("disabled"):
                entry["disabled"] = True
            interactive.append(entry)
        for child in reversed(node.get("children") or []):
            if isinstance(child, dict):
                stack.append(child)
    return {"totalNodes": total, "interactive": interactive}


_AX_ROLE_TO_LOCATOR: dict[str, str] = {
    "entry": "textbox",
    "pushbutton": "button",
    "link": "link",
    "combobox": "combobox",
    "checkbox": "checkbox",
    "radio": "radio",
    "textbox": "textbox",
    "button": "button",
}


def lookup_stored_flow(
    engine: Any,
    fate: FateDB,
    action_kind: str,
    selector: str | None,
) -> tuple[str, str, dict[str, Any] | None]:
    """Zero-roundtrip in-memory FateDB lookup from the active Mirage target URL."""
    from urllib.parse import urlsplit  # noqa: PLC0415

    target_infos = getattr(engine, "_target_infos", None) or {}
    cur_target = getattr(engine, "_current_target", None) or ""
    url = str((target_infos.get(cur_target) or {}).get("url") or "")
    if not url:
        return "", "/", None
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""
    path = parts.path or "/"
    if not origin:
        return "", "/", None
    return origin, path, fate.get_flow(origin, path, f"{action_kind}:{selector or 'active'}")


def fallback_role_selector(flow: dict[str, Any] | None) -> str | None:
    """Derive a ``role=<axRole> "<axName>"`` fallback selector from learned AX metadata."""
    if not isinstance(flow, dict):
        return None
    ax_role = str(flow.get("axRole") or "").strip().lower()
    ax_name = str(flow.get("axName") or "").strip().replace('"', '\\"')
    mapped = _AX_ROLE_TO_LOCATOR.get(ax_role)
    if mapped and ax_name:
        return f'role={mapped} "{ax_name}"'
    return None


def _derive_flow_strategy(
    probe: dict[str, Any],
    ax_summary: dict[str, Any],
    action_kind: str,
) -> dict[str, Any]:
    """Derive exact 1:1 execution strategy from live DOM + AX evidence."""
    fw_props = bool(probe.get("hasFrameworkProps"))
    val = probe.get("value")
    w_val = probe.get("wrappedValue")
    r_val = probe.get("reactValue")

    value_read_mode = "dom_value"
    if r_val not in (None, "") and val in (None, ""):
        value_read_mode = "react_props"
    elif w_val not in (None, "") and val in (None, ""):
        value_read_mode = "xray_value"

    input_mode = "insert_text" if action_kind == "type" else "key_dispatch"
    if fw_props and action_kind in ("key_text", "key_press"):
        input_mode = "key_dispatch"

    ax_match = next(
        (item for item in (ax_summary.get("interactive") or []) if item.get("focused") or item.get("editable")),
        None,
    )
    return {
        "flowSig": str(probe.get("flowSig") or ""),
        "inputMode": input_mode,
        "valueReadMode": value_read_mode,
        "focusBehavior": {
            "supportsSelectionRange": bool(probe.get("supportsSelectionRange", True)),
            "hasFrameworkProps": fw_props,
            "remountsOnKey": False,
            "dropsFocusOnKey": False,
            "needsOverlayClear": False,
        },
        "axRole": ax_match.get("role") if isinstance(ax_match, dict) else None,
        "axName": ax_match.get("name") if isinstance(ax_match, dict) else None,
    }


def _static_probe_ok(probe: dict[str, Any], action_kind: str) -> bool:
    """Fast 1ms static readiness check; returns False when dynamic handling is needed."""
    if not probe.get("found"):
        return False
    if probe.get("inShadow") or probe.get("hasFrameworkProps"):
        return False
    if action_kind in ("type", "key_text") and not probe.get("editable"):
        return False
    if probe.get("wrappedValue") != probe.get("value"):
        return False
    return True


async def _eval_js(engine: Any, session_id: str, frame_id: str | None, expression: str) -> Any:
    params: dict[str, Any] = {"expression": expression, "returnByValue": True}
    if frame_id is not None:
        ctx_id = engine.resolve_context(frame_id, session_id=session_id)
        if ctx_id is not None:
            params["executionContextId"] = ctx_id
    res = await engine.call("Runtime.evaluate", params, session_id=session_id)
    return ((res.get("result") or {}).get("value")) if isinstance(res, dict) else None


def _build_hydration_probe_js() -> str:
    """Build <1ms JS returning framework + hydration telemetry for the current page."""
    return (
        "(() => {"
        f"{_FRAMEWORK_DETECT_JS}"
        "  let interactiveCount = 0;"
        "  for (const el of document.querySelectorAll(\"input:not([type='hidden']), textarea, select, button, a[href], [role='button'], [role='textbox'], [contenteditable='true']\")) {"
        "    const r = el.getBoundingClientRect();"
        "    const cs = getComputedStyle(el);"
        "    if (r.width > 0 && r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden') interactiveCount++;"
        "  }"
        "  const clerkScript = Boolean(document.querySelector(\"script[src*='clerk']\"));"
        "  const clerkPending = Boolean((w.Clerk && w.Clerk.loaded === false) || (clerkScript && !w.Clerk && interactiveCount === 0));"
        "  const busy = Boolean(document.querySelector(\"[aria-busy='true'], [role='progressbar'], [data-loading='true']\"));"
        "  const resources = performance.getEntriesByType('resource').length;"
        "  const domNodes = document.getElementsByTagName('*').length;"
        "  return {frameworks: fw, clerkPending, busy, resources, domNodes, interactiveCount, url: location.href, title: document.title};"
        "})()"
    )


async def _probe_hydration_once(
    engine: Any,
    session_id: str,
    frame_id: str | None,
    probe_js: str,
) -> dict[str, Any] | None:
    """Run one safe <1ms hydration probe."""
    try:
        res = await _eval_js(engine, session_id, frame_id, probe_js)
        return res if isinstance(res, dict) else None
    except Exception:  # noqa: BLE001
        return None


def _is_hydration_settled(last: dict[str, Any], was_empty: bool, quiet_for: float) -> bool:
    """Return True when dynamic framework hydration/mounting has settled."""
    ic = int(last.get("interactiveCount") or 0)
    pending = bool(last.get("clerkPending") or last.get("busy"))
    if pending:
        return False
    if ic > 0:
        return True
    return quiet_for >= 0.8


async def wait_for_dynamic_hydration(
    engine: Any,
    session_id: str,
    frame_id: str | None,
    *,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Probe frameworks in <1ms; exit immediately if hydrated, else settle."""
    import asyncio  # noqa: PLC0415

    probe_js = _build_hydration_probe_js()
    loop = asyncio.get_running_loop()
    start = loop.time()
    first = await _probe_hydration_once(engine, session_id, frame_id, probe_js)

    if not first or not first.get("frameworks"):
        return {
            "frameworks": [],
            "hydrated": True,
            "waitedMs": 0,
            "url": first.get("url") if isinstance(first, dict) else None,
            "title": first.get("title") if isinstance(first, dict) else None,
        }

    first_ic = int(first.get("interactiveCount") or 0)
    if _is_hydration_settled(first, first_ic == 0, 0.0):
        return {
            "frameworks": list(first.get("frameworks") or []),
            "hydrated": True,
            "waitedMs": 0,
            "url": first.get("url"),
            "title": first.get("title"),
        }

    was_empty = first_ic == 0
    deadline = start + min(max(0.5, float(timeout)), 10.0 if was_empty else 4.0)
    prev_sig = (first.get("resources"), first.get("domNodes"))
    quiet_since = loop.time()
    last = first
    settled = False

    while True:
        if _is_hydration_settled(last, was_empty, loop.time() - quiet_since):
            if was_empty and int(last.get("interactiveCount") or 0) > 0:
                await asyncio.sleep(0.15)
                fresh = await _probe_hydration_once(engine, session_id, frame_id, probe_js)
                if fresh:
                    last = fresh
            settled = True
            break
        if loop.time() >= deadline:
            break
        await asyncio.sleep(0.15)
        cur = await _probe_hydration_once(engine, session_id, frame_id, probe_js)
        if not cur:
            quiet_since = loop.time()
            continue
        last = cur
        sig = (cur.get("resources"), cur.get("domNodes"))
        if sig != prev_sig or cur.get("clerkPending") or cur.get("busy"):
            prev_sig = sig
            quiet_since = loop.time()

    return {
        "frameworks": list(last.get("frameworks") or first.get("frameworks") or []),
        "hydrated": settled,
        "waitedMs": int((loop.time() - start) * 1000),
        "url": last.get("url"),
        "title": last.get("title"),
    }


async def learn_site_full(
    engine: Any,
    session_id: str,
    frame_id: str | None,
    *,
    origin: str,
    path: str,
    frameworks: list[str],
    flow_key: str,
    probe: dict[str, Any],
    action_kind: str,
    fate: FateDB,
) -> dict[str, Any]:
    """Export full DOM AST + Accessibility tree and persist site + flow memory."""
    ast_raw = await _eval_js(engine, session_id, frame_id, export_full_ast_js())
    ast_summary = ast_raw if isinstance(ast_raw, dict) else {"totalNodes": 0, "interactive": []}
    try:
        ax_res = await engine.call("Accessibility.getFullAXTree", {}, session_id=session_id)
        ax_summary = summarize_ax_tree(ax_res.get("tree") if isinstance(ax_res, dict) else None)
    except Exception:  # noqa: BLE001 - AX is supplementary; DOM AST remains authoritative
        ax_summary = {"totalNodes": 0, "interactive": []}
    flow_entry = _derive_flow_strategy(probe, ax_summary, action_kind)
    return fate.save_site_learning(
        origin, path,
        frameworks=frameworks,
        ast_summary=ast_summary,
        ax_summary=ax_summary,
        flow_key=flow_key,
        flow_entry=flow_entry,
    )


async def learn_flow_delta(
    engine: Any,
    session_id: str,
    frame_id: str | None,
    *,
    origin: str,
    path: str,
    flow_key: str,
    selector_expr: str | None,
    probe: dict[str, Any],
    action_kind: str,
    fate: FateDB,
) -> dict[str, Any]:
    """Re-learn only the changed flow's local subtree (never re-export full AST)."""
    delta_raw = await _eval_js(engine, session_id, frame_id, export_delta_subtree_js(selector_expr))
    ax_summary = {"totalNodes": 0, "interactive": []}
    flow_entry = _derive_flow_strategy(probe, ax_summary, action_kind)
    if isinstance(delta_raw, dict):
        flow_entry["deltaContainer"] = delta_raw.get("containerTag")
        flow_entry["deltaNodeCount"] = delta_raw.get("nodeCount")
    return fate.update_flow(origin, path, flow_key, flow_entry)


def _lookup_or_replay_flow(
    fate: FateDB,
    origin: str,
    path: str,
    flow_key: str,
    flow_sig: str,
    frameworks: list[str],
    probe: dict[str, Any],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    """Return ``(site, stored, replay_result)`` from persistent FateDB."""
    site = fate.get_site(origin, path)
    if site is not None and int(((site.get("astSummary") or {}).get("interactiveCount")) or 0) == 0:
        site = None
    stored = fate.get_flow(origin, path, flow_key) if site is not None else None
    if stored is not None and not flow_changed(stored, flow_sig):
        return site, stored, {
            "mode": "replay",
            "frameworks": frameworks,
            "origin": origin,
            "path": path,
            "flowKey": flow_key,
            "flow": stored,
            "probe": probe,
        }
    return site, stored, None


async def resolve_dynamic_flow(
    engine: Any,
    session_id: str,
    frame_id: str | None,
    *,
    selector: str | None,
    selector_expr: str | None,
    action_kind: str,
    fate: FateDB,
) -> dict[str, Any]:
    """Autonomous <1ms static probe -> dynamic AST/AX learn -> 1:1 replay / delta."""
    probe = await _eval_js(engine, session_id, frame_id, build_inspect_flow_js(selector_expr))
    if not isinstance(probe, dict):
        return {"mode": "static", "frameworks": [], "probe": {}}
    frameworks = list(probe.get("frameworks") or [])
    if not frameworks:
        return {"mode": "static", "frameworks": [], "probe": probe}

    origin = str(probe.get("origin") or "")
    path = str(probe.get("path") or "/")
    flow_key = f"{action_kind}:{selector or 'active'}"
    flow_sig = str(probe.get("flowSig") or "")
    if not probe.get("found") or flow_sig == "missing":
        return {"mode": "missing", "frameworks": frameworks, "origin": origin, "path": path, "flowKey": flow_key, "flow": None, "probe": probe}

    site, stored, replay = _lookup_or_replay_flow(fate, origin, path, flow_key, flow_sig, frameworks, probe)
    if replay is not None:
        return replay
    if site is not None:
        mode = "delta" if (stored is not None and flow_changed(stored, flow_sig)) else "learned_delta"
        updated = await learn_flow_delta(
            engine, session_id, frame_id,
            origin=origin, path=path, flow_key=flow_key,
            selector_expr=selector_expr, probe=probe, action_kind=action_kind, fate=fate,
        )
        return {"mode": mode, "frameworks": frameworks, "origin": origin, "path": path, "flowKey": flow_key, "flow": updated, "probe": probe}

    if _static_probe_ok(probe, action_kind):
        return {"mode": "static_ok", "frameworks": frameworks, "origin": origin, "path": path, "flowKey": flow_key, "flow": None, "probe": probe}

    entry = await learn_site_full(
        engine, session_id, frame_id,
        origin=origin, path=path, frameworks=frameworks, flow_key=flow_key,
        probe=probe, action_kind=action_kind, fate=fate,
    )
    return {"mode": "learned_full", "frameworks": frameworks, "origin": origin, "path": path, "flowKey": flow_key, "flow": entry, "probe": probe}
