"""
Wiring tests for the Scenario Explorer sidebar.

Page 7 is the "full parameter control" page, so a control that renders but is not
passed to the model is worse than no control at all — it looks like it works.
The catalyst price was displayed in the LCOH breakdown but had no slider until
2026-07-29, and the tornado carried two hand-maintained copies of the scenario
config, so adding a parameter meant editing three places.
"""

import re
from pathlib import Path

import pytest

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)

PAGE = Path(__file__).resolve().parents[3] / "app" / "pages" / "7_Scenario_Explorer.py"
SRC = PAGE.read_text()


def test_catalyst_slider_exists_and_is_wired():
    assert "Catalyst iron ore" in SRC, "no catalyst price control"
    assert "mp_catalyst_fe_ore_usd_per_kg" in SRC, "catalyst not passed to the model"


def test_scenario_config_is_declared_once():
    """The tornado must perturb the same dict the headline figures use."""
    assert SRC.count("SCENARIO = dict(") == 1
    assert "run_model(**SCENARIO)" in SRC
    assert SRC.count("**{**SCENARIO,") == 2, "tornado should perturb SCENARIO, not a copy"


def test_every_sidebar_control_reaches_the_model():
    """Each sidebar control must appear inside the SCENARIO dict.

    Scoped to the `with st.sidebar:` block only — controls further down the page
    (e.g. the Sobol sample size) drive the UI, not the model, and are not expected
    here.
    """
    sidebar = SRC[SRC.index("with st.sidebar:"):SRC.index("# ── Run model")]
    scenario = SRC[SRC.index("SCENARIO = dict("):SRC.index("with st.spinner")]

    controls = re.findall(r"^\s{4}(\w+)\s*=\s*st\.(?:select_slider|slider|toggle)", sidebar, re.M)
    assert "cat_price" in controls, "catalyst slider not found in the sidebar block"

    # steel_tpy is transformed (*1000) at the widget, so check it by name.
    assert "steel_tpy" in scenario
    missing = [c for c in controls if c not in scenario and c != "steel_tpy"]
    assert not missing, f"controls rendered but never passed to the model: {missing}"


def test_catalyst_is_in_the_tornado():
    assert '"Catalyst ore $"' in SRC


def test_whyalla_scale_is_reachable():
    """The old 500 kt cap made the Whyalla case impossible on this page."""
    assert "STEEL_SCALE_STOPS_KT" in SRC
    from app.utils.sidebar import STEEL_SCALE_STOPS_KT
    assert max(STEEL_SCALE_STOPS_KT) >= 1600


def test_catalyst_price_moves_lcoh_more_than_lcop():
    """Catalyst is a hydrogen-side cost — it should show up mainly in LCOH.

    Worth pinning so nobody 'fixes' a small LCOP response as a bug.
    """
    cheap = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=1_600_000, mp_catalyst_fe_ore_usd_per_kg=0.03)
    ).run()["economics"]
    dear = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=1_600_000, mp_catalyst_fe_ore_usd_per_kg=0.20)
    ).run()["economics"]

    assert dear["lcoh_commodity_usd_per_kg"] > cheap["lcoh_commodity_usd_per_kg"]
    assert dear["LCOP_steel_usd_per_t"] > cheap["LCOP_steel_usd_per_t"]

    lcoh_pct = dear["lcoh_commodity_usd_per_kg"] / cheap["lcoh_commodity_usd_per_kg"] - 1
    lcop_pct = dear["LCOP_steel_usd_per_t"] / cheap["LCOP_steel_usd_per_t"] - 1
    assert lcoh_pct > lcop_pct, "catalyst should bite harder on LCOH than on LCOP"


def test_catalyst_cost_scales_with_the_price():
    """Linear in price — a sanity check that the slider reaches the cost line."""
    a = IntegratedSystemController(
        IntegratedSystemConfig(mp_catalyst_fe_ore_usd_per_kg=0.10)
    ).run()["economics"]["catalyst_cost_usd_m_yr"]
    b = IntegratedSystemController(
        IntegratedSystemConfig(mp_catalyst_fe_ore_usd_per_kg=0.20)
    ).run()["economics"]["catalyst_cost_usd_m_yr"]
    assert b == pytest.approx(2 * a, rel=1e-6)
