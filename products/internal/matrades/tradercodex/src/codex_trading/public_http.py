"""Secret-free classifications for public HTTP failures; TLS verification stays enabled."""

import socket
import ssl
import sys
import urllib.error


def tls_backend() -> str:
    return "WINDOWS_NATIVE_CRYPTOAPI" if sys.platform == "win32" else "PYTHON_DEFAULT"


def public_ssl_context() -> ssl.SSLContext:
    """Validate publisher certificates with Windows' native chain builder on Windows.

    This context is passed explicitly to public-data reads. No process-wide SSL
    monkeypatching, unverified fallback, certificate import or broker setting change.
    """
    if tls_backend() == "WINDOWS_NATIVE_CRYPTOAPI":
        import truststore

        context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        return context
    return ssl.create_default_context()


class PublicSourceError(ValueError):
    def __init__(self, code: str) -> None:
        if code not in {
            "REDIRECT_DENIED",
            "BROWSER_TRANSPORT_UNAVAILABLE",
            "RESPONSE_TOO_LARGE",
            "ENDPOINT_DENIED",
            "PUBLICATION_TIME_UNAVAILABLE",
            "FUTURE_OR_INCONSISTENT_TIMESTAMP",
            "NO_NEWS_ITEMS",
            "DATA_FORMAT_INVALID",
            "BLS_API_RESPONSE_REJECTED",
            "BLS_REFERENCE_PERIOD_STALE_OR_FUTURE",
            "BLS_DAILY_BUDGET_EXHAUSTED",
        }:
            raise ValueError("unknown public-source error classification")
        self.code = code
        super().__init__(code)


def failure_code(error: BaseException, default: str = "SOURCE_UNAVAILABLE") -> str:
    """Never stringify remote exception messages, URLs or arbitrary attributes."""
    if isinstance(error, PublicSourceError):
        return error.code
    if isinstance(error, urllib.error.HTTPError):
        return "HTTP_" + str(error.code) if 100 <= error.code <= 599 else "HTTP_FAILED"
    if isinstance(error, urllib.error.URLError) and isinstance(error.reason, BaseException):
        return failure_code(error.reason, default)
    if isinstance(error, ssl.SSLCertVerificationError):
        return "TLS_CERTIFICATE_VERIFY_FAILED"
    if isinstance(error, ssl.SSLError):
        return "TLS_HANDSHAKE_FAILED"
    if isinstance(error, socket.gaierror):
        return "DNS_LOOKUP_FAILED"
    if isinstance(error, TimeoutError):
        return "NETWORK_TIMEOUT"
    if isinstance(error, ConnectionError):
        return "NETWORK_CONNECTION_FAILED"
    return default
