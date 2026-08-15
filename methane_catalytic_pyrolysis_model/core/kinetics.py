"""
Kinetic models for Methane Pyrolysis catalytic process

Includes:
- Arrhenius rate expressions
- Methane decomposition kinetics
- Carbon deposition kinetics
- Catalyst activity models

Unit convention
---------------
The catalytic methane decomposition rate is expressed per unit catalyst
mass: r_CH4 [mol/(kg_cat·s)] = k · C_CH4 · f(activity). For this to be
dimensionally consistent with C_CH4 in mol/m^3, the rate constant k has
units m^3/(kg_cat·s). The pre-exponential factor A in METHANE_DECOMPOSITION
is interpreted accordingly.
"""

import numpy as np
from typing import Optional, Dict
from dataclasses import dataclass


# Universal gas constant
R = 8.314  # J/mol/K


@dataclass
class KineticParameters:
    """Store kinetic parameters for reactions"""
    A: float  # Pre-exponential factor; units depend on reaction order
    Ea: float  # Activation energy (J/mol)
    n: float = 1.0  # Reaction order

    def rate_constant(self, T: float) -> float:
        """Calculate rate constant at temperature T (Arrhenius form)."""
        return self.A * np.exp(-self.Ea / (R * T))


# Kinetic parameters for CH4 -> C + 2H2 on Fe-based catalyst.
# A has units m^3/(kg_cat·s); rate r = k·C_CH4 is then mol/(kg_cat·s).
# Value fitted to patent Figures 9-10 so that a single-stage FBR at
# 850 C, 5 bar with ~1 kg catalyst per ~0.01 mol/s CH4 feed gives
# ~60-70% conversion; CC-MPR stacks to ~88%.
METHANE_DECOMPOSITION = KineticParameters(
    A=1.2e6,
    Ea=150e3,  # J/mol
    n=1.0      # First order in CH4
)

CARBON_DIFFUSION = KineticParameters(
    A=5e4,
    Ea=120e3,
    n=0.5  # Diffusion-controlled
)

IRON_CARBIDE_FORMATION = KineticParameters(
    A=1e5,
    Ea=100e3,
    n=1.0
)


def arrhenius_rate(T: float, A: float = 1e6, Ea: float = 150e3) -> float:
    """
    Calculate Arrhenius rate constant
    
    k = A * exp(-Ea/RT)
    
    Args:
        T: Temperature (K)
        A: Pre-exponential factor (1/s)
        Ea: Activation energy (J/mol)
        
    Returns:
        Rate constant (1/s)
    """
    return A * np.exp(-Ea / (R * T))


def methane_decomposition_rate(
    C_CH4: float,
    catalyst_activity: float,
    T: float,
    kinetic_params: Optional[KineticParameters] = None
) -> float:
    """
    Calculate rate of methane decomposition
    
    r = k * C_CH4^n * f(catalyst_activity)
    
    Args:
        C_CH4: Methane concentration (mol/m³)
        catalyst_activity: Catalyst activity (0-1)
        T: Temperature (K)
        kinetic_params: KineticParameters object (optional)
        
    Returns:
        Reaction rate (mol/m³/s)
    """
    if kinetic_params is None:
        kinetic_params = METHANE_DECOMPOSITION
    
    k = kinetic_params.rate_constant(T)
    n = kinetic_params.n
    
    rate = k * (C_CH4 ** n) * catalyst_activity
    
    return rate


