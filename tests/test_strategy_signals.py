import pandas as pd

from app.models import AppMode, PortfolioSnapshot, SignalAction, StrategyContext
from app.plugins.strategies.ema_crossover import EMACrossoverStrategy


def test_ema_crossover_generates_buy_signal():
    market_frame = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=8, freq="h", tz="UTC"),
            "open": [10, 10, 10, 10, 9, 8, 7, 11],
            "high": [10.2, 10.2, 10.2, 10.2, 9.2, 8.2, 7.2, 11.2],
            "low": [9.8, 9.8, 9.8, 9.8, 8.8, 7.8, 6.8, 10.8],
            "close": [10, 10, 10, 10, 9, 8, 7, 11],
            "volume": [100] * 8,
        }
    )
    strategy = EMACrossoverStrategy(parameters={"fast_period": 2, "slow_period": 4, "signal_confidence": 0.8})
    context = StrategyContext(
        symbol="BTC/USDT",
        timeframe="1h",
        parameters=strategy.parameters,
        mode=AppMode.BACKTEST,
        portfolio=PortfolioSnapshot(
            timestamp=market_frame.iloc[-1]["timestamp"].to_pydatetime(),
            cash=10000,
            realized_pnl=0,
            unrealized_pnl=0,
            total_equity=10000,
        ),
    )
    signal = strategy.generate_signal("BTC/USDT", market_frame, context)
    assert signal.action == SignalAction.BUY
    assert signal.stop_loss is not None
