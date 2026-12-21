"""
Thermodynamic calculations for a Methane Pyrolysis catalytic process

Includes:
- Gibbs free energy calculations
- Equilibrium constants
- Equilibrium compositions
- Thermodynamic properties

Cp integration: when NASA 7-term polynomial coefficients are available
(CH4, H2, C_graphite, N2, CO2 — see core/enthalpy.py), enthalpy_at_T and
entropy_at_T integrate Cp(T) via the NASA polynomial for accuracy across
the 298–1500 K operating range. For species without NASA data (Fe, Fe2O3,
Fe3O4, FeO, Fe3C), constant-Cp is retained.
"""

import numpy as np
from scipy.optimize import fsolve, minimize
from typing import Dict, Tuple, Optional
import warnings

try:
    from methane_catalytic_pyrolysis_model.core.enthalpy import ThermoDatabase
except ImportError:
    from .enthalpy import ThermoDatabase


# Universal gas constant
R = 8.314  # J/mol/K

# Mapping from thermodynamics.py species names to NASA-database names.
# Species not listed here fall back to constant-Cp integration.
_NASA_SPECIES_MAP = {
    'CH4': 'CH4',
    'H2': 'H2',
    'C_graphite': 'C',
}

_T_REF = 298.15  # K


def _nasa_delta_enthalpy(species_nasa: str, T: float) -> float:
    """H(T) - H(298.15) in J/mol from the NASA polynomials.

    Each end is evaluated with the coefficient set valid at that temperature,
    using the a6 integration constant so the result is continuous across the
    1000 K break. Integrating 298 → T with the set for T alone pushes the
    high-range fit far below its validity range.
    """
    def _H_over_R(T_val):
        c = ThermoDatabase.get_coefficients(species_nasa, T_val)
        return (c.a1 * T_val
                + c.a2 * T_val**2 / 2
                + c.a3 * T_val**3 / 3
                + c.a4 * T_val**4 / 4
                + c.a5 * T_val**5 / 5
                + c.a6)

    return R * (_H_over_R(T) - _H_over_R(_T_REF))


def _nasa_delta_entropy(species_nasa: str, T: float) -> float:
    """S(T) - S(298.15) in J/mol/K, range-correct at each end (see above, a7)."""
    def _S_over_R(T_val):
        c = ThermoDatabase.get_coefficients(species_nasa, T_val)
        return (c.a1 * np.log(T_val)
                + c.a2 * T_val
                + c.a3 * T_val**2 / 2
                + c.a4 * T_val**3 / 3
                + c.a5 * T_val**4 / 4
                + c.a7)

    return R * (_S_over_R(T) - _S_over_R(_T_REF))

# Standard thermodynamic data at 298 K (from NIST/HSC Chemistry)
SPECIES_DATA = {
    'CH4': {
        'Hf_298': -74.87,  # kJ/mol
        'S_298': 186.25,   # J/mol/K
        'Cp': [35.69, 0.0, 0.0, 0.0]  # Cp = a + bT + cT^2 + dT^-2 (J/mol/K)
    },
    'H2': {
        'Hf_298': 0.0,
        'S_298': 130.68,
        'Cp': [29.11, 0.0, 0.0, 0.0]
    },
    'C_graphite': {
        'Hf_298': 0.0,
        'S_298': 5.74,
        'Cp': [16.86, 0.0, 0.0, 0.0]
    },
    'Fe': {
        'Hf_298': 0.0,
        'S_298': 27.28,
        'Cp': [37.12, 0.0, 0.0, 0.0]
    },
    'Fe2O3': {
        'Hf_298': -824.2,
        'S_298': 87.40,
        'Cp': [103.85, 0.0, 0.0, 0.0]
    },
    'Fe3O4': {
        'Hf_298': -1118.4,
        'S_298': 146.14,
        'Cp': [143.43, 0.0, 0.0, 0.0]
    },
    'FeO': {
        'Hf_298': -272.0,
        'S_298': 60.75,
        'Cp': [48.12, 0.0, 0.0, 0.0]
    },
    'Fe3C': {
        'Hf_298': 25.1,
        'S_298': 104.6,
        'Cp': [105.9, 0.0, 0.0, 0.0]
    }
}


