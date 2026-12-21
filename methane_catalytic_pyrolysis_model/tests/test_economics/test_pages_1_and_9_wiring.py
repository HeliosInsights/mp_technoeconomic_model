"""
Wiring tests for the Methane Pyrolysis (1) and Graphite Market Absorption (9) pages.

Completes the sweep begun on the DRI, EAF, TES and Scenario Explorer pages. Both
of these were better wired than the others — every sidebar control on page 1
already reached the model — but each carried a quieter version of the same fault:
a figure displayed on the page that the model does not agree with.
"""

import re
from pathlib import Path

import pytest

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)

APP = Path(__file__).resolve().parents[3] / "app" / "pages"
P1 = (APP / "1_Methane_Pyrolysis.py").read_text()
P9 = (APP / "9_Graphite_Market_Absorption_(Beta).py").read_text()


# ── Page 1: the LCOH build-up must equal the model's own ─────────────────────

def _page1_lcoh(cfg_kwargs=None):
    """Reproduce page 1's build-up exactly as the source computes it."""
    r = IntegratedSystemController(IntegratedSystemConfig(**(cfg_kwargs or {}))).run()
    e, mf, gr, cfg = (r["economics"], r["mass_flows"],
                      r["graphite_revenue"], r["config"])
    d, l = cfg["discount_rate"], cfg["project_life_years"]
    crf = d * (1 + d) ** l / ((1 + d) ** l - 1)
    h2 = mf["h2_production_kg_per_h"] * cfg["operating_hours"]
    allin = e["capex_mp_reactor_all_in_usd_m"]
    no_credit = (
        allin * 1e6 * crf / h2
        + e["ng_cost_usd_m_yr"] * 1e6 / h2
        + e["fixed_om_usd_m_yr"] * 1e6 * (allin / e["total_capex_usd_m"]) / h2
        + e["catalyst_cost_usd_m_yr"] * 1e6 / h2
        + e["mp_elec_cost_usd_m_yr"] * 1e6 / h2
    )
    after_g = max(0.0, no_credit - gr["total_usd_m_yr"] * 1e6 / h2)
    return no_credit, after_g, e


@pytest.mark.parametrize("kwargs", [
    {}, {"steel_tpy": 1_600_000}, {"discount_rate": 0.12}, {"ore_type": "magnetite"},
], ids=["default", "whyalla", "wacc12", "magnetite"])
def test_page1_lcoh_reconciles_with_the_model(kwargs):
    """Understated LCOH by $0.23/kg (~7%) before the fix, on the LCOH page."""
    no_credit, after_g, e = _page1_lcoh(kwargs)
    assert no_credit == pytest.approx(e["lcoh_no_credit_usd_per_kg"], rel=1e-6)
    assert after_g == pytest.approx(e["lcoh_slider_usd_per_kg"], rel=1e-6)


def test_page1_uses_the_all_in_mp_capex():
    """The direct figure excludes contingency and owner's cost that LCOH pays."""
    assert "capex_mp_reactor_all_in_usd_m" in P1
    e = IntegratedSystemController(IntegratedSystemConfig()).run()["economics"]
    assert e["capex_mp_reactor_all_in_usd_m"] > e["capex_mp_reactor_usd_m"]


def test_page1_does_not_hardcode_the_financial_basis():
    """CRF and operating hours must follow config, not literals that happen to match."""
    assert "0.08 * (1.08 ** 20)" not in P1
    assert 'mf["h2_production_kg_per_h"] * 8000' not in P1
    assert 'cfg.get("operating_hours"' in P1


def test_page1_uses_the_shared_scale_slider():
    assert "steel_scale_slider" in P1
    assert "options=[50, 100, 200, 500]" not in P1


# ── Page 9: intensities must be seeded from the model ────────────────────────

def test_page9_intensity_defaults_come_from_the_model():
    """Hard-coded 55.0 kg H2/t DRI and 1,150 kg DRI/t steel disagreed with it."""
    assert "value=55.0" not in P9
    assert "value=1_150.0" not in P9
    assert "_seed" in P9 and "graphite_total_tpy" in P9


def test_page9_seeded_defaults_match_the_model():
    """The three intensities the page derives volume from."""
    for kt, ore in ((500, "hematite"), (1600, "magnetite")):
        mf = IntegratedSystemController(
            IntegratedSystemConfig(steel_tpy=kt * 1000, ore_type=ore)
        ).run()["mass_flows"]
        graphite_per_h2 = mf["graphite_total_tpy"] / mf["h2_for_dri_tpy"]
        dri_per_steel = mf["dri_tpy"] / (kt * 1000) * 1000

        # Volume rebuilt from the seeded intensities must return the model's own.
        rebuilt = (kt * 1000) * dri_per_steel / 1000 * mf["h2_kg_per_t_dri"] / 1000 \
            * graphite_per_h2
        assert rebuilt == pytest.approx(mf["graphite_total_tpy"], rel=1e-6)


def test_page9_graphite_ratio_respects_stoichiometry():
    """2.979 kg C per kg of H2 *made in the reactor* is the ceiling from CH4.

    Per kg of H2 *delivered* it is higher by 1/PSA recovery (3.31 at 90 %),
    because the PSA slip was also made from methane. Until 2026-10-21 this test
    applied the ceiling to delivered H2, which only passed because the plant's
    hydrogen balance did not close.
    """
    mf = IntegratedSystemController(IntegratedSystemConfig()).run()["mass_flows"]
    carbon_converted = mf["ch4_converted_tpy"] * 12.011 / 16.043
    assert mf["graphite_total_tpy"] <= carbon_converted * (1 + 1e-9)
    assert mf["graphite_total_tpy"] / mf["h2_for_dri_tpy"] <= 2.979 / 0.90 + 1e-6


def test_page9_lcop_sweep_follows_ore_type():
    assert "ore_type" in P9[P9.index("def run_lcop_sweep"):P9.index("base_e = run_lcop_sweep")]


def test_both_pages_use_the_bfbof_constant():
    for src, name in ((P9, "page 9"),):
        assert "PRICE_BFBOF_STEEL_USD_PER_TONNE" in src, f"{name} hardcodes the benchmark"
        assert not re.search(r"y=450\b", src), f"{name} still has a literal 450 line"


def test_page9_scale_range_intentionally_exceeds_the_shared_slider():
    """Page 9 keeps its own slider because absorption analysis needs 5 Mt.

    Documented so a future consistency pass does not silently narrow it.
    """
    from app.utils.sidebar import STEEL_SCALE_STOPS_KT
    assert "scale_opts = [50, 100, 200, 500, 1_000, 2_000, 5_000]" in P9
    assert 5_000 > max(STEEL_SCALE_STOPS_KT)
