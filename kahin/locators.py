"""locators.py — Kahin selector/locator engine.

Playwright-style locator strings resolved to plain page JavaScript. The
engine produces ONLY page-side expressions (querySelector / XPathResult /
text-role scans / open+closed shadow-root traversal) — no CDP calls, no
Juggler protocol additions, nothing injectable by a page's anti-bot script
beyond what Runtime.evaluate already exposes.

Supported engines:

    css=#submit        CSS selector (default when no prefix is present),
                       including Playwright pseudo-selectors ``:has-text("...")``,
                       ``:text("...")``, ``:text-is("...")``, and ``:visible``
    text=Save          first element whose normalized text/value equals "Save"
    text^=Save         substring match (whitespace-normalized)
    role=button        first element with that role (explicit role attr or
                       implicit tag role); a name filter is appended as
                       role=button "Go"
    xpath=//button[1]  XPath via document.evaluate (bare ``//...`` auto-detected)
    nth=2              0-based index over the matches of the previous segment
                       (only valid as the LAST segment of selector_js)

Friendly shorthands are auto-translated to CSS:
    id=foo             -> [id="foo"]
    name=foo           -> [name="foo"]
    testid=foo         -> [data-testid="foo"]
    data-testid=foo    -> [data-testid="foo"]
    placeholder=foo    -> [placeholder="foo"]

Chaining with ``>>`` resolves each segment inside the previous match.
"""

from __future__ import annotations

from dataclasses import dataclass

import orjson


@dataclass(frozen=True)
class ParsedLocator:
    engine: str  # css | text | role | xpath | index
    value: str
    exact: bool = False


def _q(value: str) -> str:
    """Python string -> JS string literal (quotes/unicode safe)."""
    return orjson.dumps(value).decode()