def shomate_equation(T: float, a: float, b: float, c: float, d: float) -> float:
    """
    Shomate equation for heat capacity
    
    Cp = a + b*t + c*t^2 + d*t^-2
    where t = T/1000
    
    Args:
        T: Temperature (K)
        a, b, c, d: Shomate coefficients
        
    Returns:
        Heat capacity (J/mol/K)
    """
    t = T / 1000.0
    return a + b * t + c * t**2 + d / t**2


def enthalpy_at_T(species: str, T: float) -> float:
    """
    Calculate enthalpy at temperature T
    
    H(T) = Hf_298 + ∫(Cp dT) from 298 to T
    
    Args:
        species: Species name
        T: Temperature (K)
        
    Returns:
        Enthalpy (kJ/mol)
    """
    data = SPECIES_DATA[species]
    Hf_298 = data['Hf_298']

    if species in _NASA_SPECIES_MAP:
        # NASA polynomial integration (J/mol → kJ/mol)
        dH = _nasa_delta_enthalpy(_NASA_SPECIES_MAP[species], T) / 1000.0
    else:
        # Constant-Cp fallback for iron-series species without NASA data
        Cp = data['Cp'][0]  # J/mol/K
        dH = Cp * (T - 298.15) / 1000.0  # kJ/mol

    return Hf_298 + dH


def entropy_at_T(species: str, T: float, P: float = 1e5) -> float:
    """
    Calculate entropy at temperature T and pressure P
    
    S(T,P) = S_298 + ∫(Cp/T dT) - R ln(P/P°)
    
    Args:
        species: Species name
        T: Temperature (K)
        P: Pressure (Pa)
        
    Returns:
        Entropy (J/mol/K)
    """
    data = SPECIES_DATA[species]
    S_298 = data['S_298']

    if species in _NASA_SPECIES_MAP:
        dS = _nasa_delta_entropy(_NASA_SPECIES_MAP[species], T)  # J/mol/K
    else:
        # Constant-Cp fallback
        Cp = data['Cp'][0]
        dS = Cp * np.log(T / 298.15)  # J/mol/K

    # Pressure correction (for gases only)
    if species in ['CH4', 'H2']:
        dS_pressure = -R * np.log(P / 1e5)
    else:
        dS_pressure = 0.0
    
    return S_298 + dS + dS_pressure


def gibbs_at_T(species: str, T: float, P: float = 1e5) -> float:
    """
    Calculate Gibbs free energy at temperature T and pressure P
    
    G(T,P) = H(T) - T*S(T,P)
    
    Args:
        species: Species name
        T: Temperature (K)
        P: Pressure (Pa)
        
    Returns:
        Gibbs free energy (kJ/mol)
    """
    H = enthalpy_at_T(species, T)
    S = entropy_at_T(species, T, P)
    
    G = H - T * S / 1000.0  # kJ/mol
    
    return G


def gibbs_methane_decomposition(T: float, P: float = 1e5) -> float:
    """
    Calculate Gibbs free energy for CH4 → C + 2H2
    
    Args:
        T: Temperature (K)
        P: Pressure (Pa)
        
    Returns:
        ΔG (kJ/mol)
    """
    # Products
    G_products = gibbs_at_T('C_graphite', T, P) + 2 * gibbs_at_T('H2', T, P)
    
    # Reactants
    G_reactants = gibbs_at_T('CH4', T, P)
    
    DeltaG = G_products - G_reactants
    
    return DeltaG


def equilibrium_constant(T: float, P: float = 1e5) -> Tuple[float, float]:
    """
    Calculate equilibrium constant and conversion for CH4 ⇌ C + 2H2
    
    K_p = (P_H2)² / P_CH4 = (2α)² / (1-α) * (P/P°)
    
    where α is the degree of conversion
    
    Args:
        T: Temperature (K)
        P: Pressure (Pa)
        
    Returns:
        Tuple of (K, alpha_eq)
        - K: Equilibrium constant
        - alpha_eq: Equilibrium conversion (0-1)
    """
    DeltaG = gibbs_methane_decomposition(T, P) * 1000  # J/mol
    
    # K = exp(-ΔG/RT)
    K = np.exp(-DeltaG / (R * T))
    
    # For pure CH4 feed: K = 4α²/(1-α) * (P/P°)
    P_ratio = P / 1e5  # P/P° where P° = 1 bar
    
    # Solve quadratic: 4α²*P_ratio + K*α - K = 0
    # Using quadratic formula
    a_coef = 4 * P_ratio
    b_coef = K
    c_coef = -K
    
    discriminant = b_coef**2 - 4*a_coef*c_coef
    
    if discriminant < 0:
        warnings.warn(f"Negative discriminant at T={T}K, P={P}Pa. Setting conversion to 0.")
        return K, 0.0
    
    alpha_eq = (-b_coef + np.sqrt(discriminant)) / (2*a_coef)
    
    # Ensure physical bounds
    alpha_eq = np.clip(alpha_eq, 0.0, 0.999)
    
    return K, alpha_eq


