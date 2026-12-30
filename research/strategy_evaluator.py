"""Strategy evaluation metrics and C++ backtester CLI integration."""

import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


@dataclass(frozen=True)
class EvaluationSummary:
    total_return_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float


def evaluate_equity_curve(equity_curve: List[float], trading_days_per_year: int = 252) -> EvaluationSummary:
    """Compute standard risk-adjusted performance metrics from an equity curve."""
    if len(equity_curve) < 2 or equity_curve[0] <= 0:
        raise ValueError("Equity curve must have >= 2 positive points")

    total_ret = ((equity_curve[-1] - equity_curve[0]) / equity_curve[0]) * 100.0
    peak = equity_curve[0]
    max_dd = 0.0
    for eq in equity_curve:
        if eq > peak:
            peak = eq
        dd = ((peak - eq) / peak) * 100.0 if peak > 0 else 0.0
        if dd > max_dd:
            max_dd = dd

    rets = [(equity_curve[i] - equity_curve[i - 1]) / equity_curve[i - 1] for i in range(1, len(equity_curve))]
    mean_r = sum(rets) / len(rets)
    var_r = sum((r - mean_r) ** 2 for r in rets) / max(len(rets) - 1, 1)
    std_r = math.sqrt(var_r)
    sharpe = (mean_r / std_r) * math.sqrt(trading_days_per_year) if std_r > 1e-12 else 0.0

    downside = [r for r in rets if r < 0.0]
    if len(downside) >= 2:
        d_var = sum(r ** 2 for r in downside) / len(downside)
        d_std = math.sqrt(d_var)
        sortino = (mean_r / d_std) * math.sqrt(trading_days_per_year) if d_std > 1e-12 else 0.0
    else:
        sortino = 0.0

    ann_ret = ((equity_curve[-1] / equity_curve[0]) ** (trading_days_per_year / len(rets)) - 1.0) * 100.0
    calmar = (ann_ret / max_dd) if max_dd > 1e-12 else 0.0

    return EvaluationSummary(
        total_return_pct=total_ret,
        max_drawdown_pct=max_dd,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        calmar_ratio=calmar,
    )


def _default_cpp_cli_path() -> Path:
    for candidate in (
        Path("backtester/engine/backtester_cli"),
        Path("backtester/engine/backtester_cli.exe"),
    ):
        if candidate.exists():
            return candidate
    return Path("backtester/engine/backtester_cli.exe")


def run_cpp_backtester(
    csv_path: str | Path,
    ticker: str,
    strategy: str = "sma",
    initial_cash: float = 100000.0,
    cli_path: str | Path | None = None,
) -> Dict[str, str]:
    """Invoke the compiled C++ backtester_cli executable and parse key=value output."""
    exe = Path(cli_path) if cli_path is not None else _default_cpp_cli_path()
    if not exe.exists():
        raise FileNotFoundError(f"Backtester CLI not found: {exe}")

    proc = subprocess.run(
        [
            str(exe),
            "--csv", str(csv_path),
            "--ticker", ticker,
            "--strategy", strategy,
            "--cash", str(initial_cash),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    results: Dict[str, str] = {}
    for line in proc.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            results[k.strip()] = v.strip()
    return results
