"""
How heat enters the methane-pyrolysis reactor — `mp_heating_mode`.

'induction' (default) follows Hazer's WO 2024/119237: the fluidised bed is heated
by induction through its conductive carbon, so the endotherm is an electrical
load and stored heat cannot reach it. 'heated_solids' follows Pathak & McFarland
(2024): a circulating inert solid is reheated outside the reactor, so TES can
serve the endotherm. These tests pin what each mode lets TES do and check that
the switch moves energy between routes without creating or losing any.
"""

import pytest

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)
from methane_catalytic_pyrolysis_model.integration.enhanced_analysis import (
    EB_TES,
    EB_MP,
    EB_DRI,
    split_process_heat,
    electric_process_heat_loads_kw,
)


def _run(**overrides):
    return IntegratedSystemController(IntegratedSystemConfig(**overrides)).run()


@pytest.fixture(scope="module")
def induction():
    return _run()


@pytest.fixture(scope="module")
def solids():
    return _run(mp_heating_mode="heated_solids")


def test_default_is_hazer_induction(induction):
    assert IntegratedSystemConfig().mp_heating_mode == "induction"
    assert induction["energy_flows"]["mp_heating_mode"] == "induction"


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError, match="mp_heating_mode"):
        _run(mp_heating_mode="plasma")


@pytest.mark.parametrize("eff", [0.0, -0.1, 1.2])
def test_impossible_induction_efficiency_is_rejected(eff):
    with pytest.raises(ValueError, match="induction_efficiency"):
        _run(mp_induction_efficiency=eff)


def test_tes_is_sized_without_the_endotherm_under_induction(induction, solids):
    """The endotherm leaves the TES sizing basis — and nothing else does."""
    ef_i, ef_s = induction["energy_flows"], solids["energy_flows"]
    assert ef_s["tes_process_heat_kw"] - ef_i["tes_process_heat_kw"] == pytest.approx(
        ef_s["hazer_thermal_kw"], rel=1e-9
    )
    assert ef_i["tes_capacity_mwh_th"] < ef_s["tes_capacity_mwh_th"]


def test_heated_solids_has_no_induction_load(solids):
    ef = solids["energy_flows"]
    assert ef["mp_induction_elec_kw"] == 0.0
    assert ef["process_heat_elec_kw"] == pytest.approx(ef["process_heat_resistive_elec_kw"])


def test_induction_draws_the_reactor_duty_at_coil_efficiency(induction):
    """Induction electricity x efficiency = the reactor's duty after its
    pro-rata share of heat recovery."""
    ef = induction["energy_flows"]
    hours = IntegratedSystemConfig().operating_hours
    split = split_process_heat(
        mp_heat_mwh_yr=ef["hazer_thermal_kw"] * hours / 1000,
        dri_heat_mwh_yr=ef["dri_net_heat_kw"] * hours / 1000,
        heat_recovered_mwh_yr=induction["pinch"]["recovery_kw"] * hours / 1000,
        mp_heating_mode="induction",
    )
    eff = IntegratedSystemConfig().mp_induction_efficiency
    assert ef["mp_induction_elec_mwh_yr"] * eff == pytest.approx(split["induction_heat"], rel=1e-9)
    assert ef["process_heat_elec_kw"] == pytest.approx(
        ef["mp_induction_elec_kw"] + ef["process_heat_resistive_elec_kw"], rel=1e-12
    )


def test_tes_never_delivers_more_than_the_dri_duty_under_induction(induction):
    ef = induction["energy_flows"]
    hours = IntegratedSystemConfig().operating_hours
    dri_onsite = split_process_heat(
        mp_heat_mwh_yr=ef["hazer_thermal_kw"] * hours / 1000,
        dri_heat_mwh_yr=ef["dri_net_heat_kw"] * hours / 1000,
        heat_recovered_mwh_yr=induction["pinch"]["recovery_kw"] * hours / 1000,
        mp_heating_mode="induction",
    )["dri_onsite"]
    assert ef["tes_heat_delivered_mwh_yr"] <= dri_onsite * (1 + 1e-9)


def test_no_tes_heat_reaches_the_reactor_under_induction(induction, solids):
    def tes_to_mp(result):
        return sum(
            link["value_mwh_yr"] for link in result["energy_balance"]["links"]
            if link["source"] == EB_TES and link["target"] == EB_MP
        )
    assert tes_to_mp(induction) == 0.0
    assert tes_to_mp(solids) > 0.0


