"""Independent deterministic assurance, bounded by evidence and durable audit storage."""

from datetime import datetime, timedelta
from itertools import accumulate
from typing import Literal, Protocol

from codex_trading.assurance.execution import check_execution
from codex_trading.assurance.models import (
    AssurancePolicy,
    AssuranceReport,
    AssuranceRequest,
    AuditEnvelope,
    EvidenceSummary,
    ExpectedValue,
    ProbabilityReview,
)
from codex_trading.assurance.statistics import expected_value, wilson_interval
from codex_trading.assurance.store import AssuranceJournal, digest, input_digest, report_digest
from codex_trading.intelligence.fundamental import analyze_fundamentals
from codex_trading.intelligence.models import Direction, IntelligencePolicy
from codex_trading.models import ExecutionMode, as_utc
from codex_trading.mt5.schemas import AccountTradeMode, Timeframe
from codex_trading.strategies.evidence import evidence_issues, implementation_digest, performance
from codex_trading.strategies.models import StrategyState, StrategyValidation, TradeOutcome
from codex_trading.strategies.registry import StrategyCatalog, specification_digest
from codex_trading.strategies.rules import evaluate_setup


class TradeAssurance(Protocol):
    def evaluate(
        self, request: AssuranceRequest, now: datetime, *, mode: ExecutionMode = ExecutionMode.PAPER
    ) -> AssuranceReport: ...


