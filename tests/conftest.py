from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
import yaml


@pytest.fixture()
def sample_market_frame() -> pd.DataFrame:
    timestamps = pd.date_range("2026-01-01", periods=16, freq="h", tz="UTC")
    closes = [10, 9, 8, 7, 6, 7, 8, 9, 10, 11, 10, 9, 8, 7, 8, 9]
    rows = []
    for ts, close in zip(timestamps, closes, strict=True):
        rows.append(
            {
                "timestamp": ts,
                "open": float(close),
                "high": float(close) + 0.4,
                "low": float(close) - 0.4,
                "close": float(close),
                "volume": 100.0,
            }
        )
    return pd.DataFrame(rows)


@pytest.fixture()
def temp_backtest_config(tmp_path: Path, sample_market_frame: pd.DataFrame) -> Path:
    csv_path = tmp_path / "sample.csv"
    sample_market_frame.to_csv(csv_path, index=False)
    config = {
        "mode": "backtest",
        "database_url": "sqlite:///:memory:",
        "exchange": {"name": "mock", "sandbox": True, "market_data_csv": str(csv_path)},
        "runtime": {
            "symbols": ["BTC/USDT"],
            "timeframe": "1h",
            "lookback_bars": 16,
            "poll_interval_sec": 1,
            "cooldown_minutes": 1,
            "duplicate_signal_window_sec": 0,
            "max_trades_per_day": 20,
            "max_position_notional": 1000,
        },
        "portfolio": {
            "starting_cash": 10000,
            "base_currency": "USDT",
            "fee_rate": 0.0,
            "slippage_bps": 0.0,
            "allow_short": False,
        },
        "logging": {"level": "INFO"},
        "api": {"host": "127.0.0.1", "port": 8000},
        "strategies": [
            {
                "plugin": "ema_crossover",
                "enabled": True,
                "parameters": {"fast_period": 2, "slow_period": 4, "signal_confidence": 0.8},
            }
        ],
        "risk_modules": [
            {"plugin": "fixed_fractional", "enabled": True, "parameters": {"risk_pct": 0.01, "min_notional": 10, "default_stop_loss_pct": 0.1}},
            {"plugin": "max_concurrent_positions", "enabled": True, "parameters": {"max_positions": 1}},
        ],
        "backtest": {
            "csv_path": str(csv_path),
            "starting_balance": 10000,
            "fee_rate": 0.0,
            "slippage_bps": 0.0,
            "symbol": "BTC/USDT",
            "timeframe": "1h",
        },
    }
    config_path = tmp_path / "backtest.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return config_path
