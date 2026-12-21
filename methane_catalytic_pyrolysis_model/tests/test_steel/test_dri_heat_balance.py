"""
DRI shaft heat balance (fixed 2026-12-21).

The old balance added feed preheat + product sensible heat at reactor
temperature + reaction heat, counting the same sensible heat twice, and used
liquid-water heat capacity for steam. It gave ~1.17 MWh/t steel at 1.2 Mt;
Vogl et al. (2018) imply ~0.4 MWh/t for ore + H2 heating and the shaft
(3.48 total - 2/3 electrolyser - 0.753 EAF).
"""
import pytest

from methane_catalytic_pyrolysis_model.steel.dri import DRIReactor, DRIConfiguration
from methane_catalytic_pyrolysis_model.constants.physical import CP_H2, CP_STEAM, CP_IRON
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController, IntegratedSystemConfig,
)


def _hb(**cfg):
    reactor = DRIReactor(DRIConfiguration(**cfg))
    flows = reactor.calculate_stoichiometry(100_000)
    return reactor, flows, reactor.calculate_heat_balance(flows)


def test_preheat_is_reported_but_not_added():
    _, _, hb = _hb()
    assert hb["net_heat_kW"] == pytest.approx(hb["reaction_heat_kW"] + hb["product_heat_kW"], rel=1e-12)


def test_top_gas_leaves_at_top_gas_temperature_with_steam_and_excess_h2():
    reactor, flows, hb = _hb()
    dT_top = reactor.config.top_gas_temperature_C - 25.0
    dT_dri = reactor.config.temperature_C - 25.0
    excess = flows["h2_kg_s"] * (1 - 1 / reactor.config.lambda_h2)
    expected = (flows["dri_kg_s"] * CP_IRON * dT_dri
                + flows["h2o_kg_s"] * CP_STEAM * dT_top
                + excess * CP_H2 * dT_top) / 1000
    assert hb["product_heat_kW"] == pytest.approx(expected, rel=1e-9)


def test_hotter_top_gas_needs_more_heat():
    _, _, cool = _hb(top_gas_temperature_C=350.0)
    _, _, hot = _hb(top_gas_temperature_C=550.0)
    assert hot["net_heat_kW"] > cool["net_heat_kW"]


def test_shaft_heat_per_tonne_is_in_the_literature_range():
    r = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=1_200_000)).run()
    ef = r["energy_flows"]
    mwh_per_t = ef["dri_net_heat_kw"] * 8_000 / 1000 / 1_200_000
    assert 0.3 < mwh_per_t < 0.7, f"DRI net heat {mwh_per_t:.2f} MWh/t outside 0.3-0.7"
