"""Evidence integrity and predeclared acceptance criteria; never promotes a strategy."""

import hashlib
from importlib.metadata import version
from math import isclose
from pathlib import Path

import numpy as np

from codex_trading.strategies.models import Performance, StrategyValidation, TradeOutcome


def implementation_digest() -> str:
    root = Path(__file__).resolve().parents[1]
    paths = sorted(root.rglob("*.py"))
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_text(encoding="utf-8").encode())
    for package in ("backtesting", "pandas", "numpy", "ta", "pydantic"):
        digest.update(f"{package}={version(package)}".encode())
    return digest.hexdigest()


def report_digest(report: StrategyValidation) -> str:
    return hashlib.sha256(report.model_dump_json(exclude={"report_sha256"}).encode()).hexdigest()


def performance(
    outcomes: tuple[TradeOutcome, ...], equity: tuple[float, ...], days: float
) -> Performance:
    pnl = np.asarray([t.net_pnl for t in outcomes], dtype=float)
    wins, losses = pnl[pnl > 0], pnl[pnl < 0]
    curve = np.asarray(equity, dtype=float)
    peak = np.maximum.accumulate(curve)
    drawdown = float(np.max(1 - curve / peak)) if np.all(peak > 0) else 1.0
    avgwin = float(wins.mean()) if len(wins) else None
    avgloss = float(losses.mean()) if len(losses) else None
    return Performance(
        trades=len(outcomes),
        win_rate=float((pnl > 0).mean()) if len(pnl) else None,
        average_win=avgwin,
        average_loss=avgloss,
        net_expectancy=float(pnl.mean()) if len(pnl) else None,
        profit_factor=float(wins.sum() / -losses.sum()) if len(losses) else None,
        max_drawdown_fraction=drawdown,
        trades_per_day=len(outcomes) / days,
        mean_net_r=float(np.mean([t.net_r for t in outcomes])) if outcomes else None,
        average_payoff_ratio=avgwin / -avgloss
        if avgwin is not None and avgloss is not None
        else None,
        total_costs=sum(t.trading_costs for t in outcomes),
    )


def evidence_issues(report: StrategyValidation, *, check_digest: bool = True) -> tuple[str, ...]:
    reasons = list(report.data_quality_issues)
    if check_digest and report_digest(report) != report.report_sha256:
        reasons.append("evidence_digest_mismatch")
    if report.code_sha256 != implementation_digest():
        reasons.append("implementation_changed_since_verification")
    if not report.costs.verified:
        reasons.append("unverified_broker_costs")
    if "SYNTHETIC" in report.data_provider.upper():
        reasons.append("synthetic_history_is_not_validation")
    if set(report.condition_bounds) != {"atr_fraction", "adx", "relative_volume"}:
        reasons.append("development_condition_envelope_unavailable")
    for name, window in (
        ("development", report.development),
        ("oos", report.out_of_sample),
        *((f"walk_forward_{i}", w) for i, w in enumerate(report.walk_forward)),
    ):
        reasons.extend(name + ":" + issue for issue in window.issues)
        if any(t.ambiguous for t in window.outcomes):
            reasons.append(name + ":ambiguous_execution")
        if not isclose(window.equity[0], report.costs.cash, abs_tol=1e-7) or not isclose(
            window.equity[-1],
            report.costs.cash + sum(t.net_pnl for t in window.outcomes),
            abs_tol=0.01,
        ):
            reasons.append(name + ":equity_outcome_accounting_mismatch")
        days = (window.period.end - window.period.start).total_seconds() / 86400
        if performance(window.outcomes, window.equity, days) != window.metrics:
            reasons.append(name + ":metrics_not_reproducible")
        if name == "development":
            if window.metrics.trades < report.plan.min_oos_trades:
                reasons.append("development:insufficient_sample")
            continue
        m, plan = window.metrics, report.plan
        if m.trades < plan.min_oos_trades:
            reasons.append(name + ":insufficient_sample")
        if m.net_expectancy is None or m.net_expectancy <= 0:
            reasons.append(name + ":nonpositive_or_unknown_expectancy")
        if m.profit_factor is None or m.profit_factor < plan.min_profit_factor:
            reasons.append(name + ":profit_factor_not_established_or_insufficient")
        if m.max_drawdown_fraction > plan.max_drawdown_fraction:
            reasons.append(name + ":drawdown_exceeded")
    return tuple(sorted(set(reasons)))
