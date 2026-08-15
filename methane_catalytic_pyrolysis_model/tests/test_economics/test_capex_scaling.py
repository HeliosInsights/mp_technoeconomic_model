"""
Regression tests for CAPEX scale economics.

Added 2026-07-29. The per-unit CAPEX rates are calibrated at the 100 kt/yr steel
case and carry a small-scale penalty; applying them linearly at commercial scale
kept that penalty and overstated CAPEX at Whyalla scale by roughly 2.4x. That in
turn put the reported green premium at $304/t against a like-for-like figure
nearer $39/t — the discrepancy that prompted the review.

Anchors for n = 0.65 (see literature_sources.yaml → capex_scale_exponent):
  * Hazer/KBR PDP        implies n = 0.65-0.71
  * Danieli Whyalla EAF  implies n = 0.61
"""

import pytest

from methane_catalytic_pyrolysis_model.constants.economic import (
    CAPEX_SCALE_EXPONENT,
    CAPEX_SCALE_REFERENCE_STEEL_TPY,
    PRICE_BFBOF_STEEL_USD_PER_TONNE,
    capex_scale_factor,
)
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)

REF = CAPEX_SCALE_REFERENCE_STEEL_TPY


def test_factor_is_unity_at_the_reference_scale():
    """The base case must not move when scaling is switched on."""
    for exponent in CAPEX_SCALE_EXPONENT.values():
        assert capex_scale_factor(REF, exponent) == pytest.approx(1.0, abs=1e-12)


def test_base_case_is_bit_identical_with_and_without_scaling():
    on = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=REF)).run()["economics"]
    off = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=REF, apply_capex_scaling=False)
    ).run()["economics"]
    assert on["total_capex_usd_m"] == pytest.approx(off["total_capex_usd_m"], rel=1e-12)
    assert on["LCOP_steel_usd_per_t"] == pytest.approx(off["LCOP_steel_usd_per_t"], rel=1e-12)


def test_unit_capex_falls_with_scale():
    """Per-tonne capital must decrease monotonically as capacity grows."""
    per_t = []
    for kt in (100, 500, 1200, 1600):
        e = IntegratedSystemController(
            IntegratedSystemConfig(steel_tpy=kt * 1000)
        ).run()["economics"]
        per_t.append(e["total_capex_usd_m"] * 1e6 / (kt * 1000))
    for a, b in zip(per_t, per_t[1:]):
        assert b < a, f"capex/t not decreasing with scale: {per_t}"


def test_modular_technologies_do_not_scale():
    """Renewables and TES are built from repeated units — no scale discount.

    Renewables are the largest single CAPEX block, so wrongly scaling them would
    invent a large saving that does not exist.
    """
    assert CAPEX_SCALE_EXPONENT["renewable"] == 1.0
    assert CAPEX_SCALE_EXPONENT["tes"] == 1.0

    big = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=1_600_000)).run()
    small = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=100_000)).run()
    # RE capex per MW installed must be identical at both scales.
    for r in (big, small):
        rate = r["economics"]["capex_renewable_usd_m"] / r["energy_flows"]["renewable_mw_needed"]
        assert rate == pytest.approx(1.5, rel=1e-9)


def test_scaling_can_be_disabled_exactly():
    """The escape hatch must restore linear behaviour."""
    off = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=1_600_000, apply_capex_scaling=False)
    ).run()["economics"]
    ref = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=100_000, apply_capex_scaling=False)
    ).run()["economics"]
    # Linear => capex per tonne identical at every scale.
    assert off["total_capex_usd_m"] * 1e6 / 1_600_000 == pytest.approx(
        ref["total_capex_usd_m"] * 1e6 / 100_000, rel=1e-9
    )


def test_reconciles_with_the_danieli_eaf_contract():
    """Our EAF rate, scaled to 1.6 Mt, must land near a signed contract price.

    Danieli/Liberty Whyalla: A$485-500M for 1.5-1.6 Mtpa = US$200-206/t.
    Conservatism is expected and wanted, but not a multiple.
    """
    e = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=1_600_000)
    ).run()["economics"]
    eaf_per_t = e["capex_eaf_usd_m"] * 1e6 / 1_600_000
    assert 200 <= eaf_per_t <= 280, (
        f"EAF at ${eaf_per_t:.0f}/t is outside a defensible band around the "
        f"$203/t Danieli contract"
    )


def test_bfbof_benchmark_is_the_australian_figure():
    """A global/US-weighted $450/t understated the benchmark by $86/t."""
    assert PRICE_BFBOF_STEEL_USD_PER_TONNE == 536


def test_whyalla_scale_premium_is_plausible():
    """At Whyalla scale the green premium must be a credible number.

    A $300+/t premium is incompatible with the route being a live finalist in a
    government-backed sale; Transition Asia puts Australian H2-DRI-EAF within
    ~$0-40/t of BF-BOF at comparable H2 prices.
    """
    e = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=1_600_000)
    ).run()["economics"]
    premium = e["LCOP_steel_usd_per_t"] - PRICE_BFBOF_STEEL_USD_PER_TONNE
    assert premium < 150, f"green premium ${premium:.0f}/t is implausibly wide"
