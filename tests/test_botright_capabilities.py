"""Tests for Botright-derived capabilities integrated into Kahin."""

from __future__ import annotations

import pytest

from kahin.botright import (
    ResponseCacheStore,
    STEALTH_CHROME_FLAGS,
    adjust_browser_version,
    build_ua_client_hints,
    country_to_locale,
    humancursor_trajectory,
    parse_proxy_string,
)
from kahin.stealth import proxy_env, proxy_juggler_params


def test_parse_proxy_string_all_formats() -> None:
    p1 = parse_proxy_string("1.2.3.4:8080")
    assert (p1.scheme, p1.host, p1.port, p1.username) == ("http", "1.2.3.4", 8080, None)

    p2 = parse_proxy_string("1.2.3.4:8080:alice:secret")
    assert (p2.host, p2.port, p2.username, p2.password) == ("1.2.3.4", 8080, "alice", "secret")

    p3 = parse_proxy_string("alice:secret:1.2.3.4:8080")
    assert (p3.host, p3.port, p3.username, p3.password) == ("1.2.3.4", 8080, "alice", "secret")

    p4 = parse_proxy_string("alice:secret@1.2.3.4:8080")
    assert (p4.host, p4.port, p4.username, p4.password) == ("1.2.3.4", 8080, "alice", "secret")

    p5 = parse_proxy_string("socks5://bob:pw@9.9.9.9:1080")
    assert (p5.scheme, p5.host, p5.port, p5.username) == ("socks5", "9.9.9.9", 1080, "bob")

    assert proxy_env("1.2.3.4:8080:u:p")["HTTPS_PROXY"] == "http://u:p@1.2.3.4:8080"
    assert proxy_juggler_params("1.2.3.4:8080:u:p")["username"] == "u"

    with pytest.raises(ValueError):
        parse_proxy_string("bad-proxy-without-port")


def test_country_to_locale_standard_bcp47() -> None:
    assert country_to_locale("TR") == ("tr-TR", "tr")
    assert country_to_locale("ES") == ("es-ES", "es")
    assert country_to_locale("JP") == ("ja-JP", "ja")
    assert country_to_locale("BR") == ("pt-BR", "pt")
    assert country_to_locale("US") == ("en-US", "en")
    assert country_to_locale("ZZ") == ("en-US", "en")


def test_ua_adjust_and_client_hints() -> None:
    ua = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    aligned = adjust_browser_version(ua, "Chrome", "150.0.7871.114")
    assert "Chrome/150.0.7871.114" in aligned
    hints = build_ua_client_hints(aligned, platform="Linux", accept_language="tr-TR")
    assert hints["platform"] == "Linux x86_64"
    assert hints["acceptLanguage"] == "tr-TR"
    meta = hints["userAgentMetadata"]
    assert meta["fullVersion"] == "150.0.7871.114"
    assert any(b["brand"] == "Google Chrome" and b["version"] == "150" for b in meta["brands"])


def test_humancursor_trajectory_and_response_cache() -> None:
    pts = humancursor_trajectory(10, 20, 400, 300, target_points=40, seed=42)
    assert len(pts) == 40
    assert pts[0] == (10.0, 20.0)
    assert pts[-1] == (400.0, 300.0)

    cache = ResponseCacheStore(max_entries=2)
    assert cache.get("https://a") is None
    assert cache.put("https://a", status=200, headers=[], body_b64="YQ==")
    assert cache.put("https://b", status=200, headers=[], body_b64="Yg==")
    assert cache.get("https://a") is not None  # promotes "a"
    assert cache.put("https://c", status=200, headers=[], body_b64="Yw==")  # evicts "b"
    assert cache.get("https://b") is None
    assert cache.stats()["evictions"] == 1


def test_stealth_chrome_flags_webrtc_and_gpu() -> None:
    joined = " ".join(STEALTH_CHROME_FLAGS)
    assert "--disable-gpu" not in joined
    assert "--user-data-dir" not in joined
    assert "--force-webrtc-ip-handling-policy=disable_non_proxied_udp" in joined
    assert "--disable-blink-features=AutomationControlled" in joined
