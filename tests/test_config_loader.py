from pathlib import Path

import pytest
import yaml

from app.config.loader import load_config


def test_live_config_requires_env_confirmation(tmp_path: Path, monkeypatch):
    config = {
        "mode": "live",
        "database_url": "sqlite:///./test.db",
        "live_trading_enabled": True,
        "exchange": {"name": "binance", "sandbox": True},
        "runtime": {"symbols": ["BTC/USDT"]},
        "portfolio": {"starting_cash": 10000},
        "strategies": [{"plugin": "ema_crossover", "enabled": True, "parameters": {"fast_period": 2, "slow_period": 4}}],
        "risk_modules": [],
    }
    path = tmp_path / "live.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    monkeypatch.delenv("ENABLE_LIVE_TRADING", raising=False)
    monkeypatch.delenv("EXCHANGE_API_KEY", raising=False)
    monkeypatch.delenv("EXCHANGE_API_SECRET", raising=False)

    with pytest.raises(ValueError):
        load_config(path)


def test_default_non_live_mode_is_safe(tmp_path: Path):
    config = {
        "mode": "dry_run",
        "database_url": "sqlite:///./test.db",
        "exchange": {"name": "mock"},
        "runtime": {"symbols": ["BTC/USDT"]},
        "portfolio": {"starting_cash": 10000},
        "strategies": [{"plugin": "ema_crossover", "enabled": True, "parameters": {"fast_period": 2, "slow_period": 4}}],
        "risk_modules": [],
    }
    path = tmp_path / "dry.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    loaded = load_config(path)
    assert loaded.app.mode.value == "dry_run"
    assert loaded.app.live_trading_enabled is False
