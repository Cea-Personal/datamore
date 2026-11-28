import ssl
from types import SimpleNamespace

import pytest
import truststore

from codex_trading import public_http
from codex_trading.calendar.collector import UrllibTransport
from codex_trading.calendar.models import CURRENT_URL
from codex_trading.news import NewsConfig, fetch


def test_windows_uses_native_client_context_without_changing_global_ssl(monkeypatch):
    client = ssl.create_default_context()
    constructors = []
    original = ssl.SSLContext

    def context(protocol):
        constructors.append(protocol)
        return client

    monkeypatch.setattr(public_http, "tls_backend", lambda: "WINDOWS_NATIVE_CRYPTOAPI")
    monkeypatch.setattr(truststore, "SSLContext", context)
    result = public_http.public_ssl_context()
    assert constructors == [ssl.PROTOCOL_TLS_CLIENT]
    assert result is client
    assert result.verify_mode == ssl.CERT_REQUIRED and result.check_hostname
    assert result.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert ssl.SSLContext is original


def test_native_context_failure_cannot_fall_back_to_unverified_context(monkeypatch):
    def unavailable(*_args):
        raise RuntimeError("SYNTHETIC_NATIVE_VALIDATOR_UNAVAILABLE")

    monkeypatch.setattr(public_http, "tls_backend", lambda: "WINDOWS_NATIVE_CRYPTOAPI")
    monkeypatch.setattr(truststore, "SSLContext", unavailable)
    with pytest.raises(RuntimeError):
        public_http.public_ssl_context()


@pytest.mark.parametrize("source", ["news", "calendar"])
def test_public_transports_use_explicit_verified_https_context(monkeypatch, source):
    observed = []
    context = ssl.create_default_context()

    def open_request(*_args, **_kwargs):
        raise TimeoutError("SYNTHETIC_TIMEOUT")

    def build(*handlers):
        observed.extend(handlers)
        return SimpleNamespace(open=open_request)

    monkeypatch.setattr("urllib.request.build_opener", build)
    if source == "news":
        monkeypatch.setattr("codex_trading.news.public_ssl_context", lambda: context)
        with pytest.raises(TimeoutError):
            fetch("https://www.federalreserve.gov/feeds/press_monetary.xml", NewsConfig())
    else:
        from codex_trading.calendar.models import CalendarFailure

        monkeypatch.setattr("codex_trading.calendar.collector.public_ssl_context", lambda: context)
        with pytest.raises(CalendarFailure):
            UrllibTransport().get(CURRENT_URL, timeout=1, max_bytes=100)
    assert any(getattr(handler, "_context", None) is context for handler in observed)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
