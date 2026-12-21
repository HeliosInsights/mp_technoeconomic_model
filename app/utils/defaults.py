"""
Model defaults for dashboard widgets.

Sliders must start at the value the model actually uses, so they read their
defaults from `IntegratedSystemConfig` instead of repeating numbers. Until
2026-12-21 the pages hard-coded copies (gas 6.5, renewables 1.5, ore 175, ...)
that silently disagreed with the model once its inputs were sourced.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from methane_catalytic_pyrolysis_model.integration.system_controller import (  # noqa: E402
    IntegratedSystemConfig,
)

DEFAULTS = IntegratedSystemConfig()


def snap(value: float, step: float) -> float:
    """Round a default onto a slider's step grid, so Streamlit accepts it."""
    return round(round(value / step) * step, 6)
