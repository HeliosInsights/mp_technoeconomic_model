"""
Cached wrapper around IntegratedSystemController so Streamlit only re-runs
the model when parameters actually change.
"""
import sys
from pathlib import Path

# Ensure repo root is on the path regardless of where Streamlit is launched from
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

import streamlit as st
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController,
    IntegratedSystemConfig,
)


# Increment this whenever the model code changes significantly, to bust stale
# Streamlit cache entries (cache_data only hashes this function's source code,
# not transitive imports like system_controller.py or catalyst.py).
_MODEL_VERSION = 50  # second-batch cost inputs (life 25, O&M by unit, EAF 550, NLR exponents/labour, Safeguard SMCs, steel A$745+premium)

# Session-state key for the reactor heating mode chosen on the Home page.
HEATING_MODE_KEY = 'mp_heating_mode'


@st.cache_data(show_spinner="Running model…")
def _run_model_cached(_version: int, **kwargs) -> dict:
    cfg = IntegratedSystemConfig(**kwargs)
    return IntegratedSystemController(cfg).run()


def run_model(_version: int = _MODEL_VERSION, **kwargs) -> dict:
    """
    Run the integrated system model with the given config overrides.
    Results are cached until kwargs or _MODEL_VERSION change.

    The reactor heating mode is a whole-dashboard choice made on Home, so it is
    filled in here from session state unless the caller passes it — every page
    then follows it without threading it through each call. It is added BEFORE
    the cached call, so it is part of the cache key.
    """
    if HEATING_MODE_KEY not in kwargs:
        try:
            mode = st.session_state.get(HEATING_MODE_KEY)
        except Exception:      # no Streamlit runtime (plain import / tests)
            mode = None
        if mode is not None:
            kwargs[HEATING_MODE_KEY] = mode
    return _run_model_cached(_version, **kwargs)


def default_result() -> dict:
    """Return the base-case model result (no overrides)."""
    return run_model()


# Friendly display names — maps internal keys to UI labels
def chart_layout(height: int = 420, legend_y: float = 1.08, **extra) -> dict:
    """
    Standard Plotly layout defaults: visible labels, automargin, consistent style.
    Pass extra kwargs to override or extend.
    """
    base = dict(
        height=height,
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        margin=dict(t=70, b=100, l=70, r=40),
        legend=dict(orientation="h", y=legend_y, font=dict(size=11, family="Manrope, sans-serif")),
        xaxis=dict(automargin=True, tickfont=dict(size=11, family="Manrope, sans-serif")),
        yaxis=dict(gridcolor="#eee5e9", automargin=True, tickfont=dict(size=11, family="Manrope, sans-serif")),
        font=dict(size=12, family="Manrope, sans-serif", color="#13293d"),
    )
    base.update(extra)
    return base


PROCESS_LABELS = {
    "methane_pyrolysis": "Methane Pyrolysis\n(Iron-ore Catalyst)",
    "dri":               "Direct Reduction\nIron (DRI)",
    "eaf":               "Electric Arc\nFurnace (EAF)",
    "tes":               "Thermal Energy\nStorage (TES)",
    "renewable":         "Renewable\nEnergy (BTM)",
}
