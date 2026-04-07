from __future__ import annotations

from app.config.loader import LoadedConfig
from app.db.repository import TradingRepository
from app.engine.trading_engine import TradingEngine
from app.exchanges.base import BaseExchange
from app.plugins.base import RiskPlugin, StrategyPlugin
from app.services.performance import build_backtest_result
from app.utils.market_data import load_ohlcv_csv


class BacktestEngine(TradingEngine):
    def __init__(
        self,
        config: LoadedConfig,
        exchange: BaseExchange,
        repository: TradingRepository,
        strategies: list[StrategyPlugin],
        risk_plugins: list[RiskPlugin],
        logger,
    ) -> None:
        super().__init__(config=config, exchange=exchange, repository=repository, strategies=strategies, risk_plugins=risk_plugins, logger=logger)
        self.equity_curve: list[float] = []
        self.backtest_run_id: int | None = None

    def run_backtest(self):
        symbol = self.config.app.backtest.symbol
        dataframe = load_ohlcv_csv(self.config.app.backtest.csv_path)
        self.run_id = self.repository.create_run(
            mode="backtest",
            strategies=[strategy.metadata.name for strategy in self.strategies],
            symbols=[symbol],
        )
        self.backtest_run_id = self.repository.create_backtest_run(
            strategy_name="+".join(strategy.metadata.name for strategy in self.strategies),
            symbol=symbol,
            timeframe=self.config.app.backtest.timeframe,
            source_file=self.config.app.backtest.csv_path,
            starting_balance=self.config.app.backtest.starting_balance,
            config=self.config.app.model_dump(mode="json"),
        )
        for strategy in self.strategies:
            strategy.on_start()

        for idx in range(2, len(dataframe) + 1):
            window = dataframe.iloc[:idx].tail(self.config.app.runtime.lookback_bars).reset_index(drop=True)
            self._process_candles(symbol=symbol, candles=window)
            latest = window.iloc[-1]
            snapshot = self.portfolio.snapshot(
                timestamp=latest["timestamp"].to_pydatetime(),
                prices={symbol: float(latest["close"])},
            )
            self.equity_curve.append(snapshot.total_equity)
            self.repository.record_metric(
                run_id=self.run_id,
                metric_type="equity_curve",
                payload={"timestamp": latest["timestamp"].isoformat(), "equity": snapshot.total_equity},
            )

        final_timestamp = dataframe.iloc[-1]["timestamp"].to_pydatetime()
        self.force_close_all(timestamp=final_timestamp)
        final_snapshot = self.portfolio.snapshot(
            timestamp=final_timestamp,
            prices={symbol: float(dataframe.iloc[-1]["close"])},
        )
        self.equity_curve.append(final_snapshot.total_equity)
        result = build_backtest_result(
            strategy_name="+".join(strategy.metadata.name for strategy in self.strategies),
            symbol=symbol,
            timeframe=self.config.app.backtest.timeframe,
            starting_balance=self.config.app.backtest.starting_balance,
            final_equity=final_snapshot.total_equity,
            equity_curve=self.equity_curve,
            trades=self.portfolio.closed_trades,
        )
        if self.backtest_run_id is not None:
            self.repository.complete_backtest_run(
                backtest_run_id=self.backtest_run_id,
                final_equity=result.final_equity,
                metrics=result.metrics,
            )
        if self.run_id is not None:
            self.repository.complete_run(run_id=self.run_id, status="completed", metrics=result.metrics)
        for strategy in self.strategies:
            strategy.on_stop()
            strategy.on_shutdown()
        return result
