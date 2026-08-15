"""
Wiring tests for the EAF & Steel page.

Reviewed 2026-08-05. The LCOP sensitivity chart omitted two sidebar settings that
move LCOP — renewable CAPEX (worth ~$187/t, more than the entire range the chart
displays) and the carbon-credit toggle — so it silently disagreed with the KPI row
directly above it. The specific-energy KPI showed the GROSS figure under a "net of
hot-DRI credit" label.
"""

import re
from pathlib import Path

import pytest

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)

PAGE = Path(__file__).resolve().parents[3] / "app" / "pages" / "3_EAF_and_Steel.py"
SRC = PAGE.read_text()


def test_sensitivity_chart_inherits_every_lcop_moving_slider():
    """The chart must run the same scenario the KPIs above it describe."""
    block = SRC[SRC.index("for (label, frac), col in zip"):SRC.index("fig_sens.add_hline")]
    for param in ("capex_renewable_usd_m_per_mw", "include_carbon_credit",
                  "carbon_credit_usd_per_t", "electricity_price_usd_per_mwh",
                  "renewable_fraction", "steel_tpy", "ore_type"):
        assert param in block, f"sensitivity runs omit {param!r}"


def test_page_uses_the_shared_scale_slider():
    """Was capped at 500 kt, which put Whyalla out of reach."""
    assert "steel_scale_slider" in SRC
    assert "options=[50, 100, 200, 500]" not in SRC
    from app.utils.sidebar import STEEL_SCALE_STOPS_KT
    assert max(STEEL_SCALE_STOPS_KT) >= 2000


def test_bfbof_line_comes_from_the_constant():
    """A hardcoded $450 understated the Australian benchmark by $86/t."""
    assert "PRICE_BFBOF_STEEL_USD_PER_TONNE" in SRC
    assert not re.search(r"add_hline\(\s*y=450", SRC)


def test_specific_energy_kpi_shows_the_net_figure():
    """`eaf_energy_per_tonne_kwh` is GROSS; the net is `eaf_energy_kwh_per_t`."""
    kpi = SRC[SRC.index('row3[1].metric("Specific energy"'):]
    kpi = kpi[:kpi.index("row3[2]")]
    assert "eaf_energy_kwh_per_t" in kpi, "KPI must use the net figure"
    # The gross may still appear as a delta caption, but not as the headline value.
    assert kpi.index("eaf_energy_kwh_per_t") < kpi.index("eaf_energy_per_tonne_kwh")


def test_gross_and_net_specific_energy_differ_by_the_hot_dri_credit():
    ef = IntegratedSystemController(IntegratedSystemConfig()).run()["energy_flows"]
    assert ef["eaf_energy_kwh_per_t"] == pytest.approx(
        ef["eaf_energy_per_tonne_kwh"] - ef["hot_dri_credit_kwh_per_t"], rel=1e-6
    )
    # The annual EAF energy must be built from the NET figure, not the gross.
    r = IntegratedSystemController(IntegratedSystemConfig()).run()
    implied = r["energy_flows"]["eaf_elec_mwh_yr"] * 1000 / r["mass_flows"]["steel_tpy"]
    assert implied == pytest.approx(ef["eaf_energy_kwh_per_t"], rel=1e-6)


def test_energy_chart_does_not_double_count_auxiliaries():
    """Renewable + grid IS total demand; aux sits inside it, not beside it.

    TES charging joined the demand side on 2026-08-09, so the chart needs its own
    bar for it — without one the supply stack exceeds the demand stack by the
    charging energy and the page silently stops balancing.
    """
    assert "Supply vs Demand" in SRC
    assert "TES charging" in SRC
    ef = IntegratedSystemController(IntegratedSystemConfig()).run()["energy_flows"]
    supply = ef["renewable_mwh_yr"] + ef["grid_mwh_yr"]
    demand = (ef["eaf_elec_mwh_yr"] + ef["mp_aux_elec_mwh_yr"]
              + ef["dri_aux_elec_mwh_yr"] + ef.get("process_heat_elec_mwh_yr", 0.0)
              + ef["tes_charge_mwh_yr"])
    assert supply == pytest.approx(demand, rel=1e-6)
    assert supply == pytest.approx(ef["total_elec_demand_mwh_yr"], rel=1e-6)


def test_renewable_capex_moves_the_crossover():
    """The chart's whole point: where 100% RE beats grid-only, and what shifts it."""
    def lcop(ep, frac, cap):
        return IntegratedSystemController(IntegratedSystemConfig(
            steel_tpy=100_000, electricity_price_usd_per_mwh=ep,
            renewable_fraction=frac, capex_renewable_usd_m_per_mw=cap,
        )).run()["economics"]["LCOP_steel_usd_per_t"]

    def crossover(cap):
        for ep in range(20, 201, 10):
            if lcop(ep, 1.0, cap) <= lcop(ep, 0.0, cap):
                return ep
        return None

    cheap, dear = crossover(0.8), crossover(2.5)
    assert cheap is not None, "cheap renewables should beat grid somewhere in range"
    assert dear is None or dear > cheap, (
        "expensive renewables must push the crossover to a higher grid price"
    )


def test_full_renewable_is_flat_in_grid_price():
    """A 100% renewable plant buys no grid power, so its LCOP cannot move with it."""
    vals = [
        IntegratedSystemController(IntegratedSystemConfig(
            steel_tpy=100_000, electricity_price_usd_per_mwh=ep, renewable_fraction=1.0,
        )).run()["economics"]["LCOP_steel_usd_per_t"]
        for ep in (20, 80, 150)
    ]
    assert vals[0] == pytest.approx(vals[-1], rel=1e-6)
