import numpy as np
import pandas as pd
import pytest

from pair_trading import analytics
from pair_trading.backtest import (
    STRATEGIES,
    backtest_strategy,
    donchian_positions,
    run_accounting,
    zscore_positions,
)


@pytest.mark.parametrize("strategy", ["zscore_naive", "zscore_hedge"])
def test_zscore_strategies_trade_on_cointegrated_pair(pair_df, strategy):
    result = backtest_strategy(pair_df, strategy)
    assert result["num_trades"] > 0


def _positions_and_z(pair_df, hedged: bool):
    px, py = pair_df["price_x"], pair_df["price_y"]
    beta = analytics.compute_hedge_ratio(px, py)[0] if hedged else None
    spread = analytics.compute_spread(px, py, beta)
    z = analytics.rolling_zscore(spread, 30)
    return zscore_positions(z), z


@pytest.mark.parametrize("hedged", [False, True])
def test_entries_only_at_entry_threshold(pair_df, hedged):
    pos, z = _positions_and_z(pair_df, hedged)
    entries = (pos != 0) & (pos.shift(1).fillna(0) == 0)
    assert entries.any()
    assert (z[entries].abs() >= 2.0).all()


@pytest.mark.parametrize("hedged", [False, True])
def test_exits_at_reversion_or_stop(pair_df, hedged):
    pos, z = _positions_and_z(pair_df, hedged)
    prev = pos.shift(1).fillna(0)
    exits = (pos == 0) & (prev != 0)
    for i in pos.index[exits]:
        zi, side = z[i], prev[i]
        stopped = abs(zi) >= 3.0
        reverted = (side == -1 and zi <= 0.0) or (side == 1 and zi >= 0.0)
        assert stopped or reverted


def test_no_reentry_after_stop_until_z_resets():
    # z path: enter short at 2.5, stop at 3.2, stays >= 2 (blocked), resets
    # below entry_z, re-enters at 2.6, exits once z reverts through 0
    z = pd.Series([0.0, 2.5, 3.2, 2.8, 2.4, 1.5, 2.6, -0.2])
    pos = zscore_positions(z)
    assert pos.tolist() == [0, -1, 0, 0, 0, 0, -1, 0]


def test_fees_reduce_net_return(pair_df):
    for strategy in STRATEGIES:
        with_fees = backtest_strategy(pair_df, strategy, fee_bps=10.0)
        no_fees = backtest_strategy(pair_df, strategy, fee_bps=0.0)
        if with_fees["num_trades"] > 0:
            assert with_fees["net_return"] < no_fees["net_return"]
        assert with_fees["fee_drag"] == pytest.approx(
            with_fees["gross_return"] - with_fees["net_return"], abs=1e-9
        )


def test_flip_charges_four_legs():
    # Constant gross return; positions flip -1 -> +1 at bar 3
    positions = pd.Series([0, -1, -1, 1, 0])
    gross = pd.Series([0.0] * 5)
    result = run_accounting(gross, positions, fee_bps=10.0)
    fee = 10.0 / 1e4
    # entry (2 legs) + flip (4 legs) + exit (2 legs) = 8 legs
    expected_equity = (1 - 2 * fee) * (1 - 4 * fee) * (1 - 2 * fee)
    # net_return is rounded to 6dp in the result dict
    assert result["net_return"] == pytest.approx(expected_equity - 1, abs=1e-6)
    assert result["num_trades"] == 2


def test_output_conventions(pair_df):
    for strategy in STRATEGIES:
        result = backtest_strategy(pair_df, strategy)
        assert result["max_drawdown"] <= 0.0
        assert 0.0 <= result["win_rate"] <= 1.0
        assert result["current_signal_state"] in (
            "LONG_X_SHORT_Y",
            "SHORT_X_LONG_Y",
            "FLAT",
        )
        assert result["last_date"] == pair_df["date"].iloc[-1]


def test_win_rate_zero_when_no_trades(flat_df):
    result = backtest_strategy(flat_df, "ratio_breakout")
    assert result["num_trades"] == 0
    assert result["win_rate"] == 0.0
    assert result["current_signal_state"] == "FLAT"


def test_donchian_breakout_on_trend(trend_df):
    result = backtest_strategy(trend_df, "ratio_breakout")
    assert result["num_trades"] > 0
    assert result["gross_return"] > 0.0
    assert result["current_signal_state"] == "LONG_X_SHORT_Y"


def test_donchian_no_lookahead(trend_df):
    ratio = trend_df["price_x"] / trend_df["price_y"]
    pos = donchian_positions(ratio, window=20)
    prior_high = ratio.rolling(20).max().shift(1)
    entries = (pos == 1) & (pos.shift(1).fillna(0) == 0)
    assert entries.any()
    assert (ratio[entries] > prior_high[entries]).all()


def test_determinism(pair_df):
    a = backtest_strategy(pair_df, "zscore_hedge")
    b = backtest_strategy(pair_df, "zscore_hedge")
    assert a == b


def test_unknown_strategy_raises(pair_df):
    with pytest.raises(ValueError):
        backtest_strategy(pair_df, "momentum_lol")
