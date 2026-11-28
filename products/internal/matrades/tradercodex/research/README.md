# Codex research workflow

Research is offline and produces proposals, never production edits or trading orders.
Use `research/output/` for ignored local datasets/reports; retain important approved
evidence through a separate controlled archive. The deterministic runtime imports no
LLM framework and does not depend on Codex availability.

Stage 3 commands and precise execution assumptions are documented in
[the strategy research guide](../docs/STAGE_3_STRATEGY_ENGINE.md). Use
`config/strategies.json` for explicit draft/version definitions and instrument-specific
copies of the cost and predeclared-plan examples. Generated research artifacts do
not change that manifest or the empty production runtime configuration.

1. State a falsifiable hypothesis and objective strategy rules. Predeclare validation
   periods, after-cost expectancy, drawdown/stability criteria and reasons to reject it.
2. Identify permitted providers and preserve timestamps, record IDs, raw evidence and
   hashes. Record instrument, time zone/session, broker contract and cost assumptions,
   missingness and any revisions. Never invent data or silently substitute synthetic bars.
3. Use chronological research/validation/holdout data. Control leakage, parameter search,
   multiple comparisons, nonstationarity and look-ahead availability of fundamentals.
4. Run realistic backtesting and sensitivity tests; report costs, trade count, uncertainty,
   expectancy, drawdown and stability across instruments/regimes. Separate real historical
   results from synthetic correctness tests. Document limitations and failed hypotheses.
5. Produce a `ValidationReport` with dataset, code/report hashes, explicit costs and research
   criteria outcome. No `passed_research_criteria` value confers approval. Forward testing
   and operational validation remain necessary.
6. Propose an exact versioned configuration diff and evidence package for operator review.
   Research authors and runtime have no promotion API. Only an operator-controlled workflow
   may add reviewed approval references to the production manifest in a later stage.
7. Evaluate actual outcomes through journal analysis. Propose bounded changes; rerun
   validation and seek operator approval before activation. Do not optimize directly
   against a repeatedly observed holdout or silently change risk limits.

A 55–60% win rate is an aspirational research objective. Positive after-cost expectancy,
drawdown control and stability matter more than selecting a familiar strategy or promising
a win probability. No empirical strategy validation is performed or claimed in stage 1.
