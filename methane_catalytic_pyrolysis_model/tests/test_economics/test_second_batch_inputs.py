"""
Second batch of sourced cost inputs (review item 2, 2026-12-21).

Covers: Safeguard Mechanism credits, EAF electricity and the hot-DRI double
count, unit-specific scale exponents and pyrolysis trains, the licence fee,
and the steel price / green premium.
"""

import pytest

from methane_catalytic_pyrolysis_model.constants.economic import (
    AUD_PER_EUR,
    CAPEX_SCALE_EXPONENT,
    GREEN_PREMIUM_AUD_PER_T,
    STEEL_PRICE_BILLET_AUD_PER_T,
    capex_scale_factor,
)
from methane_catalytic_pyrolysis_model.economics.safeguard import (
    SAFEGUARD_EI_FERROUS_FEED,
    SAFEGUARD_EI_PRIMARY_IRON,
    baseline_factor,
    levelised_smc_revenue,
    smc_schedule,
)
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemConfig,
    IntegratedSystemController,
)

WHYALLA = 1_200_000


def _run(**kw):
    kw.setdefault("steel_tpy", WHYALLA)
    return IntegratedSystemController(IntegratedSystemConfig(**kw)).run()


@pytest.fixture(scope="module")
def base():
    return _run()


# ── Safeguard Mechanism ──────────────────────────────────────────────────────

def test_baseline_declines_as_legislated():
    assert baseline_factor(2024) == pytest.approx(1 - 0.049)
    assert baseline_factor(2030) == pytest.approx(1 - 7 * 0.049)
    assert baseline_factor(2031) == pytest.approx(1 - 7 * 0.049 - 0.03285)
    assert baseline_factor(2050) == pytest.approx(0.0, abs=1e-12)  # net zero
    assert baseline_factor(2060) == 0.0


def test_smc_schedule_pays_on_scope1_below_default_baseline():
    rows = smc_schedule(metallic_iron_tpy=1e6, steel_tpy=1e6, scope1_tpy=50e3,
                        first_fy_end=2031, life_years=25)
    undeclined = 1e6 * SAFEGUARD_EI_PRIMARY_IRON + 1e6 * SAFEGUARD_EI_FERROUS_FEED
    assert rows[0]["baseline_tpy"] == pytest.approx(undeclined * baseline_factor(2031))
    assert rows[0]["smc_tpy"] == pytest.approx(rows[0]["baseline_tpy"] - 50e3)
    # Baseline reaches zero in FY2049-50, so late years earn nothing.
    assert rows[-1]["smc_tpy"] == 0.0
    assert all(a["smc_tpy"] >= b["smc_tpy"] for a, b in zip(rows, rows[1:]))


def test_levelised_revenue_has_the_same_present_value():
    rows = smc_schedule(1e6, 1e6, 0.0, 2031, 25)
    lev = levelised_smc_revenue(rows, 38.0, 0.08)
    pv_stream = sum(r["smc_tpy"] * 38.0 / 1.08 ** (i + 1) for i, r in enumerate(rows))
    pv_annuity = sum(lev / 1.08 ** (i + 1) for i in range(25))
    assert pv_annuity == pytest.approx(pv_stream, rel=1e-9)


def test_credits_off_by_default_but_reported(base):
    e, em = base["economics"], base["emissions"]
    assert e["carbon_credit_revenue_usd_m_yr"] == 0.0
    assert em["safeguard_levelised_aud_per_t_steel"] > 0


def test_switching_credits_on_lowers_lcop_by_the_levelised_value(base):
    on = _run(include_carbon_credit=True)
    drop = base["economics"]["LCOP_steel_usd_per_t"] - on["economics"]["LCOP_steel_usd_per_t"]
    assert drop == pytest.approx(base["emissions"]["safeguard_levelised_aud_per_t_steel"],
                                 rel=1e-9)


def test_credits_ignore_renewable_fraction_and_grid():
    """Safeguard covers Scope 1 only: neither the renewable share nor the grid
    factor may move the credit (the old formula multiplied by RE fraction)."""
    a = _run(include_carbon_credit=True, renewable_fraction=0.5)
    b = _run(include_carbon_credit=True, renewable_fraction=1.0,
             grid_emissions_kg_co2_per_mwh=900.0)
    assert a["economics"]["carbon_credit_revenue_usd_m_yr"] == pytest.approx(
        b["economics"]["carbon_credit_revenue_usd_m_yr"], rel=1e-9)


def test_later_start_and_teba_move_credits_the_right_way(base):
    v = base["emissions"]["safeguard_levelised_aud_per_t_steel"]
    later = _run(safeguard_first_fy_end=2035)["emissions"]["safeguard_levelised_aud_per_t_steel"]
    teba = _run(safeguard_decline_scale=0.5)["emissions"]["safeguard_levelised_aud_per_t_steel"]
    assert later < v < teba


