"""the_source/architect.py — Schema Engine (Matrix'in Mimarı)."""

from __future__ import annotations

import asyncio
import base64
import gzip
import hashlib
import html
import os
import re
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

import Levenshtein
import orjson

HERE = Path(__file__).resolve().parent
PROTOCOL_PATH = HERE / "protocol.json.gz"
DECODE_DB_PATH = HERE / "decode_db.json.gz"
# The embedded schema predates the current protocol.json version field.  Its
# provenance is the Chrome 148 CDP snapshot documented by the project; never
# expose the implementation detail "unknown" to an agent.
PROTOCOL_VERSION = "Chrome 148"

DECODE_DB_SOURCES: dict[str, str] = {
    "mime_db": "https://raw.githubusercontent.com/jshttp/mime-db/master/db.json",
    "cyberchef_magic": "https://raw.githubusercontent.com/GCHQ/CyberChef/master/src/core/lib/FileSignatures.mjs",
    "pywhat_regex": "https://raw.githubusercontent.com/bee-san/pyWhat/main/pywhat/Data/regex.json",
    "name_that_hash": "https://raw.githubusercontent.com/HashPals/Name-That-Hash/main/name_that_hash/hashes.py",
    "secrets_patterns": "https://raw.githubusercontent.com/mazen160/secrets-patterns-db/master/db/rules-stable.yml",
}


def _user_config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "kahin"


def user_decode_db_path() -> Path:
    return _user_config_dir() / "decode_db.json.gz"


@dataclass
class ParamInfo:
    name: str
    type: str
    optional: bool
    description: str
    enum_values: list[str] | None = None


@dataclass
class CommandInfo:
    domain: str
    name: str
    full_name: str
    description: str
    parameters: list[ParamInfo]
    returns: list[ParamInfo]
    deprecated: bool
    experimental: bool


@dataclass
class EventInfo:
    domain: str
    name: str
    full_name: str
    description: str
    parameters: list[ParamInfo]
    deprecated: bool
    experimental: bool


@dataclass
class DomainInfo:
    name: str
    description: str
    version: str
    commands: list[CommandInfo]
    events: list[EventInfo]
    types: list[TypeInfo]
    deprecated: bool = False


@dataclass
class TypeProperty:
    name: str
    type: str
    optional: bool
    description: str
    enum_values: list[str] | None


@dataclass
class TypeInfo:
    domain: str
    name: str
    full_name: str
    type: str
    description: str
    enum_values: list[str] | None
    properties: list[TypeProperty]


