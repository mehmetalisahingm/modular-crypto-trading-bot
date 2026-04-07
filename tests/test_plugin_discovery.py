from app.plugins.discovery import build_risk_plugin, build_strategy, discover_risk_plugins, discover_strategy_plugins


def test_plugin_discovery_lists_expected_plugins():
    strategies = discover_strategy_plugins()
    risks = discover_risk_plugins()
    assert {"ema_crossover", "rsi_mean_reversion", "breakout"}.issubset(strategies.keys())
    assert {"fixed_fractional", "max_daily_loss", "max_concurrent_positions", "volatility_position_sizer"}.issubset(risks.keys())


def test_plugin_builders_return_instances():
    strategy = build_strategy("ema_crossover", {"fast_period": 3, "slow_period": 8})
    risk = build_risk_plugin("fixed_fractional", {"risk_pct": 0.01})
    assert strategy.metadata.name == "ema_crossover"
    assert risk.metadata.name == "fixed_fractional"

