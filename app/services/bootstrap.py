from __future__ import annotations

from dataclasses import dataclass

from app.config.loader import LoadedConfig, load_config
from app.core.logging import configure_logging
from app.db.repository import TradingRepository
from app.db.session import create_session_factory
from app.engine.backtest_engine import BacktestEngine
from app.engine.trading_engine import TradingEngine
from app.exchanges.base import BaseExchange
from app.exchanges.factory import create_exchange
from app.plugins.base import RiskPlugin, StrategyPlugin
from app.plugins.discovery import build_risk_plugin, build_strategy


@dataclass(slots=True)
class AppContext:
    loaded_config: LoadedConfig
    repository: TradingRepository
    exchange: BaseExchange
    strategies: list[StrategyPlugin]
    risk_plugins: list[RiskPlugin]
    logger: object


def build_context(config_path: str) -> AppContext:
    loaded_config = load_config(config_path)
    logger = configure_logging(loaded_config.app.logging.level)
    session_factory = create_session_factory(loaded_config.app.database_url)
    repository = TradingRepository(session_factory=session_factory)
    strategies = [
        build_strategy(item.plugin, item.parameters)
        for item in loaded_config.app.strategies
        if item.enabled
    ]
    risk_plugins = [
        build_risk_plugin(item.plugin, item.parameters)
        for item in loaded_config.app.risk_modules
        if item.enabled
    ]
    if not strategies:
        raise ValueError("At least one strategy must be enabled")
    exchange = create_exchange(config=loaded_config, logger=logger)
    return AppContext(
        loaded_config=loaded_config,
        repository=repository,
        exchange=exchange,
        strategies=strategies,
        risk_plugins=risk_plugins,
        logger=logger,
    )


def build_trading_engine(config_path: str) -> TradingEngine:
    context = build_context(config_path)
    return TradingEngine(
        config=context.loaded_config,
        exchange=context.exchange,
        repository=context.repository,
        strategies=context.strategies,
        risk_plugins=context.risk_plugins,
        logger=context.logger,
    )


def build_backtest_engine(config_path: str) -> BacktestEngine:
    context = build_context(config_path)
    return BacktestEngine(
        config=context.loaded_config,
        exchange=context.exchange,
        repository=context.repository,
        strategies=context.strategies,
        risk_plugins=context.risk_plugins,
        logger=context.logger,
    )

