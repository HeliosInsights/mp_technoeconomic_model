"""Break-even price, lever waterfall and downside risks (analysis/breakeven.py)."""

import pytest

from methane_catalytic_pyrolysis_model.analysis.breakeven import (
    DEFAULT_LEVERS,
    MP_SPECIFIC,
    Lever,
    breakeven_prices,
    downside_risks,
    lever_waterfall,
)
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemConfig,
    IntegratedSystemController,
)

KW = {"steel_tpy": 1_200_000}


def _lcop(**kw):
    return IntegratedSystemController(IntegratedSystemConfig(**kw)).run()[
        "economics"]["LCOP_steel_usd_per_t"]


@pytest.fixture(scope="module")
def be():
    return breakeven_prices(KW)


def test_breakeven_is_the_lcop(be):
    assert be["lcop"] == pytest.approx(_lcop(**KW), rel=1e-12)
    assert be["premium_needed_over_billet"] == pytest.approx(be["lcop"] - be["billet_price"])


def test_dcf_breakeven_zeroes_npv(be):
    """Selling at the DCF break-even price must give NPV ≈ 0."""
    p = be["dcf_breakeven"]
    assert p is not None
    split = dict(KW, steel_price_usd_per_t=p, green_premium_aud_per_t=0.0)
    npv = IntegratedSystemController(IntegratedSystemConfig(**split)).run()["economics"]["npv_usd_m"]
    assert abs(npv) < 1.0   # A$M


def test_smc_price_needed_closes_the_gap(be):
    """Credits at the reported SMC price must take LCOP down to the billet price."""
    p = be["smc_price_to_break_even_at_billet"]
    lcop = _lcop(**KW, include_carbon_credit=True, carbon_credit_usd_per_t=p)
    assert lcop == pytest.approx(be["billet_price"], abs=0.01)


def test_waterfall_is_cumulative_and_reconciles():
    rows = lever_waterfall(KW)
    assert rows[0]["lcop"] == pytest.approx(_lcop(**KW), rel=1e-12)
    assert rows[0]["lcop"] + sum(r["delta"] for r in rows[1:]) == pytest.approx(
        rows[-1]["lcop"], rel=1e-12)
    combined = dict(KW)
    for lv in DEFAULT_LEVERS:
        combined.update(lv.overrides)
    assert rows[-1]["lcop"] == pytest.approx(_lcop(**combined), rel=1e-12)


def test_default_levers_all_lower_cost():
    assert all(r["delta"] < 0 for r in lever_waterfall(KW)[1:])


def test_scale_step_only_when_scaling_up():
    assert lever_waterfall(KW, scale_to_tpy=1_600_000)[-1]["key"] == "scale"
    assert lever_waterfall(KW, scale_to_tpy=1_000_000)[-1]["key"] != "scale"


def test_every_lever_states_its_scope_and_source():
    for lv in DEFAULT_LEVERS:
        assert lv.scope and lv.source
    assert any(lv.scope == MP_SPECIFIC for lv in DEFAULT_LEVERS)


def test_risks_each_raise_cost_alone():
    out = downside_risks(KW)
    base = _lcop(**KW)
    for r in out:
        assert r["delta"] > 0, r["label"]
        assert r["lcop"] == pytest.approx(base + r["delta"])


def test_custom_runner_is_used():
    calls = []

    def runner(**kw):
        calls.append(kw)
        return IntegratedSystemController(IntegratedSystemConfig(**kw)).run()

    lever_waterfall(KW, levers=[Lever("x", "x", {"iron_ore_usd_per_t": 150.0}, "s", "s")],
                    runner=runner)
    assert len(calls) == 2 and calls[1]["iron_ore_usd_per_t"] == 150.0
