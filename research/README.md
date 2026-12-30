# Research Component

Quantitative research, causal indicator calculations, strategy evaluation, and unified workflow CLI.

## Language & Runtime
- **Python 3.10+** (standard library only; optionally invokes the compiled C++ `backtester_cli` executable)

## Modules
- `market_analysis.py` — `PriceBar`, `load_ticker_bars`, `rolling_sma`, `rolling_rsi`, and market statistics.
- `signal_generator.py` — Causal signal generators (`sma_crossover_signals`, `mean_reversion_signals`) using prior-bar closes to avoid look-ahead bias.
- `strategy_evaluator.py` — `EvaluationSummary`, `evaluate_equity_curve` (return, max drawdown, Sharpe, Sortino, Calmar), and `run_cpp_backtester`.
- `run_workflow.py` — Unified CLI combining data loading, indicators, Python simulation bot, and optional C++ backtester comparison.

## Usage
```powershell
python research\run_workflow.py --csv data\processed\historical_ohlcv.csv --ticker RELIANCE --strategy sma --cash 100000
```
