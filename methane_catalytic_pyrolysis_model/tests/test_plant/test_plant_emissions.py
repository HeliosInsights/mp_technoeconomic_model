"""
Tests for the stand-alone plant's Scope 1 emissions.

Until 2026-10-21 Scope 1 counted only catalyst-reduction CO2. The energy balance
burns the whole tail gas (purged unreacted CH4 + PSA H2 slip) for reactor heat,
but the CO2 from the purged CH4 was never booked — the heat was credited, the
emissions were not. Worth 0.10 kg CO2/kg H2 for CC-MPR and 0.46 for FBR.

These pin Scope 1 to a carbon balance: every kg of purged CH4 that is burned
leaves as MW_CO2 / MW_CH4 kg of CO2.
"""

import pytest

from methane_catalytic_pyrolysis_model.constants.physical import MW_CH4, MW_CO2
from methane_catalytic_pyrolysis_model.plant.mp_catalyst_plant import (
    MP_catalyst_Plant,
    MethanePyrolysisPlantConfig,
)


def _run(**overrides):
    plant = MP_catalyst_Plant(MethanePyrolysisPlantConfig(**overrides))
    return plant.run_complete_analysis()


@pytest.mark.parametrize("reactor_type", ["CC-MPR", "FBR"])
def test_scope_1_books_co2_from_burning_purged_ch4(reactor_type):
    r = _run(reactor_type=reactor_type)
    mb, em = r['mass_balance'], r['emissions']
    h2_kg_yr = mb['h2_annual_tonnes'] * 1000
    tail_gas_co2 = mb['ch4_purged_kg_h'] * mb['operating_hours_per_year'] * MW_CO2 / MW_CH4
    expected = (mb['catalyst_reduction_co2_kg_yr'] + tail_gas_co2) / h2_kg_yr

    assert mb['ch4_purged_kg_h'] > 0
    assert em['scope_1_kg_co2_per_kg_h2'] == pytest.approx(expected, rel=1e-9)


def test_tail_gas_heat_and_its_co2_come_from_the_same_purge():
    """The heat credited in the energy balance must carry its emissions."""
    r = _run()
    assert r['energy_balance']['tail_gas_heat_available_mw'] > 0
    assert r['emissions']['scope_1_kg_co2_per_kg_h2'] > 0


def test_lower_conversion_means_more_purge_and_more_scope_1():
    cc = _run(reactor_type='CC-MPR')
    fbr = _run(reactor_type='FBR')
    assert fbr['mass_balance']['conversion_overall'] < cc['mass_balance']['conversion_overall']
    assert fbr['emissions']['scope_1_kg_co2_per_kg_h2'] > cc['emissions']['scope_1_kg_co2_per_kg_h2']


def test_no_purge_means_no_tail_gas_co2():
    # With every kg of CH4 converted there is nothing to purge or burn.
    r = _run(use_reactor_physics=False, single_pass_conversion=1.0, overall_conversion=1.0)
    mb, em = r['mass_balance'], r['emissions']
    h2_kg_yr = mb['h2_annual_tonnes'] * 1000
    assert mb['ch4_purged_kg_h'] == pytest.approx(0.0, abs=1e-9)
    assert em['scope_1_kg_co2_per_kg_h2'] == pytest.approx(
        mb['catalyst_reduction_co2_kg_yr'] / h2_kg_yr, abs=1e-12
    )
