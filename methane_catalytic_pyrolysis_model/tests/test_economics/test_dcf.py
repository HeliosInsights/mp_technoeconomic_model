"""
Regression tests for the project DCF.

Two bugs fixed 2026-07-29, both of which produced plausible-looking numbers and
so survived visual review:

1. `discount_rate` was absent from `result['config']`, so `enhance_result`'s DCF
   fell back to the 8% constant. NPV, IRR and payback did not respond to the
   discount rate at all — while LCOP did, so the two metrics silently disagreed
   about the cost of capital.
2. `CashflowAnalysis.get_payback_period` interpolated off the wrong end of the
   crossing year, returning `Year - fraction` instead of `Year - 1 + fraction`.
"""

import numpy as np
import pandas as pd
import pytest

from methane_catalytic_pyrolysis_model.economics.cashflow import (
    CashflowAnalysis,
    CashflowParameters,
)
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
    FIXED_OM_FRACTION,
)


# These tests check DCF MECHANICS (NPV falls as the discount rate rises; IRR does
# not depend on it; payback reads off the cash-flow series). Those properties
# hold only for a project with positive operating cash flow. Since the sourced
# cost inputs of 2026-12-21 the base case loses money at the default (unsourced)
# A$700/t steel price, so the mechanics are tested on an explicitly profitable
# configuration instead. Base-case profitability is a result, not a contract.
PROFITABLE = dict(steel_price_usd_per_t=1_500.0)


# ── Bug 1: discount rate must reach the DCF ──────────────────────────────────

@pytest.fixture(scope="module")
def runs():
    return {
        rate: IntegratedSystemController(
            IntegratedSystemConfig(discount_rate=rate, **PROFITABLE)
        ).run()
        for rate in (0.05, 0.08, 0.12)
    }


def test_config_exports_the_financial_basis(runs):
    """The DCF and the dashboard both read these — they must be present."""
    cfg_out = runs[0.08]["config"]
    for key in ("discount_rate", "project_life_years", "fixed_om_fraction"):
        assert key in cfg_out, f"result['config'] is missing {key!r}"
    assert cfg_out["discount_rate"] == pytest.approx(0.08)
    # Blended since 2026-12-21: pyrolysis 3 %, steel and TES 2 %, renewables
    # GenCost per kW (~0.8 %). The steel rate is still FIXED_OM_FRACTION.
    assert cfg_out["fixed_om_fraction_steel"] == pytest.approx(FIXED_OM_FRACTION)
    assert cfg_out["fixed_om_fraction_mp"] == pytest.approx(0.03)
    assert 0.01 < cfg_out["fixed_om_fraction"] < 0.03


def test_npv_responds_to_discount_rate(runs):
    """A higher discount rate must reduce NPV. This was flat before the fix."""
    npvs = [runs[r]["economics"]["npv_usd_m"] for r in (0.05, 0.08, 0.12)]
    assert npvs[0] > npvs[1] > npvs[2], f"NPV not monotonically decreasing: {npvs}"
    # Guard the specific failure mode: identical values across rates.
    assert npvs[0] != pytest.approx(npvs[2], abs=1e-9)


def test_discounted_payback_responds_to_discount_rate(runs):
    """Discounted payback must be non-decreasing in the discount rate.

    `inf` (never recovers) is the correct value once NPV goes negative and sorts
    above any finite payback, so the monotonicity check holds across the boundary.
    Do not assert that any particular rate pays back — that depends on the cost
    assumptions and changed when capital indirects were added.
    """
    pbs = [runs[r]["economics"]["discounted_payback_yr"] for r in (0.05, 0.08, 0.12)]
    for earlier, later in zip(pbs, pbs[1:]):
        assert later >= earlier, f"discounted payback not increasing with rate: {pbs}"
    assert np.isfinite(pbs[0]) or all(not np.isfinite(p) for p in pbs), (
        "if the cheapest capital never pays back, none should"
    )


def test_irr_is_invariant_to_the_discount_rate(runs):
    """IRR is a property of the cashflow stream, not of the hurdle rate."""
    irrs = [runs[r]["economics"]["irr_pct"] for r in (0.05, 0.08, 0.12)]
    assert all(i is not None for i in irrs)
    assert irrs[0] == pytest.approx(irrs[1], rel=1e-6)
    assert irrs[1] == pytest.approx(irrs[2], rel=1e-6)


def test_npv_reconciles_to_its_own_cashflow_series(runs):
    """Reported NPV must equal the discounted FCF series at the SAME rate."""
    for rate, r in runs.items():
        e = r["economics"]
        fcf = np.array(e["dcf_free_cf_usd_m"])
        years = np.array(e["dcf_years"])
        recomputed = float((fcf / (1 + rate) ** years).sum())
        assert e["npv_usd_m"] == pytest.approx(recomputed, rel=1e-6), (
            f"at {rate:.0%} the reported NPV does not match its own series — "
            "the DCF is discounting at a different rate than it reports"
        )


