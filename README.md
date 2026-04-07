# Modular Crypto Trading Bot

A portfolio-grade, plugin-based crypto trading bot framework built for local development, safe dry-run experimentation, and realistic historical backtesting.

The project is intentionally designed as a serious solo-developer system rather than a toy demo. The core engine is isolated from strategies, risk modules are chainable plugins, exchange access is abstracted behind adapters, and persistence, CLI, and API layers are part of the same maintainable codebase.

## Why This Project Exists

Most trading bot examples collapse architecture into a single file, couple strategy logic to exchange APIs, or default too quickly into dangerous live-order paths. This project takes the opposite approach:

- `dry_run` is the default mode
- live trading is opt-in and guarded by both config and environment flags
- strategies and risk logic are installable, swappable plugins
- backtesting and local persistence are first-class, not afterthoughts
- the codebase is structured to be read, extended, and showcased publicly

## Main Features

- Plugin-discovered strategies and risk modules
- Unified signal, order, fill, position, trade, and portfolio models
- Dry-run execution with paper portfolio accounting
- Historical CSV backtesting with equity curve and performance metrics
- Exchange abstraction with `CCXTExchange` and `MockExchange`
- Risk chain with sizing, loss guard, concurrency guard, and volatility sizing
- SQLite persistence for runs, backtests, orders, fills, trades, positions, and metrics
- FastAPI endpoints for health, positions, trades, runs, and plugin metadata
- Typer CLI for running the bot, backtesting, inspection, and operational summaries

## Architecture

The system keeps the execution path explicit:

`market data -> strategy plugin -> standardized signal -> risk plugins -> execution simulator or exchange adapter -> portfolio/accounting -> persistence -> metrics/API/CLI`

```mermaid
flowchart LR
    A["Config Loader (.env + YAML)"] --> B["Trading Engine"]
    C["Strategy Plugins"] --> B
    D["Risk Plugins"] --> B
    E["Exchange Adapter"] --> B
    B --> F["Execution Simulator / Live Adapter"]
    F --> G["Portfolio Manager"]
    G --> H["SQLAlchemy Repository"]
    H --> I["CLI"]
    H --> J["FastAPI"]
    K["Backtest Engine"] --> G
    K --> H
```

### Core Design Choices

- The engine depends on interfaces and standardized models, not on individual strategies.
- Plugins are discovered automatically from package modules.
- Risk plugins are chainable and can approve, modify, or reject proposed orders.
- Exchange-specific behavior stays inside adapters.
- Dry-run and backtest share the same portfolio and execution concepts.

## Folder Structure

```text
project_root/
  app/
    api/               FastAPI app
    cli/               Typer CLI
    config/            Pydantic settings and config loader
    core/              Logging
    db/                SQLAlchemy models, sessions, repository
    engine/            Trading and backtest engines
    exchanges/         Exchange abstraction and adapters
    execution/         Order simulation
    indicators/        Technical indicators
    models/            Unified domain models
    plugins/
      strategies/      Strategy plugins
      risks/           Risk plugins
    portfolio/         Portfolio and PnL accounting
    services/          Bootstrap, session manager, performance helpers
    utils/             CSV/time helpers
  configs/             Sample dry-run and backtest configs
  data/                Sample BTC/USDT historical CSV
  scripts/             PowerShell startup helpers
  tests/               Pytest suite
```

## Quick Start

### 1. Install

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
copy .env.example .env
```

### 2. Run Dry-Run Demo

```bash
python -m app.cli.main run --config configs/dry_run.yaml --iterations 5
```

### 3. Run Backtest

```bash
python -m app.cli.main backtest --config configs/backtest.yaml
```

### 4. Start API

```bash
python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000 --reload
```

## CLI Usage

```bash
python -m app.cli.main list-strategies
python -m app.cli.main list-risk-plugins
python -m app.cli.main inspect-config --config configs/dry_run.yaml
python -m app.cli.main show-positions --config configs/dry_run.yaml
python -m app.cli.main show-recent-trades --config configs/dry_run.yaml
python -m app.cli.main show-performance-summary --config configs/dry_run.yaml
python -m app.cli.main init-sample-config my-local.yaml --profile dry_run
```

## API Usage

Available endpoints:

- `GET /health`
- `GET /strategies`
- `GET /risk-plugins`
- `GET /positions`
- `GET /trades/recent`
- `GET /performance/summary`
- `GET /runs`
- `POST /session/start`
- `POST /session/stop`

Example:

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/strategies
curl http://127.0.0.1:8000/positions
```

## Plugin Discovery

Strategy plugins live under `app/plugins/strategies` and risk plugins live under `app/plugins/risks`.

Discovery works by:

1. Importing all modules in the strategy or risk package
2. Walking subclasses of the base plugin contracts
3. Registering plugins by their declared metadata name
4. Rejecting duplicate plugin names early

No engine changes are required when adding a new plugin if it follows the contract.

## How To Add a Strategy Plugin

1. Create a new file in `app/plugins/strategies`
2. Subclass `StrategyPlugin`
3. Define `metadata`
4. Define a `parameters_model`
5. Return standardized `Signal` objects from `generate_signal`
6. Enable the plugin in your YAML config

Minimal pattern:

```python
class MyStrategy(StrategyPlugin):
    metadata = PluginMetadata(
        name="my_strategy",
        version="1.0.0",
        description="Example strategy",
    )
    parameters_model = MyParams

    def generate_signal(self, symbol, candles, context) -> Signal:
        ...
```

## How To Add a Risk Plugin

1. Create a file in `app/plugins/risks`
2. Subclass `RiskPlugin`
3. Define `metadata`
4. Implement `evaluate(order, signal, context)`
5. Return `RiskDecision` with `APPROVE`, `MODIFY`, or `REJECT`
6. Enable it in config

## Safety Notes for Live Trading

- Default mode is `dry_run`
- Live trading requires `mode: live`
- Live trading also requires `live_trading_enabled: true`
- Live trading also requires `ENABLE_LIVE_TRADING=true` in the environment
- Exchange credentials are only read from environment variables
- The CCXT adapter rejects live order creation unless safety flags are satisfied
- Invalid symbols, invalid quantity, or incomplete live credentials fail fast

Live mode exists architecturally, but it is intentionally disabled by default.

## Included Sample Plugins

Strategies:

- `ema_crossover`
- `rsi_mean_reversion`
- `breakout`

Risk plugins:

- `fixed_fractional`
- `max_daily_loss`
- `max_concurrent_positions`
- `volatility_position_sizer`

## Persistence

SQLite stores:

- engine runs
- backtest runs
- orders
- fills
- trades
- positions
- performance metrics

The default sample DB path is `./trading_bot.db`.

## First Demo Setup

The included sample configs and CSV support:

- `BTC/USDT`
- dry-run mode
- local SQLite persistence
- EMA crossover strategy
- fixed fractional sizing plus safety guards
- FastAPI health and positions endpoints
- backtest from `data/sample_btcusdt_1h.csv`

## Testing

Run the suite locally:

```bash
pytest
```

The tests cover:

- plugin discovery
- strategy signal generation
- risk decisions
- simulated execution
- portfolio PnL calculation
- backtest engine flow
- config validation

## Roadmap

- Multi-timeframe data feeds
- Better fill models and partial fills
- WebSocket market data for live mode
- Auth for API
- More advanced portfolio analytics
- Walk-forward optimization
- Parameter sweep tooling
- Exchange-specific precision and margin support hardening

## License

MIT
