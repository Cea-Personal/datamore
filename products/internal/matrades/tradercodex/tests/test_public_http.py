import socket
import ssl
import urllib.error

import pytest

from codex_trading.public_http import PublicSourceError, failure_code


@pytest.mark.parametrize(
    "error,expected",
    [
        (ssl.SSLCertVerificationError(1, "SYNTHETIC_SECRET"), "TLS_CERTIFICATE_VERIFY_FAILED"),
        (ssl.SSLError(1, "SYNTHETIC_SECRET"), "TLS_HANDSHAKE_FAILED"),
        (socket.gaierror(-1, "SYNTHETIC_SECRET"), "DNS_LOOKUP_FAILED"),
        (TimeoutError("SYNTHETIC_SECRET"), "NETWORK_TIMEOUT"),
        (ConnectionResetError("SYNTHETIC_SECRET"), "NETWORK_CONNECTION_FAILED"),
        (
            urllib.error.HTTPError("https://secret.invalid", 403, "SYNTHETIC_SECRET", {}, None),
            "HTTP_403",
        ),
        (PublicSourceError("REDIRECT_DENIED"), "REDIRECT_DENIED"),
        (RuntimeError("SYNTHETIC_SECRET"), "SOURCE_UNAVAILABLE"),
    ],
)
def test_public_failures_classify_without_exception_text(error, expected):
    assert failure_code(error) == expected
    if not isinstance(error, urllib.error.HTTPError):
        assert failure_code(urllib.error.URLError(error)) == expected
    assert "SECRET" not in failure_code(error)


def test_arbitrary_error_messages_are_never_accepted_as_reason_codes():
    with pytest.raises(ValueError, match="unknown public-source"):
        PublicSourceError("SYNTHETIC_SECRET")
