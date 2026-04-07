from __future__ import annotations

import logging

from app.config.loader import LoadedConfig
from app.exchanges.base import BaseExchange
from app.exchanges.ccxt_exchange import CCXTExchange
from app.exchanges.mock_exchange import MockExchange
from app.models import AppMode


def create_exchange(config: LoadedConfig, logger: logging.Logger | None = None) -> BaseExchange:
    exchange_name = config.app.exchange.name.lower()
    if exchange_name == "mock" or config.app.mode == AppMode.BACKTEST:
        return MockExchange(
            csv_path=config.app.exchange.market_data_csv,
            starting_balance=config.app.portfolio.starting_cash,
        )
    return CCXTExchange(
        exchange_name=exchange_name,
        api_key=config.env.exchange_api_key,
        api_secret=config.env.exchange_api_secret,
        password=config.env.exchange_api_password,
        sandbox=config.app.exchange.sandbox,
        live_enabled=config.app.mode == AppMode.LIVE and config.app.live_trading_enabled and config.env.enable_live_trading,
        rate_limit_ms=config.app.exchange.rate_limit_ms,
        logger=logger,
    )
