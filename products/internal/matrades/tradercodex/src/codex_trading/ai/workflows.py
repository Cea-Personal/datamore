"""Reusable read-only reports and timezone-aware schedules; no strategy activation."""

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Self
from xml.etree.ElementTree import Element, SubElement, tostring
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator

from codex_trading.ai.adapter import ReadOnlyTradingAdapter
from codex_trading.intelligence.models import BarSeries, Direction, MarketOutlook
from codex_trading.intelligence.report import chart_svg, markdown
from codex_trading.models import Digest, Model, Symbol, Text, UtcTime
from codex_trading.mt5.schemas import Timeframe

WorkflowId = Literal[
    "daily-market-intelligence",
    "london-session-preparation",
    "new-york-session-preparation",
    "daily-trading-portfolio-review",
    "weekly-strategy-research",
]


class WorkflowSchedule(Model):
    workflow_id: WorkflowId
    timezone: str
    hour: int = Field(ge=0, le=23)
    minute: int = Field(ge=0, le=59)
    weekdays: tuple[int, ...] = Field(min_length=1)
    skills: tuple[Text, ...] = Field(min_length=1)
    prompt_file: Path
    enabled: bool = False

    @model_validator(mode="after")
    def valid(self) -> Self:
        ZoneInfo(self.timezone)
        if any(not 0 <= day <= 6 for day in self.weekdays):
            raise ValueError("invalid weekday")
        return self

    def due_key(self, now: datetime) -> str | None:
        local = now.astimezone(ZoneInfo(self.timezone))
        if local.weekday() not in self.weekdays or (local.hour, local.minute) < (
            self.hour,
            self.minute,
        ):
            return None
        return self.workflow_id + ":" + local.date().isoformat()

    def next_run(self, now: datetime) -> datetime:
        if now.tzinfo is None:
            raise ValueError("UTC-aware scheduler time required")
        local = now.astimezone(ZoneInfo(self.timezone))
        for offset in range(9):
            day = (local + timedelta(days=offset)).replace(
                hour=self.hour, minute=self.minute, second=0, microsecond=0
            )
            if day.weekday() in self.weekdays and day > local:
                return day.astimezone(UTC)
        raise ValueError("schedule has no next occurrence")


class IntelligenceReport(Model):
    report_id: Digest
    workflow_id: WorkflowId
    as_of: UtcTime
    valid_until: UtcTime
    status: Literal["COMPLETE", "PARTIAL", "BLOCKED"]
    evidence: dict[str, Any]
    commentary: tuple[Text, ...] = ()
    missing_information: tuple[Text, ...]
    conclusions: tuple[Text, ...]
    outcome_probability: Literal["PROBABILITY_NOT_ESTABLISHED"] = "PROBABILITY_NOT_ESTABLISHED"
    execution_permission: Literal[False] = False


def performance_review(history: dict[str, Any], positions: list[dict[str, Any]]) -> dict[str, Any]:
    """Only complete closed broker position histories; partials aggregate to one outcome."""
    groups: dict[int, list[dict[str, Any]]] = {}
    for d in history.get("broker_deals", []):
        if d["deal_type"] in (0, 1) and d["position_id"]:
            groups.setdefault(d["position_id"], []).append(d)
    open_ids = {p["identifier"] for p in positions}
    outcomes = []
    incomplete = 0
    for identifier, deals in groups.items():
        entries = sum(float(d["volume"]) for d in deals if d["entry"] == 0)
        exits = sum(float(d["volume"]) for d in deals if d["entry"] == 1)
        if (
            identifier in open_ids
            or not entries
            or abs(entries - exits) > 1e-8
            or any(d["entry"] in (2, 3) for d in deals)
        ):
            incomplete += 1
            continue
        net = sum(sum(float(d[k]) for k in ("profit", "commission", "swap", "fee")) for d in deals)
        outcomes.append(
            {
                "position_identifier": identifier,
                "net_pnl": net,
                "closed_at": max(d["time"] for d in deals),
                "deals": len(deals),
            }
        )
    pnl = [o["net_pnl"] for o in outcomes]
    wins, losses = [v for v in pnl if v > 0], [v for v in pnl if v < 0]
    return {
        "complete_closed_positions": outcomes,
        "incomplete_or_open_groups": incomplete,
        "sample_size": len(pnl),
        "historical_win_rate": len(wins) / len(pnl) if pnl else None,
        "average_win": sum(wins) / len(wins) if wins else None,
        "average_loss": sum(losses) / len(losses) if losses else None,
        "net_expectancy": sum(pnl) / len(pnl) if pnl else None,
        "profit_factor": sum(wins) / -sum(losses) if losses else None,
        "missed_opportunity_profit": None,
        "risk_adjusted_returns": None,
        "limitations": [
            "Declared broker-history coverage only; small samples establish no profitability",
            "No risk-adjusted returns without validated cashflow-adjusted return series",
            "Missed opportunities and alternate fills are not observable counterfactual profits",
        ],
    }


