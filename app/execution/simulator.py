from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.models import Fill, OrderRequest, OrderSide, OrderStatus


@dataclass(slots=True)
class ExecutionResult:
    status: OrderStatus
    fill: Fill
    executed_price: float


class ExecutionSimulator:
    def __init__(self, fee_rate: float = 0.001, slippage_bps: float = 5.0) -> None:
        self.fee_rate = fee_rate
        self.slippage_bps = slippage_bps

    def execute(self, order: OrderRequest, market_price: float, timestamp: datetime) -> ExecutionResult:
        slippage_factor = self.slippage_bps / 10000
        if order.side == OrderSide.BUY:
            executed_price = market_price * (1 + slippage_factor)
        else:
            executed_price = market_price * (1 - slippage_factor)

        final_price = round(order.price or executed_price, 8)
        fill = Fill(
            order_id=order.client_order_id,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            price=final_price,
            fee=round(order.quantity * final_price * self.fee_rate, 8),
            timestamp=timestamp,
        )
        return ExecutionResult(status=OrderStatus.FILLED, fill=fill, executed_price=final_price)

