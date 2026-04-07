from __future__ import annotations

from datetime import datetime

from app.models import Fill, OrderRequest, OrderSide, PortfolioSnapshot, Position, PositionSide, Trade


class PortfolioManager:
    def __init__(self, starting_cash: float, base_currency: str = "USDT", allow_short: bool = False) -> None:
        self.base_currency = base_currency
        self.allow_short = allow_short
        self.cash = starting_cash
        self.realized_pnl = 0.0
        self.positions: dict[str, Position] = {}
        self.asset_balances: dict[str, float] = {base_currency: starting_cash}
        self.closed_trades: list[Trade] = []

    def get_position(self, symbol: str) -> Position | None:
        return self.positions.get(symbol)

    def update_market_price(self, symbol: str, price: float, timestamp: datetime) -> None:
        position = self.positions.get(symbol)
        if position:
            position.current_price = price
            position.updated_at = timestamp

    def snapshot(self, timestamp: datetime, prices: dict[str, float] | None = None) -> PortfolioSnapshot:
        if prices:
            for symbol, price in prices.items():
                self.update_market_price(symbol=symbol, price=price, timestamp=timestamp)
        unrealized = sum(position.unrealized_pnl for position in self.positions.values())
        total_equity = self.cash + unrealized
        for position in self.positions.values():
            if position.side == PositionSide.LONG:
                total_equity += position.quantity * position.current_price
        balances = dict(self.asset_balances)
        balances[self.base_currency] = self.cash
        return PortfolioSnapshot(
            timestamp=timestamp,
            cash=self.cash,
            realized_pnl=self.realized_pnl,
            unrealized_pnl=unrealized,
            total_equity=total_equity,
            asset_balances=balances,
            positions={symbol: position.model_copy() for symbol, position in self.positions.items()},
        )

    def apply_fill(self, order: OrderRequest, fill: Fill) -> list[Trade]:
        if fill.side == OrderSide.BUY:
            return self._apply_buy_fill(order, fill)
        return self._apply_sell_fill(order, fill)

    def _apply_buy_fill(self, order: OrderRequest, fill: Fill) -> list[Trade]:
        position = self.positions.get(fill.symbol)
        closed_trades: list[Trade] = []
        base_asset = fill.symbol.split("/")[0]

        if position and position.side == PositionSide.SHORT:
            close_qty = min(fill.quantity, position.quantity)
            pnl = ((position.average_entry - fill.price) * close_qty) - fill.fee
            self.cash += pnl
            self.realized_pnl += pnl
            position.quantity -= close_qty
            position.current_price = fill.price
            position.updated_at = fill.timestamp
            closed_trades.append(
                Trade(
                    symbol=fill.symbol,
                    side=PositionSide.SHORT,
                    quantity=close_qty,
                    entry_price=position.average_entry,
                    exit_price=fill.price,
                    realized_pnl=pnl,
                    opened_at=position.opened_at,
                    closed_at=fill.timestamp,
                    strategy_name=order.strategy_name,
                    metadata={"reason": order.reason},
                )
            )
            if position.quantity <= 1e-12:
                self.positions.pop(fill.symbol, None)
            self.closed_trades.extend(closed_trades)
            return closed_trades

        total_cost = (fill.quantity * fill.price) + fill.fee
        if total_cost > self.cash + 1e-9:
            raise ValueError("Insufficient cash to apply buy fill")

        if position is None:
            self.positions[fill.symbol] = Position(
                symbol=fill.symbol,
                side=PositionSide.LONG,
                quantity=fill.quantity,
                average_entry=fill.price,
                current_price=fill.price,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                opened_at=fill.timestamp,
                updated_at=fill.timestamp,
            )
        else:
            new_quantity = position.quantity + fill.quantity
            weighted_entry = ((position.average_entry * position.quantity) + (fill.price * fill.quantity)) / new_quantity
            position.quantity = new_quantity
            position.average_entry = weighted_entry
            position.current_price = fill.price
            position.stop_loss = order.stop_loss or position.stop_loss
            position.take_profit = order.take_profit or position.take_profit
            position.updated_at = fill.timestamp

        self.cash -= total_cost
        self.asset_balances[base_asset] = self.asset_balances.get(base_asset, 0.0) + fill.quantity
        self.asset_balances[self.base_currency] = self.cash
        return closed_trades

    def _apply_sell_fill(self, order: OrderRequest, fill: Fill) -> list[Trade]:
        position = self.positions.get(fill.symbol)
        closed_trades: list[Trade] = []
        base_asset = fill.symbol.split("/")[0]

        if position and position.side == PositionSide.LONG:
            close_qty = min(fill.quantity, position.quantity)
            proceeds = (close_qty * fill.price) - fill.fee
            pnl = ((fill.price - position.average_entry) * close_qty) - fill.fee
            self.cash += proceeds
            self.realized_pnl += pnl
            position.quantity -= close_qty
            position.current_price = fill.price
            position.realized_pnl += pnl
            position.updated_at = fill.timestamp
            self.asset_balances[base_asset] = max(0.0, self.asset_balances.get(base_asset, 0.0) - close_qty)
            closed_trades.append(
                Trade(
                    symbol=fill.symbol,
                    side=PositionSide.LONG,
                    quantity=close_qty,
                    entry_price=position.average_entry,
                    exit_price=fill.price,
                    realized_pnl=pnl,
                    opened_at=position.opened_at,
                    closed_at=fill.timestamp,
                    strategy_name=order.strategy_name,
                    metadata={"reason": order.reason},
                )
            )
            if position.quantity <= 1e-12:
                self.positions.pop(fill.symbol, None)
            self.closed_trades.extend(closed_trades)
            self.asset_balances[self.base_currency] = self.cash
            return closed_trades

        if not self.allow_short:
            raise ValueError("Short selling disabled in portfolio settings")

        self.cash -= fill.fee
        if position is None:
            self.positions[fill.symbol] = Position(
                symbol=fill.symbol,
                side=PositionSide.SHORT,
                quantity=fill.quantity,
                average_entry=fill.price,
                current_price=fill.price,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                opened_at=fill.timestamp,
                updated_at=fill.timestamp,
            )
            return closed_trades

        new_quantity = position.quantity + fill.quantity
        weighted_entry = ((position.average_entry * position.quantity) + (fill.price * fill.quantity)) / new_quantity
        position.quantity = new_quantity
        position.average_entry = weighted_entry
        position.current_price = fill.price
        position.updated_at = fill.timestamp
        position.stop_loss = order.stop_loss or position.stop_loss
        position.take_profit = order.take_profit or position.take_profit
        return closed_trades

    def protective_exit_orders(self, symbol: str, candle: dict, strategy_name: str = "protective_exit") -> list[OrderRequest]:
        position = self.positions.get(symbol)
        if position is None:
            return []

        if position.side == PositionSide.LONG:
            if position.stop_loss is not None and candle["low"] <= position.stop_loss:
                return [
                    OrderRequest(
                        symbol=symbol,
                        side=OrderSide.SELL,
                        quantity=position.quantity,
                        price=position.stop_loss,
                        strategy_name=strategy_name,
                        reason="stop_loss_hit",
                    )
                ]
            if position.take_profit is not None and candle["high"] >= position.take_profit:
                return [
                    OrderRequest(
                        symbol=symbol,
                        side=OrderSide.SELL,
                        quantity=position.quantity,
                        price=position.take_profit,
                        strategy_name=strategy_name,
                        reason="take_profit_hit",
                    )
                ]

        if position.side == PositionSide.SHORT:
            if position.stop_loss is not None and candle["high"] >= position.stop_loss:
                return [
                    OrderRequest(
                        symbol=symbol,
                        side=OrderSide.BUY,
                        quantity=position.quantity,
                        price=position.stop_loss,
                        strategy_name=strategy_name,
                        reason="stop_loss_hit",
                    )
                ]
            if position.take_profit is not None and candle["low"] <= position.take_profit:
                return [
                    OrderRequest(
                        symbol=symbol,
                        side=OrderSide.BUY,
                        quantity=position.quantity,
                        price=position.take_profit,
                        strategy_name=strategy_name,
                        reason="take_profit_hit",
                    )
                ]
        return []
