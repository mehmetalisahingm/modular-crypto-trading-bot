from datetime import datetime, timezone

from app.models import OrderRequest, OrderSide, PortfolioSnapshot, RiskContext, RiskDecisionStatus, Signal, SignalAction
from app.plugins.risks.fixed_fractional import FixedFractionalRiskManager
from app.plugins.risks.max_daily_loss import MaxDailyLossGuard


def test_fixed_fractional_adjusts_quantity():
    plugin = FixedFractionalRiskManager(parameters={"risk_pct": 0.01, "min_notional": 0, "default_stop_loss_pct": 0.05})
    order = OrderRequest(symbol="BTC/USDT", side=OrderSide.BUY, quantity=1, strategy_name="test")
    signal = Signal(
        symbol="BTC/USDT",
        action=SignalAction.BUY,
        timestamp=datetime.now(timezone.utc),
        stop_loss=95,
    )
    context = RiskContext(
        timestamp=datetime.now(timezone.utc),
        portfolio=PortfolioSnapshot(timestamp=datetime.now(timezone.utc), cash=10000, realized_pnl=0, unrealized_pnl=0, total_equity=10000),
        current_price=100,
        starting_balance=10000,
    )
    decision = plugin.evaluate(order=order, signal=signal, context=context)
    assert decision.status == RiskDecisionStatus.MODIFY
    assert decision.order is not None
    assert round(decision.order.quantity, 4) == 20.0


def test_max_daily_loss_guard_rejects():
    plugin = MaxDailyLossGuard(parameters={"max_daily_loss_pct": 0.02})
    order = OrderRequest(symbol="BTC/USDT", side=OrderSide.BUY, quantity=1, strategy_name="test")
    signal = Signal(symbol="BTC/USDT", action=SignalAction.BUY, timestamp=datetime.now(timezone.utc))
    context = RiskContext(
        timestamp=datetime.now(timezone.utc),
        portfolio=PortfolioSnapshot(timestamp=datetime.now(timezone.utc), cash=9500, realized_pnl=-300, unrealized_pnl=-50, total_equity=9650),
        daily_pnl=-250,
        starting_balance=10000,
    )
    decision = plugin.evaluate(order=order, signal=signal, context=context)
    assert decision.status == RiskDecisionStatus.REJECT