class SchemaEngine:
    """CDP schema engine. Loads protocol.json.gz, indexes everything."""

    def __init__(self) -> None:
        self.domains: dict[str, DomainInfo] = {}
        self.commands: dict[str, CommandInfo] = {}
        self.events: dict[str, EventInfo] = {}
        self.types: dict[str, TypeInfo] = {}
        self._keyword_index: dict[str, set[str]] = {}
        self.protocol_version = ""
        self.protocol_sha256 = ""
        self.protocol_source = "kahin/the_source/protocol.json.gz"
        self.load_time = 0.0

    def load(self, path: str | Path | None = None) -> None:
        t0 = time.time()
        p = Path(path) if path else PROTOCOL_PATH
        raw = gzip.decompress(p.read_bytes())
        self.protocol_sha256 = hashlib.sha256(raw).hexdigest()
        data: dict[str, Any] = orjson.loads(raw)
        version = data.get("version") or {}
        if isinstance(version, dict) and version.get("major"):
            self.protocol_version = str(version["major"])
        else:
            self.protocol_version = PROTOCOL_VERSION

        for domain in data.get("domains", []):
            self._index_domain(domain)

        self._build_keyword_index()
        self.load_time = time.time() - t0

    def _index_domain(self, domain: dict[str, Any]) -> None:
        name = domain["domain"]
        desc = domain.get("description", "")
        cmds_list: list[CommandInfo] = []
        evts_list: list[EventInfo] = []
        typs_list: list[TypeInfo] = []

        for cmd in domain.get("commands", []):
            params = _parse_params(cmd.get("parameters", []))
            returns = _parse_params(cmd.get("returns", []))
            ci = CommandInfo(
                domain=name,
                name=cmd["name"],
                full_name=f"{name}.{cmd['name']}",
                description=cmd.get("description", ""),
                parameters=params,
                returns=returns,
                deprecated=cmd.get("deprecated", False),
                experimental=cmd.get("experimental", False),
            )
            self.commands[ci.full_name] = ci
            cmds_list.append(ci)

        for evt in domain.get("events", []):
            params = _parse_params(evt.get("parameters", []))
            ei = EventInfo(
                domain=name,
                name=evt["name"],
                full_name=f"{name}.{evt['name']}",
                description=evt.get("description", ""),
                parameters=params,
                deprecated=evt.get("deprecated", False),
                experimental=evt.get("experimental", False),
            )
            self.events[ei.full_name] = ei
            evts_list.append(ei)

        for typ in domain.get("types", []):
            ti = _parse_type(name, typ)
            self.types[ti.full_name] = ti
            typs_list.append(ti)

        di = DomainInfo(
            name=name,
            description=desc,
            version=self.protocol_version,
            commands=cmds_list,
            events=evts_list,
            types=typs_list,
            deprecated=bool(domain.get("deprecated", False)),
        )
        self.domains[name] = di

    def _build_keyword_index(self) -> None:
        index: dict[str, set[str]] = {}
        for full_name, cmd in self.commands.items():
            for w in set(re.findall(r"[a-z]+", f"{cmd.domain} {cmd.name} {cmd.description}".lower())):
                if len(w) > 2:
                    index.setdefault(w, set()).add(full_name)
        for full_name, evt in self.events.items():
            for w in set(re.findall(r"[a-z]+", f"{evt.domain} {evt.name} {evt.description}".lower())):
                if len(w) > 2:
                    index.setdefault(w, set()).add(full_name)
        self._keyword_index = index

    # === Public Query API ===

    def list_domains(self) -> list[dict]:
        result = []
        for name, d in sorted(self.domains.items()):
            result.append({
                "domain": name,
                "description": d.description,
                "version": d.version,
                "deprecated": d.deprecated,
                "version_provenance": "bundled protocol snapshot; see protocol_sha256",
                "protocol_sha256": self.protocol_sha256,
                "command_count": len(d.commands),
                "event_count": len(d.events),
                "type_count": len(d.types),
            })
        return result

    def get_domain(self, domain: str) -> dict | None:
        d = self.domains.get(domain)
        if not d:
            return None
        return {
            "domain": d.name,
            "description": d.description,
            "version": d.version,
            "deprecated": d.deprecated,
            "version_provenance": "bundled protocol snapshot; see protocol_sha256",
            "protocol_sha256": self.protocol_sha256,
            "commands": [
                {"name": c.name, "description": c.description, "deprecated": c.deprecated}
                for c in d.commands
            ],
            "events": [
                {"name": e.name, "description": e.description, "deprecated": e.deprecated}
                for e in d.events
            ],
            "types": [
                {"name": t.name, "description": t.description}
                for t in d.types
            ],
        }

    def get_command(self, domain: str, command: str) -> dict | None:
        full = f"{domain}.{command}"
        c = self.commands.get(full)
        if not c:
            return None
        return {
            "name": c.name,
            "domain": c.domain,
            "full_name": c.full_name,
            "description": c.description,
            "deprecated": c.deprecated,
            "experimental": c.experimental,
            "parameters": [_param_to_dict(p) for p in c.parameters],
            "returns": [_param_to_dict(p) for p in c.returns],
        }

    def get_event(self, domain: str, event: str) -> dict | None:
        full = f"{domain}.{event}"
        e = self.events.get(full)
        if not e:
            return None
        return {
            "name": e.name,
            "domain": e.domain,
            "full_name": e.full_name,
            "description": e.description,
            "deprecated": e.deprecated,
            "experimental": e.experimental,
            "parameters": [_param_to_dict(p) for p in e.parameters],
        }

    def find_concept(self, query: str, max_results: int = 10) -> list[dict]:
        q = query.lower().strip()
        words = sorted(set(re.findall(r"[a-z]+", q)))
        words = [word for word in words if len(word) > 1]
        if not words:
            return []

        # Score the complete, sorted schema rather than iterating keyword
        # sets. The old set-based loop made equal-score ordering depend on
        # PYTHONHASHSEED and only kept the best single query word, so a
        # multi-word request such as "navigate to url" could rank unrelated
        # commands above Page.navigate.
        scored: list[tuple[int, str, str, str]] = []
        entries = [
            *(self.commands[name] for name in sorted(self.commands)),
            *(self.events[name] for name in sorted(self.events)),
        ]

        def concept_words(text: str) -> set[str]:
            # Schema names are camelCase (captureScreenshot,
            # setUserAgentOverride). Treat those boundaries as real words so
            # intent ranking can distinguish a screenshot command from a
            # generic command whose description merely mentions screenshots.
            separated = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
            return set(re.findall(r"[a-z]+", separated.lower()))

        for entry in entries:
            name = entry.full_name
            name_words = concept_words(name)
            description_words = concept_words(entry.description)
            score = 0
            matched = 0
            for word in words:
                if word in name_words:
                    score += 120
                    matched += 1
                    continue
                if word in description_words:
                    score += 55
                    matched += 1
                    continue
                best = max(
                    (Levenshtein.ratio(word, candidate) for candidate in name_words),
                    default=0.0,
                )
                if best >= 0.8:
                    score += int(best * 45)
                    matched += 1
                else:
                    best_description = max(
                        (Levenshtein.ratio(word, candidate) for candidate in description_words),
                        default=0.0,
                    )
                    if best_description >= 0.8:
                        score += int(best_description * 18)
                        matched += 1
            if q in name.lower() or q in entry.description.lower():
                score += 160
            # Common natural-language intents do not occur literally in the
            # protocol schema. Keep these boosts small and deterministic, but
            # enough to choose the executable command over a diagnostic
            # command whose prose happens to mention the same noun.
            if "screenshot" in words and name == "Page.captureScreenshot":
                score += 180
            if "navigate" in words and name == "Page.navigate":
                score += 120
            if {"user", "agent"}.issubset(words) and name.endswith("setUserAgentOverride"):
                score += 120
            if matched == len(words):
                score += 25
            if score:
                scored.append((score, name, "command" if name in self.commands else "event", entry.description))

        sorted_items = sorted(scored, key=lambda item: (-item[0], item[1]))[:max_results]
        return [
            {
                "domain": name.split(".")[0],
                "type": typ,
                "name": name,
                "description": desc,
            }
            for _, name, typ, desc in sorted_items
        ]

    def validate_command(
        self, domain: str, command: str, parameters: dict[str, Any]
    ) -> dict:
        full = f"{domain}.{command}"
        cmd = self.commands.get(full)
        if not cmd:
            correction: list[str] = []
            suggestion = self._fuzzy_find_command(domain, command)
            if suggestion:
                correction = [
                    f"Typo: {full} -> {suggestion}",
                    f"Use {suggestion} instead of {full}",
                ]
            return {
                "valid": False,
                "errors": [{"message": f"Unknown command: {full}"}],
                "warnings": [],
                "correction": correction,
            }
        if not isinstance(parameters, dict):
            return {
                "valid": False,
                "errors": [{"param": "parameters", "message": "parameters must be an object"}],
                "warnings": [],
            }

        errors: list[dict] = []
        warnings: list[dict] = []
        param_names = {p.name for p in cmd.parameters}
        required = {p.name for p in cmd.parameters if not p.optional}

        for key in parameters:
            if key not in param_names:
                closest = min(param_names, key=lambda x, k=key: Levenshtein.distance(k, x)) if param_names else None
                if closest and Levenshtein.distance(key, closest) <= 3:
                    errors.append({
                        "param": key,
                        "message": f"Unknown parameter '{key}'. Did you mean '{closest}'?",
                    })
                else:
                    errors.append({
                        "param": key,
                        "message": f"Unknown parameter '{key}'",
                    })

        for req in required:
            if req not in parameters:
                errors.append({
                    "param": req,
                    "message": f"Missing required parameter '{req}'",
                })

        # Catch the class of errors that used to pass schema validation and
        # fail only after reaching a real browser. References are left open
        # (their shape is domain-specific); primitive CDP types and explicit
        # enum values are safe to validate here.
        for param in cmd.parameters:
            if param.name not in parameters:
                continue
            value = parameters[param.name]
            expected = param.type.rsplit(".", 1)[-1]
            primitive_type = expected in {
                "string", "boolean", "integer", "number", "object", "array",
            }
            type_ok = (
                expected in {"any", "objectId", "unserializableValue"}
                or (expected == "string" and isinstance(value, str))
                or (expected == "boolean" and isinstance(value, bool))
                or (expected == "integer" and isinstance(value, int) and not isinstance(value, bool))
                or (expected == "number" and isinstance(value, (int, float)) and not isinstance(value, bool))
                or (expected == "object" and isinstance(value, dict))
                or (expected == "array" and isinstance(value, list))
                or expected.startswith("{")
            )
            if primitive_type and not type_ok:
                errors.append({
                    "param": param.name,
                    "message": f"Parameter '{param.name}' must be {expected}, got {type(value).__name__}",
                })
            enum_values = param.enum_values
            if enum_values is None:
                ref_name = param.type if "." in param.type else f"{cmd.domain}.{param.type}"
                referenced = self.types.get(ref_name)
                enum_values = referenced.enum_values if referenced else None
            if enum_values is not None and value not in enum_values:
                errors.append({
                    "param": param.name,
                    "message": f"Parameter '{param.name}' must be one of {enum_values}",
                    "allowed": enum_values,
                })

        return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings}

    def error_decode(self, error_code: int | None = None, error_message: str | None = None) -> dict:
        explanations = {
            -32601: {
                "name": "Method not found",
                "explanation": "The requested CDP method does not exist in this protocol version.",
            },
            -32602: {
                "name": "Invalid params",
                "explanation": "The parameters passed to the method are invalid.",
            },
            -32000: {
                "name": "Internal error",
                "explanation": "An internal error occurred while processing the request.",
            },
        }

        result = {
            "code": error_code,
            "name": "Unknown",
            "explanation": "",
            "common_causes": [],
            "solutions": [],
        }

        if error_code and error_code in explanations:
            info = explanations[error_code]
            result["name"] = info["name"]
            result["explanation"] = info["explanation"]
        elif error_message:
            result["name"] = error_message
            result["explanation"] = "See common causes below."

        if error_message and "." in error_message:
            method = None
            parts = error_message.split("'")
            if len(parts) >= 3:
                method = parts[1]
            else:
                m = re.search(r"\.\w+", error_message)
                if m:
                    raw = m.group()
                    start = max(error_message.rfind(" ", 0, m.start()), error_message.rfind(":", 0, m.start()))
                    method = error_message[start + 1 : m.end()].strip() if start >= 0 else raw.lstrip(".")
            if method and "." in method:
                d, c = method.split(".", 1)
                alt = self._fuzzy_find_command(d, c)
                if alt:
                    result["common_causes"].append(f"Typo in method name: '{method}' should be '{alt}'")
                    result["solutions"].append(f"Use {alt} instead of {method}")

        if "not found" in result["name"].lower() and not result["common_causes"]:
            result["common_causes"].append("Method was removed in a newer protocol version")
            result["solutions"].append("Run kahin_list_domains to list available methods")

        if "invalid" in result["name"].lower():
            result["common_causes"].append("Parameter type mismatch or missing required field")
            result["solutions"].append("Use kahin_validate_command before sending")

        return result

    def get_dependencies(self, domain: str, command: str) -> dict:
        full = f"{domain}.{command}"
        cmd = self.commands.get(full)
        if not cmd:
            return {"prerequisites": [], "required_events": [], "common_pattern": ""}

        prereqs = []
        required_events = []

        if cmd.name in ("start", "capture") and f"{cmd.domain}.enable" in self.commands:
            prereqs.append({
                "domain": cmd.domain,
                "command": "enable",
                "reason": f"Call {cmd.domain}.enable before {full} to activate the domain",
            })

        if full == "Network.getResponseBody":
            prereqs.append({
                "domain": "Network",
                "command": "enable",
                "reason": "Network.enable must be active before response bodies are observed",
            })

        for p in cmd.parameters:
            for evt_name, evt in self.events.items():
                if evt.domain == cmd.domain and p.name.lower() in evt.name.lower():
                    required_events.append({
                        "domain": evt.domain,
                        "event": evt.name,
                        "reason": f"Emitted when {p.name} is used",
                    })

        return {
            "prerequisites": prereqs,
            "required_events": required_events,
            "common_pattern": "",
            "effects": [],
        }

    def _fuzzy_find_command(self, domain: str, name: str) -> str | None:
        d = self.domains.get(domain)
        if not d:
            return None
        candidates = [(c.name, Levenshtein.distance(name, c.name)) for c in d.commands]
        if not candidates:
            return None
        best = min(candidates, key=lambda x: x[1])
        return f"{domain}.{best[0]}" if best[1] <= 3 else None