def equilibrium_conversion(T: float, P: float = 1e5) -> float:
    """
    Calculate equilibrium conversion (convenience function)
    
    Args:
        T: Temperature (K)
        P: Pressure (Pa)
        
    Returns:
        Equilibrium conversion (fraction, 0-1)
    """
    _, alpha = equilibrium_constant(T, P)
    return alpha


class MP_catalytic_Thermodynamics:
    """
    Comprehensive thermodynamic model for Methane Pyrolysis catalytic process
    """
    
    def __init__(self, T: float, P: float, catalyst_type: str = 'hematite'):
        """
        Initialize thermodynamic model
        
        Args:
            T: Temperature (K)
            P: Pressure (Pa)
            catalyst_type: Type of catalyst ('hematite', 'magnetite', 'goethite')
        """
        self.T = T
        self.P = P
        self.catalyst_type = catalyst_type
        
    def reaction_enthalpy(self) -> float:
        """
        Calculate reaction enthalpy for CH4 → C + 2H2
        
        Returns:
            ΔH_rxn (kJ/mol CH4)
        """
        H_products = enthalpy_at_T('C_graphite', self.T) + 2 * enthalpy_at_T('H2', self.T)
        H_reactants = enthalpy_at_T('CH4', self.T)
        
        DeltaH = H_products - H_reactants
        
        return DeltaH
    
    def reaction_entropy(self) -> float:
        """
        Calculate reaction entropy for CH4 → C + 2H2
        
        Returns:
            ΔS_rxn (J/mol/K)
        """
        S_products = entropy_at_T('C_graphite', self.T, self.P) + \
                     2 * entropy_at_T('H2', self.T, self.P)
        S_reactants = entropy_at_T('CH4', self.T, self.P)
        
        DeltaS = S_products - S_reactants
        
        return DeltaS
    
    def reaction_gibbs(self) -> float:
        """
        Calculate reaction Gibbs free energy
        
        Returns:
            ΔG_rxn (kJ/mol)
        """
        return gibbs_methane_decomposition(self.T, self.P)
    
    def equilibrium_composition(self, n_CH4_initial: float) -> Dict[str, float]:
        """
        Calculate equilibrium composition
        
        Args:
            n_CH4_initial: Initial moles of CH4
            
        Returns:
            Dictionary of species: moles
        """
        _, alpha_eq = equilibrium_constant(self.T, self.P)
        
        # At equilibrium
        n_CH4 = n_CH4_initial * (1 - alpha_eq)
        n_H2 = n_CH4_initial * 2 * alpha_eq
        n_C = n_CH4_initial * alpha_eq
        
        return {
            'CH4': n_CH4,
            'H2': n_H2,
            'C': n_C,
            'total_gas': n_CH4 + n_H2
        }
    
    def heat_duty(self, Q_CH4: float, conversion: float) -> float:
        """
        Calculate heat duty required
        
        Args:
            Q_CH4: Methane flow rate (mol/s)
            conversion: Conversion fraction (0-1)
            
        Returns:
            Heat duty (kW)
        """
        DeltaH = self.reaction_enthalpy()  # kJ/mol
        
        # Heat required for reaction (endothermic)
        Q_reaction = Q_CH4 * conversion * DeltaH
        
        # Additional heat for heating feed from ambient to reactor temperature
        # Simplified: Assume feed at 298 K
        Cp_CH4 = SPECIES_DATA['CH4']['Cp'][0]  # J/mol/K
        Q_heating = Q_CH4 * Cp_CH4 * (self.T - 298.15) / 1000.0  # kW
        
        total_duty = Q_reaction + Q_heating
        
        return total_duty
    
    def iron_reduction_equilibrium(self) -> Dict[str, float]:
        """
        Calculate iron oxide reduction equilibria
        
        Fe2O3 → Fe3O4 → FeO → Fe
        
        Returns:
            Dictionary of equilibrium compositions
        """
        # Simplified model for demonstration
        # In reality, would need detailed phase diagrams and activity models
        
        # At 800-900°C with methane/hydrogen reducing atmosphere:
        # Fe2O3 is mostly reduced to Fe3O4 and metallic Fe
        
        if self.T > 973:  # > 700°C
            # Significant reduction to metallic iron
            return {
                'Fe2O3': 0.05,
                'Fe3O4': 0.15,
                'FeO': 0.10,
                'Fe': 0.70
            }
        else:
            # Partial reduction
            return {
                'Fe2O3': 0.20,
                'Fe3O4': 0.50,
                'FeO': 0.20,
                'Fe': 0.10
            }