class MP_catalytic_Kinetics:
    """
    Comprehensive kinetic model for Methane Pyrolysis catalytic process
    """
    
    def __init__(
        self,
        T: float,
        P: float,
        catalyst_mass: float,
        particle_diameter: float
    ):
        """
        Initialize kinetic model
        
        Args:
            T: Temperature (K)
            P: Pressure (Pa)
            catalyst_mass: Mass of catalyst (kg)
            particle_diameter: Catalyst particle diameter (m)
        """
        self.T = T
        self.P = P
        self.catalyst_mass = catalyst_mass
        self.d_particle = particle_diameter
        
        # Initialize kinetic parameters
        self.k_decomp = METHANE_DECOMPOSITION.rate_constant(T)
        self.k_diffusion = CARBON_DIFFUSION.rate_constant(T)
        self.k_carbide = IRON_CARBIDE_FORMATION.rate_constant(T)
        
    def methane_concentration(self) -> float:
        """
        Calculate methane concentration using ideal gas law
        
        C = P / (RT)
        
        Returns:
            Concentration (mol/m³)
        """
        return self.P / (R * self.T)
    
    def decomposition_rate(
        self,
        C_CH4: float,
        catalyst_activity: float
    ) -> float:
        """
        Catalytic methane decomposition rate per unit catalyst mass.

        r_CH4 = k · C_CH4 · activity,
        with k in m^3/(kg_cat·s) and C_CH4 in mol/m^3, so r is in
        mol/(kg_cat·s). Multiply by catalyst mass [kg] to get mol/s.

        Args:
            C_CH4: Methane concentration (mol/m^3)
            catalyst_activity: Catalyst activity (0-1)

        Returns:
            Rate (mol/(kg_cat·s))
        """
        return self.k_decomp * C_CH4 * catalyst_activity

    def effective_rate_constant(self, activity: float = 1.0) -> float:
        """
        Return the pressure- and activity-corrected rate constant in
        m^3/(kg_cat·s). Used by the analytic CSTR solver.
        """
        P_bar = self.P / 1e5
        enhancement = self.pressure_enhanced_rate(1.0, P_bar)
        return self.k_decomp * activity * enhancement
    
    def carbon_deposition_rate(
        self,
        r_decomp: float,
        carbon_coverage: float
    ) -> float:
        """
        Calculate rate of carbon deposition on catalyst surface
        
        Args:
            r_decomp: Methane decomposition rate (mol/kg-cat/s)
            carbon_coverage: Fraction of surface covered with carbon (0-1)
            
        Returns:
            Carbon deposition rate (mol_C/kg-cat/s)
        """
        # Carbon deposits at same rate as methane decomposes
        r_carbon = r_decomp
        
        # Modified by surface coverage
        r_carbon *= (1 - carbon_coverage)
        
        return r_carbon
    
    def graphite_layer_growth(
        self,
        r_carbon: float,
        current_thickness: float
    ) -> float:
        """
        Calculate rate of graphite layer thickness growth
        
        Args:
            r_carbon: Carbon deposition rate (mol_C/kg-cat/s)
            current_thickness: Current layer thickness (m)
            
        Returns:
            Growth rate (m/s)
        """
        # Carbon density in graphite: ~10 mol/cm³ = 1e7 mol/m³
        rho_C_graphite = 1e7  # mol/m³
        
        # Specific surface area of catalyst (m²/kg)
        # Approximation based on particle size
        # A_specific ≈ 6 / (ρ_particle * d_particle)
        rho_particle = 5000  # kg/m³ (iron oxide)
        A_specific = 6 / (rho_particle * self.d_particle)
        
        # Growth rate
        dr_dt = r_carbon / (A_specific * rho_C_graphite)
        
        return dr_dt
    
    def pressure_enhanced_rate(
        self,
        r_base: float,
        P_bar: float
    ) -> float:
        """
        Calculate pressure-enhanced reaction rate
        
        Higher pressure allows methane diffusion into graphite layers,
        enabling continued reaction beyond thermodynamic equilibrium.
        
        Args:
            r_base: Base reaction rate (mol/kg-cat/s)
            P_bar: Pressure (bar)
            
        Returns:
            Enhanced rate (mol/kg-cat/s)
        """
        # Enhancement factor based on patent data (Figure 9, 10)
        if P_bar < 2:
            enhancement = 1.0
        elif P_bar < 5:
            enhancement = 1.0 + 0.15 * np.log(P_bar / 1.0)
        elif P_bar < 10:
            enhancement = 1.0 + 0.25 * np.log(P_bar / 1.0)
        else:
            enhancement = 1.0 + 0.35 * np.log(P_bar / 1.0)
        
        return r_base * enhancement
    
    def overall_rate(
        self,
        C_CH4: float,
        catalyst_activity: float,
        carbon_coverage: float
    ) -> Dict[str, float]:
        """
        Calculate overall reaction rates
        
        Args:
            C_CH4: Methane concentration (mol/m³)
            catalyst_activity: Catalyst activity (0-1)
            carbon_coverage: Carbon surface coverage (0-1)
            
        Returns:
            Dictionary of rates
        """
        # Methane decomposition
        r_decomp = self.decomposition_rate(C_CH4, catalyst_activity)
        
        # Apply pressure enhancement
        P_bar = self.P / 1e5
        r_decomp_enhanced = self.pressure_enhanced_rate(r_decomp, P_bar)
        
        # Carbon deposition
        r_carbon = self.carbon_deposition_rate(r_decomp_enhanced, carbon_coverage)
        
        # Hydrogen production (2 mol H2 per mol CH4)
        r_H2 = 2 * r_decomp_enhanced
        
        return {
            'r_CH4': -r_decomp_enhanced,  # Negative = consumption
            'r_H2': r_H2,
            'r_C': r_carbon,
            'r_decomp': r_decomp_enhanced
        }
    
    def activation_energy_effective(self, carbon_coverage: float) -> float:
        """
        Calculate effective activation energy with catalyst deactivation
        
        Args:
            carbon_coverage: Carbon surface coverage (0-1)
            
        Returns:
            Effective Ea (J/mol)
        """
        Ea_base = METHANE_DECOMPOSITION.Ea
        
        # Activation energy increases as surface is covered
        # (more difficult to access active sites)
        Ea_eff = Ea_base * (1 + carbon_coverage)
        
        return Ea_eff