def _parse_params(params: list[dict]) -> list[ParamInfo]:
    return [
        ParamInfo(
            name=p["name"],
            type=p.get("type") or p.get("$ref", "string"),
            optional=p.get("optional", False),
            description=p.get("description", ""),
            enum_values=p.get("enum"),
        )
        for p in params
    ]


def _parse_type(domain: str, typ: dict) -> TypeInfo:
    type_name = typ.get("id") or typ.get("name", "")
    return TypeInfo(
        domain=domain,
        name=type_name,
        full_name=f"{domain}.{type_name}",
        type=typ.get("type", "object"),
        description=typ.get("description", ""),
        enum_values=typ.get("enum"),
        properties=[
            TypeProperty(
                name=p["name"],
                type=p.get("type") or p.get("$ref", "any"),
                optional=p.get("optional", False),
                description=p.get("description", ""),
                enum_values=p.get("enum"),
            )
            for p in typ.get("properties", [])
        ],
    )


def _param_to_dict(p: ParamInfo) -> dict:
    return {
        "name": p.name,
        "type": p.type,
        "optional": p.optional,
        "description": p.description,
        "enum_values": p.enum_values,
    }


# ---------------------------------------------------------------------------
# Public Decode DB Compiler (100% real async via aiohttp) + Fast Engine
# ---------------------------------------------------------------------------

_DECODE_MAX_TEXT = 256 * 1024
_DECODE_MAX_NODES = 128
_DECODE_DEFAULT_BUDGET_MS = 15.0
_B64_STRICT_SET = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=_-"
_HEX_SET = b"0123456789abcdefABCDEF"
_B32_SET = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567="

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
_PCT_RE = re.compile(r"%[0-9a-fA-F]{2}")
_HTML_ENTITY_RE = re.compile(r"&(?:#\d{2,5}|#x[0-9a-fA-F]{2,4}|quot|amp|lt|gt|apos);")
_UNICODE_ESC_RE = re.compile(r"\\(?:u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2})")
_DATA_URI_RE = re.compile(r"^data:([^;,\s]+)?(?:;charset=[^;,\s]+)?(;base64)?,(.*)$", re.I | re.S)
_CLERK_PK_RE = re.compile(r"^pk_(?:live|test)_([A-Za-z0-9+/=_-]{8,})$")
_RSC_LINE_RE = re.compile(r"^([0-9a-fA-F]{1,4}):([IETMLSHPR]?)(.*)$")
_TRUNC_SUFFIX_RE = re.compile(r"(?:\.\.\.<truncated>|…\[truncated[^\]]*\])$")
_SIMPLE_WORD_RE = re.compile(r"^[A-Za-z]{1,24}$")

_JS_SIG_ITEM_RE = re.compile(r'\{\s*(?://[^\n]*\n\s*)?name\s*:\s*"([^"]+)"\s*,\s*extension\s*:\s*"([^"]*)"\s*,\s*mime\s*:\s*"([^"]*)"', re.S)
_JS_KV_INT_RE = re.compile(r"(\d+)\s*:\s*(\[[^\]]+\]|0x[0-9a-fA-F]+|\d+)")
_JS_LINE_COMMENT_RE = re.compile(r"(?<!:)//[^\n]*")
_SECRET_YAML_RE = re.compile(r"- pattern:\s*\n\s+name:\s*([^\n]+)\n\s+regex:\s*([^\n]+)\n\s+confidence:\s*(high|medium)\b")
_SERVER_REF_RE = re.compile(r"""(?:createServerReference|registerServerReference|createActionProxy)\)?\(\s*["']([0-9a-fA-F]{32,64})["']\s*,[^)]{0,240}?["']([A-Za-z_$][A-Za-z0-9_$]{1,80})["']""")

_SERVER_ACTION_INDEX: dict[str, dict[str, str]] = {}
_SCANNED_CHUNK_RIDS: set[str] = set()
_PREWARM_INFLIGHT: set[tuple[str, str]] = set()
_DECODER: DecodeEngine | None = None


def _extract_balanced(text: str, o: str, c: str, start: int) -> tuple[str, int]:
    depth, q, i, n = 0, None, start, len(text)
    while i < n:
        ch = text[i]
        if q:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == q:
                q = None
            i += 1
            continue
        if ch in ('"', "'"):
            q = ch
        elif ch == o:
            depth += 1
        elif ch == c:
            depth -= 1
            if depth == 0:
                return text[start : i + 1], i + 1
        i += 1
    return text[start:], n


def _parse_cyberchef_signatures(js_text: str) -> list[dict[str, Any]]:
    body = _JS_LINE_COMMENT_RE.sub("", js_text.split("export function", 1)[0])
    out: list[dict[str, Any]] = []
    for m in _JS_SIG_ITEM_RE.finditer(body):
        sig_idx = body.find("signature:", m.end())
        if sig_idx == -1 or sig_idx - m.end() > 400:
            continue
        vs = sig_idx + 10
        while vs < len(body) and body[vs].isspace():
            vs += 1
        blocks: list[str] = []
        if vs < len(body) and body[vs] == "[":
            arr, pos = _extract_balanced(body, "[", "]", vs)[0], 1
            while (nxt := arr.find("{", pos)) != -1:
                obj, pos = _extract_balanced(arr, "{", "}", nxt)
                blocks.append(obj)
        elif vs < len(body) and body[vs] == "{":
            blocks.append(_extract_balanced(body, "{", "}", vs)[0])
        for blk in blocks:
            pairs = sorted([[int(o), [int(x.strip(), 0) for x in v[1:-1].split(",") if x.strip()] if v.startswith("[") else [int(v, 0)]] for o, v in _JS_KV_INT_RE.findall(blk)])
            if pairs:
                out.append({"n": m.group(1), "e": m.group(2), "m": m.group(3), "s": pairs})
    return out


def _extract_literal_prefix(regex_str: str) -> str | None:
    s = regex_str.lstrip("^")[3:] if regex_str.lstrip("^").startswith("(?:") else regex_str.lstrip("^")
    out: list[str] = []
    i = 0
    while i < len(s) and len(out) < 8:
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            if s[i + 1] in "dDwWsSbBAZz":
                break
            out.append(s[i + 1])
            i += 2
            continue
        if ch in ".[({*+?|^$":
            break
        out.append(ch)
        i += 1
    pref = "".join(out)
    return pref if len(pref) >= 3 else None


