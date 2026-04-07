from app.services.bootstrap import build_backtest_engine


def test_backtest_engine_runs_and_records_metrics(temp_backtest_config):
    engine = build_backtest_engine(str(temp_backtest_config))
    result = engine.run_backtest()
    summary = engine.repository.get_performance_summary()
    assert result.trade_count >= 1
    assert result.final_equity > 0
    assert summary.total_trades >= 1
    assert summary.latest_equity is not None

