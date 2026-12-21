"""
OPEX completeness and EAF carbon accounting (supervisor review, item 1).

Until 2026-10-21:
- the EAF used 2,500 t/yr of injection carbon but only a fixed 2 % of graphite
  (358 t) was allocated to it; the remaining 2,142 t was neither bought nor
  removed from graphite sales, and the 358 t was booked as revenue with no
  matching cost;
- OPEX was gas + ore + catalyst + electricity + 2 % fixed O&M — no labour, no
  EAF or DRI consumables (electrodes, refractories, lime, oxygen, alloys).
"""

import pytest

from methane_catalytic_pyrolysis_model.constants.economic import (
    DRI_OPEX_USD_PER_TLS,
    EAF_OPEX_USD_PER_TLS,
    LABOUR_AUD_PER_T_AT_ANCHOR,
    USD_PER_AUD,
)
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemConfig,
    IntegratedSystemController,
)

OPEX_KEYS = (
    'ng_cost_usd_m_yr', 'iron_ore_cost_usd_m_yr', 'catalyst_cost_usd_m_yr',
    'elec_cost_usd_m_yr', 'fixed_om_usd_m_yr', 'eaf_carbon_cost_usd_m_yr',
    'steel_consumables_usd_m_yr', 'labour_usd_m_yr',
)


def _run(**kw):
    return IntegratedSystemController(IntegratedSystemConfig(**kw)).run()


@pytest.mark.parametrize("steel_tpy", [100_000, 1_600_000])
def test_eaf_draws_its_full_carbon_demand_from_own_graphite(steel_tpy):
    r = _run(steel_tpy=steel_tpy)
    ga, mf = r['graphite_allocation'], r['mass_flows']
    assert ga['eaf_carbon_tpy'] == pytest.approx(mf['eaf_carbon_tpy'], rel=1e-12)
    parts = (ga['eaf_carbon_tpy'] + ga['tes_tpy'] + ga['battery_tpy']
             + ga['recarburiser_tpy'] + ga['commodity_tpy'])
    assert parts == pytest.approx(ga['total_tpy'], rel=1e-12)


def test_own_supplied_eaf_carbon_nets_to_zero():
    """With graphite to spare, the EAF transfer price cannot move LCOP:
    it is a cost to the EAF and the same revenue to the pyrolysis plant."""
    a = _run(graphite_price_eaf_usd_per_t=200)['economics']['LCOP_steel_usd_per_t']
    b = _run(graphite_price_eaf_usd_per_t=900)['economics']['LCOP_steel_usd_per_t']
    assert a == pytest.approx(b, rel=1e-12)


def test_total_opex_is_the_sum_of_its_lines():
    """Every cost the pages can show is in the total, and nothing else is."""
    ec = _run()['economics']
    assert sum(ec[k] for k in OPEX_KEYS) == pytest.approx(ec['total_opex_usd_m_yr'], rel=1e-12)


def test_steel_consumables_and_labour_follow_the_published_rates():
    cfg = IntegratedSystemConfig()
    ec = IntegratedSystemController(cfg).run()['economics']
    t = cfg.steel_tpy
    assert ec['steel_consumables_usd_m_yr'] * 1e6 / t == pytest.approx(
        (DRI_OPEX_USD_PER_TLS + EAF_OPEX_USD_PER_TLS) / USD_PER_AUD, rel=1e-12)
    # Labour is scale-dependent since 2026-12-21 (NLR 2026) — see below.


@pytest.mark.parametrize("tpy, expected", [
    (1_200_000, 63.0 / 0.70),                                # NLR anchor, A$90/t
    (1_790_000, 63.0 / 0.70 * (1.79 / 1.2) ** -0.75),        # ≈ NLR US$46 → A$66
    (500_000, 63.0 / 0.70 * (0.5 / 1.2) ** -0.75),           # guard scale
    (100_000, 63.0 / 0.70 * (0.5 / 1.2) ** -0.75),           # held flat below it
])
def test_labour_follows_the_nlr_scale_function(tpy, expected):
    ec = IntegratedSystemController(IntegratedSystemConfig(steel_tpy=tpy)).run()['economics']
    assert ec['labour_usd_m_yr'] * 1e6 / tpy == pytest.approx(expected, rel=1e-9)
    assert LABOUR_AUD_PER_T_AT_ANCHOR == pytest.approx(90.0)


def test_eaf_fraction_is_no_longer_a_config_knob():
    with pytest.raises(TypeError):
        IntegratedSystemConfig(graphite_eaf_fraction=0.02)


# ── Pages must show every line, so their tables sum to the model's totals ────

from pathlib import Path

_APP = Path(__file__).resolve().parents[3] / "app"
_HOME = (_APP / "Home.py").read_text()
_P6 = (_APP / "pages" / "6_Integrated_TEA.py").read_text()


@pytest.mark.parametrize("key", OPEX_KEYS)
def test_home_and_page6_show_every_opex_line(key):
    assert key in _HOME, f"Home OPEX table is missing {key}"
    assert key in _P6, f"Page 6 waterfall is missing {key}"


@pytest.mark.parametrize("kw", [{}, {"steel_tpy": 1_600_000}, {"include_carbon_credit": True},
                                {"graphite_price_commodity_usd_per_t": 900}])
def test_page6_waterfall_reconciles(kw):
    """The page-6 bar set (all CAPEX × CRF, all OPEX, actual graphite revenue,
    carbon credits, both integration savings) sums to lcop_integrated."""
    for k in ("graphite_revenue_usd_m_yr", "heat_integration_saving_per_t_steel",
              "graphite_saving_per_t_steel"):
        assert k in _P6
    assert "graphite_commodity_credit_usd_yr" not in _P6

    r = _run(**kw)
    e, s = r['economics'], r['mass_flows']['steel_tpy']
    d, n = r['config']['discount_rate'], r['config']['project_life_years']
    crf = d * (1 + d) ** n / ((1 + d) ** n - 1)
    per_t = lambda m: m * 1e6 / s
    bars = (per_t(e['total_capex_usd_m']) * crf
            + per_t(sum(e[k] for k in OPEX_KEYS))
            - per_t(e['graphite_revenue_usd_m_yr'])
            - per_t(e['carbon_credit_revenue_usd_m_yr'])
            - e['heat_integration_saving_per_t_steel']
            - e['graphite_saving_per_t_steel'])
    assert bars == pytest.approx(e['lcop_integrated_usd_per_t'], rel=1e-9)