def test_reactor_receives_the_same_heat_in_both_modes(induction, solids):
    """The switch changes the ROUTE heat takes to the reactor, not how much the
    reactor needs."""
    def heat_into(result, node):
        return sum(
            link["value_mwh_yr"] for link in result["energy_balance"]["links"]
            if link["target"] == node and "heat" in link["label"].lower()
        )
    for node in (EB_MP, EB_DRI):
        assert heat_into(induction, node) == pytest.approx(heat_into(solids, node), rel=1e-6)


def test_induction_loss_scales_with_efficiency():
    lossless = _run(mp_induction_efficiency=1.0)
    lossy = _run(mp_induction_efficiency=0.6)
    assert lossless["energy_balance"]["induction_loss_mwh_yr"] == pytest.approx(0.0, abs=1e-6)
    assert lossy["energy_flows"]["mp_induction_elec_kw"] == pytest.approx(
        lossless["energy_flows"]["mp_induction_elec_kw"] / 0.6, rel=1e-9
    )


def test_mp_carries_its_induction_load_in_lcoh(induction):
    """Under induction the reactor pays for all of its induction electricity and
    none of the resistive top-up, which serves only the DRI."""
    ec, ef = induction["economics"], induction["energy_flows"]
    assert ec["mp_process_heat_elec_mwh_yr"] == pytest.approx(
        ef["mp_induction_elec_mwh_yr"], rel=1e-9
    )


def test_split_never_changes_the_total():
    for mode in ("induction", "heated_solids"):
        s = split_process_heat(
            mp_heat_mwh_yr=40.0, dri_heat_mwh_yr=100.0,
            heat_recovered_mwh_yr=14.0, mp_heating_mode=mode,
        )
        assert s["tes_servable"] + s["induction_heat"] == pytest.approx(126.0)
        assert s["mp_onsite"] + s["dri_onsite"] == pytest.approx(126.0)


def test_loads_helper_without_tes_is_all_electric():
    loads = electric_process_heat_loads_kw(
        mp_heat_mwh_yr=80.0, dri_heat_mwh_yr=160.0, heat_recovered_mwh_yr=0.0,
        tes_capacity_mwh_th=0.0, operating_hours=8.0,
        mp_heating_mode="induction", induction_efficiency=0.8,
    )
    assert loads["induction_kw"] == pytest.approx(80.0 / 0.8 * 1000 / 8)
    assert loads["resistive_kw"] == pytest.approx(160.0 * 1000 / 8)


# ── Emissions avoided per product (page 6 pass-through table) ──────────────────

def _goods_co2(result):
    gi = result["goods_impact"]
    return gi, {g["name"]: g for g in gi["goods"]}


def test_goods_co2_matches_the_headline_reduction(induction):
    """Per-product CO₂ avoided uses the same basis as the headline
    `emission_reduction_tpy` (cradle-to-gate vs worldsteel BF-BOF), so the
    per-tonne figures must agree exactly."""
    gi, goods = _goods_co2(induction)
    em, steel = induction["emissions"], induction["config"]["steel_tpy"]
    assert gi["co2_avoided_kg_per_t_steel"] == pytest.approx(
        em["emission_reduction_tpy"] * 1000 / steel, rel=1e-9
    )
    for g in goods.values():
        assert g["co2_avoided_t"] == pytest.approx(
            g["steel_tonnes"] * gi["co2_avoided_kg_per_t_steel"] / 1000, rel=1e-12
        )
        assert g["co2_bfbof_t"] - g["co2_model_t"] == pytest.approx(g["co2_avoided_t"], rel=1e-9)


@pytest.mark.parametrize("overrides", [
    {"renewable_fraction": 0.0},
    {"renewable_fraction": 1.0},
    {"grid_emissions_kg_co2_per_mwh": 700.0},
    {"mp_heating_mode": "heated_solids"},
    {"pellet_upstream_co2_kg_per_t_steel": 0.0},
    {"bfbof_co2_kg_per_t_steel": 2650.0},
])
def test_goods_co2_follows_the_parameters(induction, overrides):
    base_gi, _ = _goods_co2(induction)
    gi, _ = _goods_co2(_run(**overrides))
    em = _run(**overrides)["emissions"]
    assert gi["model_kg_co2_per_t_steel"] == pytest.approx(
        em["cradle_to_gate_kg_co2_per_t_steel"], rel=1e-9
    )
    assert gi["co2_avoided_kg_per_t_steel"] != pytest.approx(
        base_gi["co2_avoided_kg_per_t_steel"], rel=1e-6
    )


