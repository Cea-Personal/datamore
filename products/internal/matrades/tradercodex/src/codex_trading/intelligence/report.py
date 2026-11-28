"""Deterministic JSON/Markdown and standalone annotated SVG price charts."""

from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import Element, SubElement, tostring

from codex_trading.intelligence.engine import closed_candles
from codex_trading.intelligence.models import BarSeries, MarketOutlook


def markdown(report: MarketOutlook) -> str:
    lines = [
        f"# {report.symbol.value} market outlook",
        "",
        f"As of {report.as_of.isoformat()} UTC; valid until {report.valid_until.isoformat()}.",
        f"Report `{report.report_id}`; policy `{report.policy_sha256}`; replay={report.replay}.",
        "",
        f"Regime: **{report.regime.value}**. "
        f"Higher-timeframe direction: **{report.higher_timeframe_direction.value}**.",
        "",
        "## Confirmed technical observations",
        "",
    ]
    for frame in report.frames:
        lines.extend(
            [
                f"- {frame.timeframe.value}: {frame.regime.value}; volatility {frame.volatility}; "
                f"last closed {frame.last_closed_at}; ready={frame.ready}; "
                f"data `{frame.used_candles_sha256}`.",
                f"  Source {frame.source.provider}; "
                f"collected {frame.source.received_at.isoformat()}; "
                f"issues: {', '.join(frame.issues) or 'none'}. ",
            ]
        )
    lines.extend(
        [
            "",
            "## Key levels and inferred liquidity",
            "",
            "| Type | Timeframe | Zone | Confirmation UTC | Status |",
            "|---|---|---|---|---|",
        ]
    )
    for level in report.significant_levels:
        lines.append(
            f"| {level.level_type} | {level.timeframe.value} | "
            f"{level.low:.10g}–{level.high:.10g} | "
            f"{level.confirmed_at.isoformat()} | {level.status} |"
        )
    lines.extend(["", "## Sourced facts (not interpretations)", ""])
    for fact in report.fundamentals.facts:
        statement = fact.statement.replace("\n", " ").replace("[", "(").replace("]", ")")
        lines.append(
            f"- {'Confirmed by supplied source' if fact.confirmed else 'UNCONFIRMED'}: "
            f"{statement}. Source: <{fact.source_url}>; "
            f"published {fact.source.observed_at.isoformat()}, "
            f"received {fact.source.received_at.isoformat()}, event {fact.event_at}; "
            f"evidence `{fact.source.sha256}`."
        )
    lines.extend(
        [
            "- Missing source categories: "
            f"{', '.join(c.value for c in report.fundamentals.missing_categories) or 'none'}.",
            "- Conflicting facts: "
            f"{', '.join(report.fundamentals.conflicting_fact_ids) or 'none detected'}.",
            f"- Event risk: {report.fundamentals.event_risk}.",
            "",
            "## Interpretations and conditional scenarios",
            "",
            *report.fundamentals.interpretations,
        ]
    )
    for scenario in report.scenarios:
        lines.extend(
            [
                "",
                f"### {scenario.direction.value}: {scenario.thesis}",
                "",
                *["- Confirm: " + item for item in scenario.confirmation],
                *["- Invalidate: " + item for item in scenario.invalidation],
            ]
        )
    lines.extend(
        [
            "",
            "## No-trade conditions",
            "",
            *["- " + reason for reason in report.no_trade_reasons],
            "- No scenario establishes profitability or authorizes an order.",
            "",
            "## Method limitations",
            "",
            *["- " + item for item in report.assumptions],
            "",
        ]
    )
    return "\n".join(lines)


