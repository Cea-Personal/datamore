from datetime import datetime
from typing import Protocol

from codex_trading.components.assurance import assessment, source_reasons
from codex_trading.config import RiskSettings
from codex_trading.models import (
    Assessment,
    MarketContext,
    PortfolioSnapshot,
    Reason,
    RiskEstimate,
    SignalCandidate,
    as_utc,
)


class PortfolioRisk(Protocol):
    def assess(
        self,
        signal: SignalCandidate | None,
        market: MarketContext,
        portfolio: PortfolioSnapshot | None,
        estimate: RiskEstimate | None,
        now: datetime,
        *,
        kill_switch: bool,
    ) -> Assessment: ...


class PortfolioRiskEngine:
    """Baseline money limits only. Sizing/currency conversion comes from validated adapters."""

    def __init__(self, policy: RiskSettings) -> None:
        self._policy = policy

    def assess(
        self,
        signal: SignalCandidate | None,
        market: MarketContext,
        portfolio: PortfolioSnapshot | None,
        estimate: RiskEstimate | None,
        now: datetime,
        *,
        kill_switch: bool,
    ) -> Assessment:
        now = as_utc(now)
        reasons: list[Reason] = [Reason.KILL_SWITCH] if kill_switch else []
        if signal is None:
            reasons.append(Reason.MISSING_SIGNAL)
        if portfolio is None:
            reasons.append(Reason.MISSING_PORTFOLIO)
        if estimate is None:
            reasons.append(Reason.MISSING_RISK_ESTIMATE)
        if signal is None or portfolio is None or estimate is None:
            return assessment(reasons)
        age_limit = self._policy.portfolio_max_age_seconds
        for stamp in (portfolio.observed_at, estimate.observed_at):
            if stamp > now:
                reasons.append(Reason.FUTURE_INPUT)
            elif (now - stamp).total_seconds() > age_limit:
                reasons.append(Reason.STALE_INPUT)
        for source in (*portfolio.sources, *estimate.sources):
            reasons.extend(source_reasons(source, now, age_limit))
        if not portfolio.exposure_complete:
            reasons.append(Reason.INCOMPLETE_EXPOSURE)
        if (
            estimate.signal_id != signal.signal_id
            or estimate.currency != portfolio.currency
            or market.quote is None
            or estimate.quote_sha256 != market.quote.source.sha256
        ):
            reasons.append(Reason.ESTIMATE_MISMATCH)
        proposed_loss = estimate.loss_at_stop + estimate.transaction_cost
        if proposed_loss > portfolio.equity * self._policy.max_trade_risk:
            reasons.append(Reason.TRADE_RISK_LIMIT)
        if (
            portfolio.open_risk + portfolio.pending_risk + proposed_loss
            > portfolio.equity * self._policy.max_total_risk
        ):
            reasons.append(Reason.TOTAL_RISK_LIMIT)
        # Reserve room for this trade's possible loss before entering it.
        if portfolio.daily_loss + proposed_loss >= portfolio.equity * self._policy.max_daily_loss:
            reasons.append(Reason.DAILY_LOSS_LIMIT)
        if (
            portfolio.peak_equity - portfolio.equity + proposed_loss
            >= portfolio.peak_equity * self._policy.max_drawdown
        ):
            reasons.append(Reason.DRAWDOWN_LIMIT)
        if portfolio.open_positions >= self._policy.max_open_positions:
            reasons.append(Reason.POSITION_LIMIT)
        if estimate.required_margin > portfolio.available_margin:
            reasons.append(Reason.INSUFFICIENT_MARGIN)
        return assessment(reasons)
