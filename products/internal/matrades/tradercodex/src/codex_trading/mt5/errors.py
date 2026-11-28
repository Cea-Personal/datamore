from enum import StrEnum


class ErrorKind(StrEnum):
    CONNECTION = "connection"
    TIMEOUT = "timeout"
    AUTHENTICATION = "authentication"
    IDENTITY = "identity"
    CONFIGURATION = "configuration"
    UNSUPPORTED = "unsupported"
    NO_HISTORY = "no_history"
    REQUEST = "request"
    DATA_QUALITY = "data_quality"
    STALE_PRICE = "stale_price"
    MARKET_CLOSED = "market_closed"
    SYMBOL_MAPPING = "symbol_mapping"
    STORAGE = "storage"


class MT5Error(RuntimeError):
    """Fixed, secret-free error text. Never include SDK descriptions or raw responses."""

    def __init__(self, kind: ErrorKind, code: int | None = None) -> None:
        self.kind = kind
        self.code = code
        super().__init__(f"MT5 read-only operation failed: {kind.value}")

    @property
    def retryable(self) -> bool:
        return self.kind in (ErrorKind.CONNECTION, ErrorKind.TIMEOUT)


def classify(code: int) -> ErrorKind:
    if code == -10005:
        return ErrorKind.TIMEOUT
    if code in (-10000, -10001, -10002, -10003):
        return ErrorKind.CONNECTION
    return {
        -2: ErrorKind.CONFIGURATION,
        -4: ErrorKind.NO_HISTORY,
        -5: ErrorKind.UNSUPPORTED,
        -6: ErrorKind.AUTHENTICATION,
        -7: ErrorKind.UNSUPPORTED,
    }.get(code, ErrorKind.REQUEST)
