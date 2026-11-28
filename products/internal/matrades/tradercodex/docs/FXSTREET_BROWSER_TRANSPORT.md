# Optional FXStreet Chrome120 transport

Install the separately pinned public-news dependencies using `.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-news-browser.windows.txt` on Windows Python 3.12 AMD64. This adds curl_cffi 0.14.0, cffi 2.1.1, certifi 2026.10.23 and pycparser 3.12. Keep this separate from broker/account configuration.

Set `fxstreet_transport` to `curl_cffi_chrome120` in public-news configuration to enable the transport for the exact `https://www.fxstreet.com/rss` endpoint only. The default `urllib` retains the existing transport. Other sources remain on their current transport. A missing or different curl_cffi version fails closed as BROWSER_TRANSPORT_UNAVAILABLE; there is no silent unverified fallback.

The profile uses Chrome120 TLS/HTTP behavior and matching default browser headers, with XML content negotiation. Requests validate publisher certificates against certifi's CA bundle, ignore proxy environment settings, deny redirects, discard cookies, preserve existing polling/freshness limits, and abort responses larger than the configured byte limit. No credentials, broker prices, strategy permissions or risk limits are involved.

A 403 response remains unavailable; TLS impersonation alone does not guarantee access. On 27 October the real Mac request returned RSS, while the isolated Hetzner request returned HTTP 403. Analysis remains timestamped publisher commentary, never an executable signal. Preserve earlier journal campaigns and register a new implementation binding before subsequent prospective observations.

Sources: https://curl-cffi.readthedocs.io/en/stable/impersonate/targets.html and https://curl-cffi.readthedocs.io/en/stable/api.html .
