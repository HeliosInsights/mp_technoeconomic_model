"""
NASA-polynomial thermochemistry pinned to JANAF reference values.

Until 2026-10-21 the graphite coefficients were wrong in both temperature
ranges: the low set gave Cp(1000 K) = 14.3 J/mol·K against 22.0 from the high
set (JANAF 21.6) and H(298) = 1.3 kJ/mol for an element in its reference state,
and the high set's a6 was −1045 instead of −695. Graphite H(1000) − H(298) came
out 34 % low, which pulled the plant's ΔH_rxn at 950 °C to 86.6 kJ/mol.

Separately, `thermodynamics._nasa_delta_enthalpy/entropy` integrated from 298 K
using the coefficient set for the END temperature, so every T > 1000 K used the
high-range fit below its validity range.

Reference values: NIST-JANAF Thermochemical Tables (Chase, 1998). Tolerances
are loose enough for the GRI-Mech CH4 fit (~1 % off JANAF) and tight enough to
catch either bug.
"""

import numpy as np
import pytest

from methane_catalytic_pyrolysis_model.core.enthalpy import Stream, ThermoDatabase
from methane_catalytic_pyrolysis_model.core.thermodynamics import (
    MP_catalytic_Thermodynamics,
    SPECIES_DATA,
    enthalpy_at_T,
    entropy_at_T,
)

R = 8.314462618

# JANAF: (species, T [K], Cp [J/mol/K], H(T) - H(298.15) [kJ/mol])
JANAF = [
    ("C", 298.15, 8.517, 0.0),
    ("C", 500.0, 14.623, 2.365),
    ("C", 1000.0, 21.610, 11.795),
    ("H2", 1000.0, 30.205, 20.680),
    ("CH4", 1000.0, 71.795, 38.179),
]


def _cp(c, T):
    return R * (c.a1 + c.a2 * T + c.a3 * T**2 + c.a4 * T**3 + c.a5 * T**4)


def _h(c, T):
    return R * T * (c.a1 + c.a2 * T / 2 + c.a3 * T**2 / 3 + c.a4 * T**3 / 4
                    + c.a5 * T**4 / 5 + c.a6 / T)


def _s(c, T):
    return R * (c.a1 * np.log(T) + c.a2 * T + c.a3 * T**2 / 2 + c.a4 * T**3 / 3
                + c.a5 * T**4 / 4 + c.a7)


@pytest.mark.parametrize("species,T,cp_ref,dh_ref", JANAF)
def test_heat_capacity_matches_janaf(species, T, cp_ref, dh_ref):
    c = ThermoDatabase.get_coefficients(species, T)
    assert _cp(c, T) == pytest.approx(cp_ref, rel=0.03)


@pytest.mark.parametrize("species,T,cp_ref,dh_ref", JANAF)
def test_sensible_enthalpy_matches_janaf(species, T, cp_ref, dh_ref):
    lo = ThermoDatabase.get_coefficients(species, 298.15)
    hi = ThermoDatabase.get_coefficients(species, T)
    dh = (_h(hi, T) - _h(lo, 298.15)) / 1000.0
    assert dh == pytest.approx(dh_ref, rel=0.02, abs=0.02)


@pytest.mark.parametrize("species", ["C", "H2", "CH4", "N2", "CO2"])
def test_ranges_meet_at_1000_K(species):
    """H and Cp must be continuous where the low and high fits join."""
    lo = ThermoDatabase.SPECIES[species]['low']
    hi = ThermoDatabase.SPECIES[species]['high']
    assert _cp(lo, 1000.0) == pytest.approx(_cp(hi, 1000.0), rel=0.01)
    assert _h(lo, 1000.0) == pytest.approx(_h(hi, 1000.0), abs=50.0)    # J/mol


def test_graphite_entropy_matches_janaf():
    assert _s(ThermoDatabase.SPECIES['C']['low'], 298.15) == pytest.approx(5.740, abs=0.05)
    assert _s(ThermoDatabase.SPECIES['C']['high'], 1000.0) == pytest.approx(24.457, abs=0.1)


def test_graphite_reference_state_has_zero_enthalpy():
    assert _h(ThermoDatabase.SPECIES['C']['low'], 298.15) == pytest.approx(0.0, abs=20.0)


@pytest.mark.parametrize("name,nasa", [("C_graphite", "C"), ("H2", "H2"), ("CH4", "CH4")])
@pytest.mark.parametrize("T", [500.0, 1000.0, 1223.15, 1500.0])
def test_thermodynamics_module_agrees_with_enthalpy_module(name, nasa, T):
    """Both modules evaluate the same NASA data; they must give the same H(T) − H(298)."""
    via_thermo = enthalpy_at_T(name, T) - SPECIES_DATA[name]['Hf_298']
    lo = ThermoDatabase.get_coefficients(nasa, 298.15)
    hi = ThermoDatabase.get_coefficients(nasa, T)
    via_nasa = (_h(hi, T) - _h(lo, 298.15)) / 1000.0
    # rel 1e-4 absorbs R = 8.314 (code) vs 8.3144626 (CODATA, used here)
    assert via_thermo == pytest.approx(via_nasa, rel=1e-4)


def test_reaction_enthalpy_and_gibbs_at_1000_K_match_janaf():
    """CH4 -> C + 2H2: ΔH = −ΔfH(CH4) = 89.85 kJ/mol, ΔG = −ΔfG(CH4) = −19.49 kJ/mol."""
    th = MP_catalytic_Thermodynamics(T=1000.0, P=1e5)
    assert th.reaction_enthalpy() == pytest.approx(89.85, abs=1.5)
    assert th.reaction_gibbs() == pytest.approx(-19.49, abs=1.5)


def test_plant_and_thermodynamics_reaction_enthalpy_agree_at_950C():
    """The plant energy balance and the thermodynamics module must use one ΔH."""
    from methane_catalytic_pyrolysis_model.plant.mp_catalyst_plant import (
        MP_catalyst_Plant, MethanePyrolysisPlantConfig,
    )
    plant = MP_catalyst_Plant(MethanePyrolysisPlantConfig())
    plant.run_complete_analysis()
    dh_plant = plant.energy_balance['delta_H_rxn_kJ_per_mol']
    dh_thermo = MP_catalytic_Thermodynamics(T=1223.15, P=1e5).reaction_enthalpy()
    assert dh_plant == pytest.approx(dh_thermo, rel=0.01)
