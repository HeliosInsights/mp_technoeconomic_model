"""
Render-contract tests for the energy flow diagram.

These guard two failure modes that produce a *blank chart with no error* — the
kind nothing else catches, because the page still renders and every value is
still correct.

1. `st.html` silently destroys the diagram. Streamlit sanitises it through
   DOMPurify configured `USE_PROFILES: {html: true}`; the SVG profile is absent,
   so the entire `<svg>` subtree is dropped. It must go through
   `st.components.v1.html`, which writes an iframe srcdoc the sanitiser ignores.
2. An `<svg>` with no intrinsic width/height and CSS `height:auto` collapses to
   zero height in a flex container.
"""

from pathlib import Path
import re

import pytest

from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)
from app.utils.energy_flow import energy_flow_figure, energy_flow_svg, CANVAS_W

HOME_PY = Path(__file__).resolve().parents[3] / "app" / "Home.py"


@pytest.fixture(scope="module")
def balance():
    return IntegratedSystemController(IntegratedSystemConfig()).run()["energy_balance"]


def test_svg_declares_intrinsic_size(balance):
    """Without width/height attributes, `height:auto` collapses the SVG to 0px."""
    svg = energy_flow_svg(balance)
    head = svg[: svg.index(">") + 1]
    assert re.search(r'\swidth="\d', head), "SVG has no intrinsic width"
    assert re.search(r'\sheight="\d', head), "SVG has no intrinsic height"
    assert 'viewBox="0 0 ' in head


def test_figure_document_is_a_standalone_page(balance):
    fig = energy_flow_figure(balance)
    assert fig.document.startswith("<!doctype html>")
    assert "<svg" in fig.document
    assert f"max-width:{CANVAS_W}px" in fig.document, (
        "SVG must be capped at intrinsic width or a wide viewport scales it "
        "taller than the iframe and clips the legend"
    )
    assert fig.height > 0


def test_iframe_is_tall_enough_for_the_drawing(balance):
    """The iframe must never be shorter than the canvas, or content is cut off."""
    fig = energy_flow_figure(balance)
    canvas_h = float(re.search(r'viewBox="0 0 [\d.]+ ([\d.]+)"', fig.svg).group(1))
    assert fig.height >= canvas_h


def test_home_page_does_not_route_the_svg_through_st_html():
    """Regression: `st.html(energy_flow_svg(...))` renders a blank chart."""
    src = HOME_PY.read_text()
    assert "components.html(" in src, "diagram must be embedded via components.html"
    assert not re.search(r"st\.html\(\s*energy_flow", src), (
        "st.html strips <svg> via DOMPurify — use st.components.v1.html"
    )


@pytest.mark.parametrize(
    "overrides",
    [{}, {"renewable_fraction": 0.0}, {"tes_oversize_factor": 4.0}, {"steel_tpy": 500_000}],
    ids=["default", "no_renewable", "tes_oversized", "large_scale"],
)
def test_renders_without_malformed_numbers(overrides):
    """No NaN/None/inf can reach a path or coordinate."""
    eb = IntegratedSystemController(IntegratedSystemConfig(**overrides)).run()["energy_balance"]
    svg = energy_flow_svg(eb)
    assert svg, "empty render"
    for bad in ("NaN", "None", "inf", "-inf"):
        assert bad not in svg, f"{bad!r} leaked into the SVG"
    assert svg.count("<svg") == 1 and svg.count("</svg>") == 1


# ─────────────────────────────────────────────────────────────────────────────
# Renderer accounting (2026-08-09)
#
# `_totals()` used to read the single link key ("renewable", "tes"). When the
# balance grew a second inbound TES leg, that leg vanished from the SVG and
# `re_direct` was derived from a total that no longer matched the links — with
# nothing failing, because every other render test only checks for NaN and
# geometry. These pin conservation per source, so ANY future leg the renderer
# forgets shows up as a leak rather than as a quietly wrong diagram.
# ─────────────────────────────────────────────────────────────────────────────

from app.utils.energy_flow import _totals


@pytest.mark.parametrize("frac", [0.0, 0.25, 0.5, 0.8, 1.0])
def test_renderer_accounts_for_every_supply_leg(frac):
    """Each source's drawn legs must sum back to its gross busbar total."""
    eb = IntegratedSystemController(
        IntegratedSystemConfig(renewable_fraction=frac)
    ).run()["energy_balance"]
    t = _totals(eb)

    assert t["tes_charge_re"] + t["re_to_heat"] + t["re_to_units"] == pytest.approx(
        t["re_gen"], rel=1e-6
    ), f"renewable legs do not sum to generation at renewable_fraction={frac}"
    assert t["tes_charge_grid"] + t["grid_to_heat"] + t["grid_to_units"] == (
        pytest.approx(t["grid_gen"], rel=1e-6)
    ), f"grid legs do not sum to import at renewable_fraction={frac}"


def test_renderer_sums_all_inbound_tes_legs_not_just_one():
    """A second charging source must reach the diagram, not be silently dropped.

    Synthesises a grid->TES link the current basis never produces. `_totals`
    must pick it up from the link set; a hard-coded ("renewable","tes") lookup
    passes every other test in this file while under-drawing the store.
    """
    eb = IntegratedSystemController(IntegratedSystemConfig()).run()["energy_balance"]
    ids = {n["id"]: n["index"] for n in eb["nodes"]}

    baseline = _totals(eb)["tes_charge"]
    moved = 1_000.0
    for link in eb["links"]:
        if (link["source"], link["target"]) == (ids["renewable"], ids["tes"]):
            link["value_mwh_yr"] -= moved
            break
    else:                                    # pragma: no cover - fixture guard
        pytest.fail("no renewable->TES link to split")
    eb["links"].append({
        "source": ids["grid"], "target": ids["tes"],
        "value_mwh_yr": moved, "label": "Grid → TES charging",
    })

    t = _totals(eb)
    # `_totals` reports GWh; the balance carries MWh.
    assert t["tes_charge_grid"] == pytest.approx(moved / 1e3, rel=1e-9)
    assert t["tes_charge"] == pytest.approx(baseline, rel=1e-9), (
        "total charge changed — the second leg was dropped instead of summed"
    )


def test_grid_charging_leg_is_drawn_when_present():
    """If the balance ever emits a grid->TES link, the SVG must show it."""
    eb = IntegratedSystemController(IntegratedSystemConfig()).run()["energy_balance"]
    ids = {n["id"]: n["index"] for n in eb["nodes"]}
    eb["links"].append({
        "source": ids["grid"], "target": ids["tes"],
        "value_mwh_yr": 5_000.0, "label": "Grid → TES charging",
    })
    assert "Grid → TES charging" in energy_flow_svg(eb)
