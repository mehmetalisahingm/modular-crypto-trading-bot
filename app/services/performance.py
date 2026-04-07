from __future__ import annotations

import math

import numpy as np

from app.models import BacktestResult, Trade


def build_backtest_result(
    strategy_name: str,
    symbol: str,
    timeframe: str,
    starting_balance: float,
    final_equity: float,
    equity_curve: list[float],
    trades: list[Trade],
) -> BacktestResult:
    returns = np.diff(equity_curve) / np.array(equity_curve[:-1]) if len(equity_curve) > 1 else np.array([])
    wins = [trade.realized_pnl for trade in trades if trade.realized_pnl > 0]
    losses = [trade.realized_pnl for trade in trades if trade.realized_pnl <= 0]
    total_return_pct = ((final_equity - starting_balance) / starting_balance) * 100 if starting_balance else 0.0
    net_profit = final_equity - starting_balance
    win_rate = (len(wins) / len(trades)) * 100 if trades else 0.0
    max_drawdown_pct = calculate_max_drawdown(equity_curve)
    sharpe_ratio = calculate_sharpe_ratio(returns)
    average_win = float(np.mean(wins)) if wins else 0.0
    average_loss = float(np.mean(losses)) if losses else 0.0
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    profit_factor = gross_profit / gross_loss if gross_loss else math.inf if gross_profit else 0.0

    metrics = {
        "total_return_pct": total_return_pct,
        "net_profit": net_profit,
        "win_rate": win_rate,
        "max_drawdown_pct": max_drawdown_pct,
        "sharpe_ratio": sharpe_ratio,
        "trade_count": len(trades),
        "average_win": average_win,
        "average_loss": average_loss,
        "profit_factor": float(profit_factor if math.isfinite(profit_factor) else 999.0),
        "final_equity": final_equity,
    }
    return BacktestResult(
        strategy_name=strategy_name,
        symbol=symbol,
        timeframe=timeframe,
        starting_balance=starting_balance,
        final_equity=final_equity,
        total_return_pct=total_return_pct,
        net_profit=net_profit,
        win_rate=win_rate,
        max_drawdown_pct=max_drawdown_pct,
        sharpe_ratio=sharpe_ratio,
        trade_count=len(trades),
        average_win=average_win,
        average_loss=average_loss,
        profit_factor=float(metrics["profit_factor"]),
        equity_curve=equity_curve,
        trades=trades,
        metrics=metrics,
    )


def calculate_max_drawdown(equity_curve: list[float]) -> float:
    if not equity_curve:
        return 0.0
    peak = equity_curve[0]
    max_drawdown = 0.0
    for value in equity_curve:
        peak = max(peak, value)
        if peak == 0:
            continue
        drawdown = ((peak - value) / peak) * 100
        max_drawdown = max(max_drawdown, drawdown)
    return max_drawdown


def calculate_sharpe_ratio(returns: np.ndarray, annualization_factor: int = 252) -> float:
    if returns.size == 0:
        return 0.0
    volatility = returns.std()
    if volatility == 0:
        return 0.0
    return float((returns.mean() / volatility) * np.sqrt(annualization_factor))