def test_lcop_and_npv_share_a_cost_of_capital(runs):
    """Both headline metrics must move together when capital gets dearer."""
    lo, hi = runs[0.05]["economics"], runs[0.12]["economics"]
    assert hi["LCOP_steel_usd_per_t"] > lo["LCOP_steel_usd_per_t"]
    assert hi["npv_usd_m"] < lo["npv_usd_m"]


# ── Bug 2: payback interpolation ─────────────────────────────────────────────

def _engine_with(fcf_by_year):
    """Build an engine and inject a hand-made cashflow frame."""
    eng = CashflowAnalysis(CashflowParameters())
    df = pd.DataFrame({"Year": list(range(len(fcf_by_year))), "Free_Cash_Flow": fcf_by_year})
    df["Discounted_Cash_Flow"] = df["Free_Cash_Flow"]
    df["Cumulative_Cash_Flow"] = df["Free_Cash_Flow"].cumsum()
    df["Cumulative_Discounted_CF"] = df["Discounted_Cash_Flow"].cumsum()
    eng.cashflow_df = df
    return eng


@pytest.mark.parametrize(
    "fcf, expected",
    [
        # −100 at t0, then +50/yr: balance hits zero exactly at end of year 2.
        ([-100.0, 50.0, 50.0, 50.0], 2.0),
        # −100 then +40/yr: −60 after y1, −20 after y2, crosses 20/40 = 0.5
        # of the way through year 3  ->  2 + 0.5 = 2.5
        ([-100.0, 40.0, 40.0, 40.0, 40.0], 2.5),
        # Crossing LATE in the year: −90 after y1, so year 2 must supply 90 of
        # its 100 -> 1 + 0.9 = 1.9.  The old code returned 2 − 0.9 = 1.1.
        ([-100.0, 10.0, 100.0], 1.9),
        # Crossing EARLY in the year: −10 after y1, so year 2 supplies 10 of its
        # 100 -> 1 + 0.1 = 1.1.  The old code returned 2 − 0.1 = 1.9.
        # These two cases are mirror images: the old formula swapped them.
        ([-100.0, 90.0, 100.0], 1.1),
    ],
)
def test_payback_interpolates_within_the_crossing_year(fcf, expected):
    assert _engine_with(fcf).get_payback_period() == pytest.approx(expected, abs=1e-9)


def test_payback_never_precedes_the_last_negative_year():
    """The reported payback must fall inside the year the balance turns positive.

    This is the invariant the old formula broke: it could return a time at which
    the cumulative balance was still negative.
    """
    fcf = [-100.0, 10.0, 100.0]
    eng = _engine_with(fcf)
    pb = eng.get_payback_period()
    cum = np.cumsum(fcf)
    crossing_year = int(np.argmax(cum >= 0))
    assert crossing_year - 1 <= pb <= crossing_year


def test_payback_is_infinite_when_never_recovered():
    assert _engine_with([-100.0, 5.0, 5.0]).get_payback_period() == float("inf")


def test_payback_matches_a_brute_force_scan():
    """Cross-check the closed form against a fine-grained linear sweep."""
    fcf = [-250.0, 60.0, 70.0, 80.0, 90.0, 90.0]
    pb = _engine_with(fcf).get_payback_period()

    def balance_at(t: float) -> float:
        whole = int(t)
        bal = sum(fcf[: whole + 1])
        if whole + 1 < len(fcf):
            bal += fcf[whole + 1] * (t - whole)
        return bal

    grid = np.arange(0, len(fcf) - 1, 1e-4)
    first_non_negative = grid[np.argmax([balance_at(t) >= 0 for t in grid])]
    assert pb == pytest.approx(first_non_negative, abs=2e-4)


def test_discounted_payback_is_never_shorter_than_undiscounted():
    """Discounting can only delay recovery."""
    r = IntegratedSystemController(IntegratedSystemConfig()).run()["economics"]
    pb, pbd = r["payback_yr"], r["discounted_payback_yr"]
    if np.isfinite(pb) and np.isfinite(pbd):
        assert pbd >= pb - 1e-9


def test_reported_payback_matches_the_published_cashflow_series():
    """Payback must be derivable from the same series shown in the S-curve."""
    e = IntegratedSystemController(IntegratedSystemConfig(**PROFITABLE)).run()["economics"]
    fcf = np.array(e["dcf_free_cf_usd_m"])
    years = np.array(e["dcf_years"])
    cum = np.cumsum(fcf)
    idx = int(np.argmax(cum >= 0))
    expected = years[idx] - 1 + abs(cum[idx - 1]) / fcf[idx]
    assert e["payback_yr"] == pytest.approx(expected, rel=1e-6)


