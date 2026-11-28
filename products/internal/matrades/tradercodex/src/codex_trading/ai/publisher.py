"""Execution-side projection builder. Only explicitly selected normalized fields leave it."""

import json
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from codex_trading.ai.models import ReadDatum, ReadSnapshot
from codex_trading.execution.store import ExecutionStore
from codex_trading.intelligence.models import BarSeries, MarketOutlook
from codex_trading.models import ExecutionMode, Symbol
from codex_trading.operations.monitoring import OperationsStore
from codex_trading.portfolio.models import BrokerBook, RiskStatus
from codex_trading.strategies.evidence import evidence_issues, implementation_digest
from codex_trading.strategies.models import StrategyManifest, StrategyValidation
from codex_trading.strategies.registry import specification_digest


def projection(
    state: ExecutionStore,
    ops: OperationsStore,
    now: datetime,
    mode: ExecutionMode,
    manifest: StrategyManifest,
    records: tuple[StrategyValidation, ...],
    risk_status: RiskStatus | None,
    series: tuple[BarSeries, ...] = (),
    equity_history: list[dict[str, str]] | None = None,
) -> ReadSnapshot:
    with state.transaction() as db:
        rows = {
            r[0]: (datetime.fromisoformat(r[1]), json.loads(r[2]))
            for r in db.execute("SELECT component,observed,payload FROM worker_status").fetchall()
        }
    datasets: list[ReadDatum] = []
    code_hash = implementation_digest()

    def add(
        tool: Any,
        payload: dict[str, Any],
        stamp: datetime,
        expires: datetime,
        symbol: Symbol | None = None,
        timeframe: Any = None,
        refs: tuple[str, ...] = ("DETERMINISTIC_WORKER",),
        issues: tuple[str, ...] = (),
    ) -> None:
        datasets.append(
            ReadDatum(
                tool=tool,
                symbol=symbol,
                timeframe=timeframe,
                as_of=stamp,
                valid_until=expires,
                provenance=refs,
                issues=issues,
                data=payload,
            )
        )

    for symbol in Symbol:
        context_row = rows.get("context:" + symbol.value)
        context = MarketOutlook.model_validate(context_row[1]) if context_row else None
        quote_row = rows.get("quote:" + symbol.value)
        if quote_row:
            from codex_trading.mt5.schemas import BrokerQuote

            quote = BrokerQuote.model_validate(quote_row[1])
            add(
                "get_market_data",
                {
                    "quote": quote.model_dump(mode="json", exclude={"tick": {"identity"}}),
                    "executable": False,
                },
                quote.tick.time,
                min(quote.tick.time, quote.tick.received_at) + timedelta(seconds=5),
                symbol,
            )
        if context:
            values: dict[str, dict[str, Any]] = {
                "get_market_context": context.model_dump(mode="json"),
                "get_key_levels": {
                    "levels": [
                        level.model_dump(mode="json") for level in context.significant_levels
                    ]
                },
                "get_market_structure": {
                    "frames": [
                        {
                            "timeframe": f.timeframe.value,
                            "events": [e.model_dump(mode="json") for e in f.events],
                            "swings": [s.model_dump(mode="json") for s in f.swings],
                        }
                        for f in context.frames
                    ]
                },
                "get_liquidity_zones": {
                    "zones": [z.model_dump(mode="json") for z in context.liquidity_zones],
                    "inferred_only": True,
                },
                "get_market_regime": {
                    "regime": context.regime.value,
                    "higher_timeframe_direction": context.higher_timeframe_direction.value,
                    "policy_sha256": context.policy_sha256,
                    "ready": context.ready,
                },
            }
            for tool, payload in values.items():
                add(
                    tool,
                    payload,
                    context.as_of,
                    context.valid_until,
                    symbol,
                    refs=(context.report_id,),
                    issues=context.no_trade_reasons,
                )
            for data in series:
                if data.symbol == symbol:
                    add(
                        "get_market_data",
                        data.model_dump(mode="json"),
                        context.as_of,
                        context.valid_until,
                        symbol,
                        data.timeframe,
                        refs=(data.source.sha256,),
                    )
        selection = rows.get("setups:" + symbol.value)
        if selection and context:
            setup_data = dict(selection[1])
            assurance = rows.get("assurance:" + symbol.value)
            setup_data["assurance_summary"] = assurance[1] if assurance else None
            add("get_active_setups", setup_data, selection[0], context.valid_until, symbol)
        approved = [
            a
            for a in manifest.authorizations
            if a.symbol == symbol
            and a.mode == mode
            and a.approved_at <= now < a.expires_at
            and any(
                s.strategy_id == a.strategy_id
                and s.version == a.version
                and s.state.value == mode.value
                and specification_digest(s) == a.specification_sha256
                and a.validation_sha256 in s.validation_references
                for s in manifest.strategies
            )
            and any(
                r.report_sha256 == a.validation_sha256
                and r.symbol == symbol
                and r.specification_sha256 == a.specification_sha256
                and r.available(now)
                and r.reliable
                and r.passed
                and not evidence_issues(r)
                for r in records
            )
        ]
        add(
            "get_approved_strategies",
            {
                "authorizations": [a.model_dump(mode="json") for a in approved],
                "mode": mode.value,
                "executable": False,
            },
            now,
            min([now + timedelta(seconds=60), *(a.expires_at for a in approved)]),
            symbol,
        )
        evidence = [
            r
            for r in records
            if r.symbol == symbol and r.available(now) and r.code_sha256 == code_hash
        ]
        add(
            "get_strategy_performance",
            {"records": [r.model_dump(mode="json") for r in evidence]},
            now,
            min([now + timedelta(seconds=60), *(r.expires_at for r in evidence)]),
            symbol,
        )
    book_row = rows.get("portfolio")
    if book_row:
        book = BrokerBook.model_validate(book_row[1])
        account = book.account.model_dump(mode="json", exclude={"identity"})
        add(
            "get_account_risk",
            {
                "account": account,
                "risk": risk_status.model_dump(mode="json", exclude={"account_ref"})
                if risk_status
                else None,
                "equity_history": equity_history or [],
                "pending_orders": [
                    o.model_dump(mode="json", exclude={"identity", "comment"}) for o in book.orders
                ],
                "unrealized_pnl": str(
                    sum(
                        (p.profit + p.swap for p in book.positions),
                        start=Decimal(0),
                    )
                ),
                "exposure_quantification": "UNKNOWN"
                if book.positions or book.orders
                else "NO_BROKER_POSITIONS_OR_PENDING_ORDERS",
                "mode": mode.value,
                "complete": book.complete,
            },
            book.observed_at,
            book.observed_at + timedelta(seconds=5),
        )
        add(
            "get_open_positions",
            {
                "positions": [
                    p.model_dump(mode="json", exclude={"identity", "comment"})
                    for p in book.positions
                ]
            },
            book.observed_at,
            book.observed_at + timedelta(seconds=5),
        )
        add(
            "get_trade_history",
            {
                "broker_deals": [
                    d.model_dump(mode="json", exclude={"identity", "comment"})
                    for d in book.deals[-500:]
                ],
                "coverage_start": book.history_start.isoformat(),
                "coverage_end": book.observed_at.isoformat(),
                "execution_records": [
                    {
                        "signal_id": r.signal_id,
                        "strategy_id": r.strategy.strategy_id,
                        "version": r.strategy.version,
                        "state": r.state.value,
                        "symbol": r.risk.symbol.value,
                        "mode": r.risk.mode.value,
                        "position_identifier": r.position_identifier,
                        "requested_entry": str(r.request.price),
                        "filled_entry": str(r.entry_price) if r.entry_price else None,
                        "realized_paper_pnl": str(r.realized_pnl)
                        if r.risk.mode == ExecutionMode.PAPER
                        else None,
                    }
                    for r in state.records()[-500:]
                ],
            },
            book.observed_at,
            book.observed_at + timedelta(seconds=60),
        )
    health = ops.observations(now)
    add(
        "get_system_health",
        {
            "components": [h.model_dump(mode="json") for h in health],
            "all_healthy": bool(health) and all(h.status == "OK" for h in health),
        },
        now,
        now + timedelta(seconds=10),
    )
    return ReadSnapshot(
        generated_at=now, valid_until=now + timedelta(seconds=60), datasets=tuple(datasets)
    )
