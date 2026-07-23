import pytest

from pair_trading.backtest import backtest_strategy
from pair_trading.sizing import capital_projection, position_plan, strategy_projection

CAPITAL = 100_000.0


def test_projection_scales_with_capital(pair_df):
    result = backtest_strategy(pair_df, "zscore_naive")
    proj = strategy_projection(result, CAPITAL)
    assert proj["projected_net_profit"] == pytest.approx(
        CAPITAL * result["net_return"], abs=0.01
    )
    double = strategy_projection(result, 2 * CAPITAL)
    assert double["projected_net_profit"] == pytest.approx(
        2 * proj["projected_net_profit"], abs=0.02
    )
    assert proj["worst_drawdown_amount"] <= 0.0
    assert proj["projected_gross_profit"] - proj["projected_net_profit"] == pytest.approx(
        proj["fee_cost"], abs=0.02
    )


def test_position_plan_spread_strategy(pair_df):
    result = backtest_strategy(pair_df, "zscore_hedge")
    beta = result["hedge_ratio"]
    plan = position_plan(pair_df, "zscore_hedge", CAPITAL, beta)
    # 1 spread unit = 1 X + beta Y; total notional must equal capital
    assert plan["notional_x"] + plan["notional_y"] == pytest.approx(CAPITAL, rel=1e-4)
    assert plan["units_y"] == pytest.approx(beta * plan["units_x"], rel=1e-3)


def test_position_plan_naive_uses_unit_hedge(pair_df):
    plan = position_plan(pair_df, "zscore_naive", CAPITAL, hedge_ratio=1.4306)
    # naive strategy trades 1:1 units regardless of the OLS hedge ratio
    assert plan["units_x"] == pytest.approx(plan["units_y"], rel=1e-6)


def test_position_plan_ratio_equal_notional(pair_df):
    plan = position_plan(pair_df, "ratio_breakout", CAPITAL, hedge_ratio=1.5)
    assert plan["notional_x"] == pytest.approx(CAPITAL / 2, rel=1e-4)
    assert plan["notional_y"] == pytest.approx(CAPITAL / 2, rel=1e-4)


def test_capital_projection_block(pair_df):
    block = capital_projection(
        pair_df, CAPITAL, 10.0, chosen_strategy="zscore_naive", signal="SHORT_X_LONG_Y"
    )
    assert set(block["per_strategy"]) == {
        "zscore_naive",
        "zscore_hedge",
        "ratio_breakout",
    }
    assert block["period"]["bars"] == len(pair_df)
    assert "position_plan" in block
    assert block["position_plan"]["capital"] == CAPITAL


def test_capital_projection_no_plan_on_hold(pair_df):
    block = capital_projection(
        pair_df, CAPITAL, 10.0, chosen_strategy="none", signal="HOLD"
    )
    assert "position_plan" not in block
    # projections still show what each strategy would have generated
    assert block["per_strategy"]["zscore_naive"]["projected_net_profit"] != 0.0
