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

from methane_catalytic_pyrolysis_model.constants.economic import USD_PER_AUD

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


def test_modular_technologies_scale_only_weakly():
    """Renewables and TES are repeated units — shared scope only, no six-tenths.

    Module and turbine cost per watt is set in the factory, not on site. What
    compounds with size is shared scope: civils, substation, grid connection, EPC
    mobilisation. n = 0.90 prices that; anything approaching the 0.65 of process
    plant would invent volumetric economies these technologies do not have.

    Renewables are the largest single CAPEX block, so this exponent moves LCOP
    more than any other scaling assumption — it is pinned deliberately.
    """
    assert CAPEX_SCALE_EXPONENT["renewable"] == 0.90
    assert CAPEX_SCALE_EXPONENT["tes"] == 0.90
    # Strictly weaker than process plant, strictly stronger than no scaling.
    assert CAPEX_SCALE_EXPONENT["renewable"] > CAPEX_SCALE_EXPONENT["mp_reactor"]
    assert CAPEX_SCALE_EXPONENT["renewable"] < 1.0

    big = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=1_600_000)).run()
    small = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=100_000)).run()
    rate = {}
    for label, r in (("big", big), ("small", small)):
        rate[label] = (r["economics"]["capex_renewable_usd_m"]
                       / r["energy_flows"]["renewable_mw_needed"])
    # At the reference scale the rate is exactly the config knob, by construction.
    knob = IntegratedSystemConfig().capex_renewable_usd_m_per_mw
    assert rate["small"] == pytest.approx(knob, rel=1e-9)
    # At 16x it follows the power law: knob * 16^(0.90-1) = 0.758 * knob.
    assert rate["big"] == pytest.approx(knob * 16.0 ** (0.90 - 1.0), rel=1e-6)
    # ~24% off $/MW over 16x — a balance-of-plant saving, not a step change.
    # Banded so a future exponent cannot quietly claim far more: 0.85 gives 34%,
    # and process-plant 0.65 would give 62%.
    assert 0.70 < rate["big"] / rate["small"] < 0.80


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


def test_eaf_capex_sits_in_the_whyalla_aip_band():
    """Our EAF rate, scaled to 1.6 Mt, must land inside the published band.

    Re-anchored 2026-12-21. The earlier anchor, "Danieli/Liberty A$485-500M",
    traces to an AI-generated document (COMMERCIAL_COST_EVIDENCE.md). The
    published figure is the Whyalla AIP estimate of A$500M-1bn for the EAF and
    ancillaries (2024), i.e. ~A$310-670/t·yr at 1.5-1.6 Mtpa. NLR gives US$251/t·yr
    at 1.2 Mt (2022 USD) ≈ A$360 at 0.70.

    Compared all-in (direct × contingency/owner's uplift) since 2026-12-21: the
    AIP figure is a project capital estimate including ancillaries and power
    connection, not a battery-limits price. With NLR's n = 0.46 the direct rate
    at 1.6 Mt is ~A$308; all-in ~A$375.
    """
    e = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=1_600_000)
    ).run()["economics"]
    uplift = e["total_capex_usd_m"] / e["capex_direct_usd_m"]
    eaf_per_t = e["capex_eaf_usd_m"] * uplift * 1e6 / 1_600_000
    assert 310 <= eaf_per_t <= 670, (
        f"EAF at A${eaf_per_t:.0f}/t·yr is outside the Whyalla AIP band "
        f"(A$500M-1bn for 1.5-1.6 Mtpa)"
    )


def test_bfbof_benchmark_is_the_australian_figure():
    """A global/US-weighted $450/t understated the benchmark by $86/t.
    The GEI US$536/t is converted to A$ at USD_PER_AUD (since 2026-12-21)."""
    assert PRICE_BFBOF_STEEL_USD_PER_TONNE == pytest.approx(536 / USD_PER_AUD, rel=1e-12)


def test_whyalla_scale_lcop_is_inside_the_published_h2_dri_eaf_range():
    """At Whyalla scale LCOP must sit inside published H2-DRI-EAF costs.

    Re-anchored 2026-12-21 on sourced inputs. The old test required a premium
    under $150/t over a USD benchmark read as AUD — a currency artefact
    (COMMERCIAL_COST_EVIDENCE.md). Published H2-DRI-EAF LCOP is US$516-950/t;
    converted, A$737-1,357/t.
    """
    e = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=1_600_000)
    ).run()["economics"]
    lo, hi = 516 / USD_PER_AUD, 950 / USD_PER_AUD
    assert lo <= e["LCOP_steel_usd_per_t"] <= hi, (
        f"LCOP A${e['LCOP_steel_usd_per_t']:.0f}/t is outside the published "
        f"H2-DRI-EAF range A${lo:.0f}-{hi:.0f}/t"
    )