class CatalystActivityModel:
    """
    Model for catalyst activity and deactivation
    """
    
    def __init__(self, initial_activity: float = 1.0):
        """
        Initialize catalyst activity model
        
        Args:
            initial_activity: Initial activity (0-1)
        """
        self.activity_initial = initial_activity
        self.activity_current = initial_activity
        
        # Deactivation parameters
        self.carbon_threshold = 0.8  # Threshold for layer fracturing
        
    def update_activity(
        self,
        carbon_loading: float,
        time: float,
        temperature: float
    ) -> float:
        """
        Update catalyst activity based on carbon loading and time
        
        Args:
            carbon_loading: Carbon deposited per kg catalyst (mol_C/kg_cat)
            time: Time on stream (s)
            temperature: Temperature (K)
            
        Returns:
            Updated activity (0-1)
        """
        # Carbon coverage (approximate)
        # Maximum loading ~75 mol C / kg Fe (from patent: 9 g C / g Fe)
        max_loading = 75  # mol_C/kg_cat
        coverage = min(carbon_loading / max_loading, 1.0)
        
        # Activity decreases with carbon coverage
        if coverage < self.carbon_threshold:
            # Linear deactivation before fracturing
            activity = self.activity_initial * (1 - 0.6 * coverage)
        else:
            # After fracturing, partial regeneration
            # Graphite layers separate, exposing fresh catalyst
            activity = self.activity_initial * 0.4  # Partially deactivated
        
        # Time-on-stream deactivation (sintering at high T)
        if temperature > 1123:  # > 850°C
            # Thermal deactivation becomes significant
            k_sinter = 1e-6  # 1/s
            deactivation = np.exp(-k_sinter * time)
            activity *= deactivation
        
        self.activity_current = max(activity, 0.05)  # Minimum 5% activity
        
        return self.activity_current
    
    def regeneration(self, method: str = 'oxidation') -> float:
        """
        Model catalyst regeneration
        
        Args:
            method: Regeneration method ('oxidation', 'hydrogen')
            
        Returns:
            Regenerated activity (0-1)
        """
        if method == 'oxidation':
            # Burn off carbon, but partially oxidize iron
            self.activity_current = self.activity_initial * 0.9
        elif method == 'hydrogen':
            # Reduce iron oxide, remove some carbon
            self.activity_current = self.activity_initial * 0.85
        else:
            # Mechanical separation (patent approach)
            # Graphite separates from iron particles
            self.activity_current = self.activity_initial * 0.95
        
        return self.activity_current


def temperature_sensitivity(T_base: float, T_target: float, Ea: float = 150e3) -> float:
    """
    Calculate rate sensitivity to temperature change
    
    k(T_target) / k(T_base) = exp[Ea/R * (1/T_base - 1/T_target)]
    
    Args:
        T_base: Base temperature (K)
        T_target: Target temperature (K)
        Ea: Activation energy (J/mol)
        
    Returns:
        Rate ratio
    """
    ratio = np.exp((Ea / R) * (1/T_base - 1/T_target))
    return ratio


def pressure_sensitivity(P_base: float, P_target: float, n_order: float = 1.0) -> float:
    """
    Calculate rate sensitivity to pressure change
    
    r(P_target) / r(P_base) = (P_target / P_base)^n
    
    Args:
        P_base: Base pressure (Pa)
        P_target: Target pressure (Pa)
        n_order: Reaction order
        
    Returns:
        Rate ratio
    """
    ratio = (P_target / P_base) ** n_order
    return ratio


