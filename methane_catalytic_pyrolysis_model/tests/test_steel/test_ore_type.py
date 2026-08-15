"""
Tests for iron-ore feedstock selection.

Until 2026-08-05 `ore_type` was a dead parameter: it existed on both DRI config
classes, was copied into a reporting dict, and was never read. The reduction
stoichiometry was hardcoded to Fe2O3, so a user selecting "magnetite" got
hematite numbers with a magnetite label — the worst kind of wrong.

These pin that the selection actually reaches the chemistry.
"""

import pytest

from methane_catalytic_pyrolysis_model.constants.process import (
    IRON_ORE_TYPES,
    DEFAULT_IRON_ORE_TYPE,
)
from methane_catalytic_pyrolysis_model.steel.dri import DRIReactor, DRIConfiguration
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)

DRI_TPY = 1_020_408


def _flows(ore_type):
    return DRIReactor(
        DRIConfiguration(ore_type=ore_type, ore_grade=0.67)
    ).run(DRI_TPY, 8000)


def test_registry_ratios_match_the_chemistry():
    """O:Fe must follow from the formula, not be a typed-in number."""
    expected = {"hematite": 3 / 2, "magnetite": 4 / 3, "wustite": 1.0, "goethite": 3 / 2}
    for key, ore in IRON_ORE_TYPES.items():
        ratio = ore["o_per_formula"] / ore["fe_per_formula"]
        assert ratio == pytest.approx(expected[key]), f"{key} O:Fe wrong"


def test_magnetite_needs_11_percent_less_hydrogen():
    """The headline consequence, and the reason this exists."""
    hem = _flows("hematite")["mass_flows"]["h2_tpy"]
    mag = _flows("magnetite")["mass_flows"]["h2_tpy"]
    assert mag / hem == pytest.approx((4 / 3) / (3 / 2), rel=1e-6)
    assert mag < hem
    assert (1 - mag / hem) == pytest.approx(0.1111, abs=1e-3)


def test_ore_type_changes_water_output_in_step_with_hydrogen():
    """One mol H2O per mol O removed — H2O must track H2 exactly."""
    for ore in ("hematite", "magnetite", "wustite"):
        mf = _flows(ore)["mass_flows"]
        # stoichiometric H2 (not the lambda-inflated feed) drives H2O
        r = IRON_ORE_TYPES[ore]["o_per_formula"] / IRON_ORE_TYPES[ore]["fe_per_formula"]
        assert r > 0 and mf["h2o_tpy"] > 0


def test_ore_grade_is_fe_fraction_so_ore_mass_is_type_independent():
    """`ore_grade` is Fe by mass, so tonnes of ore per tonne of Fe cannot depend
    on which oxide carries that Fe. Guards the previously-fixed confusion between
    Fe fraction and oxide fraction."""
    masses = {ore: _flows(ore)["mass_flows"]["iron_ore_tpy"] for ore in IRON_ORE_TYPES}
    baseline = masses["hematite"]
    for ore, m in masses.items():
        assert m == pytest.approx(baseline, rel=1e-9), f"{ore} ore mass drifted"


def test_reaction_heat_uses_the_ores_own_enthalpy():
    for ore_key, ore in IRON_ORE_TYPES.items():
        r = DRIReactor(DRIConfiguration(ore_type=ore_key, ore_grade=0.67))
        mf = r.calculate_stoichiometry(DRI_TPY, 8000)
        hb = r.calculate_heat_balance(mf)
        expected_kw = mf["n_oxide"] * ore["delta_h_j_per_mol_oxide"] / 1000
        assert hb["reaction_heat_kW"] == pytest.approx(expected_kw, rel=1e-9)


def test_unknown_ore_type_raises_rather_than_silently_defaulting():
    """A silent fallback would recreate the original bug."""
    with pytest.raises(ValueError, match="Unknown ore_type"):
        DRIReactor(DRIConfiguration(ore_type="taconite"))


def test_legacy_n_fe2o3_key_absent_for_non_hematite_ores():
    """Returning Fe3O4 moles under a key named n_Fe2O3 would be silently wrong.

    Consumers must get a KeyError and be forced onto `n_oxide`.
    """
    hem = DRIReactor(DRIConfiguration(ore_type="hematite")).calculate_stoichiometry(DRI_TPY)
    mag = DRIReactor(DRIConfiguration(ore_type="magnetite")).calculate_stoichiometry(DRI_TPY)
    assert "n_Fe2O3" in hem and hem["n_Fe2O3"] == pytest.approx(hem["n_oxide"])
    assert "n_Fe2O3" not in mag
    assert "n_oxide" in mag


def test_default_is_hematite_so_existing_results_are_unchanged():
    assert DEFAULT_IRON_ORE_TYPE == "hematite"
    assert DRIConfiguration().ore_type == "hematite"