# ── Fixed O&M is stated once ─────────────────────────────────────────────────

def test_fixed_om_matches_the_exported_fraction():
    """The dashboard labels this rate from config; it must be the rate used."""
    e = IntegratedSystemController(IntegratedSystemConfig()).run()["economics"]
    r = IntegratedSystemController(IntegratedSystemConfig()).run()
    implied = e["fixed_om_usd_m_yr"] / e["total_capex_usd_m"]
    assert implied == pytest.approx(r["config"]["fixed_om_fraction"], rel=1e-9)


def test_fixed_om_units_sum_to_total_and_use_their_own_rates():
    """Per-unit O&M (2026-12-21) must add up, and each unit must carry its
    own rate on its all-in CAPEX; renewables are GenCost A$/kW/yr."""
    r = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=1_200_000)).run()
    e, c = r["economics"], r["config"]
    units = ("mp_reactor", "dri", "eaf", "tes", "renewable")
    assert sum(e[f"fixed_om_{u}_usd_m_yr"] for u in units) == pytest.approx(
        e["fixed_om_usd_m_yr"], rel=1e-12)
    uplift = e["total_capex_usd_m"] / e["capex_direct_usd_m"]
    assert e["fixed_om_mp_reactor_usd_m_yr"] == pytest.approx(
        (e["capex_mp_reactor_usd_m"] - e["capex_licence_usd_m"]) * uplift
        * c["fixed_om_fraction_mp"], rel=1e-12)
    assert e["fixed_om_eaf_usd_m_yr"] == pytest.approx(
        e["capex_eaf_usd_m"] * uplift * c["fixed_om_fraction_steel"], rel=1e-12)
    re_mw = r["renewable_metrics"].get("renewable_mw_needed") if "renewable_metrics" in r else None
    if re_mw:
        assert e["fixed_om_renewable_usd_m_yr"] == pytest.approx(
            re_mw * 1000 * c["renewable_fixed_om_aud_per_kw_yr"] / 1e6, rel=1e-9)
    assert c["renewable_fixed_om_aud_per_kw_yr"] == pytest.approx(0.66 * 12 + 0.34 * 29)


# ── Capital indirects (EPCM + contingency), added 2026-07-29 ─────────────────

def test_indirects_are_applied_to_direct_cost():
    """Total CAPEX = direct + EPCM + contingency, with contingency on both."""
    cfg = IntegratedSystemConfig()
    e = IntegratedSystemController(cfg).run()["economics"]

    direct = e["capex_direct_usd_m"]
    assert e["capex_epcm_usd_m"] == pytest.approx(direct * cfg.epcm_fraction, rel=1e-9)
    assert e["capex_contingency_usd_m"] == pytest.approx(
        (direct + e["capex_epcm_usd_m"]) * cfg.contingency_fraction, rel=1e-9
    )
    assert e["total_capex_usd_m"] == pytest.approx(
        direct + e["capex_epcm_usd_m"] + e["capex_contingency_usd_m"]
        + e["capex_owners_usd_m"], rel=1e-9
    )


def test_direct_cost_is_the_sum_of_the_unit_rates():
    """`capex_direct_usd_m` must be the battery-limits basis the $/t rates define.

    External benchmarks are normalised against this, so it must not silently
    acquire indirects.
    """
    e = IntegratedSystemController(IntegratedSystemConfig()).run()["economics"]
    components = (
        e["capex_mp_reactor_usd_m"] + e["capex_dri_usd_m"] + e["capex_eaf_usd_m"]
        + e["capex_tes_usd_m"] + e["capex_renewable_usd_m"]
    )
    assert e["capex_direct_usd_m"] == pytest.approx(components, rel=1e-9)


def test_zero_indirects_reproduces_the_pre_change_basis():
    """The escape hatch must be exact, for reproducing older figures."""
    e = IntegratedSystemController(
        IntegratedSystemConfig(epcm_fraction=0.0, contingency_fraction=0.0,
                               owners_cost_fraction=0.0)
    ).run()["economics"]
    assert e["total_capex_usd_m"] == pytest.approx(e["capex_direct_usd_m"], rel=1e-12)
    assert e["capex_epcm_usd_m"] == 0.0
    assert e["capex_contingency_usd_m"] == 0.0
    assert e["capex_owners_usd_m"] == 0.0


