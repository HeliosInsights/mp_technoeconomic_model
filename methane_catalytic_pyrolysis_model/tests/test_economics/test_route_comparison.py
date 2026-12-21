"""
Like-for-like route comparison (analysis/route_comparison.py).

The comparison is only meaningful if (1) the MP route rebuilt from parts is
exactly the integrated model's LCOP, (2) the common block is shared by every DRI
route, and (3) each rebuilt route responds to its own inputs and nothing else.
"""
import pytest

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)
from methane_catalytic_pyrolysis_model.analysis.route_comparison import (
    compare_routes,
    RouteAssumptions,
)


@pytest.fixture(scope="module")
def base():
    return compare_routes(IntegratedSystemConfig(steel_tpy=1_200_000))


@pytest.mark.parametrize("overrides", [
    {},
    {"steel_tpy": 100_000},
    {"mp_heating_mode": "heated_solids"},
    {"renewable_fraction": 0.5},
    {"include_carbon_credit": True, "carbon_credit_usd_per_t": 38.0},
    {"ng_price_usd_per_gj": 7.4, "tes_oversize_factor": 2.0},
])
def test_mp_route_reconciles_to_the_model_lcop(overrides):
    out = compare_routes(IntegratedSystemConfig(**overrides))
    rec = out["reconciliation"]
    assert rec["rebuilt_mp_lcop"] == pytest.approx(rec["model_lcop_ex_credit"], rel=1e-9)


def test_dri_routes_share_one_common_block(base):
    common = base["common_total"]
    for key in ("gas_dri", "mp_dri", "electrolysis"):
        r = base["routes"][key]
        assert r["lcop"] == pytest.approx(common + r["reduction_total"], rel=1e-12)


def test_ore_price_moves_every_dri_route_equally():
    lo = compare_routes(IntegratedSystemConfig(steel_tpy=1_200_000, iron_ore_usd_per_t=150.0))
    hi = compare_routes(IntegratedSystemConfig(steel_tpy=1_200_000, iron_ore_usd_per_t=250.0))
    shifts = {k: hi["routes"][k]["lcop"] - lo["routes"][k]["lcop"] for k in ("gas_dri", "mp_dri", "electrolysis")}
    assert shifts["gas_dri"] == pytest.approx(shifts["mp_dri"], rel=1e-9)
    assert shifts["gas_dri"] == pytest.approx(shifts["electrolysis"], rel=1e-9)
    assert shifts["gas_dri"] > 0
    # ... so the MP premium over gas DRI does not depend on the ore price.
    prem = lambda o: o["routes"]["mp_dri"]["lcop"] - o["routes"]["gas_dri"]["lcop"]
    assert prem(lo) == pytest.approx(prem(hi), rel=1e-9)


def test_gas_price_hits_mp_harder_than_gas_dri(base):
    """MP needs ~15 GJ/t steel against ~10 for gas DRI: carbon leaves as graphite."""
    hi = compare_routes(IntegratedSystemConfig(steel_tpy=1_200_000, ng_price_usd_per_gj=12.5))
    d_mp = hi["routes"]["mp_dri"]["lcop"] - base["routes"]["mp_dri"]["lcop"]
    d_gas = hi["routes"]["gas_dri"]["lcop"] - base["routes"]["gas_dri"]["lcop"]
    d_elz = hi["routes"]["electrolysis"]["lcop"] - base["routes"]["electrolysis"]["lcop"]
    gj = base["basis"]["gas_gj_per_t_steel"]
    assert d_mp == pytest.approx(gj["mp_dri"], rel=1e-6)
    assert d_gas == pytest.approx(gj["gas_dri"], rel=1e-6)
    assert d_mp > d_gas
    assert d_elz == pytest.approx(0.0, abs=1e-9)


def test_electrolyser_capex_moves_only_electrolysis(base):
    cheap = compare_routes(
        IntegratedSystemConfig(steel_tpy=1_200_000),
        assumptions=RouteAssumptions(electrolyser_capex_aud_per_kw=2_000.0),
    )
    for key in ("gas_dri", "mp_dri"):
        assert cheap["routes"][key]["lcop"] == pytest.approx(base["routes"][key]["lcop"], rel=1e-12)
    assert cheap["routes"]["electrolysis"]["lcop"] < base["routes"]["electrolysis"]["lcop"]


def test_gas_dri_emits_its_reduction_gas(base):
    a = RouteAssumptions()
    g = base["routes"]["gas_dri"]
    gj = base["basis"]["gas_gj_per_t_steel"]["gas_dri"]
    assert a.ng_combustion_kg_co2_per_gj == pytest.approx(51.53)   # NGA 2026
    assert g["co2_breakdown"]["Reduction (process CO2)"] == pytest.approx(gj * a.ng_combustion_kg_co2_per_gj)
    # Upstream gas uses the site's NGA Scope 3 factor from the model config.
    up = IntegratedSystemConfig().ng_upstream_kg_co2e_per_gj
    assert up == pytest.approx(10.6)
    assert g["co2_breakdown"]["Upstream gas"] == pytest.approx(gj * up)
    # MP and electrolysis have no reduction CO2; their CO2 is lower than gas DRI's.
    for key in ("mp_dri", "electrolysis"):
        assert base["routes"][key]["co2_breakdown"]["Reduction (process CO2)"] == 0.0
        assert base["routes"][key]["co2_kg_per_t"] < g["co2_kg_per_t"]


def test_mp_co2_matches_the_model_cradle_to_gate(base):
    r = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=1_200_000)).run()
    assert base["routes"]["mp_dri"]["co2_kg_per_t"] == pytest.approx(
        r["emissions"]["cradle_to_gate_kg_co2_per_t_steel"], rel=1e-6
    )


def test_abatement_cost_definition(base):
    mp, gas = base["routes"]["mp_dri"], base["routes"]["gas_dri"]
    expected = (mp["lcop"] - gas["lcop"]) / ((gas["co2_kg_per_t"] - mp["co2_kg_per_t"]) / 1000)
    assert mp["abatement_vs_gas_dri"] == pytest.approx(expected, rel=1e-12)
    assert gas["abatement_vs_gas_dri"] is None


def test_mp_is_cheaper_than_electrolysis_on_the_same_site(base):
    assert base["routes"]["mp_dri"]["lcop"] < base["routes"]["electrolysis"]["lcop"]


def test_upstream_gas_is_inside_the_comparison_basis(base):
    for key in ("gas_dri", "mp_dri", "electrolysis"):
        r = base["routes"][key]
        assert r["co2_kg_per_t"] == pytest.approx(
            r["co2_kg_per_t_ex_upstream_gas"] + r["co2_breakdown"]["Upstream gas"], rel=1e-12
        )


def test_wa_factor_lowers_gas_route_emissions():
    sa = compare_routes(IntegratedSystemConfig(steel_tpy=1_200_000))
    wa = compare_routes(IntegratedSystemConfig(steel_tpy=1_200_000, ng_upstream_kg_co2e_per_gj=4.1))
    for key in ("gas_dri", "mp_dri"):
        assert wa["routes"][key]["co2_kg_per_t"] < sa["routes"][key]["co2_kg_per_t"]
    assert wa["routes"]["electrolysis"]["co2_kg_per_t"] == pytest.approx(
        sa["routes"]["electrolysis"]["co2_kg_per_t"], rel=1e-12)
