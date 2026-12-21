"""
Wiring tests for the TES page.

Reviewed 2026-08-05. Same defect family as the EAF and Scenario Explorer pages:
the LCOP sensitivity chart re-ran the model per point but omitted
`tes_oversize_factor` — a slider on that very page, worth up to $167/t — so the
chart could contradict the KPIs directly above it.

The sizing table also showed `duty x hours` as the capacity derivation, which does
not reproduce the number in the row beneath it: the model also multiplies by
renewable_fraction and the oversize factor.
"""

from pathlib import Path

import pytest

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)

PAGE = (Path(__file__).resolve().parents[3] / "app" / "pages"
        / "4_Thermal_Energy_Storage_(TES).py")
SRC = PAGE.read_text()


def test_sensitivity_chart_inherits_the_oversize_slider():
    block = SRC[SRC.index("for (label, tc), col in zip"):SRC.index("fig_sens.add_hline")]
    for param in ("steel_tpy", "tes_storage_hours", "capex_tes_usd_per_kwh_th",
                  "renewable_fraction", "tes_oversize_factor", "ore_type"):
        assert param in block, f"sensitivity runs omit {param!r}"


def test_oversize_materially_moves_lcop():
    """Justifies the test above — if it were inert, omitting it would not matter."""
    lo = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=100_000, tes_oversize_factor=1.0)
    ).run()["economics"]["LCOP_steel_usd_per_t"]
    hi = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=100_000, tes_oversize_factor=6.0)
    ).run()["economics"]["LCOP_steel_usd_per_t"]
    # Threshold lowered 100 → 30 on 2026-12-21: the DRI heat fix cut the store
    # ~3x, so oversizing it moves LCOP less (≈ A$67/t at 6x). Still material.
    assert hi - lo > 30, f"expected a material swing, got ${hi - lo:.0f}/t"


def test_page_uses_the_shared_scale_slider():
    assert "steel_scale_slider" in SRC
    assert "options=[50, 100, 200, 500]" not in SRC


def test_bfbof_line_comes_from_the_constant():
    assert "PRICE_BFBOF_STEEL_USD_PER_TONNE" in SRC
    assert "y=450" not in SRC


def test_tes_capacity_includes_renewable_fraction_and_oversize():
    """The sizing chain the page's table must reproduce."""
    for re_frac in (0.5, 0.8, 1.0):
        for ov in (1.0, 2.0):
            r = IntegratedSystemController(IntegratedSystemConfig(
                steel_tpy=100_000, tes_storage_hours=12,
                renewable_fraction=re_frac, tes_oversize_factor=ov,
            )).run()["energy_flows"]
            expected = r["tes_process_heat_kw"] / 1000 * 12 * re_frac * ov
            assert r["tes_capacity_mwh_th"] == pytest.approx(expected, rel=1e-6)


def test_sizing_table_shows_the_renewable_fraction_step():
    """Duty x hours alone does not give the capacity — the table said it did."""
    table = SRC[SRC.index("| Component | Heat duty |"):SRC.index("**CAPEX:**")]
    assert "Renewable fraction" in table
    assert "Oversize factor" in table


def test_pinch_caption_is_rendered_not_asserted():
    """The old caption described an H2 preheat stream that does not exist.

    H2 leaves the pyrolysis reactor at ~950 C, so preheating it would double-count
    internal reactor heat. It was removed from the stream set deliberately.
    """
    assert "_hot_txt" in SRC and "_cold_txt" in SRC
    assert "H₂ preheat (25→900 °C)" not in SRC

    p = IntegratedSystemController(IntegratedSystemConfig()).run()["pinch"]
    names = {s["name"] for s in p["hot_streams"] + p["cold_streams"]}
    assert not any("H2 Preheat" in n or "H₂ preheat" in n for n in names)
    assert {"DRI Top-gas", "EAF Off-gas", "Ore Pre-conditioning", "CH4 Preheat"} == names


def test_tpv_electricity_appears_only_once_heat_sink_saturates():
    """Dispatch is sink-limited: heat first at ~90%, then TPV at ~35%.

    The saturation point sits at ~3.0× at base config (2.999× since the
    2026-10-21 graphite-thermo fix raised the MP duty), so `below` is taken
    well clear of it rather than on it.
    """
    below = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=100_000, tes_oversize_factor=2.5)
    ).run()["energy_flows"]
    above = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=100_000, tes_oversize_factor=4.0)
    ).run()["energy_flows"]

    assert below["tes_elec_delivered_mwh_yr"] == pytest.approx(0.0, abs=1e-6)
    assert above["tes_elec_delivered_mwh_yr"] > 0
    # Heat delivery is capped by the sink, not by capacity, once saturated.
    assert above["tes_heat_delivered_mwh_yr"] == pytest.approx(
        above["onsite_heat_demand_mwh_yr"], rel=1e-6
    )
