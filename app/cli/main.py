from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from app.config.loader import dump_config, load_config
from app.plugins.discovery import list_risk_descriptors, list_strategy_descriptors
from app.services.bootstrap import build_backtest_engine, build_context, build_trading_engine

app = typer.Typer(help="Plugin-based crypto trading bot framework.")
console = Console()


@app.command()
def run(config: str = typer.Option("configs/dry_run.yaml", help="Path to YAML or JSON config"), iterations: int | None = typer.Option(None, help="Optional iteration cap for dry-run sessions")):
    """Run the trading engine in dry-run or live mode."""
    engine = build_trading_engine(config)
    completed = engine.run(iterations=iterations)
    console.print(f"Completed {completed} iteration(s).")


@app.command()
def backtest(config: str = typer.Option("configs/backtest.yaml", help="Path to YAML or JSON config")):
    """Run a historical backtest from CSV."""
    engine = build_backtest_engine(config)
    result = engine.run_backtest()
    table = Table(title="Backtest Summary")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    for key, value in result.metrics.items():
        table.add_row(key, f"{value:.4f}" if isinstance(value, float) else str(value))
    console.print(table)


@app.command("list-strategies")
def list_strategies():
    """List auto-discovered strategy plugins."""
    table = Table(title="Strategies")
    table.add_column("Name")
    table.add_column("Version")
    table.add_column("Description")
    for descriptor in list_strategy_descriptors():
        table.add_row(descriptor.name, descriptor.version, descriptor.description)
    console.print(table)


@app.command("list-risk-plugins")
def list_risk_plugins():
    """List auto-discovered risk plugins."""
    table = Table(title="Risk Plugins")
    table.add_column("Name")
    table.add_column("Version")
    table.add_column("Description")
    for descriptor in list_risk_descriptors():
        table.add_row(descriptor.name, descriptor.version, descriptor.description)
    console.print(table)


@app.command("inspect-config")
def inspect_config(config: str = typer.Option("configs/dry_run.yaml", help="Path to YAML or JSON config")):
    """Validate and print the fully resolved config."""
    loaded = load_config(config)
    console.print_json(dump_config(loaded.app))


@app.command("show-positions")
def show_positions(config: str = typer.Option("configs/dry_run.yaml", help="Path to config used for the database")):
    """Show persisted open positions."""
    context = build_context(config)
    table = Table(title="Open Positions")
    table.add_column("Symbol")
    table.add_column("Side")
    table.add_column("Qty", justify="right")
    table.add_column("Avg Entry", justify="right")
    table.add_column("Last Price", justify="right")
    table.add_column("Unrealized", justify="right")
    positions = context.repository.list_positions()
    for row in positions:
        table.add_row(
            row.symbol,
            row.side,
            f"{row.quantity:.6f}",
            f"{row.average_entry:.2f}",
            f"{row.current_price:.2f}",
            f"{row.unrealized_pnl:.2f}",
        )
    console.print(table)


@app.command("show-recent-trades")
def show_recent_trades(config: str = typer.Option("configs/dry_run.yaml", help="Path to config used for the database"), limit: int = typer.Option(10, help="Number of recent trades to show")):
    """Show recent persisted trades."""
    context = build_context(config)
    table = Table(title="Recent Trades")
    table.add_column("Closed At")
    table.add_column("Symbol")
    table.add_column("Side")
    table.add_column("Qty", justify="right")
    table.add_column("PnL", justify="right")
    table.add_column("Strategy")
    trades = context.repository.list_recent_trades(limit=limit)
    for row in trades:
        table.add_row(
            row.closed_at.isoformat() if row.closed_at else "",
            row.symbol,
            row.side,
            f"{row.quantity:.6f}",
            f"{row.realized_pnl:.2f}",
            row.strategy_name,
        )
    console.print(table)


@app.command("show-performance-summary")
def show_performance_summary(config: str = typer.Option("configs/dry_run.yaml", help="Path to config used for the database")):
    """Show aggregated performance metrics."""
    context = build_context(config)
    summary = context.repository.get_performance_summary()
    console.print_json(json.dumps(summary.model_dump()))


@app.command("init-sample-config")
def init_sample_config(
    destination: str = typer.Argument(..., help="Where to write the sample config"),
    profile: str = typer.Option("dry_run", help="Sample profile: dry_run or backtest"),
):
    """Copy one of the included sample configs to a new location."""
    source = Path("configs") / ("backtest.yaml" if profile == "backtest" else "dry_run.yaml")
    target = Path(destination)
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    console.print(f"Wrote sample config to {target.resolve()}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
