from datetime import datetime
from decimal import Decimal
from typing import Protocol

from codex_trading.components.strategies import StrategyRegistry
from codex_trading.config import RiskSettings
from codex_trading.models import (
    AnalysisKind,
    Assessment,
    MarketContext,
    Provenance,
    Reason,
    SignalCandidate,
    StrategyStatus,
    as_utc,
)


def source_reasons(source: Provenance, now: datetime, max_age: int) -> list[Reason]:
    if source.observed_at > now or source.received_at > now:
        return [Reason.FUTURE_INPUT]
    if (now - source.observed_at).total_seconds() > max_age:
        return [Reason.STALE_INPUT]
    return []


def assessment(reasons: list[Reason]) -> Assessment:
    unique = tuple(dict.fromkeys(reasons))
    return Assessment(allowed=not unique, reasons=unique)


class TradeAssurance(Protocol):
    def assess(
        self,
        signal: SignalCandidate | None,
        market: MarketContext,
        now: datetime,
    ) -> Assessment: ...


class TradeAssuranceEngine:
    """Foundation structural checks, not proof of positive strategy expectancy."""

    def __init__(self, registry: StrategyRegistry, policy: RiskSettings) -> None:
        self._registry = registry
        self._policy = policy

    def assess(
        self,
        signal: SignalCandidate | None,
        market: MarketContext,
        now: datetime,
    ) -> Assessment:
        now = as_utc(now)
        if signal is None:
            return assessment([Reason.MISSING_SIGNAL])
        reasons: list[Reason] = []
        strategy = self._registry.get(signal.strategy_id, signal.strategy_version)
        if strategy is None:
            reasons.append(Reason.UNKNOWN_STRATEGY)
        elif strategy.status != StrategyStatus.APPROVED:
            reasons.append(Reason.UNAPPROVED_STRATEGY)
        elif signal.symbol not in strategy.symbols:
            reasons.append(Reason.SYMBOL_MISMATCH)
        if signal.created_at > now:
            reasons.append(Reason.FUTURE_INPUT)
        if signal.expires_at <= now:
            reasons.append(Reason.EXPIRED_SIGNAL)
        for source in signal.evidence:
            reasons.extend(source_reasons(source, now, self._policy.analysis_max_age_seconds))
        quote = market.quote
        if quote is None:
            reasons.append(Reason.MISSING_QUOTE)
        else:
            if quote.symbol != signal.symbol:
                reasons.append(Reason.SYMBOL_MISMATCH)
            reasons.extend(source_reasons(quote.source, now, self._policy.quote_max_age_seconds))
            spread_limit = self._policy.max_spread_bps.get(signal.symbol)
            if spread_limit is None:
                reasons.append(Reason.MISSING_SPREAD_POLICY)
            elif (quote.ask - quote.bid) / quote.bid * Decimal(10_000) > spread_limit:
                reasons.append(Reason.EXCESSIVE_SPREAD)
        for kind in AnalysisKind:
            analysis = getattr(market, kind.value)
            if analysis is None:
                reasons.append(Reason.MISSING_ANALYSIS)
                continue
            if analysis.kind != kind or analysis.symbol != signal.symbol:
                reasons.append(Reason.SYMBOL_MISMATCH)
            if not analysis.ready or analysis.valid_until <= now:
                reasons.append(Reason.ANALYSIS_UNAVAILABLE)
            for source in analysis.sources:
                reasons.extend(source_reasons(source, now, self._policy.analysis_max_age_seconds))
        return assessment(reasons)
