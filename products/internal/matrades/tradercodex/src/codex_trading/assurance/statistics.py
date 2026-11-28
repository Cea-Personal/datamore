"""Empirical distributions, explicit cost stress and descriptive uncertainty; no forecasts."""

import hashlib
from datetime import datetime
from statistics import NormalDist

import numpy as np

from codex_trading.assurance.models import AssurancePolicy, CurrentCosts, ExpectedValue
from codex_trading.intelligence.models import Direction
from codex_trading.strategies.models import TradeCandidate, TradeOutcome
from codex_trading.strategies.verification import swap_pnl


def wilson_interval(wins: int, total: int, level: float) -> tuple[float, float] | None:
    if not total:
        return None
    z = NormalDist().inv_cdf((1 + level) / 2)
    p, scale = wins / total, 1 + z * z / total
    center = (p + z * z / (2 * total)) / scale
    width = z * np.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / scale
    return float(max(0, center - width)), float(min(1, center + width))


def block_interval(
    groups: tuple[tuple[float, ...], ...], policy: AssurancePolicy
) -> tuple[tuple[float, float] | None, int]:
    size = policy.bootstrap_block_size
    effective = sum(len(group) // size for group in groups)
    if (
        not groups
        or effective < policy.minimum_bootstrap_blocks
        or any(len(g) < size for g in groups)
    ):
        return None, effective
    generator = np.random.default_rng(policy.bootstrap_seed)
    sums = np.zeros(policy.bootstrap_samples)
    for group in groups:
        values = np.asarray(group, dtype=float)
        # Windows remain separate; no block crosses a chronological holdout boundary.
        blocks = np.lib.stride_tricks.sliding_window_view(values, size)
        for start in range(0, policy.bootstrap_samples, 32):
            batch = min(32, policy.bootstrap_samples - start)
            indices = generator.integers(
                0, len(blocks), size=(batch, (len(values) + size - 1) // size)
            )
            samples = blocks[indices].reshape(batch, -1)[:, : len(values)]
            sums[start : start + batch] += samples.sum(axis=1)
    means = sums / sum(len(g) for g in groups)
    tail = (1 - policy.uncertainty_level) / 2
    bounds = np.quantile(means, [tail, 1 - tail])
    return (float(bounds[0]), float(bounds[1])), effective


def expected_value(
    groups: tuple[tuple[TradeOutcome, ...], ...],
    candidate: TradeCandidate,
    current: CurrentCosts | None,
    entry: float | None,
    spread: float | None,
    now: datetime,
    policy: AssurancePolicy,
) -> ExpectedValue:
    empty = ExpectedValue(
        samples=sum(len(g) for g in groups),
        expected_net_return=None,
        uncertainty_interval=None,
        uncertainty_level=policy.uncertainty_level,
        bootstrap_blocks=0,
        observed_outcomes_sha256=None,
    )
    if current is None or not current.costs.verified or entry is None or spread is None:
        return empty
    costs = current.costs
    units = costs.lots * costs.contract_size
    risk = abs(entry - candidate.stop_loss) * units
    if risk <= 0 or entry <= 0:
        return empty
    sign = 1 if candidate.direction == Direction.BULLISH else -1
    reference_side = candidate.entry + (spread if sign == 1 else 0)
    reference_risk = abs(reference_side - candidate.stop_loss) * units
    adverse_drift = (
        max(0.0, sign * ((entry - sign * spread / 2) - (candidate.entry + spread / 2)))
        * units
        / risk
    )
    target_cap = (
        max(sign * (target - entry) for target in candidate.targets) * units / risk
        + spread * units / risk
    )
    stressed = []
    for group in groups:
        values = []
        for trade in group:
            # Scale the observed exit ratio for notional fees, retaining variable outcomes.
            exit_estimate = entry * trade.exit / trade.entry
            fees = (
                spread * units
                + (entry + exit_estimate)
                * units
                * (costs.commission_bps_per_side + costs.slippage_bps_per_side)
                / 10000
            )
            fees += 2 * costs.lots * costs.commission_per_lot_per_side
            financing = swap_pnl(
                now,
                now + (trade.exited_at - trade.entered_at),
                costs.lots,
                candidate.direction,
                costs,
            )
            gross_r = trade.gross_pnl / trade.initial_risk
            gross_r = (
                min(gross_r, gross_r * min(1.0, reference_risk / risk), target_cap) - adverse_drift
            )
            # Never improve the observed outcome just because today's modeled costs are lower.
            values.append(min(trade.net_r, gross_r - (fees - financing) / risk))
        stressed.append(tuple(values))
    vector = tuple(value for group in stressed for value in group)
    if not vector:
        return empty
    interval, blocks = block_interval(tuple(stressed), policy)
    identifiers = ":".join(t.signal_id for group in groups for t in group)
    return ExpectedValue(
        samples=len(vector),
        expected_net_return=float(np.mean(vector)),
        uncertainty_interval=interval,
        uncertainty_level=policy.uncertainty_level,
        bootstrap_blocks=blocks,
        observed_outcomes_sha256=hashlib.sha256(identifiers.encode()).hexdigest(),
    )


def entry_side(candidate: TradeCandidate, bid: float, ask: float) -> float:
    return ask if candidate.direction == Direction.BULLISH else bid