def build_report(
    adapter: ReadOnlyTradingAdapter, workflow: WorkflowId, now: datetime
) -> IntelligenceReport:
    observations: dict[str, Any] = {}
    missing: list[str] = []
    validity = [now + timedelta(minutes=15)]

    def read(
        name: str, symbol: Symbol | None = None, timeframe: Timeframe | None = None
    ) -> dict[str, Any]:
        args: dict[str, Any] = {"limit": 500}
        if symbol:
            args["symbol"] = symbol.value
        if timeframe:
            args["timeframe"] = timeframe.value
        result = adapter.call(name, args)
        key = (
            name
            + (":" + symbol.value if symbol else "")
            + (":" + timeframe.value if timeframe else "")
        )
        observations[key] = result
        if result["status"] != "AVAILABLE":
            missing.append(key + ":" + result["reason"])
        else:
            validity.append(datetime.fromisoformat(result["valid_until"]))
            if result.get("issues"):
                missing.append(key + ":CONFLICTING_OR_INCOMPLETE_EVIDENCE")
        return result

    market = workflow in {
        "daily-market-intelligence",
        "london-session-preparation",
        "new-york-session-preparation",
    }
    read("get_system_health")
    if market:
        for symbol in Symbol:
            context_response = read("get_market_context", symbol)
            for tool in (
                "get_market_data",
                "get_key_levels",
                "get_market_structure",
                "get_liquidity_zones",
                "get_market_regime",
                "get_approved_strategies",
                "get_active_setups",
            ):
                read(tool, symbol)
            for tf in (Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15, Timeframe.M5):
                read("get_market_data", symbol, tf)
            if context_response["status"] == "AVAILABLE":
                try:
                    context = MarketOutlook.model_validate(context_response["data"])
                    higher = [
                        f.direction
                        for f in context.frames
                        if f.timeframe in {Timeframe.D1, Timeframe.H4}
                    ]
                    if (
                        not context.ready
                        or context.replay
                        or len(higher) != 2
                        or higher[0] != higher[1]
                        or Direction.UNKNOWN in higher
                        or context.higher_timeframe_direction != higher[0]
                    ):
                        missing.append(symbol.value + ":CONTEXT_UNREADY_OR_CONFLICTING")
                except Exception:
                    missing.append(symbol.value + ":CONTEXT_SCHEMA_INVALID")
                    observations["get_market_context:" + symbol.value] = {
                        "status": "UNAVAILABLE",
                        "reason": "CONTEXT_SCHEMA_INVALID",
                        "data": None,
                    }
    else:
        account = read("get_account_risk")
        positions = read("get_open_positions")
        history = read("get_trade_history")
        if account["status"] == "AVAILABLE":
            data = account["data"]
            if not data.get("complete") or data.get("risk") is None:
                missing.append("PORTFOLIO_RECONCILIATION_OR_RISK_STATE_UNKNOWN")
        if history["status"] == positions["status"] == "AVAILABLE":
            observations["performance_review"] = performance_review(
                history["data"], positions["data"].get("positions", [])
            )
        for symbol in Symbol:
            read("get_strategy_performance", symbol)
            read("get_approved_strategies", symbol)
            read("get_active_setups", symbol)
    health = observations["get_system_health"]
    if health["status"] == "AVAILABLE" and not health["data"].get("all_healthy"):
        missing.append("SYSTEM_HEALTH_REQUIRES_INVESTIGATION")
    available = sum(
        isinstance(v, dict) and v.get("status") == "AVAILABLE" for v in observations.values()
    )
    result = IntelligenceReport(
        report_id="0" * 64,
        workflow_id=workflow,
        as_of=now,
        valid_until=min(validity),
        status="COMPLETE" if not missing else "PARTIAL" if available else "BLOCKED",
        evidence=observations,
        missing_information=tuple(missing),
        conclusions=(
            "Observations and scenarios do not establish profitable trading or authorize execution",
            "Investigate missing/conflicting evidence before relying on this briefing"
            if missing
            else "All required read inputs were available at the report cutoff",
            "Research needs chronological verification, review and separate operator activation",
        ),
    )
    return result.model_copy(
        update={
            "report_id": hashlib.sha256(
                result.model_dump_json(exclude={"report_id"}).encode()
            ).hexdigest()
        }
    )


