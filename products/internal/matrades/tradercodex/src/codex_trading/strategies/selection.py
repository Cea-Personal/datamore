"""Fail-closed version, approval, condition and conflict gates. No order interface."""

from datetime import datetime
from decimal import Decimal
from itertools import accumulate

from codex_trading.intelligence.models import IntelligencePolicy, MarketOutlook
from codex_trading.models import ExecutionMode, as_utc
from codex_trading.strategies.evidence import evidence_issues, performance
from codex_trading.strategies.models import (
    SelectionResult,
    StrategyState,
    StrategyValidation,
    TradeCandidate,
)
from codex_trading.strategies.registry import StrategyCatalog, specification_digest
from codex_trading.strategies.rules import evaluate_setup


class StrategySelector:
    def __init__(
        self,
        catalog: StrategyCatalog,
        evidence: tuple[StrategyValidation, ...] = (),
        policy: IntelligencePolicy | None = None,
    ) -> None:
        self.catalog = catalog
        self.evidence = tuple(
            StrategyValidation.model_validate(item.model_dump()) for item in evidence
        )
        if len({e.report_sha256 for e in self.evidence}) != len(self.evidence):
            raise ValueError("duplicate evidence reference")
        self.policy = policy or IntelligencePolicy()

    def select(
        self,
        outlook: MarketOutlook,
        as_of: datetime,
        *,
        mode: ExecutionMode = ExecutionMode.PAPER,
        research: bool = False,
        tick_size: Decimal | None = None,
    ) -> SelectionResult:
        as_of = as_utc(as_of)
        mode = ExecutionMode(mode)
        candidates: list[TradeCandidate] = []
        rejected: dict[str, tuple[str, ...]] = {}
        for spec in self.catalog.manifest.strategies:
            key = spec.strategy_id + "@" + spec.version
            reasons: tuple[str, ...] = ()
            if mode == ExecutionMode.LIVE:
                reasons = ("live_disabled",)
            elif spec.state in {
                StrategyState.SUSPENDED,
                StrategyState.RETIRED,
                StrategyState.APPROVED_LIVE,
            }:
                reasons = ("strategy_state_disabled",)
            elif not research:
                state = StrategyState.PAPER if mode == ExecutionMode.PAPER else StrategyState.DEMO
                authorizations = [
                    a
                    for a in self.catalog.manifest.authorizations
                    if a.strategy_id == spec.strategy_id
                    and a.version == spec.version
                    and a.symbol == outlook.symbol
                    and a.mode == mode
                    and a.specification_sha256 == specification_digest(spec)
                    and a.approved_at <= as_of < a.expires_at
                ]
                if spec.state != state or len(authorizations) != 1:
                    reasons = ("exact_version_not_operator_authorized",)
                else:
                    authorization = authorizations[0]
                    records = [
                        e
                        for e in self.evidence
                        if e.report_sha256 == authorization.validation_sha256
                        and e.report_sha256 in spec.validation_references
                        and e.available(as_of)
                        and e.created_at <= authorization.approved_at
                        and e.symbol == outlook.symbol
                        and e.strategy_id == spec.strategy_id
                        and e.strategy_version == spec.version
                        and e.specification_sha256 == specification_digest(spec)
                    ]
                    if len(records) != 1 or not records[0].reliable or not records[0].passed:
                        reasons = ("missing_or_invalid_exact_version_evidence",)
                    else:
                        reasons = evidence_issues(records[0])
            if reasons:
                rejected[key] = reasons
                continue
            candidate, reasons = evaluate_setup(
                spec, outlook, as_of, self.policy, research=research, tick_size=tick_size
            )
            if candidate is not None and not research:
                record = records[0]
                holdouts = (record.out_of_sample, *record.walk_forward)
                # Predeclared joint session/regime groups, never search for a lucky subgroup.
                suitable = True
                for window in holdouts:
                    subgroup = tuple(
                        t
                        for t in window.outcomes
                        if t.session == candidate.session
                        and t.regime == candidate.regime
                        and t.direction == candidate.direction
                    )
                    cash = record.costs.cash
                    equity = (
                        cash,
                        *(cash + net for net in accumulate(t.net_pnl for t in subgroup)),
                    )
                    metrics = performance(
                        subgroup,
                        equity,
                        (window.period.end - window.period.start).total_seconds() / 86400,
                    )
                    if (
                        metrics.trades < record.plan.min_oos_trades
                        or metrics.net_expectancy is None
                        or metrics.net_expectancy <= 0
                        or metrics.profit_factor is None
                        or metrics.profit_factor < record.plan.min_profit_factor
                        or metrics.max_drawdown_fraction > record.plan.max_drawdown_fraction
                    ):
                        suitable = False
                if not suitable:
                    reasons = ("insufficient_positive_joint_session_regime_evidence",)
                elif any(
                    candidate.conditions.get(name) is None
                    or not isinstance(candidate.conditions[name], (float, int))
                    or not low <= float(candidate.conditions[name]) <= high  # type: ignore[arg-type]
                    for name, (low, high) in record.condition_bounds.items()
                ):
                    reasons = ("outside_development_condition_envelope",)
            if reasons:
                rejected[key] = reasons
            elif candidate is not None:
                candidates.append(candidate)
        # Selection never chooses a winner by holdout returns or indicator score.
        if len(candidates) > 1:
            reason = (
                "conflicting_signals"
                if len({c.direction for c in candidates}) > 1
                else "duplicate_exposure_requires_portfolio_approval"
            )
            for candidate in candidates:
                rejected[candidate.strategy_id + "@" + candidate.strategy_version] = (reason,)
            candidates = []
        return SelectionResult(as_of=as_of, candidates=tuple(candidates), rejections=rejected)