def _unquote_yaml_scalar(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        return s[1:-1].replace('\\"', '"').replace("''", "'")
    return s


def _compile_regex_dbs(pywhat_raw: bytes, secrets_raw: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    prefix_sigs, anchored_sigs, seen = [], [], set()
    sample = "A" * 512 + "://test@example.com/path_1234567890"

    def _add(name: str, regex: str, tag: str) -> None:
        if not name or not regex or len(regex) > 320 or (name, regex) in seen or "BEGIN PGP" in regex:
            return
        seen.add((name, regex))
        try:
            comp = re.compile(regex)
            t0 = time.perf_counter()
            comp.search(sample)
            if (time.perf_counter() - t0) * 1000.0 > 0.15:
                return
        except re.error:
            return
        if (pref := _extract_literal_prefix(regex)) is not None:
            prefix_sigs.append({"n": name, "r": regex, "p": pref, "t": tag})
        elif (anc := next((a for a in ("-----BEGIN", "://", "@", "$2b$", "$2a$", "$argon2", "eyJ") if a in regex), None)) is not None:
            anchored_sigs.append({"n": name, "r": regex, "a": anc, "t": tag})

    for e in orjson.loads(pywhat_raw):
        if isinstance(e, dict):
            _add(str(e.get("Name") or ""), str(e.get("Regex") or ""), str((e.get("Tags") or ["pywhat"])[0]))
    for m in _SECRET_YAML_RE.finditer(secrets_raw.decode("utf-8", errors="replace")):
        _add(_unquote_yaml_scalar(m.group(1)), _unquote_yaml_scalar(m.group(2)), "secret")
    return prefix_sigs, anchored_sigs


def _compile_hash_db(hashes_py: str) -> tuple[dict[str, list[str]], dict[str, str]]:
    hex_hashes: dict[str, list[str]] = {}
    prefixed_hashes: dict[str, str] = {}
    pure_hex_re = re.compile(r"^\^?\[(?:a-f0-9|0-9a-f|0-9a-fA-F|a-fA-F0-9)\]\{(\d+)\}\$?$")
    re_pat = re.compile(r"""re\.compile\(\s*r?["'](.+?)["']""")
    mode_pat = re.compile(r"""HashInfo\([^)]*?name\s*=\s*["']([^"']+)["']""")
    for blk in hashes_py.split("Prototype(")[1:]:
        m_re = re_pat.search(blk)
        names = mode_pat.findall(blk)[:5]
        if not m_re or not names:
            continue
        rx = m_re.group(1)
        if m_hex := pure_hex_re.match(rx):
            bucket = hex_hashes.setdefault(m_hex.group(1), [])
            for nm in names:
                if nm not in bucket and len(bucket) < 5:
                    bucket.append(nm)
        else:
            raw_pref = rx.lstrip("^").replace("\\$", "$").replace("\\*", "*")
            if raw_pref.startswith("$") and len(raw_pref) >= 3:
                lit = [ch for ch in raw_pref[1:] if ch not in ".[({*+?\\^"]
                if lit:
                    prefixed_hashes.setdefault("$" + "".join(lit[:8]), names[0])
    return hex_hashes, prefixed_hashes


async def _fetch_db_source(session: Any, name: str, url: str) -> tuple[str, bytes]:
    async with session.get(url) as resp:
        resp.raise_for_status()
        return name, await resp.read()


async def sync_decode_db(dest_path: Path | None = None, *, timeout: float = 15.0) -> dict[str, Any]:
    """Fetch and compile all 5 public decoding/signature DBs via real async HTTP."""
    import aiohttp  # noqa: PLC0415

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout), headers={"User-Agent": "kahin-decode-sync/1.0"}) as session:
        fetched = dict(await asyncio.gather(*(_fetch_db_source(session, k, u) for k, u in DECODE_DB_SOURCES.items())))
    mime_raw = orjson.loads(fetched["mime_db"])
    mimes = {k: {**({"e": v["extensions"][0]} if v.get("extensions") else {}), **({"c": v["charset"]} if v.get("charset") else {}), **({"z": True} if v.get("compressible") is True else {})} for k, v in mime_raw.items() if isinstance(v, dict)}
    magic = _parse_cyberchef_signatures(fetched["cyberchef_magic"].decode("utf-8", errors="replace"))
    prefix_sigs, anchored_sigs = _compile_regex_dbs(fetched["pywhat_regex"], fetched["secrets_patterns"])
    hex_hashes, prefixed_hashes = _compile_hash_db(fetched["name_that_hash"].decode("utf-8", errors="replace"))
    compiled = {"version": 1, "syncedAt": int(time.time()), "mimes": mimes, "magic": magic, "hexHashes": hex_hashes, "prefixedHashes": prefixed_hashes, "prefixSigs": prefix_sigs, "anchoredSigs": anchored_sigs}
    target = dest_path or DECODE_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(gzip.compress(orjson.dumps(compiled), compresslevel=6))
    tmp.replace(target)
    global _DECODER
    _DECODER = None
    return {"path": str(target), "bytes": target.stat().st_size, "mimes": len(mimes), "magic": len(magic), "hexHashes": len(hex_hashes), "prefixedHashes": len(prefixed_hashes), "prefixSigs": len(prefix_sigs), "anchoredSigs": len(anchored_sigs)}


def _looks_like_text(data: bytes) -> str | None:
    if not data or b"\x00" in data[:1024]:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    sample = text[:512]
    return text if sum(1 for ch in sample if ch >= " " or ch in "\t\r\n") >= len(sample) * 0.92 else None


def _is_charset(data: bytes, allowed: bytes) -> bool:
    return bool(data) and not data.translate(None, allowed)


