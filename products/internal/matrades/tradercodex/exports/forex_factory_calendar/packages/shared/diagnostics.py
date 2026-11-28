"""Bounded operational error text that excludes common credential representations."""

import re

import httpx


def safe_error_detail(error: object, *, limit: int = 4000) -> str:
    detail = str(error).strip()
    detail = re.sub(r"\b(?:https?|postgresql(?:\+\w+)?|redis)://\S+", "[REDACTED URL]", detail)
    detail = re.sub(r"(?i)\bBearer\s+[^\s,;'\"}]+", "Bearer [REDACTED]", detail)
    detail = re.sub(
        r"(?i)([\"']?(?:access_token|refresh_token|id_token|api_key|password|secret|token|"
        r"authorization|x-signature|signature)"
        r"[\"']?\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;}\]]+)",
        r"\1[REDACTED]",
        detail,
    )
    detail = re.sub(r"\bsk-[\w-]+", "[REDACTED]", detail)
    detail = re.sub(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+", "[REDACTED]", detail)
    return detail[:limit] or type(error).__name__


def http_error_diagnostics(error: httpx.HTTPStatusError) -> dict[str, int | str]:
    """Expose HTTP failure evidence without headers, URL credentials or query strings."""
    response_detail = "Response body omitted (no bounded JSON error message)"
    response = error.response
    if len(response.content) <= 16_384:
        try:
            payload = response.json()
        except (ValueError, UnicodeError):
            payload = None
        if isinstance(payload, dict):
            message = payload.get("detail", payload.get("message", payload.get("error")))
            if isinstance(message, dict):
                message = message.get("message")
            if isinstance(message, list):
                # FastAPI validation errors can echo submitted secrets in input/ctx.
                # Keep only bounded locations and messages, never the input values.
                message = "; ".join(
                    f"{str(item.get('loc', []))[:200]}: "
                    f"{str(item.get('msg', 'Invalid value'))[:200]}"
                    for item in message[:5]
                    if isinstance(item, dict)
                )
            if isinstance(message, str) and message.strip():
                response_detail = safe_error_detail(message, limit=1000)
    return {
        "http_status": response.status_code,
        "http_method": error.request.method,
        "endpoint": safe_error_detail(error.request.url.path, limit=200),
        "response_detail": response_detail,
    }
