from datetime import datetime, timezone

from app.execution.simulator import ExecutionSimulator
from app.models import OrderRequest, OrderSide
from app.portfolio.manager import PortfolioManager


def test_order_simulation_and_portfolio_pnl():
    simulator = ExecutionSimulator(fee_rate=0.0, slippage_bps=0.0)
    portfolio = PortfolioManager(starting_cash=1000, base_currency="USDT", allow_short=False)
    timestamp = datetime.now(timezone.utc)

    buy_order = OrderRequest(symbol="BTC/USDT", side=OrderSide.BUY, quantity=1, strategy_name="test", price=100)
    buy_fill = simulator.execute(order=buy_order, market_price=100, timestamp=timestamp).fill
    portfolio.apply_fill(order=buy_order, fill=buy_fill)

    sell_order = OrderRequest(symbol="BTC/USDT", side=OrderSide.SELL, quantity=1, strategy_name="test", price=110)
    sell_fill = simulator.execute(order=sell_order, market_price=110, timestamp=timestamp).fill
    trades = portfolio.apply_fill(order=sell_order, fill=sell_fill)

    assert portfolio.cash == 1010
    assert portfolio.realized_pnl == 10
    assert len(trades) == 1
    assert trades[0].realized_pnl == 10

