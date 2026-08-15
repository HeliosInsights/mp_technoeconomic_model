"""
Core Hazer Process Modules

Contains the fundamental modules for methane pyrolysis hydrogen production:
- thermodynamics: Gibbs energy and equilibrium calculations
- kinetics: Reaction rate models
- catalyst: Catalyst properties and carbon deposition
- reactors: Reactor models (FBR, CC-MPR)
- separation: H₂ PSA and graphite separation
- validation: Validation against patent data
"""

from .thermodynamics import (
    gibbs_methane_decomposition,
    equilibrium_constant,
    equilibrium_conversion
)

from .kinetics import (
    methane_decomposition_rate,
    arrhenius_rate
)

from .catalyst import (
    CatalystProperties,
    CarbonDeposition
)

from .reactors import (
    FluidizedBedReactor,
    CounterCurrentMPR
)

from .separation import (
    PSASeparation,
    GraphiteSeparation
)

from .validation import validate_against_patent

__all__ = [
    'gibbs_methane_decomposition',
    'equilibrium_constant',
    'equilibrium_conversion',
    'methane_decomposition_rate',
    'arrhenius_rate',
    'CatalystProperties',
    'CarbonDeposition',
    'FluidizedBedReactor',
    'CounterCurrentMPR',
    'PSASeparation',
    'GraphiteSeparation',
    'validate_against_patent'
]