def test_metallic_iron_excludes_gangue(base):
    mf, em = base["mass_flows"], base["emissions"]
    assert em["safeguard_metallic_iron_tpy"] == pytest.approx(
        mf["dri_tpy"] - mf["dri_gangue_tpy"], rel=1e-9)


# ── EAF electricity and the hot-DRI double count ─────────────────────────────

def test_eaf_uses_cold_charge_basis_less_hot_charge_credit(base):
    net = base["energy_flows"]["eaf_energy_kwh_per_t"]
    credit = 450.0 * 875.0 / 3.6e6 * 1000 * 0.60       # 60 % of DRI sensible heat
    assert net == pytest.approx(550.0 - credit, rel=1e-9)


def test_hot_dri_heat_is_used_once():
    """Hot charge on: the EAF takes the credit and the DRI offers no DRI-sensible
    waste heat. Off: no EAF credit, and the DRI cooler recovers 50 %."""
    hot, cold = _run(dri_hot_charge=True), _run(dri_hot_charge=False)
    assert cold["energy_flows"]["eaf_energy_kwh_per_t"] == pytest.approx(550.0)
    assert hot["energy_flows"]["eaf_energy_kwh_per_t"] < 550.0
    assert (cold["energy_flows"]["dri_waste_heat_kw"]
            > hot["energy_flows"]["dri_waste_heat_kw"])


# ── Scale exponents ──────────────────────────────────────────────────────────

def test_steel_units_use_nlr_exponents():
    assert CAPEX_SCALE_EXPONENT["eaf"] == 0.46
    assert CAPEX_SCALE_EXPONENT["dri"] == 0.89


def test_reanchoring_keeps_whyalla_steel_capex():
    """Changing the exponent must not move DRI/EAF CAPEX at 1.2 Mt."""
    cfg = IntegratedSystemConfig()
    eaf_old = 0.6 / 0.70 * capex_scale_factor(WHYALLA, 0.65)
    eaf_new = cfg.capex_eaf_usd_m_per_kt_steel * capex_scale_factor(WHYALLA, 0.46)
    dri_old = 0.8 / 0.70 * capex_scale_factor(WHYALLA, 0.65)
    dri_new = cfg.capex_dri_usd_m_per_kt_dri * capex_scale_factor(WHYALLA, 0.89)
    assert eaf_new == pytest.approx(eaf_old, rel=1e-12)
    assert dri_new == pytest.approx(dri_old, rel=1e-12)


def test_pyrolysis_scales_at_multi_train_exponent_beyond_one_train(base):
    """Above one 50 kt/yr H2 train the per-unit cost falls only at n = 0.95."""
    big = _run(steel_tpy=2_400_000)
    per_kt = lambda r: r["economics"]["capex_mp_reactor_usd_m"] / r["mass_flows"]["h2_for_dri_tpy"]
    ratio = per_kt(big) / per_kt(base)
    assert ratio == pytest.approx(2.0 ** (0.95 - 1.0), rel=1e-6)


# ── Licence fee and FOAK (scenarios, both default off) ───────────────────────

def test_licence_fee_defaults_to_zero_and_adds_capex_without_om(base):
    assert base["economics"]["capex_licence_usd_m"] == 0.0
    lic = _run(licence_fee_aud_m_per_kt_h2=1.875)
    h2_kt = lic["mass_flows"]["h2_for_dri_tpy"] / 1000
    assert lic["economics"]["capex_licence_usd_m"] == pytest.approx(1.875 * h2_kt)
    assert lic["economics"]["fixed_om_mp_reactor_usd_m_yr"] == pytest.approx(
        base["economics"]["fixed_om_mp_reactor_usd_m_yr"], rel=1e-9)
    assert lic["economics"]["LCOP_steel_usd_per_t"] > base["economics"]["LCOP_steel_usd_per_t"]


def test_foak_defaults_to_noak():
    assert IntegratedSystemConfig().foak_capex_multiplier_hazer == 1.0


# ── Steel price ──────────────────────────────────────────────────────────────

def test_steel_price_is_billet_parity_plus_eu_spot_premium(base):
    assert STEEL_PRICE_BILLET_AUD_PER_T == 745.0
    assert GREEN_PREMIUM_AUD_PER_T == pytest.approx(125.0 * AUD_PER_EUR)
    e = base["economics"]
    assert e["steel_revenue_usd_m_yr"] == pytest.approx(
        WHYALLA * (745.0 + GREEN_PREMIUM_AUD_PER_T) / 1e6, rel=1e-12)


def test_premium_moves_npv_not_lcop(base):
    no_prem = _run(green_premium_aud_per_t=0.0)
    assert no_prem["economics"]["LCOP_steel_usd_per_t"] == pytest.approx(
        base["economics"]["LCOP_steel_usd_per_t"], rel=1e-12)
    assert no_prem["economics"]["npv_usd_m"] < base["economics"]["npv_usd_m"]