def _js_literal(value: object) -> str:
    """Python value -> JS literal (bool/number/string)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return orjson.dumps(value).decode()


# Shared page-side visibility predicate exported for actionability, dom_stream,
# page_state, and pilot tools. Checks layout box, computed display/visibility/
# opacity, aria-hidden/inert ancestors, and ancestor overflow:hidden|clip bounds.
VISIBLE_CHECK_JS = r"""
function isTrulyVisible(el) {
  if (!el || el.nodeType !== 1 || typeof el.getBoundingClientRect !== "function") return false;
  if (!el.isConnected) return false;
  const rect = el.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return false;
  const doc = el.ownerDocument || document;
  const win = doc.defaultView || window;
  const cs = win.getComputedStyle(el);
  if (!cs || cs.display === "none" || cs.visibility === "hidden" || cs.visibility === "collapse") return false;
  if (parseFloat(cs.opacity || "1") <= 0) return false;
  if (el.getAttribute && (el.getAttribute("aria-hidden") === "true" || el.hasAttribute("inert"))) return false;
  let isFixed = cs.position === "fixed";
  let cur = el.parentElement || (el.getRootNode && el.getRootNode().host) || null;
  let depth = 0;
  while (cur && cur.nodeType === 1 && depth < 64) {
    depth++;
    if (cur.getAttribute && (cur.getAttribute("aria-hidden") === "true" || cur.hasAttribute("inert"))) return false;
    const pcs = win.getComputedStyle(cur);
    if (!pcs || pcs.display === "none" || parseFloat(pcs.opacity || "1") <= 0) return false;
    const createsFixedCb =
      pcs.transform !== "none" ||
      pcs.filter !== "none" ||
      pcs.perspective !== "none" ||
      (pcs.backdropFilter && pcs.backdropFilter !== "none") ||
      (pcs.contain && /\b(?:layout|paint|strict|content)\b/.test(pcs.contain));
    if (!isFixed || createsFixedCb) {
      const ov = pcs.overflow || "";
      const ox = pcs.overflowX || ov;
      const oy = pcs.overflowY || ov;
      const clipX = ox === "hidden" || ox === "clip" || ov === "hidden" || ov === "clip";
      const clipY = oy === "hidden" || oy === "clip" || ov === "hidden" || ov === "clip";
      if (clipX || clipY) {
        const pr = cur.getBoundingClientRect();
        if (clipX && (pr.width <= 1 || rect.right <= pr.left + 1 || rect.left >= pr.right - 1)) return false;
        if (clipY && (pr.height <= 1 || rect.bottom <= pr.top + 1 || rect.top >= pr.bottom - 1)) return false;
      }
    }
    if (createsFixedCb || pcs.position === "fixed") {
      isFixed = pcs.position === "fixed";
    }
    cur = cur.parentElement || (cur.getRootNode && cur.getRootNode().host) || null;
  }
  return true;
}
const __kahinIsTrulyVisible = isTrulyVisible;
""".strip()


def _split_chain_outside_quotes(selector: str) -> list[str]:
    """Split locator on ``>>`` while ignoring ``>>`` inside quotes/brackets."""
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    bracket_depth = 0
    paren_depth = 0
    i = 0
    n = len(selector)
    while i < n:
        ch = selector[i]
        if quote is not None:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(selector[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == "[":
            bracket_depth += 1
        elif ch == "]" and bracket_depth > 0:
            bracket_depth -= 1
        elif ch == "(":
            paren_depth += 1
        elif ch == ")" and paren_depth > 0:
            paren_depth -= 1
        elif ch == ">" and i + 1 < n and selector[i + 1] == ">" and bracket_depth == 0 and paren_depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            i += 2
            continue
        buf.append(ch)
        i += 1
    parts.append("".join(buf).strip())
    return parts


def parse_locator(selector: str) -> list[ParsedLocator]:
    """Split a locator string into its engine segments."""
    parts = _split_chain_outside_quotes(selector or "")
    result: list[ParsedLocator] = []
    for part in parts:
        if not part:
            continue
        lower = part.lower()
        if lower.startswith("css="):
            result.append(ParsedLocator("css", part[4:].strip()))
        elif lower.startswith("text^="):
            result.append(ParsedLocator("text", part[6:].strip(), exact=False))
        elif lower.startswith("text="):
            result.append(ParsedLocator("text", part[5:].strip(), exact=True))
        elif lower.startswith("role="):
            result.append(ParsedLocator("role", part[5:].strip()))
        elif lower.startswith("xpath="):
            result.append(ParsedLocator("xpath", part[6:].strip()))
        elif lower.startswith("id="):
            val = part[3:].strip()
            result.append(ParsedLocator("css", f"[id={_q(val)}]"))
        elif lower.startswith("name="):
            val = part[5:].strip()
            result.append(ParsedLocator("css", f"[name={_q(val)}]"))
        elif lower.startswith("testid="):
            val = part[7:].strip()
            result.append(ParsedLocator("css", f"[data-testid={_q(val)}]"))
        elif lower.startswith("data-testid="):
            val = part[12:].strip()
            result.append(ParsedLocator("css", f"[data-testid={_q(val)}]"))
        elif lower.startswith("placeholder="):
            val = part[12:].strip()
            result.append(ParsedLocator("css", f"[placeholder={_q(val)}]"))
        elif lower.startswith("nth="):
            index = part[4:].strip()
            if not index.isdigit():
                raise ValueError(f"invalid nth index: {part!r}")
            result.append(ParsedLocator("index", index))
        elif part.startswith("//") or part.startswith("(//"):
            result.append(ParsedLocator("xpath", part))
        else:
            result.append(ParsedLocator("css", part))
    if not result:
        raise ValueError("empty selector")
    return result


def _split_css_branches(selector: str) -> list[str]:
    """Split a CSS selector list on top-level commas outside quotes/brackets."""
    branches: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    bracket_depth = 0
    paren_depth = 0
    i = 0
    n = len(selector)
    while i < n:
        ch = selector[i]
        if quote is not None:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(selector[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == "[":
            bracket_depth += 1
        elif ch == "]" and bracket_depth > 0:
            bracket_depth -= 1
        elif ch == "(":
            paren_depth += 1
        elif ch == ")" and paren_depth > 0:
            paren_depth -= 1
        elif ch == "," and bracket_depth == 0 and paren_depth == 0:
            piece = "".join(buf).strip()
            if piece:
                branches.append(piece)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    piece = "".join(buf).strip()
    if piece:
        branches.append(piece)
    return branches


def _unquote_pseudo_arg(raw: str) -> str:
    """Decode an argument inside ``:has-text(...)`` / ``:text(...)`` / ``:text-is(...)``."""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        inner = s[1:-1]
        out: list[str] = []
        i = 0
        while i < len(inner):
            ch = inner[i]
            if ch == "\\" and i + 1 < len(inner):
                nxt = inner[i + 1]
                if nxt == "n":
                    out.append("\n")
                elif nxt == "t":
                    out.append("\t")
                elif nxt == "r":
                    out.append("\r")
                else:
                    out.append(nxt)
                i += 2
                continue
            out.append(ch)
            i += 1
        return "".join(out)
    return s


def _extract_css_pseudos(branch: str) -> tuple[str, list[tuple[str, str]], bool]:
    """Strip Playwright pseudo-selectors from one CSS selector branch.

    Returns ``(base_css, filters, implicit_star)`` where each filter is
    ``(kind, arg)`` with ``kind`` in ``{"has-text", "text", "text-is", "visible"}``.
    """
    filters: list[tuple[str, str]] = []
    out: list[str] = []
    quote: str | None = None
    bracket_depth = 0
    paren_depth = 0
    i = 0
    n = len(branch)
    implicit_star = False

    def _needs_star_prefix() -> bool:
        prev = "".join(out).rstrip()
        return not prev or prev[-1] in (" ", "\t", ">", "+", "~")

    while i < n:
        ch = branch[i]
        if quote is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(branch[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "[":
            bracket_depth += 1
            out.append(ch)
            i += 1
            continue
        if ch == "]" and bracket_depth > 0:
            bracket_depth -= 1
            out.append(ch)
            i += 1
            continue
        if ch == "(":
            paren_depth += 1
            out.append(ch)
            i += 1
            continue
        if ch == ")" and paren_depth > 0:
            paren_depth -= 1
            out.append(ch)
            i += 1
            continue

        if ch == ":" and bracket_depth == 0 and paren_depth == 0:
            rest = branch[i:]
            lower_rest = rest.lower()
            matched_fn: str | None = None
            for fn_name in (":has-text(", ":text-is(", ":text("):
                if lower_rest.startswith(fn_name):
                    matched_fn = fn_name[1:-1]
                    break
            if matched_fn is not None:
                start_arg = i + len(matched_fn) + 2  # after `:<name>(`
                j = start_arg
                arg_quote: str | None = None
                depth = 1
                while j < n and depth > 0:
                    c = branch[j]
                    if arg_quote is not None:
                        if c == "\\" and j + 1 < n:
                            j += 2
                            continue
                        if c == arg_quote:
                            arg_quote = None
                        j += 1
                        continue
                    if c in ("'", '"'):
                        arg_quote = c
                        j += 1
                        continue
                    if c == "(":
                        depth += 1
                    elif c == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                if depth == 0:
                    raw_arg = branch[start_arg:j]
                    if _needs_star_prefix():
                        out.append("*")
                        implicit_star = True
                    filters.append((matched_fn, _unquote_pseudo_arg(raw_arg)))
                    i = j + 1
                    continue

            if lower_rest.startswith(":visible"):
                after_idx = i + len(":visible")
                if after_idx >= n or not (branch[after_idx].isalnum() or branch[after_idx] in ("-", "_")):
                    if _needs_star_prefix():
                        out.append("*")
                        implicit_star = True
                    filters.append(("visible", ""))
                    i = after_idx
                    continue

        out.append(ch)
        i += 1

    base_css = "".join(out).strip()
    if not base_css:
        base_css = "*"
        implicit_star = True
    return base_css, filters, implicit_star


_CSS_MATCH_HELPERS_JS = f"""
{VISIBLE_CHECK_JS}
function __kahinElementText(el) {{
  if (!el) return "";
  const tag = el.tagName ? el.tagName.toUpperCase() : "";
  if (tag === "INPUT") {{
    const t = String(el.type || "").toLowerCase();
    if (t === "submit" || t === "button" || t === "reset") {{
      return String(el.value || "").replace(/\\s+/g, " ").trim();
    }}
  }}
  return String(el.innerText || el.textContent || "").replace(/\\s+/g, " ").trim();
}}
function __kahinMatchFilters(el, filters) {{
  for (let i = 0; i < filters.length; i++) {{
    const f = filters[i];
    if (f.kind === "visible") {{
      if (!__kahinIsTrulyVisible(el)) return false;
    }} else if (f.kind === "has-text" || f.kind === "text") {{
      if (!__kahinElementText(el).toLowerCase().includes(f.lower)) return false;
    }} else if (f.kind === "text-is") {{
      if (__kahinElementText(el) !== f.value) return false;
    }}
  }}
  return true;
}}
""".strip()

_IMPLICIT_ROLES_JS = """
function __kahinRole(el) {
  const explicit = el.getAttribute && el.getAttribute("role");
  if (explicit) return explicit;
  const tag = el.tagName ? el.tagName.toLowerCase() : "";
  if (tag === "a" && el.hasAttribute("href")) return "link";
  if (tag === "button" || tag === "summary") return "button";
  if (tag === "textarea") return "textbox";
  if (tag === "select") return "combobox";
  if (tag === "img") return "img";
  if (tag === "h1" || tag === "h2" || tag === "h3" || tag === "h4" || tag === "h5" || tag === "h6") return "heading";
  if (tag === "input") {
    const t = (el.getAttribute("type") || "text").toLowerCase();
    if (t === "checkbox") return "checkbox";
    if (t === "radio") return "radio";
    if (t === "button" || t === "submit" || t === "reset") return "button";
    return "textbox";
  }
  if (el.isContentEditable) return "textbox";
  return null;
}
function __kahinName(el) {
  const aria = el.getAttribute && el.getAttribute("aria-label");
  if (aria && aria.trim()) return aria.trim();
  const lb = el.getAttribute && el.getAttribute("aria-labelledby");
  if (lb) {
    const parts = lb.split(/\\s+/).map((id) => document.getElementById(id))
      .filter(Boolean).map((n) => (n.innerText || n.textContent || "").trim()).filter(Boolean);
    if (parts.length) return parts.join(" ");
  }
  if (el.labels && el.labels.length) {
    const text = Array.from(el.labels).map((n) => (n.innerText || n.textContent || "").trim()).filter(Boolean).join(" ");
    if (text) return text;
  }
  const t = el.getAttribute && el.getAttribute("title");
  if (t && t.trim()) return t.trim();
  const alt = el.getAttribute && el.getAttribute("alt");
  if (alt && alt.trim()) return alt.trim();
  const ph = el.getAttribute && el.getAttribute("placeholder");
  if (ph && ph.trim()) return ph.trim();
  return (el.innerText || el.textContent || "").replace(/\\s+/g, " ").trim();
}
"""


def _build_css_branch_payload(selector: str) -> list[dict[str, object]]:
    branches = _split_css_branches(selector)
    if not branches:
        branches = [selector]
    payload: list[dict[str, object]] = []
    for branch in branches:
        base_css, raw_filters, implicit_star = _extract_css_pseudos(branch)
        filters = [
            {"kind": kind, "value": arg, "lower": arg.lower()}
            for kind, arg in raw_filters
        ]
        explicit_visible = any(kind == "visible" for kind, _ in raw_filters)
        payload.append({
            "base": base_css,
            "filters": filters,
            "explicitVisible": explicit_visible,
            "implicitStar": implicit_star,
        })
    return payload


_CSS_FIRST_JS = """
(() => {
  const scope = ${SCOPE};
  if (!scope || typeof scope.querySelectorAll !== "function") return null;
  ${HELPERS}
  const branches = ${BRANCHES};
  const collectInRoot = (rootNode, sel, filters, out, seen) => {
    try {
      for (const el of rootNode.querySelectorAll(sel)) {
        if (seen.has(el)) continue;
        if (filters.length && !__kahinMatchFilters(el, filters)) continue;
        seen.add(el);
        out.push(el);
      }
    } catch (_) {}
  };
  const pickFromMatches = (matches, explicitVisible, implicitStar) => {
    if (!matches.length) return null;
    if (implicitStar && matches.length > 1) {
      const nonRoot = matches.filter((el) => {
        const t = el.tagName ? el.tagName.toUpperCase() : "";
        return t !== "HTML" && t !== "BODY";
      });
      if (nonRoot.length) matches = nonRoot;
      const visLeaf = matches.filter((el) =>
        __kahinIsTrulyVisible(el) && !matches.some((other) => other !== el && el.contains(other) && __kahinIsTrulyVisible(other))
      );
      if (visLeaf.length) return visLeaf[0];
    }
    for (const el of matches) {
      if (__kahinIsTrulyVisible(el)) return el;
    }
    return explicitVisible ? null : matches[0];
  };
  let fallback = null;
  const anyExplicitVisible = branches.some((b) => b.explicitVisible);
  for (const b of branches) {
    const directMatches = [];
    const seen = new Set();
    collectInRoot(scope, b.base, b.filters, directMatches, seen);
    const chosen = pickFromMatches(directMatches, b.explicitVisible, b.implicitStar);
    if (chosen && __kahinIsTrulyVisible(chosen)) return chosen;
    if (!fallback && chosen && !b.explicitVisible) fallback = chosen;
  }
  const root = scope === document ? (document.documentElement || document.body) : scope;
  if (!root) return anyExplicitVisible ? null : fallback;
  const shadowRoots = [];
  const stack = [root];
  let visited = 0;
  while (stack.length && visited < 2500) {
    const cur = stack.pop();
    if (!cur) continue;
    visited++;
    const sr = cur.shadowRootUnl || cur.shadowRoot;
    if (sr && typeof sr.querySelectorAll === "function") {
      shadowRoots.push(sr);
      const srChildren = sr.children;
      if (srChildren) {
        for (let i = srChildren.length - 1; i >= 0; i--) stack.push(srChildren[i]);
      }
    }
    const children = cur.children;
    if (children) {
      for (let i = children.length - 1; i >= 0; i--) stack.push(children[i]);
    }
  }
  if (shadowRoots.length) {
    for (const b of branches) {
      const srMatches = [];
      const seen = new Set();
      for (const sr of shadowRoots) {
        collectInRoot(sr, b.base, b.filters, srMatches, seen);
      }
      const chosen = pickFromMatches(srMatches, b.explicitVisible, b.implicitStar);
      if (chosen && __kahinIsTrulyVisible(chosen)) return chosen;
      if (!fallback && chosen && !b.explicitVisible) fallback = chosen;
    }
  }
  return fallback;
})()
"""

_CSS_ALL_JS = """
(() => {
  const scope = ${SCOPE};
  if (!scope || typeof scope.querySelectorAll !== "function") return [];
  ${HELPERS}
  const branches = ${BRANCHES};
  const out = [];
  const seen = new Set();
  const addFromRoot = (rootNode) => {
    for (const b of branches) {
      try {
        for (const el of rootNode.querySelectorAll(b.base)) {
          if (seen.has(el)) continue;
          if (b.filters.length && !__kahinMatchFilters(el, b.filters)) continue;
          seen.add(el);
          out.push(el);
        }
      } catch (_) {}
    }
  };
  addFromRoot(scope);
  const root = scope === document ? (document.documentElement || document.body) : scope;
  if (!root) return out;
  const stack = [root];
  let visited = 0;
  while (stack.length && visited < 2500) {
    const cur = stack.pop();
    if (!cur) continue;
    visited++;
    const sr = cur.shadowRootUnl || cur.shadowRoot;
    if (sr && typeof sr.querySelectorAll === "function") {
      addFromRoot(sr);
      const srChildren = sr.children;
      if (srChildren) {
        for (let i = srChildren.length - 1; i >= 0; i--) stack.push(srChildren[i]);
      }
    }
    const children = cur.children;
    if (children) {
      for (let i = children.length - 1; i >= 0; i--) stack.push(children[i]);
    }
  }
  return out;
})()
"""

_TEXT_SCAN_JS = """
(() => {
  const scope = ${SCOPE};
  if (!scope || !scope.querySelectorAll) return null;
  ${VISIBLE_CHECK}
  const nodes = scope.querySelectorAll("a,button,input,textarea,select,label,option,summary,[role]");
  const wanted = ${WANTED};
  let fallback = null;
  for (const el of nodes) {
    const text = (el.innerText || el.textContent || "").replace(/\\s+/g, " ").trim();
    const value = el.value !== undefined ? String(el.value).trim() : "";
    const match = ${MATCHER};
    if (match) {
      if (__kahinIsTrulyVisible(el)) return el;
      if (!fallback) fallback = el;
    }
  }
  return fallback;
})()
"""

_TEXT_ALL_JS = """
(() => {
  const scope = ${SCOPE};
  if (!scope || !scope.querySelectorAll) return [];
  const nodes = scope.querySelectorAll("a,button,input,textarea,select,label,option,summary,[role]");
  const wanted = ${WANTED};
  const out = [];
  for (const el of nodes) {
    const text = (el.innerText || el.textContent || "").replace(/\\s+/g, " ").trim();
    const value = el.value !== undefined ? String(el.value).trim() : "";
    const match = ${MATCHER};
    if (match) out.push(el);
  }
  return out;
})()
"""

_ROLE_SCAN_JS = """
(() => {
  const scope = ${SCOPE};
  if (!scope || !scope.querySelectorAll) return null;
  ${VISIBLE_CHECK}
  const wanted = ${WANTED};
  const name = ${NAME};
  const nodes = scope.querySelectorAll("*");
  let fallback = null;
  for (const el of nodes) {
    const role = __kahinRole(el);
    if (role !== wanted) continue;
    if (name !== null && name !== "" && __kahinName(el) !== name) continue;
    if (__kahinIsTrulyVisible(el)) return el;
    if (!fallback) fallback = el;
  }
  return fallback;
})()
"""

_ROLE_ALL_JS = """
(() => {
  const scope = ${SCOPE};
  if (!scope || !scope.querySelectorAll) return [];
  const wanted = ${WANTED};
  const name = ${NAME};
  const nodes = scope.querySelectorAll("*");
  const out = [];
  for (const el of nodes) {
    const role = __kahinRole(el);
    if (role !== wanted) continue;
    if (name !== null && name !== "" && __kahinName(el) !== name) continue;
    out.push(el);
  }
  return out;
})()
"""


def _parse_role_value(raw: str) -> tuple[str, str]:
    quote = raw.find('"')
    if quote != -1 and raw.rfind('"') > quote:
        return raw[:quote].strip(), raw[quote + 1 : raw.rfind('"')]
    return raw, ""


def _first_js(loc: ParsedLocator, scope_expr: str) -> str:
    """JS expression returning the first visible match (or first DOM match) inside ``scope_expr``."""
    if loc.engine == "css":
        branches_json = orjson.dumps(_build_css_branch_payload(loc.value)).decode()
        return (
            _CSS_FIRST_JS.replace("${SCOPE}", scope_expr)
            .replace("${HELPERS}", _CSS_MATCH_HELPERS_JS)
            .replace("${BRANCHES}", branches_json)
        )
    if loc.engine == "xpath":
        return (
            f"(() => {{ const scope = {scope_expr}; if (!scope) return null; "
            f"{VISIBLE_CHECK_JS} "
            f"try {{ const r = document.evaluate({_q(loc.value)}, scope, null, "
            "XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null); "
            "if (!r.snapshotLength) return null; "
            "for (let i = 0; i < r.snapshotLength; i++) { "
            "const item = r.snapshotItem(i); if (__kahinIsTrulyVisible(item)) return item; } "
            "return r.snapshotItem(0); } "
            "catch (_) { return null; } })()"
        )
    if loc.engine == "text":
        matcher = "text === wanted || value === wanted" if loc.exact else "text.includes(wanted) || value.includes(wanted)"
        return (
            _TEXT_SCAN_JS.replace("${SCOPE}", scope_expr)
            .replace("${VISIBLE_CHECK}", VISIBLE_CHECK_JS)
            .replace("${WANTED}", _q(loc.value))
            .replace("${MATCHER}", matcher)
        )
    if loc.engine == "role":
        role, name = _parse_role_value(loc.value)
        return (
            "(() => { " + _IMPLICIT_ROLES_JS.replace("\n", "\n  ")
            + " return " + _ROLE_SCAN_JS.replace("\n", "\n  ")
            .replace("${SCOPE}", scope_expr)
            .replace("${VISIBLE_CHECK}", VISIBLE_CHECK_JS)
            .replace("${WANTED}", _q(role))
            .replace("${NAME}", _q(name))
            + "; })()"
        )
    raise ValueError(f"engine {loc.engine!r} cannot be resolved to a first-element query")


def _all_js(loc: ParsedLocator, scope_expr: str) -> str:
    """JS expression returning an Array of matches inside ``scope_expr``."""
    if loc.engine == "css":
        branches_json = orjson.dumps(_build_css_branch_payload(loc.value)).decode()
        return (
            _CSS_ALL_JS.replace("${SCOPE}", scope_expr)
            .replace("${HELPERS}", _CSS_MATCH_HELPERS_JS)
            .replace("${BRANCHES}", branches_json)
        )
    if loc.engine == "xpath":
        return (
            f"(() => {{ const scope = {scope_expr}; if (!scope) return []; "
            f"try {{ const r = document.evaluate({_q(loc.value)}, scope, null, "
            "XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null); const out = []; "
            "for (let i = 0; i < r.snapshotLength; i++) out.push(r.snapshotItem(i)); return out; } "
            "catch (_) { return []; } })()"
        )
    if loc.engine == "text":
        matcher = "text === wanted || value === wanted" if loc.exact else "text.includes(wanted) || value.includes(wanted)"
        return _TEXT_ALL_JS.replace("${SCOPE}", scope_expr).replace("${WANTED}", _q(loc.value)).replace("${MATCHER}", matcher)
    if loc.engine == "role":
        role, name = _parse_role_value(loc.value)
        return (
            "(() => { " + _IMPLICIT_ROLES_JS.replace("\n", "\n  ")
            + " return " + _ROLE_ALL_JS.replace("\n", "\n  ")
            .replace("${SCOPE}", scope_expr)
            .replace("${WANTED}", _q(role))
            .replace("${NAME}", _q(name))
            + "; })()"
        )
    raise ValueError(f"engine {loc.engine!r} has no all-matches form")


def _format_locator(loc: ParsedLocator) -> str:
    if loc.engine == "text":
        prefix = "text=" if loc.exact else "text^="
        return f"{prefix}{loc.value}"
    if loc.engine == "index":
        return f"nth={loc.value}"
    return f"{loc.engine}={loc.value}"


def selector_all_js(selector: str) -> str:
    """JS expression evaluating to an Array of matching elements.

    ``nth=`` is not allowed as the last segment here (it addresses a single
    element); use ``selector_js`` for that.
    """
    locs = parse_locator(selector)
    if locs[-1].engine == "index":
        raise ValueError("nth= cannot be the last segment of an all-query")
    expr = "document"
    for loc in locs[:-1]:
        expr = _first_js(loc, expr)
    return _all_js(locs[-1], expr)


def selector_js(selector: str) -> str:
    """JS expression evaluating to the first matching element (or null)."""
    locs = parse_locator(selector)
    if locs[-1].engine == "index":
        base = ">>".join(_format_locator(loc) for loc in locs[:-1])
        index = int(locs[-1].value)
        all_expr = selector_all_js(base) if base else "Array.from(document.querySelectorAll('*'))"
        return f"(() => {{ const all = {all_expr}; return all[{index}] ?? null; }})()"
    expr = "document"
    for loc in locs:
        expr = _first_js(loc, expr)
    return expr