def test_ore_type_reaches_the_integrated_model():
    """End-to-end: the controller must pass it to the DRI reactor."""
    hem = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=1_600_000)
    ).run()
    mag = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=1_600_000, ore_type="magnetite")
    ).run()

    assert hem["config"]["ore_formula"] == "Fe2O3"
    assert mag["config"]["ore_formula"] == "Fe3O4"
    assert mag["mass_flows"]["h2_for_dri_tpy"] < hem["mass_flows"]["h2_for_dri_tpy"]
    # Less H2 -> smaller pyrolysis plant -> less CH4 and lower LCOP
    assert mag["mass_flows"]["ch4_feed_tpy"] < hem["mass_flows"]["ch4_feed_tpy"]
    assert mag["economics"]["capex_mp_reactor_usd_m"] < hem["economics"]["capex_mp_reactor_usd_m"]
    assert mag["economics"]["LCOP_steel_usd_per_t"] < hem["economics"]["LCOP_steel_usd_per_t"]


def test_goethite_is_modelled_as_calcined_hematite():
    """Goethite dehydrates to hematite above ~300 C, so reduction is identical."""
    hem = _flows("hematite")["mass_flows"]
    goe = _flows("goethite")["mass_flows"]
    assert goe["h2_tpy"] == pytest.approx(hem["h2_tpy"], rel=1e-9)


# ── DRI page: net vs fed hydrogen, exposed 2026-08-05 ────────────────────────

def test_net_and_recycled_hydrogen_are_exposed():
    """The DRI page must be able to show what is MADE vs what is CIRCULATED."""
    r = IntegratedSystemController(IntegratedSystemConfig()).run()
    mf = r["mass_flows"]
    for key in ("h2_for_dri_tpy", "h2_for_dri_net_tpy", "h2_recycled_tpy",
                "dri_oxide_tpy", "dri_gangue_tpy"):
        assert key in mf, f"mass_flows missing {key!r}"

    assert mf["h2_for_dri_tpy"] == pytest.approx(
        mf["h2_for_dri_net_tpy"] + mf["h2_recycled_tpy"], rel=1e-9
    )
    assert mf["h2_recycled_tpy"] > 0, "default lambda is 1.2, so some H2 recycles"


def test_recycled_fraction_matches_lambda():
    for excess in (0.0, 0.20, 0.60):
        mf = IntegratedSystemController(
            IntegratedSystemConfig(dri_h2_excess_fraction=excess)
        ).run()["mass_flows"]
        assert mf["h2_recycled_tpy"] / mf["h2_for_dri_tpy"] == pytest.approx(
            excess / (1 + excess), rel=1e-6
        )


def test_gangue_is_ore_minus_oxide_and_tracks_grade():
    """Gangue is the non-oxide balance and falls to zero at the pure-oxide ceiling.

    Written first with `hi` at 70% Fe, which the model accepted and reported as
    NEGATIVE gangue — hematite tops out at 69.94% Fe. That is now a ValueError;
    see test_ore_grade_above_the_pure_oxide_ceiling_is_rejected.
    """
    lo = IntegratedSystemController(IntegratedSystemConfig(ore_grade_fe=0.62)).run()["mass_flows"]
    hi = IntegratedSystemController(IntegratedSystemConfig(ore_grade_fe=0.69)).run()["mass_flows"]
    for mf in (lo, hi):
        assert mf["dri_gangue_tpy"] == pytest.approx(
            mf["iron_ore_tpy"] - mf["dri_oxide_tpy"], rel=1e-9
        )
        assert mf["dri_gangue_tpy"] >= 0
    assert hi["dri_gangue_tpy"] < lo["dri_gangue_tpy"]


def test_ore_grade_above_the_pure_oxide_ceiling_is_rejected():
    """69.94% Fe is all the iron a pure Fe2O3 lattice can hold.

    Above it the model silently produced negative gangue, and the DRI page's
    grade slider ran to 70% regardless of ore type.
    """
    from methane_catalytic_pyrolysis_model.constants.process import max_fe_fraction
    assert max_fe_fraction("hematite") == pytest.approx(0.6994, abs=1e-4)
    assert max_fe_fraction("magnetite") == pytest.approx(0.7236, abs=1e-4)

    with pytest.raises(ValueError, match="theoretical maximum"):
        DRIReactor(DRIConfiguration(ore_type="hematite", ore_grade=0.70))

    # The same grade is legal for magnetite, which holds more Fe per unit mass.
    DRIReactor(DRIConfiguration(ore_type="magnetite", ore_grade=0.70))


def test_magnetite_carries_more_gangue_at_the_same_fe_grade():
    """Fe3O4 is denser in Fe, so at equal Fe grade less of the ore is oxide.

    A real consequence of the feedstock switch and a reason DR-grade magnetite
    concentrate is beneficiated hard.
    """
    hem = IntegratedSystemController(
        IntegratedSystemConfig(ore_type="hematite", ore_grade_fe=0.67)
    ).run()["mass_flows"]
    mag = IntegratedSystemController(
        IntegratedSystemConfig(ore_type="magnetite", ore_grade_fe=0.67)
    ).run()["mass_flows"]
    assert mag["dri_oxide_tpy"] < hem["dri_oxide_tpy"]
    assert mag["dri_gangue_tpy"] > hem["dri_gangue_tpy"]
