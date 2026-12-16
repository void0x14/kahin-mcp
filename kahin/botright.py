"""botright.py — Botright-derived capabilities integrated natively into Kahin.

Provides engine-agnostic primitives ported from void0x14/Botright and adapted
for VoidChrome (External CDP) and Mirage (Camoufox/Juggler):

- Multi-format proxy parsing (``ip:port``, ``ip:port:user:pass``,
  ``user:pass:ip:port``, ``user:pass@ip:port``, ``scheme://...``)
- Multi-provider resilient IP + GeoIP lookup with 240+ ISO-3166 -> BCP-47
  locale mapping (fixing upstream non-standard codes like ``tu-TR`` -> ``tr-TR``)
- UA version alignment (``adjust_browser_version``) and full Client Hints
  ``userAgentMetadata`` synthesis for dual Emulation+Network CDP override
- ``HumanCursor`` Bernstein Bezier + Gaussian distortion + ``easeOutQuad``
  trajectory generator (pure Python, bounded, seed-able)
- Live ``user_action_layer`` canvas overlay (visual mouse/click trail)
- Bounded LRU ``ResponseCacheStore`` + ``IMAGE_BLOCK_PATTERNS``
- Curated ``STEALTH_CHROME_FLAGS`` (WebRTC non-proxied UDP guard, canvas noise,
  automation flag suppression — never ``--disable-gpu`` or ``--user-data-dir``)
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import copy
import json
import math
import random
import re
from typing import Any
from urllib.parse import quote, unquote, urlparse

import httpx

_SUPPORTED_SCHEMES = frozenset({"http", "https", "socks4", "socks5"})

# Complete ISO-3166-1 alpha-2 -> (BCP-47 locale, ISO-639-1 language) map.
# Upstream Botright used several non-standard prefixes (tu-TR, sp-ES, jp-JP,
# po-BR, sw-SE, ce-CZ); every entry here uses standard BCP-47 tags.
COUNTRY_TO_LOCALE: dict[str, tuple[str, str]] = {
    "AD": ("ca-AD", "ca"), "AE": ("ar-AE", "ar"), "AF": ("fa-AF", "fa"),
    "AG": ("en-AG", "en"), "AI": ("en-AI", "en"), "AL": ("sq-AL", "sq"),
    "AM": ("hy-AM", "hy"), "AO": ("pt-AO", "pt"), "AR": ("es-AR", "es"),
    "AS": ("en-AS", "en"), "AT": ("de-AT", "de"), "AU": ("en-AU", "en"),
    "AW": ("nl-AW", "nl"), "AX": ("sv-AX", "sv"), "AZ": ("az-AZ", "az"),
    "BA": ("bs-BA", "bs"), "BB": ("en-BB", "en"), "BD": ("bn-BD", "bn"),
    "BE": ("nl-BE", "nl"), "BF": ("fr-BF", "fr"), "BG": ("bg-BG", "bg"),
    "BH": ("ar-BH", "ar"), "BI": ("fr-BI", "fr"), "BJ": ("fr-BJ", "fr"),
    "BM": ("en-BM", "en"), "BN": ("ms-BN", "ms"), "BO": ("es-BO", "es"),
    "BQ": ("nl-BQ", "nl"), "BR": ("pt-BR", "pt"), "BS": ("en-BS", "en"),
    "BT": ("dz-BT", "dz"), "BV": ("nb-BV", "nb"), "BW": ("en-BW", "en"),
    "BY": ("be-BY", "be"), "BZ": ("en-BZ", "en"), "CA": ("en-CA", "en"),
    "CC": ("en-CC", "en"), "CD": ("fr-CD", "fr"), "CF": ("fr-CF", "fr"),
    "CG": ("fr-CG", "fr"), "CH": ("de-CH", "de"), "CI": ("fr-CI", "fr"),
    "CK": ("en-CK", "en"), "CL": ("es-CL", "es"), "CM": ("fr-CM", "fr"),
    "CN": ("zh-CN", "zh"), "CO": ("es-CO", "es"), "CR": ("es-CR", "es"),
    "CU": ("es-CU", "es"), "CV": ("pt-CV", "pt"), "CW": ("nl-CW", "nl"),
    "CX": ("en-CX", "en"), "CY": ("el-CY", "el"), "CZ": ("cs-CZ", "cs"),
    "DE": ("de-DE", "de"), "DJ": ("fr-DJ", "fr"), "DK": ("da-DK", "da"),
    "DM": ("en-DM", "en"), "DO": ("es-DO", "es"), "DZ": ("ar-DZ", "ar"),
    "EC": ("es-EC", "es"), "EE": ("et-EE", "et"), "EG": ("ar-EG", "ar"),
    "EH": ("ar-EH", "ar"), "ER": ("ti-ER", "ti"), "ES": ("es-ES", "es"),
    "ET": ("am-ET", "am"), "FI": ("fi-FI", "fi"), "FJ": ("en-FJ", "en"),
    "FK": ("en-FK", "en"), "FM": ("en-FM", "en"), "FO": ("fo-FO", "fo"),
    "FR": ("fr-FR", "fr"), "GA": ("fr-GA", "fr"), "GB": ("en-GB", "en"),
    "GD": ("en-GD", "en"), "GE": ("ka-GE", "ka"), "GF": ("fr-GF", "fr"),
    "GG": ("en-GG", "en"), "GH": ("en-GH", "en"), "GI": ("en-GI", "en"),
    "GL": ("kl-GL", "kl"), "GM": ("en-GM", "en"), "GN": ("fr-GN", "fr"),
    "GP": ("fr-GP", "fr"), "GQ": ("es-GQ", "es"), "GR": ("el-GR", "el"),
    "GS": ("en-GS", "en"), "GT": ("es-GT", "es"), "GU": ("en-GU", "en"),
    "GW": ("pt-GW", "pt"), "GY": ("en-GY", "en"), "HK": ("zh-HK", "zh"),
    "HM": ("en-HM", "en"), "HN": ("es-HN", "es"), "HR": ("hr-HR", "hr"),
    "HT": ("fr-HT", "fr"), "HU": ("hu-HU", "hu"), "ID": ("id-ID", "id"),
    "IE": ("en-IE", "en"), "IL": ("he-IL", "he"), "IM": ("en-IM", "en"),
    "IN": ("en-IN", "en"), "IO": ("en-IO", "en"), "IQ": ("ar-IQ", "ar"),
    "IR": ("fa-IR", "fa"), "IS": ("is-IS", "is"), "IT": ("it-IT", "it"),
    "JE": ("en-JE", "en"), "JM": ("en-JM", "en"), "JO": ("ar-JO", "ar"),
    "JP": ("ja-JP", "ja"), "KE": ("en-KE", "en"), "KG": ("ky-KG", "ky"),
    "KH": ("km-KH", "km"), "KI": ("en-KI", "en"), "KM": ("ar-KM", "ar"),
    "KN": ("en-KN", "en"), "KP": ("ko-KP", "ko"), "KR": ("ko-KR", "ko"),
    "KW": ("ar-KW", "ar"), "KY": ("en-KY", "en"), "KZ": ("kk-KZ", "kk"),
    "LA": ("lo-LA", "lo"), "LB": ("ar-LB", "ar"), "LC": ("en-LC", "en"),
    "LI": ("de-LI", "de"), "LK": ("si-LK", "si"), "LR": ("en-LR", "en"),
    "LS": ("en-LS", "en"), "LT": ("lt-LT", "lt"), "LU": ("fr-LU", "fr"),
    "LV": ("lv-LV", "lv"), "LY": ("ar-LY", "ar"), "MA": ("ar-MA", "ar"),
    "MC": ("fr-MC", "fr"), "MD": ("ro-MD", "ro"), "ME": ("sr-ME", "sr"),
    "MG": ("fr-MG", "fr"), "MH": ("en-MH", "en"), "MK": ("mk-MK", "mk"),
    "ML": ("fr-ML", "fr"), "MM": ("my-MM", "my"), "MN": ("mn-MN", "mn"),
    "MO": ("zh-MO", "zh"), "MP": ("en-MP", "en"), "MQ": ("fr-MQ", "fr"),
    "MR": ("ar-MR", "ar"), "MS": ("en-MS", "en"), "MT": ("mt-MT", "mt"),
    "MU": ("en-MU", "en"), "MV": ("dv-MV", "dv"), "MW": ("en-MW", "en"),
    "MX": ("es-MX", "es"), "MY": ("ms-MY", "ms"), "MZ": ("pt-MZ", "pt"),
    "NA": ("en-NA", "en"), "NC": ("fr-NC", "fr"), "NE": ("fr-NE", "fr"),
    "NF": ("en-NF", "en"), "NG": ("en-NG", "en"), "NI": ("es-NI", "es"),
    "NL": ("nl-NL", "nl"), "NO": ("nb-NO", "nb"), "NP": ("ne-NP", "ne"),
    "NR": ("en-NR", "en"), "NU": ("en-NU", "en"), "NZ": ("en-NZ", "en"),
    "OM": ("ar-OM", "ar"), "PA": ("es-PA", "es"), "PE": ("es-PE", "es"),
    "PF": ("fr-PF", "fr"), "PG": ("en-PG", "en"), "PH": ("en-PH", "en"),
    "PK": ("ur-PK", "ur"), "PL": ("pl-PL", "pl"), "PM": ("fr-PM", "fr"),
    "PN": ("en-PN", "en"), "PR": ("es-PR", "es"), "PS": ("ar-PS", "ar"),
    "PT": ("pt-PT", "pt"), "PW": ("en-PW", "en"), "PY": ("es-PY", "es"),
    "QA": ("ar-QA", "ar"), "RE": ("fr-RE", "fr"), "RO": ("ro-RO", "ro"),
    "RS": ("sr-RS", "sr"), "RU": ("ru-RU", "ru"), "RW": ("rw-RW", "rw"),
    "SA": ("ar-SA", "ar"), "SB": ("en-SB", "en"), "SC": ("fr-SC", "fr"),
    "SD": ("ar-SD", "ar"), "SE": ("sv-SE", "sv"), "SG": ("en-SG", "en"),
    "SH": ("en-SH", "en"), "SI": ("sl-SI", "sl"), "SJ": ("nb-SJ", "nb"),
    "SK": ("sk-SK", "sk"), "SL": ("en-SL", "en"), "SM": ("it-SM", "it"),
    "SN": ("fr-SN", "fr"), "SO": ("so-SO", "so"), "SR": ("nl-SR", "nl"),
    "SS": ("en-SS", "en"), "ST": ("pt-ST", "pt"), "SV": ("es-SV", "es"),
    "SX": ("nl-SX", "nl"), "SY": ("ar-SY", "ar"), "SZ": ("en-SZ", "en"),
    "TC": ("en-TC", "en"), "TD": ("fr-TD", "fr"), "TF": ("fr-TF", "fr"),
    "TG": ("fr-TG", "fr"), "TH": ("th-TH", "th"), "TJ": ("tg-TJ", "tg"),
    "TK": ("en-TK", "en"), "TL": ("pt-TL", "pt"), "TM": ("tk-TM", "tk"),
    "TN": ("ar-TN", "ar"), "TO": ("en-TO", "en"), "TR": ("tr-TR", "tr"),
    "TT": ("en-TT", "en"), "TV": ("en-TV", "en"), "TW": ("zh-TW", "zh"),
    "TZ": ("sw-TZ", "sw"), "UA": ("uk-UA", "uk"), "UG": ("en-UG", "en"),
    "UM": ("en-UM", "en"), "US": ("en-US", "en"), "UY": ("es-UY", "es"),
    "UZ": ("uz-UZ", "uz"), "VA": ("it-VA", "it"), "VC": ("en-VC", "en"),
    "VE": ("es-VE", "es"), "VG": ("en-VG", "en"), "VI": ("en-VI", "en"),
    "VN": ("vi-VN", "vi"), "VU": ("bi-VU", "bi"), "WF": ("fr-WF", "fr"),
    "WS": ("en-WS", "en"), "XK": ("sq-XK", "sq"), "YE": ("ar-YE", "ar"),
    "YT": ("fr-YT", "fr"), "ZA": ("en-ZA", "en"), "ZM": ("en-ZM", "en"),
    "ZW": ("en-ZW", "en"),
}

# Image URL patterns for CDP Network.setBlockedURLs and route blockers.
IMAGE_BLOCK_PATTERNS: tuple[str, ...] = (
    "*.apng", "*.apng?*",
    "*.avif", "*.avif?*",
    "*.gif", "*.gif?*",
    "*.ico", "*.ico?*",
    "*.jpeg", "*.jpeg?*",
    "*.jfif", "*.jfif?*",
    "*.jpg", "*.jpg?*",
    "*.pjpeg", "*.pjpeg?*",
    "*.pjp", "*.pjp?*",
    "*.png", "*.png?*",
    "*.svg", "*.svg?*",
    "*.webp", "*.webp?*",
)

CACHEABLE_RESOURCE_TYPES: frozenset[str] = frozenset(
    {"document", "stylesheet", "image", "media", "font", "manifest", "script"}
)

# Botright-curated Chromium stealth/performance flags for VoidChrome.
STEALTH_CHROME_FLAGS: tuple[str, ...] = (
    "--disable-blink-features=AutomationControlled",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--fingerprinting-canvas-image-data-noise",
    "--ignore-gpu-blocklist",
    "--no-pings",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-background-networking",
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-ipc-flooding-protection",
    "--disable-domain-reliability",
    "--disable-client-side-phishing-detection",
    "--disable-hang-monitor",
    "--disable-popup-blocking",
    "--disable-prompt-on-repost",
    "--disable-infobars",
    "--disable-session-crashed-bubble",
    "--autoplay-policy=no-user-gesture-required",
    "--force-color-profile=srgb",
    "--font-render-hinting=none",
    "--enable-async-dns",
    "--enable-tcp-fast-open",
    "--blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4",
)

# Botright user-action-layer visual canvas overlay (idempotent, pointer-events:none).
USER_ACTION_LAYER_JS = r"""
(() => {
  if (window.__kahin_action_layer_installed) {
    return { installed: true, already: true };
  }
  const mount = () => {
    if (!document.body || document.querySelector('canvas[data-kahin-action-layer="1"]')) return;
    const c = document.createElement("canvas");
    c.dataset.kahinActionLayer = "1";
    const resize = () => {
      c.width = window.innerWidth;
      c.height = window.innerHeight;
      c.style.width = window.innerWidth + "px";
      c.style.height = window.innerHeight + "px";
    };
    c.style.userSelect = "none";
    c.style.pointerEvents = "none";
    c.style.position = "fixed";
    c.style.left = "0px";
    c.style.top = "0px";
    c.style.zIndex = "2147483647";
    resize();
    document.body.appendChild(c);
    const ctx = c.getContext("2d");
    const drawDot = (x, y, r, color) => {
      if (!ctx) return;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2, false);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.closePath();
    };
    const onMove = (e) => drawDot(e.clientX, e.clientY, 3, "rgba(0,200,83,0.75)");
    const onDown = (e) => drawDot(e.clientX, e.clientY, 13, "rgba(0,0,0,0.65)");
    const onUp = (e) => drawDot(e.clientX, e.clientY, 8, "rgba(33,150,243,0.8)");
    window.addEventListener("resize", resize, { passive: true });
    document.addEventListener("mousemove", onMove, { passive: true });
    document.addEventListener("mousedown", onDown, { passive: true });
    document.addEventListener("mouseup", onUp, { passive: true });
    window.__kahin_action_layer_cleanup = () => {
      window.removeEventListener("resize", resize);
      document.removeEventListener("mousemove", onMove);
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("mouseup", onUp);
      c.remove();
      delete window.__kahin_action_layer_installed;
      delete window.__kahin_action_layer_cleanup;
    };
  };
  window.__kahin_action_layer_installed = true;
  if (document.body) {
    mount();
  } else {
    window.addEventListener("DOMContentLoaded", mount, { once: true });
  }
  return { installed: true, already: false };
})()
"""

USER_ACTION_LAYER_REMOVE_JS = r"""
(() => {
  if (typeof window.__kahin_action_layer_cleanup === "function") {
    window.__kahin_action_layer_cleanup();
    return { removed: true };
  }
  const c = document.querySelector('canvas[data-kahin-action-layer="1"]');
  if (c) c.remove();
  delete window.__kahin_action_layer_installed;
  return { removed: Boolean(c) };
})()
"""


def country_to_locale(country_code: str | None) -> tuple[str, str]:
    """Map an ISO-3166 alpha-2 country code to ``(bcp47_locale, lang_code)``."""
    code = (country_code or "").strip().upper()
    return COUNTRY_TO_LOCALE.get(code, ("en-US", "en"))


@dataclass(frozen=True)
class ParsedProxy:
    scheme: str
    host: str
    port: int
    username: str | None = None
    password: str | None = None

    @property
    def url(self) -> str:
        if self.username is not None:
            u = quote(self.username, safe="")
            p = quote(self.password or "", safe="")
            return f"{self.scheme}://{u}:{p}@{self.host}:{self.port}"
        return f"{self.scheme}://{self.host}:{self.port}"

    @property
    def redacted(self) -> str:
        return f"{self.scheme}://{self.host}:{self.port}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "scheme": self.scheme,
            "host": self.host,
            "port": self.port,
            "has_auth": self.username is not None,
            "redacted": self.redacted,
        }


def parse_proxy_string(raw: str) -> ParsedProxy:
    """Parse standard URL or Botright shorthand proxy strings.

    Supported formats:
    - ``scheme://[user:pass@]host:port`` (http, https, socks4, socks5)
    - ``host:port``
    - ``user:pass@host:port`` or ``host:port@user:pass``
    - ``host:port:user:pass`` or ``user:pass:host:port``
    """
    text = (raw or "").strip()
    if not text:
        raise ValueError("proxy URL must not be empty")
    if any(ch.isspace() or ord(ch) < 32 for ch in text):
        raise ValueError("proxy URL must not contain whitespace or control characters")

    if "://" in text:
        parsed = urlparse(text)
        if parsed.scheme not in _SUPPORTED_SCHEMES:
            raise ValueError(
                f"unsupported proxy scheme {parsed.scheme!r}; use http, https, socks4 or socks5"
            )
        if not parsed.hostname:
            raise ValueError("proxy URL is missing a host")
        port = parsed.port
        if port is None:
            port = 80 if parsed.scheme == "http" else (443 if parsed.scheme == "https" else None)
        if port is None or not (1 <= port <= 65535):
            raise ValueError("proxy URL has an invalid port")
        return ParsedProxy(
            scheme=parsed.scheme,
            host=parsed.hostname,
            port=port,
            username=unquote(parsed.username) if parsed.username is not None else None,
            password=unquote(parsed.password) if parsed.password is not None else None,
        )

    # Shorthand formats (Botright ProxyManager compatibility)
    if "@" in text:
        left, right = text.split("@", 1)
        lparts = left.split(":")
        rparts = right.split(":")
        if len(lparts) == 2 and len(rparts) == 2:
            if rparts[1].isdigit():
                host, port_s, user, pw = rparts[0], rparts[1], lparts[0], lparts[1]
            elif lparts[1].isdigit():
                host, port_s, user, pw = lparts[0], lparts[1], rparts[0], rparts[1]
            else:
                raise ValueError("proxy shorthand has no numeric port")
            port = int(port_s)
            if not host or not (1 <= port <= 65535):
                raise ValueError("proxy shorthand has invalid host/port")
            return ParsedProxy("http", host, port, user, pw)
        raise ValueError("unsupported proxy shorthand format")

    parts = text.split(":")
    if len(parts) == 2 and parts[1].isdigit():
        port = int(parts[1])
        if not parts[0] or not (1 <= port <= 65535):
            raise ValueError("proxy shorthand has invalid host/port")
        return ParsedProxy("http", parts[0], port)
    if len(parts) == 4:
        if parts[1].isdigit():
            host, port_s, user, pw = parts[0], parts[1], parts[2], parts[3]
        elif parts[3].isdigit():
            user, pw, host, port_s = parts[0], parts[1], parts[2], parts[3]
        else:
            raise ValueError("proxy shorthand has no numeric port")
        port = int(port_s)
        if not host or not (1 <= port <= 65535):
            raise ValueError("proxy shorthand has invalid host/port")
        return ParsedProxy("http", host, port, user, pw)

    raise ValueError("unsupported proxy format")


_IP_APIS: tuple[str, ...] = (
    "https://api.ipify.org/?format=json",
    "https://api.myip.com/",
    "https://get.geojs.io/v1/ip.json",
    "https://api.ip.sb/jsonip",
)

_GEO_APIS: tuple[tuple[str, tuple[str, str, str, str, str, str]], ...] = (
    ("https://ipapi.co/{ip}/json/", ("country_name", "country_code", "city", "latitude", "longitude", "timezone")),
    ("http://ip-api.com/json/{ip}", ("country", "countryCode", "city", "lat", "lon", "timezone")),
    ("https://get.geojs.io/v1/ip/geo/{ip}.json", ("country", "country_code", "city", "latitude", "longitude", "timezone")),
    ("https://ipwho.is/{ip}", ("country", "country_code", "city", "latitude", "longitude", "timezone")),
)


def _to_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, str):
        try:
            f = float(value.strip())
            return f if math.isfinite(f) else None
        except ValueError:
            return None
    return None


def resolve_ip_and_geo(proxy: str | None = None, timeout: float = 6.0) -> dict[str, Any]:
    """Resolve exit IP and geo metadata with multi-provider fallback.

    When ``proxy`` is provided (any Botright or URL format), exit IP is probed
    THROUGH the proxy; when omitted, resolves the direct egress IP. Always
    attaches BCP-47 ``locale`` and ``language_code`` from ``COUNTRY_TO_LOCALE``.
    """
    parsed: ParsedProxy | None = None
    if proxy and proxy.strip():
        try:
            parsed = parse_proxy_string(proxy)
        except ValueError as exc:
            return {"error": str(exc), "code": "proxy_resolve_failed", "proxy": "<invalid>"}

    client_kwargs: dict[str, Any] = {"timeout": timeout}
    if parsed is not None:
        client_kwargs["proxy"] = parsed.url

    ip = ""
    try:
        with httpx.Client(**client_kwargs) as egress_client:
            for url in _IP_APIS:
                try:
                    resp = egress_client.get(url)
                    if resp.status_code != 200 or len(resp.content) > 65536:
                        continue
                    data = resp.json()
                    cand = data.get("ip") if isinstance(data, dict) else None
                    if isinstance(cand, str) and cand.strip():
                        ip = cand.strip()[:64]
                        break
                except Exception:
                    continue
    except Exception as exc:
        return {
            "error": f"egress IP resolution failed ({type(exc).__name__})",
            "code": "proxy_resolve_failed",
            "proxy": parsed.redacted if parsed else None,
        }

    if not ip:
        return {
            "error": "could not determine egress IP from any provider",
            "code": "proxy_resolve_failed",
            "proxy": parsed.redacted if parsed else None,
        }

    geo: dict[str, Any] | None = None
    with httpx.Client(timeout=timeout) as geo_client:
        for tmpl, keys in _GEO_APIS:
            try:
                resp = geo_client.get(tmpl.format(ip=ip))
                if resp.status_code != 200 or len(resp.content) > 65536:
                    continue
                data = resp.json()
                if not isinstance(data, dict):
                    continue
                if data.get("error") or data.get("status") == "fail" or data.get("success") is False:
                    continue
                k_country, k_cc, k_city, k_lat, k_lon, k_tz = keys
                cc = str(data.get(k_cc) or "").strip().upper()[:8]
                tz = data.get(k_tz)
                if isinstance(tz, dict):
                    tz = tz.get("id")
                tz_s = str(tz or "").strip()[:128]
                if not cc and not tz_s:
                    continue
                locale, lang = country_to_locale(cc)
                geo = {
                    "ip": ip,
                    "country_name": str(data.get(k_country) or "")[:128],
                    "country_code": cc,
                    "city": str(data.get(k_city) or "")[:128],
                    "latitude": _to_float(data.get(k_lat)),
                    "longitude": _to_float(data.get(k_lon)),
                    "timezone": tz_s,
                    "locale": locale,
                    "language_code": lang,
                }
                break
            except Exception:
                continue

    if geo is None:
        return {
            "error": "could not resolve GeoIP from any provider",
            "code": "proxy_resolve_failed",
            "ip": ip,
            "proxy": parsed.redacted if parsed else None,
        }
    return geo


def adjust_browser_version(user_agent: str, browser_type: str, browser_version: str) -> str:
    """Align the browser token version inside a User-Agent string."""
    parts = [p for p in browser_version.strip().split(".") if p]
    if not parts:
        return user_agent
    padded = (parts[:2] + ["0", "0"])[:4] if len(parts) <= 2 else parts[:4]
    target_ver = ".".join(padded)
    token_re = re.compile(rf"\b{re.escape(browser_type)}/[0-9.]+\b", re.IGNORECASE)
    if not token_re.search(user_agent):
        return user_agent
    return token_re.sub(f"{browser_type}/{target_ver}", user_agent, count=1)


_NAV_HINTS_PLATFORM = {
    "Windows": "Win32",
    "macOS": "MacIntel",
    "Linux": "Linux x86_64",
    "Android": "Linux armv8l",
}


def build_ua_client_hints(
    user_agent: str,
    *,
    platform: str = "Linux",
    architecture: str = "x86",
    bitness: str = "64",
    platform_version: str = "6.6.0",
    model: str = "",
    mobile: bool = False,
    full_version: str | None = None,
    accept_language: str = "en-US",
) -> dict[str, Any]:
    """Build CDP ``setUserAgentOverride`` payload with consistent Client Hints."""
    m = re.search(r"Chrome/([0-9]+(?:\.[0-9]+)*)", user_agent)
    detected_full = m.group(1) if m else "150.0.0.0"
    ver_full = (full_version or detected_full).strip()
    major = ver_full.split(".")[0] or "150"
    brands = [
        {"brand": "Chromium", "version": major},
        {"brand": "Google Chrome", "version": major},
        {"brand": "Not_A Brand", "version": "99"},
    ]
    full_version_list = [
        {"brand": "Chromium", "version": ver_full},
        {"brand": "Google Chrome", "version": ver_full},
        {"brand": "Not_A Brand", "version": "99.0.0.0"},
    ]
    return {
        "userAgent": user_agent,
        "acceptLanguage": accept_language,
        "platform": _NAV_HINTS_PLATFORM.get(platform, platform),
        "userAgentMetadata": {
            "brands": brands,
            "fullVersionList": full_version_list,
            "fullVersion": ver_full,
            "platform": platform,
            "platformVersion": platform_version,
            "architecture": architecture,
            "model": model,
            "mobile": bool(mobile),
            "bitness": bitness,
        },
    }

# --- Fingerprint masking (Botright Faker + chrome-fingerprints port) --------
#
# Botright generated the fingerprint at launch time: it picked one real Chrome
# profile from chrome-fingerprints, then fed the UA + Client Hints into context
# options and CDP. Kahin attaches to an already-running Chrome, so the same
# profile is applied through Emulation.* plus an init script instead.

_FP_GENERATOR: Any = None


def chrome_fingerprint(index: int | None = None) -> dict[str, Any]:
    """Return one real Chrome fingerprint profile as a plain dict.

    index selects a row deterministically; None draws at random.
    chrome-fingerprints treats index 0 as random, so callers use 1-based
    indexes. The dataset decompresses once (about 2s) and is then cached.
    """
    global _FP_GENERATOR
    try:
        from chrome_fingerprints import FingerprintGenerator
    except ImportError as exc:  # pragma: no cover - install-time guard
        raise RuntimeError(
            "chrome-fingerprints is not installed in this venv; run "
            "uv pip install 'chrome-fingerprints==1.1'"
        ) from exc
    if _FP_GENERATOR is None:
        _FP_GENERATOR = FingerprintGenerator()
    from dataclasses import asdict

    return asdict(_FP_GENERATOR.get_fingerprint(index))

def align_fingerprint_version(fp: dict[str, Any], version: str) -> dict[str, Any]:
    """Rewrite a profile's Chrome version to the running engine's version.

    chrome-fingerprints was collected on older Chrome builds. Keeping a 2023
    UA on a 2026 binary is a louder signal than a stale GPU string, so the
    caller can pin UA, Client Hints and brand versions to the real product
    version while leaving platform, screen, timezone and GPU intact.
    """
    aligned = copy.deepcopy(fp)
    nav = aligned["navigator"]
    major = version.split(".")[0]

    def swap(text: str) -> str:
        return re.sub(r"Chrome/[0-9]+(?:\.[0-9]+)*", f"Chrome/{version}", text)

    nav["user_agent"] = swap(nav["user_agent"])
    nav["app_version"] = swap(nav["app_version"])
    nav["full_version"] = version
    for entry in nav["full_version_list"]:
        brand = entry.get("brand", "")
        if "Chrome" in brand or "Chromium" in brand:
            entry["version"] = version
    for entry in nav["brands"]:
        brand = entry.get("brand", "")
        if "Chrome" in brand or "Chromium" in brand:
            entry["version"] = major
    return aligned



def fingerprint_summary(fp: dict[str, Any]) -> dict[str, Any]:
    """Compact, human-readable view of a fingerprint profile."""
    nav = fp["navigator"]
    screen = fp["screen"]
    webgl = fp["webgl"]
    return {
        "user_agent": nav["user_agent"],
        "platform": nav["platform"]["name"],
        "platform_version": nav["platform"]["version"],
        "brands": nav["brands"],
        "hardware_concurrency": fp["hardware_concurrency"],
        "device_memory": fp["device_memory"],
        "do_not_track": fp["do_not_track"],
        "screen": {
            key: screen[key]
            for key in (
                "width",
                "height",
                "avail_width",
                "avail_height",
                "color_depth",
                "pixel_depth",
                "avail_left",
                "avail_top",
                "device_pixel_ratio",
            )
        },
        "webgl": {"vendor": webgl["unmasked_vendor"], "renderer": webgl["unmasked_renderer"]},
        "plugins": len(fp["plugins"]),
        "fonts": len(fp["fonts"]),
    }


def fingerprint_ua_override(
    fp: dict[str, Any], *, locale: str = "en-US", mobile: bool | None = None
) -> dict[str, Any]:
    """CDP setUserAgentOverride payload built from the profile itself."""
    nav = fp["navigator"]
    platform = nav["platform"]
    return {
        "userAgent": nav["user_agent"],
        "acceptLanguage": locale,
        "platform": _NAV_HINTS_PLATFORM.get(platform["name"], platform["name"]),
        "userAgentMetadata": {
            "brands": nav["brands"],
            "fullVersionList": nav["full_version_list"],
            "fullVersion": nav["full_version"],
            "platform": platform["name"],
            "platformVersion": platform["version"],
            "architecture": platform["architecture"],
            "model": platform["model"],
            "mobile": bool(mobile),
            "bitness": platform["bitness"],
            "wow64": bool(platform.get("wow64", False)),
        },
    }


def fingerprint_js(fp: dict[str, Any], *, locale: str = "en-US") -> str:
    """Init script that pins the JS-visible surface of a fingerprint profile.

    CDP covers UA, Client Hints, screen metrics and locale; this script covers
    what Emulation has no command for. Properties are defined with getters so
    page code that re-reads them keeps seeing the same values.
    """
    nav = fp["navigator"]
    screen = fp["screen"]
    webgl = fp["webgl"]
    payload = {
        "userAgent": nav["user_agent"],
        "appVersion": nav["app_version"],
        "appName": nav["app_name"],
        "product": nav["product"],
        "vendor": nav["vendor"],
        "platform": _NAV_HINTS_PLATFORM.get(nav["platform"]["name"], nav["platform"]["name"]),
        "language": locale,
        "languages": [locale, locale.split("-")[0]],
        "pdfViewerEnabled": bool(nav["pdf_viewer_enabled"]),
        "hardwareConcurrency": fp["hardware_concurrency"],
        "deviceMemory": fp["device_memory"],
        "doNotTrack": "1" if fp["do_not_track"] else None,
        "screen": {
            "width": screen["width"],
            "height": screen["height"],
            "availWidth": screen["avail_width"],
            "availHeight": screen["avail_height"],
            "colorDepth": screen["color_depth"],
            "pixelDepth": screen["pixel_depth"],
            "availLeft": screen["avail_left"],
            "availTop": screen["avail_top"],
            "outerWidth": screen["width"],
            "outerHeight": screen["height"],
        },
        "devicePixelRatio": screen["device_pixel_ratio"],
        "webglVendor": webgl["unmasked_vendor"],
        "webglRenderer": webgl["unmasked_renderer"],
    }
    return (
        "(() => {\n"
        "  const fp = " + json.dumps(payload, ensure_ascii=False) + ";\n"
        "  const def = (target, prop, value) => {\n"
        "    try { Object.defineProperty(target, prop, {get: () => value, configurable: true}); } catch (e) {}\n"
        "  };\n"
        "  def(Navigator.prototype, 'userAgent', fp.userAgent);\n"
        "  def(Navigator.prototype, 'appVersion', fp.appVersion);\n"
        "  def(Navigator.prototype, 'appName', fp.appName);\n"
        "  def(Navigator.prototype, 'product', fp.product);\n"
        "  def(Navigator.prototype, 'vendor', fp.vendor);\n"
        "  def(Navigator.prototype, 'platform', fp.platform);\n"
        "  def(Navigator.prototype, 'language', fp.language);\n"
        "  def(Navigator.prototype, 'languages', fp.languages);\n"
        "  def(Navigator.prototype, 'pdfViewerEnabled', fp.pdfViewerEnabled);\n"
        "  def(Navigator.prototype, 'hardwareConcurrency', fp.hardwareConcurrency);\n"
        "  def(Navigator.prototype, 'deviceMemory', fp.deviceMemory);\n"
        "  def(Navigator.prototype, 'doNotTrack', fp.doNotTrack);\n"
        "  def(Navigator.prototype, 'webdriver', false);\n"
        "  def(Screen.prototype, 'width', fp.screen.width);\n"
        "  def(Screen.prototype, 'height', fp.screen.height);\n"
        "  def(Screen.prototype, 'availWidth', fp.screen.availWidth);\n"
        "  def(Screen.prototype, 'availHeight', fp.screen.availHeight);\n"
        "  def(Screen.prototype, 'colorDepth', fp.screen.colorDepth);\n"
        "  def(Screen.prototype, 'pixelDepth', fp.screen.pixelDepth);\n"
        "  def(Screen.prototype, 'availLeft', fp.screen.availLeft);\n"
        "  def(Screen.prototype, 'availTop', fp.screen.availTop);\n"
        "  def(window, 'devicePixelRatio', fp.devicePixelRatio);\n"
        "  def(window, 'outerWidth', fp.screen.outerWidth);\n"
        "  def(window, 'outerHeight', fp.screen.outerHeight);\n"
        "  const patchGL = (proto) => {\n"
        "    if (!proto) return;\n"
        "    const original = proto.getParameter;\n"
        "    proto.getParameter = function (p) {\n"
        "      if (p === 37445 || p === 7936) return fp.webglVendor;\n"
        "      if (p === 37446 || p === 7937) return fp.webglRenderer;\n"
        "      return original.apply(this, arguments);\n"
        "    };\n"
        "  };\n"
        "  patchGL(window.WebGLRenderingContext && WebGLRenderingContext.prototype);\n"
        "  patchGL(window.WebGL2RenderingContext && WebGL2RenderingContext.prototype);\n"
        "  return true;\n"
        "})()"
    )


def fingerprint_probe_js() -> str:
    """Measurement probe used to verify what the page actually reports."""
    return (
        "(() => {\n"
        "  let gl = null;\n"
        "  try {\n"
        "    const canvas = document.createElement('canvas');\n"
        "    gl = canvas.getContext('webgl') || canvas.getContext('experimental-webgl');\n"
        "  } catch (e) {}\n"
        "  return {\n"
        "    userAgent: navigator.userAgent,\n"
        "    appVersion: navigator.appVersion,\n"
        "    platform: navigator.platform,\n"
        "    language: navigator.language,\n"
        "    languages: navigator.languages,\n"
        "    hardwareConcurrency: navigator.hardwareConcurrency,\n"
        "    deviceMemory: navigator.deviceMemory,\n"
        "    doNotTrack: navigator.doNotTrack,\n"
        "    webdriver: navigator.webdriver,\n"
        "    screen: {\n"
        "      width: screen.width, height: screen.height,\n"
        "      availWidth: screen.availWidth, availHeight: screen.availHeight,\n"
        "      colorDepth: screen.colorDepth, pixelDepth: screen.pixelDepth,\n"
        "      availLeft: screen.availLeft, availTop: screen.availTop\n"
        "    },\n"
        "    devicePixelRatio: window.devicePixelRatio,\n"
        "    webgl: gl ? {vendor: gl.getParameter(37445), renderer: gl.getParameter(37446)} : null\n"
        "  };\n"
        "})()"
    )




def _ease_out_quad(n: float) -> float:
    n = max(0.0, min(1.0, n))
    return -n * (n - 2.0)


def _binomial(n: int, k: int) -> float:
    return math.comb(n, k)


def humancursor_trajectory(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    target_points: int = 50,
    knots_count: int = 2,
    distortion_mean: float = 1.0,
    distortion_stdev: float = 1.0,
    distortion_freq: float = 0.5,
    seed: int | None = None,
) -> list[tuple[float, float]]:
    """Pure-Python port of Botright/HumanCursor Bernstein Bezier trajectory."""
    rng = random.Random(seed)
    target_points = max(2, min(int(target_points), 150))
    knots_count = max(0, min(int(knots_count), 4))
    distortion_freq = max(0.0, min(float(distortion_freq), 1.0))

    if abs(x1 - x0) < 1e-6 and abs(y1 - y0) < 1e-6:
        return [(float(x0), float(y0)), (float(x1), float(y1))]

    pad = 80.0
    lx, rx = min(x0, x1) - pad, max(x0, x1) + pad
    dy, uy = min(y0, y1) - pad, max(y0, y1) + pad
    knots: list[tuple[float, float]] = [(float(x0), float(y0))]
    for _ in range(knots_count):
        knots.append((rng.uniform(lx, rx), rng.uniform(dy, uy)))
    knots.append((float(x1), float(y1)))

    mid_cnt = max(2, min(int(max(abs(x1 - x0), abs(y1 - y0))), 300))
    deg = len(knots) - 1
    raw_pts: list[tuple[float, float]] = []
    for i in range(mid_cnt):
        t = i / (mid_cnt - 1)
        px = py = 0.0
        for idx, (kx, ky) in enumerate(knots):
            b = _binomial(deg, idx) * (t**idx) * ((1.0 - t) ** (deg - idx))
            px += kx * b
            py += ky * b
        raw_pts.append((px, py))

    distorted: list[tuple[float, float]] = [raw_pts[0]]
    for px, py in raw_pts[1:-1]:
        delta = rng.gauss(distortion_mean, distortion_stdev) if rng.random() < distortion_freq else 0.0
        distorted.append((max(0.0, px), max(0.0, py + delta)))
    distorted.append(raw_pts[-1])

    out: list[tuple[float, float]] = []
    for i in range(target_points):
        idx = int(_ease_out_quad(i / (target_points - 1)) * (len(distorted) - 1))
        px, py = distorted[idx]
        out.append((round(max(0.0, px), 2), round(max(0.0, py), 2)))
    out[0] = (float(x0), float(y0))
    out[-1] = (float(x1), float(y1))
    return out


class ResponseCacheStore:
    """Bounded LRU HTTP response cache inspired by Botright.cache_responses."""

    def __init__(self, max_entries: int = 256, max_entry_bytes: int = 2 * 1024 * 1024) -> None:
        self._max_entries = max(1, int(max_entries))
        self._max_entry_bytes = max(1024, int(max_entry_bytes))
        self._store: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self.enabled: bool = False
        self.hits: int = 0
        self.misses: int = 0
        self.stores: int = 0
        self.evictions: int = 0

    def get(self, url: str) -> dict[str, Any] | None:
        entry = self._store.get(url)
        if entry is None:
            self.misses += 1
            return None
        self._store.move_to_end(url)
        self.hits += 1
        return entry

    def put(self, url: str, *, status: int, headers: list[dict[str, str]], body_b64: str) -> bool:
        if len(body_b64) > (self._max_entry_bytes * 4) // 3:
            return False
        if url in self._store:
            self._store.move_to_end(url)
        elif len(self._store) >= self._max_entries:
            self._store.popitem(last=False)
            self.evictions += 1
        self._store[url] = {"status": int(status), "headers": headers, "body_b64": body_b64}
        self.stores += 1
        return True

    def clear(self) -> int:
        count = len(self._store)
        self._store.clear()
        return count

    def stats(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "entries": len(self._store),
            "max_entries": self._max_entries,
            "hits": self.hits,
            "misses": self.misses,
            "stores": self.stores,
            "evictions": self.evictions,
        }
