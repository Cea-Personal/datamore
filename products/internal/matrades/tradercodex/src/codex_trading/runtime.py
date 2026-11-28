"""Explicit local composition. No network clients, loop, AI calls or broker startup."""

from codex_trading.components.assurance import TradeAssuranceEngine
from codex_trading.components.risk import PortfolioRiskEngine
from codex_trading.components.strategies import StrategyRegistry
from codex_trading.config import Settings, load_production_config
from codex_trading.decision import DecisionService
from codex_trading.persistence import SQLiteJournal


def build_decision_service(settings: Settings, journal: SQLiteJournal) -> DecisionService:
    production = load_production_config(settings)
    digest = journal.register_configuration(settings, production)
    return DecisionService(
        TradeAssuranceEngine(StrategyRegistry(production), settings.risk),
        PortfolioRiskEngine(settings.risk),
        journal,
        settings.mode,
        digest,
    )