def test_lcoh_carries_its_share_of_indirects():
    """LCOH and LCOP must describe the SAME capital stack.

    Before this, LCOH used the direct MP capex only, so capital indirects moved
    LCOP by $108/t while leaving LCOH untouched.
    """
    on = IntegratedSystemController(IntegratedSystemConfig()).run()["economics"]
    off = IntegratedSystemController(
        IntegratedSystemConfig(epcm_fraction=0.0, contingency_fraction=0.0,
                               owners_cost_fraction=0.0)
    ).run()["economics"]

    assert on["lcoh_commodity_usd_per_kg"] > off["lcoh_commodity_usd_per_kg"], (
        "LCOH is blind to capital indirects that LCOP pays"
    )
    uplift = on["total_capex_usd_m"] / on["capex_direct_usd_m"]
    assert on["capex_mp_reactor_all_in_usd_m"] == pytest.approx(
        on["capex_mp_reactor_usd_m"] * uplift, rel=1e-9
    )


def test_turnkey_basis_excludes_epcm_by_default():
    """The declared basis is turn-key EPC + commissioned, which CONTAINS EPCM.

    A non-zero default here double-counts engineering and construction management.
    """
    cfg = IntegratedSystemConfig()
    assert cfg.epcm_fraction == 0.0, (
        "EPCM is inside a turn-key EPC price — a non-zero fraction double-counts"
    )
    e = IntegratedSystemController(cfg).run()["economics"]
    assert e["capex_epcm_usd_m"] == 0.0


def test_owners_cost_sits_outside_the_epc_wrap():
    """Land, permits, spares and owner's team are not in a contractor's price."""
    cfg = IntegratedSystemConfig()
    e = IntegratedSystemController(cfg).run()["economics"]
    assert e["capex_owners_usd_m"] == pytest.approx(
        e["capex_direct_usd_m"] * cfg.owners_cost_fraction, rel=1e-9
    )
    assert e["total_capex_usd_m"] == pytest.approx(
        e["capex_direct_usd_m"] + e["capex_epcm_usd_m"]
        + e["capex_contingency_usd_m"] + e["capex_owners_usd_m"], rel=1e-9
    )



def test_lcoh_responds_to_the_discount_rate():
    """LCOH was frozen at 8%/20yr while LCOP and NPV followed the config.

    `enhance_result` built its CRF from the module constants rather than cfg, so a
    12% WACC run reported an unchanged $3.2854/kg beside an LCOP that had moved
    $120/t. Found 2026-08-05 by a page-1 reconciliation test.
    """
    lcohs = [
        IntegratedSystemController(
            IntegratedSystemConfig(discount_rate=rate)
        ).run()["economics"]["lcoh_no_credit_usd_per_kg"]
        for rate in (0.05, 0.08, 0.12)
    ]
    assert lcohs[0] < lcohs[1] < lcohs[2], f"LCOH not increasing with WACC: {lcohs}"
    assert lcohs[0] != pytest.approx(lcohs[2], abs=1e-9)


def test_every_headline_metric_shares_one_cost_of_capital():
    """LCOP, LCOH and NPV must all move together when capital gets dearer."""
    lo = IntegratedSystemController(IntegratedSystemConfig(discount_rate=0.05, **PROFITABLE)).run()["economics"]
    hi = IntegratedSystemController(IntegratedSystemConfig(discount_rate=0.12, **PROFITABLE)).run()["economics"]
    assert hi["LCOP_steel_usd_per_t"] > lo["LCOP_steel_usd_per_t"]
    assert hi["lcoh_no_credit_usd_per_kg"] > lo["lcoh_no_credit_usd_per_kg"]
    assert hi["lcoh_commodity_usd_per_kg"] > lo["lcoh_commodity_usd_per_kg"]
    assert hi["npv_usd_m"] < lo["npv_usd_m"]


# ── IRR solver (replaced 2026-12-21) ─────────────────────────────────────────
# The old Newton-Raphson diverged on weak projects and returned its last
# iterate — 9.4e13 % for the 1.2 Mt base case on sourced inputs.

def _irr(cfs):
    return CashflowAnalysis._irr_calculation(None, cfs)


def test_irr_textbook_cases():
    assert _irr([-100.0, 110.0]) == pytest.approx(0.10, abs=1e-9)
    assert _irr([-100.0, 0.0, 121.0]) == pytest.approx(0.10, abs=1e-9)


def test_irr_can_be_negative():
    # Recovers only 90 of 100 over two years: IRR is negative, not garbage.
    r = _irr([-100.0, 45.0, 45.0])
    assert -0.99 < r < 0.0
    assert sum(cf / (1 + r) ** t for t, cf in enumerate([-100.0, 45.0, 45.0])) == pytest.approx(0.0, abs=1e-6)


def test_irr_is_nan_without_a_sign_change():
    assert np.isnan(_irr([-100.0, -10.0, -5.0]))
    assert np.isnan(_irr([100.0, 10.0]))


def test_base_case_irr_is_either_none_or_a_real_rate():
    e = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=1_200_000)).run()["economics"]
    irr = e["irr_pct"]
    assert irr is None or -99.0 < irr < 1_000.0, f"implausible IRR {irr}"
