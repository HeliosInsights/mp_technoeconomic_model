"""
Element balances for the pyrolysis plant, stand-alone and inside the
integrated controller.

Two errors found 2026-10-21 (supervisor review, item 1):

- Hydrogen did not close. CH4 converted and graphite were computed from the
  NET H2 product, but the PSA then "lost" a further 1/recovery − 1 (11 % at
  90 % recovery) as tail gas — hydrogen with no methane behind it. The reactor
  has to make the gross H2, so CH4 converted and graphite scale with it.
- Carbon did not close in the integrated model. CH4 was costed on the
  controller's 8,000 h while graphite came from the plant's own
  `plant_availability` (0.90 → 7,884 h).
"""

import pytest

from methane_catalytic_pyrolysis_model.constants.physical import MW_C, MW_CH4, MW_H2
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemConfig,
    IntegratedSystemController,
)
from methane_catalytic_pyrolysis_model.plant.mp_catalyst_plant import (
    MP_catalyst_Plant,
    MethanePyrolysisPlantConfig,
)

H_PER_CH4 = 2 * MW_H2 / MW_CH4    # kg H (as H2) per kg CH4
C_PER_CH4 = MW_C / MW_CH4


@pytest.mark.parametrize("reactor_type", ["CC-MPR", "FBR"])
@pytest.mark.parametrize("psa_recovery", [0.85, 0.90, 1.0])
def test_standalone_hydrogen_and_carbon_close(reactor_type, psa_recovery):
    plant = MP_catalyst_Plant(MethanePyrolysisPlantConfig(
        reactor_type=reactor_type, psa_h2_recovery=psa_recovery))
    mb = plant.run_complete_analysis()['mass_balance']

    h_in = mb['ch4_feed_kg_h'] * H_PER_CH4
    h_out = mb['h2_product_kg_h'] + mb['h2_lost_psa_kg_h'] + mb['ch4_purged_kg_h'] * H_PER_CH4
    c_in = mb['ch4_feed_kg_h'] * C_PER_CH4
    c_out = mb['graphite_product_kg_h'] + mb['ch4_purged_kg_h'] * C_PER_CH4

    assert h_out == pytest.approx(h_in, rel=1e-9)
    assert c_out == pytest.approx(c_in, rel=1e-9)


def test_psa_losses_are_paid_for_in_methane():
    lossless = MP_catalyst_Plant(MethanePyrolysisPlantConfig(psa_h2_recovery=1.0))
    lossy = MP_catalyst_Plant(MethanePyrolysisPlantConfig(psa_h2_recovery=0.90))
    a = lossless.run_complete_analysis()['mass_balance']
    b = lossy.run_complete_analysis()['mass_balance']
    assert b['ch4_consumed_kg_h'] == pytest.approx(a['ch4_consumed_kg_h'] / 0.90, rel=1e-9)
    assert b['graphite_product_kg_h'] == pytest.approx(a['graphite_product_kg_h'] / 0.90, rel=1e-9)


@pytest.mark.parametrize("steel_tpy", [100_000, 1_600_000])
def test_integrated_carbon_closes_on_one_hours_basis(steel_tpy):
    r = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=steel_tpy)).run()
    mf = r['mass_flows']
    c_in = mf['ch4_feed_tpy'] * C_PER_CH4
    c_out = mf['graphite_total_tpy'] + mf['ch4_purged_tpy'] * C_PER_CH4
    assert c_out == pytest.approx(c_in, rel=1e-9)


def test_integrated_plant_runs_the_controllers_hours():
    cfg = IntegratedSystemConfig()
    r = IntegratedSystemController(cfg).run()
    mf = r['mass_flows']
    # Net H2 the plant delivers over the year is exactly what the shaft is fed.
    assert mf['h2_production_kg_per_h'] * cfg.operating_hours / 1000 == pytest.approx(
        mf['h2_for_dri_tpy'], rel=1e-9)


def test_one_pyrolysis_heat_duty_everywhere():
    """TES sizing, the electrified heat load and the energy balance must all use
    the plant's net duty. Until 2026-10-21 the heat load used ΔH(298 K) on all
    feed CH4 while TES used the plant energy balance."""
    r = IntegratedSystemController(IntegratedSystemConfig()).run()
    ef = r['energy_flows']
    assert ef['methane_pyrolysis_endotherm_kw'] == pytest.approx(ef['hazer_thermal_kw'], rel=1e-12)