def write_report(report: IntelligenceReport, root: Path) -> Path:
    target = root / report.report_id
    target.mkdir(parents=True, exist_ok=True)
    (target / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
    lines = [
        "# " + report.workflow_id,
        "",
        f"As of {report.as_of.isoformat()}; valid until {report.valid_until.isoformat()}.",
        "Status: " + report.status,
        "",
        "## Evidence",
    ]
    for name, result in report.evidence.items():
        if isinstance(result, dict) and "status" in result:
            lines.append(
                f"- {name}: {result['status']}; source time {result.get('as_of', 'UNAVAILABLE')}; "
                + str(result.get("reason", "timestamped source"))
            )
        if (
            name.startswith("get_market_context:")
            and isinstance(result, dict)
            and result.get("status") == "AVAILABLE"
        ):
            context = MarketOutlook.model_validate(result["data"])
            symbol = context.symbol.value
            (target / (symbol + ".md")).write_text(markdown(context), encoding="utf-8")
            for tf in (Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15, Timeframe.M5):
                data = report.evidence.get("get_market_data:" + symbol + ":" + tf.value, {})
                if data.get("status") == "AVAILABLE":
                    series = BarSeries.model_validate(data["data"])
                    (target / (symbol + "-" + tf.value + ".svg")).write_text(
                        chart_svg(series, context), encoding="utf-8"
                    )
    lines += [
        "",
        "## Commentary",
        *(report.commentary or ("No AI commentary supplied; evidence is retained separately.",)),
        "",
        "## Missing information",
        *("- " + item for item in report.missing_information),
        "",
        "## Conclusions",
        *("- " + item for item in report.conclusions),
    ]
    (target / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    account = report.evidence.get("get_account_risk", {})
    if account.get("status") == "AVAILABLE":
        history = account["data"].get("equity_history", [])
        if len(history) >= 2:
            svg = Element("svg", xmlns="http://www.w3.org/2000/svg", width="1000", height="300")
            values = [float(p["equity"]) for p in history]
            low, high = min(values), max(values)
            points = " ".join(
                f"{20 + i * 960 / (len(values) - 1):.2f},"
                f"{270 - (v - low) * 230 / max(high - low, 1e-9):.2f}"
                for i, v in enumerate(values)
            )
            SubElement(svg, "polyline", points=points, fill="none", stroke="#2463ad")
            SubElement(
                svg, "text", x="20", y="20"
            ).text = "Broker equity observations; cashflows are not investment returns"
            (target / "equity.svg").write_text(tostring(svg, encoding="unicode"), encoding="utf-8")
            if all("drawdown" in p for p in history):
                drawdowns = [float(p["drawdown"]) for p in history]
                scale = max(max(drawdowns), 0.001)
                drawdown_svg = Element(
                    "svg", xmlns="http://www.w3.org/2000/svg", width="1000", height="300"
                )
                drawdown_points = " ".join(
                    f"{20 + i * 960 / (len(drawdowns) - 1):.2f},{30 + v * 230 / scale:.2f}"
                    for i, v in enumerate(drawdowns)
                )
                SubElement(
                    drawdown_svg, "polyline", points=drawdown_points, fill="none", stroke="#ad3424"
                )
                SubElement(
                    drawdown_svg, "text", x="20", y="20"
                ).text = "Drawdown from observed cashflow-adjusted equity peak"
                (target / "drawdown.svg").write_text(
                    tostring(drawdown_svg, encoding="unicode"), encoding="utf-8"
                )
    return target