class TradeAssuranceEngine:
    def __init__(
        self,
        catalog: StrategyCatalog,
        records: tuple[StrategyValidation, ...],
        policy: AssurancePolicy,
        journal: AssuranceJournal,
        intelligence_policy: IntelligencePolicy | None = None,
    ) -> None:
        self.catalog = StrategyCatalog(catalog.manifest)
        self.records = tuple(
            StrategyValidation.model_validate_json(r.model_dump_json()) for r in records
        )
        self.policy = AssurancePolicy.model_validate(policy.model_dump())
        self.journal = journal
        self.intelligence_policy = intelligence_policy or IntelligencePolicy()
        if len({r.report_sha256 for r in self.records}) != len(self.records):
            raise ValueError("duplicate assurance evidence record")

    def evaluate(
        self, request: AssuranceRequest, now: datetime, *, mode: ExecutionMode = ExecutionMode.PAPER
    ) -> AssuranceReport:
        request = AssuranceRequest.model_validate_json(request.model_dump_json())
        now, mode = as_utc(now), ExecutionMode(mode)
        records = tuple(
            r
            for r in self.records
            if r.strategy_id == request.candidate.strategy_id
            and r.strategy_version == request.candidate.strategy_version
            and r.symbol == request.candidate.symbol
        )
        manifest = self.catalog.manifest
        policy = self.policy
        policy_hash = digest(policy.model_dump_json() + self.intelligence_policy.model_dump_json())
        manifest_hash = digest(manifest.model_dump_json())
        input_hash = input_digest(
            request, now, mode, policy, self.intelligence_policy, manifest, records
        )
        layers: dict[str, tuple[str, ...]] = {
            name: ()
            for name in (
                "strategy_evidence",
                "setup_validation",
                "conditional_evidence",
                "execution_quality",
                "authorization",
                "expected_value",
                "probability_policy",
            )
        }
        summary = EvidenceSummary()
        probability = ProbabilityReview()
        ev = ExpectedValue(
            samples=0,
            expected_net_return=None,
            uncertainty_interval=None,
            uncertainty_level=policy.uncertainty_level,
            bootstrap_blocks=0,
            observed_outcomes_sha256=None,
        )
        details: dict[str, float | str | None] = {}
        entry: float | None = None
        record: StrategyValidation | None = None
        hard_reject = False
        candidate = request.candidate
        validity = [
            candidate.expires_at,
            request.context.valid_until,
            request.context.fundamentals.valid_until,
            now + timedelta(seconds=policy.quote_max_age_seconds),
        ]
        if candidate.signal_at <= now:
            validity.append(
                candidate.signal_at + timedelta(seconds=policy.entry_trigger_max_delay_seconds)
            )
        try:
            spec = self.catalog.get(candidate.strategy_id, candidate.strategy_version)
            if (
                mode == ExecutionMode.LIVE
                or spec is None
                or (
                    spec is not None
                    and spec.state
                    in {StrategyState.SUSPENDED, StrategyState.RETIRED, StrategyState.APPROVED_LIVE}
                )
            ):
                layers["authorization"] = ("strategy_or_mode_disabled",)
                hard_reject = True
            if spec is None:
                layers["setup_validation"] = ("unknown_exact_strategy_version",)
            else:
                recomputed, setup_reasons = evaluate_setup(
                    spec,
                    request.context,
                    now,
                    self.intelligence_policy,
                    research=True,
                    tick_size=request.execution.specification.tick_size
                    if request.execution.specification
                    else None,
                )
                compare = {"research_only"}
                if recomputed is not None and recomputed.model_dump(
                    exclude=compare
                ) != candidate.model_dump(exclude=compare):
                    setup_reasons += ("candidate_does_not_match_confirmed_strategy_rules",)
                    hard_reject = True
                if request.context.replay:
                    setup_reasons += ("historical_replay_is_not_current_setup",)
                if (
                    now - candidate.signal_at
                ).total_seconds() >= policy.entry_trigger_max_delay_seconds:
                    setup_reasons += ("next_open_entry_confirmation_too_old",)
                frames = {f.timeframe: f for f in request.context.frames}
                if Timeframe.H4 in frames and frames[Timeframe.H4].regime != request.context.regime:
                    setup_reasons += ("regime_observation_conflict",)
                directions = [
                    frames[tf].direction for tf in (Timeframe.D1, Timeframe.H4) if tf in frames
                ]
                higher = (
                    directions[0]
                    if len(directions) == 2 and directions[0] == directions[1]
                    else Direction.UNKNOWN
                )
                if higher != request.context.higher_timeframe_direction:
                    setup_reasons += ("higher_timeframe_observation_conflict",)
                if any(
                    level.symbol != candidate.symbol
                    for level in (
                        *request.context.significant_levels,
                        *request.context.liquidity_zones,
                        *(level for frame in request.context.frames for level in frame.levels),
                    )
                ):
                    setup_reasons += ("observation_instrument_conflict",)
                if candidate.signal_at > now or candidate.expires_at <= now:
                    setup_reasons += ("signal_expired_or_future",)
                    hard_reject = True
                layers["setup_validation"] = setup_reasons
                authorizations = [
                    a
                    for a in manifest.authorizations
                    if a.strategy_id == spec.strategy_id
                    and a.version == spec.version
                    and a.symbol == candidate.symbol
                    and a.mode == mode
                    and a.specification_sha256 == specification_digest(spec)
                    and a.approved_at <= now < a.expires_at
                ]
                required_state = (
                    StrategyState.PAPER if mode == ExecutionMode.PAPER else StrategyState.DEMO
                )
                if (
                    spec.state != required_state
                    or len(authorizations) != 1
                    or candidate.research_only
                ):
                    layers["authorization"] += (
                        "exact_version_not_operator_authorized_for_environment",
                    )
                matches = [
                    r
                    for r in records
                    if r.strategy_id == spec.strategy_id
                    and r.strategy_version == spec.version
                    and r.symbol == candidate.symbol
                    and r.specification_sha256 == specification_digest(spec)
                    and r.report_sha256 in spec.validation_references
                    and r.report_sha256 in candidate.historical_evidence
                ]
                if len(authorizations) == 1:
                    validity.append(authorizations[0].expires_at)
                    matches = [
                        r
                        for r in matches
                        if r.report_sha256 == authorizations[0].validation_sha256
                        and r.created_at <= authorizations[0].approved_at
                    ]
                if len(matches) == 1:
                    record = matches[0]
                else:
                    layers["strategy_evidence"] = ("exact_version_evidence_missing_or_ambiguous",)
            if self.intelligence_policy.event_window_minutes < policy.event_guard_minutes:
                layers["setup_validation"] += ("economic_event_guard_policy_inconsistent",)
            fundamental = analyze_fundamentals(
                candidate.symbol, now, self.intelligence_policy, request.fundamentals
            )
            validity.append(fundamental.valid_until)
            if (
                not fundamental.ready
                or fundamental.event_risk != "NO_PROHIBITED_EVENT_IN_COVERED_WINDOW"
            ):
                layers["setup_validation"] += (
                    "current_economic_calendar_or_sources_unavailable_or_prohibited",
                )
            execution_reasons, details, entry, spread = check_execution(
                candidate, request.execution, now, policy
            )
            layers["execution_quality"] = execution_reasons
            if mode == ExecutionMode.DEMO and (
                request.execution.account is None
                or request.execution.account.trade_mode != AccountTradeMode.DEMO
            ):
                layers["execution_quality"] += ("demo_account_not_independently_confirmed",)
            groups: tuple[tuple[TradeOutcome, ...], ...] = ()
            if record is not None:
                evidence_reasons = list(evidence_issues(record))
                holdouts = (record.out_of_sample, *record.walk_forward)
                if not record.reliable or not record.passed:
                    evidence_reasons.append("validation_not_reliable_or_passing")
                if (
                    not record.available(now)
                    or now - record.created_at > timedelta(days=policy.evidence_max_age_days)
                    or now - holdouts[-1].period.end > timedelta(days=policy.holdout_max_age_days)
                ):
                    evidence_reasons.append("validation_expired_outdated_or_future")
                if (
                    len(holdouts) < policy.min_holdout_periods
                    or record.development.metrics.trades < policy.min_oos_trades
                ):
                    evidence_reasons.append(
                        "development_sample_or_independent_periods_insufficient"
                    )
                trades = tuple(t for w in holdouts for t in w.outcomes)
                metrics = performance(
                    trades,
                    (
                        record.costs.cash,
                        *(record.costs.cash + v for v in accumulate(t.net_pnl for t in trades)),
                    ),
                    sum((w.period.end - w.period.start).total_seconds() / 86400 for w in holdouts),
                )
                for window in holdouts:
                    m = window.metrics
                    if (
                        m.trades < policy.min_oos_trades
                        or m.profit_factor is None
                        or m.profit_factor < policy.min_profit_factor
                        or m.max_drawdown_fraction > policy.max_drawdown_fraction
                        or m.average_payoff_ratio is None
                        or m.average_payoff_ratio < policy.min_average_payoff_ratio
                    ):
                        evidence_reasons.append(
                            "sample_payoff_stability_or_drawdown_below_assurance_thresholds"
                        )
                groups = tuple(
                    tuple(
                        t
                        for t in w.outcomes
                        if t.session == candidate.session
                        and t.regime == candidate.regime
                        and t.direction == candidate.direction
                    )
                    for w in holdouts
                )
                conditional = tuple(t for group in groups for t in group)
                summary = EvidenceSummary(
                    reference=record.report_sha256,
                    development_trades=record.development.metrics.trades,
                    out_of_sample_trades=len(trades),
                    conditional_trades=len(conditional),
                    holdout_periods=len(holdouts),
                    historical_win_rate=metrics.win_rate,
                    historical_win_rate_interval=wilson_interval(
                        sum(t.net_pnl > 0 for t in trades), len(trades), policy.uncertainty_level
                    ),
                    average_win=metrics.average_win,
                    average_loss=metrics.average_loss,
                    average_payoff_ratio=metrics.average_payoff_ratio,
                    profit_factor=metrics.profit_factor,
                    max_drawdown_fraction=max(w.metrics.max_drawdown_fraction for w in holdouts),
                    observed_net_expectancy=metrics.net_expectancy,
                    source_created_at=record.created_at,
                    source_expires_at=record.expires_at,
                )
                conditional_reasons = []
                for group, window in zip(groups, holdouts, strict=True):
                    cash = record.costs.cash
                    m = performance(
                        group,
                        (cash, *(cash + v for v in accumulate(t.net_pnl for t in group))),
                        (window.period.end - window.period.start).total_seconds() / 86400,
                    )
                    if (
                        len(group) < policy.min_conditional_trades
                        or m.net_expectancy is None
                        or m.net_expectancy <= 0
                        or m.profit_factor is None
                        or m.profit_factor < policy.min_profit_factor
                        or m.max_drawdown_fraction > policy.max_drawdown_fraction
                        or m.average_payoff_ratio is None
                        or m.average_payoff_ratio < policy.min_average_payoff_ratio
                    ):
                        conditional_reasons.append(
                            "predeclared_session_regime_sample_or_performance_insufficient"
                        )
                if any(
                    not isinstance(value := candidate.conditions.get(name), (float, int))
                    or not low <= value <= high
                    for name, (low, high) in record.condition_bounds.items()
                ):
                    conditional_reasons.append(
                        "outside_development_volatility_trend_or_volume_envelope"
                    )
                context = record.validation_context
                if context is None or context.level_distance_atr_bounds is None:
                    conditional_reasons.append(
                        "conditional_execution_or_level_evidence_unavailable"
                    )
                else:
                    actual_points = details.get("spread_points")
                    if (
                        not isinstance(actual_points, (float, int))
                        or actual_points > context.max_spread_points
                    ):
                        conditional_reasons.append("outside_development_spread_envelope")
                    reference = candidate.conditions.get("reference_level_price")
                    atr_fraction = candidate.conditions.get("atr_fraction")
                    if (
                        not isinstance(reference, (float, int))
                        or not isinstance(atr_fraction, (float, int))
                        or entry is None
                    ):
                        conditional_reasons.append("condition_critical_level_distance_unavailable")
                    else:
                        distance = abs(entry - reference) / (atr_fraction * candidate.entry)
                        details["current_level_distance_atr"] = distance
                        low, high = context.level_distance_atr_bounds
                        if not low <= distance <= high:
                            conditional_reasons.append(
                                "outside_development_level_distance_envelope"
                            )
                    if (
                        context.event_guard_minutes < policy.event_guard_minutes
                        or context.required_event_state != fundamental.event_risk
                    ):
                        conditional_reasons.append("outside_validated_economic_event_conditions")
                layers["strategy_evidence"] = tuple(dict.fromkeys(evidence_reasons))
                layers["conditional_evidence"] = tuple(dict.fromkeys(conditional_reasons))
                ev = expected_value(
                    groups,
                    candidate,
                    request.execution.costs if not layers["execution_quality"] else None,
                    entry,
                    spread,
                    now,
                    policy,
                )
                if ev.expected_net_return is None:
                    layers["expected_value"] = ("expected_net_return_unavailable",)
                elif ev.expected_net_return <= 0:
                    layers["expected_value"] = ("nonpositive_expected_net_return",)
                    hard_reject = True
                elif policy.require_positive_ev_lower_bound and (
                    ev.uncertainty_interval is None or ev.uncertainty_interval[0] <= 0
                ):
                    layers["expected_value"] = (
                        "positive_expectancy_uncertainty_requirement_not_met",
                    )
                if any(
                    "digest_mismatch" in reason
                    or "not_reproducible" in reason
                    or "accounting_mismatch" in reason
                    for reason in evidence_reasons
                ):
                    hard_reject = True
            claim = request.probability_claim
            if claim is not None:
                probability = ProbabilityReview(
                    model_reference=claim.artifact_sha256,
                    reasons=(
                        "External model predictions are not independently validated here",
                        "uncalibrated_probability_model"
                        if not claim.calibrated
                        else "calibration_claim_not_verified",
                    ),
                )
            if policy.require_probability_for_approval:
                layers["probability_policy"] = ("PROBABILITY_NOT_ESTABLISHED",)
        except Exception:
            # An internal/provider failure cannot return an unjournaled successful assessment.
            layers["execution_quality"] += ("assurance_component_error",)
            hard_reject = True
        failures = tuple(reason for issues in layers.values() for reason in issues)
        blocked = bool(
            layers["setup_validation"]
            or layers["execution_quality"]
            or layers["probability_policy"]
            or any(
                r.startswith(("outside_", "condition_critical"))
                for r in layers["conditional_evidence"]
            )
        )
        decision: Literal["APPROVE_FOR_RISK_REVIEW", "REJECT", "MONITOR", "PAPER_ONLY"]
        rating: Literal["A", "B", "C", "BLOCKED"]
        if hard_reject:
            decision, rating = "REJECT", "BLOCKED"
        elif blocked:
            decision, rating = "MONITOR", "BLOCKED"
        elif failures:
            decision, rating = "PAPER_ONLY", "C"
        else:
            decision, rating = "APPROVE_FOR_RISK_REVIEW", "B"
            if (
                not policy.a_requires_probability
                and summary.conditional_trades >= policy.a_min_conditional_trades
                and summary.holdout_periods >= policy.a_min_holdout_periods
            ):
                rating = "A"
        if request.execution.quote is not None:
            validity.append(
                request.execution.quote.tick.time + timedelta(seconds=policy.quote_max_age_seconds)
            )
        if request.execution.health is not None:
            validity.append(
                request.execution.health.checked_at
                + timedelta(seconds=policy.health_max_age_seconds)
            )
        if request.execution.account is not None and request.execution.account.observed_at <= now:
            validity.append(
                request.execution.account.observed_at
                + timedelta(seconds=policy.health_max_age_seconds)
            )
        if request.execution.specification is not None:
            validity.append(
                request.execution.specification.observed_at
                + timedelta(seconds=policy.specification_max_age_seconds)
            )
        if request.execution.schedule is not None:
            validity.append(request.execution.schedule.valid_until)
        if request.execution.costs is not None:
            validity.append(request.execution.costs.valid_until)
        if record is not None:
            validity.append(record.expires_at)
        source_times = {"signal": candidate.signal_at, "context": request.context.as_of}
        references = [candidate.market_report_id, *candidate.observation_hashes]
        if record is not None:
            references.append(record.report_sha256)
            source_times["validation"] = record.created_at
        if request.execution.quote is not None:
            source_times["broker_tick"] = request.execution.quote.tick.time
            source_times["broker_received"] = request.execution.quote.tick.received_at
            references.append(digest(request.execution.quote.model_dump_json()))
        if request.execution.specification is not None:
            source_times["broker_specification"] = request.execution.specification.observed_at
            references.append(digest(request.execution.specification.model_dump_json()))
        if request.execution.account is not None:
            source_times["broker_account"] = request.execution.account.observed_at
            references.append(digest(request.execution.account.model_dump_json()))
        if request.fundamentals is not None:
            for i, feed in enumerate(request.fundamentals.feeds):
                source_times[f"feed_{i}"] = feed.checked_at
                references.append(digest(feed.model_dump_json()))
        report = AssuranceReport(
            report_id="0" * 64,
            input_sha256=input_hash,
            policy_sha256=policy_hash,
            manifest_sha256=manifest_hash,
            implementation_sha256=implementation_digest(),
            assessed_at=now,
            valid_until=max(now, min(validity)),
            mode=mode,
            signal_id=candidate.signal_id,
            instrument=candidate.symbol,
            strategy_id=candidate.strategy_id,
            strategy_version=candidate.strategy_version,
            direction=candidate.direction,
            regime=candidate.regime,
            entry_conditions=candidate.evidence,
            entry_zone=(candidate.entry_low, candidate.entry_high),
            current_entry=entry,
            stop_loss=candidate.stop_loss,
            targets=candidate.targets,
            reward_risk=float(value)
            if isinstance(value := details.get("reward_risk"), (float, int))
            else None,
            evidence=summary,
            probability=probability,
            expected_value=ev,
            layers=layers,
            data_quality=tuple((*layers["setup_validation"], *layers["execution_quality"])),
            execution_conditions=details,
            confidence_rating=rating,
            decision=decision,
            reasons=failures or ("all_mandatory_assurance_layers_passed",),
            evidence_references=tuple(dict.fromkeys(references)),
            source_timestamps=source_times,
            limitations=(
                "No portfolio/execution approval; DEMO/LIVE execution remains disabled.",
                "Empirical outcomes are not forecasts; Wilson intervals assume binomial sampling.",
                "Block bootstrap covers dependence at its block scale, not future regime shifts.",
                "Spread/tick volume are proxies, not verified depth or institutional orders.",
                "EV retains partial/timeout outcomes and conservative current USD cost stress.",
            ),
        )
        report = report.model_copy(update={"report_id": report_digest(report)})
        report = AssuranceReport.model_validate_json(report.model_dump_json())
        envelope = AuditEnvelope(
            request=request,
            manifest=manifest,
            evidence_records=records,
            policy=policy,
            intelligence_policy=self.intelligence_policy,
            report=report,
        )
        return self.journal.append(envelope)
