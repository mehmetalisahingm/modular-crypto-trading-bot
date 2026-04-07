from __future__ import annotations

from datetime import datetime

from sqlalchemy import desc, func, select
from sqlalchemy.orm import sessionmaker

from app.db.models import BacktestRunORM, FillORM, OrderORM, PerformanceMetricORM, PositionORM, RunORM, TradeORM
from app.db.session import session_scope
from app.models import Fill, OrderRequest, PerformanceSummary, Position, Trade


class TradingRepository:
    def __init__(self, session_factory: sessionmaker):
        self.session_factory = session_factory

    def create_run(self, mode: str, strategies: list[str], symbols: list[str], status: str = "started") -> int:
        with session_scope(self.session_factory) as session:
            run = RunORM(mode=mode, strategies=strategies, symbols=symbols, status=status)
            session.add(run)
            session.flush()
            return run.id

    def complete_run(self, run_id: int, status: str, metrics: dict | None = None, notes: str | None = None) -> None:
        with session_scope(self.session_factory) as session:
            run = session.get(RunORM, run_id)
            if run is None:
                return
            run.status = status
            run.ended_at = datetime.utcnow()
            if metrics is not None:
                run.metrics = metrics
            if notes:
                run.notes = notes

    def create_backtest_run(
        self,
        strategy_name: str,
        symbol: str,
        timeframe: str,
        source_file: str,
        starting_balance: float,
        config: dict,
    ) -> int:
        with session_scope(self.session_factory) as session:
            run = BacktestRunORM(
                strategy_name=strategy_name,
                symbol=symbol,
                timeframe=timeframe,
                source_file=source_file,
                status="started",
                starting_balance=starting_balance,
                config=config,
            )
            session.add(run)
            session.flush()
            return run.id

    def complete_backtest_run(self, backtest_run_id: int, final_equity: float, metrics: dict) -> None:
        with session_scope(self.session_factory) as session:
            run = session.get(BacktestRunORM, backtest_run_id)
            if run is None:
                return
            run.status = "completed"
            run.ended_at = datetime.utcnow()
            run.final_equity = final_equity
            run.metrics = metrics

    def save_order(self, order: OrderRequest, status: str, mode: str, price: float | None = None) -> None:
        with session_scope(self.session_factory) as session:
            existing = session.execute(
                select(OrderORM).where(OrderORM.client_order_id == order.client_order_id)
            ).scalar_one_or_none()
            if existing is None:
                session.add(
                    OrderORM(
                        client_order_id=order.client_order_id,
                        symbol=order.symbol,
                        side=order.side.value,
                        order_type=order.order_type.value,
                        quantity=order.quantity,
                        price=price or order.price,
                        status=status,
                        mode=mode,
                        strategy_name=order.strategy_name,
                        reason=order.reason,
                        extra_data=order.metadata,
                    )
                )
                return
            existing.quantity = order.quantity
            existing.price = price or order.price
            existing.status = status
            existing.reason = order.reason
            existing.extra_data = order.metadata

    def save_fill(self, fill: Fill) -> None:
        with session_scope(self.session_factory) as session:
            existing = session.execute(select(FillORM).where(FillORM.fill_id == fill.fill_id)).scalar_one_or_none()
            if existing is None:
                session.add(
                    FillORM(
                        fill_id=fill.fill_id,
                        order_client_id=fill.order_id,
                        symbol=fill.symbol,
                        side=fill.side.value,
                        quantity=fill.quantity,
                        price=fill.price,
                        fee=fill.fee,
                        timestamp=fill.timestamp,
                    )
                )

    def save_trade(self, trade: Trade) -> None:
        with session_scope(self.session_factory) as session:
            session.add(
                TradeORM(
                    trade_id=trade.trade_id,
                    symbol=trade.symbol,
                    side=trade.side.value,
                    quantity=trade.quantity,
                    entry_price=trade.entry_price,
                    exit_price=trade.exit_price,
                    realized_pnl=trade.realized_pnl,
                    strategy_name=trade.strategy_name,
                    extra_data=trade.metadata,
                    opened_at=trade.opened_at,
                    closed_at=trade.closed_at,
                )
            )

    def upsert_position(self, position: Position) -> None:
        with session_scope(self.session_factory) as session:
            existing = session.execute(select(PositionORM).where(PositionORM.symbol == position.symbol)).scalar_one_or_none()
            if existing is None:
                session.add(
                    PositionORM(
                        symbol=position.symbol,
                        side=position.side.value,
                        quantity=position.quantity,
                        average_entry=position.average_entry,
                        current_price=position.current_price,
                        stop_loss=position.stop_loss,
                        take_profit=position.take_profit,
                        realized_pnl=position.realized_pnl,
                        unrealized_pnl=position.unrealized_pnl,
                        is_open=position.is_open,
                        opened_at=position.opened_at,
                        updated_at=position.updated_at,
                    )
                )
                return
            existing.side = position.side.value
            existing.quantity = position.quantity
            existing.average_entry = position.average_entry
            existing.current_price = position.current_price
            existing.stop_loss = position.stop_loss
            existing.take_profit = position.take_profit
            existing.realized_pnl = position.realized_pnl
            existing.unrealized_pnl = position.unrealized_pnl
            existing.is_open = position.is_open
            existing.opened_at = position.opened_at
            existing.updated_at = position.updated_at

    def close_position(self, symbol: str) -> None:
        with session_scope(self.session_factory) as session:
            existing = session.execute(select(PositionORM).where(PositionORM.symbol == symbol)).scalar_one_or_none()
            if existing is not None:
                existing.is_open = False
                existing.quantity = 0.0
                existing.updated_at = datetime.utcnow()

    def record_metric(self, run_id: int | None, metric_type: str, payload: dict) -> None:
        with session_scope(self.session_factory) as session:
            session.add(PerformanceMetricORM(run_id=run_id, metric_type=metric_type, payload=payload))

    def list_positions(self) -> list[PositionORM]:
        with session_scope(self.session_factory) as session:
            stmt = select(PositionORM).where(PositionORM.is_open.is_(True)).order_by(PositionORM.symbol)
            return list(session.execute(stmt).scalars())

    def list_recent_trades(self, limit: int = 10) -> list[TradeORM]:
        with session_scope(self.session_factory) as session:
            stmt = select(TradeORM).order_by(desc(TradeORM.closed_at)).limit(limit)
            return list(session.execute(stmt).scalars())

    def list_runs(self, limit: int = 20) -> list[dict]:
        with session_scope(self.session_factory) as session:
            runs = list(session.execute(select(RunORM).order_by(desc(RunORM.started_at)).limit(limit)).scalars())
            backtests = list(session.execute(select(BacktestRunORM).order_by(desc(BacktestRunORM.started_at)).limit(limit)).scalars())
            records = [
                {
                    "id": run.id,
                    "mode": run.mode,
                    "status": run.status,
                    "strategies": run.strategies,
                    "symbols": run.symbols,
                    "started_at": run.started_at.isoformat() if run.started_at else None,
                    "ended_at": run.ended_at.isoformat() if run.ended_at else None,
                    "metrics": run.metrics,
                }
                for run in runs
            ]
            records.extend(
                {
                    "id": run.id,
                    "mode": "backtest",
                    "status": run.status,
                    "strategies": [run.strategy_name],
                    "symbols": [run.symbol],
                    "started_at": run.started_at.isoformat() if run.started_at else None,
                    "ended_at": run.ended_at.isoformat() if run.ended_at else None,
                    "metrics": run.metrics,
                }
                for run in backtests
            )
            return sorted(records, key=lambda item: item["started_at"] or "", reverse=True)[:limit]

    def get_performance_summary(self) -> PerformanceSummary:
        with session_scope(self.session_factory) as session:
            total_trades = session.scalar(select(func.count()).select_from(TradeORM)) or 0
            realized_pnl = session.scalar(select(func.coalesce(func.sum(TradeORM.realized_pnl), 0.0))) or 0.0
            winning_trades = session.scalar(select(func.count()).select_from(TradeORM).where(TradeORM.realized_pnl > 0)) or 0
            open_positions = session.scalar(select(func.count()).select_from(PositionORM).where(PositionORM.is_open.is_(True))) or 0
            latest_metric = session.execute(
                select(PerformanceMetricORM).order_by(desc(PerformanceMetricORM.recorded_at)).limit(1)
            ).scalar_one_or_none()
            latest_run = session.execute(select(RunORM).order_by(desc(RunORM.started_at)).limit(1)).scalar_one_or_none()
            win_rate = (winning_trades / total_trades) * 100 if total_trades else 0.0
            latest_equity = None
            if latest_metric and latest_metric.metric_type in {"portfolio_snapshot", "equity_curve"}:
                latest_equity = latest_metric.payload.get("total_equity") or latest_metric.payload.get("equity")
            return PerformanceSummary(
                total_trades=int(total_trades),
                realized_pnl=float(realized_pnl),
                win_rate=win_rate,
                open_positions=int(open_positions),
                latest_equity=latest_equity,
                latest_run_mode=latest_run.mode if latest_run else None,
            )