def chart_svg(series: BarSeries, report: MarketOutlook) -> str:
    candles = closed_candles(series, report.as_of, replay=report.replay)[-150:]
    svg = Element(
        "svg",
        xmlns="http://www.w3.org/2000/svg",
        width="1200",
        height="650",
        viewBox="0 0 1200 650",
    )
    SubElement(svg, "rect", width="1200", height="650", fill="#ffffff")

    def text(x: float, y: float, value: str) -> None:
        SubElement(
            svg,
            "text",
            x=str(x),
            y=str(y),
            fill="#15202b",
            attrib={"font-size": "12", "font-family": "sans-serif"},
        ).text = value

    text(
        40,
        28,
        f"{report.symbol.value} {series.timeframe.value} | {report.as_of.isoformat()} | "
        "annotated price patterns, not trade instructions",
    )
    if not candles:
        text(40, 80, "NO CLOSED MARKET DATA")
        return tostring(svg, encoding="unicode")
    lo, hi = float(min(c.low for c in candles)), float(max(c.high for c in candles))
    pad = max((hi - lo) * 0.08, hi * 1e-5)
    lo, hi = lo - pad, hi + pad

    def y(value: float) -> float:
        return 570 - (value - lo) / (hi - lo) * 500

    for index, candle in enumerate(candles):
        x = 65 + index * 1000 / len(candles)
        color = "#16836b" if candle.close >= candle.open else "#be3c50"
        SubElement(
            svg,
            "line",
            x1=str(x),
            x2=str(x),
            y1=str(y(float(candle.high))),
            y2=str(y(float(candle.low))),
            stroke=color,
        )
        SubElement(
            svg,
            "rect",
            x=str(x - 2),
            y=str(y(float(max(candle.open, candle.close)))),
            width="4",
            height=str(max(1, abs(y(float(candle.open)) - y(float(candle.close))))),
            fill=color,
        )
    for level in [
        level
        for level in report.significant_levels
        if level.timeframe == series.timeframe and lo <= level.low <= hi
    ][:10]:
        SubElement(
            svg,
            "line",
            x1="50",
            x2="1090",
            y1=str(y(level.low)),
            y2=str(y(level.low)),
            stroke="#5069a6",
            attrib={"stroke-dasharray": "4 4"},
        )
        text(70, y(level.low) - 3, level.level_type + f" {level.low:.8g}")
    analysis = next((f for f in report.frames if f.timeframe == series.timeframe), None)
    if analysis:
        for swing in analysis.swings:
            for index, candle in enumerate(candles):
                if candle.time == swing.formed_at:
                    text(
                        65 + index * 1000 / len(candles),
                        y(swing.price) - 8,
                        swing.classification + " " + swing.kind,
                    )
        for event in analysis.events[-12:]:
            for index, candle in enumerate(candles):
                if candle.end_time(series.timeframe) == event.confirmed_at:
                    text(65 + index * 1000 / len(candles), y(event.price) + 15, event.kind)
    for step in range(6):
        price = lo + (hi - lo) * step / 5
        text(1095, y(price), f"{price:.8g}")
    text(50, 605, candles[0].time.isoformat() + " UTC")
    text(750, 605, candles[-1].time.isoformat() + " UTC")
    text(50, 630, "Source " + series.source.provider + " | " + series.source.sha256[:32])
    return tostring(svg, encoding="unicode")


def write_report(report: MarketOutlook, series: tuple[BarSeries, ...], root: Path) -> Path:
    directory = root / report.symbol.value / report.report_id
    if directory.exists():
        if (directory / "outlook.json").read_text(encoding="utf-8") != report.model_dump_json(
            indent=2
        ):
            raise ValueError("report identity collision")
        return directory
    if not directory.resolve().is_relative_to(root.resolve()):
        raise ValueError("report path escapes output root")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent, prefix=".partial-") as temporary:
        stage = Path(temporary)
        (stage / "outlook.md").write_text(markdown(report), encoding="utf-8")
        for item in series:
            (stage / (item.timeframe.value + ".svg")).write_text(
                chart_svg(item, report), encoding="utf-8"
            )
        (stage / "outlook.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
        stage.rename(directory)  # Publish only the complete artifact directory.
    return directory
