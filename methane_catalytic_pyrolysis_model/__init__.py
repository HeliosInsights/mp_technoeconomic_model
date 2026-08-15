"""
Hazer Integrated System Model

A comprehensive Python package for modeling integrated Hazer-DRI-EAF-TES systems
for low-carbon hydrogen and steel production.

Modules:
- core: Hazer methane pyrolysis (CH₄ → C + 2H₂)
- steel: DRI and EAF for steel production
- energy: TES battery, heat recovery, grid integration
- optimization: Graphite allocation, strategic optimization
- integration: System controller, mass/energy balances
- economics: CAPEX, OPEX, financial analysis

Based on US Patent 2024/0327212 A1 and integration study
"""

__version__ = "0.1.0-dev"
__author__ = "Helios Insights"

# Import configuration system
from .config import Config, load_config

# Import constants
from . import constants

# Import core Hazer modules
from .core.thermodynamics import (
    MP_catalytic_Thermodynamics,
    gibbs_methane_decomposition,
    equilibrium_constant,
    equilibrium_conversion
)

from .core.kinetics import (
    MP_catalytic_Kinetics,
    arrhenius_rate,
    methane_decomposition_rate
)

from .core.catalyst import (
    CatalystProperties,
    CatalystDeactivation,
    CarbonDeposition
)

from .core.reactors import (
    FluidizedBedReactor,
    CounterCurrentMPR,
    ParallelMPR
)

from .core.separation import (
    PSASeparation,
    GraphiteSeparation,
    IronBeneficiation
)

from .core.validation import (
    validate_against_patent,
    plot_validation_results
)

# Economics module will be restructured later
# from .economics import (
#     HazerEconomics,
#     CapexCalculator,
#     OpexCalculator,
#     NPVAnalysis
# )

__all__ = [
    'Config',
    'load_config',
    'constants',
    'MP_catalytic_Thermodynamics',
    'MP_catalytic_Kinetics',
    'CatalystProperties',
    'FluidizedBedReactor',
    'CounterCurrentMPR',
    'PSASeparation',
    'GraphiteSeparation',
    'validate_against_patent'
]
