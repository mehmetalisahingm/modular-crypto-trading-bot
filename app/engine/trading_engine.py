from __future__ import annotations

import logging
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from threading import Event

import pandas as pd

from app.config.loader import LoadedConfig
from app.db.repository import TradingRepository
from app.execution.simulator import ExecutionSimulator
from app.exchanges.base import BaseExchange
from app.models import AppMode, OrderRequest, OrderSide, OrderStatus, PositionSide, RiskContext, RiskDecisionStatus, Signal, SignalAction, StrategyContext
from app.plugins.base import RiskPlugin, StrategyPlugin
from app.portfolio.manager import PortfolioManager


class TradingEngine:
    def __init__(
        self,
        config: LoadedConfig,
        exchange: BaseExchange,
        repository: TradingRepository,
        strategies: list[StrategyPlugin],
        risk_plugins: list[RiskPlugin],
        logger: logging.Logger,
    ) -> None:
        self.config = config
        self.exchange = exchange
        self.repository = repository
        self.strategies = strategies
        self.risk_plugins = risk_plugins
        self.logger = logger
        self.simulator = ExecutionSimulator(
            fee_rate=self.config.app.portfolio.fee_rate,
            slippage_bps=self.config.app.portfolio.slippage_bps,
        )
        self.portfolio = PortfolioManager(
            starting_cash=self.config.app.portfolio.starting_cash,
            base_currency=self.config.app.portfolio.base_currency,
            allow_short=self.config.app.portfolio.allow_short,
        )
        self.last_order_at: dict[tuple[str, str], datetime] = {}
        self.cooldowns: dict[str, datetime] = {}
        self.trades_today = 0
        self.current_day: date | None = None
        self.day_start_equity = self.config.app.portfolio.starting_cash
        self.current_prices: dict[str, float] = {}
        self.run_id: int | None = None
        self.signal_counts: dict[str, int] = defaultdict(int)

    def run(self, iterations: int | None = None, stop_event: Event | None = None) -> int:
        self.run_id = self.repository.create_run(
            mode=self.config.app.mode.value,
            strategies=[strategy.metadata.name for strategy in self.strategies],
            symbols=self.config.app.runtime.symbols,
        )
        for strategy in self.strategies:
            strategy.on_start()

        completed_iterations = 0
        final_status = "completed"
        try:
            while stop_event is None or not stop_event.is_set():
                for symbol in self.config.app.runtime.symbols:
                    candles = self._fetch_candles(symbol=symbol)
                    if len(candles) < 2:
                        continue
                    self._process_candles(symbol=symbol, candles=candles)

                completed_iterations += 1
                if iterations is not None and completed_iterations >= iterations:
                    break
                if hasattr(self.exchange, "advance") and not self.exchange.advance():
                    break
                if self.config.app.mode != AppMode.BACKTEST:
                    time.sleep(self.config.app.runtime.poll_interval_sec)
        except Exception:
            final_status = "failed"
            self.logger.exception("Engine loop failed", extra={"event": "engine_error"})
            raise
        finally:
            self._shutdown(final_status=final_status)
        return completed_iterations

    def _fetch_candles(self, symbol: str) -> pd.DataFrame:
        rows = self.exchange.fetch_ohlcv(
            symbol=symbol,
            timeframe=self.config.app.runtime.timeframe,
            limit=self.config.app.runtime.lookback_bars,
        )
        return pd.DataFrame([row.model_dump() for row in rows])

    def _process_candles(self, symbol: str, candles: pd.DataFrame) -> None:
        latest = candles.iloc[-1]
        timestamp = latest["timestamp"].to_pydatetime()
        current_price = float(latest["close"])
        self._roll_trading_day(timestamp=timestamp)
        self.current_prices[symbol] = current_price
        self.portfolio.update_market_price(symbol=symbol, price=current_price, timestamp=timestamp)

        protective_orders = self.portfolio.protective_exit_orders(
            symbol=symbol,
            candle={"timestamp": timestamp, "low": float(latest["low"]), "high": float(latest["high"])},
        )
        for order in protective_orders:
            self._execute_order(order=order, timestamp=timestamp, current_price=order.price or current_price)

        for strategy in self.strategies:
            context = StrategyContext(
                symbol=symbol,
                timeframe=self.config.app.runtime.timeframe,
                parameters=strategy.parameters,
                mode=self.config.app.mode,
                portfolio=self.portfolio.snapshot(timestamp=timestamp, prices=self.current_prices),
                current_position=self.portfolio.get_position(symbol),
            )
            signal = strategy.on_bar(symbol=symbol, candles=candles, context=context)
            if signal.action == SignalAction.HOLD:
                continue
            self.signal_counts[strategy.metadata.name] += 1
            order = self._signal_to_order(signal=signal, strategy_name=strategy.metadata.name, current_price=current_price)
            if order is None:
                continue
            if not self._passes_engine_guards(order=order, timestamp=timestamp, current_price=current_price):
                continue
            approved_order = self._apply_risk_pipeline(
                order=order,
                signal=signal,
                candles=candles,
                timestamp=timestamp,
                current_price=current_price,
            )
            if approved_order is None:
                continue
            if approved_order.quantity * current_price > self.config.app.runtime.max_position_notional and self.portfolio.get_position(symbol) is None:
                approved_order.quantity = round(self.config.app.runtime.max_position_notional / current_price, 8)
            if approved_order.quantity <= 0:
                continue
            self._execute_order(order=approved_order, timestamp=timestamp, current_price=current_price)
            strategy.on_order_filled(approved_order)

        snapshot = self.portfolio.snapshot(timestamp=timestamp, prices=self.current_prices)
        self.repository.record_metric(
            run_id=self.run_id,
            metric_type="portfolio_snapshot",
            payload={
                "timestamp": timestamp.isoformat(),
                "cash": snapshot.cash,
                "total_equity": snapshot.total_equity,
                "realized_pnl": snapshot.realized_pnl,
                "unrealized_pnl": snapshot.unrealized_pnl,
                "positions": len(snapshot.positions),
            },
        )

    def _signal_to_order(self, signal: Signal, strategy_name: str, current_price: float) -> OrderRequest | None:
        current_position = self.portfolio.get_position(signal.symbol)
        default_quantity = max(self.config.app.runtime.max_position_notional * 0.25, 100.0) / current_price
        quantity_hint = signal.quantity_hint or default_quantity

        if signal.action == SignalAction.BUY:
            if current_position and current_position.side == PositionSide.LONG:
                return None
            return OrderRequest(
                symbol=signal.symbol,
                side=OrderSide.BUY,
                quantity=round(quantity_hint, 8),
                strategy_name=strategy_name,
                reason=signal.reason,
                stop_loss=signal.stop_loss,
                take_profit=signal.take_profit,
                metadata=signal.metadata | {"signal_id": signal.signal_id, "confidence": signal.confidence},
            )

        if signal.action == SignalAction.SELL:
            if current_position and current_position.side == PositionSide.LONG:
                return OrderRequest(
                    symbol=signal.symbol,
                    side=OrderSide.SELL,
                    quantity=current_position.quantity,
                    strategy_name=strategy_name,
                    reason=signal.reason,
                    metadata=signal.metadata | {"signal_id": signal.signal_id, "confidence": signal.confidence},
                )
            if self.config.app.portfolio.allow_short:
                return OrderRequest(
                    symbol=signal.symbol,
                    side=OrderSide.SELL,
                    quantity=round(quantity_hint, 8),
                    strategy_name=strategy_name,
                    reason=signal.reason,
                    stop_loss=signal.stop_loss,
                    take_profit=signal.take_profit,
                    metadata=signal.metadata | {"signal_id": signal.signal_id, "confidence": signal.confidence},
                )
            return None

        if signal.action == SignalAction.CLOSE and current_position:
            return OrderRequest(
                symbol=signal.symbol,
                side=OrderSide.SELL if current_position.side == PositionSide.LONG else OrderSide.BUY,
                quantity=current_position.quantity,
                strategy_name=strategy_name,
                reason=signal.reason or "close_signal",
                metadata=signal.metadata | {"signal_id": signal.signal_id, "confidence": signal.confidence},
            )
        return None

    def _passes_engine_guards(self, order: OrderRequest, timestamp: datetime, current_price: float) -> bool:
        current_position = self.portfolio.get_position(order.symbol)
        opening_trade = current_position is None
        if opening_trade:
            cooldown_until = self.cooldowns.get(order.symbol)
            if cooldown_until and timestamp < cooldown_until:
                return False
            if self.trades_today >= self.config.app.runtime.max_trades_per_day:
                return False

        last_order_time = self.last_order_at.get((order.strategy_name, order.symbol))
        duplicate_window = self.config.app.runtime.duplicate_signal_window_sec
        if last_order_time and duplicate_window > 0 and (timestamp - last_order_time).total_seconds() < duplicate_window:
            return False

        notional = order.quantity * current_price
        if opening_trade and notional > self.config.app.runtime.max_position_notional:
            order.quantity = round(self.config.app.runtime.max_position_notional / current_price, 8)
        return order.quantity > 0

    def _apply_risk_pipeline(
        self,
        order: OrderRequest,
        signal: Signal,
        candles: pd.DataFrame,
        timestamp: datetime,
        current_price: float,
    ) -> OrderRequest | None:
        snapshot = self.portfolio.snapshot(timestamp=timestamp, prices=self.current_prices)
        daily_pnl = snapshot.total_equity - self.day_start_equity
        context = RiskContext(
            timestamp=timestamp,
            portfolio=snapshot,
            current_position=self.portfolio.get_position(order.symbol),
            daily_pnl=daily_pnl,
            open_positions=len(snapshot.positions),
            current_price=current_price,
            candles=candles,
            starting_balance=self.config.app.portfolio.starting_cash,
            trades_today=self.trades_today,
        )
        current_order = order
        for plugin in self.risk_plugins:
            decision = plugin.evaluate(order=current_order, signal=signal, context=context)
            if decision.status == RiskDecisionStatus.REJECT:
                self.repository.save_order(order=current_order, status=OrderStatus.REJECTED.value, mode=self.config.app.mode.value)
                self.logger.info(
                    "Order rejected by risk plugin",
                    extra={"event": "risk_reject", "context": {"plugin": plugin.metadata.name, "reason": decision.reason}},
                )
                return None
            if decision.order is not None:
                current_order = decision.order
        return current_order

    def _execute_order(self, order: OrderRequest, timestamp: datetime, current_price: float) -> None:
        existing_position = self.portfolio.get_position(order.symbol)
        if self.config.app.mode == AppMode.LIVE:
            if not self.config.app.live_trading_enabled or not self.config.env.enable_live_trading:
                raise RuntimeError("Live order path blocked by safety configuration")
            venue_result = self.exchange.create_order(order)
            fill_price = float(venue_result.get("price") or current_price)
            execution_result = self.simulator.execute(order=order, market_price=fill_price, timestamp=timestamp)
        else:
            execution_result = self.simulator.execute(order=order, market_price=current_price, timestamp=timestamp)

        self.repository.save_order(
            order=order,
            status=execution_result.status.value,
            mode=self.config.app.mode.value,
            price=execution_result.executed_price,
        )
        self.repository.save_fill(execution_result.fill)
        closed_trades = self.portfolio.apply_fill(order=order, fill=execution_result.fill)

        position = self.portfolio.get_position(order.symbol)
        if position:
            self.repository.upsert_position(position)
        else:
            self.repository.close_position(order.symbol)
            self.cooldowns[order.symbol] = timestamp + timedelta(minutes=self.config.app.runtime.cooldown_minutes)
        if existing_position is None:
            self.trades_today += 1
        for trade in closed_trades:
            self.repository.save_trade(trade)
        self.last_order_at[(order.strategy_name, order.symbol)] = timestamp
        self.logger.info(
            "Order executed",
            extra={
                "event": "order_filled",
                "context": {
                    "symbol": order.symbol,
                    "side": order.side.value,
                    "quantity": order.quantity,
                    "price": execution_result.executed_price,
                    "strategy": order.strategy_name,
                },
            },
        )

    def force_close_all(self, timestamp: datetime) -> None:
        for symbol, position in list(self.portfolio.positions.items()):
            side = OrderSide.SELL if position.side == PositionSide.LONG else OrderSide.BUY
            current_price = self.current_prices.get(symbol, position.current_price)
            order = OrderRequest(
                symbol=symbol,
                side=side,
                quantity=position.quantity,
                strategy_name="session_close",
                reason="forced_session_close",
            )
            self._execute_order(order=order, timestamp=timestamp, current_price=current_price)

    def _roll_trading_day(self, timestamp: datetime) -> None:
        trading_day = timestamp.date()
        if self.current_day is None:
            self.current_day = trading_day
            snapshot = self.portfolio.snapshot(timestamp=timestamp, prices=self.current_prices)
            self.day_start_equity = snapshot.total_equity
            return
        if trading_day != self.current_day:
            self.current_day = trading_day
            self.trades_today = 0
            snapshot = self.portfolio.snapshot(timestamp=timestamp, prices=self.current_prices)
            self.day_start_equity = snapshot.total_equity

    def _shutdown(self, final_status: str) -> None:
        ended_at = datetime.utcnow()
        for strategy in self.strategies:
            strategy.on_stop()
            strategy.on_shutdown()
        snapshot = self.portfolio.snapshot(timestamp=ended_at, prices=self.current_prices)
        metrics = {
            "signals": dict(self.signal_counts),
            "cash": snapshot.cash,
            "realized_pnl": snapshot.realized_pnl,
            "total_equity": snapshot.total_equity,
            "open_positions": len(snapshot.positions),
        }
        if self.run_id is not None:
            self.repository.complete_run(run_id=self.run_id, status=final_status, metrics=metrics)