if __name__ == "__main__":
    # Test the module
    print("="*70)
    print("METHANE PYROLYSIS CATALYTIC KINETICS MODULE TEST")
    print("="*70)
    
    # Test at operating conditions
    T = 850 + 273.15  # 850°C
    P = 5e5  # 5 bar
    
    kinetics = MP_catalytic_Kinetics(
        T=T,
        P=P,
        catalyst_mass=1.0,  # kg
        particle_diameter=0.001  # 1 mm
    )
    
    print(f"\nOperating Conditions:")
    print(f"  Temperature: {T-273.15:.0f}°C")
    print(f"  Pressure: {P/1e5:.1f} bar")
    print(f"  Catalyst mass: {kinetics.catalyst_mass} kg")
    print(f"  Particle diameter: {kinetics.d_particle*1000:.1f} mm")
    
    print(f"\nRate Constants:")
    print(f"  k_decomp: {kinetics.k_decomp:.2e} 1/s")
    print(f"  k_diffusion: {kinetics.k_diffusion:.2e} 1/s")
    print(f"  k_carbide: {kinetics.k_carbide:.2e} 1/s")
    
    # Calculate methane concentration
    C_CH4 = kinetics.methane_concentration()
    print(f"\nMethane concentration: {C_CH4:.1f} mol/m³")
    
    # Calculate rates at different catalyst states
    print(f"\n{'='*70}")
    print("REACTION RATES vs CATALYST STATE")
    print("="*70)
    print(f"{'Activity':<12} {'Coverage':<12} {'r_CH4':<15} {'r_H2':<15} {'r_C':<15}")
    print(f"{'(0-1)':<12} {'(0-1)':<12} {'(mol/kg/s)':<15} {'(mol/kg/s)':<15} {'(mol/kg/s)':<15}")
    print("-"*70)
    
    for activity in [1.0, 0.8, 0.5, 0.3]:
        for coverage in [0.0, 0.5, 0.8]:
            rates = kinetics.overall_rate(C_CH4, activity, coverage)
            print(f"{activity:<12.1f} {coverage:<12.1f} "
                  f"{-rates['r_CH4']:<15.2e} {rates['r_H2']:<15.2e} {rates['r_C']:<15.2e}")
    
    # Temperature sensitivity
    print(f"\n{'='*70}")
    print("TEMPERATURE SENSITIVITY")
    print("="*70)
    T_base = 800 + 273.15
    for T_target_c in [700, 750, 800, 850, 900, 950, 1000]:
        T_target = T_target_c + 273.15
        ratio = temperature_sensitivity(T_base, T_target)
        print(f"{T_target_c:>4}°C: Rate is {ratio:>6.2f}x relative to 800°C")
    
    # Pressure sensitivity
    print(f"\n{'='*70}")
    print("PRESSURE SENSITIVITY")
    print("="*70)
    P_base = 1e5  # 1 bar
    for P_target_bar in [1, 2, 4, 6, 8, 10, 12]:
        P_target = P_target_bar * 1e5
        ratio = pressure_sensitivity(P_base, P_target, n_order=1.0)
        print(f"{P_target_bar:>2} bar: Rate is {ratio:>6.2f}x relative to 1 bar")
    
    # Catalyst activity model
    print(f"\n{'='*70}")
    print("CATALYST ACTIVITY MODEL")
    print("="*70)
    
    activity_model = CatalystActivityModel(initial_activity=1.0)
    
    print(f"{'Carbon Loading':<18} {'Time (hrs)':<12} {'Activity':<12} {'Status'}")
    print(f"{'(mol_C/kg_cat)':<18} {'          ':<12} {'(0-1)':<12}")
    print("-"*70)
    
    for loading in [0, 20, 40, 60, 75]:
        for time_hrs in [0, 10, 20]:
            time_s = time_hrs * 3600
            activity = activity_model.update_activity(loading, time_s, T)
            
            if loading < 60:
                status = "Active"
            elif loading < 70:
                status = "Deactivating"
            else:
                status = "Near saturation"
            
            print(f"{loading:<18.0f} {time_hrs:<12.0f} {activity:<12.2f} {status}")
