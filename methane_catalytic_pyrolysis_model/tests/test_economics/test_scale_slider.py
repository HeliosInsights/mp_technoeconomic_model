"""
Tests for the shared steel-scale control.

The slider is only meaningful because CAPEX scale economics exist: before
2026-07-29 CAPEX was applied linearly and LCOP was identical to the cent at every
scale, so a scale control would have been a no-op widget.

These pin the wiring (session state shared across pages, no `key=`) and the
economics the control is there to expose.
"""

import re
from pathlib import Path

import pytest

from app.utils.sidebar import (
    DEFAULT_STEEL_KT,
    REFERENCE_STEEL_KT,
    STEEL_SCALE_STOPS_KT,
)
from methane_catalytic_pyrolysis_model.constants.economic import (
    CAPEX_SCALE_REFERENCE_STEEL_TPY,
)
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)

APP = Path(__file__).resolve().parents[3] / "app"
PAGES_WITH_SLIDER = [
    APP / "Home.py",
    APP / "pages" / "6_Integrated_TEA.py",
    APP / "pages" / "8_Regional_Comparison.py",
]


def test_stops_include_the_calibration_and_whyalla_points():
    assert REFERENCE_STEEL_KT in STEEL_SCALE_STOPS_KT
    assert DEFAULT_STEEL_KT in STEEL_SCALE_STOPS_KT
    for whyalla in (1200, 1600):
        assert whyalla in STEEL_SCALE_STOPS_KT, "Whyalla reference points must be reachable"
    assert STEEL_SCALE_STOPS_KT == sorted(STEEL_SCALE_STOPS_KT)


def test_default_matches_the_capex_calibration_scale():
    """Opening the app must land on the scale the unit rates are defined at."""
    assert DEFAULT_STEEL_KT * 1000 == pytest.approx(CAPEX_SCALE_REFERENCE_STEEL_TPY)


@pytest.mark.parametrize("page", PAGES_WITH_SLIDER, ids=lambda p: p.name)
def test_page_wires_the_slider_into_the_model(page):
    """Each page must both render the control AND pass it to run_model.

    Rendering it without passing it through would give a control that appears to
    work and changes nothing.
    """
    src = page.read_text()
    assert "steel_scale_slider" in src, f"{page.name} does not render the control"
    assert "steel_tpy" in src, f"{page.name} does not pass steel_tpy to the model"


def test_slider_does_not_use_a_streamlit_key():
    """Streamlit clears widget-keyed state on page navigation.

    A `key=` here would reset the selection every time the user changes page,
    which is exactly the bug the reactor-type control was written to avoid.
    """
    src = (APP / "utils" / "sidebar.py").read_text()
    body = src[src.index("def steel_scale_slider"):src.index("def steel_scale_indicator")]
    assert "key=" not in body, "use explicit session_state, not a widget key"
    assert "session_state" in body


def test_lcop_falls_monotonically_across_every_slider_stop():
    """The control exists to show this curve — it must actually be monotonic."""
    lcops = [
        IntegratedSystemController(
            IntegratedSystemConfig(steel_tpy=kt * 1000)
        ).run()["economics"]["LCOP_steel_usd_per_t"]
        for kt in STEEL_SCALE_STOPS_KT
    ]
    for a, b in zip(lcops, lcops[1:]):
        assert b < a, f"LCOP not decreasing across stops: {dict(zip(STEEL_SCALE_STOPS_KT, lcops))}"


def test_the_slider_range_spans_a_material_lcop_change():
    """If the extremes barely differ, the control is not worth its screen space."""
    lo = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=STEEL_SCALE_STOPS_KT[0] * 1000)
    ).run()["economics"]["LCOP_steel_usd_per_t"]
    hi = IntegratedSystemController(
        IntegratedSystemConfig(steel_tpy=STEEL_SCALE_STOPS_KT[-1] * 1000)
    ).run()["economics"]["LCOP_steel_usd_per_t"]
    assert lo - hi > 100, f"only ${lo - hi:.0f}/t across the whole range"
