"""
Tests for the renewable + storage sizing LP.

These pin the *physics and economics* of the formulation, not particular
capacities — capacities depend on cost placeholders and synthetic traces, both of
which are meant to be replaced. What must not change is that energy balances,
storage conserves, and the optimiser responds in the right direction.

Runtime note: these use short horizons (a few weeks) so the suite stays fast. A
full 8760-hour year takes ~3 min at hourly resolution.
"""

import numpy as np
import pytest

from methane_catalytic_pyrolysis_model.optimization.re_sizing import (
    SizingConfig,
    size_energy_block,
    crf,
    ETA_RESISTIVE,
    ETA_TES_DISCHARGE,
)
from methane_catalytic_pyrolysis_model.optimization import synthetic_resource as sr

HOURS = 24 * 21          # three weeks — enough for multi-day lulls, fast to solve


def _cfg(**overrides) -> SizingConfig:
    sol = sr.solar_cf(HOURS, annual_cf=0.28, seed=3)
    wnd = sr.wind_cf(HOURS, annual_cf=0.42, seed=4)
    base = dict(
        elec_load_mw=sr.flat_load(HOURS, 41.0),
        heat_load_mw=sr.flat_load(HOURS, 122.0),
        eaf_load_mw=sr.batch_load(HOURS, 1263.0),
        solar_cf=sol,
        wind_cf=wnd,
    )
    base.update(overrides)
    return SizingConfig(**base)


@pytest.fixture(scope="module")
def result():
    return size_energy_block(_cfg())


def test_solves_and_serves_all_load(result):
    assert "Optimal" in result.status
    assert result.unserved_mwh == pytest.approx(0.0, abs=1e-6)
    assert result.annualised_cost_usd_m > 0


def test_electricity_balances_every_hour(result):
    d = result.dispatch
    cfg = _cfg()
    lhs = d["g_sol"] + d["g_wind"] + d["b_dis"] + d["imp"]
    rhs = (cfg.elec_load_mw + d["d_eaf"] + d["b_ch"] + d["h_res"] + d["q_ch"] + d["exp"])
    assert np.max(np.abs(lhs - rhs)) < 1e-6


def test_heat_balances_every_hour(result):
    d = result.dispatch
    cfg = _cfg()
    supplied = d["h_res"] * ETA_RESISTIVE + d["q_dis"] + d["u"]
    assert np.max(np.abs(supplied - cfg.heat_load_mw)) < 1e-6


def test_storage_conserves_and_closes_the_cycle(result):
    """SOC must follow its own dynamics, and the horizon must close on itself.

    Cyclic closure is what stops the LP conjuring free energy by starting the
    store full and ending it empty.
    """
    d = result.dispatch
    soc = d["s_tes"]

    # Replay the dynamics from the wrapped final state.
    prev = soc[-1]
    for t in range(len(soc)):
        prev = prev * (1 - 0.001) + d["q_ch"][t] - d["q_dis"][t] / ETA_TES_DISCHARGE
        assert prev == pytest.approx(soc[t], abs=1e-5), f"SOC diverges at step {t}"

    # No net energy drawn across the horizon.
    net = d["q_ch"].sum() - d["q_dis"].sum() / ETA_TES_DISCHARGE
    losses = (soc * 0.001).sum()
    assert net == pytest.approx(losses, abs=1e-4 * max(soc.max(), 1.0))


def test_no_generation_above_availability(result):
    cfg = _cfg()
    d = result.dispatch
    assert np.all(d["g_sol"] <= cfg.solar_cf * result.capacity_mw["solar"] + 1e-6)
    assert np.all(d["g_wind"] <= cfg.wind_cf * result.capacity_mw["wind"] + 1e-6)


def test_capacities_bound_their_flows(result):
    d, c, s = result.dispatch, result.capacity_mw, result.storage_mwh
    assert np.all(d["s_tes"] <= s["tes"] + 1e-6)
    assert np.all(d["q_ch"] <= c["tes_charge"] + 1e-6)
    assert np.all(d["q_dis"] <= c["tes_discharge"] + 1e-6)
    assert np.all(d["h_res"] <= c["resistive"] + 1e-6)
    assert np.all(d["imp"] <= c["grid"] + 1e-6)


def test_eaf_energy_is_conserved_not_destroyed():
    """Shifting the EAF may move energy within a day but never remove it."""
    cfg = _cfg()
    r = size_energy_block(cfg)
    shifted = r.dispatch["d_eaf"]
    W = cfg.eaf_window_steps
    for start in range(0, cfg.n_hours, W):
        window = slice(start, start + W)
        assert shifted[window].sum() == pytest.approx(cfg.eaf_load_mw[window].sum(), rel=1e-6)


def test_tighter_renewable_floor_costs_more_and_builds_more_storage():
    """The core economic response — firmness is bought with storage and capex."""
    loose = size_energy_block(_cfg(min_renewable_fraction=0.70))
    tight = size_energy_block(_cfg(min_renewable_fraction=0.95))

    assert tight.lcoe_usd_per_mwh > loose.lcoe_usd_per_mwh
    assert tight.storage_mwh["tes"] > loose.storage_mwh["tes"]
    assert tight.grid_import_mwh < loose.grid_import_mwh
    assert tight.renewable_fraction > loose.renewable_fraction


def test_islanded_is_feasible_and_fully_renewable():
    r = size_energy_block(_cfg(allow_grid=False))
    assert r.grid_import_mwh == pytest.approx(0.0, abs=1e-6)
    assert r.renewable_fraction == pytest.approx(1.0, abs=1e-6)
    assert r.unserved_mwh == pytest.approx(0.0, abs=1e-6)


def test_curtailment_is_not_penalised():
    """Surplus becomes near-free heat, so the optimiser must tolerate curtailment.

    Penalising it would systematically undersize generation — see module docstring.
    """
    r = size_energy_block(_cfg(allow_grid=False))
    assert r.curtailment_pct > 0, "an islanded firm system must over-build and spill"


def test_heat_prefers_thermal_storage_over_battery():
    """TES is ~20x cheaper per MWh than battery, and most of this load is heat."""
    r = size_energy_block(_cfg(allow_grid=False))
    assert r.storage_mwh["tes"] > r.storage_mwh["battery"]


def test_timestep_scaling_preserves_annual_energy():
    """A 2-hourly run must serve the same annual energy as an hourly one."""
    hourly = _cfg()
    coarse = SizingConfig(
        elec_load_mw=sr.downsample(hourly.elec_load_mw, 2),
        heat_load_mw=sr.downsample(hourly.heat_load_mw, 2),
        eaf_load_mw=sr.downsample(hourly.eaf_load_mw, 2),
        solar_cf=sr.downsample(hourly.solar_cf, 2),
        wind_cf=sr.downsample(hourly.wind_cf, 2),
        timestep_h=2.0,
    )
    a, b = size_energy_block(hourly), size_energy_block(coarse)
    assert b.served_mwh == pytest.approx(a.served_mwh, rel=1e-6)
    # Costs should agree closely; storage may differ because averaging hides lulls.
    assert b.lcoe_usd_per_mwh == pytest.approx(a.lcoe_usd_per_mwh, rel=0.10)


def test_crf_matches_the_tea_convention():
    assert crf(0.08, 20) == pytest.approx(0.101852, rel=1e-4)
    assert crf(0.0, 10) == pytest.approx(0.1)
