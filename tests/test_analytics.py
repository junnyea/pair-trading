import math

import numpy as np
import pandas as pd
import pytest

from pair_trading import analytics


def test_hedge_ratio_recovers_true_beta(pair_df):
    beta, intercept = analytics.compute_hedge_ratio(
        pair_df["price_x"], pair_df["price_y"]
    )
    assert beta == pytest.approx(1.5, abs=0.1)
    # intercept is a noisy estimate when the regressor is a random walk
    assert intercept == pytest.approx(10.0, abs=15.0)


def test_correlation_high_on_cointegrated_pair(pair_df):
    assert analytics.compute_correlation(pair_df["price_x"], pair_df["price_y"]) > 0.9


def test_adf_rejects_unit_root_on_residual_spread(pair_df):
    beta, _ = analytics.compute_hedge_ratio(pair_df["price_x"], pair_df["price_y"])
    residual = analytics.compute_spread(pair_df["price_x"], pair_df["price_y"], beta)
    assert analytics.adf_pvalue(residual) < 0.05


def test_adf_accepts_unit_root_on_random_walk(pair_df):
    # a pure random walk should not be rejected at the 5% level
    assert analytics.adf_pvalue(pair_df["price_y"]) > 0.05


def test_adf_short_sample_fails_safe():
    assert analytics.adf_pvalue(pd.Series(np.arange(10.0))) == 1.0


def test_half_life_near_true_value(pair_df):
    beta, _ = analytics.compute_hedge_ratio(pair_df["price_x"], pair_df["price_y"])
    residual = analytics.compute_spread(pair_df["price_x"], pair_df["price_y"], beta)
    hl = analytics.compute_half_life(residual)
    assert 1.0 <= hl <= 20.0  # true OU half-life ~ ln2/0.15 ~ 4.6 bars


def test_half_life_inf_when_not_mean_reverting():
    trending = pd.Series(np.linspace(0.0, 100.0, 200))
    assert math.isinf(analytics.compute_half_life(trending))


def test_rolling_zscore_warmup_and_values():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, 10.0])
    z = analytics.rolling_zscore(s, window=3)
    assert z.iloc[:2].isna().all()
    # window [3, 4, 10]: mean 17/3, std sqrt(14.333); z of 10
    expected = (10.0 - 17.0 / 3.0) / np.std([3.0, 4.0, 10.0], ddof=1)
    assert z.iloc[-1] == pytest.approx(expected)


def test_rolling_zscore_zero_std_guard():
    z = analytics.rolling_zscore(pd.Series([5.0] * 50), window=10)
    assert not np.isinf(z.fillna(0.0)).any()


def test_pair_stats_summary_shape(pair_df):
    stats = analytics.pair_stats_summary(pair_df)
    assert stats["n_rows"] == len(pair_df)
    assert stats["last_date"] == pair_df["date"].iloc[-1]
    assert stats["adf_pvalue_residual"] < 0.05
    assert stats["correlation"] > 0.9


def test_bundled_csv_matches_generator(pair_df, bundled_df):
    pd.testing.assert_frame_equal(
        bundled_df.assign(date=bundled_df["date"].astype(str)), pair_df
    )
