import numpy as np
import pandas as pd

from quant_backtest import (
    BacktestConfig,
    StrategyParams,
    add_indicators,
    max_drawdown,
    normalize_ohlcv,
    run_backtest,
)


def synthetic_prices(periods: int = 320) -> pd.DataFrame:
    index = pd.bdate_range("2021-01-01", periods=periods)
    close = 20 + np.linspace(0, 8, periods) + np.sin(np.arange(periods) / 7)
    return pd.DataFrame(
        {
            "Open": close - 0.05,
            "High": close + 0.10,
            "Low": close - 0.10,
            "Close": close,
            "Volume": 1_000_000,
        },
        index=index,
    )


def test_normalize_yfinance_multiindex_columns():
    raw = synthetic_prices(3)
    raw.columns = pd.MultiIndex.from_product([raw.columns, ["ITUB4.SA"]])
    normalized = normalize_ohlcv(raw)
    assert list(normalized.columns) == ["Open", "High", "Low", "Close", "Volume"]


def test_bollinger_band_order():
    frame = add_indicators(synthetic_prices(), StrategyParams(20, 2.0, 100))
    ready = frame.dropna(subset=["bb_lower", "bb_mid", "bb_upper"])
    assert (ready["bb_lower"] <= ready["bb_mid"]).all()
    assert (ready["bb_mid"] <= ready["bb_upper"]).all()


def test_max_drawdown():
    equity = pd.Series([100.0, 120.0, 90.0, 110.0])
    assert max_drawdown(equity) == -0.25


def test_backtest_runs_and_reports_exposure():
    data = synthetic_prices()
    result = run_backtest(
        data,
        StrategyParams(bb_period=20, bb_std=1.0, trend_period=50),
        start=data.index[100],
        end=data.index[-1] + pd.Timedelta(days=1),
        config=BacktestConfig(commission=0.001, slippage_bps=2),
    )
    assert len(result.equity) == len(data) - 100
    assert 0 <= result.exposure <= 1
    assert result.metrics["final_equity"] > 0


def test_higher_costs_do_not_improve_final_equity():
    data = synthetic_prices()
    params = StrategyParams(bb_period=20, bb_std=1.0, trend_period=50)
    low_cost = run_backtest(
        data,
        params,
        data.index[100],
        data.index[-1] + pd.Timedelta(days=1),
        BacktestConfig(commission=0.0, slippage_bps=0.0),
    )
    high_cost = run_backtest(
        data,
        params,
        data.index[100],
        data.index[-1] + pd.Timedelta(days=1),
        BacktestConfig(commission=0.01, slippage_bps=20.0),
    )
    assert high_cost.metrics["final_equity"] <= low_cost.metrics["final_equity"]