# Convenience functions for external use
def calculate_tel(T_celsius: float, P_bar: float) -> float:
    """
    Calculate Thermodynamic Equilibrium Limit (TEL)
    
    Args:
        T_celsius: Temperature (°C)
        P_bar: Pressure (bar)
        
    Returns:
        TEL as percentage (0-100)
    """
    T = T_celsius + 273.15
    P = P_bar * 1e5
    
    conversion = equilibrium_conversion(T, P)
    
    return conversion * 100


def pressure_effect_factor(P_bar: float) -> float:
    """
    Calculate pressure enhancement factor beyond TEL
    
    Based on patent data showing methane diffusion into graphite layers
    allows conversion beyond thermodynamic equilibrium
    
    Args:
        P_bar: Pressure (bar)
        
    Returns:
        Enhancement factor (1.0 = no enhancement)
    """
    if P_bar < 2:
        return 1.0
    elif P_bar < 5:
        return 1.0 + 0.03 * (P_bar - 2)
    elif P_bar < 10:
        return 1.09 + 0.04 * (P_bar - 5)
    else:
        return 1.29 + 0.02 * (P_bar - 10)


def actual_conversion(T_celsius: float, P_bar: float) -> float:
    """
    Calculate actual conversion including pressure enhancement
    
    Args:
        T_celsius: Temperature (°C)
        P_bar: Pressure (bar)
        
    Returns:
        Actual conversion as percentage (0-100)
    """
    tel = calculate_tel(T_celsius, P_bar)
    enhancement = pressure_effect_factor(P_bar)
    
    actual = min(tel * enhancement, 99.0)  # Cap at 99%
    
    return actual


if __name__ == "__main__":
    # Test the module
    print("="*70)
    print("METHANE PYROLYSIS CATALYTIC THERMODYNAMICS MODULE TEST")
    print("="*70)
    
    # Test at operating conditions
    T = 850 + 273.15  # 850°C
    P = 5e5  # 5 bar
    
    thermo = MP_catalytic_Thermodynamics(T, P)
    
    print(f"\nOperating Conditions:")
    print(f"  Temperature: {T-273.15:.0f}°C")
    print(f"  Pressure: {P/1e5:.1f} bar")
    
    print(f"\nReaction Thermodynamics:")
    print(f"  ΔH_rxn: {thermo.reaction_enthalpy():.2f} kJ/mol (endothermic)")
    print(f"  ΔS_rxn: {thermo.reaction_entropy():.2f} J/mol/K")
    print(f"  ΔG_rxn: {thermo.reaction_gibbs():.2f} kJ/mol")
    
    K, alpha = equilibrium_constant(T, P)
    print(f"\nEquilibrium:")
    print(f"  K: {K:.2e}")
    print(f"  TEL: {alpha*100:.1f}%")
    
    comp = thermo.equilibrium_composition(1.0)
    print(f"\nEquilibrium Composition (1 mol CH4 feed):")
    for species, moles in comp.items():
        print(f"  {species}: {moles:.4f} mol")
    
    heat = thermo.heat_duty(Q_CH4=1.0, conversion=alpha)
    print(f"\nHeat Duty: {heat:.2f} kW (per mol/s CH4)")
    
    # Test temperature and pressure effects
    print(f"\n{'='*70}")
    print("TEMPERATURE AND PRESSURE EFFECTS")
    print("="*70)
    print(f"{'T (°C)':<10} {'P (bar)':<10} {'TEL (%)':<12} {'Actual (%)':<12}")
    print("-"*70)
    
    for T_c in [700, 800, 850, 900, 1000]:
        for P_b in [1, 5, 10]:
            tel = calculate_tel(T_c, P_b)
            actual = actual_conversion(T_c, P_b)
            print(f"{T_c:<10} {P_b:<10} {tel:<12.1f} {actual:<12.1f}")
