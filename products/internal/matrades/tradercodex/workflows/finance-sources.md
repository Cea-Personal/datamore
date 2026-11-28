# Optional finance-source research

Use with the existing market-intelligence, technical-analysis or strategy-research
workflow when the corresponding read-only plugin tools are available to this task.
Do not schedule or activate this workflow merely because this file exists.

1. Read current MT5-derived market context through the existing approved trading
   adapter. If its source, account scope, timestamp or freshness is unavailable,
   report the gap. Never substitute a plugin price for a broker execution quote.
2. For scheduled macro risk, read the stored Forex Factory calendar and its coverage
   health. Confirm material releases with Fed/ECB/BLS/BEA publications when available.
   The news collector and calendar are separate inputs; neither proves complete
   geopolitical or Bitcoin news coverage.
3. For Bitcoin news, use CoinGecko's `get_crypto_news` with `coinId="bitcoin"` and a
   bounded limit. Preserve headline wording and publication links. Do not classify
   those headlines as bullish/bearish or produce financial advice from them.
   Check original publishers; merge syndicated versions of the same report.
4. For BTC derivatives context, use Binance's `get_futures_usds_mark_price` and
   `get_futures_usds_open_interest`, explicitly naming `BTCUSDT` as perpetual futures.
   Keep funding/basis/open interest as observations, with exchange timestamps.
5. For independent FX/metals checks, use Twelve Data's `get_quote` with `EUR/USD`
   or `XAU/USD`. Freshness comes from `last_quote_at`; a bar date is not quote age.
   Do not call authentication/status tools that can expose API keys or tokens.
6. If a plugin fails or is absent, retain the failure in missing information.
   Do not repeatedly retry, export credentials, invent events or assume a private
   Windows endpoint is reachable from a cloud task.
7. Write a research report under `research/output/` containing:
   `as_of_utc`, `valid_until`, `observations` (provider, source URL/tool, instrument,
   venue, observation/publication time, receipt time, precision), `interpretations`,
   `conflicts`, `missing_information`, and `execution_permission: false`.
   Use `PROBABILITY_NOT_ESTABLISHED` for trade-outcome probability unless the existing
   assurance engine supplies validated calibrated evidence.

Permissions: public/approved read tools and research artifacts only. No broker
mutations, strategy activation, production configuration changes, account switching,
risk-limit changes, secret inspection or scheduled-task creation through this playbook.
