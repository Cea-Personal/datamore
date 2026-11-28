"""Real transport option/error gates with synthetic public responses; no broker calls."""
from types import SimpleNamespace

import pytest
from curl_cffi import CurlError, CurlOpt, requests
from curl_cffi.curl import CURL_WRITEFUNC_ERROR

from codex_trading import news
from codex_trading.public_http import failure_code


def cfg(**changes):
    return news.NewsConfig(fxstreet_transport="curl_cffi_chrome120", **changes)


def fake_session(monkeypatch, *, status=200, url=None, chunks=(b"SYNTHETIC_RSS",), error=None):
    calls = {}

    class Session:
        def __init__(self, **options):
            calls["session"] = options

        def __enter__(self):
            return self

        def __exit__(self, *args):
            calls["closed"] = True

        def get(self, endpoint, **options):
            calls["endpoint"], calls["request"] = endpoint, options
            if error is not None:
                raise CurlError("SYNTHETIC_PRIVATE_EXCEPTION_DO_NOT_REPORT", code=error)
            for chunk in chunks:
                result = options["content_callback"](chunk)
                if result == CURL_WRITEFUNC_ERROR:
                    calls["aborted"] = True
                    raise CurlError("synthetic callback abort", code=23)
            return SimpleNamespace(status_code=status, url=url or endpoint)

    monkeypatch.setattr(requests, "Session", Session)
    return calls


def test_fixed_profile_validated_tls_no_proxy_redirects_or_cookie_reuse(monkeypatch):
    import certifi
    calls = fake_session(monkeypatch)
    assert news.fetch(news.ENDPOINTS["fxstreet"], cfg()) == b"SYNTHETIC_RSS"
    assert calls["session"] == {"trust_env": False, "curl_options": {
        CurlOpt.PROXY: "", CurlOpt.NOPROXY: "*"}}
    r = calls["request"]
    assert r["impersonate"] == "chrome120" and r["default_headers"] is True
    assert r["verify"] == certifi.where() and r["allow_redirects"] is False
    assert r["max_redirects"] == 0 and r["timeout"] == 5
    assert r["discard_cookies"] is True and r["accept_encoding"] == "identity"
    assert not {"auth", "cookies", "proxy", "proxy_auth", "cert"} & r.keys()
    assert calls["closed"]


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_redirect_is_unavailable_without_following(monkeypatch, status):
    calls = fake_session(monkeypatch, status=status)
    with pytest.raises(Exception) as error:
        news.fetch(news.ENDPOINTS["fxstreet"], cfg())
    assert failure_code(error.value) == "REDIRECT_DENIED"
    assert calls["request"]["allow_redirects"] is False


@pytest.mark.parametrize("status", [403, 429, 503])
def test_http_failures_remain_truthfully_classified(monkeypatch, status):
    fake_session(monkeypatch, status=status)
    with pytest.raises(Exception) as error:
        news.fetch(news.ENDPOINTS["fxstreet"], cfg())
    assert failure_code(error.value) == f"HTTP_{status}"


@pytest.mark.parametrize(("code", "expected"), [
    (28, "NETWORK_TIMEOUT"), (6, "DNS_LOOKUP_FAILED"),
    (60, "TLS_CERTIFICATE_VERIFY_FAILED"), (51, "TLS_CERTIFICATE_VERIFY_FAILED"),
    (77, "TLS_CERTIFICATE_VERIFY_FAILED"), (83, "TLS_CERTIFICATE_VERIFY_FAILED"),
    (35, "TLS_HANDSHAKE_FAILED"), (7, "NETWORK_CONNECTION_FAILED"),
    (23, "SOURCE_UNAVAILABLE"),
])
def test_transport_errors_are_sanitized_and_never_retry_unverified(monkeypatch, code, expected):
    fake_session(monkeypatch, error=code)
    with pytest.raises(Exception) as error:
        news.fetch(news.ENDPOINTS["fxstreet"], cfg())
    assert failure_code(error.value) == expected
    assert "SYNTHETIC_PRIVATE" not in str(error.value)


def test_response_limit_aborts_curl_callback_before_retaining_oversized_chunk(monkeypatch):
    calls = fake_session(monkeypatch, chunks=(b"a" * 1024, b"b"))
    with pytest.raises(Exception) as error:
        news.fetch(news.ENDPOINTS["fxstreet"], cfg(max_bytes=1024))
    assert failure_code(error.value) == "RESPONSE_TOO_LARGE" and calls["aborted"]


def test_exact_response_limit_is_accepted(monkeypatch):
    fake_session(monkeypatch, chunks=(b"a" * 512, b"b" * 512))
    assert len(news.fetch(news.ENDPOINTS["fxstreet"], cfg(max_bytes=1024))) == 1024


def test_changed_effective_url_is_rejected(monkeypatch):
    fake_session(monkeypatch, url="https://unreviewed.invalid/rss")
    with pytest.raises(Exception) as error:
        news.fetch(news.ENDPOINTS["fxstreet"], cfg())
    assert failure_code(error.value) == "REDIRECT_DENIED"


def test_profile_is_opt_in_and_not_a_general_transport(monkeypatch):
    assert news.NewsConfig().fxstreet_transport == "urllib"
    with pytest.raises(ValueError):
        news.NewsConfig(fxstreet_transport="chrome")
    calls = fake_session(monkeypatch)
    for url in ["https://example.com", news.ENDPOINTS["coindesk"],
                "https://www.fxstreet.com/rss?x=1"]:
        with pytest.raises(Exception) as error:
            news.fetch_fxstreet_browser(url, cfg())
        assert failure_code(error.value) == "ENDPOINT_DENIED"
    assert calls == {}


def test_other_sources_keep_standard_transport(monkeypatch):
    monkeypatch.setattr(news, "fetch_fxstreet_browser", lambda *_: pytest.fail("wrong source"))
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def geturl(self): return news.ENDPOINTS["fed"]
        def read(self, count): return b"SYNTHETIC_STANDARD_RESPONSE"
    opener = SimpleNamespace(open=lambda *a, **kw: Response())
    monkeypatch.setattr(news.urllib.request, "build_opener", lambda *_: opener)
    assert news.fetch(news.ENDPOINTS["fed"], cfg()) == b"SYNTHETIC_STANDARD_RESPONSE"


@pytest.mark.parametrize("version", [None, "0.13.0"])
def test_missing_or_unreviewed_dependency_fails_closed(monkeypatch, version):
    def package_version(_):
        if version is None:
            raise news.importlib.metadata.PackageNotFoundError("curl_cffi")
        return version
    monkeypatch.setattr(news.importlib.metadata, "version", package_version)
    with pytest.raises(Exception) as error:
        news.fetch(news.ENDPOINTS["fxstreet"], cfg())
    assert failure_code(error.value) == "BROWSER_TRANSPORT_UNAVAILABLE"