def test_more_grid_means_less_co2_avoided():
    clean = _goods_co2(_run(renewable_fraction=1.0))[0]["co2_avoided_kg_per_t_steel"]
    dirty = _goods_co2(_run(renewable_fraction=0.0))[0]["co2_avoided_kg_per_t_steel"]
    assert clean > dirty


def test_bfbof_baseline_is_worldsteel_2025():
    """worldsteel Sustainability Indicators 2026, p. 5: BF-BOF CO2 intensity
    2.38 t/t crude steel (2025 data)."""
    assert IntegratedSystemConfig().bfbof_co2_kg_per_t_steel == 2380.0


def test_reduction_is_on_cradle_to_gate(induction):
    em, steel = induction["emissions"], induction["config"]["steel_tpy"]
    assert em["emission_reduction_tpy"] == pytest.approx(
        (2380.0 - em["cradle_to_gate_kg_co2_per_t_steel"]) * steel / 1000, rel=1e-9
    )


def test_dri_eaf_benchmark_is_worldsteel_2025():
    """worldsteel Sustainability Indicators 2026, p. 5: DRI-EAF CO2 intensity
    1.47 t/t crude steel (2025 data)."""
    assert IntegratedSystemConfig().dri_eaf_co2_kg_per_t_steel == 1470.0


def test_co2_avoided_vs_dri_eaf_uses_the_same_model_figure(induction):
    gi, goods = _goods_co2(induction)
    em = induction["emissions"]
    assert gi["co2_avoided_vs_dri_eaf_kg_per_t_steel"] == pytest.approx(
        1470.0 - em["cradle_to_gate_kg_co2_per_t_steel"], rel=1e-9
    )
    # Same model figure on both benchmarks: the gap between the two savings is
    # exactly the gap between the two benchmarks.
    assert (gi["co2_avoided_kg_per_t_steel"] - gi["co2_avoided_vs_dri_eaf_kg_per_t_steel"]
            ) == pytest.approx(2380.0 - 1470.0, rel=1e-9)
    for g in goods.values():
        assert g["co2_avoided_vs_dri_eaf_t"] == pytest.approx(
            g["steel_tonnes"] * gi["co2_avoided_vs_dri_eaf_kg_per_t_steel"] / 1000, rel=1e-12
        )


def test_dri_eaf_benchmark_does_not_touch_carbon_credits():
    base = _run(include_carbon_credit=True)
    moved = _run(include_carbon_credit=True, dri_eaf_co2_kg_per_t_steel=1000.0)
    assert moved["economics"]["lcop_green_usd_per_t"] == pytest.approx(
        base["economics"]["lcop_green_usd_per_t"], rel=1e-12
    )
    assert moved["emissions"]["emission_reduction_tpy"] == pytest.approx(
        base["emissions"]["emission_reduction_tpy"], rel=1e-12
    )


def test_dirty_grid_without_renewables_loses_to_dri_eaf():
    """The route is electricity-intensive. With no renewables on a coal-heavy
    grid it emits more than the DRI-EAF average — the dashboard must be able to
    show a negative saving, not clip it. Crossover is ~950 kg/MWh since the
    2026-12-21 DRI heat fix (was ~620); 1,200 is brown-coal territory."""
    gi = _run(renewable_fraction=0.0, grid_emissions_kg_co2_per_mwh=1_200.0)["goods_impact"]
    assert gi["co2_avoided_vs_dri_eaf_kg_per_t_steel"] < 0



def test_cradle_to_gate_includes_upstream_gas(induction):
    em = induction["emissions"]
    assert em["cradle_to_gate_kg_co2_per_t_steel"] == pytest.approx(
        em["emissions_intensity_kg_co2_per_t_steel"]
        + em["pellet_upstream_kg_co2_per_t_steel"]
        + em["ng_upstream_kg_co2_per_t_steel"], rel=1e-9
    )
    assert em["ng_upstream_kg_co2_per_t_steel"] > 0