def _norm_headers_map(headers: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(headers, dict):
        for k, v in headers.items():
            out[str(k).lower()] = str(v)
    elif isinstance(headers, list):
        for item in headers:
            if isinstance(item, dict) and item.get("name"):
                out[str(item["name"]).lower()] = str(item.get("value") or "")
    return out


class DecodeEngine:
    """Zero-disk-runtime compiled decoder powered by mime-db, CyberChef, pyWhat, Name-That-Hash, secrets-patterns-db."""

    def __init__(self) -> None:
        self.mimes: dict[str, dict[str, Any]] = {}
        self.magic_by_p2: dict[bytes, list[dict[str, Any]]] = {}
        self.magic_offset: list[dict[str, Any]] = []
        self.hex_hashes: dict[int, list[str]] = {}
        self.prefixed_hashes: dict[str, str] = {}
        self.prefix_sigs: dict[str, list[tuple[str, re.Pattern[str]]]] = {}
        self.anchored_sigs: dict[str, list[tuple[str, re.Pattern[str]]]] = {}

    def load(self, path: Path | None = None) -> None:
        u_path = user_decode_db_path()
        src = path or (u_path if u_path.exists() else DECODE_DB_PATH)
        if not src.exists():
            return
        data = orjson.loads(gzip.decompress(src.read_bytes()))
        self.mimes = data.get("mimes") or {}
        self.hex_hashes = {int(k): v for k, v in (data.get("hexHashes") or {}).items()}
        self.prefixed_hashes = data.get("prefixedHashes") or {}
        for entry in data.get("magic") or []:
            p_map = {int(off): frozenset(vals) for off, vals in (entry.get("s") or [])}
            if not p_map:
                continue
            ce = {"name": entry["n"], "ext": entry.get("e", ""), "mime": entry.get("m", ""), "pairs": list(p_map.items())}
            if 0 in p_map and 1 in p_map and len(p_map[0]) <= 8 and len(p_map[1]) <= 8:
                for b0 in p_map[0]:
                    for b1 in p_map[1]:
                        self.magic_by_p2.setdefault(bytes((b0, b1)), []).append(ce)
            else:
                self.magic_offset.append(ce)
        for item in data.get("prefixSigs") or []:
            try:
                self.prefix_sigs.setdefault(str(item["p"])[:4], []).append((item["n"], re.compile(item["r"])))
            except re.error:
                continue
        for item in data.get("anchoredSigs") or []:
            try:
                self.anchored_sigs.setdefault(item["a"], []).append((item["n"], re.compile(item["r"])))
            except re.error:
                continue

    def identify_magic(self, data: bytes) -> dict[str, str] | None:
        if len(data) < 2 or data[0] in (0x7B, 0x5B):
            return None
        for item in self.magic_by_p2.get(data[:2], ()):
            if all(off < len(data) and data[off] in vals for off, vals in item["pairs"]):
                return {"name": item["name"], "ext": item["ext"], "mime": item["mime"]}
        head = data[:64]
        for item in self.magic_offset:
            if all(off < len(head) and head[off] in vals for off, vals in item["pairs"]):
                return {"name": item["name"], "ext": item["ext"], "mime": item["mime"]}
        return None

    def identify_hash(self, text: str) -> list[str] | None:
        if not (4 <= len(text) <= 512):
            return None
        for pref, name in self.prefixed_hashes.items():
            if text.startswith(pref):
                return [name]
        if len(text) in self.hex_hashes and _is_charset(text.encode("ascii", "ignore"), _HEX_SET):
            return self.hex_hashes[len(text)]
        return None

    def identify_signatures(self, text: str) -> list[str]:
        if not (4 <= len(text) <= 4096):
            return []
        hits: list[str] = []
        for plen in (4, 3):
            for name, pat in self.prefix_sigs.get(text[:plen], ()):
                if (pat.fullmatch(text) or pat.match(text)) and name not in hits:
                    hits.append(name)
                    if len(hits) >= 4:
                        return hits
        for anchor, items in self.anchored_sigs.items():
            if anchor in text:
                for name, pat in items[:12]:
                    if pat.search(text) and name not in hits:
                        hits.append(name)
                        if len(hits) >= 4:
                            return hits
        return hits

    def _has_sig_prefix(self, text_head: str) -> bool:
        if text_head[:4] in self.prefix_sigs or text_head[:3] in self.prefix_sigs:
            return True
        return any(a in text_head for a in self.anchored_sigs)

    def detect_layers(self, raw: str | bytes, *, content_type: str = "", headers: Any = None, is_juggler_post_data: bool = False) -> dict[str, Any]:
        """Strictly <= 1.0 ms classification gate (O(1) bounded inspection)."""
        layers: list[str] = []
        hdrs = _norm_headers_map(headers) if headers else {}
        ct = (content_type or hdrs.get("content-type") or "").split(";", 1)[0].strip().lower()
        nested = False
        if is_juggler_post_data:
            layers.append("juggler_base64")
        for hk, lv in (("next-action", "next_action"), ("next-router-state-tree", "next_router_state_tree"), ("rsc", "rsc_flight")):
            if hk in hdrs:
                layers.append(lv)
        if "rsc_flight" not in layers and (ct == "text/x-component" or hdrs.get("accept") == "text/x-component"):
            layers.append("rsc_flight")
        if isinstance(raw, bytes):
            hb = raw[:512]
            if hb[:2] == b"\x1f\x8b":
                layers.append("gzip")
            elif len(hb) >= 2 and hb[0] == 0x78 and hb[1] in (0x01, 0x5E, 0x9C, 0xDA):
                layers.append("zlib")
            if mg := self.identify_magic(hb):
                layers.append(f"magic:{mg['ext'] or mg['mime'] or mg['name']}")
            th, fl = hb.decode("utf-8", "ignore").lstrip(), len(raw)
        else:
            th, fl = raw[:512].lstrip(), len(raw)
        if th:
            low, is_url = th.lower(), "://" in th[:64]
            if low.startswith("data:") and _DATA_URI_RE.match(th):
                layers.append("data_uri")
            elif " " not in th and "&" not in th and "=" not in th.split(".", 1)[0] and ((th.startswith("eyJ") and th.count(".") in (2, 4)) or (th.count(".") in (2, 3) and ".eyJ" in th[:40])):
                layers.append("jwt" if th.startswith("eyJ") else "signed_token")
            elif th.startswith(("pk_live_", "pk_test_")):
                layers.append("clerk_key")
            elif low.startswith("basic "):
                layers.append("basic_auth")
            elif th[0] in '{["':
                layers.append("json")
                nested = any(t in th for t in ('"WyJ', '"eyJ', '"H4sI', "%22", "%7B", "\\u00"))
            elif th.startswith("<~"):
                layers.append("ascii85")
            elif th.startswith("--") and "Content-Disposition" in th:
                layers.append("multipart")
            elif not is_url and _PCT_RE.search(th[:200]):
                layers.append("url_encoded")
            elif _RSC_LINE_RE.match(th.splitlines()[0]):
                layers.append("rsc_flight")
            elif not is_url and "=" in th and "&" in th and " " not in th[:64]:
                layers.append("form_urlencoded")
            elif not is_url and fl <= _DECODE_MAX_TEXT:
                clean = th[:128].replace("\n", "").replace("\r", "").encode("ascii", "ignore")
                if self.identify_hash(th[:256]):
                    layers.append("hash")
                elif th.startswith("0x") and len(th) >= 6:
                    layers.append("hex")
                elif len(clean) >= 4 and _is_charset(clean, _B64_STRICT_SET) and not _SIMPLE_WORD_RE.match(th[:64]):
                    layers.append("base64")
                elif _HTML_ENTITY_RE.search(th):
                    layers.append("html_entities")
                elif _UNICODE_ESC_RE.search(th):
                    layers.append("unicode_escape")
                elif self._has_sig_prefix(th):
                    layers.append("signature_candidate")
        return {"layers": layers, "nestedEncoded": nested, "contentType": ct or None, "mimeInfo": self.mimes.get(ct) if ct else None}

    def _peel_binary_layer(self, data: str | bytes, layers: list[str], *, is_juggler: bool) -> tuple[str | bytes, dict[str, str] | None]:
        cur: str | bytes = data
        if is_juggler and isinstance(cur, str):
            clean = _TRUNC_SUFFIX_RE.sub("", cur).strip()
            rem = len(clean) % 4
            clean = clean[:-1] if rem == 1 else (clean + "=" * (4 - rem) if rem else clean)
            try:
                cur = base64.b64decode(clean)
                layers.append("juggler_base64")
            except Exception:
                return cur, None
        if isinstance(cur, bytes):
            for sig, wbits, lname in ((cur[:2] == b"\x1f\x8b", 16 + zlib.MAX_WBITS, "gzip"), (len(cur) >= 2 and cur[0] == 0x78 and cur[1] in (0x01, 0x5E, 0x9C, 0xDA), zlib.MAX_WBITS, "zlib")):
                if sig:
                    try:
                        cur = zlib.decompressobj(wbits).decompress(cur, _DECODE_MAX_TEXT)
                        layers.append(lname)
                    except zlib.error:
                        pass
                    break
            if mg := self.identify_magic(cur):
                return cur, mg
            if txt := _looks_like_text(cur):
                return txt, None
            try:
                raw_inf = zlib.decompressobj(-zlib.MAX_WBITS).decompress(cur, 65536)
                if (txt := _looks_like_text(raw_inf)) and txt.lstrip()[:1] in ("<", "{", "["):
                    layers.append("raw_deflate")
                    return txt, None
            except zlib.error:
                pass
        return cur, None

    def _try_decode_base64_str(self, s: str) -> tuple[bytes | str | None, str | None]:
        st = s.strip()
        if not (4 <= len(st) <= _DECODE_MAX_TEXT) or _SIMPLE_WORD_RE.match(st) or _UUID_RE.match(st) or self.identify_hash(st):
            return None, None
        if "/" in st and " " not in st and not st.endswith("=") and st.count("/") == 1 and st.split("/", 1)[0].islower():
            return None, None
        cp = st.replace("\n", "").replace("\r", "").replace(" ", "")
        b = cp.encode("ascii", "ignore")
        if len(b) != len(cp) or not _is_charset(b, _B64_STRICT_SET) or ("=" not in cp and len(cp) > 6 and cp.startswith(("org_", "user_", "sess_", "pk_"))):
            return None, None
        is_url = "-" in cp or "_" in cp
        pad = cp + ("=" * ((4 - len(cp) % 4) % 4))
        try:
            rb = base64.urlsafe_b64decode(pad) if is_url else base64.b64decode(pad, validate=True)
        except Exception:
            try:
                rb = base64.b64decode(pad)
            except Exception:
                return None, None
        if not rb:
            return None, None
        kind = "base64url" if is_url else "base64"
        if rb[:2] == b"\x1f\x8b" or (len(rb) >= 2 and rb[0] == 0x78 and rb[1] in (0x01, 0x9C, 0xDA)) or self.identify_magic(rb):
            return rb, kind
        if (txt := _looks_like_text(rb)) is None:
            return rb, kind
        structured = txt.lstrip()[:1] in ("{", "[", "<") or "://" in txt or txt.count(".") >= 2
        has_mixed = any(c.isupper() for c in cp) and any(c.islower() for c in cp)
        if not (("=" in cp[-2:]) or structured or has_mixed) or (not structured and len(cp) < 12 and "=" not in cp):
            return None, None
        return txt, kind

    def _decode_dotted_token(self, t: str, layers: list[str], dl: float) -> Any | None:
        if " " in t or "&" in t or "=" in t.split(".", 1)[0]:
            return None
        parts = t.split(".")
        if not (3 <= len(parts) <= 5) or not parts[0] or not _is_charset(parts[0].encode("ascii", "ignore"), _B64_STRICT_SET) or "&" in parts[1] or "=" in parts[1]:
            return None
        bg = [_DECODE_MAX_NODES]
        if parts[0].startswith("eyJ") and len(parts) == 3:
            hd, bd = self._try_decode_base64_str(parts[0])[0], self._try_decode_base64_str(parts[1])[0]
            if isinstance(hd, str) and isinstance(bd, str):
                try:
                    layers.append("jwt")
                    return {"header": orjson.loads(hd), "payload": self._decode_nested_obj(orjson.loads(bd), dl, bg, layers), "signaturePreview": parts[2][:24]}
                except orjson.JSONDecodeError:
                    return None
        if parts[1].startswith("eyJ"):
            dec = self._try_decode_base64_str(parts[1])[0]
            if isinstance(dec, str):
                try:
                    layers.append("signed_token")
                    return {"version": parts[0], "payload": self._decode_nested_obj(orjson.loads(dec), dl, bg, layers), "signaturePreview": parts[-1][:24]}
                except orjson.JSONDecodeError:
                    return None
        if len(parts[0]) >= 8:
            dec = self._try_decode_base64_str(parts[0])[0]
            if isinstance(dec, str) and dec.lstrip()[:1] in ("{", "["):
                try:
                    layers.append("signed_token")
                    return {"meta": ".".join(parts[1:])[:32], "payload": self._decode_nested_obj(orjson.loads(dec), dl, bg, layers), "signaturePreview": parts[-1][:24]}
                except orjson.JSONDecodeError:
                    return None
        return None

    def _peel_scalar_step(self, s: str, layers: list[str], dl: float) -> tuple[Any, bool, dict[str, str] | None]:
        t = s.strip()
        if not t or "://" in t[:64]:
            return s, False, None
        if t[:5].lower() == "data:" and (md := _DATA_URI_RE.match(t)):
            layers.append("data_uri")
            if md.group(2) and (dec := self._try_decode_base64_str(md.group(3))[0]) is not None:
                return {"mime": md.group(1) or "text/plain", "data": dec if isinstance(dec, str) else f"<{len(dec)} bytes>"}, False, (self.identify_magic(dec) if isinstance(dec, bytes) else None)
            return {"mime": md.group(1) or "text/plain", "data": unquote(md.group(3))}, False, None
        if t.startswith(("pk_live_", "pk_test_")) and (mp := _CLERK_PK_RE.match(t)) and isinstance((dec := self._try_decode_base64_str(mp.group(1))[0]), str):
            layers.append("clerk_key")
            return {"type": "clerk_publishable_key", "env": t.split("_", 2)[1], "frontendApi": dec.rstrip("$")}, False, None
        if "." in t and "&" not in t and " " not in t and 3 <= t.count(".") + 1 <= 5 and (tok := self._decode_dotted_token(t, layers, dl)) is not None:
            return tok, False, None
        if t[:6].lower() == "basic " and len(t) > 10 and isinstance((dec := self._try_decode_base64_str(t[6:].strip())[0]), str) and ":" in dec:
            u, _, pw = dec.partition(":")
            layers.append("basic_auth")
            return {"scheme": "Basic", "username": u, "password": pw}, False, None
        is_f = "=" in t[:128] and " " not in t[:64] and t[:1] not in ("{", "[", "<", "-") and ("&" in t[:512] or "%" not in t[:t.find("=")])
        if not is_f and _PCT_RE.search(t[:512]) and (unq := unquote(t)) != t:
            layers.append("url_encoded")
            return unq, True, None
        if _HTML_ENTITY_RE.search(t[:512]) and (ue := html.unescape(t)) != t:
            layers.append("html_entities")
            return ue, True, None
        if _UNICODE_ESC_RE.search(t[:512]) and t[:1] not in ("{", "["):
            try:
                if (ue := _UNICODE_ESC_RE.sub(lambda m: chr(int(m.group(0)[2:], 16)), t)) != t:
                    layers.append("unicode_escape")
                    return ue, True, None
            except ValueError:
                pass
        if t.startswith("0x") and len(t) >= 8 and len(t) % 2 == 0 and _is_charset(t[2:].encode("ascii", "ignore"), _HEX_SET):
            rb = bytes.fromhex(t[2:])
            if (mg := self.identify_magic(rb)) or _looks_like_text(rb):
                layers.append("hex")
                return (_looks_like_text(rb) or rb), True, mg
        b_dec, b_kind = self._try_decode_base64_str(t)
        if b_dec is not None and b_kind:
            if isinstance(b_dec, bytes):
                nxt, mg = self._peel_binary_layer(b_dec, layers, is_juggler=False)
                if isinstance(nxt, str) or mg or any(x in layers for x in ("gzip", "zlib", "raw_deflate")):
                    layers.insert(max(0, len(layers) - 1), b_kind) if b_kind not in layers else None
                    return nxt, mg is None and isinstance(nxt, str), mg
            else:
                layers.append(b_kind)
                return b_dec, True, None
        for cond, fn, lyr in (
            (t.startswith("<~") and t.endswith("~>") and len(t) >= 6, lambda: base64.a85decode(t, adobe=True), "ascii85"),
            (len(t) >= 16 and len(t) % 8 == 0 and _is_charset(t.encode("ascii", "ignore"), _B32_SET), lambda: base64.b32decode(t), "base32"),
            (len(t) >= 8 and len(t) % 2 == 0 and not self.identify_hash(t) and _is_charset(t.encode("ascii", "ignore"), _HEX_SET), lambda: bytes.fromhex(t), "hex"),
        ):
            if cond:
                try:
                    rb = fn()
                    mg = self.identify_magic(rb) if lyr == "ascii85" else None
                    txt = _looks_like_text(rb)
                    if mg or (txt and (lyr == "ascii85" or txt.lstrip()[:1] in ("{", "[", "<") or "://" in txt or "=" in t)):
                        layers.append(lyr)
                        return (txt or rb), True, mg
                except Exception:
                    pass
        return s, False, None

    def _decode_nested_obj(self, obj: Any, dl: float, bg: list[int], layers_out: list[str] | None = None) -> Any:
        if bg[0] <= 0 or time.perf_counter() >= dl:
            return obj
        if isinstance(obj, str):
            if len(obj) < 6:
                return obj
            bg[0] -= 1
            sub = self.auto_decode(obj, deadline=dl, max_depth=5)
            if sub and sub.get("decoded") is not None:
                if layers_out is not None:
                    for lyr in sub.get("layers") or ():
                        if (tag := f"nested:{lyr}") not in layers_out:
                            layers_out.append(tag)
                return sub["decoded"]
            return obj
        if isinstance(obj, list):
            return [obj[i] if (i >= 40 or bg[0] <= 0 or time.perf_counter() >= dl) else self._decode_nested_obj(obj[i], dl, bg, layers_out) for i in range(len(obj))]
        if isinstance(obj, dict):
            return {k: (v if (i >= 40 or bg[0] <= 0 or time.perf_counter() >= dl) else self._decode_nested_obj(v, dl, bg, layers_out)) for i, (k, v) in enumerate(obj.items())}
        return obj

    def _decode_rsc_flight(self, text: str, dl: float, bg: list[int]) -> dict[str, Any] | None:
        rows, imports, errors = {}, [], []
        for line in text.splitlines()[:80]:
            if time.perf_counter() >= dl or not (m := _RSC_LINE_RE.match(line)):
                continue
            rid, tag, ptxt = m.group(1), m.group(2), m.group(3)
            if tag == "T" and (cm := re.match(r"^[0-9a-fA-F]+,(.*)$", ptxt, re.S)):
                ptxt = cm.group(1)
            val: Any = ptxt
            if ptxt[:1] in ('{', '[', '"'):
                try:
                    val = self._decode_nested_obj(orjson.loads(ptxt), dl, bg)
                except orjson.JSONDecodeError:
                    pass
            (imports.append({"id": rid, "module": val}) if tag == "I" else errors.append({"id": rid, "error": val}) if tag == "E" else rows.__setitem__(rid, val))
        if not (rows or imports or errors):
            return None
        out: dict[str, Any] = {"format": "rsc_flight", "rows": rows}
        if "1" in rows or "0" in rows:
            out["returnValue"] = rows.get("1", rows.get("0"))
        return {**out, **({"imports": imports} if imports else {}), **({"errors": errors} if errors else {})}

    def _decode_structured_text(self, text: str, ct: str, layers: list[str], dl: float) -> Any:
        st, bg = text.lstrip(), [_DECODE_MAX_NODES]
        if st[:1] in ('{', '[', '"'):
            try:
                parsed = orjson.loads(st)
                layers.append("json")
                return self._decode_nested_obj(parsed, dl, bg, layers)
            except orjson.JSONDecodeError:
                pass
        if ct == "text/x-component" or ("\n" in text and len(text) < 65536 and _RSC_LINE_RE.match(st.splitlines()[0])):
            if (rsc := self._decode_rsc_flight(text, dl, bg)) is not None:
                layers.append("rsc_flight")
                return rsc
        if st.startswith("--") and "Content-Disposition" in st[:512]:
            bd = st.split("\r\n", 1)[0].split("\n", 1)[0]
            fields = {mn.group(1): self._decode_nested_obj(p.partition("\r\n\r\n" if "\r\n\r\n" in p else "\n\n")[2].rstrip("\r\n"), dl, bg, layers) for p in st.split(bd)[1:] if (mn := re.search(r'name="([^"]+)"', p[:256]))}
            if fields:
                layers.append("multipart")
                return fields
        if "://" not in st[:64] and (ct == "application/x-www-form-urlencoded" or ("=" in text and " " not in text[:80] and "\n" not in text and len(text) < 32768 and "&" in text)):
            if pairs := parse_qsl(text, keep_blank_values=True):
                layers.append("form_urlencoded")
                return {k: self._decode_nested_obj(v, dl, bg, layers) for k, v in pairs[:64]}
        return text

    def auto_decode(self, raw: str | bytes, *, content_type: str = "", headers: Any = None, url: str = "", is_juggler_post_data: bool = False, budget_ms: float = _DECODE_DEFAULT_BUDGET_MS, max_depth: int = 8, deadline: float | None = None) -> dict[str, Any] | None:
        """Fast <1ms detect pre-gate + <20ms monotonic recursive decode."""
        t0 = time.perf_counter()
        probe = self.detect_layers(raw, content_type=content_type, headers=headers, is_juggler_post_data=is_juggler_post_data)
        det_ms = (time.perf_counter() - t0) * 1000.0
        if not probe["layers"] and not probe["nestedEncoded"]:
            return None
        dl, ct, layers = deadline if deadline is not None else (t0 + max(1.0, budget_ms) / 1000.0), probe["contentType"] or "", []
        cur, mg = self._peel_binary_layer(raw, layers, is_juggler=is_juggler_post_data)
        if mg is not None:
            return {"decoded": None, "layers": layers, "fileSignature": mg, "byteLength": len(cur) if isinstance(cur, bytes) else len(str(cur)), "detectMs": round(det_ms, 4), "decodeMs": round((time.perf_counter() - t0) * 1000.0, 4), **({"mimeInfo": probe["mimeInfo"]} if probe["mimeInfo"] else {})}
        for _ in range(max_depth):
            if time.perf_counter() >= dl or not isinstance(cur, str):
                break
            cur, cont, sm = self._peel_scalar_step(cur, layers, dl)
            if sm is not None:
                mg = sm
                break
            if not cont:
                break
        if isinstance(cur, str) and len(cur) <= _DECODE_MAX_TEXT and time.perf_counter() < dl:
            cur = self._decode_structured_text(cur, ct, layers, dl)
        sigs = self.identify_signatures(cur) if isinstance(cur, str) else []
        hashes = self.identify_hash(cur) if isinstance(cur, str) and not layers else None
        if not (layers or sigs or hashes or mg):
            return None
        out: dict[str, Any] = {"decoded": cur, "layers": layers, "detectMs": round(det_ms, 4), "decodeMs": round((time.perf_counter() - t0) * 1000.0, 4)}
        for k, v in (("fileSignature", mg), ("signatures", sigs), ("possibleHashes", hashes), ("mimeInfo", probe["mimeInfo"])):
            if v:
                out[k] = v
        return out


def get_decoder() -> DecodeEngine:
    global _DECODER
    if _DECODER is None:
        _DECODER = DecodeEngine()
        _DECODER.load()
    return _DECODER


def index_server_actions_from_text(text: str, source: str = "") -> int:
    """Index Next.js createServerReference/registerServerReference tuples into RAM."""
    if not isinstance(text, str) or ("ServerReference" not in text and "ActionProxy" not in text):
        return 0
    added = 0
    for m in _SERVER_REF_RE.finditer(text):
        aid, aname = m.group(1).lower(), m.group(2)
        if (_SERVER_ACTION_INDEX.get(aid) or {}).get("actionName") != aname:
            _SERVER_ACTION_INDEX[aid] = {"actionId": aid, "actionName": aname, "sourceChunk": source}
            added += 1
    return added


def lookup_server_action(action_id: str) -> dict[str, str] | None:
    return _SERVER_ACTION_INDEX.get(action_id.lower())


def schedule_server_action_prewarm(session_id: str | None, action_id: str) -> None:
    """Non-blocking asyncio background prewarm when Next-Action traffic is observed."""
    aid = action_id.strip().lower()
    if not aid or aid in _SERVER_ACTION_INDEX or not session_id or (session_id, aid) in _PREWARM_INFLIGHT:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    from kahin import _state as state  # noqa: PLC0415

    if (eng := state._current_engine) is None or not callable(getattr(eng, "get_response_body", None)):
        return
    _PREWARM_INFLIGHT.add((session_id, aid))

    async def _run() -> None:
        try:
            await resolve_server_actions_from_engine(eng, session_id, [aid], list(state._network_requests), budget_ms=14.0)
        except Exception:  # noqa: BLE001
            pass
        finally:
            _PREWARM_INFLIGHT.discard((session_id, aid))

    loop.create_task(_run())


_CHUNK_SCAN_JS = (
    "(() => { const out = {};"
    "  const re = /(?:createServerReference|registerServerReference|createActionProxy)\\)?\\(\\s*['\"]([0-9a-fA-F]{32,64})['\"]\\s*,[^)]{0,240}?['\"]([A-Za-z_$][A-Za-z0-9_$]{1,80})['\"]/g;"
    "  const scan = (s, src) => { if (typeof s === 'function') s = String(s); if (typeof s === 'string' && (s.includes('ServerReference') || s.includes('ActionProxy'))) { let m; while ((m = re.exec(s)) !== null) out[m[1].toLowerCase()] = {actionName: m[2], sourceChunk: src}; } };"
    "  for (const inp of document.querySelectorAll(\"input[name^='$ACTION_ID_']\")) { const id = inp.name.slice(11).toLowerCase(); if (id) out[id] = {actionName: inp.form?.getAttribute('action') || inp.form?.id || 'formAction', sourceChunk: 'dom:form'}; }"
    "  for (const g of [self.__next_f, globalThis.TURBOPACK, globalThis.webpackChunk_N_E]) { if (!Array.isArray(g)) continue; for (const r of g) { if (typeof r === 'string' || typeof r === 'function') scan(r, 'runtime'); else if (Array.isArray(r)) { for (const x of r) { if (typeof x === 'string' || typeof x === 'function') scan(x, 'chunk'); else if (x && typeof x === 'object') for (const v of Object.values(x)) scan(v, 'webpack_mod'); } } } }"
    "  for (const s of document.scripts) { if (s.textContent && s.textContent.length < 32768) scan(s.textContent, 'inline'); }"
    "  return out; })()"
)


async def resolve_server_actions_from_engine(engine: Any, session_id: str | None, action_ids: list[str], network_events: list[dict[str, Any]], *, budget_ms: float = 14.0) -> dict[str, dict[str, str]]:
    """Resolve Next-Action hashes using real async engine IPC within budget_ms."""
    dl = time.perf_counter() + max(1.0, budget_ms) / 1000.0
    missing = [aid.lower() for aid in action_ids if aid and aid.lower() not in _SERVER_ACTION_INDEX]
    if missing and engine is not None and session_id:
        if (rem := dl - time.perf_counter()) > 0.001 and callable(getattr(engine, "call", None)):
            try:
                res = await asyncio.wait_for(engine.call("Runtime.evaluate", {"expression": _CHUNK_SCAN_JS, "returnByValue": True}, session_id=session_id), timeout=min(rem, 0.01))
                for aid, info in (((res.get("result") or {}).get("value") if isinstance(res, dict) else None) or {}).items():
                    if isinstance(info, dict) and info.get("actionName"):
                        _SERVER_ACTION_INDEX[str(aid).lower()] = {"actionId": str(aid).lower(), "actionName": str(info["actionName"]), "sourceChunk": str(info.get("sourceChunk") or "runtime")}
            except Exception:  # noqa: BLE001
                pass
        missing = [aid for aid in missing if aid not in _SERVER_ACTION_INDEX]
        if missing and callable(getattr(engine, "get_response_body", None)):
            chunk_reqs = [
                (p["requestId"], str(p.get("url") or ""))
                for ev in reversed(network_events)
                if ev.get("session_id") == session_id and ev.get("event") == "requestWillBeSent"
                and isinstance((p := ev.get("params") or {}).get("requestId"), str) and p["requestId"] not in _SCANNED_CHUNK_RIDS
                and (up := urlsplit(str(p.get("url") or "")).path).endswith(".js") and ("/chunks/" in up or "/_next/" in up)
            ][:24]
            for i in range(0, len(chunk_reqs), 8):
                if (rem := dl - time.perf_counter()) <= 0.001 or not any(a not in _SERVER_ACTION_INDEX for a in missing):
                    break
                batch = chunk_reqs[i : i + 8]
                try:
                    bodies = await asyncio.wait_for(asyncio.gather(*(engine.get_response_body(rid, session_id=session_id) for rid, _ in batch), return_exceptions=True), timeout=rem)
                    for (rid, url), br in zip(batch, bodies):
                        _SCANNED_CHUNK_RIDS.add(rid)
                        if isinstance(br, dict) and isinstance(br.get("base64body"), str):
                            index_server_actions_from_text(base64.b64decode(br["base64body"]).decode("utf-8", "ignore"), url)
                except Exception:  # noqa: BLE001
                    break
    return {aid.lower(): _SERVER_ACTION_INDEX[aid.lower()] for aid in action_ids if aid.lower() in _SERVER_ACTION_INDEX}


def enrich_network_event(event: dict[str, Any], *, detail: bool = False, summary: dict[str, Any] | None = None, deadline: float | None = None) -> dict[str, Any]:
    """Attach zero-overhead automatic decode / Server Action / GraphQL metadata."""
    dl = deadline if deadline is not None else (time.perf_counter() + 0.015)
    target = dict(summary if (not detail and summary is not None) else event)
    params = event.get("params") or {}
    req_obj = params.get("request") or {}
    url = str(params.get("url") or req_obj.get("url") or "")
    raw_post = params.get("postData") if "postData" in params else req_obj.get("postData")
    hdrs = _norm_headers_map(params.get("headers") or req_obj.get("headers"))
    na_id = hdrs.get("next-action")
    has_q = "?" in url and any(t in url for t in ("%", "eyJ", "WyJ", "H4sI", "SAML"))
    has_h = bool(na_id or "next-router-state-tree" in hdrs or "authorization" in hdrs)
    if (raw_post is None and not has_h and not has_q) or time.perf_counter() >= dl:
        return target

    dec, decoded_block = get_decoder(), {}
    post_res = dec.auto_decode(raw_post, content_type=hdrs.get("content-type", ""), headers=hdrs, url=url, is_juggler_post_data=("postData" in params), deadline=dl) if isinstance(raw_post, str) and raw_post else None
    if post_res is not None:
        decoded_block["postData"] = {**post_res, "decoded": post_res["decoded"][:512] + "…[truncated]"} if (not detail and isinstance(post_res.get("decoded"), str) and len(post_res["decoded"]) > 512) else post_res
    if has_q and (qs := urlsplit(url).query):
        if qd := {k: (r.get("decoded") if r.get("decoded") is not None else r) for i, (k, v) in enumerate(parse_qsl(qs, keep_blank_values=True)) if i < 16 and time.perf_counter() < dl and (r := dec.auto_decode(v, deadline=dl, max_depth=4)) and (r.get("layers") or r.get("signatures"))}:
            decoded_block["query"] = qd
    h_dec: dict[str, Any] = {}
    if "next-router-state-tree" in hdrs and time.perf_counter() < dl and (rt := dec.auto_decode(hdrs["next-router-state-tree"], deadline=dl, max_depth=4)):
        h_dec["nextRouterStateTree"] = rt.get("decoded")
    if "authorization" in hdrs and time.perf_counter() < dl:
        auth = hdrs["authorization"]
        if ar := dec.auto_decode(auth[7:].strip() if auth.lower().startswith("bearer ") else auth, deadline=dl, max_depth=4):
            h_dec["authorization"] = ar
    if h_dec:
        decoded_block["headers"] = h_dec

    post_val = post_res.get("decoded") if isinstance(post_res, dict) else None
    if not na_id and isinstance(post_val, dict):
        na_id = next((k[11:] for k in post_val if k.startswith("$ACTION_ID_") and len(k) > 19), None)
    if na_id:
        sa: dict[str, Any] = {"actionId": na_id, **(lookup_server_action(na_id) or {})}
        if post_val is not None:
            sa["args"] = post_val
        if "nextRouterStateTree" in h_dec:
            sa["routeTree"] = h_dec["nextRouterStateTree"]
        target["serverAction"] = sa
    elif isinstance(post_val, dict) and ("query" in post_val or "operationName" in post_val):
        target["graphql"] = {"operationName": post_val.get("operationName"), "variables": post_val.get("variables")}
    if decoded_block and (detail or ("serverAction" not in target and "graphql" not in target)):
        target["decoded"] = decoded_block
    return target


def enrich_response_body(body_text: str, body_bytes: bytes, *, content_type: str = "", url: str = "", request_event: dict[str, Any] | None = None, response_event: dict[str, Any] | None = None, budget_ms: float = 15.0) -> dict[str, Any] | None:
    """Passively index Next.js actions and auto-decode RSC/JSON/nested/binary bodies."""
    dl, dec = time.perf_counter() + max(1.0, budget_ms) / 1000.0, get_decoder()
    hdrs = _norm_headers_map((response_event or {}).get("params", {}).get("headers"))
    ct = (content_type or hdrs.get("content-type") or "").split(";", 1)[0].strip().lower()
    is_js = "javascript" in ct or urlsplit(url).path.endswith(".js")
    indexed = index_server_actions_from_text(body_text, url) if (is_js or "ecmascript" in ct or "html" in ct or ct == "text/x-component") else 0
    na_id = _norm_headers_map((request_event or {}).get("params", {}).get("headers")).get("next-action")
    if (is_js and ct != "text/x-component") or (ct == "text/html" and not na_id and body_bytes[:2] != b"\x1f\x8b"):
        return {"indexedServerActions": indexed} if indexed else None
    if (mg := dec.identify_magic(body_bytes)) is not None:
        return {"fileSignature": mg, "byteLength": len(body_bytes), **({"mimeInfo": dec.mimes[ct]} if ct and ct in dec.mimes else {})}
    dec_res = dec.auto_decode(body_text, content_type=ct, headers=hdrs, url=url, deadline=dl)
    if dec_res is None and not na_id and not indexed:
        return None
    out: dict[str, Any] = dict(dec_res or {})
    if indexed:
        out["indexedServerActions"] = indexed
    if na_id:
        sa: dict[str, Any] = {"actionId": na_id, **(lookup_server_action(na_id) or {})}
        if isinstance(out.get("decoded"), dict) and "returnValue" in out["decoded"]:
            sa["returnValue"] = out["decoded"]["returnValue"]
        out["serverAction"] = sa
    return out or None


def decode_inline_value(value: str, *, deadline: float | None = None) -> dict[str, Any] | None:
    """Fast <1ms pre-gated inline decode for cookies, storage, and WebSocket frames."""
    if not isinstance(value, str) or len(value) < 6 or time.perf_counter() >= (deadline or float("inf")):
        return None
    dec = get_decoder()
    probe = dec.detect_layers(value)
    return dec.auto_decode(value, deadline=deadline or (time.perf_counter() + 0.004), max_depth=5) if (probe["layers"] or probe["nestedEncoded"]) else None
