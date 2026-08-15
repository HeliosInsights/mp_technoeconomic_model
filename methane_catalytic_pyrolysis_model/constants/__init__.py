"""
Constants Package

Re-exports all constants from sub-modules for backwards compatibility.

Sub-modules:
- physical: Universal constants, molecular weights, densities, unit conversions, tolerances
- process:  Hazer, DRI, EAF, TES, heat recovery, catalyst, and separation parameters
- economic: Financial parameters, commodity prices, graphite allocation values
"""

from methane_catalytic_pyrolysis_model.constants.physical import *   # noqa: F401, F403
from methane_catalytic_pyrolysis_model.constants.process import *    # noqa: F401, F403
from methane_catalytic_pyrolysis_model.constants.economic import *   # noqa: F401, F403

# Re-export helper functions explicitly so they are discoverable
from methane_catalytic_pyrolysis_model.constants.physical import (
    celsius_to_kelvin,
    kelvin_to_celsius,
    bar_to_pa,
    pa_to_bar,
    tpy_to_kg_per_s,
    kg_per_s_to_tpy,
)
